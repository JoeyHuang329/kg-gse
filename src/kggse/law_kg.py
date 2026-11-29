"""從條文抽取法規知識圖譜的「細節節點」：數值門檻、用詞定義、公式與變數、內部參照、但書。

這些節點讓圖譜不只是「法規—條—項」的骨架，而是能回答「這條在什麼條件下適用」：
- NumericConstraint：高度二公尺以上、寬度在四十公分以上、未滿十八歲 → (attr?, op, value, unit)
- Term：第 X 條「本標準用詞，定義如下：一、升降路：指……」→ 用詞節點（DEFINES 邊）
- Formula / Variable：「σ = …」「式中，ω：挫曲係數如附表規定」→ 公式節點、變數節點；變數若「如附表」則連到附表（LOOKUP_IN）
- Reference：第 N 條、前條、前項、第 N 項、附表 N → REFERS_TO / CITES_APPENDIX
- Exception：「但……不在此限」「……者，不適用之」→ EXCEPTION（要件判斷時視為反向條件）
全部是規則式（可解釋、可測試）；抽不到的寫進旗標，交人工或 LLM 補。
"""
from __future__ import annotations
import re
import unicodedata
from dataclasses import dataclass

from .citations import cn2int

CN_DIGITS = "零〇○一二三四五六七八九"
_CN_VAL = {c: i for i, c in enumerate("零一二三四五六七八九")} | {"〇": 0, "○": 0}
_NUM = r"(?:\d+(?:[.．]\d+)?|[零〇○一二三四五六七八九十百千]+(?:[．.點][零〇○一二三四五六七八九]+)?)"
UNITS = {  # 單位 → (量綱, 換算到 SI 的倍數)
    "公尺": ("length", 1.0), "米": ("length", 1.0), "m": ("length", 1.0),
    "公分": ("length", 0.01), "cm": ("length", 0.01), "公厘": ("length", 0.001), "mm": ("length", 0.001),
    "公里": ("length", 1000.0),
    "公斤": ("mass", 1.0), "kg": ("mass", 1.0), "公噸": ("mass", 1000.0), "噸": ("mass", 1000.0),
    "伏特": ("voltage", 1.0), "V": ("voltage", 1.0), "安培": ("current", 1.0), "毫安培": ("current", 0.001),
    "分貝": ("sound", 1.0), "dB": ("sound", 1.0), "ppm": ("ppm", 1.0),
    "小時": ("time", 3600.0), "分鐘": ("time", 60.0), "秒": ("time", 1.0), "日": ("time", 86400.0),
    "度": ("degree", 1.0), "人": ("count", 1.0), "歲": ("age", 1.0), "%": ("ratio", 0.01), "％": ("ratio", 0.01),
    "公升": ("volume", 0.001), "立方公尺": ("volume", 1.0), "平方公尺": ("area", 1.0),
}
_UNIT_RE = "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True))
OPS_AFTER = {"以上": ">=", "以下": "<=", "以內": "<="}
OPS_BEFORE = {"未滿": "<", "超過": ">", "逾": ">", "不得少於": ">=", "不得小於": ">=", "不得低於": ">=",
              "不得超過": "<=", "不得大於": "<=", "不得高於": "<=", "不足": "<", "達": ">=", "至少": ">=",
              "大於": ">", "高於": ">", "多於": ">", "小於": "<", "低於": "<", "少於": "<"}
_OPB = "|".join(sorted(map(re.escape, OPS_BEFORE), key=len, reverse=True))
NUM_RE = re.compile(rf"(?P<opb>{_OPB})?\s*(?P<pct>百分之)?(?P<num>{_NUM})\s*(?P<unit>{_UNIT_RE})?(?P<opa>以上|以下|以內)?")


def cn_number(s: str) -> float:
    s = unicodedata.normalize("NFKC", s).replace("點", ".")
    if re.fullmatch(r"\d+(?:\.\d+)?", s):
        return float(s)
    if "." in s or "．" in s:
        a, b = re.split(r"[.．]", s, maxsplit=1)
        ip = cn_number(a) if a else 0.0
        frac = "".join(str(_CN_VAL[c]) for c in b if c in _CN_VAL)
        return float(f"{int(ip)}.{frac}") if frac else ip
    if all(c in _CN_VAL for c in s) and len(s) > 1:      # 逐位讀法：二○一四
        return float("".join(str(_CN_VAL[c]) for c in s))
    return float(cn2int(s))


