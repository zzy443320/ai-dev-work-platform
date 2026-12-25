"""补丁服务：统一的补丁预览与空补丁语义。

`CodeFixer.preview` 与流水线共用这一份实现（纯内存、不落盘），空补丁不再
伪装成「模型没给出 SEARCH/REPLACE 块」—— 调用方传入真实 Outcome 生成错误说明。
"""
from __future__ import annotations

from typing import Dict, List, Optional

from ..patch_engine import Block, build_patch, parse_blocks


class PatchService:
    def __init__(self, repo_path: str = ""):
        self.repo_path = str(repo_path or "")

    def preview(self, patch_text: str, repo_path: Optional[str] = None) -> Dict:
        repo = self.repo_path if repo_path is None else str(repo_path)
        blocks, parse_errors = parse_blocks(patch_text or "")
        result = build_patch(repo, blocks)
        return {
            "ok": result.ok,
            "blocks": [
                {
                    "file_path": b.file_path,
                    "search": b.search,
                    "replace": b.replace,
                    "match_mode": b.match_mode,
                    "match_start": b.match_start,
                }
                for b in blocks
            ],
            "changes": [
                {
                    "file_path": c.file_path,
                    "applied_blocks": c.applied_blocks,
                    "error": c.error,
                    "warnings": c.warnings,
                    "diff": c.diff(),
                    "stats": c.stats(),
                }
                for c in result.changes
            ],
            "errors": list(dict.fromkeys(result.errors + parse_errors)),
            "rejected": result.rejected,
            "warnings": result.warnings,
            "combined_diff": result.combined_diff(),
            "files": result.files(),
            "patched_contents": {
                c.file_path: c.patched for c in result.changes
                if c.ok and c.patched
            },
        }

    @staticmethod
    def parse(patch_text: str):
        return parse_blocks(patch_text or "")

    @staticmethod
    def build(repo_path: str, blocks: List[Block]):
        return build_patch(repo_path, blocks)

    @staticmethod
    def empty_patch(reason: str, outcome: Optional[Dict] = None) -> Dict:
        """没有补丁文本时的标准提案 patch 结构（保留前端兼容字段）。"""
        o = outcome or {}
        errors = [str(e) for e in (o.get("errors") or []) if str(e).strip()]
        if not errors:
            errors = [str(reason or o.get("summary") or "未生成可应用补丁")]
        return {
            "ok": False,
            "blocks": [],
            "changes": [],
            "errors": errors[:6],
            "rejected": [],
            "warnings": [],
            "combined_diff": "",
            "files": [],
            "patched_contents": {},
            "patch_text": "",
            "reason": str(o.get("summary") or reason or errors[0]),
            "outcome": o or None,
        }
