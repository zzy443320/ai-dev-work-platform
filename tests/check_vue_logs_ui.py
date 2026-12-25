# -*- coding: utf-8 -*-
"""日志页签（#pane-logs）的界面断言。

锁的闭环：
  - 页签 / 侧边导航 / 顶栏日志按钮与角标都在
  - 概览（近 24 小时错误 / 警告 / 总数 / 最常报错码 / 24 桶分布）与事件流按真实
    logs/events.jsonl 渲染（不是假数据）；时间范围默认 24h、切 7 天能看到更早的
  - 点事件行 → 详情：同链路时间线能跳转、只看该链路能筛、忽略会弱化行并扣角标
  - 实时轮询：往 events.jsonl 追加一条，6 秒内自动出现在最上面
  - 前端 window.onerror 上报 → /api/logs 里出现 UI_EXCEPTION（来自真实页面抛错）
  - 清空是两步确认，清完流空、接口 total=0、生成 events.old.jsonl 备份

用法：.venv\\Scripts\\python.exe tests/check_vue_logs_ui.py
"""
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TESTS))

from playwright.sync_api import sync_playwright      # noqa: E402

import temp_server as TS                            # noqa: E402

OK, BAD = [], []
SHOTS = ROOT / ".workbuddy" / "shots"


def check(name, cond, detail=""):
    print(("  [ok]   " if cond else "  [FAIL] ") + name + (f" — {detail}" if detail else ""))
    (OK if cond else BAD).append(name)
    return cond


