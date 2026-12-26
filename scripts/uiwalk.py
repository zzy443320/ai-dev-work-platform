# -*- coding: utf-8 -*-
"""UI 走查：在线上环境逐项核对某个页面 / 模块的样式与交互是否与 Figma 一致。

定位
----
与「自测 · 设计稿一致性」的区别：自测是在**本地环境**把三条链路（用例 / 需求 /
Figma）一起判一遍，回答「这次需求做得对不对」；UI 走查只做一件事 —— 对着**线上
环境**用 Figma 设计稿核对页面，产出一张「双生对位」的判定表：

    左：Figma 设计稿（节点渲染图）    右：线上页面截图
    偏差钉在线上截图的对应元素上，逐项给「设计值 → 实测值 → 差值」。

能判什么（确定性，不调模型）
-----------------------------
* 样式：Figma TEXT 节点（短文本）按文本内容锚定页面元素，比对
  「字号 / 字重 / 颜色 / 宽度」四项数字（带容差）；命中即判，不命中写「无法判断」。
* 交互：页面上可点击元素（按钮 / 链接 / 行）实测 hover 前后的计算样式变化；
  只有 Figma 给出了交互规格（interactions 里有 hover 类触发）才判一致 / 偏差，
  静态稿没有声明的一律「无法判断」——**绝不把「看不到问题」算成一致**。

不判什么（如实写进报告 notes）
------------------------------
* 位置（x/y）：画布绝对坐标对不上页面滚动与容器偏移，不比；
* 容器类间距 / 圆角 / 投影：没有可靠锚点，暂不比；
* 交互只做 hover 核验，**不点击**（避免在线上环境触发真实的写操作）。

只读：不开分支、不改仓库。落盘只有最新一份报告（artifacts/uiwalk/last.json）
与证据截图（screenshots/uiwalk_*.png，每次重跑清掉上一轮，避免越堆越多）。
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests

from .figma_fetcher import FigmaClient, FigmaError

# ---------------------------------------------------------------- 口径常量
STATUS_OK = "ok"
STATUS_BAD = "bad"
STATUS_NA = "na"
STATUS_LABELS = {STATUS_OK: "一致", STATUS_BAD: "偏差", STATUS_NA: "无法判断"}

KIND_STYLE = "style"
KIND_INTERACTION = "interaction"
CHECKS = (KIND_STYLE, KIND_INTERACTION)
KIND_LABELS = {KIND_STYLE: "样式", KIND_INTERACTION: "交互"}

#: 视口下拉的选项（web/params_schema.py 的 options 与这里同源，取值是字符串 "1440x900"）
VIEWPORT_PRESETS = {
    "1440x900": (1440, 900),
    "1280x800": (1280, 800),
    "1920x1080": (1920, 1080),
    "390x844": (390, 844),
}
DEFAULT_VIEWPORT = "1440x900"

MAX_TEXT_ITEMS = 24       # 样式比对最多判几项（锚点越多越慢，人也读不完）
MAX_TEXT_SPECS = 160      # 从设计稿里最多收集多少条文本候选（先在页面上找，命中的才算走查项）
MAX_TEXT_CHARS = 24       # 多长的文本才拿来当锚点（长段落按文本匹配几乎必失）
MAX_MISSING_ITEMS = 3     # 命中的锚点不够时，最多补几条「找不到 → 无法判断」
MAX_INTERACTIONS = 8      # 交互核验最多几个候选元素
DEADLINE_SECONDS = 180    # 一次走查的墙钟预算（浏览器 + Figma 都在里面）

_SETTLE_POLL_MS = 2000    # SPA 首屏挂载是异步的：等「可见文本连续两轮不增长」
_SETTLE_MAX_POLLS = 15
_SETTLE_MIN_MS = 6000     # 空白页至少等满这么久才下结论

_FIGMA_TEXT_RE = re.compile(r"TEXT\s+“(?P<name>[^”]*)”(?P<rest>.*)$")
_FIGMA_SIZE_RE = re.compile(r"(?P<w>\d+)x(?P<h>\d+)")
_FIGMA_FILL_RE = re.compile(r"填充\[(?P<color>#[0-9a-fA-F]{6})")
_FIGMA_FONT_RE = re.compile(r"(?P<size>[\d.]+)px/(?P<weight>\d+)")
_FIGMA_CHARS_RE = re.compile(r"文本:“(?P<chars>[^”]*)”")
_RGB_RE = re.compile(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)")

HOVER_TRIGGER_HINTS = ("HOVER", "MOUSE_ENTER")

# 判定的口径说明：写进报告 notes，界面与导出报告都能看到「没比什么」
CALIBER_NOTES = (
    "比对口径：样式只比可文本锚定的 Figma 文本节点（字号 / 字重 / 颜色 / 宽度，"
    "容差 0.5px / 通道 10 / 8px）；位置(x/y)、容器间距 / 圆角 / 投影暂不比。",
    "交互只做 hover 核验、不点击（避免在线上环境触发写操作）；"
    "Figma 静态稿未声明交互规格的元素标「无法判断」，不算一致。",
)


class UiWalkError(RuntimeError):
    """参数 / 环境层面的业务错误（路由层转 4xx）。"""


# ---------------------------------------------------------------- 输入归一
def parse_viewport(value) -> Dict[str, int]:
    """'1440x900' / '1440×900' / {'width':1440,'height':900} → {width,height}。"""
    if isinstance(value, dict):
        try:
            w = int(value.get("width") or 0)
            h = int(value.get("height") or 0)
        except (TypeError, ValueError):
            w = h = 0
    else:
        s = str(value or "").strip().lower().replace("×", "x").replace("*", "x")
        m = re.match(r"^\s*(\d{2,5})\s*x\s*(\d{2,5})\s*$", s)
        w, h = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    if not (w and h):
        w, h = VIEWPORT_PRESETS[DEFAULT_VIEWPORT]
    return {"width": max(320, min(w, 3840)), "height": max(320, min(h, 2160))}


def normalize_checks(value) -> List[str]:
    """['style','interaction'] / 'style,interaction' / {'style': True} → 有序合法清单。"""
    if isinstance(value, dict):
        raw = [k for k, v in value.items() if v]
    elif isinstance(value, str):
        raw = [x.strip().lower() for x in re.split(r"[,，\s]+", value) if x.strip()]
    elif isinstance(value, (list, tuple)):
        raw = [str(x).strip().lower() for x in value]
    else:
        raw = []
    if not raw or "all" in raw:
        return list(CHECKS)
    picked = [c for c in CHECKS if c in set(raw)]
    return picked or list(CHECKS)


def normalize_url(raw: str, settings: Dict) -> str:
    """补全线上地址：裸路由拼到配置的页面地址上（留空 = 没填）。"""
    s = str(raw or "").strip()
    if not s:
        return ""
    if re.match(r"^https?://", s, re.I):
        return s
    base = str((settings.get("playwright") or {}).get("base_url") or "").strip().rstrip("/")
    if not base:
        return s
    if s.startswith("#"):
        return base + s
    return base + (s if s.startswith("/") else "/" + s)


# ---------------------------------------------------------------- 颜色小工具
def _hex_rgb(value: str) -> Optional[Tuple[int, int, int]]:
    s = str(value or "").lstrip("#")
    if len(s) != 6:
        return None
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except ValueError:
        return None


def _css_rgb(value: str) -> Optional[Tuple[int, int, int]]:
    m = _RGB_RE.search(str(value or ""))
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def _hex_of(value: str) -> str:
    """把 rgb()/rgba() 或 #hex 归一成 #rrggbb；认不出就原样返回。"""
    raw = str(value or "").strip()
    if raw.startswith("#") and len(raw) in (4, 7):
        if len(raw) == 4:
            return "#" + "".join(ch * 2 for ch in raw[1:])
        return raw.lower()
    rgb = _css_rgb(raw)
    return "#%02x%02x%02x" % rgb if rgb else raw


