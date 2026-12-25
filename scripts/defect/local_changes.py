# -*- coding: utf-8 -*-
"""工作区未提交改动检测：把「用户本地已经改了代码」变成可审阅、可验证的候选补丁。

为什么需要它：修复循环读的是**真实工作区**（含未提交改动），沙箱默认也把改动同步进去
当基线。用户自己先修过再跑流水线时，模型看到的「基线」已经是修好的代码，既没法再出
补丁，也拿不到「未修复 → 修复后」的对比证据——只能误判成「基线已满足需求」认输。

这里只做一件事：用 `git diff HEAD` 找出被修改的**已跟踪文件**，同时取出
  - `base`：HEAD 版本内容（= 未包含本地改动的基线，沙箱用它跑「修复前」）；
  - `work`：工作区当前内容（= 用户的本地改动，沙箱验证时再套回去）；
  - `diff`：两者之间的 unified diff（进 prompt 与提案给人看）。
`base` / `work` 只在内存里交给 FixAgent 切换沙箱用，落盘进提案前会被 `public_summary` 摘掉。

刻意只收「已跟踪且被修改」（`--diff-filter=M`）的文件：新建/删除/改名文件补丁引擎
本来就不支持增量改，且 base 侧可能不存在内容。不可读或二进制的文件直接跳过。
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Dict, List

MAX_FILES = 8
MAX_DIFF_CHARS = 12000
MAX_PER_FILE_CHARS = 4000


def _git(repo: Path, *args: str, timeout: int = 60) -> tuple:
    try:
        proc = subprocess.run(["git", "-C", str(repo), *args],
                              capture_output=True, timeout=timeout)
    except Exception as e:
        return -1, b"", str(e).encode("utf-8", "replace")
    return proc.returncode, proc.stdout or b"", proc.stderr or b""


def _decode(raw: bytes) -> str:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("gbk", errors="replace")
    # 统一成 LF：沙箱 write 走文本模式（Windows 会再把 LF 写回 CRLF），
    # 留着 CRLF 写进去会变成 CRCRLF，把文件改坏。
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _count_lines(diff_text: str) -> tuple:
    added = removed = 0
    for line in diff_text.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            added += 1
        elif line.startswith("-") and not line.startswith("---"):
            removed += 1
    return added, removed


def detect(repo_path: str, *, max_files: int = MAX_FILES,
           max_diff_chars: int = MAX_DIFF_CHARS) -> Dict:
    """检测工作区里相对 HEAD 被修改的已跟踪文件。没有改动（或不是 git 仓库）返回 {}。"""
    if not str(repo_path or "").strip():
        return {}
    repo = Path(repo_path).resolve()
    if not (repo / ".git").exists():
        return {}
    rc, raw, _ = _git(repo, "diff", "HEAD", "--diff-filter=M", "--name-only", "-z")
    if rc != 0:
        return {}
    paths = [p for p in _decode(raw).split("\0") if p.strip()][:max_files]
    if not paths:
        return {}

    entries: List[Dict] = []
    base: Dict[str, str] = {}
    work: Dict[str, str] = {}
    diffs: List[str] = []
    used = 0
    truncated = False
    for path in paths:
        rel = path.replace("\\", "/")
        src = repo / rel
        try:
            work_raw = src.read_bytes() if src.is_file() else b""
        except OSError:
            continue
        if b"\x00" in work_raw:
            continue
        work_text = _decode(work_raw)
        rc_head, head_raw, _ = _git(repo, "show", f"HEAD:{rel}")
        if rc_head != 0 or b"\x00" in head_raw:
            continue
        base_text = _decode(head_raw)
        rc_diff, diff_raw, _ = _git(repo, "diff", "HEAD", "--", rel)
        diff_text = _decode(diff_raw) if rc_diff == 0 else ""
        room = max(0, min(MAX_PER_FILE_CHARS, max_diff_chars - used))
        if room <= 0 or len(diff_text) > room:
            truncated = True
            diff_text = diff_text[:room] + ("\n…（diff 已截断）" if room else "")
        used += len(diff_text)
        added, removed = _count_lines(diff_text)
        entries.append({"path": rel, "added": added, "removed": removed})
        base[rel] = base_text
        work[rel] = work_text
        if diff_text.strip():
            diffs.append(diff_text)
    if not entries:
        return {}
    return {
        "files": entries,
        "diff": "\n".join(diffs)[:max_diff_chars],
        "base": base,
        "work": work,
        "truncated": truncated,
    }


def public_summary(local: Dict) -> Dict:
    """给提案/结果看的部分：只留路径、行数统计与 diff 文本（base/work 全文不进提案）。"""
    local = local or {}
    return {
        "files": list(local.get("files") or []),
        "diff": str(local.get("diff") or ""),
        "truncated": bool(local.get("truncated")),
    }
