# -*- coding: utf-8 -*-
"""事件日志：本机的错误与关键动作记录（`logs/events.jsonl`，一行一个事件）。

为什么单独一个模块
------------------
服务端原先只有 `print(...)` 打到控制台：进程重启、窗口关掉，报错就没了；
用户看到的只有界面上一句「请求失败」，没人知道是哪一步、哪条链路、同一个错误
出现了几次。这里把「报错事件 + 关键动作」落成一份可检索的 JSONL，供「日志」模块
读出来、按级别/来源/时间/链路筛选，也能导出整份给排查用。

四条红线
--------
1. **只落本机**：`logs/events.jsonl`，不上传、不发外网。
2. **写日志绝不影响主流程**：`log_event()` 对所有异常静默吞掉 —— 它是旁路能力，
   不能因为磁盘满、JSON 序列化失败把一次修复/问答搞挂。
3. **append-only**：只追加；坏行/坏文件跳过，绝不因一行坏数据读不出来。
   「清空」不是删文件内容：先把当前文件轮转备份成 `events.old.jsonl`，再截断。
4. **目录可用环境变量覆盖**（`LOG_DIR`）：自检用例起临时实例时指向临时目录，
   不会把测试事件写进真实日志。

事件形状（字段尽量短、缺省即省略）
----------------------------------
    {"id": "e-1a2b3c4d", "ts": "2026-12-25T09:04:12", "level": "error",
     "source": "ai", "code": "AI_TIMEOUT", "module": "chat", "trace": "chat-20261225-0904",
     "title": "…", "ctx": {"模型": "…"}, "hint": "建议怎么处理", "detail": "原始堆栈/响应体"}

- `level`：error / warn / info
- `source`：ai / task / chat / ones / figma / gate / apply / web / ui / browser / team / config / kb
- `code`：稳定的事件码（如 `AI_TIMEOUT` / `WEB_500`），同码可聚合
- `trace`：链路 id（一次会话 / 一次作业 / 一条工单），把同一链路上的事件串成时间线
- `module`：工作台模块名（reqdev / chat / defect …）
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 目录可由环境变量 LOG_DIR 覆盖（测试用临时目录），默认项目根 logs/
LOG_DIR = Path(os.environ.get("LOG_DIR") or (PROJECT_ROOT / "logs"))
LOG_DIR.mkdir(parents=True, exist_ok=True)
EVENTS_NAME = "events.jsonl"
BACKUP_NAME = "events.old.jsonl"

# 读文件的安全上限：单次只读末尾这么多字节（约 8 MB，够几万条事件），
# 防止文件长了以后一次读取把内存吃满。
_MAX_READ_BYTES = 8 * 1024 * 1024
# 一条事件最多写这么大（超了截断，而不是丢事件）
_MAX_LINE_CHARS = 24000
# 内存里最多保留多少条（读接口的上限）
MAX_EVENTS = 5000

LEVELS = ("error", "warn", "info")

SOURCE_LABELS = {
    "ai": "大模型",
    "task": "任务运行",
    "chat": "问答",
    "ones": "ONES",
    "figma": "Figma",
    "gate": "闸门",
    "apply": "采纳写入",
    "web": "服务端",
    "ui": "前端",
    "browser": "受控浏览器",
    "team": "长任务作业",
    "config": "配置",
    "kb": "知识沉淀",
}

MODULE_LABELS = {
    "reqdev": "Figma 转代码",
    "chat": "问答",
    "defect": "缺陷修复",
    "team": "长任务作业",
    "req": "需求开发",
    "stats": "统计",
    "config": "配置",
    "selftest": "自测",
    "apidebug": "接口联调",
    "codetest": "代码测试",
    "resources": "资源汇总",
    "extensions": "扩展能力",
    "logs": "日志",
}

_LOCK = threading.RLock()
# 一次 HTTP 请求里已经写过的事件列表（用于服务端 5xx 去重：具体失败点已经
# 记了一条带原因的事件时，中间件就不再补一条只有状态码的「WEB_500」）。
# 用 ContextVar 而不是线程变量：端点可能跑在线程池里，但 contextvars 会随
# run_in_threadpool 复制过去，列表对象是同一个。
_REQUEST_EVENTS: ContextVar = ContextVar("event_log_request_events", default=None)


@contextmanager
def capture_request():
    """在一次请求的范围内捕获「已经记了哪些事件」（见 web/urls.py event_capture）。"""
    bucket: List[Dict] = []
    tok = _REQUEST_EVENTS.set(bucket)
    try:
        yield bucket
    finally:
        _REQUEST_EVENTS.reset(tok)


# ---------------------------------------------------------------- 目录 / 路径
def set_dir(path) -> Path:
    """改写日志目录（自检用临时目录）。返回新目录，调用方不需要再 mkdir。"""
    global LOG_DIR
    LOG_DIR = Path(path)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    return LOG_DIR


def events_file() -> Path:
    return LOG_DIR / EVENTS_NAME


def backup_file() -> Path:
    return LOG_DIR / BACKUP_NAME


# ---------------------------------------------------------------- 写入
def _clean(v, limit: int) -> str:
    s = "" if v is None else str(v)
    s = s.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(s) > limit:
        s = s[: limit - 1] + "…"
    return s


def _clean_ctx(ctx) -> Dict[str, str]:
    if not isinstance(ctx, dict):
        return {}
    out: Dict[str, str] = {}
    for i, (k, v) in enumerate(ctx.items()):
        if i >= 24:
            break
        key = _clean(k, 40)
        if not key:
            continue
        out[key] = _clean(v, 400)
    return out


def _iso(ts: Optional[str] = None) -> str:
    if ts:
        return str(ts)
    return datetime.now().isoformat(timespec="seconds")


def _new_id() -> str:
    return "e-" + uuid.uuid4().hex[:10]


def log_event(level: str, source: str, code: str, title: str, *,
              module: str = "", trace: str = "", ctx: Optional[Dict] = None,
              hint: str = "", detail: str = "", ts: str = "", event_id: str = "") -> Optional[Dict]:
    """追加一条事件。返回写下的记录；任何失败都返回 None（绝不抛）。"""
    try:
        lv = str(level or "info").lower()
        if lv not in LEVELS:
            lv = "info"
        src = str(source or "web").strip().lower()[:24] or "web"
        rec: Dict = {
            "id": _clean(event_id, 40) or _new_id(),
            "ts": _iso(ts),
            "level": lv,
            "source": src,
            "code": _clean(code, 64) or "EVENT",
            "title": _clean(title, 300) or "(无标题)",
        }
        if module:
            rec["module"] = _clean(module, 30)
        if trace:
            rec["trace"] = _clean(trace, 80)
        # ctx / hint / detail 空的不写，文件更紧凑（界面本来就按缺省处理）
        c = _clean_ctx(ctx)
        if c:
            rec["ctx"] = c
        if hint:
            rec["hint"] = _clean(hint, 600)
        if detail:
            rec["detail"] = _clean(detail, 12000)
        line = json.dumps(rec, ensure_ascii=False)
        if len(line) > _MAX_LINE_CHARS:
            rec.pop("detail", None)
            line = json.dumps(rec, ensure_ascii=False)
        if len(line) > _MAX_LINE_CHARS:
            rec.pop("ctx", None)
            line = json.dumps(rec, ensure_ascii=False)
        with _LOCK:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            with events_file().open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        bucket = _REQUEST_EVENTS.get()
        if bucket is not None:
            bucket.append(rec)
        return rec
    except Exception:
        return None


def log_ai(source: str, code: str, title: str, **kw) -> Optional[Dict]:
    """语义糖：`source` 固定为 ai 时少写一个参数。"""
    return log_event("error", "ai", code, title, **kw)


# ---------------------------------------------------------------- 读取
_REQUIRED = ("ts", "level", "code", "title")


def _parse_line(line: str) -> Optional[Dict]:
    line = line.strip()
    if not line:
        return None
    try:
        rec = json.loads(line)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(rec, dict) or not all(k in rec for k in _REQUIRED):
        return None
    if rec.get("level") not in LEVELS:
        rec["level"] = "info"
    if not rec.get("id"):
        rec["id"] = _new_id()
    return rec


def read_events() -> List[Dict]:
    """按写入顺序（旧 → 新）读出全部可解析的事件；坏行跳过。"""
    path = events_file()
    if not path.is_file():
        return []
    try:
        with _LOCK:
            size = path.stat().st_size
            with path.open("rb") as f:
                if size > _MAX_READ_BYTES:
                    f.seek(size - _MAX_READ_BYTES)
                    raw = f.read()
                    # 截断后的第一行大概率是半行，丢掉
                    nl = raw.find(b"\n")
                    raw = raw[nl + 1:] if nl >= 0 else b""
                else:
                    raw = f.read()
        text = raw.decode("utf-8", errors="replace")
        out: List[Dict] = []
        for line in text.splitlines():
            rec = _parse_line(line)
            if rec:
                out.append(rec)
        if len(out) > MAX_EVENTS:
            out = out[-MAX_EVENTS:]
        return out
    except Exception:
        return []


def _ts_ms(rec: Dict) -> float:
    try:
        dt = datetime.fromisoformat(str(rec.get("ts") or ""))
        if dt.tzinfo is not None:
            dt = dt.astimezone().replace(tzinfo=None)
        return dt.timestamp() * 1000.0
    except Exception:
        return 0.0


def _since_ms(since: str) -> float:
    if not since:
        return 0.0
    try:
        dt = datetime.fromisoformat(str(since))
        if dt.tzinfo is not None:
            dt = dt.astimezone().replace(tzinfo=None)
        return dt.timestamp() * 1000.0
    except Exception:
        return 0.0


def list_events(limit: int = 1000, since: str = "") -> List[Dict]:
    """事件列表（新 → 旧）。

    - 不传 `since`：返回最近的 `limit` 条；
    - 传 `since`（ISO 时间）：只返回 `ts` 严格大于它的事件（增量轮询用），
      仍按新 → 旧排序，最多 `limit` 条。
    """
    evs = read_events()
    limit = max(1, min(int(limit or 1000), MAX_EVENTS))
    if since:
        cut = _since_ms(since)
        evs = [e for e in evs if _ts_ms(e) > cut]
    evs = sorted(evs, key=_ts_ms, reverse=True)
    return evs[:limit]


def summary(now: Optional[datetime] = None) -> Dict:
    """概览数字（按原型口径，全部基于整份日志，不受分页截断影响）。

    - err24：近 24 小时错误数（前端再扣掉被忽略的）
    - err_prev24：前 24 小时错误数（算环比）
    - warn24 / in24：近 24 小时警告数 / 事件总数
    - top_code / top_n：错误事件里出现最多的事件码
    - buckets：近 24 小时错误按小时分 24 桶（第 0 桶 = 24h 前，最后一桶 = 最近 1 小时）
    """
    evs = read_events()
    now = now or datetime.now()
    now_ms = now.timestamp() * 1000.0
    hour = 3600 * 1000.0
    day = 24 * hour
    err24 = err_prev = warn24 = in24 = 0
    buckets = [0] * 24
    by_code: Dict[str, int] = {}
    for e in evs:
        t = _ts_ms(e)
        lv = e.get("level")
        if lv == "error":
            code = str(e.get("code") or "")
            by_code[code] = by_code.get(code, 0) + 1
            if t >= now_ms - day:
                err24 += 1
                idx = int((t - (now_ms - day)) // hour)
                idx = 0 if idx < 0 else (23 if idx > 23 else idx)
                buckets[idx] += 1
            elif t >= now_ms - 2 * day:
                err_prev += 1
        if lv == "warn" and t >= now_ms - day:
            warn24 += 1
        if t >= now_ms - day:
            in24 += 1
    top_code, top_n = "", 0
    for code, n in by_code.items():
        if n > top_n:
            top_code, top_n = code, n
    return {
        "total": len(evs),
        "err24": err24,
        "err_prev24": err_prev,
        "warn24": warn24,
        "in24": in24,
        "top_code": top_code,
        "top_n": top_n,
        "buckets": buckets,
        "generated_at": now.isoformat(timespec="seconds"),
    }


def export_jsonl(events: Optional[List[Dict]] = None) -> str:
    """导出为 JSONL（新 → 旧），与入库形状一致。"""
    evs = events if events is not None else read_events()
    evs = sorted(evs, key=_ts_ms, reverse=True)
    lines = []
    for e in evs:
        o = {"ts": e.get("ts", ""), "level": e.get("level", "info"),
             "source": e.get("source", ""), "code": e.get("code", "")}
        for k in ("module", "trace", "title", "ctx", "hint", "detail"):
            if e.get(k):
                o[k] = e[k]
        lines.append(json.dumps(o, ensure_ascii=False))
    return ("\n".join(lines) + "\n") if lines else ""


def clear() -> Dict:
    """清空：先把当前文件轮转成 `events.old.jsonl`（只留最近一份备份），再截断。"""
    path, bak = events_file(), backup_file()
    with _LOCK:
        try:
            removed = len(read_events())
            if path.is_file() and path.stat().st_size > 0:
                try:
                    os.replace(str(path), str(bak))
                except OSError:
                    # Windows 上目标存在时 replace 可能失败：先删备份再试
                    try:
                        bak.unlink()
                    except OSError:
                        pass
                    os.replace(str(path), str(bak))
            path.touch()
            return {"ok": True, "removed": removed, "backup": str(bak)}
        except Exception as e:                                    # noqa: BLE001
            return {"ok": False, "removed": 0, "error": str(e)}


# ---------------------------------------------------------------- 语义糖：给业务代码用的小工具
_SLUG_RE = re.compile(r"[^0-9A-Za-z_-]+")


def new_trace(prefix: str) -> str:
    """生成链路 id，形如 `chat-20261225-0904`（与界面示例同款）。"""
    slug = _SLUG_RE.sub("", str(prefix or "run"))[:24] or "run"
    return f"{slug}-{time.strftime('%Y%m%d-%H%M')}"