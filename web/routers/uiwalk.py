# -*- coding: utf-8 -*-
"""UI 走查路由：在线上环境对着 Figma 核对页面 / 模块的样式与交互。

数据只有一份：最近一次走查报告落在 `artifacts/uiwalk/last.json`（重跑覆盖，
不堆文件），截图在 `screenshots/uiwalk_*.png`（重跑时清上一批）。

- `POST /api/uiwalk/run`      跑一次走查（采证 + 样式数字比对 + hover 交互核验）
- `GET  /api/uiwalk/latest`   读回最近一次报告（刷新不丢；没有就 report=null）
- `POST /api/uiwalk/ignore`   忽略 / 取消忽略某条走查项（落盘）
- `GET  /api/uiwalk/export`   导出整份报告（Markdown 附件）

只读采证：不改仓库、不写目标环境。运行占用走全局槽位（`_acquire_run`），
和缺陷修复 / 自测互斥 —— 走查期间会开一个真实浏览器，不能两个同时抢。
"""
import threading
from datetime import datetime
from pathlib import Path
from typing import Dict

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from scripts import event_log, uiwalk
from web.state import (ARTIFACT_DIR, _acquire_run, _body_json, _busy_detail,
                       _load_settings, _release_run, _run_progress, _run_snapshot)

router = APIRouter()

# 忽略操作是「读 → 改 → 写」：两次快速点击并发时后写的会把先写的覆盖掉，
# 用一把模块级小锁串起来（与运行槽位的锁无关，不会阻塞流水线）。
_IGNORE_LOCK = threading.Lock()


def _ui_dir() -> Path:
    return uiwalk.report_dir(ARTIFACT_DIR)


@router.get("/api/uiwalk/latest")
async def uiwalk_latest():
    """最近一次走查报告（没有就 null —— 界面显示空态，不补假数据）。"""
    rep = await run_in_threadpool(uiwalk.load_latest, _ui_dir())
    return {"report": rep}


@router.post("/api/uiwalk/run")
async def uiwalk_run(req: Request):
    """跑一次 UI 走查：打开线上页面 + 读 Figma → 样式 / 交互逐项判定 → 存最新报告。"""
    body = await _body_json(req)
    if not isinstance(body, dict):
        body = {}
    ctx: Dict = {
        "url": str(body.get("url") or "").strip(),
        "figma_url": str(body.get("figma_url") or "").strip(),
        "scope": str(body.get("scope") or "").strip()[:80],
        "viewport": body.get("viewport") or uiwalk.DEFAULT_VIEWPORT,
        "checks": body.get("checks"),
        "limit": body.get("limit") or 12,
    }
    if not ctx["url"]:
        raise HTTPException(400, "请填写线上页面地址（点「参数」打开走查参数）")
    if not ctx["figma_url"]:
        raise HTTPException(400, "请填写 Figma 设计稿链接（点「参数」打开走查参数）")

    if _run_snapshot().get("running"):
        return JSONResponse({"error": _busy_detail("UI 走查"),
                             "run": _run_snapshot()}, status_code=409)
    s = _load_settings()
    label = "UI 走查 · " + (ctx["scope"] or ctx["url"][:60])
    cancel = _acquire_run("uiwalk", label=label, source=str(body.get("source") or ""))
    if cancel is None:
        return JSONResponse({"error": _busy_detail("UI 走查"),
                             "run": _run_snapshot()}, status_code=409)
    try:
        def _job():
            def _progress(stage, detail=""):
                _run_progress(cancel, stage=str(stage), stage_detail=str(detail)[:200])

            return uiwalk.run(ctx, s, progress=_progress)

        report = await run_in_threadpool(_job)
    except uiwalk.UiWalkError as e:
        event_log.log_event(
            "warn", "task", "UIWALK_FAILED", f"UI 走查未完成：{e}", module="uiwalk",
            ctx={"页面": ctx["url"][:100]},
            hint="补齐线上页面地址与 Figma 链接后重试。",
        )
        raise HTTPException(400, str(e))
    except Exception as e:                                    # noqa: BLE001
        import traceback as _tb
        event_log.log_event(
            "error", "task", "UIWALK_CRASH", f"UI 走查执行失败：{type(e).__name__}: {e}",
            module="uiwalk", ctx={"页面": ctx["url"][:100]},
            hint="查看原始详情里的堆栈；本次走查未写入任何文件。",
            detail=_tb.format_exc(),
        )
        raise HTTPException(500, f"UI 走查执行失败: {e}")
    finally:
        _release_run(cancel)

    report["id"] = report.get("id") or f"uiwalk-{datetime.now():%Y%m%d-%H%M%S}"
    await run_in_threadpool(uiwalk.save_report, report, _ui_dir())

    counts = report.get("counts") or {}
    if report.get("error"):
        event_log.log_event(
            "warn", "task", "UIWALK_FAILED",
            f"UI 走查未完成：{str(report.get('error'))[:180]}", module="uiwalk",
            trace=str(report.get("id") or ""),
            ctx={"页面": ctx["url"][:100], "走查项": counts.get("total", 0)},
            hint="按标题原因检查线上地址是否可访问 / 是否需要登录态后重试。",
        )
    else:
        event_log.log_event(
            "info", "task", "UIWALK_DONE",
            f"UI 走查完成：{report.get('summary') or ''}", module="uiwalk",
            trace=str(report.get("id") or ""),
            ctx={"页面": ctx["url"][:100],
                 "一致": counts.get("ok", 0), "偏差": counts.get("bad", 0),
                 "无法判断": counts.get("na", 0)},
        )
    return {"ok": not report.get("error"), "report": report}


@router.post("/api/uiwalk/ignore")
async def uiwalk_ignore(req: Request):
    """忽略 / 取消忽略某条走查项（落盘到最新报告）。"""
    body = await _body_json(req)
    if not isinstance(body, dict):
        body = {}
    item_id = str(body.get("item_id") or "").strip()
    if not item_id:
        raise HTTPException(400, "缺少 item_id")
    ignored = bool(body.get("ignored"))

    def _apply():
        with _IGNORE_LOCK:
            rep = uiwalk.load_latest(_ui_dir())
            if not rep:
                return None, False
            ok = uiwalk.set_ignored(rep, item_id, ignored)
            if ok:
                uiwalk.save_report(rep, _ui_dir())
            return rep, ok

    rep, ok = await run_in_threadpool(_apply)
    if rep is None:
        raise HTTPException(404, "还没有 UI 走查报告")
    if not ok:
        raise HTTPException(404, f"找不到走查项 {item_id}")
    return {"ok": True, "report": rep}


@router.get("/api/uiwalk/export")
async def uiwalk_export(id: str = Query("")):
    """导出最近一份走查报告（Markdown 附件：判定表 + 口径 + 证据图链接）。"""
    rep = await run_in_threadpool(uiwalk.load_latest, _ui_dir())
    if not rep:
        raise HTTPException(404, "还没有 UI 走查报告，先跑一次走查")
    if id and rep.get("id") and str(rep.get("id")) != id:
        raise HTTPException(404, "走查报告已更新，请刷新页面后重新导出")
    md = uiwalk.export_markdown(rep)
    return Response(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="uiwalk-report.md"'},
    )