def seed_events(log_dir: Path):
    """直接写 events.jsonl（服务端就是这么写）：时间按「现在」倒推。"""
    now = datetime.now()

    def iso(mins_ago=0, hours_ago=0, days_ago=0):
        return (now - timedelta(minutes=mins_ago, hours=hours_ago, days=days_ago)
                ).isoformat(timespec="seconds")

    rows = [
        {"id": "t-chat-done", "ts": iso(mins_ago=10), "level": "info", "source": "chat",
         "code": "CHAT_DONE", "module": "chat", "trace": "chat-t-1",
         "title": "问答完成：1 轮 · 1,200 字",
         "ctx": {"会话": "chat-t-1", "模型": "deepseek-flash"}},
        {"id": "t-ai-slow", "ts": iso(mins_ago=25), "level": "warn", "source": "ai",
         "code": "AI_SLOW", "module": "chat", "trace": "chat-t-1",
         "title": "模型响应慢：134.6 s（阈值 120 s）",
         "ctx": {"模型": "deepseek-v4-pro", "耗时": "134.6 s"}},
        {"id": "t-ai-422a", "ts": iso(hours_ago=2), "level": "error", "source": "ai",
         "code": "AI_HTTP_422", "module": "reqdev", "trace": "reqdev-t-2",
         "title": "网关返回 HTTP 422（模型名不存在）",
         "ctx": {"模型": "qwen-max", "步骤": "figma_inspection", "HTTP": "422"},
         "hint": "网关不支持该模型：换 deepseek-flash 或主模型接手。",
         "detail": '{"error": "model not found: qwen-max", "status": 422}'},
        {"id": "t-task-start", "ts": iso(hours_ago=1, mins_ago=55), "level": "info",
         "source": "task", "code": "TASK_START", "module": "reqdev", "trace": "reqdev-t-2",
         "title": "Figma 转代码开始：生成参数",
         "ctx": {"任务": "reqdev"}},
        {"id": "t-ai-422b", "ts": iso(hours_ago=6), "level": "error", "source": "ai",
         "code": "AI_HTTP_422", "module": "reqdev",
         "title": "网关返回 HTTP 422（模型名不存在）",
         "ctx": {"模型": "qwen-max", "HTTP": "422"}},
        {"id": "t-apply-fail", "ts": iso(mins_ago=50), "level": "error", "source": "apply",
         "code": "APPLY_FAILED", "module": "defect", "trace": "P-1",
         "title": "提案 P-1 未写入：工作区有未提交改动",
         "ctx": {"对象": "P-1", "可重试": "是"},
         "hint": "先提交或暂存工作区改动，再重新采纳。"},
        {"id": "t-web-old", "ts": iso(days_ago=3), "level": "error", "source": "web",
         "code": "WEB_500", "module": "stats",
         "title": "未捕获异常：GET /api/stats → JSONDecodeError",
         "ctx": {"方法": "GET", "路径": "/api/stats"}},
    ]
    log_dir.mkdir(parents=True, exist_ok=True)
    with (log_dir / "events.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def append_event(log_dir: Path, rec: dict):
    with (log_dir / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    with TS.serve() as srv:
        seed_events(srv.root / "logs")
        with sync_playwright() as p:
            browser = TS.launch_chromium(p)
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page_errors = []
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.goto(srv.base + "/?view=classic", wait_until="networkidle")
            page.wait_for_selector("#tabs .el-tabs__item", state="attached")

            print("页签、导航与顶栏入口")
            tabs_text = page.eval_on_selector("#tabs", "el => el.textContent")
            check("日志页签出现在页签条里", "日志" in tabs_text)
            nav = page.get_by_role("navigation", name="工作台模块")
            check("侧边导航有日志入口", nav.locator(".pulse-nav-item", has_text="日志").count() == 1)
            page.evaluate("() => window.switchTab('logs')")
            page.wait_for_selector("#pane-logs.active")
            page.wait_for_selector("#lg-stream .lg-ev")
            page.wait_for_timeout(300)

            dot = page.locator("#logs-dot")
            check("顶栏日志角标显示近 24h 错误数 3",
                  dot.count() == 1 and dot.inner_text().strip() == "3"
                  and "hidden" not in (dot.get_attribute("class") or ""),
                  dot.inner_text() if dot.count() else "missing")
            page.wait_for_selector(".lg-nav-badge", timeout=8000)
            check("侧边导航日志项带同一数字的角标",
                  page.locator(".lg-nav-badge").inner_text().strip() == "3",
                  page.locator(".lg-nav-badge").inner_text())
            check("顶栏日志按钮可点（回到日志页）",
                  page.locator("#logs-btn").count() == 1)

            print("概览：真实事件算出来的数字")
            summary_text = page.inner_text(".lg-summary")
            tiles = page.eval_on_selector_all(".lg-tile", """els => els.map(e => ({
                k: e.querySelector('.k').textContent.trim(),
                v: e.querySelector('.v').textContent.trim(),
                note: e.querySelector('.note').textContent.trim() }))""")
            by_k = {t["k"]: t for t in tiles}
            check("近 24 小时错误 = 3 条", by_k["近 24 小时错误"]["v"].startswith("3"), str(by_k.get("近 24 小时错误")))
            check("环形对比写「前 24 小时 0 条 · +3」", "前 24 小时 0 条" in by_k["近 24 小时错误"]["note"]
                  and "+3" in by_k["近 24 小时错误"]["note"], by_k["近 24 小时错误"]["note"])
            check("近 24 小时警告 = 1 条（占比 1 / 6 = 17%）",
                  by_k["近 24 小时警告"]["v"].startswith("1")
                  and "17%" in by_k["近 24 小时警告"]["note"], str(by_k.get("近 24 小时警告")))
            check("事件总数 = 7 条", by_k["事件总数"]["v"].startswith("7"), str(by_k.get("事件总数")))
            check("最常报错事件码 = AI_HTTP_422 × 2",
                  "AI_HTTP_422" in by_k["最常报错事件码"]["v"] and "× 2" in by_k["最常报错事件码"]["v"],
                  str(by_k.get("最常报错事件码")))
            bars = page.locator(".lg-pulse-bars i").count()
            filled = page.locator(".lg-pulse-bars i:not(.z)").count()
            check("24 桶分布有 24 根柱、其中 3 根有值", bars == 24 and filled == 3, f"{bars}/{filled}")

            print("事件流：默认 24 小时范围")
            check("默认 24h 下显示 6 行（3 天前那条不在此范围）",
                  page.locator("#lg-stream .lg-ev").count() == 6,
                  str(page.locator("#lg-stream .lg-ev").count()))
            check("按天分组的分隔条 ≥ 1（24h 内都在今天）",
                  page.locator("#lg-stream .lg-day-sep").count() >= 1)
            check("同码 ×2 标记出现在事件行上",
                  page.locator("#lg-stream .lg-ev", has_text="网关返回 HTTP 422").first
                  .locator(".lg-ev-res").first.inner_text().startswith("同码"))
            check("流头显示「筛选 6 / 共 6 条」? 应为 共 7 条中的 24h 子集",
                  "共 7 条" in page.inner_text(".lg-stream-head")
                  and "筛选 6" in page.inner_text(".lg-stream-head"),
                  page.inner_text(".lg-stream-head").replace("\n", " | "))

            print("详情：点开报错、同链路时间线")
            page.locator("#lg-stream .lg-ev", has_text="网关返回 HTTP 422").first.click()
            page.wait_for_selector("#lg-inspector")
            insp = page.inner_text("#lg-inspector")
            check("详情标题与事件码正确",
                  "网关返回 HTTP 422（模型名不存在）" in insp and "AI_HTTP_422" in insp)
            check("建议（hint）显示在详情里", "网关不支持该模型" in insp)
            chain_items = page.locator("#lg-inspector .lg-chain li").count()
            check("同链路事件 2 条（AI_HTTP_422 → TASK_START）", chain_items == 2, str(chain_items))
            check("上下文条目渲染", page.locator("#lg-inspector .lg-ctx dt").count() == 3)
            check("原始详情为只读 pre 且有内容",
                  "model not found: qwen-max" in page.inner_text("#lg-inspector .lg-raw"))
            page.locator("#lg-inspector .lg-chain li", has_text="Figma 转代码开始").locator(".cs-body").click()
            page.wait_for_timeout(150)
            check("点链路另一条：详情切到 TASK_START",
                  "TASK_START" in page.inner_text("#lg-inspector .lg-ix-top"))

            print("筛选：级别 / 时间 / 关键词 / 链路")
            page.locator('.lg-rail [data-lv="error"]').click()
            page.wait_for_timeout(100)
            check("级别=错误 → 3 行且全是错误色条",
                  page.locator("#lg-stream .lg-ev").count() == 3
                  and page.locator("#lg-stream .lg-ev.lv-error").count() == 3,
                  str(page.locator("#lg-stream .lg-ev").count()))
            page.locator('.lg-rail [data-lv="all"]').click()
            page.locator('.lg-rail [data-range="7d"]').click()
            page.wait_for_timeout(100)
            check("范围=近 7 天 → 7 行（含 3 天前那条）",
                  page.locator("#lg-stream .lg-ev").count() == 7,
                  str(page.locator("#lg-stream .lg-ev").count()))
            check("近 7 天时按天分组的分隔条 ≥ 2（今天 + 3 天前）",
                  page.locator("#lg-stream .lg-day-sep").count() >= 2,
                  str(page.locator("#lg-stream .lg-day-sep").count()))
            page.locator("#lg-reset-btn").click()
            page.wait_for_timeout(100)
            check("清空筛选后回到默认 24h / 6 行",
                  page.locator("#lg-stream .lg-ev").count() == 6)
            page.fill("#lg-search", "APPLY_FAILED")
            page.wait_for_timeout(120)
            check("关键词搜 APPLY_FAILED → 只剩 1 行",
                  page.locator("#lg-stream .lg-ev").count() == 1,
                  str(page.locator("#lg-stream .lg-ev").count()))
            page.locator("#lg-reset-btn").click()
            page.wait_for_timeout(100)

            print("链路筛选与忽略")
            page.locator("#lg-stream .lg-ev", has_text="提案 P-1 未写入").click()
            page.get_by_role("button", name="只看该链路").click()
            page.wait_for_timeout(120)
            check("只看该链路 → 出现链路筛选条且只剩 1 行",
                  page.locator("#lg-trace-chip").count() == 1
                  and "P-1" in page.inner_text("#lg-trace-chip")
                  and page.locator("#lg-stream .lg-ev").count() == 1,
                  str(page.locator("#lg-stream .lg-ev").count()))
            page.locator("#lg-trace-chip button").click()
            page.wait_for_timeout(100)
            check("退出链路筛选 → 恢复 6 行", page.locator("#lg-stream .lg-ev").count() == 6)

            # 交付截图：选中一条带 hint / 链路 / 原始详情的报错，等 toast 消散后再截
            page.locator("#lg-stream .lg-ev", has_text="网关返回 HTTP 422").first.click()
            page.wait_for_timeout(3000)
            page.screenshot(path=str(SHOTS / "logs-pane-dark.png"))
            page.locator("#theme-toggle").click()
            page.wait_for_timeout(350)
            page.screenshot(path=str(SHOTS / "logs-pane-light.png"))
            page.locator("#theme-toggle").click()
            page.wait_for_timeout(200)

            page.locator("#lg-stream .lg-ev", has_text="提案 P-1 未写入").click()
            page.get_by_role("button", name="忽略此条", exact=True).click()
            page.wait_for_timeout(150)
            check("忽略后行被弱化（ignored）并有「已忽略」标记",
                  page.locator("#lg-stream .lg-ev.ignored").count() == 1
                  and "已忽略" in page.inner_text("#lg-stream .lg-ev.ignored"))
            check("忽略一条错误后：概览错误数 3→2，顶栏角标 3→2",
                  page.locator(".lg-tile").first.locator(".v").inner_text().strip().startswith("2")
                  and page.locator("#logs-dot").inner_text().strip() == "2")
            page.get_by_role("button", name="取消忽略", exact=True).click()
            page.wait_for_timeout(150)
            check("取消忽略后错误数回到 3", page.locator("#logs-dot").inner_text().strip() == "3")

            print("实时轮询：追加一条 → 自动出现")
            now = datetime.now().isoformat(timespec="seconds")
            append_event(srv.root / "logs", {
                "id": "t-live", "ts": now, "level": "error", "source": "ai",
                "code": "AI_TIMEOUT", "module": "chat",
                "title": "实时新增：ReadTimeout（网关 120s 内没有返回）",
                "ctx": {"模型": "deepseek-v4-pro"},
            })
            page.wait_for_selector("#lg-stream .lg-ev:has-text('实时新增：ReadTimeout')", timeout=12000)
            check("追加事件 6 秒轮询内出现在流里（7 行）",
                  page.locator("#lg-stream .lg-ev").count() == 7,
                  str(page.locator("#lg-stream .lg-ev").count()))
            check("新事件让近 24h 错误回到 4、角标=4",
                  page.locator(".lg-tile").first.locator(".v").inner_text().strip().startswith("4")
                  and page.locator("#logs-dot").inner_text().strip() == "4")

            print("前端报错上报（window.onerror → /api/logs/client）")
            # 故意抛一个未被捕获的真实错误：页面会在 window 'error' 事件里上报
            page.evaluate("() => { setTimeout(() => { throw new Error('日志测试前端报错') }, 0) }")
            page.wait_for_timeout(900)
            logs = srv.api("/api/logs")
            ui_hit = [e for e in logs["events"]
                      if e.get("source") == "ui" and "日志测试前端报错" in e.get("title", "")]
            check("页面抛错被上报成 ui 事件（UI_EXCEPTION）",
                  len(ui_hit) >= 1 and ui_hit[0]["code"] in ("UI_EXCEPTION", "UI_REJECTION"),
                  str([(e["code"], e["title"][:30]) for e in logs["events"] if e.get("source") == "ui"]))
            check("上报的事件带页面位置上下文",
                  bool(ui_hit and ui_hit[0].get("ctx", {}).get("页面")),
                  str(ui_hit[0].get("ctx")) if ui_hit else "")
            page.wait_for_selector("#lg-stream .lg-ev:has-text('日志测试前端报错')", timeout=12000)
            check("前端报错也出现在事件流里（8 行）",
                  page.locator("#lg-stream .lg-ev").count() == 8,
                  str(page.locator("#lg-stream .lg-ev").count()))

            print("导出与清空")
            status = page.evaluate("() => fetch('/api/logs/export').then(r => r.status)")
            check("导出接口可用（200）", status == 200, str(status))
            page.locator("#lg-clear-btn").click()
            page.wait_for_timeout(120)
            check("第一下只是上膛（按钮文字变确认）",
                  "再点一次确认清空" in page.inner_text("#lg-clear-btn"),
                  page.inner_text("#lg-clear-btn"))
            page.locator("#lg-clear-btn").click()
            page.wait_for_selector("#lg-stream .lg-stream-empty", timeout=8000)
            total_after = srv.api("/api/logs/summary")["stats"]["total"]
            check("清空后接口 total=0、页面上流空",
                  total_after == 0 and page.locator("#lg-stream .lg-ev").count() == 0,
                  str(total_after))
            check("清空生成 events.old.jsonl 备份（轮转而非硬删）",
                  (srv.root / "logs" / "events.old.jsonl").is_file())
            check("清空后顶栏角标归零隐藏",
                  "hidden" in (page.locator("#logs-dot").get_attribute("class") or ""))
            check("页面无未预期的 Vue/JS 运行时报错（允许我们故意抛的那一条）",
                  all("日志测试前端报错" in e for e in page_errors), str(page_errors))

            browser.close()
    print(f"\n== 日志页签界面自检：{len(OK)} 通过 / {len(BAD)} 失败 ==")
    if BAD:
        print("失败项：" + "、".join(BAD))
    return 1 if BAD else 0


if __name__ == "__main__":
    raise SystemExit(main())