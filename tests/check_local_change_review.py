# -*- coding: utf-8 -*-
"""本地改动审阅回归：用户先自己改了代码（未提交）再跑流水线时，不能把本地改动当基线而认输。

覆盖：
1. detect：找出工作区相对 HEAD 的未提交改动（files / diff / base / work）；
2. FixAgent：沙箱基线回退到 HEAD（基线红），local_change_check 套上本地改动跑绿；
3. review verdict=correct + 强证据 → local_fix_verified；目标仓库零写入；
4. verdict=correct 但没跑 local_change_check → 先打回要求真跑验证，再采信；
5. verdict=partial → 打回要求增量补丁；补丁基于工作区原文构建并 verified；
6. 端到端 pipeline：提案状态 local_fix、outcome=local_fix_verified、闸门 sandbox/ok。
"""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "tests"))

import check_fix_agent as F  # noqa: E402
from scripts.defect.evidence import judge_outcome  # noqa: E402
from scripts.defect.local_changes import detect, public_summary  # noqa: E402
from scripts.fix_agent import (  # noqa: E402
    CONCLUSION_LOCAL_INSUFFICIENT,
    CONCLUSION_LOCAL_UNVERIFIED,
    CONCLUSION_LOCAL_VERIFIED,
    CONCLUSION_VERIFIED,
    FixAgent,
)
from scripts.pipeline import AIDefectFixerPipeline  # noqa: E402

_PASS = 0
_FAIL = 0


def ok(cond, label, detail=""):
    global _PASS, _FAIL
    if cond:
        _PASS += 1
        print(f"  [ok]   {label}" + (f" — {str(detail)[:110]}" if detail else ""))
    else:
        _FAIL += 1
        print(f"  [FAIL] {label}" + (f" — {str(detail)[:220]}" if detail else ""))


def make_fixed_repo() -> Path:
    """HEAD 里是 BUG 版本，工作区已改成 OK 版本（未提交）：正是「用户先自己修了」的现场。"""
    repo = F.make_repo()
    (repo / "src" / "a.js").write_text(F.SOURCE_FIXED, encoding="utf-8")
    return repo


def _review(**kw):
    obj = {"action": "review", "verdict": "correct", "minimal": True,
           "summary": "本地改动已修复该缺陷"}
    obj.update(kw)
    return json.dumps(obj, ensure_ascii=False)


def _check_tool():
    return json.dumps({"action": "call", "tool": "local_change_check",
                       "arguments": {}})


def _pipe_cfg(repo: Path):
    return {
        "ones": {"base_url": "", "token": "", "project_uuid": ""},
        "ai": {"model": "x", "api_key": ""},
        "repo": {"path": str(repo), "branch": "main"},
        "gate": {"commands": [{"name": "check", "cmd": F.CHECK_CMD}]},
        "agent": {"max_rounds": 3, "deadline_seconds": 120, "max_stall": 9,
                  "repro": "off"},
        "playwright": {"base_url": "http://127.0.0.1:1",
                       "screenshot_dir": str(F._tempdir("lcr-shots-"))},
        "knowledge_base": {"output_dir": str(F._tempdir("lcr-kb-"))},
        "proposals": {"output_dir": str(F._tempdir("lcr-props-"))},
        "artifacts": {"output_dir": str(F._tempdir("lcr-arts-"))},
    }


def t_detect():
    print("\n[1] detect：找出工作区未提交改动")
    repo = make_fixed_repo()
    local = detect(str(repo))
    ok(bool(local.get("files")) and local["files"][0]["path"] == "src/a.js",
       "识别到被修改的已跟踪文件", local.get("files"))
    ok(local["base"]["src/a.js"] == F.SOURCE_BUGGED, "base = HEAD 版本（未修复）")
    ok(local["work"]["src/a.js"] == F.SOURCE_FIXED, "work = 工作区当前内容")
    ok("+export const label = 'OK';" in local.get("diff", ""),
       "diff 里带本地改动", local.get("diff", "")[:80])
    pub = public_summary(local)
    ok("base" not in pub and "work" not in pub,
       "public_summary 不把文件全文带进提案", list(pub))
    ok(detect(str(Path(str(repo)) / "nope")) == {}, "非仓库路径返回空")


