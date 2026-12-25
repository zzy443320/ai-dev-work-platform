# -*- coding: utf-8 -*-
"""事件日志（logs/events.jsonl）与 /api/logs/* 的回归用例。

覆盖三块：
  1. 内核（scripts/event_log.py）：追加 / 坏行跳过 / 增量 since / 概览统计 /
     导出 / 清空轮转备份 / 截断 —— 不联网、不调模型；
  2. 埋点语义糖：AIError → 稳定事件码 + 链路/模块归属（用 usage.task 上下文）；
  3. 接口（临时实例）：/api/logs、/api/logs/summary、/api/logs/client 上报、
     /api/logs/export 下载头、/api/logs/clear，以及跨源 403 会被记成事件。

用法：.venv\\Scripts\\python.exe tests/check_event_log.py
"""
import json
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TESTS))

from scripts import event_log            # noqa: E402
import temp_server as TS                 # noqa: E402

OK, BAD = [], []


def check(name, cond, detail=""):
    print(("  [ok]   " if cond else "  [FAIL] ") + name + (f" — {detail}" if detail else ""))
    (OK if cond else BAD).append(name)
    return cond


def _iso(dt):
    return dt.isoformat(timespec="seconds")


def test_core():
    print("\n[1] 内核：追加 / 读取 / 增量 / 概览 / 导出 / 清空")
    tmp = Path(tempfile.mkdtemp(prefix="evlog-"))
    old = event_log.LOG_DIR
    event_log.set_dir(tmp)

    # 1) 追加 + 字段
    rec = event_log.log_event("error", "web", "WEB_500", "未捕获异常：GET /api/x → Boom",
                              module="chat", trace="t-1",
                              ctx={"方法": "GET", "路径": "/api/x"}, hint="看堆栈",
                              detail="Traceback ...")
    check("log_event 返回记录并带上 id", bool(rec and rec.get("id") and rec.get("ts")))
    saved = json.loads((tmp / "events.jsonl").read_text(encoding="utf-8").splitlines()[0])
    check("写入的 JSONL 字段齐全",
          saved["level"] == "error" and saved["source"] == "web"
          and saved["code"] == "WEB_500" and saved["module"] == "chat"
          and saved["trace"] == "t-1" and saved["ctx"]["方法"] == "GET"
          and saved["hint"] == "看堆栈" and "Traceback" in saved["detail"])
    check("ctx/hint/detail 缺省时不写空键",
          "ctx" not in event_log.log_event("info", "task", "T", "t") and
          "hint" not in json.loads((tmp / "events.jsonl").read_text(encoding="utf-8").splitlines()[-1]))

    # 2) 坏行跳过 + 级别兜底
    with (tmp / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write("not json at all\n")
        f.write(json.dumps({"ts": _iso(datetime.now()), "level": "bogus",
                            "code": "X", "title": "bad level"}) + "\n")
        f.write(json.dumps({"ts": _iso(datetime.now()), "level": "info"}) + "\n")  # 缺 title
    evs = event_log.read_events()
    check("坏行/缺字段行被跳过，可解析行全部读出", len(evs) == 3, str(len(evs)))
    check("未知级别兜底为 info", evs[1]["level"] == "info", evs[1]["level"])

    # 3) 概览：近 24h / 前 24h / 分桶 / 最常报错码
    now = datetime.now()
    event_log.set_dir(tmp / "sum")
    event_log.log_event("error", "ai", "AI_TIMEOUT", "超时 1", ts=_iso(now - timedelta(hours=2)))
    event_log.log_event("error", "ai", "AI_TIMEOUT", "超时 2", ts=_iso(now - timedelta(hours=3)))
    event_log.log_event("error", "web", "WEB_500", "昨天错误", ts=_iso(now - timedelta(hours=30)))
    event_log.log_event("warn", "ai", "AI_SLOW", "慢", ts=_iso(now - timedelta(minutes=10)))
    event_log.log_event("info", "task", "TASK_DONE", "完成", ts=_iso(now - timedelta(hours=1)))
    st = event_log.summary(now=now)
    check("err24=2 / err_prev24=1 / warn24=1 / in24=4",
          (st["err24"], st["err_prev24"], st["warn24"], st["in24"]) == (2, 1, 1, 4),
          str({k: st[k] for k in ("err24", "err_prev24", "warn24", "in24")}))
    check("最常报错码 AI_TIMEOUT × 2", (st["top_code"], st["top_n"]) == ("AI_TIMEOUT", 2),
          f"{st['top_code']}×{st['top_n']}")
    check("分桶 24 个且总数=err24", len(st["buckets"]) == 24 and sum(st["buckets"]) == 2,
          f"len={len(st['buckets'])} sum={sum(st['buckets'])}")
    check("文件总条数=5", st["total"] == 5, str(st["total"]))

    # 4) 列表：新→旧 / limit / since 增量
    lst = event_log.list_events(limit=10)
    check("列表按时间新→旧", [e["code"] for e in lst][0] in ("AI_SLOW", "TASK_DONE"),
          str([e["code"] for e in lst]))
    check("limit 生效", len(event_log.list_events(limit=2)) == 2)
    cut = _iso(now - timedelta(hours=1, minutes=30))
    inc = event_log.list_events(limit=10, since=cut)
    check("since 只返回更新的事件（2 条：慢 + 完成）",
          {e["code"] for e in inc} == {"AI_SLOW", "TASK_DONE"}, str([e["code"] for e in inc]))

    # 5) 导出
    lines = [json.loads(x) for x in event_log.export_jsonl().splitlines() if x.strip()]
    check("导出 JSONL 行数=5 且新→旧", len(lines) == 5 and lines[0]["ts"] >= lines[-1]["ts"])
    check("导出形状含 ts/level/source/code/title",
          all(k in lines[0] for k in ("ts", "level", "source", "code", "title")))

    # 6) 清空：轮转备份 + 截断
    res = event_log.clear()
    check("clear 轮转备份并报告条数",
          res.get("ok") and res.get("removed") == 5 and (tmp / "sum" / "events.old.jsonl").is_file(),
          str(res))
    check("清空后主文件为空、备份仍可读到 5 条",
          event_log.list_events(limit=10) == [] and
          len((tmp / "sum" / "events.old.jsonl").read_text(encoding="utf-8").splitlines()) == 5)

    # 7) 截断：超长字段收口，不丢事件
    event_log.set_dir(tmp / "trunc")
    event_log.log_event("error", "web", "BIG", "x" * 500, detail="y" * 30000)
    e = event_log.list_events(limit=1)[0]
    check("超长标题被截断（≤300）", len(e["title"]) <= 300, str(len(e["title"])))
    check("超长详情被截断（≤12000）", len(e.get("detail", "")) <= 12000, str(len(e.get("detail", ""))))

    event_log.set_dir(old)


def test_ai_hook():
    print("\n[2] 埋点语义：AIError → 事件码 + 链路/模块归属")
    tmp = Path(tempfile.mkdtemp(prefix="evlog-ai-"))
    old = event_log.LOG_DIR
    event_log.set_dir(tmp)
    from scripts import usage
    from scripts.ai_model import AIModel, _log_ai_failure, ai_error_code
    from scripts.ai_providers import AIError

    e = AIError("网关返回 HTTP 422", status=422, kind="http", url="http://x")
    check("http → AI_HTTP_422", ai_error_code(e) == "AI_HTTP_422", ai_error_code(e))
    check("timeout → AI_TIMEOUT",
          ai_error_code(AIError("超时", kind="timeout")) == "AI_TIMEOUT")
    check("parse+为空 → AI_EMPTY_RESPONSE",
          ai_error_code(AIError("响应里的目标字段为空（…）", kind="parse")) == "AI_EMPTY_RESPONSE")

    model = AIModel({"model": "deepseek-v4-pro", "provider": "openai",
                     "api_key": "k", "mock": False}, model="deepseek-v4-pro",
                    api_key="k", provider="openai")
    with usage.task("chat", run_id="chat-20261225-0904", title="测试会话", step="chat"):
        _log_ai_failure(model, e, step="chat", attempt=2)
    ev = event_log.list_events(limit=1)[0]
    check("事件码 / module / trace 正确",
          ev["code"] == "AI_HTTP_422" and ev["module"] == "chat"
          and ev["trace"] == "chat-20261225-0904",
          f"{ev['code']} {ev.get('module')} {ev.get('trace')}")
    check("上下文含模型/步骤/HTTP/尝试",
          ev["ctx"].get("模型") == "deepseek-v4-pro" and ev["ctx"].get("HTTP") == "422"
          and ev["ctx"].get("尝试") == "第 2 次", str(ev["ctx"]))
    check("detail 是 AIError.to_dict 的 JSON", "422" in ev["detail"] and "kind" in ev["detail"])
    event_log.set_dir(old)


def _get(base, path, headers=None, timeout=10):
    req = urllib.request.Request(base + path, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.headers, r.read().decode("utf-8", "replace")


def _post(base, path, payload=None, headers=None, timeout=10):
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(base + path, data=data, method="POST",
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def test_api():
    print("\n[3] 接口：/api/logs · client 上报 · 导出 · 清空 · 403 入日志")
    with TS.serve() as srv:
        # 初始：空日志也能正常读（不报错）
        st, _, body = _get(srv.base, "/api/logs")
        j = json.loads(body)
        check("初始 /api/logs 返回空列表与 stats", st == 200 and j["events"] == []
              and j["stats"]["total"] == 0, f"{st} {j.get('total')}")
        st, _, body = _get(srv.base, "/api/logs/summary")
        check("/api/logs/summary 只给 stats", st == 200 and set(json.loads(body)) >= {"stats"})

        # 客户端上报：层级/来源由服务端兜底
        st, body = _post(srv.base, "/api/logs/client", {
            "level": "fatal", "code": "ui_exception", "title": "x is not defined",
            "module": "chat", "ctx": {"页面": "/?view=classic", "行": 3},
            "detail": "ReferenceError: x is not defined",
        })
        res = json.loads(body)
        check("client 上报成功并返回事件 id", st == 200 and res.get("ok") and res.get("id"), body)
        st, _, body = _get(srv.base, "/api/logs")
        ev = json.loads(body)["events"][0]
        check("上报事件的 level 兜底 error / source 固定 ui / code 大写",
              ev["level"] == "error" and ev["source"] == "ui" and ev["code"] == "UI_EXCEPTION",
              f"{ev['level']} {ev['source']} {ev['code']}")
        check("上报携带的上下文保留", ev["ctx"].get("页面") == "/?view=classic"
              and str(ev["ctx"].get("行")) == "3", str(ev.get("ctx")))

        st, body = _post(srv.base, "/api/logs/client", {"title": ""})
        check("缺 title 的上报被拒", st == 200 and json.loads(body).get("ok") is False, body)

        # 跨源 403 会被记成事件（同源闸门拒绝 → 日志页可见）
        try:
            _get(srv.base, "/api/logs", headers={"Origin": "http://evil.test"})
            code = 200
        except urllib.error.HTTPError as e:
            code = e.code
        check("跨源请求返回 403", code == 403, str(code))
        st, _, body = _get(srv.base, "/api/logs")
        codes = [e["code"] for e in json.loads(body)["events"]]
        check("403 被记成 WEB_403_ORIGIN 事件", "WEB_403_ORIGIN" in codes, str(codes))

        # 导出
        st, headers, body = _get(srv.base, "/api/logs/export")
        cd = headers.get("Content-Disposition", "")
        check("导出是 JSONL 附件（带日期文件名）",
              st == 200 and "attachment" in cd and "events-" in cd and ".jsonl" in cd,
              cd)
        check("导出正文行数与日志条数一致",
              len([x for x in body.splitlines() if x.strip()])
              == len(json.loads(_get(srv.base, "/api/logs")[2])["events"]),
              str(len(body.splitlines())))

        # 清空：轮转备份
        st, body = _post(srv.base, "/api/logs/clear")
        r = json.loads(body)
        check("清空成功且备份文件生成",
              st == 200 and r.get("ok") and (srv.root / "logs" / "events.old.jsonl").is_file()
              and (srv.root / "logs" / "events.jsonl").is_file(), body)
        st, _, body = _get(srv.base, "/api/logs")
        check("清空后列表为空", json.loads(body)["events"] == [])


def main():
    test_core()
    test_ai_hook()
    test_api()
    print(f"\n== 事件日志回归：{len(OK)} 通过 / {len(BAD)} 失败 ==")
    if BAD:
        print("失败项：" + "、".join(BAD))
    return 1 if BAD else 0


if __name__ == "__main__":
    raise SystemExit(main())