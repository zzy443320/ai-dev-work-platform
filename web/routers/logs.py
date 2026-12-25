# -*- coding: utf-8 -*-
"""日志路由：读出 / 导出 / 清空事件日志，以及接收前端上报的报错。

数据源只有一个：`scripts/event_log.py` 写的 `logs/events.jsonl`（append-only）。
这里不新增存储，也不做服务端筛选 —— 筛选/搜索/链路串接全在前端对读到的
events 做，接口保持薄。

- `GET  /api/logs`           事件列表（新 → 旧）+ 概览数字；支持 `since` 增量轮询
- `GET  /api/logs/summary`   只要概览数字（顶栏/导航角标的轻量轮询）
- `POST /api/logs/client`    前端 window.onerror / unhandledrejection 上报
- `GET  /api/logs/export`    导出整份 JSONL（附件下载）
- `POST /api/logs/clear`     清空（轮转备份为 events.old.jsonl）

`/api/logs` 下的路径**不参与** `event_capture` 中间件（否则读日志失败会再写日志，
互相触发）。同源闸门照常生效。
"""
from datetime import datetime
from typing import Dict

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from scripts import event_log
from web.state import _body_json

router = APIRouter()


@router.get("/api/logs")
async def logs_list(limit: int = Query(1000, ge=1, le=5000),
                    since: str = Query("")):
    """事件列表（新 → 旧）。`since` 传上一批最新事件的 ts 即只取增量。"""
    events = await run_in_threadpool(event_log.list_events, limit, since)
    stats = await run_in_threadpool(event_log.summary)
    return {
        "events": events,
        "total": stats.get("total", 0),
        "stats": stats,
        "server_time": datetime.now().isoformat(timespec="seconds"),
    }


@router.get("/api/logs/summary")
async def logs_summary():
    """只要概览数字（顶栏/导航角标用，读文件很轻）。"""
    stats = await run_in_threadpool(event_log.summary)
    return {"stats": stats, "server_time": datetime.now().isoformat(timespec="seconds")}


@router.post("/api/logs/client")
async def logs_client_report(req: Request):
    """前端报错上报（window.onerror / unhandledrejection / Vue errorHandler）。

    输入全部按「不可信」处理：字段截断、source 固定 ui、level 只认三档。
    """
    try:
        body = await _body_json(req)
    except Exception:
        body = {}
    if not isinstance(body, dict):
        return JSONResponse({"error": "上报内容必须是 JSON 对象"}, status_code=400)
    title = str(body.get("title") or body.get("message") or "").strip()
    if not title:
        return {"ok": False, "error": "缺少 title"}
    level = str(body.get("level") or "error").lower()
    if level not in event_log.LEVELS:
        level = "error"
    code = str(body.get("code") or "UI_ERROR").strip().upper()[:48] or "UI_ERROR"
    ctx = body.get("ctx") if isinstance(body.get("ctx"), dict) else {}
    # 页面位置始终由服务端补一份，至少知道是哪一页报的
    clean_ctx: Dict[str, str] = {}
    for i, (k, v) in enumerate(ctx.items()):
        if i >= 12:
            break
        clean_ctx[str(k)[:40]] = str(v)[:300]
    rec = await run_in_threadpool(
        event_log.log_event, level, "ui", code, title,
        module=str(body.get("module") or "")[:30],
        trace=str(body.get("trace") or "")[:80],
        ctx=clean_ctx,
        detail=str(body.get("detail") or "")[:12000],
    )
    return {"ok": bool(rec), "id": (rec or {}).get("id", "")}


@router.get("/api/logs/export")
async def logs_export():
    """导出整份 JSONL（浏览器直接下载）。文件名带日期，方便归档。"""
    text = await run_in_threadpool(event_log.export_jsonl)
    stamp = datetime.now().strftime("%Y%m%d")
    return Response(
        content=text,
        media_type="application/x-ndjson; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="events-{stamp}.jsonl"'},
    )


@router.post("/api/logs/clear")
async def logs_clear():
    """清空事件日志：当前文件轮转备份为 `events.old.jsonl` 后截断。"""
    result = await run_in_threadpool(event_log.clear)
    return JSONResponse(result, status_code=200 if result.get("ok") else 500)