def t_agent_verified():
    print("\n[2] FixAgent：基线回退 HEAD → local_change_check 跑绿 → review correct")
    repo = make_fixed_repo()
    before = F.snapshot(repo)
    local = detect(str(repo))
    ai = F.FakeAI([
        _check_tool(),
        _review(verdict="correct", minimal=True,
                summary="margin/check 已修好",
                findings=["src/a.js:1 把 BUG 改成了 OK"],
                citations=["src/a.js:1"]),
    ])
    agent = F.agent_for(repo, ai)
    res = agent.run({"id": "LCR-2", "title": "label 显示 BUG"},
                    seed={"local_change": local})
    ok(res["conclusion"] == CONCLUSION_LOCAL_VERIFIED,
       "结论 local_fix_verified", res["conclusion"])
    ok(res["baseline"].get("check", {}).get("ok") is False,
       "沙箱基线是回退到 HEAD 的代码（红）", res["baseline"].get("check"))
    lc = (res.get("local_review") or {}).get("check") or {}
    ok(lc.get("conclusion") == CONCLUSION_VERIFIED,
       "套上本地改动后 check 转绿", lc.get("conclusion"))
    ok((lc.get("verification") or {}).get("fixed") == ["check"],
       "识别出转绿项", lc.get("verification"))
    rv = (res.get("local_review") or {}).get("verdict") or {}
    ok(rv.get("verdict") == "correct" and rv.get("minimal") is True,
       "审阅结论与最小改动标记留档", rv.get("verdict"))
    ok(rv.get("citations_ok") == ["src/a.js:1"], "引用被真读校验", rv.get("citations_ok"))
    ok(not res["needs_human"], "验证通过不需要人工介入")
    ok(F.snapshot(repo) == before, "整个路径目标仓库零写入")
    lr = res.get("local_review") or {}
    ok("base" not in lr and "work" not in lr,
       "base/work 文件全文不随结果外泄", list(lr))


def t_agent_pushback_then_verify():
    print("\n[3] verdict=correct 但没跑验证 → 打回要求 local_change_check 再采信")
    repo = make_fixed_repo()
    local = detect(str(repo))
    ai = F.FakeAI([
        _review(summary="看代码应该修好了"),
        _check_tool(),
        _review(summary="沙箱验证通过"),
    ])
    agent = F.agent_for(repo, ai)
    res = agent.run({"id": "LCR-3", "title": "label 显示 BUG"},
                    seed={"local_change": local})
    ok(res["conclusion"] == CONCLUSION_LOCAL_VERIFIED,
       "被打回后真跑验证 → verified", res["conclusion"])
    ok(any("local_change_check" in p["prompt"] for p in ai.prompts[1:]),
       "打回消息明确要求调用 local_change_check")
    ok(res["rounds"] == 3, "共 3 轮（打回占 1 轮）", res["rounds"])

    # 始终不跑的极端情况：只能落未验证，不能冒充已验证
    ai2 = F.FakeAI([_review(summary="没验证也坚持说修好了"),
                    _review(summary="再次坚持")])
    res2 = F.agent_for(repo, ai2).run({"id": "LCR-3b"}, seed={"local_change": local})
    ok(res2["conclusion"] == CONCLUSION_LOCAL_UNVERIFIED,
       "反复拒绝验证 → local_fix_unverified", res2["conclusion"])


def t_agent_partial_then_patch():
    print("\n[4] verdict=partial → 打回要增量补丁；补丁基于工作区原文构建并 verified")
    repo = F.make_repo()
    # 用户本地改动只加了一行注释，并没有修好 BUG
    (repo / "src" / "a.js").write_text(
        "// 用户本地加的注释\nexport const label = 'BUG';\nexport const n = 1;\n",
        encoding="utf-8")
    local = detect(str(repo))
    patch = ("这次把 BUG 改掉。\n"
             "<<<<<<< SEARCH src/a.js\n"
             "// 用户本地加的注释\nexport const label = 'BUG';\n"
             "=======\n"
             "// 用户本地加的注释\nexport const label = 'OK';\n"
             ">>>>>>> REPLACE")
    ai = F.FakeAI([
        _check_tool(),
        _review(verdict="partial", minimal=False,
                summary="只加了注释，BUG 还在", missing=["src/a.js 的 label 仍是 BUG"]),
        patch,
    ])
    agent = F.agent_for(repo, ai)
    res = agent.run({"id": "LCR-4", "title": "label 显示 BUG"},
                    seed={"local_change": local})
    ok(res["conclusion"] == CONCLUSION_VERIFIED,
       "增量补丁通过验证（verified）", res["conclusion"])
    ok(res["attempts"] and res["attempts"][0].get("built") is True,
       "补丁以工作区原文（含本地注释）为 SEARCH 基准构建成功",
       (res["attempts"][0].get("errors") if res["attempts"] else []))
    ok("OK" in (res.get("patch_text") or ""), "产出可采纳的增量补丁")
    lr = res.get("local_review") or {}
    ok((lr.get("verdict") or {}).get("verdict") == "partial"
       and lr.get("outcome") == CONCLUSION_VERIFIED,
       "审阅意见与最终结论都留档", lr.get("outcome"))


