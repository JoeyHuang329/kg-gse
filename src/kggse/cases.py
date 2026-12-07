"""職災報告 PDF → 案件切分與段落結構化（多格式）。

已知格式：
- FORMAT_A「一～八」：職安署 103–107 年彙編、臺中市／高雄市等地方勞檢單案報告。
    一、行業分類 二、災害類型 三、媒介物 四、罹災情形 五、發生經過 六、原因分析 七、災害防止對策 八、現場示意圖或照片
    對策句後面通常有括號引用（「X 暨 職業安全衛生法 Y」）。
- FORMAT_C「一、災害發生經過 二、肇災原因 三、防災對策」：職安署職災案例宣導的單案摘要；多半沒有條號（同 B 只推 silver）。
- FORMAT_B「壹～肆」：職安署 110 年重大職業災害案例彙編等。
    壹、案情摘要 貳、肇災原因 參、防災對策 肆、照片說明
    防災對策是條文改寫，**沒有條號** → 只能經 citation_verify.infer_silver 推 silver 標籤（只進訓練）。
新格式請先用 scripts/inventory.py 找出樣本，再在 FORMATS 加一組規則與對應測試。
"""
from __future__ import annotations
import re
from collections import Counter
from dataclasses import dataclass, field

from .textnorm import norm_text

FORMATS = {
    "A": {   # 段落標題變體（行業分類／種類／別、災害發生經過…）；序號後容許「、」「.」「,」與空白（NFKC 後）
        "start": r"一\s*[、.,，]\s*行\s*業\s*(?:行\s*業\s*)*(?:分\s*類|種\s*類|別)",   # 「行業」重複：文字層疊字
        "sections": [
            ("industry", r"一\s*[、.,，]\s*行\s*業\s*(?:行\s*業\s*)*(?:分\s*類|種\s*類|別)"),
            ("accident_type", r"二\s*[、.,，]\s*災\s*害\s*(?:類\s*型|類\s*別|種\s*類)"),
            ("medium", r"三\s*[、.,，]\s*媒\s*介\s*物"),
            ("casualty", r"四\s*[、.,，]\s*罹\s*災\s*情\s*形"),
            ("narrative", r"五\s*[、.,，]\s*(?:災\s*害|事\s*故)?\s*(?:發\s*生)?\s*經\s*過"),
            ("causes", r"六\s*[、.,，]\s*(?:災\s*害|事\s*故)?\s*原\s*因\s*(?:分\s*析)?"),
            ("countermeasures", r"七\s*[、.,，]\s*(?:災\s*害)?\s*(?:防\s*止|防\s*災|預\s*防)\s*對\s*策"),
            ("photos", r"八\s*[、.,，]\s*(?:現\s*場)?\s*(?:示\s*意\s*圖|照\s*片|相\s*片)"),
        ],
    },
    "C": {   # 職安署「職災案例宣導／重大職業災害案例分享」單案格式：一、災害發生經過 二、肇災原因 三、防災對策（多半無條號）
        "start": r"一、\s*災害發生經過",
        "sections": [
            ("narrative", r"一、\s*災害發生經過"), ("causes", r"二、\s*肇災原因"), ("countermeasures", r"三、\s*防災對策"),
        ],
    },
    "B": {
        "start": r"壹、\s*案情摘要",
        "sections": [
            ("narrative", r"壹、\s*案情摘要"), ("causes", r"貳、\s*肇災原因"),
            ("countermeasures", r"參、\s*防災對策"), ("photos", r"肆、\s*照片說明"),
        ],
    },
}
_XT = r"(?:[(（]\s*下\s*同\s*[)）])?"   # 「(下同)」可出現在年或月之後
ROC_IN_TEXT = re.compile(r"(?:民國)?\s*(\d{2,3})\s*年\s*" + _XT + r"\s*(\d{1,2})\s*月\s*" + _XT +
                         r"\s*(\d{1,2})\s*(?:日|(?=\s*[,，]))")   # 漏「日」但後接逗號：「105年7月20,高雄市」
# 「延至 3月14日死亡」「送醫後於…」「嗣於…」：日期前的這些字樣表示是後續（死亡）日期，不是事故日
_LATER_PREFIX = re.compile(r"(?:延至|送醫後|送醫|後於|嗣於|嗣後|延至於|至)\s*(?:民國)?\s*$")
# 日期後緊接（同一子句、12 字內）「死亡／不治／身亡」→ 死亡日期（例：「於 114年3月14日 死亡」）
_DEATH_AFTER = re.compile(r"^[^，,。；;]{0,12}?(?:死亡|不治|身亡|過世|逝世)")
_EVENT_VERB = re.compile(r"墜落|跌|感電|被夾|被捲|被撞|倒塌|崩塌|飛落|爆炸|火災|滾落|撞擊|捲入|作業|從事|施工|擔任")
PERIOD_BOUNDARY = "2019-01-01"   # CC-2：依事故日；configs/data.yaml period.boundary
RUNNING_MIN_PAGES = 3            # 同一行出現在 ≥3 頁的頁首／頁尾 → 刪除


