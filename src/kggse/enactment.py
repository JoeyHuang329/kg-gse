"""從法規的「施行條」抽出個別條文的施行日（DECISIONS R4-11）。

施行條通常是最後一條，例：
    本規則修正條文，除中華民國一百零七年三月十四日修正發布之第二條附表一編號四…自一百零七年七月一日施行；
    一百十四年四月十一日修正發布之第二條附表一編號十五…及附表二自一百十六年一月一日施行外，自發布日施行。
或不帶修正日的單句：
    本規則除第五條、第六條第二項至第四項…自中華民國一百十六年七月一日施行，及第二條附表一…自一百十七年一月一日施行外，自一百十五年七月一日施行。

方法（規則式；抽不出或模糊的不猜，列入 `ambiguous`）：
1. 在最後幾條中找含「施行」的條（施行條）；逐項（paragraph）→ 逐句（。）→ 逐子句（；）切開。
2. 子句開頭若有「<日期>修正發布之」→ 這是第 <日期> 次修正的子句；沒有則是 generic 子句。
3. 「本版本自己的子句」＝修正日等於本版本 amended_on 的子句；若整條都沒有任何帶修正日的子句，就用 generic 子句（只收絕對日期）。
   帶修正日的子句存在、但沒有一個等於本版本修正日 → 本版本沒有另定施行日（found=False），不套用其他次修正的子句。
4. 子句內每個「自 <日期> 施行」是一個動作；動作之前、上一個動作之後的文字是它的範圍：
   範圍內有「第 N 條（之 M）」（含「至」連接的範圍）→ 那些條文在該日施行；範圍內沒有條號（例「外，」「本規則」）→ 基準日（base）。
   範圍內的條號後面緊接項／款／目／附表／編號 → partial（只有該條的一部分尚未施行）。
5. 日期：絕對（中華民國一百十六年一月一日／116年1月1日）、「發布日／公布日」＝該子句的修正日、
   「發布後 N 年／月／日」＝該子句修正日起算（子句沒有修正日 → 基準不明，列 ambiguous）。
"""
from __future__ import annotations
import calendar
import datetime as dt
import re

from .citations import cn2int

_CN = "零〇○一二三四五六七八九十百千"
_N = rf"[0-9{_CN}]+"
DATE_RE = re.compile(rf"(?:中華民國)?(?P<y>{_N})年(?P<m>{_N})月(?P<d>{_N})日")
MARK_RE = re.compile(rf"(?:中華民國)?(?P<y>{_N})年(?P<m>{_N})月(?P<d>{_N})日(?:修正|訂定|制定)(?:發布|公布)?之?")
ACTION_RE = re.compile(r"自([^自施]{1,60}?)施行")
ART_RE = re.compile(rf"第(?P<a>{_N})條(?:之(?P<s>{_N}))?(?:至第(?P<b>{_N})條(?:之(?P<bs>{_N}))?)?")
PARTIAL_RE = re.compile(rf"^\s*(?:第{_N}(?:項|款|目)|附表|附圖|編號|但書)")
REL_RE = re.compile(rf"(?:本[^，。；發公]{{1,4}})?(?:發布|公布)後(?P<n>{_N})(?P<u>個月|年|日|月)")


def _num(s: str) -> int:
    s = s.replace("○", "〇")
    return int(s) if s.isdigit() else cn2int(s)


def date_to_iso(m: re.Match) -> str | None:
    try:
        y, mo, d = _num(m.group("y")), _num(m.group("m")), _num(m.group("d"))
        return f"{y + 1911:04d}-{mo:02d}-{d:02d}"
    except Exception:  # noqa: BLE001
        return None


def add_months(iso: str, n: int) -> str:
    y, m, d = map(int, iso.split("-"))
    t = y * 12 + (m - 1) + n
    y2, m2 = divmod(t, 12)
    m2 += 1
    d2 = min(d, calendar.monthrange(y2, m2)[1])
    return f"{y2:04d}-{m2:02d}-{d2:02d}"


def _key(a: int, sub: int | None) -> str:
    return f"a{a}" + (f"-{sub}" if sub else "")


def _expand_range(k1: str, k2: str, order: list[str]) -> list[str] | None:
    if k1 in order and k2 in order and order.index(k1) <= order.index(k2):
        return order[order.index(k1): order.index(k2) + 1]
    return None


def _article_paragraph_texts(a: dict) -> list[str]:
    paras = a.get("paragraphs") or []
    out = []
    for p in paras:
        t = p.get("text", "") + "".join(c.get("text", "") for c in p.get("children", []))
        out.append(re.sub(r"\s+", "", t))
    if not out:
        out = [re.sub(r"\s+", "", a.get("text_flat") or a.get("text") or "")]
    return out


def find_enact_article(articles: list[dict]) -> dict | None:
    """最後 3 條中最後一個含「施行」且以「自…施行」句型出現的條。"""
    for a in reversed(articles[-3:]):
        if not a.get("deleted") and ACTION_RE.search(re.sub(r"\s+", "", a.get("text_flat") or a.get("text") or "")):
            return a
    return None


