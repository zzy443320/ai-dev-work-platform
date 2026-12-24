# -*- coding: utf-8 -*-
"""回归：工单信息源（详情 / 评论区 / 截图）与定位文本组装。

本文件守的是 2026-12 这次「定位不到、截图拿不到」的整改，全部离线跑，
不需要 ONES 账号（网络层用假 session 替身）：

[1] 截图引用解析：优先 data-uuid，跳过 data: 懒加载占位，按引用去重
[2] 截图下载：必须用 data-uuid 换新链（直链签名会 400），非图片响应丢弃
[3] 评论区：只收 type=discussion，system 变更流水不能混进定位文本
[4] 定位文本：评论并入关键词抽取；「一句话工单」靠业务词典映射到代码命名
[5] prompt：描述必须是纯文本（裸 HTML 曾直接喂给模型），评论要进 prompt

用法：python tests/check_ones_source.py
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.analyzer import DefectAnalyzer, strip_html  # noqa: E402
from scripts.ones_fetcher import OnesClient  # noqa: E402

_PASS = 0
_FAIL = 0


def ok(cond, name, detail=""):
    global _PASS, _FAIL
    if cond:
        _PASS += 1
        print(f"  [PASS] {name}" + (f" — {detail}" if detail else ""))
    else:
        _FAIL += 1
        print(f"  [FAIL] {name}" + (f" — {detail}" if detail else ""))


DESC_RICH = (
    "<h4>【测试步骤】</h4><ol><li>点击 ◎ 按钮</li><li>观察条数</li></ol>"
    '<img data-mime="image/png" data-uuid="Q23MyrCg" '
    'src="https://x/api/file/attachment/AAA?e=1&amp;token=T1" />'
    '<img data-uuid="Q23MyrCg" src="https://x/again.png" />'
    '<img data-uuid="CwVuFvqn" src="data:image/gif;base64,R0lGODlhAQABAA==" />'
    '<img src="https://x/nouuid.png" />'
)


class FakeResp:
    def __init__(self, status=200, payload=None, content=b"", ctype="image/png"):
        self.status_code = status
        self._payload = payload
        self.content = content
        self.headers = {"Content-Type": ctype}

    @property
    def ok(self):
        return 200 <= self.status_code < 300

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


def make_client():
    c = OnesClient(base_url="https://ones.example", team_uuid="TEAM")
    c.token = "t"          # 跳过登录
    c.user_uuid = "u"
    return c


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def main() -> int:
    print("== 工单信息源（详情/评论/截图）+ 定位文本 ==")

    print("\n[1] 截图引用解析（data-uuid 优先）")
    refs = OnesClient.rich_image_refs(DESC_RICH)
    ok(len(refs) == 3, "同一 data-uuid 只留一条、data: 占位跳过", str(refs))
    ok(refs[0]["uuid"] == "Q23MyrCg", "首个引用带 data-uuid")
    ok("&amp;" not in refs[0]["src"] and "&token=T1" in refs[0]["src"],
       "src 里的 &amp; 已反转义", refs[0]["src"][:60])
    ok(refs[2]["uuid"] == "" and refs[2]["src"].startswith("http"),
       "没有 data-uuid 时退回 http src")

    print("\n[2] 截图下载：必须用 data-uuid 换新链")
    c = make_client()
    asked = []

    def fake_get_json(apis, key, timeout=None):
        asked.append(key)
        if key == "Q23MyrCg":
            return {"data": {"url": "https://ones.example/fresh/Q23"}}, ""
        if key == "BAD":
            return {"data": {"url": "https://ones.example/fresh/bad"}}, ""
        return {}, "HTTP 404"

    c._get_json = fake_get_json
    c.session.get = lambda url, timeout=None: (
        FakeResp(content=PNG) if url.endswith("/Q23")
        else FakeResp(content=b'{"code":400}', ctype="application/json"))
    got = c._download_res_image({"uuid": "Q23MyrCg", "src": "https://stale/x.png"})
    ok(got is not None and got["content_type"] == "image/png"
       and got["data"].startswith(b"\x89PNG"), "换链后下载到真图片")
    ok(asked[0] == "Q23MyrCg", "先拿 data-uuid 换链，而不是直连 src")
    ok(c._download_res_image({"uuid": "BAD", "src": ""}) is None,
       "HTTP 200 + JSON 错误页被文件头挡掉")

    print("\n[3] 评论区：只收 discussion")
    c = make_client()
    c._get_json = lambda apis, key, timeout=None: ({
        "data": {"messages": [
            {"type": "system", "text": "状态 待处理 → 处理中", "from_name": "系统"},
            {"type": "discussion", "from_name": "李启银", "send_time": 2,
             "rich_text": "<p>本地环境地址：https://t.example/admin/#/x</p>",
             "text": "本地环境地址"},
            {"type": "discussion", "from_name": "李启银", "send_time": 1,
             "rich_text": '<p>这里异常了</p><img data-uuid="JHvA9BtE" src="d.png">',
             "text": "这里异常了"},
            {"type": "discussion", "from_name": "张三", "rich_text": "<p></p>"},
        ]}}, "")
    disc = c.fetch_discussions("taskuuid")
    ok(len(disc) == 2, "system 消息与空评论被剔除", str([d["author"] for d in disc]))
    ok(disc[0]["time"] == 1, "按时间正序（先证据后结论）")
    ok(disc[0]["images"] and disc[0]["images"][0]["uuid"] == "JHvA9BtE",
       "评论里的截图被收进 images")
    ok("环境地址" in disc[1]["text"], "评论正文转纯文本", disc[1]["text"][:40])

    print("\n[4] 定位文本：评论并入 + 业务词典")
    # 216266 的真实形态：正文只有一句中文，代码里叫 collaborator/co-agent
    defect = {
        "id": "X1", "title": "【迭代106】选择协作助理不应该可以选中自己",
        "description": "<p>在协作助理选择器里点搜索，自己出现在列表里。</p>",
        "comments": [{"author": "李启银", "text": "选择器组件在 agent 目录下",
                      "images": []}],
    }
    a = DefectAnalyzer(PROJECT_ROOT, None)
    kws, _toks = a._extract_keywords(
        f"{defect['title']}\n{strip_html(defect['description'])}\n"
        + a._comments_block(defect))
    joined = " ".join(kws)
    ok("collaborator" in joined or "coAgent" in joined,
       "「协作助理」映射出代码命名", joined[:80])
    ok(a._comments_block(defect).count("选择器组件") == 1, "评论进入定位文本")
    ok(DefectAnalyzer._comments_block({"comments": [
        {"author": "系统管理员", "text": "", "images": []}]}) == "",
       "空评论不生成空行")

    print("\n[5] prompt：纯文本 + 评论段")
    snapshot = {
        "id": "X2", "title": "【功能验收】新会话也要展示一键筛选",
        "description": DESC_RICH,
        "comments": [{"author": "李启银", "text": "只有新会话分支漏了判断",
                      "images": [{"uuid": "A"}, {"uuid": "B"}]}],
        "image_ref_count": 4,
    }
    prompt = a._build_prompt(snapshot, {"pkg/a.vue": "const a = 1;"}, ["说明"])
    ok("<h4>" not in prompt and "<img" not in prompt, "描述已转纯文本，裸 HTML 不进 prompt")
    ok("只有新会话分支漏了判断" in prompt, "评论区进入 prompt")
    ok("附图 2 张" in prompt, "评论附图数量如实标注")
    ok("未做识图" in prompt, "截图未识图时如实告知模型")
    ok("【测试步骤】" in prompt and "点击 ◎ 按钮" in prompt, "步骤文本完整保留")
    ok(prompt.count("### pkg/a.vue") == 1, "嫌疑文件段正常")

    print("\n[6] 老通道兜底仍然可用（附件列表 404 不打断主流程）")
    c = make_client()
    c.fetch_task_info = lambda *a, **k: {}
    c.fetch_discussions = lambda *a, **k: []
    c._get_json = lambda *a, **k: ({}, "HTTP 404")
    c._attachments_via_list = lambda uuid: (setattr(c, "last_attachment_note",
                                                    "附件列表 HTTP 404") or [])
    out = c.fetch_attachments("x")
    ok(out == [], "没有图时返回空列表，不抛异常")
    ok("404" in c.last_attachment_note, "失败原因写进 note", c.last_attachment_note)

    print(f"\n通过 {_PASS} 项，失败 {_FAIL} 项")
    return 1 if _FAIL else 0


if __name__ == "__main__":
    sys.exit(main())