def pdf_pages_raw(path: str) -> list[str]:
    """PyMuPDF 一般文字模式，逐頁（未正規化）。不要用 pdftotext -layout：實測會把右側文字插進括號引用。"""
    import pymupdf
    with pymupdf.open(path) as doc:
        return [p.get_text("text") for p in doc]


def pdf_text_raw(path: str) -> str:
    return "\n".join(pdf_pages_raw(path))


def strip_running_lines(pages: list[str], min_pages: int = RUNNING_MIN_PAGES, window: int = 2) -> tuple[list[str], list[str]]:
    """頁首／頁尾：每頁前 window 行與後 window 行中，同一行（去空白後）出現在 ≥ min_pages 頁 → 刪除。
    段落標題（「一、」…「八、」開頭）與純數字頁碼以外的內容才會被考慮；回傳（新頁面、被刪的行）。"""
    if len(pages) < min_pages:
        return pages, []
    def edge(lines):
        idx = [i for i, l in enumerate(lines) if l.strip()]
        return set(idx[:window] + idx[-window:])
    cnt: Counter = Counter()
    for pg in pages:
        lines = pg.split("\n")
        cnt.update({re.sub(r"\s+", "", lines[i]) for i in edge(lines)})
    heading = re.compile(r"^[一二三四五六七八九十壹貳參肆]+[、.,，]")
    run = {k for k, n in cnt.items() if n >= min_pages and k and not heading.match(k)}
    out, removed = [], []
    for pg in pages:
        lines = pg.split("\n")
        e = edge(lines)
        keep = []
        for i, l in enumerate(lines):
            if i in e and re.sub(r"\s+", "", l) in run:
                removed.append(l.strip())
                continue
            keep.append(l)
        out.append("\n".join(keep))
    return out, sorted(set(removed))


def pdf_text(path: str, strip_running: bool = False) -> str:
    """抽取＋正規化（textnorm.norm_text）。strip_running 只用於單案 PDF：彙編的頁緣常是條列與括號引用，
    同一行跨頁重複（例：「(職業安全衛生法第23條第1項)」），刪除會丟內容。"""
    pages = [norm_text(p) for p in pdf_pages_raw(path)]
    if strip_running:
        pages, _ = strip_running_lines(pages)
    return "\n".join(pages)


def detect_format(text: str) -> str | None:
    text = norm_text(text)
    counts = {k: len(re.findall(v["start"], text)) for k, v in FORMATS.items()}
    k = max(counts, key=counts.get)
    return k if counts[k] > 0 else None


def period_of(event_date: str | None, boundary: str = PERIOD_BOUNDARY) -> str | None:
    if not event_date:
        return None
    return "le2018" if event_date < boundary else "ge2019"


@dataclass
class Case:
    source: str                     # 檔案（相對路徑或檔名）
    idx: int
    fmt: str
    title: str
    fields: dict = field(default_factory=dict)
    codes: dict = field(default_factory=dict)
    event_date: str | None = None
    flags: list[str] = field(default_factory=list)
    publisher: str | None = None    # osha／taichung（＝61／62 的 source 欄；由呼叫端設定）
    period: str | None = None       # le2018／ge2019（依事故日，CC-2）
    deaths: int | None = None
    accident_type: str | None = None   # 災害類型名稱（不含代碼）
    agent: str | None = None           # 媒介物名稱（不含代碼）


_SKIP_TITLE = re.compile(r"\d{1,3}|照片說明|.*頁|[\d()（）\s\-－]+|第\s*\d+\s*頁.*")


def _title_before(text: str, pos: int) -> str:
    lines = [l.strip() for l in text[max(0, pos - 200):pos].split("\n") if l.strip()]
    lines = [l for l in lines if not _SKIP_TITLE.fullmatch(l)]
    if not lines:
        return ""
    # FORMAT_B 的案名常斷成兩行（「從事模板物料整理作業」「發生墜落致死職業災害」）
    plain = lambda l: len(l) <= 20 and not re.search(r"[：:。；]|^[一二三四五六七八九十壹貳參肆]+、", l)
    if len(lines) >= 2 and plain(lines[-1]) and plain(lines[-2]):
        return lines[-2] + lines[-1]
    return lines[-1]


