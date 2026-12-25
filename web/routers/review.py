"""人审写盘面：产出物与提案的 采纳 / 拒绝 / 撤销——唯一会写目标仓库的一组端点。

由 web/server.py 按端点分组切出（第三梯队结构性重构）。切分只搬位置、不改行为：
共享状态与配置一律从 web.state 取，端点的路径/入参/返回结构与切分前一致。
"""

from typing import Dict, Optional
import threading

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from web.state import _applier, _astore, _body_json, _busy_gate, _fresh_pipeline, _load_settings, _store, _pipeline_preflight
from scripts.artifact import diff_against_repo  # noqa: E402
from scripts import event_log  # noqa: E402

router = APIRouter()


def _log_apply(kind: str, item_id: str, title: str, result: Dict) -> None:
    """采纳 / 撤销的成败进事件日志（失败带原因，成功带写入文件数）。"""
    try:
        if result.get("ok"):
            files = result.get("files") or (result.get("result") or {}).get("files") or []
            event_log.log_event(
                "info", "apply", "APPLY_OK",
                f"{kind} {item_id} 已写入 {len(files)} 个文件（已备份，可撤销）"
                + (f" · {title[:40]}" if title else ""),
                module="defect" if kind.startswith("提案") else "",
                trace=item_id,
                ctx={"对象": item_id, **(({"文件数": len(files)}) if files else {})},
            )
        else:
            err = str(result.get("error") or result.get("status") or "未知原因")
            event_log.log_event(
                "error", "apply", "APPLY_FAILED",
                f"{kind} {item_id} 未写入：{err[:200]}",
                module="defect" if kind.startswith("提案") else "",
                trace=item_id,
                ctx={"对象": item_id, **({"可重试": "是"} if result.get("retryable") else {})},
                hint="先看标题原因（分支/脏工作区/闸门未过）；修正后重试。“强制采纳”需勾选已知悉风险。",
                detail=str(result.get("detail") or "")[:4000],
            )
    except Exception:
        pass

# 产出物采纳防并发：与 pipeline.approve 的 in-flight 防护同一动机——
# 闸门复检耗时 100 秒级，第二次点击会在"文件已被第一笔写入"的现场报假漂移。
_ARTIFACT_APPLY_LOCK = threading.Lock()
_ARTIFACT_APPLY_INFLIGHT: set = set()



@router.get("/api/artifacts")
async def list_artifacts(type: Optional[str] = None, status: Optional[str] = None):
    return _astore().list(type_filter=type, status=status)
@router.get("/api/artifacts/{aid}")
async def get_artifact(aid: str):
    a = _astore().get(aid)
    if not a:
        raise HTTPException(404, f"产出物不存在: {aid}")
    s = _load_settings()
    a["repo"] = {"path": s["repo"]["path"], "branch": s["repo"]["branch"]}
    try:
        # ArtifactApplier.preflight() 会起 git 子进程
        a["preflight_live"] = await run_in_threadpool(_applier().preflight)
    except Exception as e:
        a["preflight_live"] = {"problems": [str(e)]}
    return a


@router.get("/api/artifacts/{aid}/diff")
async def diff_artifact(aid: str):
    """Compare artifact files against the current working tree (read-only).

    Returns per-file aligned line diff so the UI can highlight what changes.
    """
    a = _astore().get(aid)
    if not a:
        raise HTTPException(404, f"产出物不存在: {aid}")
    s = _load_settings()
    repo_root = s["repo"]["path"]
    try:
        return await run_in_threadpool(diff_against_repo, a, repo_root)
    except Exception as e:
        return {"files": [], "error": str(e)}


@router.post("/api/artifacts/{aid}/approve")
async def approve_artifact(aid: str, req: Request):
    r = _busy_gate("采纳产出物")
    if r is not None:
        return r
    body = await _body_json(req)
    force = bool(body.get("force_gate"))
    note = str(body.get("note") or "")
    if force and not body.get("confirm_risk"):
        return JSONResponse({"error": "强制采纳需要明确勾选“我已知悉风险”"}, status_code=400)
    store = _astore()
    artifact = store.get(aid)
    if not artifact:
        raise HTTPException(404, f"产出物不存在: {aid}")
    # 采纳会写目标仓库、跑验收闸门（gate 命令是 shell）、还可能拍 playwright 截图——
    # 这是全服务最重的一次同步操作，必须在工作线程里做（proposals/approve 早已如此，
    # artifacts/approve 之前漏了，等于点一次「采纳」整个界面冻到闸门跑完）。
    applier = _applier()
    with _ARTIFACT_APPLY_LOCK:
        if aid in _ARTIFACT_APPLY_INFLIGHT:
            return JSONResponse(
                {"ok": False, "retryable": True,
                 "error": "该产出物正在采纳中（闸门复检约 1-2 分钟），请等当前操作完成，勿重复点击"},
                status_code=409)
        _ARTIFACT_APPLY_INFLIGHT.add(aid)
    try:
        result = await run_in_threadpool(applier.apply, artifact, force_gate=force)
    finally:
        _ARTIFACT_APPLY_INFLIGHT.discard(aid)
    status = result.get("status", "failed")
    if result.get("ok"):
        from datetime import datetime as _dt
        store.set_status(aid, "applied",
                         apply={"files": result.get("files", []),
                                "backups": result.get("backups", {}),
                                "gate": result.get("gate", {}),
                                "forced": result.get("forced", False),
                                "committed": False,
                                "note": note,
                                "decided_at": _dt.now().isoformat(timespec="seconds")})
    elif status == "apply_failed":
        store.set_status(aid, "apply_failed", apply={"gate": result.get("gate", {})})
    result["artifact_id"] = aid
    _log_apply("产出物", aid, artifact.get("title", ""), result)
    code = 200 if result.get("ok") else 409
    return JSONResponse(result, status_code=code)


