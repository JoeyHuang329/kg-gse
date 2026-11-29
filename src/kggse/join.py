"""事故母體（公開網）× 處分紀錄（違反法規）× 案例報告 的實體連結。

處分紀錄（OSHA「違反勞動法令事業單位（雇主）查詢系統」職安法部分、「職場重大災害檢查訊息」、地方政府公布名單）
的典型欄位：縣市、公告日期、處分日期、處分字號、事業單位（負責人）、違反法規法條、違反法規內容、罰鍰、職業災害之發生地點。
一個事故 → 多列（依違反法條分列）。

連結規則（可解釋）：
1. 名稱：NFKC、去括號內負責人、統一「股份有限公司／有限公司／企業社／工程行」等後綴 → rapidfuzz token_set_ratio ≥ 90；
   事業單位被遮蔽（○○、**）時名稱不可用，只能靠 2–4。
2. 時間：處分日期 ∈ [發生日期, 發生日期 + max_lag_days]（移送司法者可能很久；預設 3 年）。
3. 地區：縣市一致（若兩邊都有）。
4. 地點：「職業災害之發生地點」vs 場所／地址／工程名稱 的 partial_ratio（加分、不必要）。
得分最高且唯一者 → MATCHED；多個同分 → AMBIGUOUS；沒有 → UNMATCHED。全部結果寫檔供人工抽查。
"""
from __future__ import annotations
import re, unicodedata
from dataclasses import dataclass
from datetime import date

SUFFIXES = ["股份有限公司", "有限公司", "企業有限公司", "企業社", "工程行", "工程有限公司", "實業", "公司"]
MASK_RE = re.compile(r"[○〇O]{1,3}|\*{2,}|＊{2,}")


def norm_org(name: str) -> str:
    s = unicodedata.normalize("NFKC", name or "")
    s = re.sub(r"[（(][^）)]*[）)]", "", s)          # 去負責人、分公司說明
    s = re.sub(r"\s+", "", s)
    for suf in sorted(SUFFIXES, key=len, reverse=True):
        if s.endswith(suf) and len(s) > len(suf) + 1:
            s = s[: -len(suf)]
            break
    return s


def is_masked(name: str) -> bool:
    return bool(MASK_RE.search(name or ""))


def _d(s: str | None) -> date | None:
    if not s:
        return None
    s = unicodedata.normalize("NFKC", s).replace("/", "-").replace(".", "-")
    m = re.fullmatch(r"(\d{2,3})-(\d{1,2})-(\d{1,2})", s)          # 民國 115-10-28
    if m:
        return date(int(m.group(1)) + 1911, int(m.group(2)), int(m.group(3)))
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        return date(*map(int, m.groups()))
    m = re.fullmatch(r"(\d{3})(\d{2})(\d{2})", s)                   # 1151028
    if m:
        return date(int(m.group(1)) + 1911, int(m.group(2)), int(m.group(3)))
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", s)
    if m:
        return date(*map(int, m.groups()))
    return None


@dataclass
class JoinResult:
    frame_id: str
    status: str                  # MATCHED / AMBIGUOUS / UNMATCHED / MASKED_NO_NAME
    penalty_ids: list
    score: float
    notes: str = ""


def join_frame_penalties(frame: list[dict], penalties: list[dict], max_lag_days: int = 1100,
                         name_tau: float = 90.0) -> list[JoinResult]:
    """frame: [{frame_id, org_name, event_date, county, site_text}]；penalties: [{pen_id, org_name, decision_date, county, place}]
    （欄位先由各來源的轉換器整理成這個形狀）。"""
    from rapidfuzz import fuzz
    pidx = {}
    for p in penalties:
        pidx.setdefault(norm_org(p["org_name"])[:2], []).append(p)
    out = []
    for f in frame:
        ed = _d(f.get("event_date"))
        if is_masked(f.get("org_name", "")) or not f.get("org_name"):
            out.append(JoinResult(f["frame_id"], "MASKED_NO_NAME", [], 0.0, "名稱遮蔽，需以地點與日期人工比對"))
            continue
        fn = norm_org(f["org_name"])
        cands = []
        for p in pidx.get(fn[:2], []):
            ns = fuzz.token_set_ratio(fn, norm_org(p["org_name"]))
            if ns < name_tau:
                continue
            dd = _d(p.get("decision_date"))
            if ed and dd and not (0 <= (dd - ed).days <= max_lag_days):
                continue
            if f.get("county") and p.get("county") and f["county"] != p["county"]:
                continue
            loc = fuzz.partial_ratio(f.get("site_text", ""), p.get("place", "")) if f.get("site_text") and p.get("place") else 0
            cands.append((ns + 0.2 * loc, p))
        if not cands:
            out.append(JoinResult(f["frame_id"], "UNMATCHED", [], 0.0))
            continue
        best = max(s for s, _ in cands)
        top = [p for s, p in cands if s >= best - 1e-9]
        # 同一事故的多列處分（不同法條）有相同的處分字號或同一天處分 → 視為同一組
        groups = {(p.get("doc_no") or p.get("decision_date")) for p in top}
        status = "MATCHED" if len(groups) == 1 else "AMBIGUOUS"
        ids = [p["pen_id"] for s, p in cands if (p.get("doc_no") or p.get("decision_date")) in groups and s >= best - 5]
        out.append(JoinResult(f["frame_id"], status, ids, round(best, 2)))
    return out
