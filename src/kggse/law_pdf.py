"""全國法規資料庫（law.moj.gov.tw）匯出之法規 PDF → 結構化的「一個版本」。

已知格式（以 103 年升降機安全檢查構造標準的匯出檔實測）：
    法規名稱：升降機安全檢查構造標準
    修正日期：民國 103 年 06 月 27 日
       第 一 章 總則
          第 一 節 材料
    第 1 條
    本標準依職業安全衛生法第六條第三項及第十六條第四項規定訂定之。
    第 2 條
    1   升降機構造特殊者，……          ← 行首阿拉伯數字＋兩個以上空白 = 項
    2   敷設於建築物之升降機，……
    第 12-1 條                         ← 條之一在法規 PDF 中寫成「12-1」
（刪除）                               ← 刪除條文
條文內可能含有框線表格（┌─┐│）與公式符號；表格交給 box_table.py。

版本日期以 data/raw/laws/manifest_laws.csv 為準（使用者手動標註）；PDF 表頭的日期只用來交叉檢查。
"""
from __future__ import annotations
import re, hashlib, unicodedata
from dataclasses import dataclass, field, asdict

from .segment import segment_article
from .box_table import extract_box_blocks, parse_box_table
from .citations import cn2int

HEADER_RE = re.compile(r"^(法規名稱|公布日期|修正日期|發布日期|施行日期|生效狀態|廢止日期|法規類別)[：:]\s*(.*)$")
ART_RE = re.compile(r"^\s*第\s*([0-9]+|[一二三四五六七八九十百零〇]+)\s*(?:-\s*([0-9]+)|之\s*([一二三四五六七八九十]+))?\s*條\s*$")
CHAP_RE = re.compile(r"^\s*第\s*([一二三四五六七八九十百零〇0-9]+)\s*(編|章|節|款)\s*(.*)$")
ROC_DATE_RE = re.compile(r"民國\s*(\d+)\s*年\s*(\d+)\s*月\s*(\d+)\s*日")


def roc_to_iso(s: str) -> str | None:
    m = ROC_DATE_RE.search(s or "")
    if not m:
        return None
    y, mo, d = (int(x) for x in m.groups())
    return f"{y + 1911:04d}-{mo:02d}-{d:02d}"


def _num(s: str) -> int:
    return int(s) if s.isdigit() else cn2int(s)


def article_key(article: int, sub: int | None) -> str:
    return f"a{article}" + (f"-{sub}" if sub else "")


@dataclass
class Article:
    key: str                     # a12-1
    article: int
    article_sub: int | None
    text: str                    # 原始條文（保留換行，供切分與表格解析）
    chapter: str = ""            # 「第二章 結構部分 / 第一節 材料」
    deleted: bool = False
    flags: list[str] = field(default_factory=list)
    tables: list[dict] = field(default_factory=list)     # [{rows, flags, markdown}]
    paragraphs: list[dict] = field(default_factory=list)  # [{num, text, subparagraphs:[{num,text,items:[...]}]}]
    page: int | None = None      # 條文標題所在頁（1 起算；parse_law_pdf 才有）


@dataclass
class LawVersion:
    law: str                     # PDF 表頭的法規名稱（正規化前）
    header: dict
    articles: list[Article]
    source_file: str = ""
    source_sha256: str = ""
    layout: str = ""             # PLAIN / COLUMNS / SINGLE（見 detect_layout）
    n_pages: int = 0
    extra: dict = field(default_factory=dict)   # 版面專屬資訊：附檔清單、沿革（SINGLE）、略過的列印頁首頁尾…

    def by_key(self) -> dict[str, Article]:
        return {a.key: a for a in self.articles}


def read_pdf_text(path: str) -> str:
    """以 PyMuPDF 取文字（不需要 poppler，Windows 也能用）。"""
    import pymupdf  # PyMuPDF >= 1.24
    with pymupdf.open(path) as doc:
        return "\n".join(p.get_text("text") for p in doc)


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _node_to_dict(node) -> dict:
    return {"num": node.num, "text": node.text, "flags": node.flags,
            "children": [_node_to_dict(c) for c in node.children]}


