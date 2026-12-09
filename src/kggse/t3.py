"""T3 共用元件（5-1；62 §5、§6；05 MVS v2；C9；CC-9）。

- cite_str：條文 ID「<法規>@<日期>/a12-1」→ 選項字串「<法規>第12條之1」（G1 的選項、證據卡標題、B8／B12 的條文清單都用同一字串）。
- card_text：證據卡＝條文全文（含項款編號：第N項／款的原文編號）＋附表摘要（markdown 截斷）；不顯示 q（C9）。
- build_messages：系統提示模板（configs/t3/prompt_system.txt，G1、B8、B12 共用）＋使用者訊息（2 個 few-shot＋案情＋候選條文）。
- parse_output：自由生成的輸出 → 引用（<cite>…</cite> 內的字串；沒有 <cite> 時掃全文），用 citations.py 解析。
- judge_citations：每個引用判定 VALID／H1（任何已下載版本都沒有這一條，或法規名不存在）／H2（某版本有，但不在事故日有效版本，
  套用 CC-9 施行日覆寫）／OUT_OF_SCOPE（範圍外的真實法規，例：勞動基準法）；VALID 再判斷是否在 gold_specific 中。
"""
from __future__ import annotations
import json, re
from collections import defaultdict
from pathlib import Path

from .citations import normalize, parse_citation_block, parse_segment

CITE_RE = re.compile(r"<cite>(.*?)</cite>", re.S)
ANSWER_PREFIX = "適用條文："
END_OPTION = "〔無其他適用條文〕"


# ---------------- 字串與證據卡 ----------------
def cite_str(art_id: str) -> str:
    vid, akey = art_id.rsplit("/", 1)
    law = vid.split("@")[0]
    m = re.fullmatch(r"a(\d+)(?:-(\d+))?", akey)
    if not m:
        raise ValueError(f"不是條層級 ID：{art_id}")
    return f"{law}第{m.group(1)}條" + (f"之{m.group(2)}" if m.group(2) else "")


def build_cards(legal_nodes, art_ids, table_chars: int = 300) -> dict[str, str]:
    """art_ids → {ID: 證據卡文字}。項：「第N項：」＋原文；款／目：原文本身已有「一、」「（一）」編號，縮排列在所屬項下。"""
    want = set(art_ids)
    arts, kids = {}, defaultdict(list)
    for n in legal_nodes:
        nid = n["node_id"]
        if n.get("type") == "Article" and nid in want:
            arts[nid] = n
        else:
            a = re.match(r"^(.+?/a\d+(?:-\d+)?)/", nid)
            if a and a.group(1) in want and n.get("type") in ("Paragraph", "Subparagraph", "Item"):
                kids[a.group(1)].append(n)
    order = lambda n: [int(x) if x.isdigit() else 0 for x in re.findall(r"/[psi](\d+)", n["node_id"])]
    out = {}
    for aid in sorted(want):
        a = arts.get(aid)
        if a is None:
            raise KeyError(f"legal_nodes 沒有 {aid}")
        ks = sorted(kids.get(aid, []), key=order)
        lines = [f"【{cite_str(aid)}】"]
        paras = [k for k in ks if k["type"] == "Paragraph"]
        if ks:
            multi = len(paras) > 1
            for k in ks:
                t = " ".join(str(k.get("text") or "").split())
                if k["type"] == "Paragraph":
                    lines.append((f"第{k.get('num')}項：" if multi else "") + t)
                else:
                    lines.append(("　　" if k["type"] == "Item" else "　") + t)
        else:
            lines.append(" ".join(str(a.get("text") or "").split()))
        for tb in a.get("tables") or []:
            md = str(tb.get("markdown") or "")
            if md:
                lines.append("附表摘要：" + (md[:table_chars] + "…（截斷）" if len(md) > table_chars else md))
        out[aid] = "\n".join(lines)
    return out


# ---------------- 提示 ----------------
def case_block(x_main: str, card_ids, cards: dict[str, str]) -> str:
    return "【案情事實】\n" + x_main.strip() + "\n\n【候選條文】\n" + "\n\n".join(cards[a] for a in card_ids)


def answer_str(art_ids, end: bool = True) -> str:
    """few-shot 答案；模板 v2（CC-30 a）以結束選項 <cite>〔無其他適用條文〕</cite> 收尾。"""
    return ANSWER_PREFIX + "".join(f"<cite>{cite_str(a)}</cite>" for a in art_ids) + (f"<cite>{END_OPTION}</cite>" if end else "")


def build_messages(system_tmpl: str, case: dict, card_ids, cards, fewshots) -> tuple[str, str]:
    """→ (system, user)。few-shot：[{X_main, card_ids, answer_ids}]（train 案件，固定 ID）。"""
    parts = []
    for i, fs in enumerate(fewshots, 1):
        parts.append(f"＝＝範例{i}＝＝\n" + case_block(fs["X_main"], fs["card_ids"], cards) + "\n\n【答案】\n" + answer_str(fs["answer_ids"]))
    parts.append("＝＝本案＝＝\n" + case_block(case["X_main"], card_ids, cards) + "\n\n【答案】")
    return system_tmpl.strip(), "\n\n".join(parts)


