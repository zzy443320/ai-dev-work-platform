"""缺陷修复工作流：把定位 → 页面证据 → 修复 → 判定 → 补丁/闸门 串成单一控制流。

与旧 `pipeline._process_one` 的区别：
- 定位阶段通过 LocateService 产出 LocateBundle（含已读窗口），传给修复循环复用；
- 修复阶段只有一个交付路径：agentic FixAgent（agent 关闭/mock 时才退回一次成型）；
- 结论由 `judge_outcome` 统一生成 `Outcome`（含失败阶段与真实原因），空补丁
  不再伪造 SEARCH/REPLACE 解析错误；
- 每条工单记录验收判据（Oracle）与证据清单，供提案、UI、postmortem 使用。
"""
from __future__ import annotations

from datetime import datetime
from typing import Callable, Dict, List, Optional

from .. import event_log
from .contracts import (
    FailureKind,
    STAGE_EVIDENCE,
    STAGE_JUDGE,
    STAGE_LOCATE,
    STAGE_REPAIR,
)
from .evidence import build_oracle, collect_evidence, judge_outcome
from .local_changes import detect as detect_local_changes
from .locate import LocateService
from .patch import PatchService

_LOCAL_KINDS = (FailureKind.LOCAL_FIX_VERIFIED, FailureKind.LOCAL_FIX_UNVERIFIED,
                FailureKind.LOCAL_FIX_INSUFFICIENT)