@dataclass(frozen=True)
class NumericConstraint:
    value: float          # 已換算 SI
    unit: str             # 原單位
    dim: str              # 量綱
    op: str               # >= <= < > = （沒有運算詞時為 "="）
    raw: str

    def key(self) -> tuple:
        return (self.dim, round(self.value, 6))


def extract_numbers(text: str, require_unit: bool = True) -> list[NumericConstraint]:
    t = unicodedata.normalize("NFKC", text)
    out = []
    for m in NUM_RE.finditer(t):
        unit = m.group("unit")
        if m.group("pct"):
            unit = "%"
        if require_unit and not unit:
            continue
        try:
            v = cn_number(m.group("num"))
        except Exception:  # noqa: BLE001
            continue
        dim, mul = UNITS.get(unit, ("none", 1.0)) if unit else ("none", 1.0)
        op = OPS_BEFORE.get(m.group("opb") or "", None) or OPS_AFTER.get(m.group("opa") or "", "=")
        out.append(NumericConstraint(value=v * mul, unit=unit or "", dim=dim, op=op, raw=m.group(0).strip()))
    return out


DEF_HEAD_RE = re.compile(r"(用詞|名詞)[，,]?(其?定義如下|定義如左|意義如下)")
DEF_ITEM_RE = re.compile(r"(?:^|\n)\s*[一二三四五六七八九十]+、\s*(?P<term>[^：:\n]{1,30})[：:]\s*(?:指|係指|謂)?(?P<defn>[^\n]+(?:\n(?![一二三四五六七八九十]+、)[^\n]+)*)")


def extract_definitions(article_text: str) -> list[tuple[str, str]]:
    if not DEF_HEAD_RE.search(article_text):
        return []
    return [(m.group("term").strip(), re.sub(r"\s+", "", m.group("defn"))) for m in DEF_ITEM_RE.finditer(article_text)]


FORMULA_LINE_RE = re.compile(r"^[^\n。]{0,60}[=＝≦≧＜＞<>][^\n]{0,120}$", re.M)
VAR_BLOCK_RE = re.compile(r"(?:式中|其中)[，,：:]?")
_SUBITEM_MARK = re.compile(r"\s*(?:\d+[.、．]|[（(][一二三四五六七八九十\d]+[)）]|[一二三四五六七八九十]+、)")
VAR_DEF_RE = re.compile(r"(?P<sym>[A-Za-zα-ωΑ-Ωσλωηνρτ][A-Za-z0-9α-ω_′'ｉ０-９]{0,6})\s*[：:]\s*(?P<desc>[^\n。；;]+)")


def _subitems_after(rest: str, pos: int) -> str:
    """變數說明以「：」結尾時，把接在後面的子項行（1. 2.／（一）／一、）及其折行續行併入；遇到下一個變數定義、
    項號（`2   …`）或句號結束後的非子項行就停止。"""
    got: list[str] = []
    prev_end = False
    for line in rest[pos:].split("\n")[1:]:
        st = line.strip()
        if not st:
            continue
        if _SUBITEM_MARK.match(line):
            got.append(re.sub(r"\s+", "", st))
            prev_end = st.endswith(("。", ";", "；"))
        elif got and not prev_end and not VAR_DEF_RE.match(st) and not re.match(r"\d+\s{2,}", line):
            got.append(re.sub(r"\s+", "", st))
            prev_end = st.endswith(("。", ";", "；"))
        else:
            break
    return "".join(got)


def _wrapped_after(text: str, pos: int) -> str:
    """變數說明在折行處被截斷（該行沒有句號就換行；移動式起重機 §13 的 Am、An）：把續行併入，直到句號或下一個變數定義／項號／空行。"""
    got: list[str] = []
    for line in text[pos:].split("\n")[1:]:
        st = line.strip()
        if not st or VAR_DEF_RE.match(st) or re.match(r"\d+\s{2,}", line) or _SUBITEM_MARK.match(line) or FORMULA_LINE_RE.match(st):
            break
        got.append(re.sub(r"\s+", "", st))
        if st.endswith(("。", ";", "；")):
            break
    return "".join(got).rstrip("。；;")