def t_agent_insufficient():
    print("\n[5] 判定 wrong 又拿不出补丁 → local_fix_insufficient")
    repo = F.make_repo()
    (repo / "src" / "a.js").write_text(
        "// 用户本地加的注释\nexport const label = 'BUG';\nexport const n = 1;\n",
        encoding="utf-8")
    local = detect(str(repo))
    ai = F.FakeAI([
        _check_tool(),
        _review(verdict="wrong", minimal=False, summary="完全没修到点上",
                missing=["src/a.js 的 label 仍是 BUG"]),
        _review(verdict="wrong", minimal=False, summary="确实给不出补丁，卡在缺接口约定"),
    ])
    res = F.agent_for(repo, ai).run({"id": "LCR-5"}, seed={"local_change": local})
    ok(res["conclusion"] == CONCLUSION_LOCAL_INSUFFICIENT,
       "结论 local_fix_insufficient", res["conclusion"])
    ok(bool((res.get("local_review") or {}).get("verdict", {}).get("missing")),
       "遗漏点被保留下来给人工")


def t_pipeline_local_fix():
    print("\n[6] 端到端 pipeline：提案状态 local_fix / 闸门 sandbox")
    repo = make_fixed_repo()
    before = F.snapshot(repo)
    pipe = AIDefectFixerPipeline(_pipe_cfg(repo))
    pipe.ai = F.FakeAI([
        _check_tool(),
        _review(verdict="correct", minimal=True, summary="本地改动修好了该缺陷",
                findings=["src/a.js:1"]),
    ])
    pipe.analyzer = F.stub_analyzer(pipe.ai, category="UI", root_cause="桩")
    res = pipe.run(defects=[{"id": "LCR-6", "title": "label 显示 BUG",
                             "description": "label 应该是 OK"}], skip_verify=True)[0]
    prop = res["proposal"]
    ok(prop["status"] == "local_fix", "提案状态 local_fix（不是 invalid）", prop["status"])
    ok((prop.get("outcome") or {}).get("kind") == "local_fix_verified",
       "outcome = local_fix_verified", (prop.get("outcome") or {}).get("kind"))
    ok(prop["patch"].get("ok") is False and not prop["patch"].get("files"),
       "没有待采纳的补丁 diff")
    gate = prop.get("gate") or {}
    ok(gate.get("level") == "sandbox" and gate.get("ok") is True,
       "闸门是沙箱真跑且通过（不再显示未校验）", f"{gate.get('level')}/{gate.get('ok')}")
    ok(bool((prop.get("agent") or {}).get("local_review")),
       "提案里留档 local_review（文件/diff/验证/审阅结论）")
    ok(F.snapshot(repo) == before, "流水线全程不写目标仓库")


def t_judge_outcome():
    print("\n[7] judge_outcome：本地改动结论不再落进通用「无法生成补丁」")
    defect = {"id": "LCR-7", "title": "确认卡片间距 8px"}
    analysis = {"read_files": ["a.vue"], "category": "UI"}
    for concl, kind in ((CONCLUSION_LOCAL_VERIFIED, "local_fix_verified"),
                        (CONCLUSION_LOCAL_UNVERIFIED, "local_fix_unverified"),
                        (CONCLUSION_LOCAL_INSUFFICIENT, "local_fix_insufficient")):
        out = judge_outcome(
            defect, analysis,
            {"enabled": True, "conclusion": concl, "rounds": 2, "max_rounds": 4,
             "attempts": [],
             "local_review": {"verdict": {"verdict": "correct",
                                          "summary": "审阅摘要"}}},
            {"ok": False, "errors": []})
        ok(out.kind == kind, f"{concl} → outcome kind {kind}", out.kind)
        ok("审阅摘要" in out.summary, "summary 带上审阅结论摘要", out.summary[:80])
    out = judge_outcome(
        defect, analysis,
        {"enabled": True, "conclusion": CONCLUSION_LOCAL_VERIFIED, "rounds": 2,
         "max_rounds": 4, "attempts": [], "local_review": {}},
        {"ok": False, "errors": []})
    ok(not out.needs_human, "local_fix_verified 不需要人工介入")


def main():
    print("== 本地改动审阅回归 ==")
    t_detect()
    t_agent_verified()
    t_agent_pushback_then_verify()
    t_agent_partial_then_patch()
    t_agent_insufficient()
    t_pipeline_local_fix()
    t_judge_outcome()
    print(f"\n通过 {_PASS} 项，失败 {_FAIL} 项")
    return 1 if _FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
