"""缺陷修复流水线的领域契约（纯数据结构，不依赖上层实现）。

设计目标：把「定位结果 / 验收判据 / 证据 / 结论」从散落的 dict 字段收敛成
显式对象，上层编排、UI 与失败归类都读同一套语义。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

# 工作流阶段：写进 outcome / run_record，定位失败与修复失败不再混成一句话
STAGE_LOCATE = "locate"
STAGE_EVIDENCE = "evidence"
STAGE_REPAIR = "repair"
STAGE_JUDGE = "judge"


class FailureKind:
    """统一的结论/失败类型枚举（字符串值便于直接落 JSON 给前端/归类器）。"""

    VERIFIED = "verified"
    CHECKS_PASS = "checks_pass"
    UNVERIFIED = "unverified"
    SYMPTOM_PERSISTS = "symptom_persists"
    ADAPTED_PENDING_BACKEND = "adapted_pending_backend"
    BACKEND_ISSUE = "backend_issue"
    BACKEND_ISSUE_UNVERIFIED = "backend_issue_unverified"
    # 工作区已有用户自己的未提交改动：审阅它，而不是另出补丁
    LOCAL_FIX_VERIFIED = "local_fix_verified"
    LOCAL_FIX_UNVERIFIED = "local_fix_unverified"
    LOCAL_FIX_INSUFFICIENT = "local_fix_insufficient"
    SANDBOX_UNAVAILABLE = "sandbox_unavailable"
    MODEL_UNAVAILABLE = "model_unavailable"
    CANCELLED = "cancelled"
    AGENT_ERROR = "agent_error"
    LOCATE_EMPTY = "locate_empty"
    ROUNDS_EXHAUSTED = "rounds_exhausted"
    STALLED = "stalled"
    MODEL_GAVE_UP = "model_gave_up"
    BUDGET_EXHAUSTED = "budget_exhausted"
    NO_PATCH = "no_patch"
    PATH_NOT_FOUND = "path_not_found"
    PATCH_REJECTED = "patch_rejected"
    LEGACY_PATCH = "legacy_patch"
    LEGACY_NO_PATCH = "legacy_no_patch"


@dataclass
class Outcome:
    """一次缺陷处理的统一结论。`errors` 是会直接展示给人工的失败原因。"""

    kind: str
    stage: str
    summary: str
    detail: str = ""
    needs_human: bool = True
    has_patch: bool = False
    errors: List[str] = field(default_factory=list)
    evidence_strength: str = ""
    agent_conclusion: str = ""
    oracle_kind: str = ""

    def to_dict(self) -> Dict:
        return {
            "kind": self.kind,
            "stage": self.stage,
            "summary": self.summary,
            "detail": self.detail,
            "needs_human": bool(self.needs_human),
            "has_patch": bool(self.has_patch),
            "errors": list(self.errors),
            "evidence_strength": self.evidence_strength,
            "agent_conclusion": self.agent_conclusion,
            "oracle_kind": self.oracle_kind,
        }


@dataclass
class Oracle:
    """这条缺陷「修好了」的验收判据。先立判据，再动手修。"""

    kind: str = "generic"
    summary: str = ""
    required_evidence: List[str] = field(default_factory=list)
    weak_evidence: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "kind": self.kind,
            "summary": self.summary,
            "required_evidence": list(self.required_evidence),
            "weak_evidence": list(self.weak_evidence),
        }

    def seed_text(self) -> str:
        if not self.summary and not self.required_evidence:
            return ""
        lines = [f"- 缺陷类型：{self.kind}"]
        if self.summary:
            lines.append(f"- 判据：{self.summary}")
        if self.required_evidence:
            lines.append("- 期望证据：" + "；".join(self.required_evidence))
        if self.weak_evidence:
            lines.append("- 仅这些证据算弱证据：" + "；".join(self.weak_evidence))
        return "\n".join(lines)


@dataclass
class EvidenceItem:
    """统一证据项：命令 / 复现用例 / 页面 / 截图 / 契约引用。"""

    kind: str
    name: str
    ok: Optional[bool]
    detail: str = ""
    source: str = ""

    def to_dict(self) -> Dict:
        return {
            "kind": self.kind,
            "name": self.name,
            "ok": self.ok,
            "detail": self.detail,
            "source": self.source,
        }


@dataclass
class LocateBundle:
    """定位阶段产物：分析摘要 + 已读取窗口 + 候选/证据。"""

    analysis: Dict = field(default_factory=dict)
    windows: Dict[str, str] = field(default_factory=dict)
    candidate_files: List[str] = field(default_factory=list)
    keywords: List[str] = field(default_factory=list)
    locate_empty: bool = False
    produced_patch: bool = False

    def to_seed(self) -> Dict:
        """传给 FixAgent 种子的最小集合：让 agent 复用定位已读到的原文。"""
        return {
            "windows": dict(self.windows),
            "candidates": list(self.candidate_files),
            "keywords": list(self.keywords),
            "locate_empty": bool(self.locate_empty),
        }