@dataclass
class Formula:
    expr: str
    variables: dict          # 符號 → 說明（只含這個算式自己出現的符號）
    lookups: dict            # 符號 → "附表…"（說明中提到附表者）


def symbols_in(expr: str, syms) -> set[str]:
    """算式字串中出現哪些變數符號（最長符號優先；允許緊鄰相乘如 qCA）。"""
    ordered = sorted(syms, key=len, reverse=True)
    found: set[str] = set()
    i = 0
    while i < len(expr):
        for s in ordered:
            if expr.startswith(s, i):
                found.add(s)
                i += len(s)
                break
        else:
            i += 1
    return found


def _block_defs(t: str, start: int, end: int) -> dict:
    out = {}
    cut = t[:end]
    for vm in VAR_DEF_RE.finditer(cut, start):
        sym, desc = vm.group("sym"), vm.group("desc").strip()
        if desc.endswith(":"):      # 「Ｆ：取下列之任一較小值者：」後面的 1. 2. 子項併入說明（吊籠標準 §9、§5）
            desc += _subitems_after(cut, vm.end())
        elif vm.end() < len(cut) and cut[vm.end()] == "\n":      # 說明在折行處沒有句號就換行 → 併入續行
            desc += _wrapped_after(cut, vm.end())
        out[sym] = desc
    return out


def extract_formulas(article_text: str) -> list[Formula]:
    """算式與變數。變數說明在「式」層級：每個算式只收它自己算式字串中出現的符號，說明取自它之後最近的「式中…」區塊
    （區塊到下一個算式行為止）；同一條多個算式共用的變數會重複掛在各自的算式上。"""
    t = unicodedata.normalize("NFKC", article_text)
    lines = t.split("\n")
    offs, o = [], 0
    for l in lines:
        offs.append(o)
        o += len(l) + 1
    exprs: list[tuple[int, str]] = []
    for m in FORMULA_LINE_RE.finditer(t):
        if re.search(r"[A-Za-zα-ωσλωτ]", m.group(0)):
            e = re.sub(r"[,，]?\s*(?:式中|其中)[^\n]*$", "", m.group(0).strip())
            if e:
                exprs.append((m.start(), e))
    # 分數被排成三行（分子／─／分母）：把「─」所在行與上下行合併成 (分子)/(分母)，並標 STACKED_FRACTION
    for i, l in enumerate(lines):
        if "─" in l and 0 < i < len(lines) - 1 and re.search(r"[=＝]", l):
            num, den = lines[i - 1].strip(), lines[i + 1].strip()
            exprs = [(p, e) for p, e in exprs if e != l.strip()]          # 原始半行（帶「─」）已被合併版取代
            exprs.append((offs[i], re.sub(r"─+", f"({num})/({den})", l.strip(), count=1) + "  [STACKED_FRACTION]"))
    blocks = [m.end() for m in VAR_BLOCK_RE.finditer(t)]
    if not exprs and not blocks:
        return []
    if not exprs:                         # 沒有算式行：保留舊行為（佔位算式＋全部區塊的變數）
        vars_ = {}
        for b in blocks[:1]:
            vars_.update(_block_defs(t, b, len(t)))
        lookups = {s: am.group(0) for s, d in vars_.items() if (am := re.search(r"附表[一二三四五六七八九十]*", d))}
        return [Formula(expr="<未偵測到算式行>", variables=vars_, lookups=lookups)]
    exprs.sort(key=lambda x: x[0])
    out = []
    for pos, e in exprs:
        nxt_blocks = [b for b in blocks if b > pos]
        vars_, lookups = {}, {}
        if nxt_blocks:
            b = nxt_blocks[0]
            end = min([p for p, _ in exprs if p > b] + [len(t)])
            defs = _block_defs(t, b, end)
            used = symbols_in(e, defs)
            vars_ = {s: d for s, d in defs.items() if s in used}
            for s, d in vars_.items():
                am = re.search(r"附表[一二三四五六七八九十]*", d)
                if am:
                    lookups[s] = am.group(0)
        out.append(Formula(expr=e, variables=vars_, lookups=lookups))
    return out