def _parse_clause(text: str, amend_iso: str | None, order: list[str]) -> tuple[dict, list[dict], dict]:
    """一個子句 → (article_dates, ambiguous, base)。text 已去空白，不含修正日標記之前的部分。"""
    art_dates: dict[str, dict] = {}
    amb: list[dict] = []
    base: dict = {}
    pos = 0
    if "另定" in text or "定之" in text:
        amb.append({"clause": text[:100], "reason": "另定施行日期（由主管機關／行政院定之）"})
    for am in ACTION_RE.finditer(text):
        scope, expr = text[pos:am.start()], am.group(1)
        pos = am.end()
        # 日期
        dm = DATE_RE.search(expr)
        rm = REL_RE.search(expr)
        kind, iso = None, None
        if dm:
            kind, iso = "date", date_to_iso(dm)
        elif re.search(r"(?:發布|公布)日", expr):
            kind, iso = "promulgation", amend_iso
        elif rm:
            kind = "relative"
            if amend_iso:
                n, u = _num(rm.group("n")), rm.group("u")
                if u == "年":
                    iso = add_months(amend_iso, 12 * n)
                elif u in ("個月", "月"):
                    iso = add_months(amend_iso, n)
                else:
                    iso = (dt.date.fromisoformat(amend_iso) + dt.timedelta(days=n)).isoformat()
        else:
            amb.append({"clause": (scope + am.group(0))[:100], "reason": f"看不懂的施行日表達：{expr}"})
            continue
        # 範圍
        arts = []
        for m in ART_RE.finditer(scope):
            a = _num(m.group("a"))
            sub = _num(m.group("s")) if m.group("s") else None
            k1 = _key(a, sub)
            if m.group("b"):
                k2 = _key(_num(m.group("b")), _num(m.group("bs")) if m.group("bs") else None)
                ks = _expand_range(k1, k2, order)
                if ks is None:
                    amb.append({"clause": scope[:100], "reason": f"條號範圍 {k1}~{k2} 不在本版本"})
                    continue
            else:
                ks = [k1]
            partial = bool(PARTIAL_RE.match(scope[m.end():m.end() + 14])) and not m.group("b")
            for k in ks:
                arts.append((k, partial))
        if arts:
            if iso is None:
                amb.append({"clause": (scope + am.group(0))[:100],
                            "reason": "施行日需要修正發布日當基準，但該子句沒有帶修正日" if kind == "relative" else "日期解析失敗"})
                continue
            for k, partial in arts:
                if k not in order:
                    amb.append({"clause": scope[:100], "reason": f"{k} 不在本版本條文內"})
                    continue
                prev = art_dates.get(k)
                art_dates[k] = {"effective_from": iso, "partial": partial and not (prev and not prev["partial"]),
                                "clause": (scope + am.group(0))[-120:]}
        else:
            if iso is None and kind == "relative":
                amb.append({"clause": (scope + am.group(0))[:100], "reason": "發布後 N 期間，但沒有修正日當基準"})
                continue
            base = {"kind": kind, "date": iso, "expr": expr}
    return art_dates, amb, base


def parse_enactment(articles: list[dict], own_amended_on: str | None) -> dict:
    """回傳 {found, enact_article, own_amend_date, base, article_dates, ambiguous, note}。"""
    order = [a["key"] for a in articles]
    ea = find_enact_article(articles)
    res = {"found": False, "enact_article": ea["key"] if ea else None, "own_amend_date": own_amended_on,
           "base": {}, "basis": None, "article_dates": {}, "ambiguous": [], "note": ""}
    if not ea:
        res["note"] = "找不到施行條"
        return res
    clauses: list[tuple[str | None, str]] = []          # (子句修正日 or None, 去掉標記前綴的文字)
    for ptxt in _article_paragraph_texts(ea):
        for sent in ptxt.split("。"):
            if "施行" not in sent:
                continue
            for sub in sent.split("；"):
                m = MARK_RE.search(sub)
                if m:
                    clauses.append((date_to_iso(m), sub[m.end():]))
                else:
                    clauses.append((None, sub))
    dated = [c for c in clauses if c[0]]
    if dated:
        own = [c for c in dated if c[0] == own_amended_on]
        res["basis"] = "dated"
        if not own:
            res["note"] = "施行條有帶修正日的子句，但沒有一個等於本版本修正日；視為本版本沒有另定條文施行日"
            return res
    else:
        own = [c for c in clauses if c[0] is None]
        res["basis"] = "generic"        # 沒有帶修正日的子句：可能是首次發布版的施行條（base 日期可能早於本版本）
    res["found"] = bool(own)
    for amend, txt in own:
        ad, amb, base = _parse_clause(txt, amend if amend else None, order)
        res["article_dates"].update(ad)
        res["ambiguous"] += amb
        if base:
            res["base"] = base
    return res


def article_effective(enact: dict | None, key: str, version_eff: str, as_of: str) -> dict:
    """某條的施行日：條文層級子句 > 基準日（僅當它晚於 as_of）> 版本施行日。"""
    enact = enact or {}
    ad = (enact.get("article_dates") or {}).get(key)
    if ad:
        return {"effective_from": ad["effective_from"], "source": "enact_clause_article", "partial": ad["partial"],
                "not_yet_effective": ad["effective_from"] > as_of, "clause": ad.get("clause", "")}
    b = (enact.get("base") or {})
    if b.get("kind") == "date" and b.get("date") and b["date"] > as_of:
        return {"effective_from": b["date"], "source": "enact_clause_base", "partial": False,
                "not_yet_effective": True, "clause": b.get("expr", "")}
    return {"effective_from": version_eff, "source": "version", "partial": False,
            "not_yet_effective": version_eff > as_of, "clause": ""}
