# -*- coding: utf-8 -*-
"""问答 / 随手改代码：通用入口。

为什么单独做一块：缺陷修复要工单、需求开发要设计稿、接口联调要接口文档、代码测试要目标
文件——四个页签都是**有固定输入形态的任务**。但日常更多时候是「问一句」（这个配置在哪
改？这个报错什么原因？）或者「顺手改一下」（把字段加上、把命名统一）。这些套不进任何一
条流水线，硬塞只会更慢。

本模块提供三件事：

1. `ChatStore`  —— 会话持久化：一问一答追加落盘，可回看 / 删除
2. `RepoReader` —— 目标仓库**只读**检索（list_dir / read_file / grep），让模型自己去
   仓库里找证据，而不是凭印象编；所有路径都必须落在仓库根内
3. `run_chat`   —— 多轮 agent 循环：先查仓库再回答；用户明确要改代码时，在回答末尾附
   一段 `<PROPOSAL>` 改动提案

安全契约与其它模块完全一致：**本模块只读仓库**。任何改动都先变成「产出物」，只有人工在
产出物里点「采纳」才会写工作区（不 commit、不 push）。这里不导入 `ArtifactApplier`，也
不做任何写文件动作。
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from .artifact import safe_rel_path
from .json_store import JsonRecordStore
from .task_modules import _files, _str_list  # 复用产出的文件归一化（与其它任务同口径）
from .textutil import slug

MAX_TITLE_CHARS = 40
MAX_SESSIONS = 300
# 历史消息送进模型的上限：按条数 + 字符双限，避免长会话把预算烧在复读上
MAX_HISTORY_MSGS = 24
MAX_HISTORY_CHARS = 24000
MAX_MSG_CHARS = 6000
# 推理模型（deepseek-flash 等）的 hidden reasoning 与正文共享 max_tokens，留足余量
BUDGET = 16000
# 单个工具结果进上下文的字符上限。旧值 8000 太紧：语言包一行 30-50 字符，
# 一次只能看到 ~180 行，模型在大文件里定位到改动点后还得再读一次才敢下笔。
MAX_TOOL_TEXT = 12000
# 一次 repo_read 最多回多少字符（超出会提示用 start/end 接着读）
MAX_READ_CHARS = 12000
# 轮次：grep 定位 → 读上下文 → （大文件分段再读）→ 出提案，5 轮经常不够用，
# 模型一不够用就退化成「问用户要内容」。给到 6 轮，同时提示词里要求别空转。
MAX_ROUNDS = 6
DEFAULT_MAX_HITS = 60

PROPOSAL_OPEN = "<PROPOSAL>"
PROPOSAL_CLOSE = "</PROPOSAL>"

# 仓库检索时跳过的目录（git 不可用时的兜底遍历用）
IGNORE_DIRS = {
    ".git", "node_modules", "dist", "build", "out", ".next", ".nuxt", ".output",
    "coverage", ".turbo", ".cache", ".parcel-cache", "__pycache__", ".venv",
    "venv", ".idea", ".vscode", "public", "static",
}
MAX_FILE_BYTES = 1_500_000
# Python 兜底扫描的文件数上限（git grep 可用时根本不走兜底）。真实案例（2026-09-30）：
# 目标仓 8000+ 个文件，语言包文件排在 git ls-files 序的 6000 截断线之后——旧实现就此截断，
# 模型把「前 6000 个文件里命中 3 处引用」当成了「全仓只有引用、没有定义」。
GREP_SCAN_CAP = 6000


class ChatError(Exception):
    pass


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _slug(s: str) -> str:
    return slug(s, maxlen=40, default="chat")


def _clip(s: str, n: int) -> str:
    s = str(s or "")
    return s if len(s) <= n else s[:n] + f"\n…（已截断，原文 {len(s)} 字符）"


# ------------------------------------------------------------------ 会话存储
class ChatStore(JsonRecordStore):
    """一问一答的会话账本：一个会话一个 JSON 文件，追加式更新。

    和提案/产出物一样是「人可读、可手工删」的普通文件，没有数据库。
    读写、原子替换与类级锁都在 scripts/json_store.py 基类里。
    """

    SLUG_LEN = 40
    DEFAULT_SLUG = "chat"

    def create(self, title: str = "", kind: str = "") -> Dict:
        now = _now()
        sid = f"chat-{datetime.now():%Y%m%d-%H%M%S}"
        sess = {
            "id": sid,
            "title": (title or "新会话")[:MAX_TITLE_CHARS],
            "kind": kind or "chat",
            "created": now,
            "updated": now,
            "messages": [],
        }
        self.save(sess)
        return sess

    def save(self, sess: Dict) -> Dict:
        """保留旧名字：语义就是基类的「盖上 updated 再原子写」。"""
        return self.update(sess)

    def list(self) -> List[Dict]:
        """会话摘要，按更新时间倒序（最新的在最前）。"""
        out: List[Dict] = []
        for f in self.base.glob("*.json"):
            try:
                s = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            msgs = s.get("messages") or []
            last = next((m for m in reversed(msgs) if m.get("role") == "assistant"), None) \
                or (msgs[-1] if msgs else None)
            out.append({
                "id": s.get("id") or f.stem,
                "title": s.get("title") or "新会话",
                "created": s.get("created", ""),
                "updated": s.get("updated", ""),
                "count": len(msgs),
                "preview": _clip((last or {}).get("content", ""), 120).replace("\n", " "),
            })
        # 排序键不能只看 updated：_now() 的精度是秒，同一秒内建的两个会话
        # updated 完全相同，而 list.sort 是稳定的 —— 结果退化成 glob() 的目录序，
        # 新会话可能排在旧会话后面（前端侧栏顺序会莫名其妙地「不更新」）。
        # 这里补两级 tiebreaker：先比 created（同样是秒精度，但能区分
        # 「先建后改」和「后建未改」），再比 session id 保证全序稳定。
        out.sort(key=lambda s: (str(s.get("updated") or s.get("created") or ""),
                                str(s.get("created") or ""),
                                str(s.get("id") or "")), reverse=True)
        return out[:MAX_SESSIONS]

    def append(self, sid: str, role: str, content: str, meta: Optional[Dict] = None) -> Dict:
        sess = self.get(sid)
        if sess is None:
            sess = self.create()
            sess["id"] = sid  # 允许前端指定 id（例如刷新后恢复）
        msg = {"role": role, "content": str(content or ""), "ts": _now()}
        if meta:
            msg["meta"] = meta
        sess.setdefault("messages", []).append(msg)
        # 首次有用户消息时用它的前若干字当标题，省得用户自己命名
        if role == "user" and (sess.get("title") in ("", "新会话")):
            first = re.sub(r"\s+", " ", str(content or "")).strip()
            if first:
                sess["title"] = first[:MAX_TITLE_CHARS]
        return self.save(sess)

    def delete(self, sid: str) -> bool:
        path = self._path(sid)
        if not path.is_file():
            return False
        path.unlink()
        return True

    def clear(self, sid: str) -> Optional[Dict]:
        sess = self.get(sid)
        if sess is None:
            return None
        sess["messages"] = []
        sess["title"] = "新会话"
        return self.save(sess)


# ------------------------------------------------------------ 仓库只读检索
TOOL_SPECS: List[Dict] = [
    {
        "name": "repo_list",
        "description": "列出仓库中某个目录下的文件与子目录（路径相对仓库根）。用来确认某个模块到底有哪些文件。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "相对仓库根的目录路径；仓库根传空字符串"},
                "limit": {"type": "integer", "description": "最多返回多少条，默认 120"},
            },
            "required": [],
        },
    },
    {
        "name": "repo_read",
        "description": "读取仓库中某个文本文件的内容（带行号，便于引用具体行）。改了哪一行要能指出来。"
                       "路径写错时会一并返回仓库里同名/相近的真实路径，照着它重试即可，"
                       "不要凭工单或历史卡片里的路径反复试。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "相对仓库根的文件路径"},
                "start": {"type": "integer", "description": "起始行（1 起）；省略或 0 = 从开头"},
                "end": {"type": "integer", "description": "结束行；省略或 0 = 到文件尾"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "repo_grep",
        "description": "在仓库中按正则搜索文本内容，返回「路径:行号: 内容」，覆盖全仓（含未跟踪文件）。"
                       "用来找定义、引用、配置项。若结果带「截断/上限」提示，说明只搜到仓库的一部分，"
                       "必须换更精确的 glob 或目录重搜，不要当成全仓结论。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "正则表达式"},
                "glob": {"type": "string", "description": "可选：限定文件，如 .vue / .ts / src/**，"
                                                           "也支持 {ts,vue,json} 这类花括号写法"},
                "max_hits": {"type": "integer", "description": "最多返回多少条命中，默认 60"},
            },
            "required": ["pattern"],
        },
    },
]


class RepoReader:
    """目标仓库的只读视图。所有路径都要落在仓库根内，越界直接拒绝。

    `tools_enabled=False`（用户在界面上关掉了仓库检索，或仓库路径不存在）时
    `spec()` 返回空 —— 模型会被告知「没有工具可用」，只能依据用户提供的信息回答。
    """

    def __init__(self, root: str, tools_enabled: bool = True):
        self.root = Path(root).resolve()
        self.tools_enabled = bool(tools_enabled)
        self._file_cache: Optional[List[str]] = None

    # -- 路径安全（与产出物采纳共用同一套判定，避免两处规则打架）
    def resolve(self, rel: str) -> Optional[Path]:
        return safe_rel_path(self.root, rel)

    def files(self) -> List[str]:
        """仓库内的文本候选文件（相对路径）。git 可用时用它（自带 .gitignore 语义），
        否则退化成带黑名单的目录遍历。结果缓存一次，避免每个工具调用都扫全仓。"""
        if self._file_cache is None:
            self._file_cache = self._git_files() or self._walk_files()
        return self._file_cache

    def _git_files(self) -> List[str]:
        try:
            r = subprocess.run(
                ["git", "-C", str(self.root), "ls-files", "--exclude-standard", "-c", "-o"],
                capture_output=True, timeout=90,
            )
        except Exception:
            return []
        if r.returncode != 0:
            return []
        text = r.stdout.decode("utf-8", "replace")
        return [l.strip().replace("\\", "/") for l in text.splitlines() if l.strip()][:20000]

    def _walk_files(self) -> List[str]:
        out: List[str] = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames
                           if d not in IGNORE_DIRS and not d.startswith(".")]
            for name in filenames:
                p = Path(dirpath) / name
                try:
                    out.append(str(p.relative_to(self.root)).replace("\\", "/"))
                except ValueError:
                    continue
                if len(out) >= 20000:
                    return out
        return out

    # -- 「路径写错了」时的自救：仓库里到底有没有相近的路径
    def suggest_paths(self, path: str, limit: int = 8) -> str:
        """路径不存在时，按文件名（再退到目录名）在仓库里找出相近的**真实**路径。

        ⭐ 为什么这必须是工具的职责：工单描述与知识卡片里的路径都会过时。215890 的先例
        卡片给的是 `packages/cloudpivot-ai/lui/pages/schedule/schedule-editor.vue`，
        真实落点带 `runtime/` 前缀。修复 agent 第 3 轮 repo_read 猜错路径时只拿到一句
        「文件不存在」——没有任何方向，于是第 4 轮又白交一份指向不存在文件的空补丁，
        到第 7 轮预算耗尽只能 give_up。**拿轮次去试路径，是工具在偷懒。**
        """
        rel = str(path or "").replace("\\", "/").strip().strip("/")
        parts = [p for p in rel.split("/") if p and p != "."]
        if not parts:
            return ""
        files = self.files()
        if not files:
            return ""
        want = parts[-1].lower()
        stem = want.rsplit(".", 1)[0]

        def rank(p: str) -> Tuple[int, int]:
            # 与请求路径重合的目录段落越多越可能是它；同分时短的优先
            low = p.lower()
            overlap = sum(1 for seg in parts[:-1] if seg.lower() in low)
            return (-overlap, len(p))

        cands: List[str] = []
        for f in files:  # 同名文件（最常见：前缀不同 / 目录层级不同）
            if f.rsplit("/", 1)[-1].lower() == want:
                cands.append(f)
        if not cands:  # 同名目录（把目录当文件读、或目录名少写了一层）
            # 目录本身不在 files() 里，得从文件的**所有祖先层级**里找；找到几十个就够
            seen: set = set()
            for f in files:
                segs = f.split("/")[:-1]
                for i in range(1, len(segs) + 1):
                    d = "/".join(segs[:i])
                    if d in seen:
                        continue
                    seen.add(d)
                    if d.rsplit("/", 1)[-1].lower() == want:
                        cands.append(d)
                if len(cands) >= 40:
                    break
        if not cands and len(stem) >= 4:  # 后缀不同 / 名字多打了字
            cands = [f for f in files if stem in f.rsplit("/", 1)[-1].lower()]
        if not cands:
            return ""
        cands = sorted(set(cands), key=rank)
        more = f"\n…（另有 {len(cands) - limit} 个相近路径）" if len(cands) > limit else ""
        return ("\n仓库里名称相同/相近的真实路径（**以这些为准**，不要照抄工单描述或"
                "历史卡片里的旧路径，直接用下面的路径重试）：\n"
                + "\n".join(f"- {c}" for c in cands[:limit]) + more)

    # -- 工具实现
    def list_dir(self, path: str = "", limit: int = 120) -> str:
        target = self.resolve(path) if str(path or "").strip() else self.root
        if target is None:
            return f"[错误] 路径越界或非法：{path!r}（只能访问仓库内的路径）"
        if not target.exists() or not target.is_dir():
            return f"[错误] 目录不存在：{path or '.'}" + self.suggest_paths(path)
        try:
            limit = max(1, min(int(limit or 120), 400))
        except Exception:
            limit = 120
        entries = sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        rows = []
        for p in entries[:limit]:
            rel = str(p.relative_to(self.root)).replace("\\", "/")
            if p.is_dir():
                rows.append(f"{rel}/")
            else:
                try:
                    kb = p.stat().st_size / 1024
                    rows.append(f"{rel}  ({kb:.1f} KB)")
                except OSError:
                    rows.append(rel)
        if not rows:
            return f"[空] 目录 {path or '.'} 下没有文件"
        more = "" if len(entries) <= limit else f"\n…（还有 {len(entries) - limit} 项未显示）"
        return f"目录 {path or '.'}（{len(entries)} 项）：\n" + "\n".join(rows) + more

    def read_file(self, path: str, start: int = 0, end: int = 0) -> str:
        target = self.resolve(path)
        if target is None:
            return f"[错误] 路径越界或非法：{path!r}（只能访问仓库内的路径）"
        if not target.is_file():
            return f"[错误] 文件不存在：{path}" + self.suggest_paths(path)
        if target.stat().st_size > MAX_FILE_BYTES:
            return f"[错误] 文件过大（{target.stat().st_size / 1024:.0f} KB），请用 repo_grep 定位后分段读取"
        try:
            text = target.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = target.read_text(encoding="gbk", errors="replace")
        lines = text.split("\n")
        try:
            a = max(0, int(start or 0) - 1) if int(start or 0) > 0 else 0
            b = int(end or 0) if int(end or 0) > 0 else len(lines)
        except Exception:
            a, b = 0, len(lines)
        chunk = lines[a:b]
        # 按字符预算截断，并**明确告诉模型下一刀从哪下**：旧实现只丢一句「已截断」，
        # 模型在大文件里就卡住了，转而去问用户要内容（2026-09-30 真实案例）。
        body_rows: List[str] = []
        used = 0
        cut = False
        for i, ln in enumerate(chunk):
            row = f"{a + i + 1}\t{ln}"
            if used + len(row) + 1 > MAX_READ_CHARS and body_rows:
                cut = True
                break
            body_rows.append(row)
            used += len(row) + 1
        last = a + len(body_rows)
        head = f"{path}（第 {a + 1}-{last} 行 / 共 {len(lines)} 行）\n"
        tail = ""
        if cut:
            tail = (f"\n…（本次读到第 {last} 行，文件共 {len(lines)} 行。"
                    f"继续读：{{\"action\":\"call\",\"tool\":\"repo_read\","
                    f"\"arguments\":{{\"path\":\"{path}\",\"start\":{last + 1}}}}}）")
        return head + "\n".join(body_rows) + tail

    @staticmethod
    def _expand_braces(g: str, cap: int = 24) -> List[str]:
        """展开 shell 风格的花括号：`**/*.{ts,vue,js}` → 三个 glob。

        ⭐ 必做：花括号是 **shell** 的语法，git 的 wildmatch 与 Python 的 fnmatch
        都不认。工单 215722 里模型连发 4 次 `glob="**/*.{ts,vue,js,json}"`，
        pathspec 匹配到 0 个文件 → git grep 退出码 1 → 被当成「全仓无命中」
        回给模型 → 模型认定「文案在仓库里不存在」而认输，而真实命中一直都在
        （cloudpivot-locale/locales/ai-platform/ai-platform.zh-CN.ts:442）。
        不展开 = 工具在骗模型，且骗得毫无痕迹。
        """
        g = str(g or "").strip()
        m = re.search(r"\{([^{}]*)\}", g)
        if not m:
            return [g]
        head, body, tail = g[:m.start()], m.group(1), g[m.end():]
        out: List[str] = []
        for part in body.split(","):
            part = part.strip()
            if not part:
                continue
            out.extend(RepoReader._expand_braces(head + part + tail, cap))
            if len(out) > cap:
                break
        # 嵌套展开会产生重复项（`{a,{b,c}}` 里 a 走了两遍），保序去重
        return list(dict.fromkeys(out))[:cap] or [g]

    def _glob_pathspecs(self, g: str) -> List[str]:
        """把界面上的 glob（.vue / *.ts / src/** / **/*.{ts,vue}）转成 git pathspec。

        花括号展开成**多条** pathspec 一起交给 git —— git 一次调用只接受一个
        pattern，但可以接受多个 pathspec（关系是「或」）。
        """
        g = str(g or "").strip()
        if not g:
            return []
        if g.startswith(":") or g.startswith("("):
            return [g]  # 已经是 pathspec magic 写法，原样透传
        out: List[str] = []
        for v in self._expand_braces(g):
            if "/" in v or "**" in v:
                out.append(":(glob)" + v)
            elif "*" in v:
                out.append(v)
            else:
                out.append("*" + v)  # ".vue" → "*.vue"（路径通配，递归所有目录）
        return out or [g]

    @staticmethod
    def _glob_matches(rel: str, g: str) -> bool:
        """Python 侧的 glob 判定（git 不可用走兜底扫描时用）。同样要先展开花括号。

        fnmatch 的 `*` 跨 `/`，所以 `**/*.ts` 与 `*.ts` 都能匹配深层路径。
        """
        if not g:
            return True
        rel_l = str(rel or "").lower()
        for v in RepoReader._expand_braces(g):
            v = v.strip().lower()
            if not v:
                return True
            if rel_l.endswith(v) or fnmatch.fnmatch(rel_l, v):
                return True
        return False

    def _pathspec_file_count(self, pathspecs: List[str]) -> int:
        """这条 pathspec 在仓库里到底圈到了几个文件。-1 = 查不出来。

        用于「无命中」时的护栏：区分「仓库里没有这个内容」与「glob 没圈到任何
        文件」——后者是工具用法问题，绝不能让模型误读成前者。
        """
        if not pathspecs:
            return -1
        try:
            r = subprocess.run(
                ["git", "-C", str(self.root), "ls-files", "--", *pathspecs],
                capture_output=True, timeout=30)
        except Exception:
            return -1
        if r.returncode != 0:
            return -1
        return len([l for l in r.stdout.decode("utf-8", "replace").splitlines()
                    if l.strip()])

    def _git_grep(self, pattern: str, glob: str, max_hits: int) -> Optional[str]:
        """git grep 引擎：大仓库无扫描上限，天然跳二进制、遵守 .gitignore、含未跟踪文件。

        返回 None 表示 git 不可用 / 不是 git 仓库 / 两种正则方言都不认这个 pattern，
        调用方应退回 Python 扫描。git grep 退出码：0=有命中 1=无命中 其它=出错。
        """
        pathspecs = self._glob_pathspecs(glob)
        # 先试 -P（PCRE，最接近 Python re），方言不兼容再试 -E（ERE）
        for flags in (["-P"], ["-E"]):
            cmd = (["git", "-C", str(self.root), "-c", "core.quotePath=false",
                    "grep", "-nI", "--untracked", *flags, "-e", pattern]
                   + (["--"] + pathspecs if pathspecs else []))
            try:
                r = subprocess.run(cmd, capture_output=True, timeout=60)
            except Exception:
                return None
            if r.returncode not in (0, 1):
                continue  # 非 git 仓 / 该方言编译失败 → 换下一种
            g = str(glob or "").strip()
            hits: List[str] = []
            for ln in r.stdout.decode("utf-8", "replace").splitlines():
                parts = ln.split(":", 2)
                if len(parts) < 3:
                    continue
                rel = parts[0].replace("\\", "/")
                if not self._glob_matches(rel, g):
                    continue
                hits.append(f"{rel}:{parts[1]}: {parts[2].strip()[:220]}")
                if len(hits) >= max_hits:
                    break
            if not hits:
                # ⭐ 护栏：glob 一个文件都没圈到时，「无命中」是工具用法问题，不是
                # 仓库事实。直接自动放宽重搜一次，别把「glob 失效」当成
                # 「内容不存在」回给模型（215722：模型据此认定文案不在仓库里）。
                if pathspecs and self._pathspec_file_count(pathspecs) == 0:
                    inner = self._git_grep(pattern, "", max_hits)
                    if inner and not inner.startswith("[无命中]"):
                        return (f"⚠ 你给的 glob {glob!r} 在本仓库没有匹配到任何文件"
                                f"（git pathspec 不支持的写法），已自动不限定文件"
                                f"类型重搜：\n{inner}")
                    return (f"[无命中] glob {glob!r} 没匹配到任何文件；去掉 glob 后"
                            f"全仓也没有匹配 /{pattern}/ 的内容")
                return (f"[无命中] 全仓（git 跟踪 + 未跟踪文件，跳过二进制与 .gitignore）"
                        f"没有匹配 /{pattern}/ 的内容")
            tail = f"\n…（已达上限 {max_hits} 条）" if len(hits) >= max_hits else ""
            return f"命中 {len(hits)} 条：\n" + "\n".join(hits) + tail
        return None

    def _scan_grep(self, pattern: str, g: str, max_hits: int, rx) -> str:
        """Python 兜底扫描（git 不可用时）。截断必须如实说清「只覆盖文件列表前缀」。"""
        all_files = self.files()
        total = len(all_files)
        hits: List[str] = []
        scanned = 0
        truncated = False
        for rel in all_files:
            if scanned >= GREP_SCAN_CAP:
                truncated = True
                break
            if not self._glob_matches(rel, g):
                continue
            p = self.resolve(rel)
            if p is None or not p.is_file():
                continue
            try:
                if p.stat().st_size > MAX_FILE_BYTES:
                    continue
                if b"\x00" in p.open("rb").read(512):
                    continue  # 二进制
            except OSError:
                continue
            try:
                text = p.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            scanned += 1
            for i, line in enumerate(text.split("\n"), 1):
                if rx.search(line):
                    hits.append(f"{rel}:{i}: {line.strip()[:220]}")
                    if len(hits) >= max_hits:
                        break
            if len(hits) >= max_hits:
                break
        trunc_note = (f"（⚠ 仓库共 {total} 个文件，扫描在第 {GREP_SCAN_CAP} 个文件处停止——"
                      f"以上只覆盖文件列表前缀，后面可能还有命中。请用更精确的 glob 或目录重搜，"
                      f"不要把本结果当成全仓结论）")
        if not hits:
            msg = f"[无命中] 在 {scanned} 个文件里没找到匹配 /{pattern}/ 的内容"
            if truncated:
                msg += trunc_note
            return msg
        tail = ""
        if len(hits) >= max_hits:
            tail = f"\n…（已达上限 {max_hits} 条）"
        if truncated:
            tail += "\n…（⚠ 扫描在上限处停止：" + trunc_note[1:]
        return f"命中 {len(hits)} 条：\n" + "\n".join(hits) + tail

    def grep(self, pattern: str, glob: str = "", max_hits: int = DEFAULT_MAX_HITS) -> str:
        if not str(pattern or "").strip():
            return "[错误] pattern 不能为空"
        try:
            rx = re.compile(pattern)
        except re.error as e:
            return f"[错误] 正则不合法：{e}"
        try:
            max_hits = max(1, min(int(max_hits or DEFAULT_MAX_HITS), 200))
        except Exception:
            max_hits = DEFAULT_MAX_HITS
        g = str(glob or "").strip().lower()
        out = self._git_grep(pattern, g, max_hits)
        if out is not None:
            return out
        return self._scan_grep(pattern, g, max_hits, rx)

    def spec(self) -> List[Dict]:
        return TOOL_SPECS if self.tools_enabled else []

    def call(self, name: str, args: Dict) -> str:
        """统一入口：任何异常都变成可读文本回给模型，绝不让它冒泡打断会话。"""
        args = args if isinstance(args, dict) else {}
        try:
            if name == "repo_list":
                return self.list_dir(str(args.get("path") or ""), args.get("limit") or 120)
            if name == "repo_read":
                return self.read_file(str(args.get("path") or ""),
                                      args.get("start") or 0, args.get("end") or 0)
            if name == "repo_grep":
                return self.grep(str(args.get("pattern") or ""),
                                 str(args.get("glob") or ""),
                                 args.get("max_hits") or DEFAULT_MAX_HITS)
        except Exception as e:
            return f"[工具执行异常] {name}: {e}"
        return f"[错误] 未知工具 {name!r}"


# --------------------------------------------------------------- 提示词
CHAT_SYSTEM = (
    "你是这个前端仓库的资深工程师，和用户**对话**。用户不一定在开发或修缺陷——"
    "可能只是问一句、排查一个现象、或者顺手让你改点代码。\n"
    "要求：\n"
    "1. 用中文，直接给结论，再给依据。不要客套话、不要复述用户的问题。\n"
    "2. 回答用 Markdown。**凡是引用代码，必须写明 `文件路径:行号`**，并且只能引用工具"
    "真实返回过的内容——拿不到就说拿不到，绝不凭印象编造文件路径、函数名或行号。\n"
    "3. 不确定的地方就说「不确定」，并说明还需要看什么。\n"
    "4. 回答长度按问题来：一句话能说清就别写三段。\n"
    "5. 你**没有写文件的权限**——只能读。需要改动时以提案形式给出（见下），"
    "由人工确认后才会落到工作区；不要说「我已经改好了」。\n"
    "6. ⭐ **不要反问**：用户说要什么就去做，别把能自己查、能自己决定的事丢回给用户。\n"
    "   - 缺信息就自己用工具查（文件没读全就用 start/end 分段读完），"
    "**绝不要让用户把文件内容贴给你**——那是把活推回给用户的最后手段，不是第一步；\n"
    "   - 有多种合理做法时，选一个最贴合仓库现状的直接做，把你的选择和理由写进"
    "提案的 checklist，让用户 review 时改主意，而不是开工前先问；\n"
    "   - 常见的默认口径（直接照做，不用问）：改 i18n 文案 → zh-CN / zh-TW / en-US "
    "**每种语言一起改**；改导出/常量 → 同步改掉所有引用点；改命名 → 同目录同风格统一；\n"
    "   - 只有「怎么选都会改错、且工具查不出来」时才提问，且**一次问完**，"
    "不要挤牙膏式地一轮问一个。"
)

PROPOSAL_RULES = (
    "## 什么时候输出改动提案\n"
    "先判断用户的意图：\n"
    "- 只是问「为什么 / 在哪 / 是不是 / 怎么调」→ **只回答**，绝对不要输出提案。\n"
    "- 明确要你改代码（「帮我改」「把 X 换成 Y」「加个字段」「顺手重构一下」）→ 先用工具"
    "读够相关文件和调用方，回答里说清改法与影响，然后在回答**最末尾**附一段提案：\n"
    "```\n" + PROPOSAL_OPEN + "\n"
    '{"summary": "一句话说明这次改什么", '
    '"files": [{"path": "相对仓库根的文件路径", "action": "edit / overwrite / create", '
    '"description": "这个文件改什么", '
    '"edits": [{"find": "原文片段", "replace": "替换后的片段"}], '
    '"content": "新建或整体重写时的完整文件内容"}], '
    '"checklist": ["需要人工确认的点", ...]}\n'
    + PROPOSAL_CLOSE + "\n```\n"
    "硬要求：\n"
    "- 改**已有文件**一律优先用 `\"action\": \"edit\"` + `edits`（下面第二种写法），"
    "**尤其文件上百行、或改动只涉及其中一两处时**：不用读完也不用吐出整份文件。\n"
    "  只有「新建文件」和「小文件整体重写」才用 `overwrite` + `content`。\n"
    "- 用 `overwrite` 时 `content` 必须是该文件**改完后的完整内容**（不是 diff、不是片段、"
    "不要省略号），否则人工采纳时会把文件写坏。\n"
    "- 用 `edit` 时 `find` 必须是文件里**唯一命中**的一段原文（多带一两行上下文来保证唯一），"
    "`replace` 是替换后的新片段；命中 0 次或多次，采纳时会被整单拒绝——这不是失败，"
    "照着报错补上下文再来一次即可，**不要因此转去问用户**。\n"
    "- 只包含你确实要改的文件；不要为了「顺便优化」加无关改动。\n"
    "- 提案块之外不要出现 " + PROPOSAL_OPEN + " 字样，也不要解释这个格式。\n"
    "- 提案只是**建议**：它不会自动写入仓库，用户会在「产出物」里 review 后决定采纳与否。\n"
    "- 意图是改代码就**一定要给出提案**；「文件太大 / 没读全」不是不提案的理由"
    "（用 `edit` 只写改动点即可），更不要改用追问来收场。\n\n"
    "局部改动（`action: \"edit\"`）的写法：\n"
    "```\n" + PROPOSAL_OPEN + "\n"
    '{"summary": "把 personalizationSaved 改成「已保存个性化设置」", '
    '"files": [{"path": "packages/locale/locales/zh-CN.ts", "action": "edit", '
    '"description": "改中文文案", '
    '"edits": [{"find": "personalizationSaved: \'保存成功\'", '
    '"replace": "personalizationSaved: \'已保存个性化设置\'"}]}], '
    '"checklist": ["同步改了 zh-TW / en-US", "调用点用的是点分 key，无需改组件"]}\n'
    + PROPOSAL_CLOSE + "\n```\n"
    "同一个文件里多处改动就多写几条 `edits`；要改多个语言包就写多个 file 条目。\n"
)

TOOL_RULES = (
    "## 工具调用规则\n"
    "你可以调用下面的工具去**仓库里查真实内容**（最多 <<max_rounds>> 轮）。\n"
    "需要查的时候，你这一轮的回复**只输出这一个 JSON**（不要有任何其他文字）：\n"
    '{"action": "call", "tool": "工具名", "arguments": {参数}}\n'
    "工具结果会以文本回给你。查到够了就停止调用工具，直接给出最终回答（Markdown 正文）。\n"
    "不要为了显得完整而反复查同一个文件；也不要假装工具返回了你没看到的内容。\n\n"
    "## 找「定义」而不是只找到「引用」\n"
    "改文案/常量/配置这类任务，调用点（`$t('a.b.c')`、`SOME_CONST` 的使用处）只是**引用**，"
    "你要改的往往是**定义**：\n"
    "- i18n 文案：定义在语言包目录（locales / i18n / lang / *-locale 等），点分 key 的"
    "**最后一段**才是文件里的字段名（`languages.aiPlatform.personalization.personalizationSaved`"
    " → 搜 `personalizationSaved`），且通常 zh-CN / zh-TW / en-US 每种语言一份，都要改；\n"
    "- 常量/枚举/配置：引用在组件里，定义一般在 constants / config / enum 文件里。\n"
    "搜完务必区分哪些命中是定义（`key: '值'` 形态）、哪些是引用（`$t(` / `import` 形态）。\n"
    "工具结果若带「截断 / 上限 / 前缀」提示，说明只搜到仓库的一部分——**不得当成全仓结论**，"
    "换更精确的 glob（如 `locales/**`、`.ts`）或直接列出疑似目录重搜。\n\n"
    "## 读文件：分段读，不要退回去问用户\n"
    "- `repo_read` 用 `start` / `end` 定位到目标行附近读一小段就够了——改一两处不必读全文件，"
    "也**不要因为「文件太大读不完」就让用户把内容贴给你**（用户贴的和仓库里的还可能不一致）。\n"
    "- 想确认「这个 key 在文件里长什么样」这类局部问题：先用 `repo_grep` 拿到行号，"
    "再按行号 ±20 行读一个窗口。\n"
    "- 改文案/常量时，同一次任务里把 zh-CN / zh-TW / en-US **每种语言的定义都改掉**，"
    "这是默认口径，不需要先问用户「要不要一起改」。\n"
    "- 轮次有限：先 grep 定位、再按需读窗口、然后直接给结论，不要重复查同一个文件。"
)


def _tool_block(specs: List[Dict], max_rounds: int) -> str:
    if not specs:
        return ("## 可用工具\n（本轮没有开启任何工具：你**看不到仓库内容**，"
                "只能依据用户提供的信息回答。凡是需要看代码才能确定的事，"
                "直接说明「需要仓库信息/请把相关代码贴过来」，不要猜。")
    listing = json.dumps(
        [{"name": t["name"], "description": (t.get("description") or "")[:200],
          "parameters": t.get("inputSchema") or {"type": "object"}} for t in specs],
        ensure_ascii=False, indent=1)
    return ("## 可用工具\n" + listing + "\n\n"
            + TOOL_RULES.replace("<<max_rounds>>", str(max_rounds)))


def build_prompt(messages: List[Dict], user_text: str, budget_chars: int = MAX_HISTORY_CHARS) -> str:
    """把会话历史拼成一段文本。从最近往前取，总量封顶，不把整段历史无脑塞进去。"""
    picked: List[Dict] = []
    used = 0
    for m in reversed(messages[-MAX_HISTORY_MSGS:]):
        body = _clip(m.get("content", ""), MAX_MSG_CHARS)
        used += len(body)
        if used > budget_chars and picked:
            break
        picked.append({"role": m.get("role"), "content": body})
    picked.reverse()
    lines = ["## 对话历史（越靠后越新）"]
    if not picked:
        lines.append("（无，这是第一句）")
    for m in picked:
        who = "用户" if m.get("role") == "user" else "你"
        lines.append(f"### {who}\n{m['content']}")
    lines.append("\n## 现在\n请回应上面最后一条【用户】消息。")
    if user_text and (not picked or picked[-1]["content"] != user_text):
        lines.append(f"（本轮用户输入：{_clip(user_text, MAX_MSG_CHARS)}）")
    return "\n".join(lines)


# ------------------------------------------------------------- 解析工具
# DeepSeek 系模型有内置的私有工具调用模板（DSML），偶尔会把训练模板直接泄漏进正文，
# 例如：<｜｜DSML｜｜ calls> ... </｜｜DSML｜｜ invoke>。那不是给我们的协议，
# 整块删掉——不删的话用户会在回答里看到一堆内部标记，且整段解析成工具调用会失败。
# 但「整段回复就是一块 DSML 模板」时清洗完什么都不剩（2026-10-22 实测：问答连发
# 多条都变成「（没有产出内容）」且无任何错误提示）——所以删之前先把 invoke 恢复
# 成工具调用，照常执行，下一轮模型就能带着检索结果正常回答。
_DSML_TAG_RE = re.compile(r"</?[/｜|]*DSML[^>]*>")
_DSML_BLOCK_RE = re.compile(r"<[/｜|]*DSML[^>]*>.*?<[/｜|]*DSML[^>]*>", re.S)
_DSML_INVOKE_RE = re.compile(
    r"<[^>]*?invoke[^>]*?name=\"([^\"]+)\"[^>]*>(.*?)<[^>]*?/[^>]*?invoke[^>]*>",
    re.S)
_DSML_PARAM_RE = re.compile(
    r"<[^>]*?parameter[^>]*?name=\"([^\"]+)\"([^>]*)>(.*?)"
    r"<[^>]*?/[^>]*?parameter[^>]*>", re.S)


def _strip_dsml(text: str) -> str:
    if "DSML" not in text:
        return text
    text = _DSML_BLOCK_RE.sub("", text)
    text = _DSML_TAG_RE.sub("", text)
    # 流被截断时闭合标签可能缺失，兜底清掉残留行
    if "｜｜DSML｜｜" in text:
        text = "\n".join(l for l in text.splitlines() if "｜｜DSML｜｜" not in l)
    return text.strip()


def _dsml_param_value(meta: str, raw: str):
    """DSML parameter 的 string="false" 表示非字符串（数字等），试着转回真类型。"""
    if 'string="false"' in meta:
        try:
            return json.loads(raw)
        except Exception:
            return raw
    return raw


def _dsml_tool_calls(text: str) -> List[Dict]:
    """从泄漏的 DSML 工具模板里恢复 invoke 调用 → [{tool, arguments}]。

    兼容两种参数形态：单个 `name="arguments"` 的 JSON 整体（历史样本），以及
    每个 parameter 一个字段的展开形态（2026-10-22 真实样本）。解析不出来就返回
    空表——调用方对空表的处理是走原有的「无正文」兜底，不会更糟。
    """
    if "DSML" not in text or "invoke" not in text:
        return []
    calls: List[Dict] = []
    for m in _DSML_INVOKE_RE.finditer(text):
        tool = m.group(1).strip()
        args: Dict = {}
        for p in _DSML_PARAM_RE.finditer(m.group(2)):
            pname = p.group(1).strip()
            raw = p.group(3).strip()
            if pname == "arguments":
                try:
                    obj = json.loads(raw)
                    if isinstance(obj, dict):
                        args.update(obj)
                        continue
                except Exception:
                    pass
            args[pname] = _dsml_param_value(p.group(2), raw)
        if tool:
            calls.append({"tool": tool, "arguments": args})
    return calls


def _as_tool_call(text: str) -> Optional[Dict]:
    """识别「整段回复就是一个 action=call 的 JSON」这种工具调用形态。

    模型偶尔会套一层 ``` 围栏，一并剥掉；也会把 DSML 内部模板泄漏附在 JSON
    后面，先剥掉再解析。只认回复以 action=call JSON 开头的情况，避免把正文里
    的 JSON 例子（比如回答里贴的一段配置）误当成工具调用。
    """
    t = _strip_dsml((text or "").strip())
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\s*", "", t)
        t = re.sub(r"\s*```$", "", t).strip()
    if not t.startswith("{") or len(t) > 3000:
        return None
    try:
        obj, _end = json.JSONDecoder().raw_decode(t)
    except Exception:
        return None
    if not isinstance(obj, dict):
        return None
    if str(obj.get("action") or "").strip().lower() != "call":
        return None
    args = obj.get("arguments")
    return {"tool": str(obj.get("tool") or "").strip(),
            "arguments": args if isinstance(args, dict) else {}}