REF_RE = re.compile(r"(?P<ref>第\s*(?P<a>[0-9一二三四五六七八九十百]+)\s*條(?:之\s*(?P<s>[0-9一二三四五六七八九十]+))?(?:第\s*(?P<p>[0-9一二三四五六七八九十]+)\s*項)?|前條|前項|前二項|前三項|本條|附表[一二三四五六七八九十]*|附圖[一二三四五六七八九十]*)")
EXTERNAL_LAW_BEFORE = re.compile(r"(法|規則|標準|辦法|細則|準則)$")


_CARRY_GAP = re.compile(r"\s*(?:第\s*[0-9一二三四五六七八九十百]+\s*[款目]\s*)*[、，,及與或暨至]{1,2}\s*")
_SELF_PREFIX_RE = re.compile(r"本(?:規則|標準|辦法|準則|細則|規程|條例)$")
_TARGET_LEFT_STOP = re.compile(r"[，,。；;：:、（）()「」\s]|依據|依|按|準用|並|應|得|與|或|之|於|據|指|除|(?<=[項條款])及")
_NAME_END_RE = re.compile(r"(?:法|規則|標準|辦法|細則|準則|條例)$")
_STRIP_TAIL = re.compile(r"[\s（()）「」，,]+$")


def _is_parent_name(n: str) -> bool:
    """母法名稱：以「法」結尾但不是「…辦法」。"""
    return n.endswith("法") and not n.endswith("辦法")


def _name_before(bs: str, known_laws=None) -> str | None:
    """bs＝「第 N 條」前面的文字（已去尾端括號空白）。回傳法規名稱；已知名稱用最長尾端比對（名稱可含『及』），
    否則取最後一個分隔詞之後、以法／規則／標準／辦法…結尾的字串。"""
    if known_laws:
        hit = [n for n in known_laws if bs.endswith(n)]
        if hit:
            return max(hit, key=len)
    if not _NAME_END_RE.search(bs):
        return None
    cut = 0
    for m in _TARGET_LEFT_STOP.finditer(bs):
        cut = m.end()
    name = re.sub(r"^[及與或並]+", "", bs[cut:])
    return name if len(name) >= 3 else None


_NUMC = r"[0-9一二三四五六七八九十百]+"
_PAR = rf"第\s*(?P<p>{_NUMC})\s*項"
_KUAN = rf"第\s*(?P<k>{_NUMC})\s*款"
_DETAIL_AT = re.compile(rf"\s*(?:{_PAR})?\s*(?:{_KUAN})?")                                  # 緊接在「前條／前項／本條」後的項、款
_KUAN_AT = re.compile(rf"\s*{_KUAN}")                                                         # 緊接在「第 N 條（第 M 項）」後的款
_CONN_DETAIL = re.compile(rf"\s*(?P<c>[、，,及與或暨至])\s*(?:{_PAR})?\s*(?:{_KUAN})?")        # 連接詞＋裸的項／款
_RANGE_GAP = re.compile(r"\s*至\s*")


def _n(x: str) -> int:
    return int(x) if x.isdigit() else cn2int(x)


