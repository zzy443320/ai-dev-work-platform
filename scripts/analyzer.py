"""Stage 2: locate suspect code and ask the model for SEARCH/REPLACE patches."""
import json
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import usage
from .patch_engine import parse_blocks, render_block_prompt

# ONES 描述是富文本 HTML：标签属性会产生海量垃圾符号（class/data/mime/uuid…）
_TAG_RE = re.compile(r"(?s)<[^>]+>")
_SCRIPT_RE = re.compile(r"(?is)<(script|style)[^>]*>.*?</\1>")
# 富文本的段落结构只存在于标签里（工单常常一个裸换行都没有），所以块级
# 结束标签要换成换行、<br> 换成换行，否则整段文字会被压成一行（知识库卡片
# 的「现象」区就会全部挤在一起）。
_BR_RE = re.compile(r"(?is)<br\s*/?>")
_BLOCK_END_RE = re.compile(
    r"(?is)</(p|div|li|tr|h[1-6]|blockquote|section|article|dd|dt|table|ul|ol|pre)\s*>")
_BLOCK_START_RE = re.compile(
    r"(?is)<(p|div|li|tr|h[1-6]|blockquote|section|article|dd|dt|table|ul|ol|pre)"
    r"(\s[^>]*)?>")
_HR_RE = re.compile(r"(?is)<hr\s*/?>")
_CELL_END_RE = re.compile(r"(?is)</(td|th)\s*>")
_URL_RE = re.compile(r"https?://[^\s<>\"]+", re.I)
_ENTITIES = (("&nbsp;", " "), ("&lt;", "<"), ("&gt;", ">"), ("&amp;", "&"),
             ("&quot;", '"'), ("&#39;", "'"), ("&hellip;", "…"))

# 命中这些路径特征的视为第三方/构建产物，不作为嫌疑文件
_THIRD_PARTY_RE = re.compile(
    r"(^|/)(node_modules|dist|build|public|coverage)(/|$)"
    r"|\.min\.(js|css)$|\.map$|^yarn\.lock$|^package-lock\.json$"
    r"|demo_index|iconfont|monaco-editor|kindeditor", re.I)

# grep **扫描阶段**就排除掉的路径：与 `_THIRD_PARTY_RE` 同一套语义（这些目录/
# 产物永远不是修复目标），只是把过滤从「拿到结果之后」提前到「根本不去读」。
#
# ⭐ 结论先行（2026-10-16 二次实测，**纠正了当天早些时候的归因**）：提速全靠**批量**，
# 排除 vendor 只是顺手——别再把 monaco 当成慢的原因（它只有 2 个文件）。
# 原先逐词 grep：20 个关键词 = 20 次全树扫描 ≈ 160s，而 `schedule` / `超时时间` 这类
# 词会撞上单次超时被**静默**当成「没命中」丢掉 → 真凶所在目录一分都拿不到 → 读取
# 窗口里没有真凶（locate_miss 的一大来源，工单 215890 正是如此）。
#
# 当天实测账（目标仓 8797 文件 / 100MB；D 盘裸读只有 **3.4MB/s**）：
#   · 单次全树 grep ≈ 8~13s（冷缓存 ~25s），**逐文件 open/read 的开销占绝对大头**；
#   · 排除 `**/public/**`（−21MB / −281 文件）后耗时**没有任何可测变化**
#     （交替各 3 次：10760ms vs 10725ms、13189 vs 13295、9812 vs 8055）；
#   · `packages/admin`（含 19MB monaco）单跑只要 1.1s —— 8.7MB 的 tsWorker.js 是
#     一个文件，按文件数计几乎不花钱。
#   · 真正的 20 倍来自「N 次扫描 → 1 次」：160s → ≈7s。
# 排除仍然保留：不花时间，且结果里不再出现产物目录的噪音命中（语义与
# `_THIRD_PARTY_RE` 完全一致，只是把过滤提前到「根本不去读」）。
_GREP_EXCLUDES = (
    ":(exclude,glob)**/node_modules/**",
    ":(exclude,glob)**/dist/**",
    ":(exclude,glob)**/build/**",
    ":(exclude,glob)**/public/**",
    ":(exclude,glob)**/coverage/**",
    ":(exclude,glob)**/*.min.js",
    ":(exclude,glob)**/*.min.css",
    ":(exclude,glob)**/*.map",
    ":(exclude,glob)**/*monaco-editor*/**",
    ":(exclude,glob)**/*kindeditor*/**",
    ":(exclude,glob)**/*iconfont*/**",
    ":(exclude,glob)**/*demo_index*",
)

# 中文停用词：ONES 工单模板里的样板词，对代码定位没有价值
_ZH_STOPWORDS = {"测试环境", "测试分支", "测试账号", "测试链接", "迭代", "缺陷",
                 "问题描述", "复现步骤", "预期结果", "实际结果", "页面", "显示",
                 "异常", "问题", "功能", "应该", "需要", "可以", "没有", "进行"}

# 路径段里的通用词：命中它们说明不了任何定位信息（ai/agent/index 到处都是）
_GENERIC_SEGMENTS = {"index", "main", "app", "src", "lib", "test", "tests", "utils",
                     "common", "shared", "core", "config", "types", "const", "demo",
                     "ai", "agent", "package", "packages", "web", "node",
                     "task", "tasks"}

# ── 工单模板噪音：ONES 缺陷单有固定栏目（【测试环境】/【测试分支】/【测试账号】…），
# 里面的值对代码定位毫无价值，却会变成高分关键词把真正的修改点埋掉。
# 事故（2026-09-23）：「【测试账号】demo/Acme@123456」让 path_tokens 只拿到
# demo/Acme → segment `acme`（高频短词，几乎命中全仓库），
# 于是 tier-0 目录失准；「【测试分支】develop」又在全仓 91 个文件里命中，
# 把 AI 运行日志组件彻底挤出读取窗口。
_NOISE_TOKENS = {
    # 环境/流程样板词
    "develop", "development", "production", "release", "master", "origin",
    "local", "localhost", "staging", "preview", "pre", "dev", "test", "tests",
    "npm", "yarn", "pnpm", "taobao", "registry", "install", "start", "build",
    "lint", "node_env", "test_env",
    # 工单里出现的演示账号/域名片段
    "acme", "demo", "sample", "example", "admin", "root", "password",
    "token", "secret", "apikey", "localhost",
    # 常见版本/技术栈噪音
    "typescript", "javascript", "webpack", "vite", "rsbuild", "babel", "eslint",
    "prettier", "husky", "commit", "branch", "merge", "request", "pull",
}
# 单 token 前缀命中会误伤真词，所以「子串形态」的噪音只用于路径段过滤
# （segment 必须是整段相等才过滤）与超高频关键词过滤。

# 截图/附件文件名：图注（d1-time-list.png）会变成关键词语料，纯垃圾
_IMG_NAME_RE = re.compile(r"[\w-]+\.(?:png|jpe?g|gif|bmp|webp|svg)\b", re.I)

# 纯翻译/文案包：只存 UI 字符串，不承载任何逻辑。缺陷的「修改点」绝不在
# 这里（改 locale 只会改文案，改不了行为）。工单 100001 里 4 个读取名额被
# locale 文件占了 2 个，而真正的渲染组件一个没进。
# ⚠ 目录段判定要按 `[-._/]` 分词：「demo-locale/admin/…」的 locale
# 段带连字符前缀，`/locale/` 这种纯斜杠边界匹配不到。
_LOCALE_RE = re.compile(
    r"(^|[/\-_.])(locales?|i18n|lang|messages|translations)([/\-_.]|$)", re.I)

# 文档/说明：与运行代码无关
_DOC_RE = re.compile(r"\.(md|txt|rst|adoc)$", re.I)

# 堆栈/报错里最常见的「框架内部路径」，命中它们不是缺陷点
_FRAMEWORK_PATH_RE = re.compile(
    r"(^|/)(node_modules|webpack|rollup|vite|@vue|vue-router|vuex|pinia"
    r"|react-dom|regenerator-runtime|tslib|core-js|whatwg-fetch|axios)(/|$)", re.I)

# 代码标识符特征：驼峰（getFinalContent/hasChoiceCard）或下划线（handle_sse_event）。
# 这类 token 出现在工单描述里时几乎总是从堆栈/调用链抄来的真实符号，
# grep 命中即修改点，精度远高于泛词（warn/task/JSON）。
_CAMEL_RE = re.compile(r"[a-z][A-Z]")
_SNAKE_RE = re.compile(r"[a-z0-9]_[a-z0-9]")
# 引号/书名号里的字面量：工单常把报错文案、日志串原样抄进来（「Failed to parse JSON string」）
_QUOTED_RE = re.compile(r"「([^「」]{6,80})」|\"([^\"\n]{6,80})\"|'([^'\n]{6,80})'")

# ── 业务词典：中文业务术语 → 代码里真正会出现的命名 ────────────────────────
# 「一句话工单」定位不准的最大单点原因：工单用中文说「协作助理不要能选自己」，
# 而代码里一个汉字都没有，写的是 collaborator / co-agent。中文词 grep 必然
# 0 命中，于是模型看到的是满屏无关文件，只能认输（工单 216266 就是这样）。
# 只收「反复出现且字面 grep 必不中」的窄词；像「页面」「按钮」「任务」这种
# 每个工单都有的泛词不收——那等于给整个仓库投噪音。
_BIZ_ALIASES: Tuple[Tuple[Tuple[str, ...], Tuple[str, ...]], ...] = (
    (("协作助理", "协作助手", "协作的助理"),
     ("collaboration", "agent-collaboration", "add-collaboration",
      "collaborator", "coAgent", "co-agent")),
    (("定时任务", "定时执行", "重复周期"),
     ("schedule", "scheduler", "cron", "schedule-editor")),
    (("触发用户", "触发人"),
     ("triggerUser", "trigger_user", "triggerUserName")),
    (("触发方式", "触发类型"),
     ("triggerMode", "trigger_mode", "triggerType")),
    (("技能日志", "大模型日志", "工具日志"),
     ("skillLog", "skill_log", "logs-query", "agentLog")),
    (("新会话", "历史会话", "会话列表"),
     ("newConversation", "conversationList", "sessionList",
      "new-conversation", "conversation_list")),
    (("任务列表", "助理任务"),
     ("taskList", "task-list", "taskListPanel")),
    (("工作台",), ("workspace", "agent-workspace")),
    (("模型选择", "选不了模型", "切换模型"),
     ("modelSelect", "model-select", "modelSelection", "modelOpen")),
    (("必填校验", "未校验"), ("required", "validator", "validateRule")),
)


def _seg_hit(low_path: str, seg: str) -> bool:
    """按词边界判断路径段命中，避免 'ai' 命中 'main'、'detail' 这类假阳性。"""
    s = seg.lower()
    if not s.isascii():
        return s in low_path
    return re.search(rf"(?<![a-z0-9]){re.escape(s)}(?![a-z0-9])", low_path) is not None


def _hint_hit(basename: str) -> bool:
    """表单/校验宿主文件名特征，按 -._ 分段精确匹配：
    "form-detail" 命中 form，"ai-platform" 不会误中 form。"""
    parts = re.split(r"[-._]", (basename or "").lower())
    return any(w in parts for w in _FORM_HOST_HINTS)


def _is_noise_segment(seg: str) -> bool:
    """路径段是否是工单模板噪音（分支名/账号/演示域名）。

    ⚠ 必须按 -._ 分段后比对**整段相等**，绝不能用子串：`Acme` 含
    'a','h','i' 三连子串，一子串匹配就命中几乎整个仓库（本案 tier-0 目录
    被它带偏的直接原因）。分段后 `ai-platform` 会拆成 ['ai','platform']，
    platform 不是噪音词，安全保留。"""
    s = (seg or "").strip().lower()
    if not s:
        return True
    if s in _NOISE_TOKENS:
        return True
    return any(p in _NOISE_TOKENS for p in re.split(r"[-._]", s) if p)


# 承载表单/校验规则的文件名特征：缺陷若是"应必填/未校验"，改动点几乎都在这里
_FORM_HOST_HINTS = ("editor", "form", "edit", "create", "modal", "dialog",
                    "setting", "config", "validate", "panel")

# 纯路由壳子/入口，通常只做拼装，不写校验
_CONTAINER_FILES = {"index.vue", "index.ts", "index.tsx", "app.vue", "main.ts"}

# ── 端侧（移动端 / 桌面端）──────────────────────────────────────────────
# 同一个页面在同仓里常有两份实现：`…/lui/pages/schedule/schedule-editor.vue`
# 与 `…/lui/mobile/pages/schedule/schedule-editor.vue`。文件名相同、内容高度
# 相似、关键词命中几乎一样，**没有任何信号**的话排序只能靠运气。工单明说
# 「移动端」时把窗口偏向 mobile 那一份，模型才不会照着桌面端代码写补丁
# （215890 就是：工单是移动端，verify 阶段去拍的也是桌面页）。
_SIDE_MOBILE = ("移动端", "手机端", "手机版", "移动版", "app端", "小程序", "h5", "wap")
_SIDE_DESKTOP = ("桌面端", "电脑端", "pc端", "网页端", "web端", "桌面版")
# 路径段里的端侧标记（按 -_. 分段后整段比对，避免 "mobile" 命中 "mobilesale"）
# ⚠ 桌面端只认 pc/desktop：`web/` 在 monorepo 里太常见，拿它当桌面标记会让
# 一整棵子树白拿加权，把真正的改动点淹掉。
_MOBILE_SEGS = {"mobile", "h5", "wap", "mapp"}
_DESKTOP_SEGS = {"pc", "desktop"}


def _side_hint_of(text: str) -> str:
    """从工单正文判端侧：'mobile' / 'desktop' / ''（判不出来就两边都不偏）。

    ⚠ 必须「哪边信号多才偏哪边」：工单描述里同时出现「移动端」和「桌面端」
    （对比类描述很常见）时返回空串，宁可不用这个信号也不能押错端。"""
    low = (text or "").lower()
    mob = sum(1 for t in _SIDE_MOBILE if t in low)
    desk = sum(1 for t in _SIDE_DESKTOP if t in low)
    # URL / 路径形态的端侧标记（工单常只贴一个移动端地址，正文不提"移动端"）
    if re.search(r"(?:^|[/#?_.\-])mobile(?:[/#?_.\-]|$)", low):
        mob += 1
    if re.search(r"(?:^|[/#?_.\-])(?:pc|desktop)(?:[/#?_.\-]|$)", low):
        desk += 1
    if mob == desk:
        return ""
    return "mobile" if mob > desk else "desktop"


def _side_of_path(low_path: str) -> str:
    """路径属于哪一端：'mobile' / 'desktop' / ''（没有端侧标记）。"""
    segs = {s for s in re.split(r"[-_/.]", low_path or "") if s}
    if segs & _MOBILE_SEGS:
        return "mobile"
    if segs & _DESKTOP_SEGS:
        return "desktop"
    return ""