# ---------------------------------------------------------------------------------------------
# 版面正規化：全國法規資料庫的 PDF 至少有三種版面，統一轉成 PLAIN 的「法規名稱：…／第 N 條／內文」文字
#   PLAIN   法規名稱：…（單欄文字；升降機標準等 58 檔）
#   COLUMNS 「歷史法規所有條文」列印頁：左欄條號、右欄內文（71 檔＋1 檔「所有條文」）；text 模式會把條號集中在頁首
#   SINGLE  「單一法規」列印頁（職業安全衛生法 3 檔）：國字條號、全形空格縮排、沿革在前、頁尾夾在內文
# ---------------------------------------------------------------------------------------------
@dataclass
class PageLine:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str


@dataclass
class NormalizedLaw:
    text: str                  # PLAIN 風格文字（可直接給 parse_law_text）
    layout: str
    page_texts: list[str]      # 每頁的正規化文字（算頁碼用）
    extra: dict = field(default_factory=dict)


_HDR_KEYS = "法規名稱|公布日期|修正日期|發布日期|施行日期|生效狀態|廢止日期|法規類別"
_HDR_LINE_RE = re.compile(rf"^({_HDR_KEYS})[：:]\s*(.*)$")
_COL_HEAD_RE = re.compile(r"^\s*第\s*(?:[0-9]+|[一二三四五六七八九十百零〇]+)\s*(?:-\s*[0-9]+|之\s*[一二三四五六七八九十]+)?\s*條\s*$")
_COL_FOOTER_RES = [re.compile(p) for p in (
    r"^\d{4}/\d{1,2}/\d{1,2}\s", r"歷史法規所有條文-全國法規資料庫", r"^https?://", r"^file:///", r"^\d+/\d+$",
    r"全國法規資料庫$")]
_COL_PRINT_RES = [re.compile(p) for p in (r"^列印時間[：:]", r"^歷史法規所有條文$", r"^所有條文$", r"^附檔[：:]")]
_SINGLE_MARK_RE = re.compile(r"^民國\s*(\d+)\s*年\s*(\d+)\s*月\s*(\d+)\s*日\s*[\(（]\s*(非?現行條文)\s*[\)）]\s*$")
_SINGLE_FOOT_RES = [re.compile(p) for p in (
    r"^\d{4}/\d{1,2}/\d{1,2}\s+\S+\d{1,2}:\d{2}$", r"\s版本[:：]\d+$", r"^file:///", r"^https?://", r"^\d+/\d+$")]
_NUMBER_ONLY = re.compile(r"^\d{1,2}$")


def detect_layout(first_page_text: str) -> str:
    t = unicodedata.normalize("NFC", first_page_text)
    if t.lstrip().startswith("法規名稱"):
        return "PLAIN"
    head = t[:800]
    if re.search(r"歷史法規所有條文|^\s*所有條文\s*$", head, re.M) and "法規名稱：" in t[:1500]:
        return "COLUMNS"
    if any(_SINGLE_MARK_RE.match(l.strip()) for l in t.split("\n")[:80]):
        return "SINGLE"
    return "UNKNOWN"


def _page_lines(page) -> list[PageLine]:
    out = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            txt = "".join(s["text"] for s in l["spans"])
            if txt.strip():
                x0, y0, x1, y1 = l["bbox"]
                out.append(PageLine(x0, y0, x1, y1, txt.rstrip()))
    return out


_KUAN_MARK = re.compile(r"^[一二三四五六七八九十]+、")
_MU_MARK = re.compile(r"^[（(][一二三四五六七八九十]+[)）]")
_ARAB_MARK = re.compile(r"^\d{1,2}\s*[.．、]")                       # 目底下的「1.」「2.」子項
_FORMULA_LINE = re.compile(r"[─＝=]|式中|^[A-Za-zΑ-Ωα-ωＡ-Ｚａ-ｚ][A-Za-z0-9ａ-ｚ′']{0,5}\s*[：:＝=]")
_SHORT_TOL = 8.0       # pt：比該檔「滿行右緣」短 ≥ 8pt（約 0.7 個全形字）才算短行