def split_proposal(text: str) -> Tuple[str, Optional[Dict], str]:
    """把回答末尾的 <PROPOSAL>…</PROPOSAL> 摘出来。

    返回 (给用户看的回答, 提案 dict 或 None, 错误说明)。
    提案块存在但解析失败时**保留原文**并把错误说清楚——静默吞掉会让用户以为 AI 没提改动。
    """
    raw = str(text or "")
    i = raw.find(PROPOSAL_OPEN)
    if i < 0:
        return raw.strip(), None, ""
    head = raw[:i]
    j = raw.find(PROPOSAL_CLOSE, i)
    inner = raw[i + len(PROPOSAL_OPEN): j if j >= 0 else len(raw)]
    inner = re.sub(r"```[a-zA-Z]*\s*", "", inner).replace("```", "").strip()
    try:
        obj = json.loads(inner)
        if not isinstance(obj, dict):
            raise ValueError("提案不是 JSON 对象")
    except Exception as e:
        return (raw.strip(), None,
                f"AI 给出了改动提案但格式不合法（{e}），已按原文保留，未生成产出物")
    tail = raw[j + len(PROPOSAL_CLOSE):] if j >= 0 else ""
    return (head + tail).strip(), obj, ""


def proposal_payload(patch: Dict, ai_mode: str = "") -> Dict:
    """把 <PROPOSAL> 里的 JSON 归一成产出物 payload（与其它任务的字段口径一致）。"""
    files = _files(patch.get("files"))
    err = ""
    if not files:
        err = "AI 给出的提案里没有可用的文件内容（files 为空或 content 缺失）"
    return {
        "ai_mode": ai_mode,
        "task": "chat",
        "label": "问答",
        "error": err,
        "summary": str(patch.get("summary") or "")[:2000],
        "plan": str(patch.get("plan") or ""),
        "checklist": _str_list(patch.get("checklist")),
        "endpoints": [],
        "mock_data": "",
        "cases": [],
        "raw": "",
        "files": files,
    }