def _srgb_to_lab(rgb: Tuple[int, int, int]) -> Tuple[float, float, float]:
    def lin(c: float) -> float:
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = lin(rgb[0]), lin(rgb[1]), lin(rgb[2])
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def color_delta_e(a: str, b: str) -> Optional[float]:
    """两个颜色的 CIE76 色差（ΔE）；任一侧认不出返回 None。"""
    ra, rb = _hex_rgb(_hex_of(a)), _hex_rgb(_hex_of(b))
    if not ra or not rb:
        return None
    la, lb = _srgb_to_lab(ra), _srgb_to_lab(rb)
    return round(sum((x - y) ** 2 for x, y in zip(la, lb)) ** 0.5, 1)


# ---------------------------------------------------------------- Figma 侧
def _pick_node_id(data: Dict) -> str:
    """要渲染哪个节点：链接里带 node-id 就用它；否则取最外层的 FRAME / SECTION。"""
    nid = str(data.get("node_id") or "").strip()
    if nid:
        return nid
    best = None
    for n in data.get("nodes") or []:
        if n.get("type") in ("FRAME", "COMPONENT", "COMPONENT_SET", "SECTION"):
            depth = int(n.get("depth") or 0)
            if best is None or depth < best[0]:
                best = (depth, str(n.get("id") or ""))
    return best[1] if best else ""


def _design_specs(settings: Dict, figma_url: str, evidence_dir: Path,
                  stamp: str) -> Dict:
    """拉 Figma 设计稿：文本节点规格 + 节点渲染图（左栏「设计稿」用它）。"""
    out: Dict = {"ok": False, "note": "", "file_name": "", "node_name": "", "node_id": "",
                 "texts": [], "image": "", "image_note": "", "node_count": 0}
    url = str(figma_url or "").strip()
    if not url:
        out["note"] = "没有填 Figma 设计稿链接"
        return out
    token = str((settings.get("figma") or {}).get("token") or "").strip()
    if not token:
        out["note"] = "Figma Token 未配置（配置页 → Figma）"
        return out
    try:
        client = FigmaClient(token)
        data = client.fetch(url)
    except FigmaError as e:
        out["note"] = f"Figma 取稿失败：{e}"
        return out
    except Exception as e:                                    # noqa: BLE001
        out["note"] = f"Figma 取稿异常：{type(e).__name__}: {e}"
        return out

    out.update({
        "ok": True,
        "file_name": str(data.get("file_name") or ""),
        "node_name": str(data.get("node_name") or ""),
        "node_id": str(data.get("node_id") or ""),
        "node_count": int(data.get("node_count") or 0),
    })

    # 交互规格：节点里带 interaction_triggers 的文本 → 触发类型
    triggers_by_text: Dict[str, List[str]] = {}
    for n in data.get("nodes") or []:
        trigs = [str(t) for t in (n.get("interaction_triggers") or []) if t]
        text = str(n.get("text") or "").strip()
        if trigs and text:
            triggers_by_text.setdefault(text, []).extend(
                t for t in trigs if t not in triggers_by_text.get(text, []))

    tree = str(data.get("tree") or "")
    texts: List[Dict] = []
    seen = set()
    for line in tree.splitlines():
        m = _FIGMA_TEXT_RE.search(line)
        if not m:
            continue
        rest = m.group("rest")
        cm = _FIGMA_CHARS_RE.search(rest)
        chars = (cm.group("chars") if cm else m.group("name")).strip()
        if not chars or len(chars) > MAX_TEXT_CHARS or chars in seen:
            continue
        seen.add(chars)
        sm = _FIGMA_SIZE_RE.search(rest)
        fm = _FIGMA_FILL_RE.search(rest)
        gm = _FIGMA_FONT_RE.search(rest)
        texts.append({
            "text": chars,
            "name": (m.group("name") or "").strip(),
            "width": int(sm.group("w")) if sm else 0,
            "height": int(sm.group("h")) if sm else 0,
            "color": (fm.group("color").lower() if fm else ""),
            "fontSize": float(gm.group("size")) if gm else 0,
            "fontWeight": int(gm.group("weight")) if gm else 0,
            "triggers": triggers_by_text.get(chars, []),
        })
        if len(texts) >= MAX_TEXT_SPECS:
            break
    out["texts"] = texts
    out["note"] = (f"设计稿：{out['file_name'] or 'Figma'} / {out['node_name'] or '-'}"
                   f"，{out['node_count']} 个节点，可对齐文本锚点 {len(texts)} 个")

    # 节点渲染图（失败不阻断走查：左栏留空并写明原因）
    node_id = _pick_node_id(data)
    file_key = str(data.get("file_key") or "")
    if node_id and file_key:
        try:
            urls = client.render_image(file_key, [node_id], fmt="png", scale=1)
            img_url = urls.get(node_id) or next(iter(urls.values()), "")
            if img_url:
                r = requests.get(img_url, timeout=60)
                if r.status_code == 200 and r.content:
                    p = Path(evidence_dir) / f"uiwalk_design_{stamp}.png"
                    p.write_bytes(r.content)
                    out["image"] = str(p)
                    out["image_note"] = f"节点 {node_id} 渲染图"
                else:
                    out["image_note"] = f"设计稿渲染图下载失败（HTTP {r.status_code}）"
            else:
                out["image_note"] = "Figma 没有返回该节点的渲染图"
        except Exception as e:                                # noqa: BLE001
            out["image_note"] = f"设计稿渲染图取不到：{type(e).__name__}"
    else:
        out["image_note"] = "链接里没有 node-id 且找不到可渲染的顶层画框"
    return out