def _right_edge(all_items: list[list[tuple]]) -> float | None:
    """該檔的滿行右緣＝內文行 x1 的眾數（2pt 一格，連同鄰格）；折行的行佔多數，所以眾數就是版面行寬。"""
    from collections import Counter
    xs = [it[4] for items in all_items for it in items if it[1] in (2, 3) and len(it[3]) >= 12
          and not it[3].lstrip().startswith(tuple("┌├└│"))]
    if len(xs) < 2:
        return None
    c = Counter(round(x / 2) for x in xs)
    best = max(c, key=lambda b: c[b - 1] + c[b] + c[b + 1])
    near = [x for x in xs if abs(round(x / 2) - best) <= 1]
    return max(near)


def _split_paragraphs_columns(all_items: list[list[tuple]]) -> tuple[list[int], list[dict]]:
    """COLUMNS 版面匯出檔常常沒有項號。項結束的判斷＝「以句號（或冒號）結尾、且明顯短於滿行」的內文行；
    下一個內文行若不是款（一、）／目（（一））標記，就開新項（含「最後一款之後接新項」）。
    侷限：項的最後一行剛好寫滿才結束者會漏切（→ 該條少項）；折行處剛好落在「。」且短於滿行的極少數誤切。
    只對「整條都沒有項號」的條改寫文字（在第一行加『N   』）；有項號的條只記錄啟發式的結果供評估。
    回傳 (被切分的條序號, 評估資料)。條序號＝全檔第 i 個條標題（0 起算）。"""
    R = _right_edge(all_items)
    idx = -1
    arts: list[dict] = []
    cur = None
    for items in all_items:
        for k, it in enumerate(items):
            if it[1] == 0:
                idx += 1
                cur = {"idx": idx, "refs": [], "numbered": 0, "starts": [], "prev_end": False, "n": 0}
                arts.append(cur)
                continue
            if it[1] == 1 or cur is None:
                continue
            text = it[3]
            if it[1] == 3:
                cur["numbered"] += 1
            raw = text.split("   ", 1)[1] if it[1] == 3 else text      # 去掉項號再判斷
            is_table = raw.lstrip().startswith(tuple("┌├└│"))
            raw_s = raw.strip()
            marker = bool(_KUAN_MARK.match(raw_s) or _MU_MARK.match(raw_s) or _ARAB_MARK.match(raw_s))
            if not is_table and _FORMULA_LINE.search(raw_s):
                cur["formula"] = True
            if cur["n"] == 0:
                cur["starts"].append((items, k))
            elif cur["prev_end"] and not marker and not is_table:
                # 前一行以「：」結尾時較保守：前一行不能是款／目標記行（「三、高壓氣體特定設備：」後面接的是該款內文），
                # 且這一行要是滿行或以標點結尾（排除「…表」之類沒有標點的表格標題行）
                full_or_punct = (R is not None and it[4] >= R - _SHORT_TOL) or raw_s.endswith(("。", "：", "；", "，"))
                if cur["prev_end"] == "period" or (not cur["prev_marker"] and full_or_punct):
                    cur["starts"].append((items, k))
            cur["n"] += 1
            cur["prev_marker"] = marker
            if is_table or not R or it[4] >= R - _SHORT_TOL:
                cur["prev_end"] = False
            elif raw.rstrip().endswith("。"):
                cur["prev_end"] = "period"
            elif raw.rstrip().endswith("："):
                cur["prev_end"] = "colon"
            else:
                cur["prev_end"] = False
    split, ev = [], []
    for a in arts:
        n_h = 1 if a.get("formula") else len(a["starts"])        # 含公式的條不切（公式行常在「。」之後另起一行）
        if a["numbered"]:
            ev.append({"idx": a["idx"], "heur": n_h, "true": a["numbered"]})
            continue
        if n_h >= 2:
            split.append(a["idx"])
            for no, (items, k) in enumerate(a["starts"], 1):
                y, r, x, t, x1 = items[k]
                items[k] = (y, r, x, f"{no}   {t}", x1)
    return split, ev