# --------------------------------------------------------------- 主循环
def run_chat(ai, reader: RepoReader, messages: List[Dict], user_text: str, *,
             skills_text: str = "", allow_patch: bool = True,
             extra_specs: Optional[List[Dict]] = None,
             extra_executor: Optional[Callable[[str, Dict], str]] = None,
             max_rounds: int = MAX_ROUNDS,
             on_event: Optional[Callable[[Dict], None]] = None,
             kind: str = "chat", title: str = "",
             images: Optional[List[Dict]] = None,
             attachment_note: str = "", attachment_text: str = "") -> Dict:
    """多轮问答。`ai` 是 AIModel 实例，`reader` 提供仓库只读工具。

    `images` 是本次提问附带的图片（多模态片段，见 chat_attachments）；
    `attachment_note` / `attachment_text` 分别说明「有哪些附件」与「文本附件的内容」。
    图片只在**第一轮**发送——工具轮次里模型看的是文字结果，重复发图纯属浪费 token。
    返回 {reply, tools, patch, error, ai_mode, rounds}
    只读：本函数不写任何仓库文件。
    """
    def emit(evt: Dict) -> None:
        if on_event:
            try:
                on_event(dict(evt))
            except Exception:
                pass

    images = list(images or [])
    specs = list(reader.spec())
    if extra_specs:
        specs += list(extra_specs)
    if not specs:
        max_rounds = 1  # 没工具可调，多轮只会白烧 token

    system = CHAT_SYSTEM
    if allow_patch:
        system += "\n\n" + PROPOSAL_RULES
    if skills_text.strip():
        system += ("\n\n## 团队技能与规范（回答与改代码都必须遵守）\n"
                   + skills_text.strip()[:4000])
    if images:
        # 模型可能拿不到图片（网关不支持多模态）——先把这种情况说清楚，
        # 免得它对着空气描述截图内容，那就是编造。
        system += ("\n\n## 本轮带图\n用户随提问附了 %d 张图片，你会在用户消息里直接看到图像。"
                   "请基于图里的真实内容回答（报错文案、组件形态、设计稿细节等）；"
                   "若你实际上没有收到任何图像内容，请直接说明「看不到图片」，"
                   "不要凭文件名或上下文猜测图里有什么。" % len(images))

    base = build_prompt(messages, user_text)
    if attachment_note.strip():
        base += "\n\n" + attachment_note.strip()
    if attachment_text.strip():
        base += "\n\n## 用户附件\n" + attachment_text.strip()
    base += "\n\n## 仓库信息\n"
    if reader.tools_enabled:
        base += f"- 仓库根目录：{reader.root}\n"
        base += ("- 你只能通过工具访问仓库。路径用相对仓库根的形式，例如 "
                 "`packages/demo-app/src/components/xxx.vue`。\n")
    else:
        base += "- 本轮**没有开启仓库访问**，你看不到任何仓库内容。\n"
    base += "\n" + _tool_block(specs, max_rounds)

    tools_used: List[Dict] = []
    notes: List[str] = []
    rounds = 0
    res: Dict = {}
    text = ""

    for rnd in range(1, max_rounds + 1):
        rounds = rnd
        convo = base
        if notes:
            convo += "\n\n## 已经查到的仓库内容\n" + "\n\n".join(notes)
        if rnd == max_rounds:
            convo += ("\n\n## 最后要求\n不要再调用任何工具，直接给出最终回答"
                      "（Markdown 正文，引用代码请带 文件路径:行号）。")
        emit({"type": "stage", "stage": f"模型思考（第 {rnd}/{max_rounds} 轮）"})

        # 增量按 60 字符或换行合并后再发，避免一个 token 一个 SSE 事件把通道打满。
        # ⚠ 缓冲必须带 kind：模型先吐 reasoning 再吐 content，若统一按 content 收尾，
        # 最后一截思考会被当成正文渲染到回答里。
        buf: List[str] = []
        buf_kind = ["content"]
        buf_len = [0]

        def flush(_buf=buf, _kind=buf_kind, _n=buf_len):
            if _buf:
                emit({"type": "ai_delta", "kind": _kind[0], "text": "".join(_buf)})
                _buf.clear()
                _n[0] = 0

        def on_delta(k, piece, _buf=buf, _kind=buf_kind, _n=buf_len):
            piece = str(piece or "")
            if k and k != _kind[0]:
                flush()
                _kind[0] = k
            _buf.append(piece)
            _n[0] += len(piece)
            if _n[0] >= 60 or "\n" in piece:
                flush()

        res = ai.complete_text(convo, system, max_tokens=BUDGET, on_delta=on_delta,
                               images=images if rnd == 1 else None)
        flush()
        if res.get("error"):
            return {"reply": "", "tools": tools_used, "patch": None,
                    "error": str(res["error"]), "ai_mode": getattr(ai, "mode", ""),
                    "rounds": rounds}
        raw_model_text = res.get("text") or ""
        text = _strip_dsml(raw_model_text)

        call = _as_tool_call(text)
        # 整段回复就是泄漏的 DSML 工具模板：清洗后变成空串，老逻辑会直接当最终
        # 回答 → 用户看到「（没有产出内容）」却毫无解释。从模板里把 invoke 恢复
        # 成工具调用，照常执行。
        dsml_calls: List[Dict] = []
        if call is None and not text.strip() and "DSML" in raw_model_text:
            dsml_calls = _dsml_tool_calls(raw_model_text)
            if dsml_calls:
                emit({"type": "stage",
                      "stage": "模型把工具调用写成了内部模板（DSML 泄漏），已恢复执行"})
        if (call or dsml_calls) and rnd < max_rounds:
            spec_names = {t["name"] for t in specs}
            for one in ([call] if call else dsml_calls):
                name = one["tool"]
                args = one["arguments"]
                emit({"type": "stage",
                      "stage": f"检索仓库：{_tool_label(name, args)}"})
                if name not in spec_names:
                    result = (f"[错误] 工具 {name!r} 不在可用列表里，"
                              f"只能用：{', '.join(sorted(spec_names))}")
                elif any(name == t["name"] for t in TOOL_SPECS):
                    result = reader.call(name, args)
                else:
                    try:
                        result = str(extra_executor(name, args)) if extra_executor else "[错误] 该工具不可用"
                    except Exception as e:
                        result = f"[工具执行异常] {name}: {e}"
                result = _clip(result, MAX_TOOL_TEXT)
                tools_used.append({"name": name, "arguments": args,
                                   "chars": len(result)})
                emit({"type": "tool", "tool": name, "arguments": args,
                      "result": result[:1200], "chars": len(result)})
                notes.append(
                    f"### 工具 {name} {json.dumps(args, ensure_ascii=False)}\n{result}")
            continue

        # 没有工具调用 = 本轮就是最终回答
        break

    # 轮次用尽时模型可能还在输出工具调用 JSON：那是内部协议，不能当成回答丢给用户
    if _as_tool_call(text):
        text = (text + "\n\n（模型在最后一轮仍在请求工具，没有给出正式回答，"
                       "可重试或换个模型。）")
    elif not text.strip():
        # 清洗/解析后什么都没剩下还一句不说，用户只会看到「没有产出内容」却不知
        # 道为什么（2026-10-22 真实反馈）。把可能的原因与出路说清楚。
        text = ("（模型这一轮没有输出任何正文——大概率是把整段回答写成了内部工具"
                "模板或被截断。请重试一次；若反复出现，可在配置里换个模型，或关闭"
                "「允许查仓库」再试。）")
    reply, patch, perr = split_proposal(text)
    if perr:
        emit({"type": "stage", "stage": perr})
    payload = proposal_payload(patch, getattr(ai, "mode", "")) if patch else None
    if payload and payload.get("error"):
        emit({"type": "stage", "stage": payload["error"]})
    return {"reply": reply, "tools": tools_used, "patch": payload,
            "error": "", "ai_mode": getattr(ai, "mode", ""),
            "rounds": rounds}