# ---------------------------------------------------------------- 浏览器侧 JS
_CSS_PATH_JS = r"""
  const cssPath = (el) => {
    const parts = [];
    let cur = el;
    for (let i = 0; cur && cur.nodeType === 1 && i < 5; i++) {
      let part = cur.tagName.toLowerCase();
      if (cur.id) { part += '#' + cur.id; parts.unshift(part); break; }
      const cls = (typeof cur.className === 'string' ? cur.className : '').trim().split(/\s+/).filter(Boolean).slice(0, 2);
      if (cls.length) part += '.' + cls.join('.');
      const parent = cur.parentElement;
      if (parent) {
        const same = Array.from(parent.children).filter((x) => x.tagName === cur.tagName);
        if (same.length > 1) part += ':nth-of-type(' + (same.indexOf(cur) + 1) + ')';
      }
      parts.unshift(part);
      cur = cur.parentElement;
    }
    return parts.join(' > ');
  };
"""

_TEXT_PROBE_JS = r"""
(texts) => {
  """ + _CSS_PATH_JS + r"""
  const out = {};
  const all = document.querySelectorAll('body *');
  for (const t of texts) {
    let hit = null;
    for (const el of all) {
      if (el.children.length) continue;
      if ((el.textContent || '').trim() !== t) continue;
      const box = el.getBoundingClientRect();
      if (!box.width || !box.height) continue;
      // 文本的实际宽度用 Range 量（拿元素盒宽在块级元素上会量到整行宽，
      // 和 Figma 文本节点的宽对不上，全是假阳性）；量不到就退回元素盒。
      let r = box;
      try {
        const rg = document.createRange();
        rg.selectNodeContents(el);
        const tr = rg.getBoundingClientRect();
        if (tr.width > 0 && tr.height > 0) r = tr;
      } catch (e) {}
      const cs = getComputedStyle(el);
      hit = {x: Math.round(r.x), y: Math.round(r.y),
             w: Math.round(r.width), h: Math.round(r.height),
             fontSize: parseFloat(cs.fontSize) || 0,
             fontWeight: String(cs.fontWeight || ''),
             color: cs.color || '', lineHeight: cs.lineHeight || '',
             sel: cssPath(el), tag: el.tagName.toLowerCase()};
      break;
    }
    out[t] = hit;
  }
  return out;
}
"""

_BLANK_JS = r"""
() => {
  const body = document.body;
  const txt = (body && body.innerText ? body.innerText : '').trim();
  return {chars: txt.length, text: txt.slice(0, 400)};
}
"""

_STATE_JS = r"""
(idx) => {
  const el = document.querySelector('[data-uiwalk-idx="' + idx + '"]');
  if (!el) return null;
  const cs = getComputedStyle(el);
  return { bg: cs.backgroundColor, color: cs.color, border: cs.borderTopColor,
           shadow: cs.boxShadow, opacity: cs.opacity, filter: cs.filter,
           transform: cs.transform, cursor: cs.cursor };
}
"""

_INTERACTIVE_JS = r"""
() => {
  """ + _CSS_PATH_JS + r"""
  const out = [];
  const read = (el, label) => {
    const r = el.getBoundingClientRect();
    if (r.width < 12 || r.height < 12) return false;
    if (r.bottom <= 0 || r.top >= innerHeight || r.right <= 0 || r.left >= innerWidth) return false;
    const raw = (el.getAttribute('aria-label') || el.innerText || el.value || '').trim().replace(/\s+/g, ' ');
    if (!raw) return false;
    const cs = getComputedStyle(el);
    const idx = out.length;
    el.setAttribute('data-uiwalk-idx', String(idx));
    out.push({ idx, text: raw.slice(0, 30), kind: label, tag: el.tagName.toLowerCase(),
               x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height),
               sel: cssPath(el), cursor: cs.cursor,
               state: { bg: cs.backgroundColor, color: cs.color, border: cs.borderTopColor,
                        shadow: cs.boxShadow, opacity: cs.opacity, filter: cs.filter,
                        transform: cs.transform } });
    return true;
  };
  for (const el of document.querySelectorAll('button, [role="button"], a[href], input[type="submit"], input[type="button"], .el-button')) {
    if (out.length >= 10) break;
    read(el, 'control');
  }
  for (const el of document.querySelectorAll('table tbody tr')) {
    if (out.length >= 12) break;
    read(el, 'row');
  }
  return out;
}
"""

_STATE_LABELS = {"bg": "背景", "color": "文字颜色", "border": "边框色", "shadow": "阴影",
                 "opacity": "透明度", "filter": "滤镜", "transform": "位移"}


def _short_state(value: str) -> str:
    s = str(value or "").strip()
    if re.match(r"^rgba?\(|^#[0-9a-fA-F]{3,8}$", s):
        return _hex_of(s)
    return s if len(s) <= 32 else s[:32] + "…"


