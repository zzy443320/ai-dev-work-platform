# -*- coding: utf-8 -*-
"""工单截图识图：把「截图里的中文界面文字 / 报错原文」变成定位关键词。

## 为什么值得单独做一步

实测（2026-12，rdmp.authine.cn + 中转站 qwen-max）：51 条真实提案里有 48 条
（94%）的工单带截图，而这些截图此前**一张都没下载过**——旧实现猜
`/task/{uuid}/attachments`，在该部署上是 404。现在能下载了（见
`ones_fetcher.fetch_attachments`），但「拿到图」不等于「用上信息」：定位只看
文本，图放着不读等于没拿。

工单最常见的形态就是「一句话 + 一张截图」（例如 216266「选择协作助理不应该
可以选中自己」）。正文只有中文短语，代码里一个汉字都没有，grep 必然 0 命中；
而截图里往往写着按钮原文、菜单名、报错提示——这些才是能命中 i18n 词条与组件
的定位线索。所以这里让视觉模型只干一件事：**把截图里的可搜索文字抄下来**。

## 三条红线

1. **只抄字，不做诊断**：模型不参与根因推断、不给补丁，避免它用幻觉污染定位；
2. **失败不打断**：没配视觉模型 / 调用失败 / 返回不成 JSON，一律返回空结果并
   留 note，定位照常只用文本跑；
3. **必须可关**：`agent.ticket_vision: off` 即整体关闭（内网无外网、或成本敏感时）。
"""
from __future__ import annotations

import json
import re
from typing import Dict, List, Optional

_SYSTEM = (
    "你是前端缺陷定位助手的「截图转文字」模块。"
    "你的唯一任务是把截图里**能用于代码搜索的文字**原样抄下来，"
    "不做根因分析、不提修改建议、不评价界面好坏。"
)

_PROMPT = """这是一条前端缺陷工单的现场截图（{idx}/{total}）。
工单标题：{title}

请只做「文字提取」，输出严格 JSON（不要任何解释、不要 Markdown 代码块）：
{{
  "ui_text": ["界面上可见的中文按钮/菜单/标签/表单项/提示文案，逐字抄写"],
  "errors": ["截图里的报错提示、toast、日志文字，逐字抄写"],
  "idents": ["可见的英文标识符/字段名/枚举值/路由片段，如 triggerUser、AGENT_CHAT、/agent-workspace"],
  "summary": "一句话说明这张图展示的是哪个页面或哪个状态"
}}

规则：
1. ui_text 必须是**逐字原样**，不要改写、不要翻译、不要补全（「一键筛选」不能写成「筛选」）；
2. 界面上的通用词（确定/取消/关闭/返回/保存）只在它确实是缺陷所在控件时才收；
3. 没有某类内容就给空数组，不要编造；
4. 最多各 12 条，宁可少而准。
"""


def _dedupe(seq: List[str], limit: int) -> List[str]:
    out: List[str] = []
    seen = set()
    for s in seq or []:
        s = str(s or "").strip()
        if not s or s in seen:
            continue
        seen.add(s)
        out.append(s)
        if len(out) >= limit:
            break
    return out


def _parse(text: str) -> Dict[str, object]:
    """从模型原文里抠 JSON。视觉模型常在 JSON 外套一段解释，故取首尾大括号。"""
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", raw).strip()
    obj = None
    try:
        obj = json.loads(raw)
    except Exception:                                        # noqa: BLE001
        i, j = raw.find("{"), raw.rfind("}")
        if 0 <= i < j:
            try:
                obj = json.loads(raw[i:j + 1])
            except Exception:                                # noqa: BLE001
                obj = None
    if not isinstance(obj, dict):
        return {"ui_text": [], "errors": [], "idents": [], "summary": ""}

    def pick(key: str) -> List[str]:
        v = obj.get(key)
        if isinstance(v, str):
            v = [v]
        return _dedupe([str(x) for x in (v or []) if isinstance(x, (str, int))], 12)

    return {
        "ui_text": [t for t in pick("ui_text") if 2 <= len(t) <= 40],
        "errors": pick("errors"),
        "idents": [t for t in pick("idents") if len(t) >= 3],
        "summary": str(obj.get("summary") or "")[:200],
    }