def _tool_label(name: str, args: Dict) -> str:
    if name == "repo_grep":
        return f"grep {args.get('pattern', '')[:40]}"
    if name == "repo_read":
        return f"读 {args.get('path', '')[:60]}"
    if name == "repo_list":
        return f"列目录 {args.get('path') or '.'}"
    return name


# ------------------------------------------------------------------ mock
_MOCK_CHANGE_WORDS = ("改", "修改", "加", "新增", "删除", "去掉", "重构", "替换", "统一", "调整")


def looks_like_change(text: str) -> bool:
    """粗略判断用户是不是在要求改代码——只用于 mock 演示时决定要不要附提案。"""
    return any(w in str(text or "") for w in _MOCK_CHANGE_WORDS)


def mock_chat_reply(user_text: str, allow_patch: bool = True) -> Dict:
    """离线演示输出。明确标注 mock，不伪造成真实回答（与 mock_task_result 同口径）。"""
    q = re.sub(r"\s+", " ", str(user_text or "")).strip()[:80]
    reply = (
        "**（Mock 演示回答）** 当前 AI 处于 mock 模式，没有真实调用大模型，"
        "所以这里不会给出真实结论。\n\n"
        f"你问的是：{q or '（空）'}\n\n"
        "配置真实模型（设置 → AI）后，这一步会：\n"
        "1. 自己调用只读工具（列目录 / 读文件 / 正则搜索）到仓库里找证据；\n"
        "2. 用 Markdown 回答，引用代码时带上 `文件路径:行号`；\n"
        "3. 如果你要的是改代码，会在回答末尾附一段改动提案，"
        "由你确认后落成「产出物」，采纳才写工作区。"
    )
    patch = None
    if allow_patch and looks_like_change(user_text):
        reply += ("\n\n（Mock 模式仍然会演示提案链路：下面附了一段**演示用**的改动提案，"
                  "内容不是真的改你的代码。）")
        patch = proposal_payload({
            "summary": "（Mock 演示）在示例组件里补一个可选属性",
            "files": [{
                "path": "src/components/Demo/Demo.vue",
                "action": "overwrite",
                "description": "（Mock 演示）演示用文件，采纳会新建这个文件",
                "content": ("<!-- MOCK 演示内容 —— 配置真实大模型后会按仓库真实代码生成 -->\n"
                            "<template>\n  <div class=\"demo\">{{ label }}</div>\n</template>\n\n"
                            "<script setup lang=\"ts\">\n"
                            "defineProps<{ label?: string }>();\n</script>\n"),
            }],
            "checklist": ["（Mock 演示）确认真实文件路径后再采纳"],
        }, "mock")
    return {"reply": reply, "tools": [], "patch": patch, "error": "",
            "ai_mode": "mock", "rounds": 1, "truncated": False}
