# -*- coding: utf-8 -*-
"""UI 走查（scripts/uiwalk.py）的纯逻辑自检：不开浏览器、不连 Figma。

覆盖的是「判定口径」本身——这些地方错了，界面会给出看起来很专业的错误结论，
比直接报错难查得多：

  - 视口 / 检查项 / 地址 的归一（"1440×900" 带乘号、裸路由拼配置地址）
  - Figma 文本节点解析：文本 / 字号 / 字重 / 颜色 / 宽度 / 交互触发
  - 样式比对三态：命中一致 / 字号·颜色·宽度不符 → 偏差 / 找不到 → 无法判断
  - 交互核验：Figma 有 hover 规格才判一致·偏差；静态稿一律「无法判断」
  - 报告：id 编号（S1.. / I1.. 与 01..）、计数、口径 notes、落盘 / 忽略 / 导出
  - 输入缺失必须在开浏览器之前就报错；上一轮截图会被清掉（不越堆越多）

用法：.venv\\Scripts\\python.exe tests/check_uiwalk.py
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import uiwalk as uw                                    # noqa: E402

OK, BAD = [], []


def check(name, cond, detail=""):
    print(("  [ok]   " if cond else "  [FAIL] ") + name + (f" — {detail}" if detail else ""))
    (OK if cond else BAD).append(name)
    return cond


FAKE_TREE = "\n".join([
    "FRAME “任务列表页” 1440x900 填充[#f5f6f8]",
    "  TEXT “页面标题” 120x24 填充[#1d2129] 16px/600 文本:“任务中心”",
    "  TEXT “主按钮文案” 88x20 填充[#ffffff] 14px/600 文本:“新建任务”",
    "  TEXT “长段落说明” 400x60 填充[#86909c] 12px/400 文本:“这是一段特别特别长的说明文字不会被当成锚点因为已经超过了二十四个字符”",
])

FAKE_FETCH = {
    "file_key": "ABC123",
    "file_name": "任务中心 v3",
    "node_id": "12:34",
    "node_name": "列表区",
    "tree": FAKE_TREE,
    "node_count": 4,
    "nodes": [
        {"id": "12:34", "type": "FRAME", "name": "任务列表页", "depth": 0},
        {"id": "12:35", "type": "TEXT", "name": "主按钮文案", "depth": 1,
         "text": "新建任务", "interaction_triggers": ["ON_HOVER"]},
    ],
}


class StubFigma:
    """替身：不联网。补丁在 uiwalk.FigmaClient 上，只给 _design_specs 用。"""

    def __init__(self, token):
        self.token = token

    def fetch(self, url, node_id=""):
        return dict(FAKE_FETCH)

    def render_image(self, file_key, ids, fmt="png", scale=1):
        return {}


class StubResp:
    status_code = 404
    content = b""


def main() -> int:
    print("输入归一")
    vp = uw.parse_viewport("1440×900")
    check("parse_viewport 认得乘号", vp == {"width": 1440, "height": 900}, str(vp))
    check("parse_viewport 缺省回 1440x900",
          uw.parse_viewport("") == {"width": 1440, "height": 900})
    check("parse_viewport 夹紧过大的值", uw.parse_viewport("99999x99999")["width"] == 3840)
    check("normalize_checks(None) = 样式 + 交互",
          uw.normalize_checks(None) == ["style", "interaction"])
    check("normalize_checks 只留合法值", uw.normalize_checks("interaction, nope") == ["interaction"])
    check("normalize_checks 认 dict", uw.normalize_checks({"style": True, "interaction": False}) == ["style"])
    st = {"playwright": {"base_url": "http://localhost:9000/"}}
    check("绝对地址原样保留", uw.normalize_url("https://x.test/a", st) == "https://x.test/a")
    check("裸路由拼配置地址", uw.normalize_url("/admin/tasks", st) == "http://localhost:9000/admin/tasks")
    check("空地址仍是空串", uw.normalize_url("  ", st) == "")

    print("\n颜色与差值")
    check("rgb 归一成 hex", uw._hex_of("rgb(58, 123, 255)") == "#3a7bff")
    check("同色 ΔE = 0", uw.color_delta_e("#2b6bff", "rgb(43, 107, 255)") == 0.0)
    check("异色 ΔE 有值", (uw.color_delta_e("#2b6bff", "#3a7bff") or 0) > 1)

    print("\nFigma 文本节点解析")
    orig_client = uw.FigmaClient
    orig_get = uw.requests.get
    uw.FigmaClient = StubFigma
    uw.requests.get = lambda *a, **kw: StubResp()
    with tempfile.TemporaryDirectory() as tmp:
        d = uw._design_specs({"figma": {"token": "t"}}, "https://www.figma.com/design/ABC123/x?node-id=12-34",
                             Path(tmp), "20261225-100000")
        check("取稿成功", d["ok"] and d["file_name"] == "任务中心 v3", d.get("note", ""))
        by_text = {t["text"]: t for t in d["texts"]}
        check("短文本节点都解析出来（长段落被丢）", set(by_text) == {"任务中心", "新建任务"},
              str(sorted(by_text)))
        t = by_text.get("任务中心") or {}
        check("带出字号 / 字重 / 颜色 / 宽度",
              (t.get("fontSize"), t.get("fontWeight"), t.get("color"), t.get("width"))
              == (16.0, 600, "#1d2129", 120), str(t))
        check("图层名保留", t.get("name") == "页面标题", t.get("name"))
        check("交互触发挂在对应文本上",
              by_text.get("新建任务", {}).get("triggers") == ["ON_HOVER"],
              str(by_text.get("新建任务", {}).get("triggers")))
        check("渲染图失败不阻断，只记原因",
              d["image"] == "" and "渲染图" in (d["image_note"] or ""), d.get("image_note", ""))
        no_tok = uw._design_specs({"figma": {}}, "https://www.figma.com/design/ABC123/x",
                                  Path(tmp), "20261225-100000")
        check("没 Token 明确报缺配置", not no_tok["ok"] and "Token" in no_tok["note"])
    uw.FigmaClient = orig_client
    uw.requests.get = orig_get

    print("\n样式比对三态")
    spec = {"text": "任务中心", "name": "页面标题", "fontSize": 16.0, "fontWeight": 600,
            "color": "#1d2129", "width": 120, "triggers": []}
    viewport = {"width": 1440, "height": 900}
    got_ok = {"fontSize": 16.0, "fontWeight": "600", "color": "rgb(29, 33, 41)", "w": 121,
              "h": 24, "x": 10, "y": 12, "sel": "h1.title"}
    it = uw._compare_text(spec, got_ok, "首页 / 文本「任务中心」 · 样式", viewport)
    check("完全一致 → ok", it["status"] == "ok" and it["delta"] == "一致", str(it))
    check("bbox 带上（视口内）", it["bbox"] == {"x": 10, "y": 12, "w": 121, "h": 24},
          str(it["bbox"]))

    got_bad = {"fontSize": 13.0, "fontWeight": "400", "color": "rgb(134, 144, 156)", "w": 150,
               "h": 24, "x": 10, "y": 12, "sel": "h1.title"}
    it = uw._compare_text(spec, got_bad, "首页 / 文本「任务中心」 · 样式", viewport)
    check("字号不符 → bad，delta 是 -3px", it["status"] == "bad" and it["delta"] == "-3px",
          f"{it['status']} {it['delta']}")
    check("说明里列出所有差异", "字号" in it["note"] and "字重" in it["note"] and "颜色" in it["note"],
          it["note"])
    check("修复建议带 selector 与 CSS",
          "h1.title" in it["fix"] and "font-size: 16px" in it["fix"], it["fix"])
    check("设计 / 实测两栏都写出来",
          "16px/600" in it["design"] and "13px/400" in it["actual"],
          f"{it['design']} | {it['actual']}")

    got_color = dict(got_ok, color="rgb(58, 123, 255)")
    it = uw._compare_text(spec, got_color, "w", viewport)
    check("只有颜色不符 → delta 用 ΔE", it["status"] == "bad" and it["delta"].startswith("ΔE"),
          it["delta"])

    it = uw._compare_text(spec, None, "w", viewport)
    check("找不到元素 → 无法判断（不是一致）", it["status"] == "na" and it["delta"] == "无法判断")
    check("找不到时 bbox 为空", it["bbox"] is None)

    got_off = dict(got_ok, x=2000, y=10)
    it = uw._compare_text(spec, got_off, "w", viewport)
    check("视口外的元素不画钉（bbox=None）", it["bbox"] is None, str(it["bbox"]))

    print("\n交互核验")
    cand = {"tag": "button", "text": "新建任务", "sel": "button.primary", "cursor": "pointer",
            "x": 300, "y": 40, "w": 88, "h": 30, "hover_changes": ["背景 #ffffff → #f7f8fa"]}
    it = uw._compare_interaction(cand, {"triggers": ["ON_HOVER"]}, "首页 / 可点击元素「新建任务」 · 交互",
                                 viewport)
    check("Figma 声明 hover 且页面有变化 → 一致", it["status"] == "ok", str(it))
    it = uw._compare_interaction(dict(cand, hover_changes=[]), {"triggers": ["ON_HOVER"]},
                                 "w", viewport)
    check("Figma 声明 hover 但页面无变化 → 偏差", it["status"] == "bad" and it["delta"] == "偏差",
          str(it))
    check("偏差给 hover 修复建议", ":hover" in (it.get("fix") or ""), it.get("fix", ""))
    it = uw._compare_interaction(cand, {"triggers": []}, "w", viewport)
    check("静态稿没声明 → 无法判断（不算一致）",
          it["status"] == "na" and it["delta"] == "无法判断", str(it))
    check("无法判断也把页面的 hover 实测写出来",
          "hover" in it["actual"] and "背景" in it["actual"], it["actual"])
    it = uw._compare_interaction(cand, {"triggers": ["ON_CLICK"]}, "w", viewport)
    check("Figma 声明的是点击触发 → 无法判断（本次不点击）",
          it["status"] == "na" and "悬停" in it["note"], it["note"])

    ch = uw._state_change({"bg": "rgb(255, 255, 255)", "color": "rgb(0, 0, 0)"},
                          {"bg": "rgb(247, 248, 250)", "color": "rgb(0, 0, 0)"})
    check("_state_change 只列变了的项", len(ch) == 1 and ch[0].startswith("背景"), str(ch))
    check("_state_change 颜色写成 hex", "#f7f8fa" in ch[0], str(ch))

    print("\n报告：编号 / 计数 / 落盘 / 忽略 / 导出")
    items = [
        uw._compare_text(spec, got_ok, "w", viewport),
        uw._compare_text(spec, got_bad, "w", viewport),
        uw._compare_text(spec, None, "w", viewport),
        uw._compare_interaction(cand, {"triggers": []}, "w", viewport),
    ]
    rep = {"id": "uiwalk-t", "created": "2026-12-25T10:00:00", "duration_ms": 1234,
           "scope": "任务列表页", "url": "http://x.test/a",
           "figma_url": "https://www.figma.com/design/ABC/x",
           "viewport": viewport, "checks": ["style", "interaction"],
           "design": {"ok": True, "file_name": "任务中心 v3", "node_name": "列表区",
                      "node_id": "12:34", "image": ""},
           "online": {"ok": True, "screenshot": "", "title": "任务中心"},
           "items": items, "notes": list(uw.CALIBER_NOTES), "error": ""}
    uw._finalize(rep)
    ids = [it["id"] for it in rep["items"]]
    nos = [it["no"] for it in rep["items"]]
    check("id 按类型各自连续（S1..S3 / I1）", ids == ["S1", "S2", "S3", "I1"], str(ids))
    check("no 按整张清单连续（01..04）", nos == ["01", "02", "03", "04"], str(nos))
    check("计数三态正确", rep["counts"] == {"total": 4, "ok": 1, "bad": 1, "na": 2},
          str(rep["counts"]))

    with tempfile.TemporaryDirectory() as tmp:
        ui_dir = uw.report_dir(Path(tmp) / "artifacts")
        check("report_dir 落在 artifacts/uiwalk", ui_dir.name == "uiwalk")
        uw.save_report(rep, ui_dir)
        got = uw.load_latest(ui_dir)
        check("落盘后读回同一份", got and got["id"] == "uiwalk-t"
              and len(got["items"]) == 4, str(bool(got)))
        bad_id = rep["items"][1]["id"]
        check("set_ignored 命中存在的项", uw.set_ignored(got, bad_id, True))
        check("set_ignored 找不到的项返回 False", not uw.set_ignored(got, "NOPE", True))
        check("忽略标记落在 item 上", got["items"][1]["ignored"] is True)
        uw.save_report(got, ui_dir)
        check("忽略后读回仍然是 ignored",
              uw.load_latest(ui_dir)["items"][1]["ignored"] is True)
        md = uw.export_markdown(got)
        check("导出的 Markdown 有判定表与汇总",
              "| # | 类型 | 走查项 |" in md and "偏差 1" in md, md[:60])
        check("导出的 Markdown 标出已忽略", "已忽略" in md)
        check("导出的 Markdown 带口径说明", "比对口径" in md)
        check("没有报告时 load_latest 返回 None",
              uw.load_latest(Path(tmp) / "nope") is None)

    print("\n入口校验与证据清理")
    with tempfile.TemporaryDirectory() as tmp:
        err = ""
        try:
            uw.run({"url": "", "figma_url": "https://www.figma.com/design/x/y"}, {})
        except uw.UiWalkError as e:
            err = str(e)
        check("没填线上页面地址 → 入口报错（不开浏览器）", "线上页面地址" in err, err)
        err = ""
        try:
            uw.run({"url": "http://x.test", "figma_url": ""}, {})
        except uw.UiWalkError as e:
            err = str(e)
        check("没填 Figma 链接 → 入口报错", "Figma" in err, err)

        old = Path(tmp) / "uiwalk_online_old.png"
        old.write_bytes(b"x")
        keep = Path(tmp) / "uiwalk_online_new.png"
        keep.write_bytes(b"x")
        elsewhere = Path(tmp) / "selftest_x.png"
        elsewhere.write_bytes(b"x")
        removed = uw._prune_evidence(Path(tmp), {keep.name})
        check("上一轮 uiwalk 截图被清掉", removed == 1 and not old.exists())
        check("本轮截图保留", keep.exists())
        check("其它模块的截图不碰", elsewhere.exists())

        # 入口主流程：把「开浏览器」和「Figma 取稿」都换成桩，验报告骨架
        orig_design = uw._design_specs
        orig_cap = uw._capture_and_compare
        uw._design_specs = lambda s, u, ev, st: {
            "ok": True, "note": "设计稿：任务中心 v3 / 列表区，4 个节点，可对齐文本锚点 2 个",
            "file_name": "任务中心 v3", "node_name": "列表区", "node_id": "12:34",
            "texts": [spec, dict(spec, text="新建任务", name="主按钮文案")],
            "image": "", "image_note": "节点渲染图取不到：Stub",
        }
        uw._capture_and_compare = lambda s, url, vp, ev, st, specs, checks, limit, p=None: (
            {"ok": True, "error": "", "url": url, "final_url": url, "title": "任务中心",
             "screenshot": "", "blank": False, "chars": 100, "settled_ms": 2000,
             "login": "沿用持久 profile 的登录态", "console_errors": []},
            [uw._compare_text(specs[0], got_bad, "任务中心 / 文本「任务中心」 · 样式", vp),
             uw._compare_text(specs[1], None, "任务中心 / 文本「新建任务」 · 样式", vp)],
        )
        try:
            r = uw.run({"url": "http://localhost:9000/admin/tasks",
                        "figma_url": "https://www.figma.com/design/ABC123/x?node-id=12-34",
                        "scope": "任务列表页 · 列表区", "viewport": "1440x900",
                        "checks": {"style": True, "interaction": True}, "limit": 12},
                       {}, evidence_dir=Path(tmp))
        finally:
            uw._design_specs = orig_design
            uw._capture_and_compare = orig_cap
        check("run 报告有 scope / viewport / counts",
              r["scope"] == "任务列表页 · 列表区" and r["viewport"]["width"] == 1440
              and r["counts"]["total"] == 2, str(r.get("counts")))
        check("run 写了口径 notes", any("比对口径" in n for n in r["notes"]))
        check("summary 用三态措辞", "偏差 1" in r["summary"] and "无法判断 1" in r["summary"],
              r["summary"])
        check("报告 id 形如 uiwalk-时间", str(r["id"]).startswith("uiwalk-"), r["id"])

    print("\n线上环境打不开的诊断（不拿错误页去做比对）")
    url = "https://test-t-develop-oracle.cloudpivot.cn/admin/#/agent-design/eval-dataset"
    ok = uw._diagnose_online(url, url, "admin", "评测数据集  新建评测任务", 200, [])
    check("正常页面不报错", ok == "", ok)
    bad = uw._diagnose_online(
        url, "https://test-t-develop-oracle.cloudpivot.cn/user/login#/oauth",
        "", "Whitelabel Error Page\nThere was an unexpected error (type=Internal Server Error, status=500).",
        200, ["502 https://test-t-develop-oracle.cloudpivot.cn/api/public/theme/findAll",
              "500 https://test-t-develop-oracle.cloudpivot.cn/user/login"],
        "登录页找不到密码框")
    check("认出服务端错误页 + 登录跳墙 + 接口 500/502",
          "HTTP 500" in bad and "未登录" in bad and "502" in bad and "500" in bad,
          bad[:200])
    check("诊断给出可执行的提示，且声明不是走查结论",
          "不是走查结论" in bad and "重试" in bad)
    doc_bad = uw._diagnose_online(url, url, "Error", "Gateway", 502, [])
    check("主文档状态码 >= 400 直接报错", "HTTP 502" in doc_bad, doc_bad)

    print(f"\n{'全部通过' if not BAD else '失败 %d 项：%s' % (len(BAD), '；'.join(BAD))}")
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main())