def terms_text(terms: Optional[Dict]) -> str:
    """识图结果 → 一段可并入定位语料的文本（analyzer 用）。"""
    if not terms:
        return ""
    parts: List[str] = []
    ui = terms.get("ui_text") or []
    err = terms.get("errors") or []
    idents = terms.get("idents") or []
    summary = terms.get("summary") or ""
    if summary:
        parts.append(f"页面/状态：{summary}")
    if ui:
        parts.append("界面文字：" + "、".join(ui))
    if err:
        parts.append("报错原文：" + "、".join(err))
    if idents:
        parts.append("可见标识符：" + "、".join(idents))
    return "\n".join(parts)


class TicketVision:
    """工单截图 → 可搜索文字。没有视觉模型时 `enabled()` 为假，静默跳过。"""

    def __init__(self, ai_cfg: Dict, ai_model=None):
        self.ai_cfg = dict(ai_cfg or {})
        self.base_ai = ai_model
        self.last_note = ""
        self.model = str(self.ai_cfg.get("vision_model") or "").strip()
        self._vision_ai = None
        self._failed = False

    def enabled(self) -> bool:
        if self._failed:
            return False
        cfg = self.ai_cfg
        model = self.model or str(cfg.get("model") or "")
        if not model:
            return False
        # 明确的关闭开关优先于一切（内网/成本敏感场景）
        if str(cfg.get("vision", "on")).strip().lower() in ("false", "0", "no", "off"):
            return False
        return True

    def _ai(self):
        if self._vision_ai is None:
            from .ai_model import AIModel
            cfg = dict(self.ai_cfg)
            cfg["model"] = self.model or cfg.get("model")
            # 视觉识别要的是「看得清」，不要求长推理：单独给一份预算，
            # 免得和主模型的推理配额互相打架。
            cfg["max_tokens"] = int(self.ai_cfg.get("vision_max_tokens") or 2000)
            self._vision_ai = AIModel(cfg)
        return self._vision_ai

    def terms(self, defect: Dict, payloads: List[Dict]) -> Dict:
        """识图 → {"ui_text","errors","idents","summary"}。失败返回空结构。"""
        self.last_note = ""
        payloads = [p for p in (payloads or []) if p.get("data_uri")][:3]
        if not payloads:
            return {}
        if not self.enabled():
            self.last_note = "未配置视觉模型，跳过工单截图识图"
            return {}
        ai = self._ai()
        if getattr(ai.cfg, "is_mock", False):
            self.last_note = "Mock 模式，跳过截图识图"
            return {}
        title = str(defect.get("title") or "")[:120]
        merged: Dict[str, List[str]] = {"ui_text": [], "errors": [], "idents": []}
        summary = ""
        used = 0
        for idx, payload in enumerate(payloads, 1):
            prompt = _PROMPT.format(idx=idx, total=len(payloads), title=title)
            res = ai.complete_text(prompt, _SYSTEM, max_tokens=None,
                                   images=[payload])
            if res.get("error"):
                self.last_note = f"识图失败（第 {idx} 张）：{str(res['error'])[:120]}"
                continue
            got = _parse(res.get("text") or "")
            used += 1
            for k, bucket in merged.items():
                bucket.extend(got.get(k) or [])
            summary = summary or str(got.get("summary") or "")
        if not used:
            self._failed = False
            return {}
        out = {
            "ui_text": _dedupe(merged.get("ui_text") or [], 12),
            "errors": _dedupe(merged.get("errors") or [], 8),
            "idents": _dedupe(merged.get("idents") or [], 12),
            "summary": summary,
            "images": used,
            "model": ai.cfg.model,
        }
        n = len(out["ui_text"]) + len(out["errors"]) + len(out["idents"])
        self.last_note = (f"识图 {used} 张，提取 {n} 条可搜索文字"
                          if n else f"识图 {used} 张，但没有提取到可用文字")
        return out