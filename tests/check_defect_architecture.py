# -*- coding: utf-8 -*-
"""缺陷流水线架构回归：领域契约 / 单一修复路径 / 定位窗口交接 / 真实失败语义。

覆盖这次重构的四个地基（全部离线、临时仓库、假模型）：
1. 定位阶段 `produce_patch=False` 只定位不产补丁，并把已读窗口交给修复循环复用；
2. 内容级命中（_content_scan）批量扫描 + 注释过滤 + 不再被前面的短语吃光名额；
3. 统一 Outcome：0 次补丁尝试 / 轮次耗尽 / 格式被拒 / 后端归因不再伪装成
   「模型没给出可用 SEARCH/REPLACE 块」；
4. 最后一轮 0 补丁尝试的 give_up 会被宽限（时间富余时允许补查后交补丁），
   而不是把还没干活的工单直接判死。
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "tests"))

import check_fix_agent as F  # noqa: E402
from fixture_defect import TEST_DEFECT  # noqa: E402
from scripts.analyzer import DefectAnalyzer  # noqa: E402
from scripts.defect.contracts import LocateBundle  # noqa: E402
from scripts.defect.evidence import build_oracle, judge_outcome  # noqa: E402
from scripts.defect.locate import LocateService  # noqa: E402
from scripts.defect.patch import PatchService  # noqa: E402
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


class _NoAI:
    """定位-only 模式绝不能调用模型：被调就抛错。"""
    mode = "openai"
    model = "stub"

    def complete(self, *a, **k):
        raise AssertionError("produce_patch=False 时不应调用模型生成补丁")

    def complete_text(self, *a, **k):
        raise AssertionError("定位阶段不应调用 complete_text")


def _init_git(repo: Path):
    def g(*args):
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
                       cwd=str(repo), capture_output=True)
    g("init", "-b", "main")
    g("add", "-A")
    g("commit", "-m", "init")


def _pipe_cfg(repo: Path, **agent_cfg):
    return {
        "ones": {"base_url": "", "token": "", "project_uuid": ""},
        "ai": {"model": "x", "api_key": ""},
        "repo": {"path": str(repo), "branch": "main"},
        "gate": {"commands": [{"name": "check", "cmd": F.CHECK_CMD}]},
        "agent": {"max_rounds": 2, "deadline_seconds": 120, "max_stall": 9,
                  "repro": "off", **agent_cfg},
        "playwright": {"base_url": "http://127.0.0.1:1",
                       "screenshot_dir": str(F._tempdir("arch-shots-"))},
        "knowledge_base": {"output_dir": str(F._tempdir("arch-kb-"))},
        "proposals": {"output_dir": str(F._tempdir("arch-props-"))},
        "artifacts": {"output_dir": str(F._tempdir("arch-arts-"))},
    }


def t_locate_only_and_handoff():
    print("\n[1] 定位只定位 + 已读窗口交接给修复循环")
    repo = F.make_repo()
    defect = {"id": "ARCH-1", "title": "label 显示 BUG"}
    ana = DefectAnalyzer(str(repo), _NoAI())
    out = ana.analyze(defect, produce_patch=False)
    ok(out.get("locate_only") is True, "produce_patch=False 标记落在 analysis 里")
    ok(out.get("patch_text") == "" and (out.get("block_count") or 0) == 0,
       "定位阶段不产出补丁文本", out.get("patch_text"))
    ok(bool(out.get("read_files")), "定位阶段仍产出嫌疑/已读文件", out.get("read_files"))
    ok(bool(ana.last_windows), "已读窗口被保存到 last_windows",
       list(ana.last_windows))

    bundle = LocateService(ana, agent_enabled=True, ai_mode="openai",
                           repo_path=str(repo), produce_patch=False).locate(defect)
    ok(isinstance(bundle, LocateBundle) and bundle.produced_patch is False,
       "LocateService 支持纯定位模式（produce_patch=False）", bundle.produced_patch)
    ok(bool(bundle.windows) and bundle.windows == ana.last_windows,
       "LocateBundle 携带已读窗口", list(bundle.windows))

    oracle = build_oracle({"title": "确认卡片距离上面内容间距改为 8px"}, {})
    ok(oracle.kind == "ui", "UI 间距类工单得到 UI 验收判据", oracle.kind)
    agent = F.agent_for(repo, F.FakeAI([F.patch_reply()]))
    seed_text = agent._seed_text(
        defect,
        {"analysis": out, "locate_windows": bundle.windows,
         "oracle": oracle.to_dict()},
        {})
    ok("定位阶段已读取的文件窗口" in seed_text, "种子 prompt 复用了定位窗口")
    ok("验收判据（Oracle" in seed_text, "种子 prompt 注入了验收判据")


def t_content_scan_not_starved():
    print("\n[2] 内容级命中：批量扫描 + 注释过滤 + 真组件不被前置短语挤掉")
    tmp = Path(tempfile.mkdtemp(prefix="arch-scan-"))
    try:
        (tmp / "packages" / "locale").mkdir(parents=True)
        (tmp / "packages" / "ai").mkdir(parents=True)
        (tmp / "packages" / "locale" / "zh-CN.ts").write_text(
            "export default {\n  reasoning: '已完成思考',\n  confirm: '确认创建',\n};\n",
            encoding="utf-8")
        (tmp / "packages" / "locale" / "zh-TW.ts").write_text(
            "export default {\n  reasoning: '已完成思考',\n  confirm: '確認創建',\n};\n",
            encoding="utf-8")
        (tmp / "packages" / "ai" / "speech-config.vue").write_text(
            "/** 根据当前 AI 门户类型创建，区分云枢Bot与智能工作台的提示文案 */\n"
            "<template><div /></template>\n", encoding="utf-8")
        (tmp / "packages" / "ai" / "confirm-card.vue").write_text(
            "<template>\n  <div class=\"confirm-card\">确认创建</div>\n</template>\n",
            encoding="utf-8")
        _init_git(tmp)
        a = DefectAnalyzer(str(tmp), None)
        phrases = ["已完成思考", "智能工作台", "确认创建"]
        hits = a._content_scan(phrases, max_files=2)
        ok("packages/ai/confirm-card.vue" in hits,
           "真正的确认卡片组件进入命中（前置短语不再吃光名额）", list(hits))
        ok("packages/ai/speech-config.vue" not in hits,
           "只在注释里出现的短语不再把无关文件置顶")
        info = hits.get("packages/ai/confirm-card.vue") or {}
        ok(any("确认创建" in s for s in (info.get("samples") or [])),
           "命中样本包含可写进 SEARCH 的原文", info.get("samples"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def t_truthful_outcome():
    print("\n[3] 统一 Outcome：真实失败原因不再伪装成 SEARCH/REPLACE 解析错误")
    defect = {"id": "ARCH-2", "title": "确认卡片距离上面内容间距改为 8px"}
    analysis = {"read_files": ["a.vue"], "locate_empty": False,
                "parse_errors": ["模型返回了分析但未给出 SEARCH/REPLACE 补丁块"]}
    agent = {"enabled": True, "conclusion": "not_converged", "rounds": 7,
             "max_rounds": 7, "attempts": [],
             "trace": [{"kind": "tool", "tool": "repo_read"}],
             "notes": ["模型主动认输：最后一轮无法再读那个文件"],
             "final_summary": "最后一轮无法再读那个文件"}
    out = judge_outcome(defect, analysis, agent, {"ok": False, "errors": []})
    ok(out.kind == "rounds_exhausted", "0 补丁尝试 + 轮次顶格 → rounds_exhausted", out.kind)
    ok(out.stage == "locate", "归因到定位/查证阶段", out.stage)
    ok("7/7" in out.summary and "0 次补丁尝试" in out.summary,
       "摘要说清轮次与 0 次补丁尝试", out.summary)
    ok(not any("没有解析出任何可用的 SEARCH/REPLACE" in e for e in out.errors),
       "不再输出伪造的 SEARCH 解析错误", out.errors)
    ok(out.oracle_kind == "ui", "Outcome 带验收判据类型", out.oracle_kind)

    empty = PatchService.empty_patch(out.summary, out.to_dict())
    ok(empty["ok"] is False and empty["errors"] == out.errors,
       "空补丁使用统一 Outcome 的错误说明", empty["errors"][:1])
    ok(not any("SEARCH/REPLACE" in e for e in empty["errors"]),
       "空补丁里没有假 SEARCH 报错", empty["errors"])

    rejected = judge_outcome(
        defect, analysis,
        {"enabled": True, "conclusion": "not_converged", "rounds": 2,
         "max_rounds": 4, "attempts": [
             {"built": False, "errors": ["src/a.vue#1: SEARCH 未匹配到原文件内容"]}],
         "notes": []},
        {"ok": False, "errors": ["src/a.vue#1: SEARCH 未匹配到原文件内容"]})
    ok(rejected.kind == "patch_rejected", "有补丁尝试但匹配失败 → patch_rejected",
       rejected.kind)
    ok(any("SEARCH" in e for e in rejected.errors), "保留补丁引擎的精确错误",
       rejected.errors)

    backend = judge_outcome(
        defect, analysis,
        {"enabled": True, "conclusion": "backend_issue", "rounds": 1,
         "max_rounds": 4, "attempts": [],
         "verdict": {"kind": "backend_issue", "handoff": "后端统一返回结构"}},
        {"ok": False, "errors": []})
    ok(backend.kind == "backend_issue", "后端归因保持一等结论", backend.kind)


def t_pipeline_outcome_and_grace():
    print("\n[4] pipeline：单一修复路径 / 结构化结果 / 最后一轮认输宽限")
    # a) 0 尝试失败：错误说明是真实原因，不是空补丁解析产物
    repo = F.make_repo()
    before = F.snapshot(repo)
    defect = {"id": "ARCH-3", "title": "确认卡片距离上面内容间距改为 8px",
              "description": "确认卡片与上方内容间距 8px"}
    pipe = AIDefectFixerPipeline(_pipe_cfg(repo, give_up_grace_rounds=0))
    pipe.ai = F.FakeAI(["我先看看。" * 4,
                        json.dumps({"action": "give_up", "reason": "缺少卡片文件"},
                                   ensure_ascii=False)])
    pipe.analyzer = F.stub_analyzer(pipe.ai, category="UI",
                                    root_cause="桩：定位窗口未包含卡片组件")
    res = pipe.run(defects=[defect], skip_verify=True)[0]
    prop = res["proposal"]
    ok(prop["status"] == "invalid" and (prop["patch"]["errors"] or []),
       "失败提案仍落 invalid 且带真实错误", prop["patch"]["errors"][:1])
    ok(not any("没有解析出任何可用的 SEARCH/REPLACE" in str(e)
               for e in prop["patch"]["errors"]),
       "errors 不再伪造「没有解析出 SEARCH/REPLACE 块」")
    outcome = prop.get("outcome") or {}
    ok(outcome.get("kind") in ("rounds_exhausted", "model_gave_up", "stalled"),
       "提案带统一结论 kind", outcome.get("kind"))
    ok((prop.get("oracle") or {}).get("kind") == "ui", "提案带 Oracle 判据",
       prop.get("oracle"))
    ok(bool(prop.get("run_record", {}).get("stages")),
       "提案带运行记录（阶段/证据/结论）",
       (prop.get("run_record") or {}).get("stages"))
    ok(F.snapshot(repo) == before, "整个失败路径仓库零写入")

    # b) 最后一轮 0 尝试的 give_up：时间富余时追加宽限，补查后交补丁转绿
    repo2 = F.make_repo()
    pipe2 = AIDefectFixerPipeline(_pipe_cfg(repo2, give_up_grace_rounds=2))
    pipe2.ai = F.FakeAI([
        "我先看看。" * 4,                                   # 第 1/2 轮：真空转
        json.dumps({"action": "give_up", "reason": "最后一轮无法再读那个文件"},
                   ensure_ascii=False),                     # 第 2/2 轮：被暂缓
        json.dumps({"action": "call", "tool": "repo_read",
                    "arguments": {"path": "src/a.js"}}),   # 宽限第 3 轮：补读
        F.patch_reply("OK"),                                # 宽限第 4 轮：交补丁
    ])
    pipe2.analyzer = F.stub_analyzer(pipe2.ai)
    res2 = pipe2.run(defects=[TEST_DEFECT], skip_verify=True)[0]
    ag2 = res2["agent"]
    ok(ag2.get("conclusion") == F.CONCLUSION_VERIFIED,
       "最后一轮认输被宽限后能补查并转绿", ag2.get("conclusion"))
    ok(ag2.get("rounds") == 4 and ag2.get("extra_rounds_granted") == 2,
       "宽限轮次被如实记账", f"{ag2.get('rounds')} / {ag2.get('max_rounds')}")
    ok(any(t.get("kind") == "grace" for t in ag2.get("trace") or []),
       "轨迹里记录认输被暂缓")
    prompts = [p.get("prompt", "") for p in pipe2.ai.prompts]
    ok(any("认输被暂缓" in p for p in prompts), "宽限原因明确回喂给了模型")
    ok(res2["patch"].get("ok") and (res2["proposal"].get("outcome") or {}).get("kind")
       == "verified", "宽限后的补丁走完整验证并产出 verified", res2["patch"].get("ok"))


def main():
    print("== 缺陷流水线架构回归（领域契约 / 单一修复路径 / 失败语义）==")
    t_locate_only_and_handoff()
    t_content_scan_not_starved()
    t_truthful_outcome()
    t_pipeline_outcome_and_grace()
    print(f"\n通过 {_PASS} 项，失败 {_FAIL} 项")
    return 1 if _FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