def _state_change(before: Dict, after: Dict) -> List[str]:
    """hover 前后计算样式里变了什么（只列变化的项，最多 3 条）。"""
    parts: List[str] = []
    for key, label in _STATE_LABELS.items():
        b = str((before or {}).get(key) or "")
        a = str((after or {}).get(key) or "")
        if b != a:
            parts.append(f"{label} {_short_state(b)} → {_short_state(a)}")
    return parts[:3]


def _looks_like_login(url: str) -> bool:
    return bool(re.search(r"/(login|signin|sign-in|auth|sso|passport)(\.[\w]+)?([/?#]|$)",
                          str(url or ""), re.I))


# 服务端错误页的典型文案（Spring Boot Whitelabel / OpenResty 502 / 前端 404 页）
_ERROR_PAGE_RE = re.compile(
    r"Whitelabel Error Page|Internal Server Error|Bad Gateway|502 Bad Gateway|"
    r"An error occurred\.|页面不存在|404 - 页面不存在|Service Unavailable",
    re.I,
)


def _safe_blank(page) -> Dict:
    """SPA 在采证途中跳登录页时，evaluate 会因上下文销毁而抛错，等一下再读。"""
    for _ in range(2):
        try:
            return page.evaluate(_BLANK_JS) or {}
        except Exception:                                    # noqa: BLE001
            try:
                page.wait_for_timeout(800)
            except Exception:                                # noqa: BLE001
                break
    return {"chars": 0, "text": ""}


def _diagnose_online(url: str, final_url: str, title: str, body_text: str,
                     doc_status: int, http_errors: List[str], login_note: str = "") -> str:
    """把「线上打不开」翻译成人能照着处理的一句话，不拿错误页去做样式比对。

    只依据实测证据：主文档状态码、错误页文案、登录跳转、失败的接口请求。
    返回空串表示页面正常，可以进入比对。
    """
    reasons: List[str] = []
    body = str(body_text or "")[:600]
    head = str(title or "").strip()
    if int(doc_status or 0) >= 400 or _ERROR_PAGE_RE.search(body) or _ERROR_PAGE_RE.search(head):
        status = f"HTTP {doc_status}" if int(doc_status or 0) >= 400 else "错误页"
        detail = ""
        m = re.search(r"There was an unexpected error[^\n]*|An error occurred\.[^\n]*", body)
        if m:
            detail = f"（{m.group(0).strip()[:120]}）"
            sm = re.search(r"status=(\d{3})", m.group(0))
            if sm and int(doc_status or 0) < 400:
                status = f"HTTP {sm.group(1)} 错误页"
        reasons.append(f"目标页面返回 {status}「{head or '-'}」{detail}")
    if _looks_like_login(final_url or url):
        jump = f"，跳到登录页 {final_url}" if (final_url and final_url != url) else "，停在登录页"
        reasons.append(f"未登录{jump}" + (f"：{login_note}" if login_note else ""))
    if http_errors:
        codes = sorted({s.split(" ", 1)[0] for s in http_errors if s})
        sample = "; ".join(http_errors[:2])
        reasons.append(f"接口异常 {', '.join(codes) or 'HTTP 错误'}（{sample}）")
    if not reasons:
        return ""
    return ("线上环境打不开，本次未做样式/交互判定：" + "；".join(reasons)
            + "。这是目标环境当前的服务状态，不是走查结论；请确认该环境后端是否正常、"
              "网络/VPN 是否可达，或在浏览器里先登录后再重试。")


def _try_login(page, creds: Tuple[str, str]) -> str:
    """只在「页面明确是登录表单」时代填（沿用 verifier 的纪律：不猜登录页）。"""
    email, password = creds
    if not (email and password):
        return "停在登录页且没有配置页面验证账号"
    try:
        for sel in ("input[type=email]", "input[name*=user i]", "input[name*=account i]",
                    "input[type=text]"):
            el = page.query_selector(sel)
            if el:
                el.fill(email)
                break
        pwd = page.query_selector("input[type=password]")
        if not pwd:
            return "登录页找不到密码框"
        pwd.fill(password)
        pwd.press("Enter")
        page.wait_for_timeout(1200)
        return "已代填登录"
    except Exception as e:                                    # noqa: BLE001
        return f"代填登录失败：{type(e).__name__}"


# ---------------------------------------------------------------- 样式比对
def _fmt_design(spec: Dict) -> str:
    size = spec.get("fontSize") or 0
    weight = spec.get("fontWeight") or 0
    head = f"{size:g}px" if size else "?"
    if weight:
        head += f"/{int(weight)}"
    bits = [head]
    if spec.get("color"):
        bits.append(str(spec["color"]))
    if spec.get("width"):
        bits.append(f"宽{int(spec['width'])}px")
    return " ".join(bits)


def _fmt_actual(got: Dict) -> str:
    fs = got.get("fontSize") or 0
    fw = str(got.get("fontWeight") or "")
    bits = [f"{fs:g}px" + (f"/{fw}" if fw else "")]
    if got.get("color"):
        bits.append(_hex_of(got.get("color")))
    if got.get("w"):
        bits.append(f"宽{int(got['w'])}px")
    return " ".join(bits)


def _bbox_in_viewport(got: Dict, viewport: Dict) -> Optional[Dict]:
    """元素在视口内才给 bbox（截图是视口截图，视口外的坐标钉不上）。"""
    try:
        x, y, w, h = (float(got.get(k) or 0) for k in ("x", "y", "w", "h"))
    except (TypeError, ValueError):
        return None
    if w <= 0 or h <= 0:
        return None
    if x + w <= 0 or y + h <= 0:
        return None
    if x >= viewport["width"] or y >= viewport["height"]:
        return None
    return {"x": max(0, round(x)), "y": max(0, round(y)),
            "w": round(w), "h": round(h)}