def columns_lines_to_text(pages: list[list[PageLine]], page_height: float = 842.0,
                          left_col_max_x: float = 140.0) -> tuple[str, dict]:
    """COLUMNS 版面（座標）→ PLAIN 文字。回傳 (全文, info)；info['page_texts'] 為各頁文字。
    規則（座標單位 pt）：
    - 條號（左欄，x0 < left_col_max_x、整行只有「第 N 條」）與章節標題先於同列內文輸出；
    - 項號：只有 1–2 位數字、且同一列右邊還有內文者 → 併到那行內文前面成「N   內文」；
    - 頁首（列印時間、歷史法規所有條文、法規名稱…）與頁尾（日期、網址、頁碼）不輸出；表頭欄位另外收集。
    - 條文沒有項號（匯出時只有換行）→ `_split_paragraphs_columns` 以行寬啟發式切項，並記在 info['para_split_idx']。
    """
    header: dict[str, str] = {}
    attachments: list[str] = []
    dropped: list[str] = []
    odd_left: list[str] = []
    all_items: list[list[tuple]] = []
    for pi, lines in enumerate(pages):
        items = []   # (sort_y, rank, x0, text, x1)
        nums = [l for l in lines if _NUMBER_ONLY.match(l.text.strip()) and l.x0 < left_col_max_x + 100]
        used_num: set[int] = set()
        in_attach = False
        for idx, l in sorted(enumerate(lines), key=lambda t: (t[1].y0, t[1].x0)):
            t = l.text.strip()
            if l.y1 < 32 or l.y0 > page_height - 36:                       # 頁首／頁尾帶
                if not any(r.search(t) for r in _COL_FOOTER_RES):
                    dropped.append(t)
                continue
            if any(r.search(t) for r in _COL_FOOTER_RES):
                continue
            hm = _HDR_LINE_RE.match(t)
            if hm and l.x0 < left_col_max_x:
                header[hm.group(1)] = hm.group(2).strip()
                in_attach = False
                continue
            if any(r.search(t) for r in _COL_PRINT_RES):
                in_attach = t.startswith("附檔")
                continue
            if in_attach and l.x0 < left_col_max_x and re.search(r"\.pdf\s*$", t, re.I):
                attachments.append(t)
                continue
            if _COL_HEAD_RE.match(t) and l.x0 < left_col_max_x:
                items.append((l.y0 - 3, 0, l.x0, re.sub(r"\s+", " ", t), l.x1))
                continue
            cm = CHAP_RE.match(t)
            if cm and l.x0 < left_col_max_x and len(t) <= 40:
                items.append((l.y0 - 3, 1, l.x0, "   " + t, l.x1))
                continue
            if _NUMBER_ONLY.match(t):
                # 項號：同一列（±4pt）右邊有內文
                mate = [m for m in lines if m is not l and abs(m.y0 - l.y0) <= 4 and m.x0 >= l.x1 - 1
                        and not _NUMBER_ONLY.match(m.text.strip())]
                if mate and l.x0 < min(m.x0 for m in mate):
                    used_num.add(idx)
                    continue
            if l.x0 < left_col_max_x:
                odd_left.append(t)
            body = l.text.strip() if not l.text.lstrip().startswith(tuple("┌├└│")) else l.text.rstrip()
            items.append((l.y0, 2, l.x0, body, l.x1))
        # 把項號併進內文：找同列、最靠近的內文行
        nlines = [l for i, l in enumerate(lines) if i in used_num]
        for nl in nlines:
            cand = [(abs(it[0] - nl.y0), k) for k, it in enumerate(items)
                    if it[1] == 2 and abs(it[0] - nl.y0) <= 4 and it[2] >= nl.x1 - 1]
            if cand:
                k = min(cand)[1]
                y, r, x, t, x1 = items[k]
                items[k] = (y, 3, x, f"{nl.text.strip()}   {t}", x1)      # rank 3＝這一行帶項號
        items.sort(key=lambda it: (it[0], 2 if it[1] == 3 else it[1], it[2]))
        all_items.append(items)
    split_idx, para_eval = _split_paragraphs_columns(all_items)
    page_texts = ["\n".join(it[3] for it in items) for items in all_items]
    head_lines = []
    for k in ("法規名稱", "法規類別", "生效狀態", "公布日期", "發布日期", "修正日期", "施行日期", "廢止日期"):
        if k in header:
            head_lines.append(f"{k}：{header[k]}")
    if page_texts:
        page_texts[0] = "\n".join(head_lines + ([page_texts[0]] if page_texts[0] else []))
    info = {"page_texts": page_texts, "attachments": attachments, "header_raw": header,
            "dropped_unexpected": dropped[:20], "odd_left_lines": odd_left[:20],
            "para_split_idx": split_idx, "para_eval": para_eval}
    return "\n".join(page_texts), info