def _emit(emit, evt: Dict) -> None:
    if emit is None:
        return
    try:
        emit(evt)
    except Exception:
        pass


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class DefectWorkflow:
    """单条工单的工作流编排器（无状态：每条工单新建 / 复用同一个 pipeline 服务集）。"""

    def __init__(self, pipeline):
        self.p = pipeline
        self.patch_service = PatchService(getattr(pipeline, "repo_path", "") or "")

    # ------------------------------------------------------------------ stages
    def _locate(self, defect: Dict, did: str, on_delta, emit) -> Dict:
        _emit(emit, {"type": "stage", "stage": "locate", "status": "start",
                     "defect": did, "detail": "关键词抽取 + git grep 扫描…"})
        analyzer = getattr(self.p, "analyzer", None)
        agent_enabled = bool(getattr(self.p, "agent_enabled", True))
        ai_mode = str(getattr(getattr(self.p, "ai", None), "mode", "") or "")
        locate = LocateService(
            analyzer, agent_enabled=agent_enabled, ai_mode=ai_mode,
            repo_path=getattr(self.p, "repo_path", "") or "",
        ).locate(defect, on_delta=on_delta)
        analysis = locate.analysis
        print(f"  [analyze] category={analysis.get('category')} mode={analysis.get('ai_mode')} "
              f"blocks={analysis.get('block_count')}")
        if analysis.get("ai_error"):
            _emit(emit, {"type": "stage", "stage": "locate", "status": "warn",
                         "defect": did,
                         "detail": f"AI 分析异常：{analysis['ai_error'][:160]}"})
        elif analysis.get("locate_empty"):
            _emit(emit, {"type": "stage", "stage": "locate", "status": "warn",
                         "defect": did,
                         "detail": "未定位到嫌疑文件（护栏触发，不让模型盲猜）"})
        else:
            files = "、".join(analysis.get("suspect_files") or []) or "-"
            _emit(emit, {"type": "stage", "stage": "locate", "status": "done",
                         "defect": did,
                         "detail": f"定位到 {len(analysis.get('suspect_files') or [])} 个嫌疑文件：{files}"})
        return locate

    def _page_evidence(self, defect: Dict, did: str, skip_verify: bool,
                       on_delta, emit) -> tuple:
        _emit(emit, {"type": "stage", "stage": "evidence", "status": "start",
                     "defect": did, "detail": "采集修复前页面现场（复刻操作 + 截图）…"})
        verify, page = self.p._page_evidence(did, defect, skip_verify, on_delta, emit)
        _emit(emit, {"type": "stage", "stage": "evidence", "status": "done",
                     "defect": did,
                     "detail": f"页面现场：{(verify or {}).get('status') or 'skipped'}"})
        return verify, page

    def _repair(self, defect: Dict, did: str, locate, analysis: Dict, page: Dict,
                verify: Dict, oracle, emit, should_cancel,
                local_change: Optional[Dict] = None) -> Dict:
        return self.p._run_agent(
            defect, analysis, page, did, emit, verify,
            should_cancel=should_cancel, locate=locate, oracle=oracle,
            local_change=local_change,
        )

    @staticmethod
    def _local_gate(agent: Dict, outcome) -> Dict:
        """本地改动审阅的闸门：用它在沙箱里真跑过的结果（命令 + 页面复验），不伪造「未校验」。"""
        lr = agent.get("local_review") or {}
        lc = lr.get("check") or {}
        checks = []
        for name, item in (lc.get("checks") or {}).items():
            checks.append({
                "name": name, "cmd": item.get("cmd", ""), "kind": "command",
                "returncode": item.get("returncode", -1), "ok": bool(item.get("ok")),
                "skipped": False, "seconds": item.get("seconds", 0),
                "output_tail": (item.get("output") or "")[-3000:],
            })
        page = lc.get("page_after") or {}
        if page:
            checks.append({
                "name": "local-page-reverify",
                "cmd": "沙箱页面复验（套上本地改动后）", "kind": "page",
                "returncode": 0 if page.get("verdict") == "gone" else 1,
                "ok": page.get("verdict") == "gone", "skipped": False, "seconds": 0,
                "output_tail": str(page.get("evidence") or page.get("reason") or "")[:3000],
            })
        verified = outcome.kind == FailureKind.LOCAL_FIX_VERIFIED
        return {
            "level": "sandbox",
            "ok": verified,
            "checks": checks,
            "notes": [outcome.summary] + list(agent.get("notes") or []),
            "failed_checks": [] if verified else ["local-change-review"],
            "verification": lc.get("verification") or {},
        }

    def _choose_patch_text(self, analysis: Dict, agent: Dict) -> tuple:
        """修复循环优先；它没产出任何补丁时，定位阶段的一次成型候选作为兼容兜底。

        返回 (patch_text, fallback_used)。fallback 会如实标进 Outcome / run_record，
        避免「拿一次成型猜测冒充沙箱验证结果」。
        """
        agent_patch = str(agent.get("patch_text") or "").strip()
        if agent_patch:
            return agent_patch, False
        analysis_patch = str(analysis.get("patch_text") or "").strip()
        if analysis_patch:
            return analysis_patch, True
        return "", False

    def _judge(self, defect: Dict, analysis: Dict, agent: Dict, patch_text: str,
               gate: Optional[Dict], verify: Dict, oracle,
               preview: Optional[Dict] = None,
               fallback_used: bool = False) -> tuple:
        if patch_text:
            patch = dict(preview) if preview is not None else self.patch_service.preview(patch_text)
            patch["patch_text"] = patch_text
        else:
            patch = None
        provisional = {
            "ok": bool(patch and patch.get("ok")),
            "errors": list((patch or {}).get("errors") or []),
        }
        outcome = judge_outcome(
            defect, analysis, agent, provisional, gate=gate, verify=verify,
            oracle=oracle,
            agent_enabled=bool(getattr(self.p, "agent_enabled", True)),
            ai_mode=str(getattr(getattr(self.p, "ai", None), "mode", "") or ""),
            fallback_used=fallback_used,
        )
        if patch is None:
            patch = PatchService.empty_patch(outcome.summary, outcome.to_dict())
        elif not patch.get("ok"):
            # 补丁文本存在但被补丁引擎拒绝：保留引擎的精确错误，同时用统一结论说明失败原因
            merged = list(dict.fromkeys(
                list(outcome.errors or []) + list(patch.get("errors") or [])))
            patch["errors"] = merged[:8]
        patch["patch_text"] = patch_text
        patch["outcome"] = outcome.to_dict()
        evidence = collect_evidence(agent, gate, verify)
        return patch, outcome, evidence

    # -------------------------------------------------------------------- run
    def run_defect(self, defect: Dict, *, skip_verify: bool = False,
                   on_delta=None, emit=None, should_cancel=None) -> Dict:
        did = str((defect or {}).get("id") or "local")
        started = _now()
        stages: List[str] = [STAGE_LOCATE]

        locate = self._locate(defect, did, on_delta, emit)
        analysis = locate.analysis
        oracle = build_oracle(defect, analysis)
        # 定位-only 模式没有模型分析，category 先按判据类型补齐，避免 UI/归类器只看到「其他」
        if str(analysis.get("category") or "") in ("", "其他"):
            analysis["category"] = {"ui": "UI", "api": "接口", "logic": "逻辑"}.get(
                oracle.kind, "其他")

        # 工作区里已有用户自己改的代码：当作「待审本地改动」交给修复循环验证，
        # 而不是让它默认算进基线（否则模型会以为仓库已经修好、无补丁可出）。
        local_change: Dict = {}
        try:
            local_change = detect_local_changes(getattr(self.p, "repo_path", "") or "")
        except Exception:
            local_change = {}
        if local_change.get("files"):
            names = "、".join(str(f.get("path")) for f in local_change["files"])
            _emit(emit, {"type": "stage", "stage": "locate", "status": "done",
                         "defect": did,
                         "detail": f"检测到工作区 {len(local_change['files'])} 个未提交改动"
                                   f"（将作为本地改动审阅）：{names}"})

        verify, page = self._page_evidence(
            defect, did, skip_verify, on_delta, emit)
        stages.append(STAGE_EVIDENCE)

        stages.append(STAGE_REPAIR)
        agent = self._repair(defect, did, locate, analysis, page, verify,
                             oracle, emit, should_cancel, local_change=local_change)

        # 定位阶段（produce_patch=False）没让模型写根因时，用修复循环的真实结论回填
        if not str(analysis.get("root_cause") or "").strip():
            summary = str(agent.get("final_summary") or "").strip()
            notes = [str(n) for n in (agent.get("notes") or []) if str(n).strip()]
            filled = summary or (notes[0] if notes else "")
            if filled:
                analysis["root_cause"] = filled[:1200]
        if not str(analysis.get("explanation") or "").strip() and agent.get("notes"):
            analysis["explanation"] = "；".join(
                str(n) for n in (agent.get("notes") or [])[:3])[:1200]

        patch_text, fallback_used = self._choose_patch_text(analysis, agent)
        preview: Optional[Dict] = None
        gate: Optional[Dict] = None
        if patch_text:
            # 先按真实仓库预览一次，确认 patch.ok，再走沙箱闸门
            preview = self.patch_service.preview(patch_text)
            if preview.get("ok") and getattr(self.p, "fixer", None):
                gate = self.p._gate_of(agent, preview)
        patch, outcome, evidence = self._judge(
            defect, analysis, agent, patch_text, gate, verify, oracle,
            preview=preview, fallback_used=fallback_used)

        if patch.get("ok"):
            _emit(emit, {"type": "stage", "stage": "patch", "status": "done",
                         "defect": did,
                         "detail": f"补丁构建成功：{len(patch.get('blocks') or [])} 个块 → "
                                   f"{', '.join(patch.get('files') or [])}"})
            if gate is None:
                gate = self.p._gate_of(agent, patch)
        elif outcome.kind in _LOCAL_KINDS:
            # 本地改动审阅不是「补丁构建失败」：没有可采纳的 diff，但沙箱里有真跑过的证据
            gate = self._local_gate(agent, outcome)
            _emit(emit, {"type": "stage", "stage": "patch",
                         "status": "done" if outcome.kind == FailureKind.LOCAL_FIX_VERIFIED
                         else "warn",
                         "defect": did,
                         "detail": f"本地改动审阅结论：{outcome.kind}"})
        else:
            reason = outcome.summary or "；".join((patch.get("errors") or [])[:2]) \
                or "补丁未构建成功"
            _emit(emit, {"type": "stage", "stage": "patch", "status": "warn",
                         "defect": did, "detail": f"没有可应用补丁：{reason}"})
            gate = {"level": "none", "ok": False, "checks": [],
                    "notes": ["补丁未构建成功，未执行验收", outcome.summary],
                    "failed_checks": []}

        # 后端归因属于一等结论：让前端/归类器能直接识别（而不是落进通用“无法生成补丁”）
        if outcome.kind in ("backend_issue", "backend_issue_unverified"):
            analysis["non_frontend"] = True

        outcome_dict = outcome.to_dict()
        outcome_dict["evidence"] = evidence
        agent["outcome"] = outcome_dict
        agent["oracle"] = oracle.to_dict()
        agent["evidence"] = evidence
        analysis["outcome"] = outcome_dict
        analysis["oracle"] = oracle.to_dict()
        stages.append(STAGE_JUDGE)

        run_record = {
            "started_at": started,
            "finished_at": _now(),
            "stages": stages,
            "oracle": oracle.to_dict(),
            "evidence": evidence,
            "outcome": outcome_dict,
            "locate": {
                "produced_patch": locate.produced_patch,
                "windows": len(locate.windows),
                "candidate_files": len(locate.candidate_files),
            },
            "legacy_fallback": bool(fallback_used),
            "local_change": {
                "files": [f.get("path") for f in (local_change.get("files") or [])],
                "reviewed": bool(agent.get("local_review")),
                "outcome": (agent.get("local_review") or {}).get("outcome", ""),
            } if local_change else {},
            "agent": {
                "enabled": bool(agent.get("enabled")),
                "conclusion": agent.get("conclusion") or "",
                "rounds": agent.get("rounds") or 0,
                "attempts": len(agent.get("attempts") or []),
            },
        }
        try:
            event_log.log_event(
                "info", "defect", f"WORKFLOW_{outcome.kind.upper()}",
                f"工单 {did} 工作流结论：{outcome.summary[:180]}",
                module="defect", trace=did,
                ctx={"工单": did, "阶段": outcome.stage, "结论": outcome.kind},
            )
        except Exception:
            pass
        return {
            "locate": locate,
            "analysis": analysis,
            "verify": verify,
            "page": page,
            "agent": agent,
            "patch": patch,
            "gate": gate,
            "oracle": oracle,
            "outcome": outcome,
            "evidence": evidence,
            "run_record": run_record,
        }