def extract_refs(article_text: str, self_law: str | None = None, parent_law: str | None = None, known_laws=None) -> list[dict]:
    """參照。kind：
    - internal：無前綴「第 N 條」、或前綴為「本規則／本標準／本辦法／本準則／本細則」（via 記前綴）；
    - external：前面緊接法規名稱（target_law＝已知名稱，否則 None 並以 target_text 記原字串）。
      「本法」＝母法（parent_law；子法中通常是職業安全衛生法，由 resolve_parent_law 從第 1 條判定）：
      parent_law == self_law（母法自己）→ internal；parent_law 未知 → external、target_law=None、via='本法'；
    - relative／appendix：前條、前項、附表…。
    self_law／parent_law／known_laws 都不給時維持舊行為（名稱以法／規則／標準… 結尾就當 external），但「本規則」等自稱仍是 internal。

    細項與範圍（每筆都帶 raw／at）：
    - `kuan`：緊接條號（項）之後的「第 M 款」；relative 的「前項第二款」「前條第一項」「本條第二項」帶 paragraph／kuan。
    - 承接：「第 X 條第 P 項及第 Q 項」「第 P 項第 K 款及第 L 款」→ 另產生 `detail=True` 的參照（沿用前一個條號的條與項）；
      只在以「及、或、與、暨、、、，」連接、中間沒有別的條號時承接。
    - 範圍：「第 X 條至第 Y 條」「第 X 條至前條」→ 起點參照帶 `range_to`（{article, sub}／"前條"），終點參照帶 `range_end=True`（建圖時不重複連）；
      「第 P 項至第 Q 項」「第 K 款至第 L 款」→ `paragraph_to`／`kuan_to`。"""
    out = []
    t = article_text
    prev = None          # 上一個「條號」參照 {d, end（含細項尾巴的結束位置）}，供承接前綴與範圍
    for m in REF_RE.finditer(t):
        ref = m.group("ref")
        if ref.startswith("附表") or ref.startswith("附圖"):
            out.append({"kind": "appendix", "target": ref, "raw": ref, "at": m.start()})
            continue
        if not ref.startswith("第"):
            d = {"kind": "relative", "target": ref}
            end = m.end()
            dm = _DETAIL_AT.match(t, end)
            if dm and (dm.group("p") or dm.group("k")):
                d.update(paragraph=_n(dm.group("p")) if dm.group("p") else None, kuan=_n(dm.group("k")) if dm.group("k") else None)
                end = dm.end()
            if prev is not None and ref == "前條" and _RANGE_GAP.fullmatch(t[prev["end"]:m.start()]):
                prev["d"]["range_to"] = "前條"               # 「第 X 條至前條」
                prev["d"]["raw"] = t[prev["d"]["at"]:end]
                d["range_end"] = True
            d["raw"], d["at"] = t[m.start():end], m.start()
            out.append(d)
            end = _tail_details(t, end, d, out)
            continue
        bs = _STRIP_TAIL.sub("", t[max(0, m.start() - 60):m.start()])
        carried = prev is not None and prev["end"] <= m.start() and _CARRY_GAP.fullmatch(t[prev["end"]:m.start()]) is not None
        a = _n(m.group("a"))
        sub = m.group("s"); par = m.group("p")
        d = {"article": a, "sub": (_n(sub) if sub else None), "paragraph": (_n(par) if par else None)}
        if carried:       # 「本法第二十九條第一項第三款及第三十條…」：第二個條號沿用前一個的法規（不是 internal）
            d.update({k: v for k, v in prev["d"].items() if k in ("kind", "via", "target_law", "target_text")})
            d["carried"] = True
        elif bs.endswith("本法"):
            if parent_law and parent_law == self_law:
                d.update(kind="internal", via="本法")
            else:
                d.update(kind="external", via="本法", target_law=parent_law)
                if parent_law is None:
                    d["target_text"] = "本法"
        elif _SELF_PREFIX_RE.search(bs):
            d.update(kind="internal", via=_SELF_PREFIX_RE.search(bs).group(0))
        elif bs.endswith("同法"):
            d.update(kind="external", via="同法", target_law=None, target_text="同法")
        else:
            name = _name_before(bs, known_laws)
            if name is None:
                if known_laws is None and EXTERNAL_LAW_BEFORE.search(bs[-12:]):    # 舊行為
                    d.update(kind="external", target_law=None, target_text=bs[-12:])
                else:
                    d.update(kind="internal")
            elif self_law and name == self_law:
                d.update(kind="internal", via=name)
            elif name.startswith("本法") and parent_law and known_laws and parent_law + name[2:] in known_laws:
                d.update(kind="external", via="本法" + name[2:], target_law=parent_law + name[2:])     # 本法施行細則
            elif known_laws and name in known_laws:
                d.update(kind="external", target_law=name)
            else:
                d.update(kind="external", target_law=None, target_text=name)
        end = m.end()
        km = _KUAN_AT.match(t, end)
        if km:
            d["kuan"] = _n(km.group("k"))
            end = km.end()
        if prev is not None and _RANGE_GAP.fullmatch(t[prev["end"]:m.start()]) and "range_to" not in prev["d"]:
            prev["d"]["range_to"] = {"article": a, "sub": d["sub"]}      # 「第 X 條至第 Y 條」
            prev["d"]["raw"] = t[prev["d"]["at"]:end]
            d["range_end"] = True
        d["raw"] = t[m.start():end]
        d["at"] = m.start()
        out.append(d)
        end = _tail_details(t, end, d, out)
        prev = {"d": d, "end": end}
    return out


