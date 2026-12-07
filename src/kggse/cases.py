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
    # 段落標題：編號（一、…八、）可省略；省略時必須在行首且後接冒號（避免本文中的同名字樣被當成段落）。
    # 序號後容許「、」「.」「,」與空白；標題後容許「（分類號碼）」之類的括號註記（臺中市寫法）。
    "A": {
        "start": None,      # 由 _a_heading("industry") 填入
        "sections": [],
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
_N = "[一二三四五六七八九十]"   # 原文常誤編號（「三、災害類型」「八、災害防止對策」「九、媒介物」）→ 編號一律不限
_A_NAMES = [   # (欄位, 編號, 標題本體)；變體取自 104–115 年 PDF 實際出現的寫法（含錯字）
    ("industry", _N, r"行\s*業\s*(?:行\s*業\s*)*(?:分\s*類|種\s*類|行\s*類|別)"),     # 「行業行業…」疊字、「行業行類」
    ("accident_type", _N, r"(?:災\s*害|職\s*災)\s*(?:類\s*型|類\s*別|種\s*類)"),
    ("medium", _N, r"(?:災\s*害\s*)?媒\s*介\s*物"),
    ("casualty", _N, r"罹\s*災\s*情\s*[形況]"),
    ("narrative", _N, r"(?:災\s*害|事\s*故)?\s*(?:發\s*生)?\s*經\s*過"),
    ("causes", _N, r"(?:災\s*害|事\s*故)?\s*原\s*因\s*(?:分\s*析)?"),
    ("countermeasures", _N, r"(?:(?:災\s*[害敗]\s*)*(?:防\s*止|防\s*災|預\s*防|防\s*治)\s*對\s*[策筞]"
                            r"|依\s*\S{0,6}?法\s*令\s*應\s*辦\s*理\s*事\s*項)"),
    ("photos", _N, r"(?:現\s*場|災\s*害)?\s*(?:示\s*意(?:\s*圖)?(?:\s*[或及、]\s*(?:照\s*片|相\s*片))?|照\s*片|相\s*片)"),
]
_NOTE = r"(?:\s*[(（][^()（）\n]{1,8}[)）])?"   # 「（分類號碼）」


def _a_heading(num: str, body: str) -> str:
    numbered = rf"{num}\s*[、.,，]\s*{body}{_NOTE}"
    bare = rf"(?<![^\n])[ \t]*{body}{_NOTE}(?=[ \t]*[:：])"     # 省略編號：行首＋冒號
    return rf"(?:{numbered}|{bare})"


FORMATS["A"]["sections"] = [(k, _a_heading(n, b)) for k, n, b in _A_NAMES]
FORMATS["A"]["start"] = FORMATS["A"]["sections"][0][1]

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


PAGE_NUM_RE = re.compile(r"^\s*(?:[-－]?\s*\d{1,4}\s*[-－]?|第\s*\d{1,4}\s*頁\s*(?:[、,，/]?\s*共\s*\d{1,4}\s*頁)?"
                         r"|\d{1,4}\s*/\s*\d{1,4})\s*$")   # 「18」「- 18 -」「第3頁、共3頁」「3/5」
CAPTION_RE = re.compile(r"^\s*(?:說明照片|說明\s*[一二三四五六七八九十]+|說\s+明)")    # 照片說明的單行標題
DOCNO_RE = re.compile(r"^\s*核備文號")
TAB_MARK = "⟦TAB:{name}|{num}⟧"
TAB_MARK_RE = re.compile(r"⟦TAB:([^|⟧]+)\|(\d{1,2})⟧")


def collect_type_names(texts) -> list[str]:
    """資料中「二、災害類型：<名稱>(<代碼>)」實際出現過的名稱（側欄標籤表的來源；不憑記憶列）。"""
    names = set()
    pat = re.compile(r"二\s*[、.,，]\s*災\s*害\s*(?:類\s*型|類\s*別|種\s*類)\s*[:：]?\s*([^\n(（]{1,20}?)\s*[(（]\s*\d+\s*[)）]")
    for t in texts:
        for m in pat.finditer(norm_text(t)):
            n = re.sub(r"\s+", "", m.group(1))
            if n:
                names.add(n)
    return sorted(names, key=lambda x: (-len(x), x))


def type_tab_agrees(tab_name: str | None, accident_type: str | None) -> bool | None:
    """側欄標籤與「二、災害類型」是否一致（寬鬆：統一分隔符號後，一方包含另一方）。缺一方 → None。
    註：側欄數字是彙編的章節序，不等於官方代碼，不比較。"""
    if not tab_name or not accident_type:
        return None
    n = lambda x: re.sub(r"[;；,，/]", "、", re.sub(r"[\s。]", "", x))
    a, b = n(tab_name), n(accident_type)
    return a in b or b in a


def _tab_re(type_names) -> re.Pattern | None:
    if not type_names:
        return None
    alts = "|".join(re.escape(n) for n in sorted(type_names, key=len, reverse=True))
    return re.compile(rf"^\s*({alts})\s*(\d{{1,2}})\s*$")


def clean_pages(pages: list[str], type_names=None) -> tuple[list[str], dict]:
    """逐頁清理（63／3-1b）：
    1. 側欄災害類型標籤（整行＝「<類型名稱><1–2 位數>」）→ 標記 ⟦TAB:名稱|數字⟧（split_cases 取出成 type_tab 並從文字移除）；
    2. 照片說明的單行標題（說明照片／說明一…／說 明）→ 刪除；
    3. 每頁第一個與最後一個（非空、非標記）行若是頁碼 → 刪除。不做跨頁重複行刪除（彙編會誤刪括號引用）。"""
    tab = _tab_re(type_names)
    st = {"page_numbers": 0, "type_tabs": 0, "captions": 0}
    out = []
    for pg in pages:
        lines = pg.split("\n")
        keep = []
        for l in lines:
            if tab and (m := tab.match(l)):
                keep.append(TAB_MARK.format(name=m.group(1), num=m.group(2))); st["type_tabs"] += 1
            elif CAPTION_RE.match(l):
                st["captions"] += 1
            else:
                keep.append(l)
        content = [i for i, l in enumerate(keep) if l.strip() and not TAB_MARK_RE.fullmatch(l.strip())]
        drop = set()
        for i in (content[:1] + content[-1:]):
            if PAGE_NUM_RE.match(keep[i]):
                drop.add(i)
        st["page_numbers"] += len(drop)
        out.append("\n".join(l for i, l in enumerate(keep) if i not in drop))
    return out, st


def pdf_text(path: str, strip_running: bool = False, type_names=None) -> str:
    """抽取＋正規化（textnorm.norm_text）。strip_running 只用於單案 PDF：彙編的頁緣常是條列與括號引用，
    同一行跨頁重複（例：「(職業安全衛生法第23條第1項)」），刪除會丟內容。"""
    pages, _ = clean_pages([norm_text(p) for p in pdf_pages_raw(path)], type_names)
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
    type_tab: dict | None = None       # 側欄災害類型標籤 {"name","num"}（可與 accident_type／codes 交叉檢查）
    accident_code: int | None = None   # 災害類型代碼（整數：「(1)」與「(01)」同類）
    agent_code: int | None = None      # 媒介物代碼（整數）


_SKIP_TITLE = re.compile(r"\d{1,3}|照片說明|.*頁|[\d()（）\s\-－]+|第\s*\d+\s*頁.*|[(（]?核備文號.*|⟦TAB:[^⟧]*⟧")


def _title_span(text: str, pos: int) -> tuple[str, int]:
    """起點 pos 之前 200 字內的案名與其起始位置（跳過頁碼、核備文號、側欄標籤等行）。找不到 → ("", pos)。"""
    base = max(0, pos - 200)
    lines, off = [], base
    for j, l in enumerate(text[base:pos].split("\n")):
        if l.strip() and not _SKIP_TITLE.fullmatch(l.strip()):
            lines.append((l.strip(), off, j))
        off += len(l) + 1
    if not lines:
        return "", pos
    # FORMAT_B 的案名常斷成兩行（「從事模板物料整理作業」「發生墜落致死職業災害」）：只合併**緊鄰**的兩行
    # （中間有空行、側欄標籤或頁碼 → 前一行多半是照片說明，不合併）
    plain = lambda l: len(l) <= 20 and not re.search(r"[：:。；]|^[一二三四五六七八九十壹貳參肆]+、", l)
    adjacent = len(lines) >= 2 and lines[-1][2] - lines[-2][2] == 1
    if adjacent and ((plain(lines[-1][0]) and plain(lines[-2][0]))
                     or (len(lines[-1][0]) <= 8 and not re.search(r"[。：:；;]$", lines[-2][0]))):   # 「…重大職」「業災害案例」
        return lines[-2][0] + lines[-1][0], lines[-2][1]
    return lines[-1][0], lines[-1][1]


def _title_before(text: str, pos: int) -> str:
    return _title_span(text, pos)[0]


def header_title(text: str, pos: int, max_chars: int = 90) -> str:
    """單案 PDF：第一個「一、」之前的所有非跳過行（案名常斷成兩行以上）接起來；太長或沒有 → ""。"""
    lines = [l.strip() for l in text[:pos].split("\n") if l.strip() and not _SKIP_TITLE.fullmatch(l.strip())]
    t = "".join(lines)
    return t if 0 < len(t) <= max_chars and len(lines) <= 3 else ""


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
    """欄位中的分類代碼：「(4390)」「(01)」「(415,採光浪板)」；沒有括號時取名稱後緊接的 1–3 位數（「物體飛落4.」）。"""
    t = s or ""
    m = (re.search(r"[（(]\s*(\d+)\s*(?:[,，、][^()（）]*)?[)）]\s*[。.]?\s*$", t)
         or re.search(r"[（(]\s*(\d+)\s*(?:[,，、][^()（）]*)?[)）]", t)
         or re.search(r"^[^\d()（）]{1,20}?(\d{1,3})\s*[。.]?\s*$", t))
    return m.group(1) if m else None


_FIELD_HEAD = r"(?:災\s*害\s*)?(?:類\s*型|媒\s*介\s*物)"
_NAME_NOISE = [
    # 欄位值裡重複的段落標題（「災害類型災害類型災害類型:墜落、滾落」「災害類型(分類號碼):被夾、被捲」）
    (re.compile(rf"^(?:{_FIELD_HEAD})+\s*(?:[（(][^()（）]{{0,6}}[)）])?\s*[:：]\s*"), ""),
    # 括號註記「(含分類號碼)」「(分類號碼)」
    (re.compile(r"[（(]\s*含?\s*分類號碼\s*[)）]"), ""),
    # 下一段標題黏在欄位後面（「跌倒三’媒介物:營建物」「樑。四;罹災情形:死亡1人」）
    (re.compile(r"[。]?\s*[一二三四五六七八九十]\s*[’'、,，;；.．]\s*(?:災害)?(?:媒介物|罹災情形|罹災情況|災害類型|發生經過).*$"), ""),
]


def _name(s: str) -> str | None:
    if not s:
        return None
    t = s
    for rx, rep in _NAME_NOISE:
        t = rx.sub(rep, t)
    t = re.sub(r"[（(]\s*\d+\s*(?:[,，、][^()（）]*)?[)）]", "", t)
    t = re.sub(r"(?<=[^\d])\d{1,3}\s*[。.]?\s*$", "", t).strip("：: 。；;.")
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
    sec_re = re.compile("|".join(f"(?P<{k}>{p})" for k, p in spec["sections"]))
    # 側欄標籤：案名區（起點前 200 字內）優先，否則案件本文中的第一個
    marks = [(m.start(), {"name": m.group(1), "num": int(m.group(2))}) for m in TAB_MARK_RE.finditer(text)]
    out = []
    for i, s in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(text)
        # 下一案的案名（與其後的核備文號、側欄標籤）落在本案尾端 → 從案名起點切掉
        cut = _title_span(text, starts[i + 1])[1] if i + 1 < len(starts) else end
        cut = cut if cut > s else end
        pre = [v for p, v in marks if s - 200 <= p < s and (i == 0 or p > starts[i - 1])]
        inside = [v for p, v in marks if s <= p < end]
        type_tab = pre[-1] if pre else (inside[0] if inside else None)
        chunk = TAB_MARK_RE.sub("", text[s:cut])
        ms = list(sec_re.finditer(chunk))
        f, cur = {}, None
        for j, mm in enumerate(ms):
            key, head = mm.lastgroup, mm.group(0)
            body = chunk[mm.end(): ms[j + 1].start() if j + 1 < len(ms) else len(chunk)]
            if key in f:          # 同一段標題再次出現（例：照片段中的「照片:」）→ 視為本文，接回目前段落
                f[cur] += re.sub(r"\s+", "", TAB_MARK_RE.sub("", head + body))
                continue
            f[key] = re.sub(r"\s+", "", TAB_MARK_RE.sub("", body).lstrip("：: "))
            cur = key
        codes = {k: _code(f.get(k, "")) for k in ("industry", "accident_type", "medium")}
        ev = first_event_date(f.get("narrative", ""))
        c = Case(source=source, idx=i, fmt=fmt, title=_title_before(text, s), fields=f, codes=codes,
                 event_date=ev, publisher=publisher, period=period_of(ev), deaths=parse_deaths(f.get("casualty", "")),
                 accident_type=_name(f.get("accident_type", "")), agent=_name(f.get("medium", "")), type_tab=type_tab,
                 accident_code=int(codes["accident_type"]) if codes["accident_type"] else None,
                 agent_code=int(codes["medium"]) if codes["medium"] else None)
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


# ---------------- 人名遮蔽（3-1c、3-1d；V-14、R4-7、CC-7）----------------
# 規則（不逐筆人工確認；使用者抽查 name_mask_sample20.csv）：
#  (0) 角色詞＋2–4 字＋陳述動詞（「目擊者林泳龍稱述」）；「姓名(下稱X員)」且 X＝姓。
#  (a) 角色詞＋**3 字**（常見姓氏開頭）＋[、及與和於在之等,。(]或「稱」（「目擊者謝智政於」「員工江玉枝及」）。
#  (b) 列舉句型：已判定姓名的相鄰項（以、及與和分隔）若同樣是「姓氏＋2 字」→ 一併遮蔽（「江玉枝及何逸晨」）。
#  (c) 停用詞排除誤判（醫院名「…綜合」、醫學名詞、「施以」「金屬」等常見詞首、親屬與職稱）。
#  (d) 單姓＋員／罹災者／君（「劉員」「呂罹災者」「甲君」）是原報告已去識別的寫法，保留。
#  另：name_decisions.csv 的 y（確認是人名）一律遮蔽、n（誤判）一律不遮蔽。
NAME_PRE = r"目擊者|證人|依據|據|勞工|罹災者|雇主|負責人|員工"
NAME_POST = r"稱述|稱|表示|說|指出|[(（]\s*下稱"
NAME_RE = re.compile(rf"(?P<pre>{NAME_PRE})(?P<name>[\u4e00-\u9fff]{{2,4}}?)(?P<post>{NAME_POST})")
ALIAS_RE = re.compile(r"(?P<pre>)(?P<name>[\u4e00-\u9fff]{2,3})(?P<post>[(（]\s*下稱\s*(?P<s>[\u4e00-\u9fff])[員君])")
ROLE_A = r"勞工|員工|罹災者|目擊者|證人|技術員|雇主|負責人|工地主任|領班|司機"
RULE_A_RE = re.compile(rf"(?P<pre>{ROLE_A})(?P<name>[\u4e00-\u9fff]{{3}})(?P<post>[、及與和於在之等,，。.(（]|稱)")
# (a2) 目擊者／證人＋姓氏開頭 3 字：不要求結尾字元（「與目擊者謝智政相對位置」）
RULE_A2_RE = re.compile(r"(?P<pre>目擊者|證人)(?P<name>[\u4e00-\u9fff]{3})(?P<post>)")
ENUM_SEP = "、及與和"
ENUM_END = "、及與和於在之等,，。.(（稱共兩二三四"
# 常見姓氏（含複姓）：人名的第一個字必須是姓，以排除「妹妹」「屋主」「跟我」等誤判
SURNAMES = set("陳林黃張李王吳劉蔡楊許鄭謝洪郭邱曾廖賴徐周葉蘇莊呂江何蕭羅高潘簡朱鍾游彭詹胡施沈余盧梁趙顏柯翁魏孫戴范方宋"
               "鄧杜傅侯曹薛丁卓阮馬董温唐藍石蔣古紀姚連馮歐程湯黃田康姜白汪鄒尤巫鐘黎涂龔嚴韓袁金童陸夏柳凃邵錢伍倪溫于譚"
               "駱熊任甘秦顧毛章史官萬俞雷粘饒張闕凌崔尹孔辛易麥")
COMPOUND_SURNAMES = ("歐陽", "司馬", "上官", "諸葛", "張簡", "范姜", "周黃")
NAME_STOP = re.compile(
    r"勞工|雇主|現場|公司|罹災|目擊|同事|工地|主任|經理|廠長|領班|負責|人員|師傅|員工|證人|家屬|司機|監工|工頭|老闆|主管|"
    r"所僱|承攬|業主|屋主|股份|企業|工程|單位|事業|作業|當日|當時|事後|事發|調查|資料|了解|瞭解|訪談|陳述|說明|檢查|機構|"
    r"醫院|警方|消防|筆錄|口述|轉述|描述|照片|配偶|妹妹|姊姊|姐姐|哥哥|弟弟|太太|丈夫|兒子|女兒|家人|親屬|突然|準備|"
    r"綜合|診所|血|鉀|鈉|酸|氧|毒|症|壓|金屬|施以|施工|連繫|連續|高溫|高度|高架|高壓|周知|石油|馬達|技術|機械|設備|"
    r"[板型處器膏灰軸材料管箱盒桿網梯繩索鋼鐵銅鋁窗牆樑柱漆油粉液罐槽閥泵輪齒螺釘栓]|速度|敏感|體|脫水|休克|死|傷|亡|昏|跌|墜|夾|撞|"
    r"[員君者等及與之於在向對亦均皆曾已即再又則並另稱跟我你他她們其該本所和]|^[甲乙丙丁戊己庚辛壬癸]")
NAME_YES: set[str] = set()     # name_decisions.csv：y
NAME_NO: set[str] = set()      # name_decisions.csv：n


def use_name_decisions(yes=(), no=()) -> None:
    global NAME_YES, NAME_NO
    NAME_YES, NAME_NO = set(yes), set(no)


def _is_name(name: str) -> bool:
    if name in NAME_YES:
        return True
    if name in NAME_NO or NAME_STOP.search(name):
        return False
    return name[0] in SURNAMES or name.startswith(COMPOUND_SURNAMES)


def _rule_matches(text: str):
    """(0)＋(a) 的候選（含不通過 _is_name 者，供掃描）。yield (rule, match)。"""
    for m in NAME_RE.finditer(text or ""):
        yield "R0", m
    for m in ALIAS_RE.finditer(text or ""):
        if m.group("name")[0] == m.group("s"):
            yield "R0_ALIAS", m
    for m in RULE_A_RE.finditer(text or ""):
        yield "A", m
    for m in RULE_A2_RE.finditer(text or ""):
        yield "A2", m


def _enum_neighbors(text: str, names: set[str]) -> set[str]:
    """(b) 列舉句型：已知姓名左右以、及與和相連的「姓氏＋2 字」項目。重複到不再增加。"""
    found, grew = set(), True
    known = set(names)
    while grew:
        grew = False
        for n in list(known):
            for m in re.finditer(re.escape(n), text):
                a, b = m.start(), m.end()
                # 右鄰：n、XYZ（後接列舉結尾字元）
                if b < len(text) and text[b] in ENUM_SEP:
                    cand = text[b + 1:b + 4]
                    nxt = text[b + 4:b + 5]
                    if len(cand) == 3 and (not nxt or nxt in ENUM_END) and _is_name(cand) and cand not in known:
                        known.add(cand); found.add(cand); grew = True
                # 左鄰：XYZ、n
                if a >= 4 and text[a - 1] in ENUM_SEP:
                    cand = text[a - 4:a - 1]
                    if _is_name(cand) and cand not in known:
                        known.add(cand); found.add(cand); grew = True
    return found


def find_names(text: str) -> list[str]:
    """依 (0)(a)(b) 與 name_decisions 判定的姓名（去重、依出現順序）。"""
    t = text or ""
    out: list[str] = []
    for _, m in _rule_matches(t):
        n = m.group("name")
        if _is_name(n) and n not in out:
            out.append(n)
    for n in sorted(NAME_YES):
        if n in t and n not in out:
            out.append(n)
    for n in sorted(_enum_neighbors(t, set(out))):
        if n not in out:
            out.append(n)
    # 「證人張三表示」：a2 會多抓「張三表」→ 若某候選以另一個較短候選開頭，丟掉較長者
    out = [n for n in out if not any(o != n and n.startswith(o) for o in out)]
    return sorted(out, key=lambda n: t.find(n))


def mask_known_names(text: str, names) -> str:
    """把指定姓名在文字中的所有位置換成 ○○○（同案其他句型中的同名也遮蔽）。"""
    for n in sorted(set(names), key=len, reverse=True):
        text = (text or "").replace(n, "○○○")
    return text


def mask_names(text: str) -> tuple[str, list[str]]:
    """回傳（遮蔽後文字、被遮蔽的姓名清單）。"""
    names = find_names(text)
    return mask_known_names(text, names), names


# 寬鬆掃描（只列出、不遮蔽）：角色詞／列舉分隔＋姓氏開頭 3 字＋列舉結尾，且未被 (0)(a)(b)(c) 處理者
SUSPECT_RE = re.compile(r"(?:員工|勞工|罹災者|工人|司機|負責人|技術員|領班|及|與|和|、)(?P<name>[\u4e00-\u9fff]{3})(?=[、及與和於在等,，。]|從事|稱)")


def scan_names(text: str, handled=(), width: int = 14) -> list[dict]:
    """規則都沒處理到的疑似人名（姓氏開頭、非停用詞、非 n、不在 handled）；ctx ≤ 40 字。"""
    out, seen = [], set(handled)
    for m in SUSPECT_RE.finditer(text or ""):
        name = m.group("name")
        if name in seen or name in NAME_NO or not _is_name(name):
            continue
        seen.add(name)
        out.append({"name": name, "action": "SUSPECT_NOT_MASKED",
                    "ctx": text[max(0, m.start() - width): m.end() + width][:40]})
    return out


def name_contexts(text: str, names, width: int = 14) -> list[dict]:
    """已遮蔽姓名在原文中的前後文（抽查用；姓名以【】標示）。"""
    out = []
    for n in names:
        for m in re.finditer(re.escape(n), text or ""):
            ctx = text[max(0, m.start() - width): m.start()] + "【" + n + "】" + text[m.end(): m.end() + width]
            out.append({"name": n, "ctx": ctx[:44]})
    return out


# ---------------- 原因分析中混入對策（3-1c）----------------
CAUSE_CIT_RE = re.compile(r"[(（][^()（）]*(?:法|規則|標準|辦法|細則|準則)[^()（）]*第\s*\d+\s*條[^()（）]*[)）]")   # 子法（設施規則等）也算
EMPLOYER_SENT_RE = re.compile(r"(?:^|[。;；:：)）]|[(（][一二三四五六七八九十\d]{1,2}[)）]|[一二三四五六七八九十\d]{1,2}[、.])\s*雇主(?:應|對於|不得)")


def cause_contains_measures(cause: str) -> bool:
    """原因分析中有 ≥2 個法規括號引用且 ≥2 句「雇主應／對於／不得」開頭 → 疑似對策被併入（標籤洩漏風險）。"""
    return len(CAUSE_CIT_RE.findall(cause or "")) >= 2 and len(EMPLOYER_SENT_RE.findall(cause or "")) >= 2
