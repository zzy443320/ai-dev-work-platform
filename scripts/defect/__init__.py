"""缺陷修复流水线的领域层：契约、定位服务、补丁服务、证据判定与工作流编排。

老的 `scripts/analyzer.py` / `scripts/fix_agent.py` 仍然保留稳定的底层能力，
但流水线不再自己拼 dict、从空字符串反推失败原因，也不再把「一次成型补丁」
当作与 agentic 修复并列的第二条交付路径：

    pipeline → DefectWorkflow
        ├─ LocateService   （只负责定位：候选窗口 + 证据，不再产出最终补丁）
        ├─ FixAgent        （唯一的修复路径：读代码 → 交补丁 → 沙箱验证 → 自我修正）
        ├─ PatchService    （统一的补丁预览 / 空补丁语义）
        └─ Outcome/证据判定（统一结论：修好了 / 未定位 / 预算耗尽 / 格式被拒 / 后端归因…）
"""

from .contracts import (  # noqa: F401
    EvidenceItem,
    FailureKind,
    LocateBundle,
    Oracle,
    Outcome,
    STAGE_EVIDENCE,
    STAGE_JUDGE,
    STAGE_LOCATE,
    STAGE_REPAIR,
)
from .evidence import build_oracle, collect_evidence, judge_outcome  # noqa: F401
from .locate import LocateService, normalize_analysis  # noqa: F401
from .patch import PatchService  # noqa: F401
from .workflow import DefectWorkflow  # noqa: F401
