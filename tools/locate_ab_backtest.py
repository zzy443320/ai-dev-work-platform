# -*- coding: utf-8 -*-
"""离线 A/B 回测：定位窗口里到底有没有「真凶文件」。

## 判据从哪来（重要，别把结论看高）

没有人工标注的 ground truth 可用，本脚本用 **模型在 locate_miss 提案里自己点名的
文件** 当判据：那些 `root_cause` 写着「真正的改动点 packages/…/xxx.vue 未提供」
的路径，就是它当时想读却读不到的文件。这个判据是**下限**——它只能验证「新取数
能不能把模型自己都认出来的缺失文件补进窗口」，不能证明补进来的就是最终正确改法。

## 三组对照（同一套 analyzer，只换输入）

  A 基线：title + description（旧口径，业务词典关闭）
  B 新取数：title + desc_rich + 评论区，业务词典开启
  C +识图：在 B 上加截图识图文字

用法：
    python tools/locate_ab_backtest.py            # A/B（不调视觉模型，快）
    python tools/locate_ab_backtest.py --vision   # 额外跑 C（调视觉模型，慢）
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts import analyzer as az  # noqa: E402
from scripts import postmortem as pm  # noqa: E402
from scripts.ones_fetcher import OnesClient  # noqa: E402
from scripts.ticket_vision import TicketVision, terms_text  # noqa: E402

CACHE = PROJECT_ROOT / ".scratch" / "ones_meta_cache.json"
VCACHE = PROJECT_ROOT / ".scratch" / "vision_cache.json"
_FILE_RE = re.compile(r"[\w./-]+\.(?:vue|tsx?|jsx?|less|scss)")
# 「模型自己说缺什么」的句式标记；只从这些句子里取文件，避免把「已提供但不对」
# 的文件当成真凶（那会把结论算反）。
_MISS_MARKERS = ("未提供", "没有提供", "未在", "不在窗口", "缺失", "真正",
                 "应为", "应在", "未包含", "不含任何", "才是", "需查看", "需要看",
                 "未出现")


def _load(p: Path, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def truth_files(record: dict) -> list[str]:
    """判据：模型在提案里**点名要看的文件**。

    优先用 `analysis.locate_retry` 里机器写下的「点名文件 A, B」——那是
    `_model_hints` 解析出来的原话，最干净；拿不到时回退到 `root_cause` 里
    「未提供/真正的改动点/应为」这类句子中出现的路径。
    """
    ana = record.get("analysis") or {}
    out: list[str] = []
    retry = str(ana.get("locate_retry") or "")
    m = re.search(r"点名文件\s*([^；;]*)", retry)
    if m:
        for p in _FILE_RE.findall(m.group(1)):
            p = p.strip().lstrip("./")
            if p not in out:
                out.append(p)
    if out:
        return out
    for key in ("root_cause", "explanation"):
        for clause in re.split(r"[。；;\n]", str(ana.get(key) or "")):
            if not any(mk in clause for mk in _MISS_MARKERS):
                continue
            for p in _FILE_RE.findall(clause):
                p = p.strip().lstrip("./")
                if p not in out:
                    out.append(p)
    return out


def windows(repo: str, defect: dict, text: str, biz: bool) -> set[str]:
    """复现 analyze() 在调模型之前做的定位步骤，返回读取窗口里的文件。"""
    saved = az._BIZ_ALIASES
    if not biz:
        az._BIZ_ALIASES = ()
    try:
        a = az.DefectAnalyzer(repo, None)
        kws, ptoks = a._extract_keywords(text)
        kws, _drop = a._drop_high_freq_keywords(kws)
        a._wants_validation = any(
            t in text.lower() for t in ("必填", "校验", "required", "validate"))
        a._side_hint = az._side_hint_of(text)
        a._stack_files = az.extract_stack_paths(text)
        sus = a._scan_repo(kws, ptoks)
        phrases = a._extract_phrases(text)
        extra: list[str] = []
        if biz:
            title = str(defect.get("title") or "")
            extra += [t for terms, _ in az._BIZ_ALIASES for t in terms
                      if len(t) >= 3 and t in title]
            extra += [str(t) for t in ((defect.get("screen_terms") or {})
                                       .get("ui_text") or []) if 2 <= len(str(t)) <= 24]
        if extra:
            phrases = az._dedupe(list(phrases) + extra)[:12]
        hits = a._content_scan(phrases)
        if hits:
            for rel, info in a._key_refs_scan(hits).items():
                hits.setdefault(rel, info)
            top = list(hits)[:4]
            sus = top + [f for f in sus if f not in top]
        if a._stack_files:
            sus = [f for f in a._stack_files if f not in sus] + sus
        snips, _meta = a._read_contexts(sus, kws)
        return set(snips)
    finally:
        az._BIZ_ALIASES = saved


def main() -> int:
    cfg = json.loads((PROJECT_ROOT / "ui_settings.json").read_text(encoding="utf-8"))
    repo = cfg["repo"]["path"]
    with_vision = "--vision" in sys.argv
    meta_cache = _load(CACHE, {})
    vcache = _load(VCACHE, {})

    ones_cfg = cfg["ones"]
    client = OnesClient(base_url=ones_cfg["base_url"],
                        team_uuid=ones_cfg.get("team_uuid", ""),
                        email=ones_cfg.get("email", ""),
                        password=ones_cfg.get("password", ""), token="")
    vision = TicketVision(cfg["ai"])

    cases = []
    for f in sorted((PROJECT_ROOT / "proposals").glob("*.json")):
        rec = json.loads(f.read_text(encoding="utf-8"))
        if pm.classify(rec)["class"] != "locate_miss":
            continue
        truth = truth_files(rec)
        if not truth:
            continue
        cases.append((f.name, rec, truth))

    print(f"locate_miss 且有「模型点名文件」的案例：{len(cases)} 条\n")
    rows = []
    for name, rec, truth in cases:
        d = dict(rec["defect"])
        num = str(d.get("number") or "")
        cached = meta_cache.get(num) or {}
        d["uuid"] = cached.get("uuid") or d.get("id") or ""
        # 评论/识图：走缓存，缺了就现拉（只读）
        try:
            client._info_cache.clear()
            client._disc_cache.clear()
            client.enrich_defect(d)
        except Exception as e:                                # noqa: BLE001
            print(f"  [{num}] 取数失败：{e}")
        if with_vision and num not in vcache:
            try:
                items = client.fetch_attachments(d.get("uuid") or "")
                import base64
                payloads = [{"mime": it["content_type"], "tag": "工单截图",
                             "data_uri": f"data:{it['content_type']};base64,"
                                         + base64.b64encode(it["data"]).decode()}
                            for it in items[:2]]
                got = vision.terms(d, payloads) if payloads else {}
                vcache[num] = {"terms": got, "note": vision.last_note}
                VCACHE.write_text(json.dumps(vcache, ensure_ascii=False, indent=1),
                                  encoding="utf-8")
            except Exception as e:                            # noqa: BLE001
                vcache[num] = {"terms": {}, "note": f"失败：{e}"}
        if with_vision:
            terms = (vcache.get(num) or {}).get("terms") or {}
            d["screen_terms"] = terms
            d["screen_terms_text"] = terms_text(terms)

        title = str(d.get("title") or "")
        desc_old = az.strip_html(d.get("description") or "")
        desc_rich = az.strip_html(d.get("description_rich") or d.get("description") or "")
        cmt = d.get("comments_text") or ""
        screen = ""
        if with_vision:
            st = d.get("screen_terms") or {}
            screen = "、".join(str(x) for k in ("ui_text", "errors", "idents")
                              for x in (st.get(k) or []))

        t_a = f"{title}\n{desc_old}"
        t_b = f"{title}\n{desc_rich}" + (f"\n{cmt}" if cmt else "")
        t_c = t_b + (f"\n{screen}" if screen else "")

        w_a = windows(repo, d, t_a, biz=False)
        w_b = windows(repo, d, t_b, biz=True)
        w_c = windows(repo, d, t_c, biz=True) if with_vision else set()

        def hit(w, truth=truth):
            return [t for t in truth if t in w]

        rows.append({
            "num": num, "name": name, "truth": truth,
            "a": hit(w_a), "b": hit(w_b), "c": hit(w_c),
            "cmt": len(d.get("comments") or []),
            "img": len((d.get("screen_terms") or {}).get("ui_text") or []),
        })
        print(f"#{num} {title[:38]}")
        print(f"   真凶候选({len(truth)}): {truth[0] if truth else '-'}")
        print(f"   A={'HIT' if rows[-1]['a'] else 'miss'}  "
              f"B={'HIT' if rows[-1]['b'] else 'miss'}"
              + (f"  C={'HIT' if rows[-1]['c'] else 'miss'}" if with_vision else "")
              + f"   (评论 {rows[-1]['cmt']} 条, 识图词 {rows[-1]['img']} 条)")

    n = len(rows) or 1
    print("\n===== 汇总 =====")
    print(f"  案例数            : {len(rows)}")
    print(f"  A 基线命中        : {sum(1 for r in rows if r['a'])}/{n}")
    print(f"  B 新取数命中      : {sum(1 for r in rows if r['b'])}/{n}")
    if with_vision:
        print(f"  C +识图命中       : {sum(1 for r in rows if r['c'])}/{n}")
    gain = [r["num"] for r in rows if r["b"] and not r["a"]]
    lose = [r["num"] for r in rows if r["a"] and not r["b"]]
    print(f"  B 相比 A 新增命中 : {len(gain)} 条 {gain}")
    print(f"  B 相比 A 丢掉的   : {len(lose)} 条 {lose}")
    print("\n注：判据是「模型自己点名的缺失文件」，属下限口径；"
          "命中 = 该文件进了读取窗口，不等于补丁就一定对。")
    out = PROJECT_ROOT / ".scratch" / "locate_ab_result.json"
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n明细已落 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())