def _compare_text(spec: Dict, got: Optional[Dict], where: str,
                  viewport: Dict) -> Dict:
    """一条 Figma 文本规格 → 一个走查项（一致 / 偏差 / 无法判断）。"""
    # 走查项的名字直接用页面上的文案（用户一眼能对上）；Figma 图层名常常是
    # 设计师复用图层留下的旧名（比如按钮文案的图层叫「我的待阅」），拿它当名字反而误导。
    name = f"文本「{spec['text']}」"
    base = {"kind": KIND_STYLE, "name": name, "where": where,
            "design": _fmt_design(spec), "selector": "", "bbox": None,
            "id": "", "no": "", "ignored": False}
    if not got:
        return {**base, "status": STATUS_NA, "actual": "未找到", "delta": "无法判断",
                "note": "页面上找不到与设计稿文本完全一致的元素（可能是图标文字、图片文字，"
                        "或文本被拆成多段）", "fix": ""}

    diffs: List[str] = []
    size_delta = weight_bad = color_bad = width_bad = None
    want_size = float(spec.get("fontSize") or 0)
    got_size = float(got.get("fontSize") or 0)
    if want_size and abs(got_size - want_size) > 0.5:
        size_delta = round(got_size - want_size, 1)
        diffs.append(f"字号 {got_size:g}px ≠ {want_size:g}px")
    want_weight = int(spec.get("fontWeight") or 0)
    try:
        got_weight = int(float(str(got.get("fontWeight") or "0").replace("normal", "400")))
    except ValueError:
        got_weight = 0
    if want_weight and got_weight and got_weight != want_weight:
        weight_bad = (want_weight, got_weight)
        diffs.append(f"字重 {got_weight} ≠ {want_weight}")
    want_color = spec.get("color") or ""
    de = None
    if want_color:
        rg = _css_rgb(got.get("color") or "")
        wc = _hex_rgb(want_color)
        if rg and wc and max(abs(a - b) for a, b in zip(wc, rg)) > 10:
            de = color_delta_e(want_color, got.get("color") or "")
            color_bad = want_color
            diffs.append(f"颜色 {_hex_of(got.get('color') or '')} ≠ {want_color}"
                         + (f"（ΔE {de}）" if de is not None else ""))
    want_w = int(spec.get("width") or 0)
    got_w = int(got.get("w") or 0)
    if want_w and got_w and abs(got_w - want_w) > 8:
        width_bad = (want_w, got_w)
        diffs.append(f"宽度 {got_w}px ≠ {want_w}px")

    sel = str(got.get("sel") or "")
    if not diffs:
        return {**base, "status": STATUS_OK, "actual": _fmt_actual(got), "delta": "一致",
                "note": "字号 / 字重 / 颜色 / 宽度一致", "selector": sel,
                "bbox": _bbox_in_viewport(got, viewport)}

    # 列表里显示的那个「差多少」：优先字号（最直观），其次色差 / 字重 / 宽度
    if size_delta is not None:
        delta = f"{size_delta:+g}px"
    elif de is not None:
        delta = f"ΔE {de}"
    elif weight_bad:
        delta = f"字重 {weight_bad[1]}→{weight_bad[0]}"
    else:
        delta = f"宽 {got_w - want_w:+d}px"

    css = []
    if size_delta is not None:
        css.append(f"font-size: {want_size:g}px;")
    if weight_bad:
        css.append(f"font-weight: {weight_bad[0]};")
    if color_bad:
        css.append(f"color: {color_bad};")
    fix = f"{sel} {{ {' '.join(css)} }}" if (sel and css) else ""
    return {**base, "status": STATUS_BAD, "actual": _fmt_actual(got), "delta": delta,
            "note": "；".join(diffs), "fix": fix, "selector": sel,
            "bbox": _bbox_in_viewport(got, viewport)}


# ---------------------------------------------------------------- 交互核验
_INTERACTION_NAMES = {"button": "按钮", "a": "链接", "tr": "列表行", "input": "按钮"}


def _interaction_name(c: Dict) -> str:
    kind = _INTERACTION_NAMES.get(c.get("tag") or "", "可点击元素")
    text = str(c.get("text") or "").strip()
    return f"{kind}「{text}」" if text else kind


def _compare_interaction(c: Dict, spec: Optional[Dict], where: str,
                         viewport: Dict) -> Dict:
    """一个可点击元素 → 一个走查项。

    判据只看 Figma 有没有为这个元素声明过 hover 类交互（interactions 触发类型）；
    没声明就写「无法判断」——设计稿没说要不要 hover 反馈，我们只把页面的实测行为
    摆出来（hover 变了什么 / 没变）。
    """
    change = [str(x) for x in (c.get("hover_changes") or [])]
    hovered = bool(change)
    actual = ("hover：" + "，".join(change)) if change else "hover 无变化"
    triggers = [str(t) for t in ((spec or {}).get("triggers") or [])]
    hover_spec = any(any(h in t.upper() for h in HOVER_TRIGGER_HINTS) for t in triggers)
    cursor_note = ""
    if c.get("cursor") and c.get("cursor") != "pointer" and c.get("tag") in ("button", "a"):
        cursor_note = f"（光标为 {c.get('cursor')}）"

    base = {"kind": KIND_INTERACTION, "name": _interaction_name(c), "where": where,
            "design": "", "selector": str(c.get("sel") or ""),
            "bbox": _bbox_in_viewport(c, viewport),
            "id": "", "no": "", "ignored": False}

    if hover_spec:
        if hovered:
            return {**base, "status": STATUS_OK,
                    "design": "Figma 声明 hover 交互（" + "、".join(triggers) + "）",
                    "actual": actual, "delta": "一致",
                    "note": "设计稿声明了 hover 交互，页面上 hover 后样式有变化" + cursor_note,
                    "fix": ""}
        return {**base, "status": STATUS_BAD,
                "design": "Figma 声明 hover 交互（" + "、".join(triggers) + "）",
                "actual": actual, "delta": "偏差",
                "note": "设计稿声明了 hover 交互，但页面 hover 后计算样式无变化" + cursor_note,
                "fix": f"{base['selector']}:hover {{ /* 按设计稿补 hover 态 */ }}"}

    if triggers:
        return {**base, "status": STATUS_NA,
                "design": "Figma 交互：" + "、".join(triggers),
                "actual": actual, "delta": "无法判断",
                "note": "设计稿声明的触发不是 hover，本次只做悬停核验、不点击，无法判断" + cursor_note,
                "fix": ""}
    return {**base, "status": STATUS_NA,
            "design": "Figma 静态稿未声明交互规格", "actual": actual, "delta": "无法判断",
            "note": ("页面 hover 有变化，可人工对照设计稿的 hover 态"
                     if hovered else "页面 hover 无变化；设计稿也没有声明交互规格")
                    + cursor_note,
            "fix": ""}