def _single_head_norm(m: re.Match) -> str:
    return f"第 {_num(m.group(1))}-{_num(m.group(2))} 條"


_SINGLE_ART_RE = re.compile(r"^第\s*([0-9]+|[一二三四五六七八九十百零〇]+)\s*條\s*$")
_SINGLE_ART_SUB_RE = re.compile(r"^第\s*([0-9]+|[一二三四五六七八九十百零〇]+)\s*條之\s*([0-9]+|[一二三四五六七八九十]+)\s*$")
_FW = "　"


def single_text_to_text(page_texts: list[str]) -> tuple[str, dict]:
    """SINGLE 版面（職業安全衛生法）→ PLAIN 文字。沿革（標記行之前）抽成 info['history']，
    頁尾（日期時間、「<法規名> 版本:YYYMMDDNN」、file:///、n/N）丟掉；
    全形空格縮排且不是「一、」「（一）」開頭的行 = 一項（條內有 2 項以上才加項號）。"""
    full = unicodedata.normalize("NFC", "\n".join(page_texts)).replace("\r", "")
    lines = full.split("\n")
    mark_i = next((i for i, l in enumerate(lines) if _SINGLE_MARK_RE.match(l.strip())), None)
    if mark_i is None:
        raise ValueError("SINGLE layout: 找不到「民國…(現行條文)」標記行")
    mm = _SINGLE_MARK_RE.match(lines[mark_i].strip())
    name = lines[0].strip()
    history = _parse_history(lines[1:mark_i])
    amend = (int(mm.group(1)), int(mm.group(2)), int(mm.group(3)))
    entry = next((h for h in history if h["date"] == amend), {})
    out = [f"法規名稱：{name}", f"修正日期：民國 {amend[0]} 年 {amend[1]:02d} 月 {amend[2]:02d} 日"]
    if entry.get("promulgated"):
        y, m, d = entry["promulgated"]; out.append(f"公布日期：民國 {y} 年 {m:02d} 月 {d:02d} 日")
    if entry.get("effective"):
        y, m, d = entry["effective"]; out.append(f"施行日期：民國 {y} 年 {m:02d} 月 {d:02d} 日")
    body = [l for l in lines[mark_i + 1:] if not any(r.search(l.strip()) for r in _SINGLE_FOOT_RES)]
    body = [l for l in body if l.strip()]
    # 先依條切塊
    blocks: list[tuple[str | None, list[str]]] = []
    for l in body:
        s = l.strip()
        m1, m2 = _SINGLE_ART_RE.match(s), _SINGLE_ART_SUB_RE.match(s)
        cm = CHAP_RE.match(s)
        if (m1 or m2) and not l.startswith(_FW):
            head = f"第 {_num(m1.group(1))} 條" if m1 else _single_head_norm(m2)
            blocks.append((head, []))
        elif cm and not l.startswith(_FW) and len(s) <= 40:
            blocks.append(("CHAP:" + s, []))
        elif blocks:
            blocks[-1][1].append(l)
        else:
            blocks.append((None, [l]))
    for head, blines in blocks:
        if head is None:
            continue
        if head.startswith("CHAP:"):
            out.append("   " + head[5:])
            continue
        out.append(head)
        paras = sum(1 for l in blines if l.startswith(_FW) and not (KUAN_START.match(l.strip()) or MU_START.match(l.strip())))
        n = 0
        for l in blines:
            s = l.strip(" " + _FW)
            if l.startswith(_FW) and not (KUAN_START.match(s) or MU_START.match(s)):
                n += 1
                out.append(f"{n}   {s}" if paras >= 2 else s)
            else:
                out.append(s)
    return "\n".join(out), {"history": history, "status": mm.group(4), "name": name}