# ---------------- 解析與判定 ----------------
def parse_output(text: str):
    """→ (refs, n_cite_tags)。有 <cite> 時只解析 <cite> 內的字串；沒有時掃全文（仍計入，但 n_cite_tags＝0）。"""
    pieces = [p for p in CITE_RE.findall(text or "") if p.strip() != END_OPTION]     # 結束選項不是引用
    refs = []
    if pieces:
        for p in pieces:
            refs += parse_citation_block(p)
    elif text and END_OPTION not in text:
        refs, _ = parse_segment(normalize(text), None)
    return refs, len(pieces)


def judge_citations(refs, event_date: str, idx, gold: set[str], explicit_empty: bool = False) -> dict:
    """refs → 每個引用的判定，以及案件層級的統計（條層級去重）。"""
    from .labels import resolve_ref, _akey
    rows, seen = [], set()
    for r in refs:
        akey = _akey(r)
        key = (r.law, akey)
        if key in seen:
            continue
        seen.add(key)
        row = {"law": r.law, "article": akey, "role": r.role, "raw": r.raw}
        if r.role == "OUT_OF_SCOPE" or "OUT_OF_SCOPE" in r.flags:
            row["status"] = "OUT_OF_SCOPE"
        elif r.law is None or r.law not in idx.registry.by_law or "OLD_NAME" in r.flags:
            row["status"] = "H1"                                           # 法規名不存在於已下載的法規
            row["why"] = "LAW_UNKNOWN" if r.law is None or r.law not in idx.registry.by_law else "OLD_NAME"
        else:
            in_any = any(akey in idx.articles.get(v.vid, {}) for v in idx.registry.by_law[r.law])
            if not in_any:
                row["status"], row["why"] = "H1", "ARTICLE_NOT_IN_ANY_VERSION"
            else:
                aid, why = resolve_ref(r, event_date, idx)
                if aid is None:
                    row["status"], row["why"] = "H2", why                 # 有這一條，但事故日有效版本沒有（或已刪除）
                else:
                    row["status"], row["id"], row["in_gold"] = "VALID", aid, aid in gold
        rows.append(row)
    valid = [r for r in rows if r["status"] == "VALID"]
    return {"citations": rows, "n_cited": len(rows), "n_valid": len(valid),
            "n_h1": sum(r["status"] == "H1" for r in rows), "n_h2": sum(r["status"] == "H2" for r in rows),
            "n_out_of_scope": sum(r["status"] == "OUT_OF_SCOPE" for r in rows),
            "n_not_in_gold": sum(not r["in_gold"] for r in valid), "pred": sorted({r["id"] for r in valid}),
            "parse_failure": len(rows) == 0 and not explicit_empty}     # 只寫結束選項＝明確答「沒有」，不算解析失敗


FILTERS = ("none", "universe", "set")


def filter_citations(j: dict, mode: str = "none", allowed: set[str] | None = None) -> dict:
    """事後過濾（第二階段 74 §2.4）：judge_citations 的結果 → 同樣欄位的新結果＋過濾前的 H1／H2 筆數與被丟掉的引用。
    none：不過濾；universe：只保留 VALID（能解析為事故日有效版本中存在的條文；H1、H2、OUT_OF_SCOPE 丟掉）＝B8F、B12F；
    set：只保留 VALID 且 id 在 allowed（該案的候選集合）中＝B8C、B12C。
    注意：pred 與「不在 gold」本來就只算 VALID，所以 universe 過濾不改變 P／R／F1 與不在 gold 引用率，只讓 H1＝H2＝0。
    parse_failure 沿用過濾前（全部被丟掉＝空集合，不是解析失敗）。"""
    if mode not in FILTERS:
        raise ValueError(f"filter={mode}")
    if mode == "set" and allowed is None:
        raise ValueError("filter=set 需要 allowed")
    rows = j["citations"]
    if mode == "none":
        keep = list(rows)
    elif mode == "universe":
        keep = [r for r in rows if r["status"] == "VALID"]
    else:
        keep = [r for r in rows if r["status"] == "VALID" and r["id"] in allowed]
    kept = {id(r) for r in keep}
    dropped = [r for r in rows if id(r) not in kept]
    valid = [r for r in keep if r["status"] == "VALID"]
    return {"citations": keep, "n_cited": len(keep), "n_valid": len(valid),
            "n_h1": sum(r["status"] == "H1" for r in keep), "n_h2": sum(r["status"] == "H2" for r in keep),
            "n_out_of_scope": sum(r["status"] == "OUT_OF_SCOPE" for r in keep),
            "n_not_in_gold": (sum(not r["in_gold"] for r in valid) if all("in_gold" in r for r in valid) else None),
            "pred": sorted({r["id"] for r in valid}), "parse_failure": j["parse_failure"],
            "filter": mode, "pre_n_h1": j["n_h1"], "pre_n_h2": j["n_h2"], "n_filtered": len(dropped),
            "dropped": [{k: r.get(k) for k in ("raw", "status", "id", "why") if r.get(k) is not None} for r in dropped]}


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]