# ---------------------------------------------------------------- 采证 + 互判
def _capture_and_compare(settings: Dict, url: str, viewport: Dict, evidence_dir: Path,
                         stamp: str, specs: List[Dict], checks: List[str], limit: int,
                         progress=None) -> Tuple[Dict, List[Dict]]:
    """开浏览器抓线上页面 → 文本锚点量测 → 交互 hover 实测。"""
    online: Dict = {"ok": False, "error": "", "url": url, "final_url": "", "title": "",
                    "screenshot": "", "blank": False, "chars": 0, "settled_ms": 0,
                    "login": "", "console_errors": []}
    items: List[Dict] = []
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:                                    # noqa: BLE001
        online["error"] = f"playwright 未安装：{e}"
        return online, items

    cfg = settings.get("playwright") or {}
    headless = bool(cfg.get("headless", True))
    pl = settings.get("pagelogin") or {}
    creds = ((str(pl.get("email") or "").strip(), str(pl.get("password") or "").strip())
             if pl.get("enabled") else ("", ""))
    profile = Path(evidence_dir) / "_uiwalk_profile"
    profile.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + DEADLINE_SECONDS

    try:
        with sync_playwright() as p:
            try:
                ctx = p.chromium.launch_persistent_context(
                    user_data_dir=str(profile), headless=headless,
                    viewport={"width": viewport["width"], "height": viewport["height"]},
                    args=["--disable-blink-features=AutomationControlled"])
            except Exception as e:                            # noqa: BLE001
                online["error"] = f"浏览器启动失败：{e}"
                return online, items
            try:
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                page.set_default_timeout(15000)
                console_errors: List[str] = []
                page_errors: List[str] = []
                http_errors: List[str] = []
                doc_status = 0
                page.on("console", lambda m: console_errors.append(str(m.text)[:300])
                        if getattr(m, "type", "") in ("error", "warning") else None)
                page.on("pageerror", lambda e: page_errors.append(str(e)[:300]))
                page.on("response", lambda r: http_errors.append(f"{r.status} {r.url[:120]}")
                        if r.status >= 400 and len(http_errors) < 8 else None)
                try:
                    login_note = ""
                    nav = page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    doc_status = int(getattr(nav, "status", 0) or 0)
                    try:
                        page.wait_for_load_state("networkidle", timeout=8000)
                    except Exception:                         # noqa: BLE001
                        pass
                    online["title"] = page.title()
                    online["final_url"] = page.url
                    login_note = ""
                    if _looks_like_login(page.url):
                        login_note = _try_login(page, creds)
                        if login_note == "已代填登录":
                            try:
                                page.wait_for_load_state("networkidle", timeout=10000)
                            except Exception:                 # noqa: BLE001
                                pass
                            online["title"] = page.title()
                            online["final_url"] = page.url
                    online["login"] = login_note or "沿用持久 profile 的登录态"

                    # SPA 首屏挂载是异步的：等「可见文本连续两轮不再增长」才截图
                    blank = _safe_blank(page)
                    stable = 0
                    settled_ms = 0
                    for _ in range(_SETTLE_MAX_POLLS):
                        if time.time() > deadline:
                            break
                        page.wait_for_timeout(_SETTLE_POLL_MS)
                        settled_ms += _SETTLE_POLL_MS
                        cur = _safe_blank(page)
                        cur_chars = int(cur.get("chars") or 0)
                        if cur_chars > int(blank.get("chars") or 0):
                            blank = cur
                        stable = stable + 1 if cur_chars == int(blank.get("chars") or 0) else 0
                        if stable >= 2 and (cur_chars >= 20 or settled_ms >= _SETTLE_MIN_MS):
                            break

                    shot = Path(evidence_dir) / f"uiwalk_online_{stamp}.png"
                    page.screenshot(path=str(shot), full_page=False)
                    chars = int(blank.get("chars") or 0)
                    online.update({
                        "ok": True, "screenshot": str(shot), "chars": chars,
                        "blank": chars < 20, "settled_ms": settled_ms,
                        "console_errors": (console_errors + page_errors)[:12],
                        "http_errors": http_errors,
                    })
                    # 环境挂了 / 跳登录墙：截证据图，但**不**把错误页当线上画面去比对
                    online["error"] = _diagnose_online(
                        url, online["final_url"], online["title"],
                        str(blank.get("text") or ""), doc_status, http_errors, login_note)
                    if online["error"]:
                        return online, items

                    # ---- 样式比对：文本锚点 → 页面计算样式
                    # 设计稿里可能有一整个画布（上百条文本）：先全部在页面上找，
                    # **命中的才算走查项**（按设计稿顺序取前 limit 条）；命中的不够时
                    # 补少数几条「找不到 → 无法判断」，避免把无关屏的文本塞满清单。
                    if KIND_STYLE in checks and specs and not online["blank"]:
                        if progress:
                            progress("样式比对", f"{len(specs)} 个文本锚点")
                        measured = {}
                        try:
                            measured = page.evaluate(
                                _TEXT_PROBE_JS, [s["text"] for s in specs]) or {}
                        except Exception as e:            # noqa: BLE001
                            online.setdefault("notes", []).append(
                                f"页面样式读取失败：{type(e).__name__}")
                        scope = str(online.get("title") or "").strip() or "线上页面"
                        matched = [s for s in specs if measured.get(s["text"])]
                        missing = [s for s in specs if not measured.get(s["text"])]
                        chosen = matched[:limit]
                        if len(chosen) < limit and missing:
                            chosen += missing[:min(MAX_MISSING_ITEMS, limit - len(chosen))]
                        for spec in chosen:
                            got = measured.get(spec["text"])
                            where = f"{scope} / 文本「{spec['text']}」 · 样式"
                            items.append(_compare_text(spec, got, where, viewport))
                        online["text_matched"] = len(matched)
                        online["text_total"] = len(specs)
                        if not matched:
                            online.setdefault("notes", []).append(
                                "页面上找不到任何与设计稿文本一致的元素："
                                "设计稿节点可能不是这个页面（链接里的 node-id 要对准该屏），"
                                "或页面/设计稿文案不一致。")
                    elif KIND_STYLE in checks and specs and online["blank"]:
                        scope = str(online.get("title") or "").strip() or "线上页面"
                        for spec in specs[:limit]:
                            items.append(_compare_text(spec, None,
                                                       f"{scope} / 文本「{spec['text']}」 · 样式",
                                                       viewport))
                        for it in items:
                            it["note"] = "页面空白（可见文本不足 20 字符），无法比对"

                    # ---- 交互核验：可点击元素 hover 实测（不点击）
                    if KIND_INTERACTION in checks and not online["blank"]:
                        if progress:
                            progress("交互核验", "可点击元素 hover 实测")
                        try:
                            cands = page.evaluate(_INTERACTIVE_JS) or []
                        except Exception:                 # noqa: BLE001
                            cands = []
                        spec_by_text = {s["text"]: s for s in specs}
                        scope = str(online.get("title") or "").strip() or "线上页面"
                        for c in cands[:MAX_INTERACTIONS]:
                            before = c.get("state") or {}
                            after: Dict = {}
                            try:
                                page.mouse.move(2, 2)
                                page.wait_for_timeout(60)
                                page.mouse.move(float(c.get("x") or 0) + float(c.get("w") or 0) / 2,
                                                float(c.get("y") or 0) + float(c.get("h") or 0) / 2)
                                page.wait_for_timeout(320)
                                after = page.evaluate(_STATE_JS, c.get("idx")) or {}
                            except Exception:             # noqa: BLE001
                                after = {}
                            c["hover_changes"] = _state_change(before, after)
                            label = str(c.get("text") or "").strip()
                            spec = None
                            for text, s in spec_by_text.items():
                                if label and (text == label or text in label or label in text):
                                    spec = s
                                    break
                            kind_name = "列表行" if c.get("kind") == "row" else "可点击元素"
                            where = f"{scope} / {kind_name}「{label[:16]}」 · 交互"
                            items.append(_compare_interaction(c, spec, where, viewport))
                except Exception as e:                     # noqa: BLE001
                    # 跳转登录页时上下文销毁是常见竞态：优先报出真实环境原因
                    diag = _diagnose_online(url, page.url, "", "", doc_status,
                                            http_errors, login_note)
                    online["error"] = diag or f"打开线上页面失败：{type(e).__name__}: {e}"
            finally:
                try:
                    ctx.close()
                except Exception:                              # noqa: BLE001
                    pass
    except Exception as e:                                     # noqa: BLE001
        online["error"] = f"浏览器会话失败：{type(e).__name__}: {e}"
    return online, items