def _dedupe(seq) -> List[str]:
    """保序去重。重复项曾把 hard[:22] 的名额吃光（本案 startTime 在 idents 里
    出现 4 次、JSON 残段反复进 quoted），导致 path_tokens/segments 永远进不了
    grep 关键词表——必须先去重再截断。"""
    out, seen = [], set()
    for x in seq:
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _clean_path_tokens(tokens: List[str]) -> List[str]:
    """路径提示 token 清洗：只留「像真实相对路径」的候选。

    描述里的账号（demo/Acme@123456）、URL 残段（cn/demo-workspace/schedule）、
    中文短语（观察日期/时间控件的可编辑性）都会被正则捞进来；脏 token 曾把
    segments[-1] 污染成 create，让真正的目标目录失去 tier-0 资格。
    规则：去首尾斜杠、去重保序、至少两个段、至少一个 ≥4 字符段。"""
    out: List[str] = []
    seen = set()
    for tok in tokens:
        tok = (tok or "").strip("/").strip()
        if len(tok) < 5 or "/" not in tok:
            continue
        segs = [s for s in tok.split("/") if s]
        if len(segs) < 2 or all(len(s) < 4 for s in segs):
            continue
        if tok.lower() in seen:
            continue
        seen.add(tok.lower())
        out.append(tok)
    return out


def _is_noise_path(p: str) -> bool:
    """路径候选是否被工单模板噪音污染（分支名/账号段）。"""
    p = (p or "").lstrip("./")
    segs = [s for s in re.split(r"[/\\]", p) if s and s not in (".", "..")]
    if not segs:
        return True
    return any(_is_noise_segment(s) for s in segs)


# 路由里常见、但**指不到具体目录**的段：当成目录线索只会给一大批同名文件白加
# 权重（`xxx-detail.vue` 遍地都是），把真正的改动点淹掉。只列长度 ≥6 的
# （更短的已被长度门槛挡掉）。
_ROUTE_GENERIC_SEGS = {"detail", "details", "logout", "search-result", "preview"}


def _route_to_dir_tokens(text: str) -> List[str]:
    """把前端路由串反解成疑似目录名，供 tier-0 目录判定使用。

    工单里的「页面定位」常写成前端路由（`admin/#/demo-skill-log`）。
    真实源码目录却是 kebab 化的组件路径（`demo/widgets/skill-log/`），
    直接 grep 路由串必然 0 命中。这里把路由按 kebab 拆词后再回拼相邻词对，
    生成 `demo-skill` / `skill-log` 等候选，
    让候选路径的「目录段」有机会撞上真实目录名。

    ⚠ 只在 `#/`（前端 hash 路由）或裸 kebab 路由段的语境下触发，避免把
    普通英文词组误当路由。

    ⚠⚠ 输出**必须包含完整路由段本身**（如 demo-skill-log），不能只有
    相邻词对：真实目录常是路由段的后缀（skill-log ⊆ demo-skill-log），
    尾缀匹配靠它。注意：返回值不含斜杠——调用方绝不能再把它丢进要求含 '/'
    的清洗函数（曾因过 _clean_path_tokens 的斜杠检查导致 route_tokens 全
    军覆没，admin/#/demo-skill-log 工单因此定位到无关模块）。"""
    out: List[str] = []
    # hash 路由：admin/#/demo-skill-log  或  /#/demo-skill-log
    for m in re.finditer(r"#/([\w\-/]{3,80})", text):
        route = m.group(1).strip("/").split("?")[0]
        segs = [s for s in route.split("/") if s]
        for seg in segs:
            words = [w for w in seg.split("-") if w]
            if len(words) < 2:
                # ⭐ 单词段也要留：真实目录名常常就是一个词——工单 215890 的路由是
                # `#/agent-workspace/schedule`，真凶就在 `…/lui/mobile/pages/schedule/`
                # 下。旧实现要求「≥2 个 kebab 词」，于是**唯一的真目录线索被整条
                # 丢掉**，窗口里塞满了别的 mobile 组件，模型只能拒出补丁。
                # 用「够长 + 不是通用词 + 不是模板噪音」兜底，避免 login/list 之类
                # 的泛段把目录判定带偏。
                if (len(seg) >= 6 and seg.lower() not in _GENERIC_SEGMENTS
                        and seg.lower() not in _ROUTE_GENERIC_SEGS
                        and not _is_noise_segment(seg) and seg not in out):
                    out.append(seg)
                continue
            # 完整段本身（demo-skill-log）——尾缀匹配的真目录钥匙
            full = "-".join(words)
            if len(full) >= 8 and full not in out:
                out.append(full)
            # 相邻词两两组合（demo-skill / skill-log）
            for i in range(len(words) - 1):
                cand = f"{words[i]}-{words[i + 1]}"
                if len(cand) >= 8 and cand not in out:
                    out.append(cand)
        # 整条路由再留一份**带斜杠**的形态（agent-workspace/schedule）：下游
        # `_target_dirs` 的「末段 + 次末段」兜底只认含 '/' 的 token，不含斜杠的
        # 路由段永远进不了 tier-0 —— 于是路由里的 `schedule` 拿不到目录级加权。
        if len(segs) >= 2:
            joined = "/".join(segs)
            if joined not in out:
                out.append(joined)
    return out[:5]


def extract_stack_paths(text: str, limit: int = 4) -> List[str]:
    """从堆栈/报错文本里抽「文件路径:行号」——最高精度的修改点证据。

    报错堆栈里的路径（`at packages/a/b/c.vue:405:12`）就是出错文件本身，
    比任何关键词打分都准。放在 `_extract_keywords` 之外单独做，是因为它
    需要「路径:行号」这种跨字段结构，会被普通的 token 正则切碎。

    会自动剔除 node_modules / 框架内部路径，并按出现顺序保序去重。"""
    out: List[str] = []
    for m in re.finditer(r"([\w./@-]+\.(?:vue|ts|tsx|js|jsx|less|scss|css))[:：](\d{1,6})",
                         text, re.A):
        fp = m.group(1).lstrip("./")
        if _FRAMEWORK_PATH_RE.search(fp) or _THIRD_PARTY_RE.search(fp):
            continue
        if 1 <= int(m.group(2)) <= 99999 and fp not in out:
            out.append(fp)
    return out[:limit]


def load_precedent_files(proposals_dir: str, limit: int = 40) -> List[str]:
    """历史已采纳提案改过的文件 = 该项目最可信的修改点先例。

    只认 status=applied（真正写进仓库且经人工确认）的提案；按 created 倒序取
    最近 limit 条，返回去重后的相对路径列表。同一模块反复出缺陷时
    （用户反馈「输入其他工单还是会出现这个问题」），先例文件几乎总是修改点。
    任何异常都静默返回空列表——先例只是加权信号，绝不能炸掉定位流程。"""
    try:
        root = Path(proposals_dir)
        if not root.is_dir():
            return []
        items: List[Tuple[str, List[str]]] = []
        for f in root.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            if data.get("status") != "applied":
                continue
            files: List[str] = []
            for b in ((data.get("analysis") or {}).get("patch_blocks") or []):
                fp = str((b or {}).get("file_path") or "").replace("\\", "/")
                if fp and fp not in files:
                    files.append(fp)
            for b in ((data.get("patch") or {}).get("blocks") or []):
                fp = str((b or {}).get("file_path") or "").replace("\\", "/")
                if fp and fp not in files:
                    files.append(fp)
            if files:
                items.append((str(data.get("created") or ""), files))
        items.sort(key=lambda x: x[0], reverse=True)
        out: List[str] = []
        for _, files in items[:limit]:
            for fp in files:
                if fp not in out:
                    out.append(fp)
        return out
    except Exception:
        return []


def strip_html(text: str) -> str:
    """ONES 富文本描述 → 纯文本（保留 URL 路径部分，去掉标签与实体）。

    换行语义必须保住：富文本的段落/列表结构只体现在标签上，工单里经常一个
    裸换行都没有。一律 `sub(" ")` 会把整篇描述压成一行，知识库卡片的「现象」
    就会挤成一团，同时关键词抽取也会把相邻两句粘在一起造出假关键词。
    """
    text = text or ""
    text = _SCRIPT_RE.sub(" ", text)
    # 保留完整 URL（协议+域名+路径）。曾只保留 /path 部分——但剥掉域名的裸路径
    # （application/vd11LQY/application-list/vd_customer）会被 _extract_keywords
    # 当成代码路径提示，给同名目录的一堆无关文件投 tier-0/段分，把真正的修改点
    # 挤出读取窗口（工单 214646）。域名噪音由关键词抽取层的 URL 剥除统一处理，
    # 知识卡片侧拿到完整链接反而更可用。
    text = _URL_RE.sub(lambda m: " " + m.group(0) + " ", text)
    # 块级边界 → 换行，行内标签 → 空格（先块级后行内，避免 <p> 被当空格吃掉）
    text = _BR_RE.sub("\n", text)
    text = _HR_RE.sub("\n", text)
    text = _BLOCK_END_RE.sub("\n", text)
    text = _BLOCK_START_RE.sub("\n", text)
    text = _CELL_END_RE.sub("  ", text)   # 同行的表格单元格用空格分隔
    text = _TAG_RE.sub(" ", text)
    for ent, ch in _ENTITIES:
        text = text.replace(ent, ch)
    text = re.sub(r"[ \t]+\n", "\n", text)      # 去掉行尾空白（含 &nbsp; 变来的）
    text = re.sub(r" *\n *", "\n", text)        # 统一行首缩进
    return re.sub(r"\n{3,}", "\n\n", text).strip()


# 判断「模型认为根因不在前端仓库」的信号词。
# 分两档计分：显式结论（模型直接说清非前端/后端）权重 2，间接线索（提到后端、
# 服务端、接口层）权重 1。总分 ≥2 才判定——单提一句「接口」不算，避免把
# 「窗口不足但改动点其实在前端」的失败误标成后端缺陷。
_NON_FRONTEND_STRONG = (
    "非前端缺陷", "不修改任何前端文件", "不需要修改前端", "前端无需修改",
    "根因在后端", "问题在后端", "后端缺陷", "需改后端", "后端修复",
    "不属于前端", "超出前端范围",
)
_NON_FRONTEND_WEAK = ("后端", "服务端", "接口层", "后端接口", "服务端接口",
                      "数据库", "SQL", "存储", "未命中")
_API_PATH_RE = re.compile(r"/(?:api|rest|v\d)/(?:[\w.-]+/)*[\w.-]+", re.I)


def detect_non_frontend(analysis: Dict, block_count: int = 0) -> bool:
    """从模型的结论文本判断根因是否在前端仓库之外（后端/接口/数据）。

    为什么需要服务端兜底：prompt 里让模型「非前端缺陷时以该前缀开头」只是
    软约束，真实回答常写成「问题落在 /api/api/ai/agent/logs/query 对
    logType=SKILL 的条件匹配与字段存储上，不修改任何前端文件」——措辞自由，
    category 还可能是「其他」。只看前缀/枚举会让这类正确答案仍显示成红色
    「未生成可应用补丁」（工单 100002 的实际情况）。

    有补丁时一律返回 False：能改前端就不算非前端缺陷。"""
    if block_count:
        return False
    text = " ".join(str((analysis or {}).get(k) or "")
                    for k in ("root_cause", "explanation", "prevention"))
    if not text.strip():
        return False
    score = sum(2 for s in _NON_FRONTEND_STRONG if s in text)
    score += sum(1 for s in _NON_FRONTEND_WEAK if s in text)
    # 「接口」出现且带具体 API 路径 = 明确的接口层归因
    if _API_PATH_RE.search(text) and ("接口" in text or "请求" in text):
        score += 1
    return score >= 2