KUAN_START = re.compile(r"^[一二三四五六七八九十]+、")
MU_START = re.compile(r"^[（(][一二三四五六七八九十]+[)）]")
_HIST_DATE_RE = re.compile(r"^中華民國\s*(\d+)\s*年\s*(\d+)\s*月\s*(\d+)\s*日\s*(公布|施行)?\s*$")


def _parse_history(lines: list[str]) -> list[dict]:
    """沿革：『中華民國 Y 年 M 月 D 日』（修正日）＋說明行＋『…日公布』『…日施行』。"""
    hist: list[dict] = []
    for l in lines:
        m = _HIST_DATE_RE.match(l.strip())
        if m:
            d = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if m.group(4) == "公布" and hist:
                hist[-1]["promulgated"] = d
            elif m.group(4) == "施行" and hist:
                hist[-1]["effective"] = d
            elif not m.group(4):
                hist.append({"date": d, "desc": []})
        elif hist:
            hist[-1]["desc"].append(l.strip())
    return hist


def read_law_pdf(path: str) -> NormalizedLaw:
    """PDF → 版面偵測 → PLAIN 風格文字。UNKNOWN 版面照舊用 text 模式（並在 extra 留旗標）。"""
    import pymupdf
    with pymupdf.open(path) as doc:
        texts = [p.get_text("text") for p in doc]
        layout = detect_layout(texts[0] if texts else "")
        if layout == "COLUMNS":
            pages = [_page_lines(p) for p in doc]
            text, info = columns_lines_to_text(pages, page_height=doc[0].rect.height)
            pts = info.pop("page_texts")
            return NormalizedLaw(text=text, layout=layout, page_texts=pts, extra=info)
    if layout == "SINGLE":
        text, info = single_text_to_text(texts)
        # 頁碼：SINGLE 的正規化文字沒有分頁，條號所在頁以原文各頁的條標題推得
        pts = []
        for t in texts:
            tn = unicodedata.normalize("NFC", t)
            lines = [l for l in tn.split("\n") if _SINGLE_ART_RE.match(l.strip()) or _SINGLE_ART_SUB_RE.match(l.strip())]
            pts.append("\n".join(f"第 {i} 條" for i, _ in enumerate(lines)))
        return NormalizedLaw(text=text, layout=layout, page_texts=pts, extra=info)
    extra = {} if layout == "PLAIN" else {"LAYOUT_UNKNOWN": True}
    return NormalizedLaw(text="\n".join(texts), layout=layout, page_texts=texts, extra=extra)


