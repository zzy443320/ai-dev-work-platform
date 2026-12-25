"""验收判据（Oracle）、证据归一化与统一结论判定。

这里集中回答两个问题：
1. 这条缺陷「修好了」应该看到什么证据（按缺陷类型给出判据）；
2. 一次运行最终是什么结论 / 为什么没产出补丁（统一成 Outcome，供 UI、
   postmortem、评测使用，不再由「空补丁被 parse_blocks 解析」反推）。
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from .contracts import (
    EvidenceItem,
    FailureKind,
    Oracle,
    Outcome,
    STAGE_JUDGE,
    STAGE_LOCATE,
    STAGE_REPAIR,
)

# 按现象归类的轻量关键词：只影响“建议验收证据/弱证据标记”，不改变修复结论本身
_UI_WORDS = (
    "样式", "间距", "布局", "css", "对齐", "颜色", "宽度", "高度", "位置", "遮挡",
    "错位", "显示异常", "弹窗", "卡片", "边距", "margin", "padding", "font",
    "图标", "滚动", "换行", "溢出", "间距", "空白", "重叠", "响应式",
)
_API_WORDS = (
    "接口", "后端", "请求", "响应", "字段", "返回", "超时", "权限", "鉴权",
    "500", "404", "跨域", "cors", "接口层", "服务端",
)


def _defect_text(defect: Dict, analysis: Dict) -> str:
    d = defect or {}
    a = analysis or {}
    parts = [
        str(d.get("title") or ""),
        str(d.get("description") or d.get("desc") or ""),
        str(a.get("root_cause") or ""),
        str(a.get("category") or ""),
    ]
    return " ".join(parts).lower()


def build_oracle(defect: Dict, analysis: Dict) -> Oracle:
    """按工单现象给出验收判据（先立判据，再修）。"""
    a = analysis or {}
    text = _defect_text(defect, a)
    category = str(a.get("category") or "")
    if a.get("non_frontend") or category == "接口":
        return Oracle(
            kind="api",
            summary="根因在接口/数据/契约面时，必须拿出可核查的接口结构或仓库引用证据，不交猜测补丁。",
            required_evidence=[
                "一次成功的只读接口探测，或仓库内 `路径:行号` 引用",
                "契约护栏通过（请求字段/响应形状有旁证）",
            ],
            weak_evidence=["只有模型口头判断，没有探测或仓库引用"],
        )
    if category == "UI" or any(w in text for w in _UI_WORDS):
        return Oracle(
            kind="ui",
            summary="页面现象类缺陷：要证明现象确实消失（页面复验/布局断言），仅命令全绿不够。",
            required_evidence=[
                "复现用例/布局断言从红转绿，或页面复验判读 gone",
                "验收命令无新增失败（基线红项不算回归）",
            ],
            weak_evidence=[
                "只有 tsc/eslint/单测命令变绿，没有页面或 DOM/CSS 证据",
                "页面不可达、复验未完成（证据缺席）",
            ],
        )
    if any(w in text for w in _API_WORDS):
        return Oracle(
            kind="api",
            summary="疑似接口/数据问题：优先核对请求与响应结构，必要时按后端归因交证据。",
            required_evidence=[
                "接口真实结构探测或仓库内契约引用",
                "复现用例/验收命令无新增失败",
            ],
            weak_evidence=["凭语义推断字段名、用容错代码代替查证"],
        )
    return Oracle(
        kind="logic",
        summary="逻辑缺陷优先用复现用例立判据：先红后绿，且不引入回归。",
        required_evidence=[
            "针对工单现象的复现用例从红转绿（优先）",
            "验收命令无新增失败（基线红项不算回归）",
        ],
        weak_evidence=["只有 lint/tsc 通过，没有能证明缺陷现象消失的判据"],
    )


def _best_attempt(agent: Dict) -> Dict:
    best: Dict = {}
    for a in agent.get("attempts") or []:
        if not isinstance(a, dict) or not a.get("built"):
            continue
        if not best or int(a.get("rank", 0)) > int(best.get("rank", 0)):
            best = a
    return best


def collect_evidence(agent: Optional[Dict], gate: Optional[Dict] = None,
                     verify: Optional[Dict] = None) -> List[Dict]:
    """把现有各阶段的证据归一化成 EvidenceItem 列表（只读，不改变原字段）。"""
    agent = agent or {}
    gate = gate or {}
    verify = verify or {}
    items: List[EvidenceItem] = []

    best = _best_attempt(agent)
    checks = (best.get("checks") or {}) if best else {}
    if not checks:
        for c in gate.get("checks") or []:
            if isinstance(c, dict) and c.get("name"):
                checks = dict(checks)
                checks[c["name"]] = c
    for name, item in (checks or {}).items():
        if not isinstance(item, dict):
            continue
        items.append(EvidenceItem(
            kind=str(item.get("kind") or "command"),
            name=str(name),
            ok=bool(item.get("ok")),
            detail=str(item.get("cmd") or item.get("output_tail") or "")[:300],
            source="agent" if best else "gate",
        ))

    # 本地改动审阅：把「本地改动当作补丁」在沙箱里真跑的结果也归一成证据项
    lr = agent.get("local_review") or {}
    lc = (lr.get("check") or {}) if isinstance(lr, dict) else {}
    for name, item in (lc.get("checks") or {}).items():
        if not isinstance(item, dict):
            continue
        items.append(EvidenceItem(
            kind="local_change_command",
            name=f"本地改动·{name}",
            ok=bool(item.get("ok")),
            detail=str(item.get("cmd") or item.get("output") or "")[:300],
            source="local_change",
        ))
    lpage = lc.get("page_after") or {}
    if isinstance(lpage, dict) and lpage:
        lv = str(lpage.get("verdict") or "")
        items.append(EvidenceItem(
            kind="page",
            name="本地改动页面复验",
            ok=(lv == "gone") if lv else None,
            detail=f"{lpage.get('status') or ''} / {lv or '未判读'}："
                   + str(lpage.get("reason") or lpage.get("evidence") or "")[:240],
            source="local_change",
        ))

    repro = agent.get("repro") or {}
    if isinstance(repro, dict) and repro.get("status") in ("red", "green", "blocked"):
        items.append(EvidenceItem(
            kind="repro",
            name=str(repro.get("path") or "repro"),
            ok=repro.get("status") == "green",
            detail=f"复现用例状态 {repro.get('status')}",
            source="agent",
        ))

    page_after = agent.get("page_after") or {}
    if isinstance(page_after, dict) and page_after:
        verdict = str(page_after.get("verdict") or "")
        status = str(page_after.get("status") or "")
        items.append(EvidenceItem(
            kind="page",
            name="页面复验",
            ok=(verdict == "gone") if verdict else None,
            detail=f"{status} / {verdict or '未判读'}："
                   + str(page_after.get("reason") or page_after.get("evidence") or "")[:240],
            source="agent",
        ))
    if verify:
        items.append(EvidenceItem(
            kind="page_before",
            name="修复前页面现场",
            ok=(str(verify.get("status") or "") in ("ok", "error_visible")),
            detail=f"{verify.get('status') or '-'} route={verify.get('route') or '-'}",
            source="verifier",
        ))

    verdict = agent.get("verdict") or {}
    if isinstance(verdict, dict) and verdict:
        kind = str(verdict.get("kind") or "")
        items.append(EvidenceItem(
            kind="attribution",
            name=kind or "归因",
            ok=bool(verdict.get("verified")) if "verified" in verdict else None,
            detail=str(verdict.get("handoff") or verdict.get("reason") or "")[:240],
            source="agent",
        ))
    return [i.to_dict() for i in items]


def evidence_strength_of(agent: Optional[Dict], oracle: Optional[Oracle] = None) -> str:
    """evidence_strength 只做标注，不改变既有 conclusion/needs_human 契约。"""
    agent = agent or {}
    conclusion = str(agent.get("conclusion") or "")
    if conclusion not in ("verified", "checks_pass"):
        return ""
    repro = (agent.get("repro") or {}).get("status")
    page = str((agent.get("page_after") or {}).get("verdict") or "")
    if repro == "green" or page == "gone":
        return "strong"
    if oracle is not None and oracle.kind in ("ui",):
        return "weak-command-only"
    if oracle is not None and oracle.kind in ("api",) and (agent.get("verdict") or {}).get("kind"):
        return "strong"
    return "command-only"


def _clip(s: object, n: int = 300) -> str:
    t = re.sub(r"\s+", " ", str(s or "")).strip()
    return t if len(t) <= n else t[: n - 1] + "…"


def _agent_notes_text(agent: Dict, limit: int = 400) -> str:
    parts = [str(x) for x in (agent.get("notes") or []) if str(x).strip()]
    if not parts and agent.get("final_summary"):
        parts = [str(agent["final_summary"])]
    return _clip("；".join(parts), limit)


def _patch_failure_errors(agent: Dict) -> List[str]:
    out: List[str] = []
    for a in reversed(agent.get("attempts") or []):
        if isinstance(a, dict) and a.get("errors"):
            out = [str(e) for e in a["errors"] if str(e).strip()]
            if out:
                break
    return out


def judge_outcome(defect: Dict, analysis: Optional[Dict], agent: Optional[Dict],
                  patch: Optional[Dict], *, gate: Optional[Dict] = None,
                  verify: Optional[Dict] = None, oracle: Optional[Oracle] = None,
                  agent_enabled: bool = True, ai_mode: str = "",
                  fallback_used: bool = False) -> Outcome:
    """统一结论判定：补丁是否成功、没成功卡在哪个阶段、给人工看的真实原因。"""
    analysis = analysis or {}
    agent = agent or {}
    patch = patch or {}
    oracle = oracle or build_oracle(defect, analysis)
    has_patch = bool(patch.get("ok"))
    agent_conclusion = str(agent.get("conclusion") or "")
    strength = evidence_strength_of(agent, oracle)
    detail = _agent_notes_text(agent)

    if has_patch:
        kind = {
            "verified": FailureKind.VERIFIED,
            "checks_pass": FailureKind.CHECKS_PASS,
            "unverified": FailureKind.UNVERIFIED,
            "symptom_persists": FailureKind.SYMPTOM_PERSISTS,
            "adapted_pending_backend": FailureKind.ADAPTED_PENDING_BACKEND,
            "cancelled": FailureKind.CANCELLED,
            "error": FailureKind.AGENT_ERROR,
        }.get(agent_conclusion)
        if fallback_used:
            kind = FailureKind.LEGACY_PATCH
        if kind is None:
            kind = FailureKind.LEGACY_PATCH if not agent.get("enabled") else FailureKind.CHECKS_PASS
        summary_map = {
            FailureKind.VERIFIED: "补丁已通过沙箱验证，可以进入人工审批。",
            FailureKind.CHECKS_PASS: "补丁已通过验收命令（未发现基线回归），等待人工审批。",
            FailureKind.UNVERIFIED: "补丁已生成，但仓库没有可运行的验收命令，未经真实验证。",
            FailureKind.SYMPTOM_PERSISTS: "验收命令全绿，但页面复验显示工单现象仍存在，按未修好处理。",
            FailureKind.ADAPTED_PENDING_BACKEND: "前端兼容层已跑绿，根因在上游契约，需后端统一后回收。",
            FailureKind.CANCELLED: "运行被人工停止，已保留此前尝试。",
            FailureKind.AGENT_ERROR: "修复循环异常结束，已保留现有结果。",
            FailureKind.LEGACY_PATCH: (
                "修复循环未产出补丁，使用了定位阶段留下的一次成型候选补丁"
                "（未经沙箱闭环验证，请人工复核）。"
                if fallback_used else
                "补丁已生成（旧链路 / mock 模式，未经 agentic 验证）。"
            ),
        }
        summary = summary_map.get(kind, "补丁已生成，等待人工审批。")
        if kind == FailureKind.CHECKS_PASS and oracle.kind == "ui" and strength == "weak-command-only":
            summary += "注意：这是页面现象类缺陷，当前只有命令级证据，缺少页面/DOM 复验。"
        return Outcome(
            kind=kind,
            stage=STAGE_REPAIR if agent.get("enabled") else STAGE_JUDGE,
            summary=summary,
            detail=detail,
            needs_human=bool(agent.get("needs_human")) if agent.get("enabled") else False,
            has_patch=True,
            errors=[],
            evidence_strength=strength,
            agent_conclusion=agent_conclusion,
            oracle_kind=oracle.kind,
        )

    # ── 没有可应用补丁：按真实发生的事实分类，不再伪造 SEARCH 解析错误 ──
    stage = STAGE_REPAIR
    needs_human = True
    errors: List[str] = []
    detail_full = detail
    summary = ""

    if agent_conclusion in (FailureKind.LOCAL_FIX_VERIFIED, FailureKind.LOCAL_FIX_UNVERIFIED,
                            FailureKind.LOCAL_FIX_INSUFFICIENT):
        kind = agent_conclusion
        stage = STAGE_REPAIR
        needs_human = kind != FailureKind.LOCAL_FIX_VERIFIED
        summary = {
            FailureKind.LOCAL_FIX_VERIFIED:
                "本地的未提交改动已审阅通过：沙箱验证成立（复现用例/页面证据），"
                "模型判断它解决了该缺陷，无需采纳新补丁。",
            FailureKind.LOCAL_FIX_UNVERIFIED:
                "本地的未提交改动已审阅，但沙箱里没有拿到「现象已消失」的强证据"
                "（复现用例红→绿 / 页面判读 gone），结论未验证，请人工确认。",
            FailureKind.LOCAL_FIX_INSUFFICIENT:
                "本地的未提交改动被判定不充分/不正确，且模型没有交出可应用的增量补丁；"
                "请按审阅结论里的遗漏点修改后再重跑。",
        }[kind]
        rv = agent.get("local_review") or {}
        review_summary = str((rv.get("verdict") or {}).get("summary") or "").strip()
        if review_summary:
            summary += f" 审阅结论：{_clip(review_summary, 200)}"
        errors = [summary]
    elif agent_conclusion in (FailureKind.BACKEND_ISSUE, FailureKind.BACKEND_ISSUE_UNVERIFIED):
        kind = agent_conclusion
        v = agent.get("verdict") or {}
        summary = (
            "模型判定根因在后端/接口/数据面，未生成前端补丁。"
            if agent_conclusion == FailureKind.BACKEND_ISSUE
            else "模型判为后端问题，但两次都拿不出可核查证据，需人工核实归因。"
        )
        handoff = _clip(v.get("handoff") or v.get("reason") or "", 240)
        if handoff:
            summary += f" 交接说明：{handoff}"
        errors = [summary]
        stage = STAGE_REPAIR
    elif agent_conclusion == FailureKind.SANDBOX_UNAVAILABLE:
        kind = FailureKind.SANDBOX_UNAVAILABLE
        summary = "沙箱不可用，无法获得任何真实运行结果，本次未生成补丁。"
        errors = [summary] + ([detail] if detail else [])
    elif agent_conclusion == FailureKind.CANCELLED:
        kind = FailureKind.CANCELLED
        summary = "收到停止请求，修复循环在轮次边界收口，未产出可应用补丁。"
        errors = [summary]
        stage = STAGE_REPAIR
    elif agent_conclusion == FailureKind.AGENT_ERROR or (agent.get("enabled") and "error" in str(agent_conclusion)):
        kind = FailureKind.AGENT_ERROR
        summary = "修复循环异常结束，未产出可应用补丁。"
        errors = [summary] + ([detail] if detail else [])
    elif (not agent.get("enabled")) or agent_conclusion == "agent_disabled":
        # 旧一次成型 / mock 模式：补丁确实没构建出来
        stage = STAGE_LOCATE
        if analysis.get("ai_error"):
            kind = FailureKind.MODEL_UNAVAILABLE
            summary = f"定位阶段模型调用失败：{_clip(analysis.get('ai_error'), 200)}"
        elif analysis.get("locate_empty"):
            kind = FailureKind.LOCATE_EMPTY
            summary = "定位阶段没有找到任何嫌疑文件（护栏触发，未让模型盲猜）。"
        elif analysis.get("non_frontend"):
            kind = FailureKind.BACKEND_ISSUE_UNVERIFIED
            needs_human = True
            summary = "模型判断根因不在前端仓库，未生成前端补丁。"
        else:
            kind = FailureKind.LEGACY_NO_PATCH
            parse_errors = [str(e) for e in (analysis.get("parse_errors") or []) if str(e).strip()]
            summary = parse_errors[0] if parse_errors else "旧一次成型链路未生成可用补丁。"
            errors = parse_errors[:3]
        if not errors:
            errors = [summary]
    else:
        attempts = agent.get("attempts") or []
        if attempts:
            stage = STAGE_REPAIR
            last_errors = _patch_failure_errors(agent)
            joined = " ".join(last_errors)
            if "文件不存在" in joined or "越界" in joined:
                kind = FailureKind.PATH_NOT_FOUND
                summary = "模型提交的补丁指向了不存在/越界的文件，补丁未构建。"
            elif any(k in joined for k in ("SEARCH", "匹配", "多处", "整文件", "未匹配")):
                kind = FailureKind.PATCH_REJECTED
                summary = "模型给出了补丁，但 SEARCH/REPLACE 未能按原文件内容匹配，补丁被拒绝。"
            else:
                kind = FailureKind.PATCH_REJECTED
                summary = "模型提交了补丁但未能通过构建/安全校验，未产生可应用改动。"
            errors = last_errors[:4] or [summary]
        else:
            # 0 次补丁尝试：定位窗口 / 轮次预算 / 模型主动认输 是主因
            notes_text = _agent_notes_text(agent, 600)
            if agent_conclusion == "no_patch" and analysis.get("ai_error") \
                    and not agent.get("rounds"):
                kind = FailureKind.MODEL_UNAVAILABLE
                stage = STAGE_LOCATE
                summary = f"模型调用失败，未产出补丁：{_clip(analysis.get('ai_error'), 200)}"
            elif analysis.get("locate_empty"):
                kind = FailureKind.LOCATE_EMPTY
                stage = STAGE_LOCATE
                summary = "定位阶段没有找到嫌疑文件，未产出补丁。"
            elif agent_conclusion == FailureKind.BUDGET_EXHAUSTED:
                kind = FailureKind.BUDGET_EXHAUSTED
                stage = STAGE_REPAIR
                summary = (f"修复预算耗尽（{agent.get('rounds', 0)}/{agent.get('max_rounds', 0)} 轮），"
                           "未产出可应用补丁。")
            elif agent_conclusion in ("not_converged", FailureKind.STALLED, FailureKind.MODEL_GAVE_UP):
                rounds = int(agent.get("rounds") or 0)
                max_rounds = int(agent.get("max_rounds") or 0)
                if agent_conclusion == FailureKind.STALLED or "同一验证结果" in notes_text \
                        or "不收敛" in notes_text:
                    kind = FailureKind.STALLED
                    stage = STAGE_REPAIR
                    summary = "同一验证结果反复出现，判定不收敛，已停止并转人工。"
                elif max_rounds and rounds >= max_rounds:
                    kind = FailureKind.ROUNDS_EXHAUSTED
                    stage = STAGE_LOCATE
                    summary = (f"第 {rounds}/{max_rounds} 轮预算用完，仍未提交任何补丁"
                               "（0 次补丁尝试）。常见原因是定位窗口未覆盖真凶文件，"
                               "或查代码/读文件把轮次耗尽。")
                else:
                    kind = FailureKind.MODEL_GAVE_UP
                    stage = STAGE_LOCATE
                    summary = "模型在查证后主动认输，未提交补丁。"
                if notes_text:
                    summary += f" 模型最后停在：{_clip(notes_text, 260)}"
            elif agent_conclusion == "no_patch":
                kind = FailureKind.NO_PATCH
                stage = STAGE_LOCATE
                parse_errors = [str(e) for e in (analysis.get("parse_errors") or []) if str(e).strip()]
                if parse_errors and any("SEARCH/REPLACE" in e for e in parse_errors):
                    summary = ("模型返回了分析但没有给出可解析的补丁块；定位窗口可能不足："
                               + _clip(parse_errors[0], 200))
                else:
                    summary = "模型没有产出可用补丁（0 次补丁尝试）。"
            else:
                kind = FailureKind.NO_PATCH
                stage = STAGE_LOCATE
                summary = "未生成可应用补丁（0 次补丁尝试）。"
            if notes_text:
                detail_full = detail_full or notes_text
            errors = [summary]
    if not summary:
        summary = "未生成可应用补丁。"
    if not errors:
        errors = [summary]
    return Outcome(
        kind=kind,
        stage=stage,
        summary=summary,
        detail=detail_full,
        needs_human=needs_human,
        has_patch=False,
        errors=errors,
        evidence_strength=strength,
        agent_conclusion=agent_conclusion,
        oracle_kind=oracle.kind,
    )