# ---------------------------------------------------------------- 主流程
def _finalize(report: Dict) -> Dict:
    items = report.get("items") or []
    # id 在 kind 内各自连续（S1..Sn / I1..Im），编号 no 按整张清单连续（01..）：
    # 与原型（样式 S* / 交互 I*，清单按 01、02… 编）一致。
    counters = {KIND_STYLE: 0, KIND_INTERACTION: 0}
    for i, it in enumerate(items, 1):
        k = it.get("kind") if it.get("kind") in counters else KIND_STYLE
        counters[k] += 1
        it["id"] = f"{'S' if k == KIND_STYLE else 'I'}{counters[k]}"
        it["no"] = f"{i:02d}"
        it.setdefault("ignored", False)
    counts = {"total": len(items), STATUS_OK: 0, STATUS_BAD: 0, STATUS_NA: 0}
    for it in items:
        st = it.get("status") if it.get("status") in counts else STATUS_NA
        counts[st] += 1
    report["counts"] = counts
    if not report.get("error") and not items:
        report["notes"].append("没有可判定的走查项：设计稿里没有可对齐的短文本节点，"
                               "页面上也没有可交互元素。")
    return report


def run(ctx: Dict, settings: Dict, progress=None, evidence_dir: Optional[Path] = None) -> Dict:
    """执行一次 UI 走查，返回可直接落盘的报告 dict。"""
    t0 = time.time()
    url = normalize_url(str(ctx.get("url") or ""), settings)
    figma_url = str(ctx.get("figma_url") or "").strip()
    scope = str(ctx.get("scope") or "").strip()[:80]
    viewport = parse_viewport(ctx.get("viewport") or DEFAULT_VIEWPORT)
    checks = normalize_checks(ctx.get("checks"))
    try:
        limit = max(1, min(int(ctx.get("limit") or 12), MAX_TEXT_ITEMS))
    except (TypeError, ValueError):
        limit = 12
    if not url:
        raise UiWalkError("请填写线上页面地址")
    if not figma_url:
        raise UiWalkError("请填写 Figma 设计稿链接")

    evidence = Path(evidence_dir or (settings.get("playwright") or {}).get("screenshot_dir")
                    or (Path.cwd() / "screenshots"))
    evidence.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    started = datetime.now().isoformat(timespec="seconds")

    report: Dict = {
        "id": f"uiwalk-{stamp}", "task": "uiwalk", "label": "UI 走查",
        "created": started, "duration_ms": 0, "scope": scope,
        "url": url, "figma_url": figma_url, "viewport": viewport, "checks": checks,
        "design": {}, "online": {}, "items": [], "counts": {}, "notes": [],
        "error": "", "summary": "",
    }

    if progress:
        progress("读取设计稿", figma_url[:100])
    design = _design_specs(settings, figma_url, evidence, stamp)
    report["design"] = {
        "ok": design["ok"], "note": design["note"], "file_name": design["file_name"],
        "node_name": design["node_name"], "node_id": design["node_id"],
        "text_count": len(design["texts"]), "image": design["image"],
        "image_note": design["image_note"],
    }
    report["notes"].append(design["note"])
    if design["image_note"] and not design["image"]:
        report["notes"].append(design["image_note"])

    if progress:
        progress("打开页面", url[:100])
    online, items = _capture_and_compare(settings, url, viewport, evidence, stamp,
                                         design["texts"], checks, limit, progress)
    report["online"] = {
        "ok": online["ok"], "error": online["error"], "url": url,
        "final_url": online.get("final_url", ""), "title": online.get("title", ""),
        "screenshot": online.get("screenshot", ""), "blank": online.get("blank", False),
        "chars": online.get("chars", 0), "settled_ms": online.get("settled_ms", 0),
        "login": online.get("login", ""), "console_errors": online.get("console_errors", []),
        "http_errors": online.get("http_errors", []),
    }
    if online.get("error"):
        report["error"] = online["error"]
        report["notes"].append(online["error"])
    elif online.get("blank"):
        report["notes"].append(
            f"线上页面空白（可见文本仅 {online.get('chars', 0)} 字符）："
            f"落在 {online.get('final_url') or url}，标题「{online.get('title') or '-'}」。"
            "常见原因：路由不是真实页面路径，或该浏览器 profile 没有登录态。")
    for line in online.get("notes") or []:
        report["notes"].append(line)

    report["items"] = items
    report["notes"].extend(CALIBER_NOTES)

    # 上一轮的证据截图清掉（只留本轮生成的）：截图目录已经很大，别越堆越多
    keep = {Path(p).name for p in (design.get("image"), online.get("screenshot")) if p}
    _prune_evidence(evidence, keep)

    _finalize(report)
    counts = report["counts"]
    report["duration_ms"] = int((time.time() - t0) * 1000)
    report["summary"] = (f"走查 {counts['total']} 项：一致 {counts[STATUS_OK]}，"
                         f"偏差 {counts[STATUS_BAD]}，无法判断 {counts[STATUS_NA]}")
    return report