def parse_law_text(text: str, source_file: str = "") -> LawVersion:
    text = unicodedata.normalize("NFC", text).replace("\r", "")
    header, arts = {}, []
    chap_stack: dict[str, str] = {}
    cur: dict | None = None
    for line in text.split("\n"):
        if not line.strip():
            continue
        hm = HEADER_RE.match(line.strip())
        if hm and cur is None:
            header[hm.group(1)] = hm.group(2).strip()
            continue
        am = ART_RE.match(line)
        if am:
            if cur:
                arts.append(cur)
            sub = am.group(2) or am.group(3)
            cur = {"article": _num(am.group(1)), "sub": _num(sub) if sub else None,
                   "lines": [], "chapter": " / ".join(v for _, v in sorted(chap_stack.items()))}
            continue
        cm = CHAP_RE.match(line)
        # 章節標題：前面有縮排、且不是條文內容（條文內容不會以「第 X 章」單獨成行）
        if cm and line.startswith(" ") and len(line.strip()) <= 40:
            level = {"編": "0", "章": "1", "節": "2", "款": "3"}[cm.group(2)]
            chap_stack = {k: v for k, v in chap_stack.items() if k < level}
            chap_stack[level] = re.sub(r"\s+", "", f"第{cm.group(1)}{cm.group(2)}") + " " + cm.group(3).strip()
            continue
        if cur is not None:
            cur["lines"].append(line.rstrip())
    if cur:
        arts.append(cur)

    articles = []
    for a in arts:
        body = "\n".join(a["lines"]).strip()
        art = Article(key=article_key(a["article"], a["sub"]), article=a["article"], article_sub=a["sub"],
                      text=body, chapter=a["chapter"])
        if re.fullmatch(r"[（(]\s*刪除\s*[)）]", body.strip()):
            art.deleted = True
            art.flags.append("DELETED")
        body_wo_tables = body
        for _, _, blk in extract_box_blocks(body):
            t = parse_box_table(blk)
            if "GRID_FALLBACK" in t.flags:
                # 格網解析不成立＝不是表格（根號／分數的框線字元藝術，或被頁面切斷的框線）：保留原文，交給公式抽取
                art.flags.append("HAS_FORMULA_ART")
                continue
            art.tables.append({"rows": t.rows, "flags": t.flags, "markdown": t.to_markdown(), "cells": t.cells})
            body_wo_tables = body_wo_tables.replace(blk, "〔表格〕")
        node = segment_article(body_wo_tables)
        fl = set(art.flags + node.flags)
        if art.tables:
            fl.add("HAS_BOX_TABLE")
        else:
            fl.discard("HAS_BOX_TABLE")      # 只有框線字元藝術（算式）時不算表格
        art.flags = sorted(fl)
        art.paragraphs = [_node_to_dict(p) for p in node.children]
        articles.append(art)
    law = header.get("法規名稱", "")
    return LawVersion(law=law, header=header, articles=articles, source_file=source_file)


def parse_law_pdf(path: str) -> LawVersion:
    """讀 PDF → 版面正規化（見 read_law_pdf）→ parse_law_text；再補上每條所在頁碼。"""
    norm = read_law_pdf(path)
    lv = parse_law_text(norm.text, source_file=path)
    lv.source_sha256 = sha256_file(path)
    lv.layout, lv.n_pages, lv.extra = norm.layout, len(norm.page_texts), norm.extra
    # 頁碼：parse_law_text 以「每個符合 ART_RE 的行」開一條，所以第 i 個符合的行就是第 i 條
    heads = []
    for pg, t in enumerate(norm.page_texts, 1):
        for line in unicodedata.normalize("NFC", t).replace("\r", "").split("\n"):
            if ART_RE.match(line):
                heads.append(pg)
    if len(heads) == len(lv.articles):
        for a, pg in zip(lv.articles, heads):
            a.page = pg
        for i in norm.extra.get("para_split_idx", []):
            lv.articles[i].flags = sorted(set(lv.articles[i].flags) | {"PARA_SPLIT_HEURISTIC"})
    else:
        lv.extra["PAGE_MAP_MISMATCH"] = f"{len(heads)} headings vs {len(lv.articles)} articles"
    return lv


def check_version(lv: LawVersion) -> list[str]:
    """回傳結構性警告：條號跳號、重複、空條文。這些警告寫進 data/interim/laws/_warnings.jsonl 給人看。"""
    warn = []
    seen = set()
    prev = 0
    for a in lv.articles:
        if a.key in seen:
            warn.append(f"DUPLICATE_ARTICLE {a.key}")
        seen.add(a.key)
        if a.article_sub is None and a.article not in (prev, prev + 1):
            warn.append(f"GAP {prev}->{a.article}")
        if a.article_sub is None:
            prev = a.article
        if not a.text.strip():
            warn.append(f"EMPTY {a.key}")
    if "法規名稱" not in lv.header:
        warn.append("NO_HEADER_NAME")
    return warn


def to_jsonable(lv: LawVersion) -> dict:
    return asdict(lv)
