"""定位服务：把「启发式检索 + 已读窗口」收敛成纯定位产物。

架构约束：
- 定位阶段只产出候选文件、已读取的文件窗口与证据；
- 当 agentic 修复循环启用时，不再让一次成型模型直接产出最终补丁
  （DefectAnalyzer 以 produce_patch=False 运行，省掉重复定位与错误的 JSON 补丁）；
- 已读窗口通过 LocateBundle 传给修复循环，agent 不用从零再 grep/read 一遍。
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from .contracts import LocateBundle

_DEFAULTS = {
    "keywords": [],
    "suspect_files": [],
    "read_files": [],
    "truncation": [],
    "root_cause": "",
    "category": "其他",
    "explanation": "",
    "prevention": "",
    "non_frontend": False,
    "patch_text": "",
    "patch_blocks": [],
    "patch_canonical": "",
    "parse_errors": [],
    "block_count": 0,
    "ai_mode": "",
    "ai_error": "",
    "locate_empty": False,
}

# 传给修复循环的定位窗口上限：控制 prompt 体积，同时在种子上下文里足够定位
_MAX_SEED_FILES = 6
_MAX_CHARS_PER_FILE = 6000
_MAX_TOTAL_CHARS = 18000


def normalize_analysis(analysis: Optional[Dict], defect: Optional[Dict]) -> Dict:
    """补齐旧实现/stub 可能缺失的字段，保持 analysis 对外契约稳定。"""
    out = dict(analysis or {})
    d = defect or {}
    out.setdefault("defect_id", d.get("id") or d.get("issueUUID"))
    out.setdefault("title", d.get("title") or "")
    for k, v in _DEFAULTS.items():
        if k not in out or out[k] is None:
            out[k] = list(v) if isinstance(v, list) else v
    if not out.get("ai_mode"):
        out["ai_mode"] = "unknown"
    out["locate_empty"] = bool(out.get("locate_empty")) or not bool(out.get("read_files"))
    return out


def _read_windows(repo_path: str, files: List[str]) -> Dict[str, str]:
    """读取定位阶段候选文件窗口（stub analyzer 没有 last_windows 时的兜底）。"""
    out: Dict[str, str] = {}
    if not repo_path or not files:
        return out
    root = Path(repo_path).resolve()
    used = 0
    for rel in files[:_MAX_SEED_FILES]:
        rel_posix = str(rel).replace("\\", "/").lstrip("/")
        if not rel_posix or ".." in rel_posix.split("/"):
            continue
        p = root / rel_posix
        try:
            if not p.is_file():
                continue
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        budget = min(_MAX_CHARS_PER_FILE, _MAX_TOTAL_CHARS - used)
        if budget <= 0:
            break
        if len(text) > budget:
            text = text[:budget] + f"\n…（窗口已截断，原文 {len(text)} 字符）"
        out[rel_posix] = text
        used += len(text)
    return out


class LocateService:
    """定位阶段的唯一入口。"""

    def __init__(self, analyzer, *, agent_enabled: bool = True,
                 ai_mode: str = "", repo_path: str = "",
                 produce_patch: Optional[bool] = None):
        self.analyzer = analyzer
        self.agent_enabled = bool(agent_enabled)
        self.ai_mode = str(ai_mode or "")
        self.repo_path = str(repo_path or "")
        # None = 兼容旧行为（定位阶段仍会产出一份候选补丁，作为修复循环失败时的兜底）；
        # 显式 False = 只定位不带候选补丁（消除重复模型调用，适合外部编排统一控预算）。
        self._produce_patch = produce_patch

    @property
    def locate_only(self) -> bool:
        return self._produce_patch is False

    def locate(self, defect: Dict, on_delta=None) -> LocateBundle:
        if self.analyzer is None:
            analysis = normalize_analysis({
                "defect_id": (defect or {}).get("id"),
                "title": (defect or {}).get("title") or "",
                "root_cause": "(无仓库路径，未做代码扫描；仅基于描述给出方向性判断)",
                "ai_mode": self.ai_mode or "unknown",
            }, defect)
            return LocateBundle(analysis=analysis, locate_empty=True)

        analyze = self.analyzer.analyze
        produced_patch = False
        if getattr(self.analyzer, "supports_locate_only", False):
            # 真实 DefectAnalyzer：默认保留一次成型候选（兼容既有外部契约），
            # 调用方也可显式 produce_patch=False 走纯定位。
            produce_patch = True if self._produce_patch is None else bool(self._produce_patch)
            analysis = analyze(defect, on_delta=on_delta, produce_patch=produce_patch)
            produced_patch = bool(produce_patch)
        else:
            # 兼容测试桩 / 外部实现：保持原调用签名
            analysis = analyze(defect, on_delta=on_delta)
            produced_patch = bool(getattr(self.analyzer, "supports_locate_only", False))

        analysis = normalize_analysis(analysis, defect)
        raw_windows = getattr(self.analyzer, "last_windows", None) or {}
        windows: Dict[str, str] = {}
        if isinstance(raw_windows, dict):
            used = 0
            for rel, text in list(raw_windows.items())[:_MAX_SEED_FILES]:
                if not isinstance(text, str):
                    continue
                budget = min(_MAX_CHARS_PER_FILE, _MAX_TOTAL_CHARS - used)
                if budget <= 0:
                    break
                body = text if len(text) <= budget else (
                    text[:budget] + f"\n…（窗口已截断，原文 {len(text)} 字符）")
                windows[str(rel).replace("\\", "/")] = body
                used += len(body)
        if not windows:
            windows = _read_windows(
                self.repo_path, list(analysis.get("read_files") or []))
        return LocateBundle(
            analysis=analysis,
            windows=windows,
            candidate_files=list(analysis.get("suspect_files") or []),
            keywords=list(analysis.get("keywords") or []),
            locate_empty=bool(analysis.get("locate_empty")),
            produced_patch=produced_patch,
        )