def _prune_evidence(evidence_dir: Path, keep: set) -> int:
    """删掉上一轮 uiwalk 的截图（保留本轮 keep 里的）；返回删除个数。"""
    removed = 0
    try:
        for p in Path(evidence_dir).glob("uiwalk_*.png"):
            if p.name in keep:
                continue
            try:
                p.unlink()
                removed += 1
            except OSError:
                pass
    except Exception:                                         # noqa: BLE001
        pass
    return removed


# ---------------------------------------------------------------- 报告存取
def report_dir(base_dir: Path) -> Path:
    """报告目录：ARTIFACT_DIR/uiwalk（独立子目录，不混进 ArtifactStore 的 *.json 列表）。"""
    return Path(base_dir) / "uiwalk"


def save_report(report: Dict, ui_dir: Path) -> Path:
    d = Path(ui_dir)
    d.mkdir(parents=True, exist_ok=True)
    target = d / "last.json"
    tmp = d / "last.json.tmp"
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, target)
    return target


def load_latest(ui_dir: Path) -> Optional[Dict]:
    f = Path(ui_dir) / "last.json"
    if not f.is_file():
        return None
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:                                         # noqa: BLE001
        return None


def set_ignored(report: Dict, item_id: str, ignored: bool) -> bool:
    """把某条走查项标记为忽略 / 取消忽略（原地改 report）。返回是否找到了该条。"""
    for it in report.get("items") or []:
        if str(it.get("id") or "") == str(item_id or ""):
            it["ignored"] = bool(ignored)
            return True
    return False


# ---------------------------------------------------------------- 导出 Markdown
def _shot_url(path: str) -> str:
    name = Path(str(path or "")).name
    return f"/screenshots/{name}" if name else ""


def export_markdown(report: Dict) -> str:
    """把一份报告导成 Markdown（判定表 + 口径 + 证据图链接）。"""
    counts = report.get("counts") or {}
    vp = report.get("viewport") or {}
    lines: List[str] = []
    title = report.get("scope") or (report.get("online") or {}).get("title") or "线上页面"
    lines.append(f"# UI 走查报告 · {title}")
    lines.append("")
    lines.append(f"- 线上页面：{report.get('url') or '-'}")
    if report.get("figma_url"):
        d = report.get("design") or {}
        lines.append(f"- Figma 设计稿：{report['figma_url']}"
                     + (f"（{d.get('file_name') or ''} / {d.get('node_name') or ''}"
                        f" · node {d.get('node_id') or '-'}）" if d.get("ok") else ""))
    lines.append(f"- 视口：{vp.get('width', '?')}×{vp.get('height', '?')}")
    lines.append(f"- 走查时间：{report.get('created') or '-'} · 耗时 "
                 f"{(report.get('duration_ms') or 0) / 1000:.1f}s")
    lines.append(f"- 汇总：{counts.get('total', 0)} 项 · 一致 {counts.get(STATUS_OK, 0)} · "
                 f"偏差 {counts.get(STATUS_BAD, 0)} · 无法判断 {counts.get(STATUS_NA, 0)}")
    if report.get("error"):
        lines.append(f"- 错误：{report['error']}")
    lines.append("")

    shots = []
    d = report.get("design") or {}
    o = report.get("online") or {}
    if d.get("image"):
        shots.append(f"设计稿：![设计稿]({_shot_url(d['image'])})")
    if o.get("screenshot"):
        shots.append(f"线上截图：![线上截图]({_shot_url(o['screenshot'])})")
    if shots:
        lines.extend(shots)
        lines.append("")

    lines.append("| # | 类型 | 走查项 | 状态 | 设计 | 线上实测 | 差值 | 说明 |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for it in report.get("items") or []:
        st = STATUS_LABELS.get(it.get("status"), it.get("status") or "")
        if it.get("ignored"):
            st += "（已忽略）"
        cells = [str(it.get("no") or ""), KIND_LABELS.get(it.get("kind"), it.get("kind") or ""),
                 str(it.get("name") or ""), st, str(it.get("design") or "—"),
                 str(it.get("actual") or "—"), str(it.get("delta") or "—"),
                 str(it.get("note") or "") + (f"｜建议：{it.get('fix')}" if it.get("fix") else "")]
        cells = [c.replace("|", "\\|").replace("\n", " ") for c in cells]
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")

    notes = report.get("notes") or []
    if notes:
        lines.append("## 口径与说明")
        lines.append("")
        for n in notes:
            lines.append(f"- {n}")
        lines.append("")
    return "\n".join(lines) + "\n"