def _tail_details(t: str, pos: int, base: dict, out: list[dict]) -> int:
    """條號（或前條／前項）之後的「及第 Q 項」「、第 L 款」「至第 R 項」：產生承接參照或範圍。回傳消耗到的位置。"""
    last = base
    cur_p, cur_k = base.get("paragraph"), base.get("kuan")
    while True:
        cm = _CONN_DETAIL.match(t, pos)
        if not cm or not (cm.group("p") or cm.group("k")):
            return pos
        p = _n(cm.group("p")) if cm.group("p") else None
        k = _n(cm.group("k")) if cm.group("k") else None
        if cm.group("c") == "至":
            if p is not None and k is None and last.get("kuan") is None:
                last["paragraph_to"] = p
            elif p is None and k is not None:
                last["kuan_to"] = k
            else:                       # 「第一項第二款至第二項第三款」這類跨項範圍：不處理（不產生任何連結）
                return pos
            cur_p = p if p is not None else cur_p
            cur_k = k if k is not None else cur_k
            last["raw"] = t[last["at"]:cm.end()]
            pos = cm.end()
            continue
        unit_start = cm.start("c") + 1
        while unit_start < len(t) and t[unit_start] in " \t　":
            unit_start += 1
        d = {k2: v for k2, v in base.items() if k2 in ("kind", "via", "target_law", "target_text", "article", "sub", "target")}
        d["paragraph"] = p if p is not None else cur_p
        d["kuan"] = k
        d["detail"] = True
        d["raw"], d["at"] = t[unit_start:cm.end()], unit_start
        out.append(d)
        cur_p, cur_k = d["paragraph"], k
        last = d
        pos = cm.end()


def resolve_parent_law(self_law: str, article1_text: str, known_laws=None) -> tuple[str | None, str]:
    """子法的「本法」指哪部法律？只看該法規第 1 條，不憑記憶：
    SELF（法規名稱以「法」結尾＝母法自己）／ABBREV_CLAUSE（「…法（以下簡稱本法）」）／ONLY_NAMED（第 1 條只點名一部「…法」）／
    FIRST_NAMED_AMBIGUOUS（點名多部，取第一部——需人工確認）／UNRESOLVED。"""
    if _is_parent_name(self_law):
        return self_law, "SELF"
    t = re.sub(r"\s+", "", article1_text)
    m = re.search(r"[（(]以下(?:簡)?稱本法[)）]", t)
    if m:
        name = _name_before(_STRIP_TAIL.sub("", t[:m.start()]), known_laws)
        if name:
            return name, "ABBREV_CLAUSE"
    names: list[str] = []
    for r in extract_refs(t, self_law=self_law, parent_law=None, known_laws=known_laws):
        n = r.get("target_law") or r.get("target_text")
        if r["kind"] == "external" and r.get("via") not in ("本法", "同法") and n and _is_parent_name(n) and n not in names:
            names.append(n)
    if len(names) == 1:
        return names[0], "ONLY_NAMED"
    if names:
        return names[0], "FIRST_NAMED_AMBIGUOUS"
    return None, "UNRESOLVED"


EXC_RE = re.compile(r"但(?P<cond>[^。]{2,120}?)(?:者)?[，,]?(?:不在此限|不適用之|得免|免予|從其規定)")


def extract_exceptions(text: str) -> list[str]:
    return [re.sub(r"\s+", "", m.group("cond")) for m in EXC_RE.finditer(text)]