@router.post("/api/artifacts/{aid}/reject")
async def reject_artifact(aid: str, req: Request):
    body = await _body_json(req)
    store = _astore()
    a = store.get(aid)
    if not a:
        raise HTTPException(404, f"产出物不存在: {aid}")
    store.set_status(aid, "rejected",
                     decision={"rejected": True, "note": str(body.get("note") or "")})
    return {"ok": True}


@router.post("/api/artifacts/{aid}/undo")
async def undo_artifact(aid: str):
    # 与 proposals/undo 对齐：撤销会写目标仓库，流水线在跑时不能插队。
    r = _busy_gate("撤销产出物")
    if r is not None:
        return r
    store = _astore()
    artifact = store.get(aid)
    if not artifact:
        raise HTTPException(404, f"产出物不存在: {aid}")
    result = await run_in_threadpool(_applier().undo, artifact)
    _log_apply("产出物撤销", aid, artifact.get("title", ""), result)
    if result.get("ok"):
        store.set_status(aid, "pending", apply={})
    return JSONResponse(result, status_code=200 if result.get("ok") else 409)


# --------------------------------------------------------------- proposals
@router.get("/api/proposals")
async def list_proposals(status: Optional[str] = None):
    return _store().list(status=status)


@router.get("/api/proposals/{pid}")
async def get_proposal(pid: str):
    p = _store().get(pid)
    if not p:
        raise HTTPException(404, f"提案不存在: {pid}")
    patch = dict(p.get("patch") or {})
    patch.pop("patched_contents", None)  # bulky and never shown
    p["patch"] = patch
    s = _load_settings()
    p["repo"] = {"path": s["repo"]["path"], "branch": s["repo"]["branch"]}
    try:
        p["preflight_live"] = await run_in_threadpool(_pipeline_preflight)
    except Exception as e:
        p["preflight_live"] = {"problems": [str(e)]}
    p["screenshot_base"] = "/screenshots"
    return p


@router.post("/api/proposals/{pid}/approve")
async def approve_proposal(pid: str, req: Request):
    r = _busy_gate("采纳提案")
    if r is not None:
        return r
    body = await _body_json(req)
    force = bool(body.get("force_gate"))
    note = str(body.get("note") or "")
    if force and not body.get("confirm_risk"):
        return JSONResponse({"error": "强制采纳需要明确勾选“我已知悉风险”"}, status_code=400)

    # approve 会拍「采纳后」截图（sync_playwright），必须跑在工作线程里
    pipeline = _fresh_pipeline()
    result = await run_in_threadpool(pipeline.approve, pid, force_gate=force, note=note)
    _log_apply("提案", pid, "", result)
    code = 200 if result.get("ok") else 409
    return JSONResponse(result, status_code=code)


@router.post("/api/proposals/{pid}/reject")
async def reject_proposal(pid: str, req: Request):
    body = await _body_json(req)
    result = _fresh_pipeline().reject(pid, note=str(body.get("note") or ""))
    return JSONResponse(result, status_code=200 if result.get("ok") else 409)


@router.post("/api/proposals/{pid}/rework")
async def rework_proposal(pid: str, req: Request):
    """人工自测「没修好」的一键返工：撤销采纳（若有）+ 拒绝旧提案 + 带回执重跑。

    和撤销一样要写盘（撤销采纳会还原文件），所以流水线在跑时必须先拒绝服务。
    """
    r = _busy_gate("返工这条提案")
    if r is not None:
        return r
    body = await _body_json(req)
    pipeline = _fresh_pipeline()
    result = await run_in_threadpool(
        pipeline.rework, pid,
        str(body.get("verdict") or ""), str(body.get("detail") or ""),
        bool(body.get("rerun", True)))
    return JSONResponse(result, status_code=200 if result.get("ok") else 409)


@router.get("/api/proposals/{pid}/handoff")
async def get_handoff(pid: str):
    """只生成后端交接说明（含结构，不含真实数据），供人工复制或预览。"""
    return _fresh_pipeline().handoff_text(pid)


@router.post("/api/proposals/{pid}/handoff")
async def post_handoff(pid: str, req: Request):
    """把归因结论回写成 ONES 工单评论——唯一会写到目标仓库之外系统的动作。

    刻意要求显式 confirm：自动发会在评审人不知情的情况下往真实工单里刷评论。
    """
    body = await _body_json(req)
    if not body.get("confirm"):
        return JSONResponse({"error": "回写工单评论需要明确勾选“确认发给工单”"}, status_code=400)
    pipeline = _fresh_pipeline()
    result = await run_in_threadpool(pipeline.post_handoff, pid)
    return JSONResponse(result, status_code=200 if result.get("ok") else 409)


@router.post("/api/proposals/{pid}/undo")
async def undo_proposal(pid: str):
    # 撤销也是往目标仓库写文件，所以和采纳一样要先确认流水线没在跑；
    # undo 现在会跑 preflight（内含 git 子进程），因此同样放工作线程。
    r = _busy_gate("撤销提案")
    if r is not None:
        return r
    pipeline = _fresh_pipeline()
    result = await run_in_threadpool(pipeline.undo, pid)
    _log_apply("提案撤销", pid, "", result)
    return JSONResponse(result, status_code=200 if result.get("ok") else 409)