def event_date_candidates(narrative: str) -> list[dict]:
    """發生經過中的所有民國日期，標示是否為後續（死亡）日期。"""
    t = narrative or ""
    out = []
    for m in ROC_IN_TEXT.finditer(t):
        y, mo, d = (int(x) for x in m.groups())
        if not (1 <= mo <= 12 and 1 <= d <= 31):
            continue
        before = t[max(0, m.start() - 6):m.start()]
        after = t[m.end():m.end() + 20]
        later = bool(_LATER_PREFIX.search(before))
        death = bool(_DEATH_AFTER.match(after))
        if death and _EVENT_VERB.search(after[:12].split("死亡")[0]):
            death = False   # 「於 X 日 9 時許墜落死亡」：同子句有事故動詞 → 仍是事故日
        out.append({"date": f"{y + 1911:04d}-{mo:02d}-{d:02d}", "pos": m.start(), "later": later or death,
                    "raw": m.group(0).strip()})
    return out


def first_event_date(narrative: str) -> str | None:
    """事故日＝發生經過中第一個「不是後續（延至／送醫後／於…死亡）」的日期；全部都是後續日期 → None。"""
    for c in event_date_candidates(narrative):
        if not c["later"]:
            return c["date"]
    return None


def _code(s: str) -> str | None:
    m = re.search(r"[（(]\s*(\d+)\s*[)）]", s or "")
    return m.group(1) if m else None


def _name(s: str) -> str | None:
    if not s:
        return None
    t = re.sub(r"[（(]\s*\d+\s*[)）]", "", s).strip("：: ")
    return t or None


_CN_NUM = {"一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def parse_deaths(casualty: str) -> int | None:
    t = casualty or ""
    m = re.search(r"死亡\s*(\d+|[一二兩三四五六七八九十])\s*(?:人|名)", t) or re.search(r"(\d+|[一二兩三四五六七八九十])\s*(?:人|名)\s*死亡", t)
    if m:
        v = m.group(1)
        return int(v) if v.isdigit() else _CN_NUM[v]
    if "死亡" in t:
        return 1
    return 0 if t else None


def split_cases(text: str, source: str, fmt: str | None = None, publisher: str | None = None) -> list[Case]:
    text = norm_text(text)
    fmt = fmt or detect_format(text)
    if fmt is None:
        return []
    spec = FORMATS[fmt]
    starts = [m.start() for m in re.finditer(spec["start"], text)]
    sec_re = re.compile("(" + "|".join(p for _, p in spec["sections"]) + ")")
    out = []
    for i, s in enumerate(starts):
        chunk = text[s: starts[i + 1] if i + 1 < len(starts) else len(text)]
        parts = sec_re.split(chunk)
        f = {}
        for j in range(1, len(parts) - 1, 2):
            head, body = parts[j], parts[j + 1]
            key = next(k for k, p in spec["sections"] if re.fullmatch(p, head))
            if key in f:          # 同一段標題第二次出現（例：對策條列中的「五、」不會符合；保險起見保留第一次）
                continue
            f[key] = re.sub(r"\s+", "", body.lstrip("：: "))
        # 下一案的案名會落在本案最後一段尾端，裁掉（以下一案起點前的案名長度估計）
        if i + 1 < len(starts):
            nxt_title = _title_before(text, starts[i + 1])
            last = list(f)[-1] if f else None
            if last and nxt_title and f[last].endswith(re.sub(r"\s+", "", nxt_title)):
                f[last] = f[last][: -len(re.sub(r"\s+", "", nxt_title))]
        codes = {k: _code(f.get(k, "")) for k in ("industry", "accident_type", "medium")}
        ev = first_event_date(f.get("narrative", ""))
        c = Case(source=source, idx=i, fmt=fmt, title=_title_before(text, s), fields=f, codes=codes,
                 event_date=ev, publisher=publisher, period=period_of(ev), deaths=parse_deaths(f.get("casualty", "")),
                 accident_type=_name(f.get("accident_type", "")), agent=_name(f.get("medium", "")))
        cands = event_date_candidates(f.get("narrative", ""))
        if ev is None:
            c.flags.append("NO_EVENT_DATE")
            if cands:
                c.flags.append("ONLY_LATER_DATES")
        elif cands and cands[0]["later"]:
            c.flags.append("EVENT_DATE_SKIPPED_LATER")
        for need in ("narrative", "countermeasures"):
            if need not in f:
                c.flags.append(f"MISSING_{need.upper()}")
        if fmt in ("B", "C") and not re.search(r"第\s*\d+\s*條", f.get("countermeasures", "")):
            c.flags.append("NO_EXPLICIT_CITATIONS")
        out.append(c)
    return out