class DefectAnalyzer:
    # 标记本类支持「只定位、不产补丁」：工作流在 agent 启用时以 produce_patch=False
    # 调用，消除「一次成型补丁」与 agentic 修复并行的双轨。
    supports_locate_only = True

    def __init__(
        self,
        repo_path: str,
        ai_model,
        # 窗口 4→6：4 个名额在 8000+ 文件的企业级 monorepo 里
        # 几乎必然漏掉真正的改动点——即使稀有标识符加权后它已排进候选池前 6
        # （工单 214646：import-input.vue 排第 6，前 4 被同分信号文件占满）。
        # 大文件走关键词锚点窗口化，token 增量可控。
        max_files: int = 6,
        file_cap_bytes: int = 12000,
        context_lines: int = 80,
        precedent_dir: str = "",
    ):
        self.repo_path = Path(repo_path).resolve()
        self.ai = ai_model
        self.max_files = max_files
        self.file_cap_bytes = file_cap_bytes
        self.context_lines = context_lines
        # 历史已采纳提案目录：analyze() 每次现读，保证服务长驻时先例状态新鲜
        self.precedent_dir = precedent_dir or ""
        self._precedent_files: List[str] = []
        self._repo_total = 0
        self._side_hint = ""  # 端侧语境（mobile/desktop），analyze() 每轮重算
        self._grep_dropped: List[str] = []  # 本机 grep 超时/失败而没真正搜过的词
        self._comments_text = ""  # 评论区正文，analyze() 每轮重算
        self._screen_text = ""  # 截图识图文字，analyze() 每轮重算
        # 本轮定位真正读到的文件窗口（路径 → 原文）。工作流把它交给修复循环复用，
        # 避免 agent 从零 grep/read 再烧一遍轮次。
        self.last_windows: Dict[str, str] = {}

    # ------------------------------------------------------------------ public
    def analyze(self, defect: Dict, on_delta=None, produce_patch: bool = True) -> Dict:
        """定位缺陷。

        `produce_patch=False` 时只做定位（关键词/检索/窗口/证据），不调模型生成
        一次成型补丁——agentic 修复循环启用时由 LocateService 这样调用；旧链路、
        mock 模式或专项测试仍可保持 `produce_patch=True` 的完整行为。
        """
        self.last_windows = {}
        title = defect.get("title", "")
        desc = strip_html(self._defect_desc(defect))
        text = f"{title}\n{desc}"

        # ── 评论区并入定位文本 ────────────────────────────────────────
        # 工单信息源不能遗漏评论区：同事在评论里补的环境地址、已排除项、
        # 现象复述、接口参数，往往比正文更能锁到改动点。评论里的截图也算
        # 信息源，但识图另算一步（见 image_ref 提示），这里先把文字接进来。
        self._comments_text = self._comments_block(defect, limit=6000)
        if self._comments_text:
            text += "\n【工单评论区（同事补充）】\n" + self._comments_text

        # ── 截图识图文字并入定位语料 ──────────────────────────────────
        # 「一句话 + 截图」类工单的唯一可用文本就在这里：截图里的按钮原文/
        # 报错提示能直接命中 i18n 词条与引用组件。识图没做时这一段为空，
        # 绝不做事后猜测（见 ticket_vision）。
        self._screen_text = str(defect.get("screen_terms_text") or "")
        if self._screen_text:
            # 关键词抽取只吃「纯字串」：不能把「界面文字：」「页面/状态：」这种
            # 我自己的栏目标签也塞进去——它们会被短语抽取当成 UI 文案去搜，
            # 白白占掉置顶名额。标签只在 prompt 里保留（见 _build_prompt）。
            st = defect.get("screen_terms") or {}
            plain = "、".join(
                str(x) for k in ("ui_text", "errors", "idents")
                for x in (st.get(k) or []))
            if plain:
                text += "\n" + plain

        # 堆栈/报错里点名的文件 = 出错文件本身，比任何打分都准。
        # 直接进"必读"名单，不参与排序竞争。
        self._stack_files = extract_stack_paths(text)

        # 历史先例：本项目近期人工采纳过的补丁文件，是同一模块再次出缺陷时
        # 最可信的修改点信号。每次 analyze 现读（服务长驻时提案状态会变化）。
        # ⚠ 先例记的是**落盘当时**的路径，上游挪过目录就会整条失效 —— 必须
        # 先映射回仓库里的真实路径，否则这套信号会静默消失（见 _resolve_precedent）。
        if self.precedent_dir:
            self._precedent_files = self._resolve_precedent(
                load_precedent_files(self.precedent_dir))

        keywords, path_tokens = self._extract_keywords(text)
        self._grep_dropped = []
        # 超高频关键词（分支名/账号/技术栈）几乎命中整个仓库，只会把噪音文件
        # 抬进候选池，真正的小众标识符（startTime）反被挤掉。按「命中文件数」
        # 做一次频次闸门：命中 >8% 仓库文件的关键词直接出局。
        keywords, dropped = self._drop_high_freq_keywords(keywords)
        self._freq_dropped = dropped
        # "应必填/未校验"类缺陷的改动点在表单组件，把这个语境传给排序阶段
        self._wants_validation = any(
            t in text.lower() for t in ("必填", "校验", "required", "validate", "validator"))
        # 端侧语境：移动端/桌面端两份实现里偏工单说的那一份（见 _side_hint_of）
        self._side_hint = _side_hint_of(text)
        suspect_files = self._scan_repo(keywords, path_tokens)

        # ── 文案短语的内容级命中 ───────────────────────────────────────
        # 界面文案类缺陷的改动点常在 i18n 资源里，路径打分永远排不进来；拿工单
        # 原串全仓搜，命中文件免竞争置顶，并把短语并入 keywords——大文件的读取
        # 窗口因此锚定在命中行，模型看到的是 `roleSetting: '角色设定'` 这种能
        # 直接写进 SEARCH 块的原文，而不是靠猜。
        phrases = self._extract_phrases(text)
        # 标题里的业务术语本身就是仓库里真实存在的 UI 文案（「协作助理」在
        # agent-collaboration-panel.vue 里逐字出现），拿它全仓搜比任何打分都准：
        # 只取标题（人工写的、不含工单模板噪音），且长度≥3 字避免「定时」这类泛词。
        title = str(defect.get("title") or "")
        biz_phrases = [t for terms, _ in _BIZ_ALIASES for t in terms
                       if len(t) >= 3 and t in title]
        # 截图识图抄出来的界面文字：工单里根本没有这些字，但它们在代码（i18n
        # 词条/模板）里逐字存在——直接当文案短语全仓搜，命中即置顶。
        screen_ui = [str(t).strip() for t in
                     ((defect.get("screen_terms") or {}).get("ui_text") or [])
                     if 2 <= len(str(t).strip()) <= 24]
        extra = _dedupe(biz_phrases + screen_ui)[:8]
        if extra:
            phrases = _dedupe(list(phrases) + extra)[:12]
        content_hits = self._content_scan(phrases)
        phrase_meta: List[str] = []
        if content_hits:
            # 二级跳转：词条 key → 引用它的组件（改动点常在引用方，见 _key_refs_scan）
            for rel, info in self._key_refs_scan(content_hits).items():
                content_hits.setdefault(rel, info)
            # 置顶最多 4 个：必须给路径打分（目录判定 / 历史先例 / 稀有标识符）
            # 留 2 个名额，否则文案类工单会把其它信号全挤掉。
            top = list(content_hits)[:4]
            suspect_files = top + [f for f in suspect_files if f not in top]
            # 只并入**确实命中了**的短语：没命中的短语并进来只会污染开窗
            # （泛中文在无关组件里也能命中几行，把窗口拖偏）。
            hit_phrases = [i["phrase"] for i in content_hits.values()
                           if i.get("kind") == "phrase"]
            keywords = list(dict.fromkeys(hit_phrases)) + [
                k for k in keywords if k not in hit_phrases]
            for rel, info in list(content_hits.items())[:5]:
                how = ("工单原文文案" if info.get("kind") != "key"
                       else f"上一条文案的词条 key「{info['phrase']}」被引用")
                phrase_meta.append(
                    f"{how}命中 {rel} 第 "
                    f"{','.join(str(n) for n in info['lines'][:4])} 行，"
                    f"原文：{info['samples'][0][:120]}")
        elif phrases:
            # 全搜不到也是有效结论，必须明说。否则模型会把它当成「没搜过」：
            # 要么盲猜一个不存在的文件，要么直接认输（215722 就是这么交回人工的）。
            phrase_meta.append(
                "工单提到的界面文案 " + " / ".join(phrases[:4])
                + " 在全仓（含未跟踪文件、跳过二进制）都没有搜到——改动点可能不在"
                  "本仓库（后端下发 / 其它分支 / 已被人改过）。请检查相邻词条与"
                  "组件对这些词条的引用后再下结论，不要直接认定无解")

        # 堆栈点名的文件提到最前：这是唯一"不依赖打分、直接读"的信号，
        # 因为堆栈行号就是出错现场（`at packages/a/b/c.vue:405`）。
        stack = [f for f in getattr(self, "_stack_files", []) if f not in suspect_files]
        if stack:
            suspect_files = stack + suspect_files
        snippets, meta = self._read_contexts(suspect_files, keywords)
        meta = phrase_meta + meta
        # 本机 grep 超时/失败而**没真正搜过**的关键词必须明说：静默丢弃正是
        # 「工具骗模型」—— 模型会以为「全仓都搜遍了没有」，据此下错误结论
        # 或者干脆认输（工单 215890 的 `schedule` 就是这么被丢掉的）。
        missed = _dedupe(self._grep_dropped)
        if missed:
            meta = [
                "⚠ 以下关键词本机 git grep 超时/失败，**并没有真正搜过**，"
                "不要据此认定「全仓都没有」："
                + "、".join(str(m) for m in missed[:8])
            ] + meta

        # 只定位模式：定位阶段不再调模型生成一次成型补丁（避免与 agentic 修复双轨），
        # 已读窗口保存在 self.last_windows 供 LocateService 传给修复循环复用。
        self.last_windows = dict(snippets)
        if not produce_patch:
            return {
                "defect_id": defect.get("id") or defect.get("issueUUID"),
                "title": title,
                "keywords": keywords,
                "suspect_files": suspect_files,
                "read_files": list(snippets),
                "locate_empty": not snippets,
                "phrases": phrases,
                "phrase_hits": {rel: info["lines"][:6]
                                for rel, info in (content_hits or {}).items()},
                "locate_retry": "",
                "patch_retry": "",
                "truncation": meta,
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
                "ai_mode": getattr(self.ai, "mode", "unknown"),
                "ai_error": "",
                "locate_only": True,
            }

        prompt = self._build_prompt(defect, snippets, meta)
        # reasoning 模型（deepseek-flash 等）的隐藏推理 token 与正式回答共享
        # max_tokens 配额；给少了会出现 content 字段直接缺失（finish_reason=length）。
        # 8000 仍被观察到偶发吃光，故留到 16000 的余量。
        with usage.step("locate"):
            ai_result = self.ai.complete(prompt, max_tokens=16000, on_delta=on_delta)

        raw_patch = ai_result.get("patch_blocks", "") or ai_result.get("fix_suggestion", "")
        blocks, parse_errors = parse_blocks(raw_patch)

        # ── 二次定位重试（最多一次）──────────────────────────────────
        # 模型按「宁缺勿猜」护栏拒出补丁时，会在 root_cause/explanation 里点名
        # 需要看的目录/文件。分两路补窗口：① 点名的**具体文件**直接强制开窗
        # （不依赖得分排序——真改动点可能排在读取名额之外，本案
        # repeat-form.vue 排第 5）；② 目录提示走重扫投票。
        retry_note = ""
        windows = dict(snippets)
        if not blocks and not ai_result.get("error"):
            hints = self._model_hints(ai_result, path_tokens)
            exts = {"vue", "ts", "tsx", "js", "jsx"}
            file_hints = [h for h in hints
                          if h.rsplit(".", 1)[-1].lower() in exts]
            dir_hints = [h for h in hints if h not in file_hints]
            snippets2, meta2 = dict(snippets), list(meta)
            forced: List[str] = []
            # 模型**明确点名**的文件（③ 要用它的同目录邻居做扩散开窗）
            hint_files: List[str] = []
            # 预算按「成功开窗数」计，不是按提示条数截断：模型常把已读过的
            # 文件再点一遍、或点名一个不存在的文件（幻觉名）——若在解析前
            # 就 [:2] 截断，真提示会被前面两条废提示挤掉（工单 214872：
            # file_hints=['edit-method_table.vue'(已读), 'edit-method_sap.vue'
            # (不存在), 'method-extra-fields.vue'(真改动点)]，第三条永远轮不到）。
            # ⭐ 上限 2 → 3（2026-10-16，215890 第 4 趟）：模型在结论里按**完整路径**
            # 点名了三份文件（`composer/mobile/index.vue`、`composer-mobile-toolbar.vue`、
            # `composer.mixin.ts`）并明说「缺陷取决于三份未被提供的文件」——只开 2 个
            # 就一定少一份，而它已经指得很准了。总量仍由 max_files+4 兜住。
            opened_file_hints = 0
            for fp in file_hints:
                if opened_file_hints >= 3 or len(snippets2) >= self.max_files + 4:
                    break
                resolved = self._resolve_file_hint(fp)
                if not resolved or resolved in snippets2:
                    # 解析失败/已读过不占预算，继续看下一条提示
                    continue
                t, note = self._read_one(resolved, keywords)
                if t is not None:
                    snippets2[resolved] = t
                    if note:
                        meta2.append(note)
                    forced.append(resolved)
                    hint_files.append(resolved)
                opened_file_hints += 1
            # ② 目录提示的直接子组件强制开窗：模型点名目录时，真正的流程/
            # 校验主组件常因关键词得分不如目录里的报告/预览组件而进不了窗口
            # （预算此前只有 max_files+2，重试窗口几乎全被全仓扫描占满）。
            # 必须排在目录重扫**之前**，主组件才抢得到预算。
            resolved_dirs: List[str] = []
            for dh in dir_hints:
                if len(resolved_dirs) >= 2:
                    break
                d = self._resolve_dir_hint(dh)
                if not d or d in resolved_dirs:
                    continue
                resolved_dirs.append(d)
                for rel in self._dir_entry_children(d, keywords):
                    if len(snippets2) >= self.max_files + 4:
                        break
                    if rel in snippets2:
                        continue
                    t, note = self._read_one(rel, keywords)
                    if t is not None:
                        snippets2[rel] = t
                        if note:
                            meta2.append(note)
                        forced.append(rel)
            # ③ ⭐ 点名文件的**同目录邻居**也要开窗（2026-10-16，215890 第 4 趟重放）。
            # 模型点名某个文件之后，答案经常就在它旁边：同一个功能模块拆成
            # `index.vue` + `xxx-toolbar.vue` + 上一级的 `xxx.mixin.ts` 是这类仓库的常态。
            # 第 4 趟实测：模型被强制开窗拿到 `composer/mobile/index.vue` 之后，结论变成
            # 「openModelPanel / selectMobileModel / <ComposerMobileModelPanel> 三处全是转发
            # 逻辑，缺陷取决于**三份未被提供的文件**」—— 而那三份正是它的同目录 / 上一级
            # 目录邻居。偏偏这一轮的目录提示是 `keepEditorExpanded/showSubmit`、`props/events`
            # 这类**标识符**（`_resolve_dir_hint` 解析不出目录），于是邻居一个都没进窗口，
            # 7 轮耗尽只能认输。邻居同样走关键词命中排序（`_dir_entry_children`），
            # 且只吃剩余预算；不作为「点名文件」记进 note（那个措辞要如实）。
            if hint_files and len(snippets2) < self.max_files + 4:
                sib_dirs: List[str] = []
                for rel in hint_files:
                    for d in self._sibling_dirs(rel, up=2):
                        if d not in sib_dirs:
                            sib_dirs.append(d)
                for d in sib_dirs[:2]:
                    if len(snippets2) >= self.max_files + 4:
                        break
                    for rel in self._dir_entry_children(d, keywords):
                        if len(snippets2) >= self.max_files + 4:
                            break
                        if rel in snippets2:
                            continue
                        t, note = self._read_one(rel, keywords)
                        if t is not None:
                            snippets2[rel] = t
                            if note:
                                meta2.append(note)
            if dir_hints:
                merged = (dir_hints + list(path_tokens))[:8]
                kws2, _ = self._extract_keywords(text + "\n" + " ".join(dir_hints))
                suspect2 = self._scan_repo(kws2, merged)
                extra, extra_meta = self._read_contexts(suspect2, kws2)
                for k, v in extra.items():
                    if k not in snippets2 and len(snippets2) < self.max_files + 4:
                        snippets2[k] = v
                meta2 += [m for m in extra_meta if m not in meta2]
            fresh = [f for f in snippets2 if f not in snippets]
            if fresh:
                # 模型点名的新文件提到 prompt 最前：模型正是为了看它们才
                # 要求重试，排在四个旧窗口末尾会被长上下文稀释注意力
                snippets2 = {**{k: snippets2[k] for k in fresh},
                             **{k: v for k, v in snippets2.items()
                                if k not in fresh}}
                windows = snippets2
                note = (f"第一轮窗口不足，已按模型提示补充定位"
                        f"（点名文件 {', '.join(forced) or '-'}"
                        f"{'；目录 ' + ', '.join(dir_hints) if dir_hints else ''}），"
                        f"新增窗口：{', '.join(fresh[:3])}")
                prompt2 = self._build_prompt(
                    defect, snippets2, meta2 + [f"（{note}）"])
                with usage.step("locate_retry"):
                    ai2 = self.ai.complete(prompt2, max_tokens=16000,
                                          on_delta=on_delta)
                raw2 = ai2.get("patch_blocks", "") or ai2.get("fix_suggestion", "")
                blocks2, errs2 = parse_blocks(raw2)
                if blocks2 and not ai2.get("error"):
                    ai_result, raw_patch = ai2, raw2
                    blocks, parse_errors = blocks2, errs2
                    suspect_files = suspect_files + [f for f in fresh
                                                     if f not in suspect_files]
                    snippets, meta = snippets2, meta2
                    retry_note = note + "；重试成功"
                else:
                    retry_note = note + "；重试仍未获得补丁"
                    parse_errors = parse_errors + [retry_note]
                    # ⭐⭐ **窗口必须一起采纳，不能只看「这一轮有没有补丁」**
                    # （2026-10-16，215890 三趟重放才挖到）。旧实现只在
                    # 「重试拿到了补丁」时才把 snippets2 / fresh 提交上去；重试没补丁
                    # 就整批丢弃 —— 可「模型说『我得先看到那个文件』」正是触发重试的
                    # 理由，这一路才是常态。于是记录自相矛盾：说明里写着「缺陷只可能
                    # 落在移动端 Composer（…/chat/chat-kit/components/composer/
                    # mobile/index.vue）」，窗口里却全是 `lui/**/schedule/*`，
                    # 一个 chat/composer 文件都没有。模型点名强制开窗的那几个文件是
                    # 真金白银查出来的**信息**，补丁只是这一轮的**产出** —— 不能因为
                    # 没产出就把信息也扔了：修复 agent 拿不到窗口就只能自己 grep 重找，
                    # 轮次耗尽认输（这正是 215890 的实际死法）。
                    snippets, meta = snippets2, meta2
                    suspect_files = suspect_files + [f for f in fresh
                                                     if f not in suspect_files]
                    # 第二轮根因结论也比第一轮新鲜。不采纳会让提案停留在第一轮的
                    # 过时判断（曾一直显示「common.ts 本次未提供」，而第二轮
                    # 实际已看过该文件并改判「根因在后端」），误导排查方向。
                    for k in ("root_cause", "explanation", "prevention",
                              "category"):
                        v2 = str(ai2.get(k) or "").strip()
                        if v2:
                            ai_result[k] = v2
            # fresh 为空：模型提示的窗口与第一轮重合，重试无意义，保持原结果

        # ── 第三轮兜底：定向「只出补丁」（最多一次）──────────────────
        # 前两轮确认了根因却仍拿不到合法补丁块时，最常见的原因是推理模型
        # 把输出花在分析文字上、或分析+补丁混写导致 JSON 崩坏。此时不再重复
        # 分析：把已有结论 + 文件窗口塞进一个「只准填 patch_blocks」的最小
        # prompt，把开放式生成变成填空题（工单 214872 类失败的最终兜底）。
        patch_retry = ""
        if (not blocks and not ai_result.get("error") and windows
                and not detect_non_frontend(ai_result, 0)):
            blocks, raw3, patch_retry, errs3 = self._patch_only_fallback(
                ai_result, windows, on_delta)
            if blocks:
                raw_patch = raw3
                parse_errors = errs3
                ai_result["patch_blocks"] = raw3
            else:
                parse_errors = parse_errors + [patch_retry]

        # 定位为空是"护栏触发"，必须与"补丁生成失败"区分开，
        # 否则用户看到的现象都是"无法生成补丁"，无法判断该修什么。
        non_frontend = detect_non_frontend(ai_result, len(blocks))
        locate_empty = not snippets
        if locate_empty and not parse_errors:
            pass
        elif locate_empty:
            parse_errors = ["定位阶段没有找到嫌疑文件（护栏触发，未让模型盲猜）"] + parse_errors
        elif not raw_patch and not ai_result.get("error"):
            # 模型正常回复了分析（root_cause 有内容）但没给 SEARCH/REPLACE 块，
            # 与"AI 调用失败/超时"是两回事，分开提示。
            parse_errors = [
                ("模型判断根因不在前端仓库（证据见根因），未生成前端补丁——"
                 "建议转后端/接口排查，或在工单补充后端信息后重跑"
                 if non_frontend else
                 "模型返回了分析但未给出 SEARCH/REPLACE 补丁块"
                 "（可能是嫌疑窗口不足以确定改法，需补充上下文）")
            ] + parse_errors

        self.last_windows = dict(snippets)
        return {
            "defect_id": defect.get("id") or defect.get("issueUUID"),
            "title": title,
            "keywords": keywords,
            "suspect_files": suspect_files,
            "read_files": list(snippets),
            "locate_empty": not snippets,
            "phrases": phrases,
            "phrase_hits": {rel: info["lines"][:6]
                            for rel, info in (content_hits or {}).items()},
            "locate_retry": retry_note,
            "patch_retry": patch_retry,
            "truncation": meta,
            "root_cause": ai_result.get("root_cause", ""),
            "category": ai_result.get("category", "其他"),
            # 根因不在前端仓库（后端/接口/数据）→ 前端确实无补丁可出，
            # 与「没定位到、模型拒猜」是两种结论，UI 必须分开提示
            "non_frontend": non_frontend,
            "prevention": ai_result.get("prevention", ""),
            "explanation": ai_result.get("explanation", ""),
            "patch_text": raw_patch,
            "patch_blocks": [
                {
                    "file_path": b.file_path,
                    "search": b.search,
                    "replace": b.replace,
                    "match_mode": b.match_mode,
                    "match_start": b.match_start,
                }
                for b in blocks
            ],
            "patch_canonical": render_block_prompt(blocks),
            "parse_errors": parse_errors,
            "block_count": len(blocks),
            "ai_mode": getattr(self.ai, "mode", "unknown"),
            "ai_error": ai_result.get("error", ""),
        }

    # ------------------------------------------------------------- keywords
    def _model_hints(self, ai_result: Dict, known_tokens: List[str]) -> List[str]:
        """从模型「窗口不足」的回答里抽取路径提示。

        模型拒绝出补丁时常直接点名目标（如 /demo-workspace/schedule 创建弹窗、
        packages/.../task-schedule 之类的 mixin），这些就是二次定位的导航。"""
        text = " ".join(str(ai_result.get(k) or "")
                        for k in ("root_cause", "explanation", "prevention"))
        raw = re.findall(r"\b[\w-]+(?:/[\w-]+)+\b", text, re.A)
        raw_ext = re.findall(r"[\w./-]+\.(?:ts|tsx|js|jsx|vue)", text)
        ext_re = r"\.(?:ts|tsx|js|jsx|vue)$"
        # 裸文件名（repeat-form.vue，无斜杠）不能过 _clean_path_tokens
        # 的「必须含 /」检查——单独放行，交给 _resolve_file_hint 解析
        raw_files = [t for t in raw + raw_ext if "/" not in t
                     and re.search(ext_re, t, re.I)]
        raw = [t for t in raw if "/" in t]
        # 正文里的「标识符/标识符」（SingleObject/List）是模型在复述返回值
        # 类型枚举，不是仓库路径——放行会被 _resolve_dir_hint 的尾缀匹配
        # 误解析到无关目录（docs/ai-coding/list/），白烧一个目录预算。
        # 仓库名几乎都是 kebab-case/小写段，全 CamelCase 段的"路径"必是伪路径。
        raw = [t for t in raw
               if not all(re.fullmatch(r"[A-Z][A-Za-z0-9]*", seg)
                          for seg in t.split("/") if seg)]
        # ⭐⭐ **带扩展名的完整文件路径必须排在最前**，因为下面 `out` 有 [:8] 截断，
        # 而这是最强的一档信号：调用方按扩展名把它挑出来走 `_resolve_file_hint`
        # **强制开窗**（不参与得分排序，真改动点排到窗口外也照样进）。
        # 旧写法把 `raw`（正则 1：**不带扩展名**，如 `…/composer/mobile/index`）
        # 整体串在 `raw_ext`（正则 2：带扩展名）之前，于是只要不带扩展名的候选
        # 攒够 8 条，带扩展名的完整路径就会被 [:8] **一条不剩地截掉**。
        # 工单 215890（2026-10-16）的实测后果：模型在 explanation 里把真凶写全了
        # ——`cloudpivot-ai/chat/chat-kit/components/composer/mobile/index.vue`
        # （真实落点 packages/…/composer/mobile/index.vue，718 行）——抽出来的
        # 却是「点名文件 -」，一个文件提示都没有，于是窗口里只有一堆
        # `lui/**/schedule/*.vue`。修复 agent 只能靠 grep 重新找、读到 280 行
        # 时轮次耗尽、认输转人工（记录见 proposals/L4Zo7p9zlZYhlDQY-*155758.json）。
        file_toks = _clean_path_tokens([t for t in raw_ext if "/" in t])
        # 同一路径的「去扩展名孪生」（…/mobile/index）会与文件提示抢预算、
        # 且指向同一处，直接让位给别的目录线索。
        stems = {t.lower().rsplit(".", 1)[0] for t in file_toks if "." in t}
        dir_toks = [t for t in _clean_path_tokens(
            [t for t in raw if not re.search(ext_re, t, re.I)])
            if t.lower() not in stems]
        routes = _route_to_dir_tokens(text)
        # 模型常直接点名页面路由（admin/#/demo-skill-log），`#` 会把路径正则切断
        # ——必须走路由反解，否则二次定位拿不到目录提示
        known = {t.lower() for t in known_tokens}
        out: List[str] = []
        for tok in file_toks + _dedupe(raw_files) + dir_toks + routes:
            if tok.lower() in known:
                continue
            if tok not in out:
                out.append(tok)
        # 放宽到 8：模型回答里常混有 time/date、repeatFromPlan/xxx 这类
        # 顺带提及，截太紧会把真正点名的文件路径/路由挤掉
        return out[:8]

    @staticmethod
    def _biz_aliases(text: str) -> List[str]:
        """把工单里的中文业务术语映射成代码命名（见 _BIZ_ALIASES）。"""
        low = (text or "").lower()
        out: List[str] = []
        for zh_terms, aliases in _BIZ_ALIASES:
            if any(t.lower() in low for t in zh_terms):
                out.extend(aliases)
        return out

    def _extract_keywords(self, text: str) -> Tuple[List[str], List[str]]:
        """(keywords for git grep, path_tokens for ranking boost)."""
        # ── 堆栈路径：最高精度信号，单独抽（需要「路径:行号」结构）──
        stack_files = extract_stack_paths(text)
        # 截图/附件图注（d1-time-list.png）会污染语料，先摘掉
        text = _IMG_NAME_RE.sub(" ", text)
        # 被测应用的完整 URL（https://host/app/route）是环境信息，不是代码路径。
        # 其路径段（工单 214646 的 …/application-list/…）会给同名代码目录的
        # 一堆无关文件投 tier-0 / 加段分，把真正的修改点（import-input.vue，
        # 关键词分 8）整体挤出读取窗口。只删 http(s) 完整链接——裸路由
        # （admin/#/demo-skill-log）不是 URL，保留走 _route_to_dir_tokens。
        # ⚠ 必须先做路由反解再剥 URL：hash 路由常以完整 URL 形态出现
        # （…/admin/#/ai-skill-runtime-log），先剥会把路由一起剥掉
        # （check_locate_regression2 的路由用例就是这么红的）。
        route_tokens = _route_to_dir_tokens(text)
        text = re.sub(r"https?://[^\s<>\"')\]]+", " ", text)
        # 工单模板里的「账号/密码」「邮箱」形态串（user/Acme@123456、
        # someone@example.com）：@ 连接的两段及拆词全部按噪音处理。
        # 这是结构性规则，不依赖任何具体账号名——任何团队的工单模板都适用。
        runtime_noise: set = set()
        for m in re.finditer(r"\b[\w.-]+(?:/[\w.-]+)*@[\w.-]+", text, re.A):
            for part in m.group(0).split("@"):
                runtime_noise.update(
                    p.lower() for p in re.split(r"[/.\-]", part) if len(p) >= 2
                )
        paths = re.findall(r"[\w./-]+\.(?:ts|tsx|js|jsx|vue|less|scss|css)", text)
        # 已收录的堆栈文件从普通 paths 里去掉，避免重复占位
        paths = [p for p in paths if p.lstrip("./") not in stack_files]
        paths = [p for p in paths if not _is_noise_path(p)]
        # 描述里出现的路径提示（如 pages/schedule/edit）——最强的文件定位信号。
        # re.A（ASCII）必须加：Unicode 模式下 \w 会把「观察日期/时间控件的可编辑性」
        # 这类中文短语也当成路径 token，6 个名额被垃圾占满后目录判定全盘失准。
        raw_tokens = re.findall(r"\b[\w-]+(?:/[\w-]+)+\b", text, re.A)
        # 路由反解已在上方 URL 剥除前完成（route_tokens 直通，不过 _clean_path_tokens）
        # ⚠⚠ route_tokens 绝不能再过 _clean_path_tokens：它们不含斜杠，
        # 会被「必须含 /」检查全部丢弃（2026-09-23 事故：admin/#/demo-skill-log
        # 工单的目录提示全灭，定位漂移到 schedule）。路由候选单独直通。
        path_tokens = (_clean_path_tokens(
            [p for p in raw_tokens
             if not p.endswith((".png", ".jpg", ".gif"))
             and not _is_noise_path(p)])
            + route_tokens)[:8]
        members = re.findall(r"([A-Za-z_$][\w$]*)\s*\.\s*([A-Za-z_$][\w$]+)", text)
        symbols = re.findall(r"[A-Za-z_$][A-Za-z0-9_$]{3,}", text)
        # 中文词：UI 字符串/注释大多是中文，"重复周期"这类词 grep 命中率极高。
        # 连续长句要滑窗切词（"重复周期应该必填"整句 grep 会命中 0）。
        zh_raw = re.findall(r"[\u4e00-\u9fff]{2,}", text)
        zh_words: List[str] = []
        for chunk in zh_raw:
            if chunk not in _ZH_STOPWORDS and 2 <= len(chunk) <= 8:
                zh_words.append(chunk)
            if len(chunk) > 3:
                for i in range(len(chunk) - 1):
                    gram = chunk[i:i + 2]
                    if gram not in _ZH_STOPWORDS:
                        zh_words.append(gram)
        seen_zh = set()
        zh_words = [w for w in zh_words if not (w in seen_zh or seen_zh.add(w))]
        line_refs = re.findall(r"line\s*:?\s*(\d{1,5})", text, re.I)
        errors = re.findall(
            r"(?:TypeError|ReferenceError|Cannot read|is not a function|undefined|null)[^\n。]{0,60}",
            text,
        )
        member_kws = [f"{a}.{b}" for a, b in members] + [b for _, b in members]

        # 代码标识符（驼峰/下划线）与引号字面量 = 高精度关键词类。
        # 它们多从堆栈/调用链/报错文案抄写而来，命中哪个文件哪个文件就是修改点。
        # 必须排在最前，否则泛词（Agent/JSON/warn/task）会挤占 grep 窗口——
        # 本案里 getFinalContent/hasChoiceCard 全被挤出，定位直接落空。
        idents: List[str] = []
        quoted: List[str] = []
        for tok in symbols:
            if len(tok) >= 6 and (_CAMEL_RE.search(tok) or _SNAKE_RE.search(tok)):
                idents.append(tok)
        # 业务词映射：中文业务术语 → 代码命名。命中才加，没命中零成本。
        for alias in self._biz_aliases(text):
            if alias not in idents:
                idents.append(alias)
        for m in _QUOTED_RE.findall(text):
            lit = next(g for g in m if g)
            if any(c in lit for c in "{}"):
                continue  # JSON 残段（如 :{..., ）是纯噪音，还占 hard 名额
            if "→" in lit or lit.count(" ") >= 2:
                continue  # 导航面包屑/模板栏目（AI平台 → AI技能）grep 必然 0 命中
            if not lit.isascii() and len(lit) > 12:
                continue  # 中文长句字面量 grep 必然 0 命中（zh bigram 已覆盖）
            if lit not in quoted:
                quoted.append(lit)
        # 只有 ASCII 字面量才算高精度（报错文案/日志串）；中文引号内容多为
        # 运行时 UI 字符串（如「收到，到点该喝水啦」），grep 只会命中 locale
        # 文件，×8 加权反而把真正的修改点挤出读取名额——只作普通关键词。
        self._ident_kws = set(idents) | {q for q in quoted if q.isascii()}

        # path_tokens 拆段也能当 grep 词（demo-workspace、schedule）
        segments: List[str] = []
        for tok in path_tokens:
            segments.extend(s for s in tok.split("/") if len(s) >= 4 and "-" not in s[:1])

        kws: List[str] = []
        seen = set()
        # 高信号 token 顺序：文件路径 → 代码标识符 → 路径提示 → 引号字面量 →
        # 报错串 → 成员访问 → 路径段 → 其余符号 → 中文二字词。
        # 标识符/字面量必须排在泛词符号（Agent/JSON/Console…）之前；
        # 泛词符号放最后，只做兜底填充。
        # 每个分量必须先去重再截断：曾因 idents 里 timePlan×4、quoted 里 JSON
        # 残段重复，前 22 槽被吃满，path_tokens/segments 从未进入关键词表。
        # path_tokens 必须排在 quoted 之前：日期值/长句字面量 grep 几乎必然
        # 0 命中，不该压过「最强文件定位信号」。
        hard = (_dedupe(paths) + _dedupe(idents) + _dedupe(path_tokens)
                + _dedupe(quoted) + _dedupe(errors) + _dedupe(member_kws)
                + _dedupe(segments) + _dedupe(symbols))[:22]
        # ── 中文高精度串（引号里的 UI 文案）─────────────
        # `_scan_repo` 只 grep 前 20 个关键词，所以"进不了前 20"等于不存在。
        # 事故：工单 100001 里 `触发时间` 仅命中 13 个文件、其中 4 个正是
        # runtime-log 的渲染组件（精度极高），但中文二字词 bigram 全排在
        # 它前面（`比实`/`际时`/`间早` = 纯噪音，命中 0），把第 16-21 槽吃光，
        # 真正有用的 UI 串从未参与 grep —— 定位因此整体失准。
        # 修正：中文大串（4-8 字，非 bigram）排在 bigram 之前。
        zh_long = [w for w in zh_words if len(w) >= 4]
        zh_short = [w for w in zh_words if len(w) < 4]
        ordered = hard + zh_long[:6] + zh_short[:12]
        for kw in ordered:
            kw = (kw or "").strip()
            if len(kw) < 2 or len(kw) > 80 or kw in seen:
                continue
            if kw in {"true", "false", "null", "undefined", "http", "https", "line"}:
                continue
            # 符号通道漏进来的工单样板噪音（测试账号/分支名）：admin、develop、
            # demo… 进 grep 要么 0 命中要么污染候选池，白占关键词槽位；
            # runtime_noise 是按 @ 形态从本条工单动态收集的账号/域名拆词
            if kw.lower() in _NOISE_TOKENS or kw.lower() in runtime_noise:
                continue
            # URL/Trace 残留的 16+ 位十六进制串（e7bb17bc1747a7…）不可能命中代码
            if len(kw) >= 16 and re.fullmatch(r"[0-9a-f]+", kw.lower()):
                continue
            seen.add(kw)
            kws.append(kw)
        self._line_refs = [int(n) for n in line_refs]
        return kws[:30], path_tokens

    # ------------------------------------------------------------ scanning
    def _drop_high_freq_keywords(self, keywords: List[str],
                                 ratio: float = 0.04, floor: int = 25) -> Tuple[List[str], List[str]]:
        """按「命中文件数 / 仓库文件总数」剔除超高频关键词。

        事故（2026-09-23，工单 100001）：`develop`（工单【测试分支】栏的值）
        命中 91 个文件、`skill` 命中 323 个、`admin` 命中 882 个、`runtime`
        命中 710 个——这些词把大量与缺陷无关的文件抬进候选池，而真正区分度
        极高的 `startTime` 反而因为「命中文件太多」被排序压下去，最终读取
        名额全给了定时任务/locale 代码，AI 只能拒出补丁。

        闸门规则：命中文件数 > max(floor, ratio × 仓库文件数) → 出局。
        带 floor 是为了小仓库不被误伤（几十个文件的小项目里 4% 只是 2 个文件）。
        高精度标识符（_ident_kws）豁免——startTime 这类词即使命中上百个文件，
        仍然是缺陷点名要求定位的字段，不能因为「常见」就丢掉。
        """
        if not keywords:
            return keywords, []
        total = self._repo_file_count()
        if total <= 0:
            return keywords, []
        budget = max(floor, int(total * ratio))
        ident_kws = getattr(self, "_ident_kws", set()) or set()
        # ⭐ 一次 grep 拿到所有关键词的命中文件数：逐词调用在大仓上是
        # 「一个词一遍全树扫描」，20 个词就把 grep 预算烧光，还会静默丢词。
        hits, dropped_kws = self._grep_hits(keywords)
        if dropped_kws:
            self._grep_dropped = list(getattr(self, "_grep_dropped", []) or []) + dropped_kws
        kept: List[str] = []
        dropped: List[str] = []
        for kw in keywords:
            if kw in ident_kws or "/" in kw:
                kept.append(kw)
                continue
            # 搜不到（超时/失败）时**不拦截**：宁可多留一个泛词，也不能因为
            # 一次 grep 失败就把真凶需要的关键词丢掉。
            if len(hits.get(kw) or ()) > budget:
                dropped.append(kw)
                continue
            kept.append(kw)
        return kept, dropped

    def _grep_hits(self, keywords: List[str], pathspec: Optional[List[str]] = None,
                   timeout: int = 120) -> Tuple[Dict[str, set], List[str]]:
        """一次 `git grep` 拿到「每个关键词命中了哪些文件」。

        ⭐ 为什么必须批量（2026-10-16 实测，含一次归因纠正）：目标仓单次全树 grep
        就要 8~13s（D 盘裸读 3.4MB/s，开销在逐文件 open/read），逐词调用 = 一个词一遍
        全树；20 个关键词 ≈160s，且 `schedule` / `超时时间` 这类词会撞上单次超时被
        **静默**丢弃 —— 命中分没了，真凶目录就进不了读取窗口（locate_miss 的主因之一）。
        改成「一个 `-e` 一个关键词、一次扫完」后实测 ≈160s → ≈7s，且**一个词都不会丢**。
        （同日 A/B 实测：排除 `**/public/**` 对耗时**没有任何影响**，所以别再把
        vendor 的 monaco 当原因 —— 详见 `_GREP_EXCLUDES` 上面的账。）

        用 `-o` 只输出命中片段（而不是整行）返查是哪个关键词命中的；模式按长度
        降序传入，避免「read」抢在「readOnly」前面把长词的命中吃掉。

        返回 (关键词 → 命中文件集合, 被丢掉的关键词)。"""
        kws = _dedupe([k for k in (keywords or [])
                       if k and len(k) >= 2 and not k.startswith("-")])
        if not kws:
            return {}, []
        cmd = ["git", "grep", "-o", "-nI", "-i", "-F", "--untracked"]
        for kw in sorted(kws, key=len, reverse=True):
            cmd += ["-e", kw]
        cmd += ["--", *(pathspec or ["."]), *_GREP_EXCLUDES]
        try:
            result = subprocess.run(
                cmd, cwd=str(self.repo_path), capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=timeout)
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            return {}, list(kws)
        if result.returncode not in (0, 1):
            return {}, list(kws)
        by_lower = {k.lower(): k for k in kws}
        got: Dict[str, set] = {k: set() for k in kws}
        for line in (result.stdout or "").splitlines():
            rel, _sep, rest = line.partition(":")
            _ln, _sep2, matched = rest.partition(":")
            if not matched:
                continue
            key = by_lower.get(matched.strip().lower())
            if key is None:
                continue
            got[key].add(rel.replace("\\", "/"))
        return got, []

    def _grep_file_count(self, kw: str) -> int:
        """git grep -l 的文件数（失败返回 0 → 不拦截，见 `_grep_hits`）。"""
        hits, _dropped = self._grep_hits([kw])
        return len(hits.get(kw) or ())

    def _repo_file_count(self) -> int:
        """仓库受版本管理的文件总数（git ls-files），带缓存。"""
        if getattr(self, "_repo_total", None):
            return self._repo_total
        try:
            result = subprocess.run(
                ["git", "ls-files"], cwd=str(self.repo_path),
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=30)
            self._repo_total = len([ln for ln in (result.stdout or "").splitlines()
                                    if ln.strip()])
        except (subprocess.TimeoutExpired, FileNotFoundError):
            self._repo_total = 0
        return self._repo_total or 0

    def _ls_files(self) -> List[str]:
        """git ls-files 缓存（供裸文件名提示解析）。失败返回空列表。"""
        cached = getattr(self, "_ls_files_cache", None)
        if cached is not None:
            return cached
        try:
            result = subprocess.run(
                # --exclude-standard 必须加：否则 --others 会把 gitignore 掉的
                # node_modules/dist 旧拷贝也捞进来，裸文件名解析到过期副本
                ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                cwd=str(self.repo_path), capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=30)
            self._ls_files_cache = [ln.strip().replace("\\", "/")
                                    for ln in (result.stdout or "").splitlines()
                                    if ln.strip()]
        except (subprocess.TimeoutExpired, FileNotFoundError):
            self._ls_files_cache = []
        return self._ls_files_cache

    def _resolve_file_hint(self, hint: str) -> str:
        """把模型点名的文件提示解析成仓库内真实相对路径。

        模型常只给裸文件名（repeat-form.vue）或带 ./ 前缀的路径；
        先按原样认，再按「路径以 /{hint} 结尾」在 ls-files 里匹配——
        解析失败等于二次定位白做（强制开窗窗口根本打不开）。
        ⭐ 尾部也匹配不上时退到 `_resolve_stale_file`：上游把目录挪了一层
        （`packages/x/lui/…` → `packages/x/runtime/lui/…`）之后，模型点名的
        整条旧路径 is_file() 为假、尾缀也不再相等，只能靠「文件名 + 祖先目录
        重叠」找回真身。"""
        hint = (hint or "").lstrip("./").replace("\\", "/")
        if not hint:
            return ""
        if (self.repo_path / hint).is_file():
            return hint
        # 尾缀命中的可能不止一个（同一页面的桌面端/移动端两份实现）：必须按
        # 「像不想 hint」排序裁决，**不能拿 ls-files 的字母序碰运气**——
        # `runtime/lui/mobile/…` 恰好排在 `runtime/lui/pages/…` 前面，于是
        # 任何桌面缺陷都会被解析到移动端那份同名文件上。
        exact = [f for f in self._ls_files() if f.lower().endswith("/" + hint.lower())]
        if exact:
            return self._rank_like(hint, exact)[0]
        # 尾缀也不相等（上游把模块挪进了 runtime/ 之类）：退到「文件名 + 祖先
        # 目录重叠」找回真身。**头名必须在「祖先重叠 / 端侧」上严格胜出**
        # 才敢用：平手的两份同名实现（桌面端/移动端）宁可不猜——挑错同名实现
        # 比报「找不到」更坏，模型会照着无关实现写补丁。
        ranked = self._rank_like(hint, self._resolve_stale_file(hint, limit=3))
        if not ranked:
            return ""
        if len(ranked) == 1:
            return ranked[0]
        top_key = self._rank_key(hint, ranked[0], str(getattr(self, "_side_hint", "") or ""))
        second_key = self._rank_key(hint, ranked[1], str(getattr(self, "_side_hint", "") or ""))
        return ranked[0] if top_key[:3] < second_key[:3] else ""

    @staticmethod
    def _rank_key(rel: str, cand: str, side: str = "") -> tuple:
        """「像不想 rel」的排序键（越小越像）。见 `_rank_like`。"""
        parts = [p for p in (rel or "").lstrip("./").replace("\\", "/").strip("/").split("/") if p]
        muts = [p.lower() for p in parts[:-1]]
        low = (cand or "").lower()
        segs = low.split("/")[:-1]
        overlap = sum(1 for m in muts if m in segs)
        hint_side = _side_of_path(rel)
        cand_side = _side_of_path(low)
        # 工单的端侧偏好排在前（它讲的是**缺陷在哪一端**）
        t_pref = 0 if (side and cand_side == side) else 1
        # 旧路径自己的端侧标记排在其后（上游挪目录不会换端）：工单端侧为空时
        # （桌面端实现往往**没有任何**标记）就靠它把「不带 mobile 段的旧路径」
        # 钉到「不带 mobile 段的真身」上，而不是撞到移动端那份同名实现。
        if hint_side:
            h_pref = 0 if cand_side == hint_side else 1
        else:
            h_pref = 0 if not cand_side else 1
        return (-overlap, t_pref, h_pref, len(cand or ""), cand or "")

    def _rank_like(self, rel: str, cands: List[str]) -> List[str]:
        """按「像不想 rel」给候选真实路径排序。

        判据（与 chat 侧 `RepoReader.suggest_paths` 同一套）：祖先目录名重叠数
        → 工单端侧是否一致 → 旧路径自己的端侧标记 → 路径更短者更近 → 字典序。"""
        side = str(getattr(self, "_side_hint", "") or "")
        return sorted(set(cands), key=lambda f: self._rank_key(rel, f, side))

    def _resolve_precedent(self, raw: List[str]) -> List[str]:
        """先把历史先例路径映射成仓库里的真实路径。

        ⭐ 先例是按提案落盘**当时**的仓库结构记下来的；上游随后把模块挪了一层
        （`…/lui/…` → `…/runtime/lui/…`）之后，`f in precedent` 永远为假 ——
        这套「最可信的修改点信号」（+30 分、并能进读取窗口）会**静默失效**：
        日志里先例文件数照样非零，却一笔加分都没生效。

        ⚠ 只做「明确的」映射：`_resolve_file_hint` 在两端同名实现上平手时返回
        空串，宁可少一个先例，也不能把先例指到另一端的同名文件上去。"""
        out: List[str] = []
        for fp in raw or []:
            fp = str(fp or "").replace("\\", "/")
            if not fp:
                continue
            real = fp if (self.repo_path / fp).is_file() else self._resolve_file_hint(fp)
            # 解析不出来就保留原样（不影响其它候选，只是这一条约不到分）
            for cand in ([real] if real else [fp]):
                if cand not in out:
                    out.append(cand)
        return out

    def _resolve_stale_file(self, rel: str, limit: int = 3) -> List[str]:
        """路径不存在时，按「文件名 + 祖先目录重叠」在仓库里找回真实路径。

        ⭐ 工单、历史先例卡片、模型回复里的路径都会过时：上游把模块挪进
        `runtime/` 之后，旧路径整条不再存在（`is_file()` 为假），尾缀精确
        匹配也救不了（真实路径尾部多出一层 `runtime`）。旧行为只回一句
        「文件不存在」，模型于是拿着一个死路径反复试、耗尽轮次认输
        （215890 烧掉 4 轮就是这么来的）。

        返回按「像原路径」排序的候选（排序规则见 `_rank_like`）。
        """
        rel = (rel or "").lstrip("./").replace("\\", "/").strip("/")
        parts = [p for p in rel.split("/") if p]
        if not parts:
            return []
        files = self._ls_files()
        if not files:
            return []
        want = parts[-1].lower()
        cands = [f for f in files if f.rsplit("/", 1)[-1].lower() == want]
        if not cands:
            # 裸名也匹配不上时（少写了 .vue 之类）退到「词干包含」
            stem = want.rsplit(".", 1)[0]
            if len(stem) < 4:
                return []
            cands = [f for f in files if stem in f.rsplit("/", 1)[-1].lower()]
        if not cands:
            return []
        return self._rank_like(rel, cands)[:limit]

    def _resolve_dir_hint(self, hint: str) -> str:
        """把模型点名的目录提示解析成仓库内真实目录（以 / 结尾）。

        模型常把父目录写错（…/pc/modal/model-table-import，实际是
        …/pc/components/model-table-import），整条路径 is_dir() 会失败。
        按「最长尾缀匹配」退化：从完整路径到末段逐级尝试在 ls-files 里找
        /{suffix}/ 形态的目录段，第一个（最具体的）命中即返回。"""
        hint = (hint or "").lstrip("./").replace("\\", "/").strip("/")
        if not hint:
            return ""
        if (self.repo_path / hint).is_dir():
            return hint + "/"
        segs = [s for s in hint.lower().split("/") if s]
        suffixes = ["/".join(segs[i:]) for i in range(len(segs))
                    if len(segs[i]) >= 4]
        files = self._ls_files()
        for suf in suffixes:
            tail = "/" + suf + "/"
            for f in files:
                idx = f.lower().find(tail)
                if idx >= 0:
                    return f[:idx + len(tail)]
        return ""

    @staticmethod
    def _sibling_dirs(rel: str, up: int = 2) -> List[str]:
        """点名文件的「同目录 → 上一级目录 → …」候选（邻居扩散开窗用）。

        215890 第 4 趟实测：模型摸到 `composer/mobile/index.vue` 后结论是
        「三处全是转发逻辑，缺陷取决于三份**未被提供**的文件」，而那三份就在它的
        同目录与上一级目录里（`composer-mobile-toolbar.vue` / `composer.mixin.ts`）。
        上一级也要给：同一个功能模块常拆成 `mobile/` + 上一级的 `xxx.mixin.ts`。
        只返回既有的祖先目录（不含文件名），空串/裸文件名返回空列表。
        """
        parts = [p for p in str(rel or "").split("/") if p]
        out: List[str] = []
        for cut in range(1, max(1, int(up)) + 1):
            if len(parts) > cut:
                d = "/".join(parts[:-cut])
                if d and d not in out:
                    out.append(d)
        return out

    def _dir_entry_children(self, dir_rel: str, keywords: List[str],
                            limit: int = 3) -> List[str]:
        """目录提示的「直接子组件」强制开窗候选（按关键词命中分排序）。

        模型点名目录时，真正承载流程/校验逻辑的往往是该目录的主组件
        （import.vue / import-input.vue / index.vue），而关键词全仓排序常
        让目录里恰好含高频词的报告/预览组件占掉读取名额，主组件反而进不了
        窗口——工单 214646（导入 ADD_UPDATE 不拦截）就是此案：改动点
        import-input.vue 两次定位都被挤出，模型只能按护栏拒出补丁。"""
        if not dir_rel:
            return []
        exts = (".vue", ".ts", ".tsx", ".js", ".jsx")
        children = [f for f in self._ls_files()
                    if f.startswith(dir_rel)
                    and "/" not in f[len(dir_rel):]
                    and f.lower().endswith(exts)
                    and not _THIRD_PARTY_RE.search(f)
                    and not _LOCALE_RE.search(f)
                    and not _DOC_RE.search(f)]
        if not children:
            return []
        # 目录内关键词命中分：一次 grep 限定在该目录内（同样排除 vendor 产物）
        base = dir_rel.rstrip("/")
        scores: Dict[str, float] = {f: 0.0 for f in children}
        ident_kws = getattr(self, "_ident_kws", set()) or set()
        kws = [k for k in keywords[:20] if len(k) >= 2][:12]
        by_kw, _dropped = self._grep_hits(kws, pathspec=[base], timeout=60)
        for kw, files_hit in by_kw.items():
            weight = 8.0 if kw in ident_kws else 1.0
            for rel in files_hit:
                if rel in scores:
                    scores[rel] += weight
        base_name = base.rsplit("/", 1)[-1]

        def _rank(f: str) -> tuple:
            name = f[len(dir_rel):].lower()
            entry = (name in ("index.vue", "index.ts", "main.vue", "main.ts")
                     or name == f"{base_name}.vue")
            return (-scores.get(f, 0.0), 0 if entry else 1, name)

        children.sort(key=_rank)
        return children[:limit]

    def _scan_repo(self, keywords: List[str], path_tokens: List[str] = None) -> List[str]:
        path_tokens = path_tokens or []
        # kebab 复合段（路由反解产物，无斜杠）也要拆出子词：runtime-log 的
        # runtime 子词才能通过 _seg_hit 的词边界匹配命中 runtime-log/ 目录
        segments = _dedupe(
            [s for tok in path_tokens for s in tok.split("/") if len(s) >= 4]
            + [w for tok in path_tokens for s in tok.split("/")
               for w in re.split(r"[-_]", s) if len(w) >= 4])
        ident_kws = getattr(self, "_ident_kws", set()) or set()
        by_kw, dropped_kws = self._grep_hits(keywords[:20])
        if dropped_kws:
            self._grep_dropped = list(getattr(self, "_grep_dropped", []) or []) + dropped_kws
        hits: Dict[str, float] = {}
        for kw, files_hit in by_kw.items():
            if not files_hit:
                continue
            # 计「该关键词命中了哪些文件」（去重），不按命中行数累加：
            # 否则一个含 200 行 task/warn 的大文件会碾压只命中 1 次
            # getFinalContent 的真正修改点。
            # 标识符/字面量是高精度信号：命中一次就强于多个泛词命中。
            # 且精度随命中面收窄而放大：只命中个位数文件的标识符（工单 214646
            # 的 ADD_UPDATE 全仓仅 7 个文件，其中就含真正改动点 import-input.vue）
            # 几乎是改动点坐标，×3 加权；命中上百文件的标识符退回基础权重——
            # 否则 8 分会被路径段加分的泛文件（+12）挤出读取窗口。
            if kw in ident_kws:
                weight = 8.0 * min(3.0, max(1.0, 24.0 / max(1, len(files_hit))))
            else:
                weight = 1.0
            for rel in files_hit:
                hits[rel] = hits.get(rel, 0.0) + weight
        # 排除第三方/构建产物——它们体积巨大且永远不是修复目标
        hits = {f: n for f, n in hits.items() if not _THIRD_PARTY_RE.search(f)}

        # 路径提示指名的目录：描述里写了 pages/schedule/edit，
        # 那么该目录下的文件必须优先于任何"碰巧命中更多关键词"的宽泛文件。
        # 英文单词按词边界匹配，避免 "ai" 命中 "main"/"detail" 这类假阳性。
        # ⚠ 必须排除 _GENERIC_SEGMENTS 与工单模板噪音：`acme`（来自测试账号
        # demo/Acme@123456）含高频短词，一旦进 strong_dirs
        # 就会让几乎全仓库的文件白拿目录加权，tier-0 彻底失效。
        strong_dirs = [s for s in segments
                       if s.lower() not in _GENERIC_SEGMENTS
                       and not _is_noise_segment(s)]
        # 段投票制：出现在多个 path_token 里的段 = 描述反复指名的目录。
        # 旧逻辑取 segments[-1]（最后一个 token 的末段），一个 URL 残段
        # （…/ai/schedule/create → create）就能让真正的目标目录
        # （schedule 被提及 3 次）失去 tier-0 资格——本案定位全错的元凶之一。
        seg_votes: Dict[str, int] = {}
        for tok in path_tokens:
            for s in tok.split("/"):
                # kebab 段拆子词计票：demo-skill-log 的 runtime/skill
                # 各得一票，投票才能聚到「描述反复指名」的模块目录上
                for part in re.split(r"[-_]", s):
                    sl = part.lower()
                    if (len(part) >= 4 and sl not in _GENERIC_SEGMENTS
                            and not _is_noise_segment(part)):
                        seg_votes[sl] = seg_votes.get(sl, 0) + 1
        target_dirs = self._target_dirs(path_tokens, seg_votes)

        def _in_target_dir(f: str) -> bool:
            low = f.lower()
            return any(d in low for d in target_dirs)

        # 先例路径可能是「落盘当时」的旧形态（上游挪过目录就整条失效）——
        # 在这里再兜一次，免得任何绕过 analyze() 的调用方（回放脚本、用例）
        # 拿到一份一分都不生效的先例。幂等，重复解析无副作用。
        precedent = set(self._resolve_precedent(
            list(getattr(self, "_precedent_files", []) or [])))
        prec_dirs = {p.rsplit("/", 1)[0] for p in precedent if "/" in p}

        def _boost(f: str) -> int:
            low = f.lower()
            basename = low.rsplit("/", 1)[-1]
            score = sum(12 for tok in path_tokens if tok.lower() in low)
            # 段命中按票数加权：schedule 被描述提及 3 次时一次命中值 18 分，
            # 而 URL 里顺手带出的 runtime（1 票）只值 6 分
            score += sum(6 * seg_votes.get(seg.lower(), 1)
                         for seg in strong_dirs if _seg_hit(low, seg))
            # 历史先例：人工采纳过的文件 +30，同目录 +12。
            # 只对已有关键词命中的文件生效——不相关模块的先例不会凭空入选
            if f in precedent:
                score += 30
            elif f.rsplit("/", 1)[0] in prec_dirs:
                score += 12
            # "必填/校验"类缺陷真正的改动点在表单/编辑器组件。
            # ⚠ 只在 wants_validation 语境下生效，且按分隔符分段精确匹配：
            # 裸子串曾让 "plat-form"/vue."config" 白拿 +5，压过真正的修改点
            if wants_validation and _hint_hit(basename):
                score += 5
            # 端侧偏好：同一页面的移动端/桌面端两份实现里，选工单说的那一份。
            # 只加 8 分（约等于一个路径段命中），拿不准的工单压根不会有信号，
            # 所以它只在「两份同名实现」这种真正需要裁决的场合起作用。
            if side:
                f_side = _side_of_path(low)
                if f_side == side:
                    score += 8
                elif f_side:
                    score -= 4
            # 纯容器/入口文件通常是路由壳子，几乎不承载校验逻辑
            if basename in _CONTAINER_FILES:
                score -= 2
            return score

        # 缺陷文本里出现"必填/校验/required"时，提升承载校验文件的优先级。
        # 判定词由 analyze() 从原始标题+描述提取后透传，避免这里重复解析。
        wants_validation = bool(getattr(self, "_wants_validation", False))
        side = str(getattr(self, "_side_hint", "") or "")

        def _val_rank(f: str) -> int:
            if not wants_validation:
                return 0
            return 0 if _hint_hit(f.lower().rsplit("/", 1)[-1]) else 1

        def _dead_end(f: str) -> int:
            """非逻辑文件（翻译文案包 / 文档）一律排在逻辑代码之后。

            ⚠ 不能直接删掉候选：万一工单就是改文案，文件仍须可被读取。
            但它绝不能占用有限的读取名额——工单 100001 里 4 个名额被
            `locale/admin/system.*.ts` 占了 2 个，真正的渲染组件一个没进，
            模型只能给出「嫌疑文件中没有运行日志代码」的结论并拒出补丁。"""
            return 1 if (_LOCALE_RE.search(f) or _DOC_RE.search(f)) else 0

        # 优先级依次为：逻辑代码（非文案/文档） → 路径提示目录/历史先例 →
        # 综合得分 → 校验语境（仅平局裁决） → 路径浅/名短。
        # ⚠ _val_rank 绝不能放在得分之前：曾作为第二排序位让全仓库所有
        # form-* 文件在"必填/校验"语境下碾压任何非 form 文件——本案
        # schedule/api.ts 拿到 4 个标识符 ×8 命中仍被几百个表单文件埋掉。
        ranked = sorted(
            hits,
            key=lambda f: (_dead_end(f),
                           0 if (_in_target_dir(f) or f in precedent) else 1,
                           -(hits[f] + _boost(f)), _val_rank(f),
                           f.count("/"), len(f)),
        )
        # 候选池取 12（max_files*3）：tier-0 生效时目标目录内命中文件很多，
        # 池太小会让高分文件挤不进来
        top = ranked[: max(self.max_files * 3, 12)]
        named_set = {f for f in top
                     if any(_seg_hit(f.lower().rsplit("/", 1)[-1], w)
                            for w in strong_dirs)}
        if named_set and len(named_set) < len(top):
            # 目录内语义命名的文件提到最前。⚠ 必须稳定重排（named 全部保留）：
            # 旧写法 named[:2] + 非 named 会把 named[2:] 整段丢掉——tier-0
            # 修好后 top 里几乎全是目标目录文件，named 膨胀，本案
            # schedule-form.vue/repeat-form.vue 就这样被挤出了窗口
            top = ([f for f in top if f in named_set]
                   + [f for f in top if f not in named_set])
        return top[: self.max_files * 3]

    @staticmethod
    def _target_dirs(path_tokens: List[str], seg_votes: Dict[str, int]) -> List[str]:
        """由路径提示 token 推导 tier-0 目录（pages/{seg}/ 与 /{seg}/）。

        投票多者胜（被提及 ≥2 次的段 = 描述反复指名的目录，平票取最具体的
        最多 2 个）；全部只被提及一次时退回「末段 + 次末段」——URL 末段常是
        动作名（create），模块目录常在次末位（schedule），两个都纳入宁可
        稍微稀释也不丢真目标。

        ⚠ `_route_to_dir_tokens` 生成的 kebab 复合段（runtime-log）**整体**
        参与 tier-0 匹配，不做再拆分——真实目录名就是 `runtime-log/`，
        拆成 runtime/log 反而会让 `/log/` 这种超宽前缀命中一堆无关目录。"""
        if not seg_votes:
            return []
        ordered = sorted(seg_votes.items(), key=lambda kv: (-kv[1], -len(kv[0])))
        top_vote = ordered[0][1]
        if top_vote >= 2:
            chosen = [s for s, v in ordered if v == top_vote][:2]
        else:
            # 「末段+次末段」只从**含斜杠**的 token 取：路由反解的 kebab token
            # （demo-workspace）没有位置语义，混进来会把真模块目录（memory）
            # 挤出兜底——2026-09-23 记忆工单回归的元凶
            cands = [s.lower() for tok in path_tokens if "/" in tok
                     for s in tok.split("/")
                     if len(s) >= 4 and s.lower() not in _GENERIC_SEGMENTS
                     and not _is_noise_segment(s)]
            chosen = list(dict.fromkeys(cands[-1:] + cands[-2:-1]))[:2]
        dirs: List[str] = []
        for s in chosen:
            # kebab 复合段（含 '-' 且 ≥8 字符）= 路由反解出来的真实目录名。
            # 必须同时给「尾缀形态」：真实目录 runtime-log/ 里，runtime-log
            # 前面是 '-' 而非 '/'，纯 /{s}/ 边界永远匹配不到它。
            if "-" in s and len(s) >= 8:
                dirs += [f"/{s}/", f"-{s}/"]
            else:
                dirs += [f"pages/{s}/", f"/{s}/"]
                if len(s) >= 6:
                    # task-schedule/ 这类「前缀-模块」复合目录同样常见
                    dirs.append(f"-{s}/")
        # kebab 复合 token 若由选中段组成（如 runtime-log ⊇ runtime），
        # 整体也升为 tier-0 目录：真实目录常是路由段的超集（runtime-log）
        for tok in path_tokens:
            if "/" in tok:
                continue
            tl = tok.lower()
            if len(tl) < 8 or "-" not in tl:
                continue
            subs = [w for w in tl.split("-") if len(w) >= 4]
            if any(w in chosen for w in subs):
                for d in (f"/{tl}/", f"-{tl}/"):
                    if d not in dirs:
                        dirs.append(d)
        return dirs

    # ---------------------------------------------- 文案短语的内容级命中
    # 语言包/词条替换类缺陷（工单 215722「提示词设定文案 应该是角色设定」）的
    # 改动点在 i18n 资源文件里，**路径与工单关键词毫无关系**：本次 18 个嫌疑
    # 文件里一个语言包都没有，读取窗口 6 个名额全被 ai-agent-detail 路径下的
    # 组件占满，模型三轮都看不到 languages.aiPlatform.roleSetting 在哪。
    # 而界面上那几个字本身就是仓库里的字面量 —— 拿工单原文去全仓按原串搜，
    # 一搜即得且带行号，比任何路径打分都硬。
    _PHRASE_STOPWORDS = (
        "测试环境", "测试步骤", "预期结果", "实际结果", "前置条件", "测试分支",
        "测试账号", "功能验收", "问题描述", "复现步骤", "补充说明", "登录账号",
        "环境地址", "所属模块", "严重程度", "优先级", "负责人", "迭代",
    )
    _PHRASE_NOISE_SUBSTR = (
        "应该", "对应", "改成", "这个", "那个", "此处", "显示", "变成",
        "修改成", "而非", "不是", "需要", "要求", "希望",
    )

    def _extract_phrases(self, text: str, limit: int = 6) -> List[str]:
        """抽取工单里「界面上看得见的中文短语」。

        只取连续中文段（≥3 字），丢掉表单模板词（测试步骤/预期结果…）——
        那些词在仓库里命中一堆测试/文档文件，是纯噪音。
        """
        out: List[str] = []
        seen = set()
        # 下限 4 字：3 字中文（自定义 / 配置项 / 数据源）在业务仓库里到处都是，
        # 命中几百个文件，纯噪音（实测「自定义」灌进来一堆 docs/ 文档）。
        for seg in re.findall(r"[\u4e00-\u9fff]{4,10}", str(text or "")):
            if seg in seen:
                continue
            seen.add(seg)
            if any(w in seg for w in self._PHRASE_STOPWORDS):
                continue
            # 「应该改成角色设定」「原自主规划对应的文案」是解说句，不是界面上的
            # 字：搜它必空，却要白扫一遍大仓（每次 ~8s）。按虚词剔除。
            if any(w in seg for w in self._PHRASE_NOISE_SUBSTR):
                continue
            out.append(seg)
        # 长度接近 5 字的先搜：界面文案通常就这个长度（角色设定 / 提示词设定），
        # 而「长优先」会把解说长句排到前面，反而把真正的证据挤到最后才搜。
        out.sort(key=lambda s: (abs(len(s) - 5), s))
        return out[:limit]

    _CODE_GLOBS = ("*.ts", "*.vue", "*.js", "*.tsx", "*.jsx", "*.json")

    def _content_scan(self, phrases: List[str], max_files: int = 3,
                      max_hits: int = 10, noise_files: int = 8) -> Dict[str, Dict]:
        """按原文串搜代码文件，返回 {rel: {phrase, lines, samples}}。

        单次 `git grep -nIF -e ph1 -e ph2 …` 批量扫完所有短语（不再是逐短语各扫
        一遍大仓），再按文件聚合：
        - 注释行不参与命中（`// 智能工作台` 这种注释会把无关文件置顶）；
        - 泛词按“命中文件数 > noise_files”整条丢弃；
        - 选文件时优先覆盖多个短语的组件文件，locale/文档类文件后置——但仍可入选
          （i18n 文案缺陷的改动点本来就在语言包里）。
        """
        phrases = _dedupe([str(p) for p in (phrases or []) if str(p).strip()])
        self._noisy_phrases: List[str] = []
        if not phrases:
            return {}
        pathspecs = [":(glob)**/" + g for g in self._CODE_GLOBS]
        cmd = ["git", "-C", str(self.repo_path), "-c", "core.quotePath=false",
               "grep", "-nIF", "--untracked"]
        for ph in phrases:
            cmd += ["-e", ph]
        cmd += ["--", *pathspecs, *_GREP_EXCLUDES]
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=60)
        except Exception:
            return {}
        if r.returncode not in (0, 1):
            return {}

        ordered = sorted(phrases, key=len, reverse=True)
        per_phrase: Dict[str, Dict[str, Dict]] = {ph: {} for ph in phrases}
        for ln in r.stdout.decode("utf-8", "replace").splitlines():
            parts = ln.split(":", 2)
            if len(parts) < 3:
                continue
            rel = parts[0].replace("\\", "/")
            try:
                no = int(parts[1])
            except ValueError:
                continue
            text = parts[2]
            matched = next((ph for ph in ordered if ph in text), None)
            if not matched:
                continue
            stripped = text.strip()
            if stripped.startswith(("//", "/*", "* ", "<!--")):
                continue
            files = per_phrase.setdefault(matched, {})
            item = files.setdefault(
                rel, {"phrase": matched, "kind": "phrase",
                      "lines": [], "samples": [], "phrases": set()})
            item["phrases"].add(matched)
            if no not in item["lines"] and len(item["lines"]) < max_hits:
                item["lines"].append(no)
                item["samples"].append(stripped[:160])

        # 泛词闸门 + 按文件聚合（一个文件可命中多个短语）
        merged: Dict[str, Dict] = {}
        first_seen: Dict[str, int] = {}
        for idx, ph in enumerate(phrases):
            files = per_phrase.get(ph) or {}
            if len(files) > noise_files:
                self._noisy_phrases.append(ph)
                continue
            for rel, info in files.items():
                first_seen.setdefault(rel, idx)
                cur = merged.get(rel)
                if cur is None:
                    merged[rel] = {
                        "phrase": info["phrase"], "kind": "phrase",
                        "lines": list(info["lines"]),
                        "samples": list(info["samples"]),
                        "phrases": set(info["phrases"]),
                    }
                    continue
                cur["phrases"].update(info["phrases"])
                # 主短语取更长的那个，便于 key_refs 反解词条定义
                if len(info["phrase"]) > len(cur["phrase"]):
                    cur["phrase"] = info["phrase"]
                for line_no, sample in zip(info["lines"], info["samples"]):
                    if line_no not in cur["lines"] and len(cur["lines"]) < max_hits:
                        cur["lines"].append(line_no)
                        cur["samples"].append(sample)

        def _rank(rel: str) -> tuple:
            info = merged[rel]
            low = rel.lower()
            dead = 1 if (_LOCALE_RE.search(rel) or _DOC_RE.search(rel) or low.endswith(".json")) else 0
            return (dead, -len(info["phrases"]), -len(info["lines"]), first_seen.get(rel, 999), rel)

        hits: Dict[str, Dict] = {}
        for rel in sorted(merged, key=_rank)[:max_files]:
            info = merged[rel]
            info.pop("phrases", None)
            hits[rel] = info
        return hits

    def _key_refs_scan(self, hits: Dict[str, Dict], max_files: int = 2,
                       max_hits: int = 8) -> Dict[str, Dict]:
        """从命中的语言包行反解出词条 key，再搜「谁引用了这个 key」。

        ⭐ 语言包替换类缺陷的改动点常常**不在语言包里**而在引用方——215722 界面
        显示「提示词设定」，真凶是 base-config.vue 在非 REASON 模式取了另一个
        key（skillExecutionInstruction）。只把语言包摆到模型面前，它只能去改
        文案值；把引用方一起给出去，它才看得见那行三元表达式，才可能给出
        「把 key 换成 roleSetting」这种正确补丁。
        """
        keys: List[str] = []
        for _rel, info in hits.items():
            ph = str(info.get("phrase") or "")
            if not ph:
                continue
            for s in info.get("samples", []):
                # 只认「值就是这条文案」的定义行：roleSetting: '角色设定',
                # 句子里顺带含这几个字的行（'可为角色设定排列顺序…'）不是词条
                # 定义——拿它的 key 去跳转会把引用方引到无关模块（实测
                # sortKeyTips 抢走名额，真正的 roleSetting 反而没轮到）。
                m = re.match(r"\s*([A-Za-z_$][\w$]*)\s*:\s*['\"]"
                             + re.escape(ph) + r"['\"]", s)
                if m and m.group(1) not in keys:
                    keys.append(m.group(1))
            if len(keys) >= 3:
                break
        if not keys:
            return {}
        pathspecs = [":(glob)**/" + g for g in self._CODE_GLOBS]
        refs: Dict[str, Dict] = {}
        for key in keys[:3]:
            if len(refs) >= max_files:
                break
            try:
                r = subprocess.run(
                    ["git", "-C", str(self.repo_path), "-c", "core.quotePath=false",
                     "grep", "-nIF", "--untracked", "-e", key, "--",
                     *pathspecs, *_GREP_EXCLUDES],
                    capture_output=True, timeout=40)
            except Exception:
                continue
            if r.returncode not in (0, 1):
                continue
            for ln in r.stdout.decode("utf-8", "replace").splitlines():
                parts = ln.split(":", 2)
                if len(parts) < 3:
                    continue
                rel = parts[0].replace("\\", "/")
                if rel in hits:  # 语言包自身上一步已经给过了
                    continue
                # 别的语种包（en-US / zh-TW）与语言目录同样不是「引用方」
                if re.search(r"(locale|languages|i18n|/lang)", rel, re.I):
                    continue
                try:
                    no = int(parts[1])
                except ValueError:
                    continue
                item = refs.setdefault(rel, {"phrase": key, "kind": "key",
                                             "lines": [], "samples": []})
                if len(item["lines"]) < max_hits:
                    item["lines"].append(no)
                    item["samples"].append(parts[2].strip()[:160])
                if len(refs) >= max_files:
                    break
        return refs

    def _read_contexts(
        self, files: List[str], keywords: List[str]
    ) -> Tuple[Dict[str, str], List[str]]:
        """Read suspect files until max_files snippets are collected.

        候选列表是排过序的；前几个若因超大/不可读被跳过，会继续尝试后面的候选，
        而不是直接让 prompt 里一个文件都没有。"""
        snippets: Dict[str, str] = {}
        meta: List[str] = []
        for rel in files:
            if len(snippets) >= self.max_files:
                break
            text, note = self._read_one(rel, keywords)
            if text is None:
                if note:
                    meta.append(note)
                continue
            snippets[rel] = text
            if note:
                meta.append(note)
        return snippets, meta

    def _read_one(self, rel: str, keywords: List[str]) -> Tuple:
        """读取单个嫌疑文件：小文件全文，大文件给关键词锚点附近的窗口。
        返回 (text, note)；text=None 表示不可读（note 说明原因）。"""
        text, note = self._read_full(rel)
        if text is None:
            return None, note
        lines = text.split("\n")
        if len(text) <= self.file_cap_bytes:
            return text, (f"{rel}: {note}" if note else "")
        # 中等体积文件（≤32KB）直接全文给出更稳：窗口化对 600 行的 .vue 组件
        # 会把「模板 handler 引用」与「方法实现」切开，模型看不到完整调用链。
        # .vue 组件是缺陷定位的主战场，值得为它放宽预算。
        if len(text) <= max(self.file_cap_bytes * 3, 32000):
            return text, (f"{rel}: {note}" if note else "")
        # 大文件：优先给「关键词命中点包围窗口」，而不是单一的 _anchor_line。
        # 单锚点曾让 repeat-form.vue 只给出 a-time-picker 的模板行，
        # 真正要改的 onTimeChange 实现（`time || '08:00'`）落在窗口之外——
        # 模型据此判定「窗口不足」而按护栏拒出补丁。命中点包围窗口保证
        # 定义处与调用处同时在窗口内。
        hits = self._hit_lines(lines, keywords)
        # 窗口行数的下限：命中点包围区若很宽（定义+调用相隔几百行），
        # 80 行的固定窗口会把两端切掉其一。这里放宽到命中区间的实际跨度。
        span = (max(hits) - min(hits) + 8) if hits else 0
        win_lines = max(self.context_lines, min(span, 600))
        if hits:
            start = max(0, min(hits) - 3)
            end = min(len(lines), max(hits) + 4)
            if end - start < win_lines:
                pad = win_lines - (end - start)
                start = max(0, start - pad // 2)
                end = min(len(lines), start + win_lines)
        else:
            anchor = self._anchor_line(lines, keywords)
            half = self.context_lines // 2
            start = max(0, anchor - half)
            end = min(len(lines), start + self.context_lines)
        window = "\n".join(lines[start:end])
        if len(window) > self.file_cap_bytes:  # very long lines
            window = window[: self.file_cap_bytes]
            end = start + len(window.split("\n"))
        # ⚠ note 里可能带着「原路径已过时，实际读的是 X」——大文件分支**必须**
        # 把它一起带上（曾在这里被整段丢掉）：模型看不到这句就会照旧路径交
        # SEARCH 块，闸门/采纳阶段对不上文件，整单白跑。
        return window, (
            (f"{note} " if note else "")
            + f"{rel}: 文件 {len(lines)} 行，仅提供第 {start + 1}-{end} 行"
            f"（{len(hits)} 处关键词命中已纳入）；SEARCH 块只能引用这段窗口内的原文"
        )

    def _hit_lines(self, lines: List[str], keywords: List[str]) -> List[int]:
        """关键词命中行号 + Vue handler 调用链（模板引用 → 方法定义）。

        仅用高精度关键词定窗：泛词（任务/time 之类的中文二字词）命中遍布
        全文，用来定窗会把窗口拉成随机一段，反而错过真正的修改点。

        还必须顺着模板事件处理器展开：本案工单只写了现象（失焦回退 08:00），
        不可能写出 `onTimeChange` 这个函数名——但它就挂在
        `<a-time-picker @change="onTimeChange">` 上。只按关键词定窗时
        窗口停在模板行，真正要改的 `time || '08:00'`（方法体）被留在窗口外，
        模型据此判定「窗口不足」而按护栏拒出补丁。"""
        ident_kws = getattr(self, "_ident_kws", set()) or set()
        strong = [k for k in keywords if k in ident_kws or "/" in k
                  or any(c.isupper() for c in k)
                  # 中文 UI 串（运行日志/触发时间）是前端缺陷最常见的唯一定位
                  # 证据——工单不可能写出函数名，只能写出界面上看到的字
                  or (len(k) >= 4 and not k.isascii())]
        if not strong:
            strong = keywords[:8]
        out: List[int] = []
        handler_names: List[str] = []
        for i, ln in enumerate(lines):
            low = ln.lower()
            if not any(k.lower() in low for k in strong):
                continue
            out.append(i)
            # @change="onTimeChange" / @input="onDateChange" / @blur="fn"
            for m in re.finditer(r"@[\w.-]+\s*=\s*[\"']([A-Za-z_$][\w$]*)", ln):
                if m.group(1) not in handler_names:
                    handler_names.append(m.group(1))
        # handler 定义：全文件找 `name(` 且不是重新引用
        for name in handler_names[:6]:
            pat = re.compile(rf"\b{re.escape(name)}\s*[(:]")
            for i, ln in enumerate(lines):
                if pat.search(ln) and i not in out:
                    out.append(i)
        return sorted(out)

    def _read_full(self, rel: str):
        full = self.repo_path / rel
        moved = ""
        if not full.is_file():
            # ⭐ 路径过时（上游把模块挪走了一层目录）时不该直接判定「读不到」：
            # 按文件名 + 祖先目录重叠找回真身，并在 note 里点名。模型看到的
            # 窗口必须能被 SEARCH 块逐字引用，而 SEARCH 块要写**真实**路径，
            # 所以路径变了这件事必须明说，否则模型会照着旧路径交补丁
            # （闸门/采纳阶段对不上文件 → 整单被打回，白跑一轮）。
            alt = self._resolve_stale_file(rel, limit=1)
            if not alt:
                return None, f"{rel}: 文件不存在（git grep 结果已过期）"
            moved = (f"⚠ 原路径 {rel} 在仓库里已不存在，按同名文件的真实路径 "
                     f"{alt[0]} 读取（路径可能被上游挪过目录）——"
                     f"SEARCH/REPLACE 块必须写这个真实路径。")
            rel, full = alt[0], self.repo_path / alt[0]
        try:
            raw = full.read_bytes()
            if len(raw) > 400_000:
                return None, f"{rel}: 文件过大（{len(raw)} 字节），未纳入上下文"
            text = raw.decode("utf-8")
            return text, moved
        except UnicodeDecodeError:
            return None, f"{rel}: 非 UTF-8 文本，已跳过"
        except Exception as e:
            return None, f"{rel}: 读取失败 {e}"

    def _anchor_line(self, lines: List[str], keywords: List[str]) -> int:
        refs = getattr(self, "_line_refs", [])
        if refs and 1 <= refs[0] <= len(lines):
            return refs[0] - 1
        ident_kws = getattr(self, "_ident_kws", set()) or set()
        scored: List[Tuple[int, int]] = []
        for i, ln in enumerate(lines):
            low = ln.lower()
            stripped = ln.lstrip()
            # import/require 区命中全是泛词误中，把窗口拉到文件头部毫无价值
            # （历史案例：4 个窗口全部停在 1-60 行，模型只能拒出补丁）
            if stripped.startswith(("import ", "import{", "import(")) or \
                    ("require(" in low and stripped.startswith(("const ", "var ", "let "))):
                continue
            kws_hit = {kw.lower() for kw in keywords[:16] if kw.lower() and kw.lower() in low}
            if not kws_hit:
                continue
            # 不同关键词的命中数优先于总次数：一行里同时出现 3 个工单关键词
            # 的位置远比一个词重复 5 次的位置更像修改点
            score = 10 * len(kws_hit) + sum(5 for kw in kws_hit if kw in ident_kws)
            scored.append((-score, i))
        if scored:
            best = max(-neg for neg, _ in scored)
            at_best = [i for neg, i in scored if -neg == best]
            # 取最后一次出现：定义/调用点通常在文件后部，
            # 而 SSE 派发/import 等同名引用在前（本案 getFinalContent 439 vs 147）
            return at_best[-1]
        return 0

    # ------------------------------------------------------------- prompt
    # ------------------------------------------------------------ 文本准备
    @staticmethod
    def _defect_desc(defect: Dict) -> str:
        """取最全的一份工单描述：优先 desc_rich（ONES 详情原文）。"""
        return (defect.get("description_rich") or defect.get("description")
                or defect.get("desc") or "")

    @staticmethod
    def _comments_block(defect: Dict, limit: int = 2500) -> str:
        """评论区 → 带作者与附图标记的纯文本块。空评论直接跳过。"""
        lines: List[str] = []
        for c in defect.get("comments") or []:
            if not isinstance(c, dict):
                continue
            t = str(c.get("text") or "").strip()
            n = len(c.get("images") or [])
            if not t and not n:
                continue
            who = str(c.get("author") or "同事")
            seg = f"- [{who}] {t}" if t else f"- [{who}]（只贴了截图，无文字）"
            if n:
                seg += f" 〔附图 {n} 张〕"
            lines.append(seg)
        return "\n".join(lines)[:limit]

    def _build_prompt(self, defect: Dict, files: Dict[str, str], meta: List[str]) -> str:
        files_section = "\n\n".join(
            f"### {path}\n```\n{content}\n```"
            for path, content in files.items()
            if content
        ) or "(未定位到嫌疑文件)"
        meta_section = "\n".join(f"- {m}" for m in meta) or "- 所有嫌疑文件均完整提供"
        # 截图：定位阶段没有识图能力，必须如实告诉模型「截图没被读过」，
        # 否则它会以为文字就是全部证据。放在 prompt 里而不是上游 meta，
        # 是为了让离线重放/二次定位这些旁路调用也带上这句。
        n_img = int(defect.get("image_ref_count") or 0)
        screen = str(defect.get("screen_terms_text") or "")
        if n_img:
            if screen:
                meta_section = (
                    "- 工单截图已识图，截图中抄出的界面文字/报错已并入上文"
                    "「工单截图里的文字」段；可直接用这些原文写 SEARCH 块或搜词条\n"
                    + meta_section)
            else:
                meta_section = (
                    f"- 工单正文与评论区里共 {n_img} 张截图（现场图/报错图），"
                    "但**本次定位未做识图**，截图里的文字没有参与关键词。"
                    "若正文文字不足以确定改法，请在 root_cause 里写明"
                    "「需要从截图看到什么」而不是盲猜文件\n" + meta_section)
        # 描述必须走 strip_html：这里曾经直接截裸 HTML，模型看到的是
        # `<h4>【测试步骤】</h4><ol><li>` 这种标签，既烧 token 又不好读。
        desc = strip_html(self._defect_desc(defect))[:4000]
        comments = self._comments_block(defect, limit=2500)
        comments_section = (
            "## 工单评论区（同事补充，属于工单信息源，不要忽略）\n"
            f"{comments}\n\n" if comments else ""
        )
        screen = str(defect.get("screen_terms_text") or "")
        screen_section = (
            "## 工单截图里的文字（视觉识别，逐字抄录，非猜测）\n"
            f"{screen}\n\n" if screen else ""
        )

        return (
            "你是资深前端工程师。基于缺陷描述与嫌疑文件，给出**最小改动补丁**。\n\n"
            "## 缺陷\n"
            f"- ID: {defect.get('id') or defect.get('issueUUID')}\n"
            f"- 标题: {defect.get('title', '')}\n"
            f"- 优先级: {defect.get('priority', '')}\n"
            f"- 描述: {desc}\n\n"
            f"{comments_section}"
            f"{screen_section}"
            "## 嫌疑文件\n"
            f"文件读取情况说明：\n{meta_section}\n\n"
            f"{files_section}\n\n"
            "## 输出要求\n"
            "严格输出一个 JSON 对象，不要任何解释性前后缀：\n"
            "{\n"
            '  "root_cause": "根因(1-3 句，具体到文件与行)",\n'
            '  "category": "数据/UI/逻辑/性能/兼容/接口/其他",\n'
            '  "explanation": "为什么这样改能修好，以及影响面",\n'
            '  "prevention": "如何避免再次发生(可执行动作)",\n'
            '  "patch_blocks": "SEARCH/REPLACE 补丁文本，见下方格式"\n'
            "}\n\n"
            "### patch_blocks 格式（必须严格遵守）\n"
            "每个改动一个块，用 \\n 换行：\n"
            "<<<<<<< SEARCH 相对/文件/路径.tsx\n"
            "此处逐字复制文件中的原始代码\n"
            "=======\n"
            "此处写修改后的代码\n"
            ">>>>>>> REPLACE\n\n"
            "硬性规则，违反即视为无效补丁：\n"
            "1. SEARCH 段必须**逐字复制**上面提供的内容，不得改写、省略、加省略号或重排；\n"
            "2. 只包含需要修改的行及其少量上下文（2-6 行为宜），**禁止整文件覆写**；\n"
            "3. 同一文件多处改动就写多个块；文件路径必须与上面 ### 后的路径完全一致；\n"
            "4. 若提供的窗口不足以确定正确改法，patch_blocks 填空字符串，"
            "并在 root_cause 里说明需要看哪个文件的哪一段——宁可不改，也不要猜；\n"
            "5. 只做与该缺陷直接相关的改动，不顺手重构、不改格式、不动无关代码；\n"
            "6. 若证据表明根因不在前端仓库（如请求参数已正确发出而后端返回异常、"
            "同接口其它类型正常仅此类型异常、需改后端接口或数据），**不要编造前端补丁**："
            "patch_blocks 留空，category 填「接口」，root_cause 以「非前端缺陷：」开头，"
            "列出证据链（对照请求/响应、正常类型与异常类型的差异）。"
        )

    def _build_patch_only_prompt(self, ai_result: Dict,
                                 files: Dict[str, str]) -> str:
        """第三轮兜底 prompt：只准填 patch_blocks，禁止再写分析。

        前两轮的分析结论直接喂回去当改法依据，模型的工作从「开放式生成」
        退化成「按结论填空」——分析与补丁混写导致 JSON 崩坏这类失败，
        在这个形态下没有发生的空间。"""
        files_section = "\n\n".join(
            f"### {path}\n```\n{content}\n```"
            for path, content in files.items()
            if content
        ) or "(未定位到嫌疑文件)"
        cause = str(ai_result.get("root_cause") or "").strip() or "（见缺陷描述）"
        explain = str(ai_result.get("explanation") or "").strip()

        return (
            "你是资深前端工程师。根因分析与改法论证已经完成并确认，"
            "**现在只差把改法写成补丁**。不要重复分析、不要输出根因说明、"
            "不要复述格式要求。\n\n"
            "## 已确认的结论\n"
            f"- 根因: {cause}\n"
            f"- 改法: {explain}\n\n"
            "## 可修改的文件内容（SEARCH 段必须逐字取自这里）\n"
            f"{files_section}\n\n"
            "## 输出要求\n"
            "严格输出一个 JSON 对象，不要任何解释性前后缀，只允许以下两个字段：\n"
            "{\n"
            '  "patch_blocks": "SEARCH/REPLACE 补丁文本；确实无法安全给出时填空字符串",\n'
            '  "cannot_patch": "仅当 patch_blocks 为空时填写原因，否则省略此字段"\n'
            "}\n\n"
            "### patch_blocks 格式（必须严格遵守）\n"
            "每个改动一个块，多个块用空行分隔：\n"
            "<<<<<<< SEARCH 相对/文件/路径\n"
            "（逐字复制上面提供的内容，2-6 行，含少量上下文）\n"
            "=======\n"
            "（修改后的代码）\n"
            ">>>>>>> REPLACE\n\n"
            "硬性规则，违反即视为无效补丁：\n"
            "1. SEARCH 段必须**逐字复制**提供的内容，不得改写、省略或加省略号；\n"
            "2. 禁止整文件覆写；文件路径必须与 ### 后的路径完全一致；\n"
            "3. 只做与已确认根因直接相关的改动；\n"
            "4. 若文件内容确实不足以安全给出补丁，patch_blocks 填空字符串，"
            "并在 cannot_patch 里说明缺什么——宁可不改，也不要猜。"
        )

    def _patch_only_fallback(self, ai_result: Dict, windows: Dict[str, str],
                             on_delta=None):
        """第三轮兜底：把已有结论 + 文件窗口重发一次「只出补丁」的调用。

        返回 (blocks, raw_patch, note, parse_errors)。成功时 blocks 非空、
        note 说明来源；失败时 note 带上模型自述的 cannot_patch 原因（若有）。"""
        prompt3 = self._build_patch_only_prompt(ai_result, windows)
        with usage.step("patch_only"):
            ai3 = self.ai.complete(prompt3, max_tokens=12000,
                                   on_delta=on_delta)
        raw3 = ai3.get("patch_blocks", "") or ai3.get("fix_suggestion", "")
        blocks3, errs3 = parse_blocks(raw3)
        if blocks3 and not ai3.get("error"):
            note = "第三轮定向补丁生成成功（只出补丁、不带分析）"
            return blocks3, raw3, note, errs3
        reason = str(ai3.get("cannot_patch") or "").strip()
        if not blocks3 and not errs3:
            errs3 = ["模型返回的 patch_blocks 为空（没有拿到补丁文本）"]
        note = ("第三轮定向补丁生成仍失败"
                + (f"：{reason}" if reason else ""))
        return [], "", note, errs3

