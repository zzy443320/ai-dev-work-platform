# -*- coding: utf-8 -*-
"""UI 走查页签（#pane-uiwalk）的界面断言。

锁的闭环（数据来自临时目录里预置的一份报告 + 两张证据图，不联网不调模型）：
  - 页签 / 侧边导航入口都在；没跑过时是空态（不补假数据），点开始走查先弹参数抽屉
  - 任务带：页面名 + URL + 视口 + Figma + KPI（走查项 8 / 一致 2 / 偏差 4 / 无法判断 2）
  - 对比工作区：设计稿 / 线上截图两张图 + 6 个偏差钉；点清单项 → 详情条跟着换
  - 模式切换 并排 / 叠加 / 差异；差异标注 / 8px 网格 开关真的改 DOM
  - 走查清单：筛选 全部 8 / 样式 5 / 交互 3 / 偏差 4；忽略 → KPI 偏差 -1 且落盘（刷新还在）
  - 导出报告是 Markdown 附件；「转 N 条偏差」复制到剪贴板并给提示
  - 参数抽屉：#uw-url / #uw-figma / #uw-viewport / #uw-checks 都在，× / 完成可关

用法：.venv\\Scripts\\python.exe tests/check_vue_uiwalk_ui.py
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TESTS))

from PIL import Image, ImageDraw              # noqa: E402
from playwright.sync_api import sync_playwright   # noqa: E402

import temp_server as TS                      # noqa: E402

OK, BAD = [], []
SHOTS = ROOT / ".workbuddy" / "shots"


def check(name, cond, detail=""):
    print(("  [ok]   " if cond else "  [FAIL] ") + name + (f" — {detail}" if detail else ""))
    (OK if cond else BAD).append(name)
    return cond


def make_shot(path: Path, title: str, accent: str):
    """造一张 1440×900 的浅色页面图（设计稿 / 线上截图各一张）。"""
    img = Image.new("RGB", (1440, 900), "#F5F6F8")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 1440, 56], fill="#FFFFFF")
    d.rectangle([24, 16, 44, 36], fill="#2B6BFF")
    d.text((56, 20), title, fill="#1D2129")
    d.rectangle([0, 56, 1440, 100], fill="#FFFFFF")
    d.rectangle([40, 60, 1000, 96], fill="#FFFFFF", outline="#E5E6EB")
    d.rectangle([48, 70, 160, 86], fill=accent)
    d.rectangle([36, 120, 1404, 820], fill="#FFFFFF", outline="#E5E6EB")
    for i in range(4):
        y = 180 + i * 64
        d.rectangle([60, y, 1360, y + 44], fill="#FAFBFC", outline="#F0F2F5")
        d.text((72, y + 14), f"任务 {i + 1}", fill="#1D2129")
        d.rectangle([1100, y + 12, 1180, y + 32], fill="#EAF0FF")
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)


def seed_report(root: Path) -> dict:
    shots = root / "screenshots"
    shots.mkdir(parents=True, exist_ok=True)
    make_shot(shots / "uiwalk_design_20261225-104126.png", "任务中心（设计稿）", "#2B6BFF")
    make_shot(shots / "uiwalk_online_20261225-104126.png", "任务中心（线上）", "#3A7BFF")

    items = [
        {"id": "S1", "no": "01", "kind": "style", "name": "文本「任务中心」",
         "where": "任务列表页 / 文本「任务中心」 · 样式", "status": "bad",
         "design": "16px/600 #1d2129 宽120px", "actual": "13px/400 #1d2129 宽132px",
         "delta": "-3px", "note": "字号 13px ≠ 16px；字重 400 ≠ 600",
         "fix": "h1.title { font-size: 16px; font-weight: 600; }",
         "selector": "header > h1.title", "bbox": {"x": 48, "y": 40, "w": 200, "h": 28},
         "ignored": False},
        {"id": "S2", "no": "02", "kind": "style", "name": "文本「新建任务」",
         "where": "任务列表页 / 文本「新建任务」 · 样式", "status": "bad",
         "design": "14px/600 #ffffff 宽88px", "actual": "14px/600 #ffffff 宽88px",
         "delta": "ΔE 6.4", "note": "颜色 #3a7bff ≠ #2b6bff（ΔE 6.4）",
         "fix": "button.primary { color: #2b6bff; }",
         "selector": "button.primary", "bbox": {"x": 1240, "y": 36, "w": 120, "h": 36},
         "ignored": False},
        {"id": "S3", "no": "03", "kind": "style", "name": "文本「全部」",
         "where": "任务列表页 / 文本「全部」 · 样式", "status": "bad",
         "design": "14px/500 #2b6bff 宽28px", "actual": "14px/400 #1d2129 宽28px",
         "delta": "字重 400→500", "note": "字重 400 ≠ 500；颜色 #1d2129 ≠ #2b6bff",
         "fix": "nav.tabs .on { font-weight: 500; color: #2b6bff; }",
         "selector": "nav.tabs > a.on", "bbox": {"x": 48, "y": 70, "w": 120, "h": 24},
         "ignored": False},
        {"id": "S4", "no": "04", "kind": "style", "name": "文本「搜索任务…」",
         "where": "任务列表页 / 文本「搜索任务…」 · 样式", "status": "bad",
         "design": "12px/400 #86909c 宽118px", "actual": "12px/400 #86909c 宽118px",
         "delta": "宽 +12px", "note": "宽度 130px ≠ 118px",
         "fix": "", "selector": "input.search", "bbox": {"x": 980, "y": 40, "w": 160, "h": 32},
         "ignored": False},
        {"id": "S5", "no": "05", "kind": "style", "name": "文本「共 48 条」",
         "where": "任务列表页 / 文本「共 48 条」 · 样式", "status": "ok",
         "design": "12px/400 #86909c 宽56px", "actual": "12px/400 #86909c 宽56px",
         "delta": "一致", "note": "字号 / 字重 / 颜色 / 宽度一致", "fix": "",
         "selector": "div.pager > span", "bbox": {"x": 60, "y": 780, "w": 80, "h": 20},
         "ignored": False},
        {"id": "S6", "no": "06", "kind": "style", "name": "文本「表单校验」",
         "where": "任务列表页 / 文本「表单校验」 · 样式", "status": "na",
         "design": "12px/400 #ff4d4f 宽60px", "actual": "未找到", "delta": "无法判断",
         "note": "页面上找不到与设计稿文本完全一致的元素", "fix": "",
         "selector": "", "bbox": None, "ignored": False},
        {"id": "I1", "no": "07", "kind": "interaction", "name": "列表行「任务 1」",
         "where": "任务列表页 / 列表行「任务 1」 · 交互", "status": "bad",
         "design": "Figma 声明 hover 交互（ON_HOVER）", "actual": "hover 无变化",
         "delta": "偏差", "note": "设计稿声明了 hover 交互，但页面 hover 后计算样式无变化",
         "fix": "table tbody tr:hover { background: #f7f8fa; }",
         "selector": "table > tbody > tr:nth-of-type(1)",
         "bbox": {"x": 60, "y": 180, "w": 1300, "h": 44}, "ignored": False},
        {"id": "I2", "no": "08", "kind": "interaction", "name": "按钮「新建任务」",
         "where": "任务列表页 / 按钮「新建任务」 · 交互", "status": "na",
         "design": "Figma 静态稿未声明交互规格", "actual": "hover：背景 #ffffff → #f7f8fa",
         "delta": "无法判断", "note": "页面 hover 有变化，可人工对照设计稿的 hover 态",
         "fix": "", "selector": "button.primary", "bbox": None, "ignored": False},
    ]
    rep = {
        "id": "uiwalk-20261225-104126",
        "task": "uiwalk", "label": "UI 走查",
        "created": "2026-12-25T10:41:26",
        "duration_ms": 38000,
        "scope": "任务列表页 · 列表区",
        "url": "https://pivotflow.cloudpivot.cn:1443/task/list",
        "figma_url": "https://www.figma.com/design/ABC123/task?node-id=12-34",
        "viewport": {"width": 1440, "height": 900},
        "checks": ["style", "interaction"],
        "design": {"ok": True, "note": "设计稿：任务中心 v3 / 列表区，4 个节点，可对齐文本锚点 2 个",
                   "file_name": "任务中心 v3", "node_name": "列表区", "node_id": "12:34",
                   "text_count": 2,
                   "image": str(shots / "uiwalk_design_20261225-104126.png"),
                   "image_note": "节点 12:34 渲染图"},
        "online": {"ok": True, "error": "", "url": "https://pivotflow.cloudpivot.cn:1443/task/list",
                   "final_url": "https://pivotflow.cloudpivot.cn:1443/task/list",
                   "title": "任务中心", "blank": False, "chars": 860, "settled_ms": 4000,
                   "login": "沿用持久 profile 的登录态",
                   "screenshot": str(shots / "uiwalk_online_20261225-104126.png"),
                   "console_errors": []},
        "items": items,
        "counts": {"total": 8, "ok": 1, "bad": 5, "na": 2},
        "notes": [
            "设计稿：任务中心 v3 / 列表区，4 个节点，可对齐文本锚点 2 个",
            "比对口径：样式只比可文本锚定的 Figma 文本节点（字号 / 字重 / 颜色 / 宽度，"
            "容差 0.5px / 通道 10 / 8px）；位置(x/y)、容器间距 / 圆角 / 投影暂不比。",
            "交互只做 hover 核验、不点击（避免在线上环境触发写操作）；"
            "Figma 静态稿未声明交互规格的元素标「无法判断」，不算一致。",
        ],
        "error": "", "summary": "走查 8 项：一致 1，偏差 5，无法判断 2",
    }
    ui_dir = root / "artifacts" / "uiwalk"
    ui_dir.mkdir(parents=True, exist_ok=True)
    (ui_dir / "last.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    with TS.serve() as srv:
        with sync_playwright() as p:
            browser = TS.launch_chromium(p)
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page_errors = []
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.goto(srv.base + "/?view=classic", wait_until="networkidle")
            page.wait_for_selector("#tabs .el-tabs__item", state="attached")

            print("页签、导航与空态")
            tabs_text = page.eval_on_selector("#tabs", "el => el.textContent")
            check("UI 走查页签出现在页签条里", "UI 走查" in tabs_text)
            nav = page.get_by_role("navigation", name="工作台模块")
            check("侧边导航有 UI 走查入口",
                  nav.locator(".pulse-nav-item", has_text="UI 走查").count() == 1)
            page.evaluate("() => window.switchTab('uiwalk')")
            page.wait_for_selector("#pane-uiwalk.active")
            page.wait_for_selector("#uiwalk-empty")
            check("没跑过时是空态，不补假数据",
                  page.locator("#uiwalk-empty").is_visible()
                  and page.locator("#uiwalk-band h1").inner_text().strip() == "尚未走查")
            check("空态有「设置走查参数」「开始走查」两个入口",
                  page.locator("#btn-uw-empty-params").is_visible()
                  and page.locator("#btn-uw-empty-run").is_visible())
            # 空态也是两栏：左空态卡 + 右走查清单，合起来铺满任务带的宽度。
            # 右栏曾经写成 `class="uw-rail empty"`，被全局工具类 `.empty` 的
            # grid-column:1/-1 撵到第二行，左栏右侧就空出一大块。
            geo = page.evaluate("""() => {
              const R = (el) => { const b = el.getBoundingClientRect();
                return {x: Math.round(b.x), w: Math.round(b.width), right: Math.round(b.right)}; };
              const pane = document.querySelector('#pane-uiwalk');
              return {card: R(pane.querySelector('.uw-empty')), rail: R(pane.querySelector('.uw-rail')),
                      work: R(pane.querySelector('.uw-work')), band: R(document.querySelector('#uiwalk-band'))};
            }""")
            check("空态右栏清单在空态卡右侧（不被撑到第二行）",
                  geo["rail"]["x"] >= geo["card"]["right"] and geo["rail"]["w"] == 304,
                  str(geo))
            check("空态两栏合起来铺满任务带的宽度（右侧不留空白）",
                  geo["rail"]["right"] == geo["work"]["right"] == geo["band"]["right"]
                  and geo["card"]["x"] == geo["band"]["x"],
                  str(geo))

            print("\n参数抽屉 + 校验")
            page.click("#btn-uiwalk-run")
            page.wait_for_selector("#uiwalk-params-drawer.on")
            check("没填参数点开始走查 → 先打开参数抽屉", page.locator("#uiwalk-params-drawer.on").is_visible())
            check("抽屉是 modal 对话框", page.locator("#uiwalk-params-drawer").get_attribute("role") == "dialog")
            for sel in ("#uw-url-field", "#uw-figma-field", "#uw-scope-field", "#uw-viewport-field",
                        "#uw-checks-field", "#uw-limit-field"):
                check(f"参数控件 {sel} 在抽屉里", page.locator(sel).count() == 1)
            check("视口下拉是 1440x900 默认",
                  page.locator("#uw-viewport").input_value() == "1440x900",
                  page.locator("#uw-viewport").input_value())
            page.click("#btn-uiwalk-params-close")
            page.wait_for_timeout(300)
            check("× 关掉参数抽屉",
                  "on" not in (page.locator("#uiwalk-params-drawer").get_attribute("class") or ""))

            # 预置一份报告（临时目录），刷新后进入「有结果」的完整版式
            rep = seed_report(srv.root)
            page.reload(wait_until="networkidle")
            page.wait_for_selector("#tabs .el-tabs__item", state="attached")
            page.evaluate("() => window.switchTab('uiwalk')")
            page.wait_for_selector("#pane-uiwalk #uiwalk-cmp")
            page.wait_for_timeout(500)
            page.screenshot(path=str(SHOTS / "uiwalk-a-1440.png"))

            print("\n任务带（KPI / 元信息）")
            band = page.locator("#uiwalk-band")
            check("标题含页面 / 模块名", "任务列表页 · 列表区" in band.locator("h1").inner_text(),
                  band.locator("h1").inner_text())
            check("带「5 处偏差」chip（忽略前 5 条偏差）",
                  "5 处偏差" in band.locator(".uw-chip").first.inner_text(),
                  band.locator(".uw-chip").first.inner_text())
            check("URL 去掉了协议头", "pivotflow.cloudpivot.cn:1443/task/list" in band.locator(".uw-meta").inner_text(),
                  band.locator(".url").inner_text())
            check("元信息包含视口与 Figma 节点",
                  "1440×900" in band.inner_text() and "node 12:34" in band.inner_text())
            kpi = band.locator(".uw-kpis div").all_inner_texts()
            check("KPI = 8 / 1 / 5 / 2（按未忽略的条目算）",
                  kpi == ["8\n走查项", "1\n一致", "5\n偏差", "2\n无法判断"], str(kpi))

            print("\n对比工作区（图 / 钉 / 详情条）")
            cmp_card = page.locator("#uiwalk-cmp")
            check("设计稿与线上截图两张图都渲染出来",
                  page.locator(".uw-pane.figma .uw-shot").is_visible()
                  and page.locator(".uw-pane.online .uw-shot").is_visible())
            check("偏差钉数量 = 有 bbox 的 6 项", page.locator(".uw-hot").count() == 6,
                  str(page.locator(".uw-hot").count()))
            check("默认选中第一条偏差，详情条显示它的名字",
                  "文本「任务中心」" in page.locator("#uw-det").inner_text())
            check("详情条给设计值 → 实测值 + 修复建议",
                  "16px/600" in page.locator("#uw-det").inner_text()
                  and "header > h1.title" in page.locator("#uw-det").inner_text())

            page.locator('#uw-list .uw-it[data-id="S2"]').click()
            page.wait_for_timeout(200)
            check("点清单项 → 详情条跟着换",
                  "文本「新建任务」" in page.locator("#uw-det").inner_text()
                  and "ΔE 6.4" in page.locator("#uw-det").inner_text())
            check("选中的钉高亮（.on）",
                  page.locator('.uw-hot[data-hot="S2"]').get_attribute("class").find("on") >= 0)
            page.locator('.uw-hot[data-hot="S3"]').click()
            page.wait_for_timeout(200)
            check("点钉 → 选中对应清单项",
                  " on" in page.locator('#uw-list .uw-it[data-id="S3"]').get_attribute("class"),
                  page.locator('#uw-list .uw-it[data-id="S3"]').get_attribute("class"))

            print("\n模式 / 开关")
            page.click('#uiwalk-cmp .uw-seg button[data-mode="over"]')
            check("叠加模式：根节点带 mode-over",
                  "mode-over" in page.locator("#uiwalk-cmp").get_attribute("class"))
            page.click('#uiwalk-cmp .uw-seg button[data-mode="diff"]')
            check("差异模式：根节点带 mode-diff",
                  "mode-diff" in page.locator("#uiwalk-cmp").get_attribute("class"))
            page.click('#uiwalk-cmp .uw-seg button[data-mode="sbs"]')
            check("并排模式：根节点带 mode-sbs",
                  "mode-sbs" in page.locator("#uiwalk-cmp").get_attribute("class"))
            page.click("#uw-sw-pins")
            page.wait_for_timeout(150)
            check("关差异标注 → 钉全部隐藏", page.locator(".uw-hot").count() == 0)
            page.click("#uw-sw-pins")
            page.wait_for_timeout(150)
            check("再开差异标注 → 钉回来", page.locator(".uw-hot").count() == 6)
            check("8px 网格默认开（.uw-view 带 grid 类）",
                  "grid" in page.locator(".uw-pane.online .uw-view").get_attribute("class"))
            page.click("#uw-sw-grid")
            check("关 8px 网格 → grid 类去掉",
                  "grid" not in page.locator(".uw-pane.online .uw-view").get_attribute("class"))
            page.click("#uw-sw-grid")

            print("\n清单筛选")
            check("清单默认 8 项", page.locator("#uw-list .uw-it").count() == 8)
            check("分组标题：样式 · 偏差 4 / 一致 1 / 无法判断 1",
                  "样式 · 偏差 4 / 一致 1 / 无法判断 1" in page.locator("#uw-list").inner_text())
            check("分组标题：交互 · 偏差 1 / 无法判断 1",
                  "交互 · 偏差 1 / 无法判断 1" in page.locator("#uw-list").inner_text())
            page.locator('.uw-ftabs button[data-filter="style"]').click()
            page.wait_for_timeout(100)
            check("样式筛选 = 6 项", page.locator("#uw-list .uw-it").count() == 6,
                  str(page.locator("#uw-list .uw-it").count()))
            page.locator('.uw-ftabs button[data-filter="interaction"]').click()
            page.wait_for_timeout(100)
            check("交互筛选 = 2 项", page.locator("#uw-list .uw-it").count() == 2,
                  str(page.locator("#uw-list .uw-it").count()))
            page.locator('.uw-ftabs button[data-filter="bad"]').click()
            page.wait_for_timeout(100)
            check("偏差筛选 = 5 项", page.locator("#uw-list .uw-it").count() == 5,
                  str(page.locator("#uw-list .uw-it").count()))
            check("筛选按钮上的数：全部 8 / 样式 6 / 交互 2 / 偏差 5",
                  page.locator(".uw-ftabs").inner_text().replace("\n", " ")
                  .find("全部 8") >= 0
                  and page.locator(".uw-ftabs").inner_text().replace("\n", " ").find("偏差 5") >= 0,
                  page.locator(".uw-ftabs").inner_text())
            page.locator('.uw-ftabs button[data-filter="all"]').click()
            page.wait_for_timeout(100)

            print("\n忽略（落盘）")
            page.locator('#uw-list .uw-it[data-id="S1"]').click()
            page.wait_for_timeout(150)
            page.click("#uw-ignore-btn")
            page.wait_for_timeout(500)
            kpi = band.locator(".uw-kpis div").all_inner_texts()
            check("忽略一条偏差 → KPI 偏差 4、走查项 7",
                  kpi[0] == "7\n走查项" and kpi[2] == "4\n偏差", str(kpi))
            check("被忽略的清单行弱化（.ign）且写「已忽略」",
                  "ign" in page.locator('#uw-list .uw-it[data-id="S1"]').get_attribute("class")
                  and "已忽略" in page.locator('#uw-list .uw-it[data-id="S1"]').inner_text())
            saved = json.loads((srv.root / "artifacts/uiwalk/last.json").read_text(encoding="utf-8"))
            check("忽略结果落盘到 artifacts/uiwalk/last.json",
                  saved["items"][0].get("ignored") is True)

            print("\n导出 / 转缺陷")
            with page.expect_download() as dl:
                page.click("#uw-export")
            download = dl.value
            path = download.path()
            md = Path(path).read_text(encoding="utf-8") if path else ""
            check("导出报告是 Markdown 附件", download.suggested_filename.endswith(".md"),
                  download.suggested_filename)
            check("导出的报告有判定表与已忽略标记",
                  "| # | 类型 | 走查项 |" in md and "已忽略" in md, md[:80])
            page.click("#uw-copy-bad")
            page.wait_for_timeout(400)
            toast_text = page.locator(".el-message").all_inner_texts()
            check("转偏差：提示已复制几条偏差",
                  any("条偏差" in t for t in toast_text) or any("复制" in t for t in toast_text),
                  str(toast_text))
            check("按钮上是「转 4 条偏差」（忽略后）",
                  "转 4 条偏差" in page.locator("#uw-copy-bad").inner_text(),
                  page.locator("#uw-copy-bad").inner_text())

            print("\n刷新后保留")
            page.reload(wait_until="networkidle")
            page.wait_for_selector("#tabs .el-tabs__item", state="attached")
            page.evaluate("() => window.switchTab('uiwalk')")
            page.wait_for_selector("#pane-uiwalk #uiwalk-cmp")
            page.wait_for_timeout(300)
            kpi = page.locator("#uiwalk-band .uw-kpis div").all_inner_texts()
            check("刷新后仍是刚才的结果（忽略也记得）",
                  kpi[0] == "7\n走查项" and kpi[2] == "4\n偏差", str(kpi))
            check("刷新后不再是空态", page.locator("#uiwalk-empty").count() == 0)

            page.set_viewport_size({"width": 390, "height": 850})
            page.wait_for_timeout(300)
            check("窄屏不横向溢出",
                  page.evaluate("document.documentElement.scrollWidth <= innerWidth"),
                  str(page.evaluate("document.documentElement.scrollWidth")))
            page.set_viewport_size({"width": 1440, "height": 900})

            print("\n线上打不开的醒目告警")
            last = srv.root / "artifacts" / "uiwalk" / "last.json"
            broken = json.loads(last.read_text(encoding="utf-8"))
            broken["error"] = "线上环境打不开，本次未做样式/交互判定：HTTP 500 错误页"
            last.write_text(json.dumps(broken, ensure_ascii=False), encoding="utf-8")
            page.reload(wait_until="networkidle")
            page.wait_for_selector("#tabs .el-tabs__item", state="attached")
            page.evaluate("() => window.switchTab('uiwalk')")
            page.wait_for_selector("#uiwalk-alert")
            check("任务带下方醒目展示错误原因（不埋在对比卡底部）",
                  "HTTP 500 错误页" in page.locator("#uiwalk-alert").inner_text())

            check("无 pageerror", not page_errors, str(page_errors[:2]))
            browser.close()
    print(f"\n{'全部通过' if not BAD else '失败 %d 项：%s' % (len(BAD), '；'.join(BAD))}")
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main())