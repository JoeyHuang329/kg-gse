"""法規「附表／附件」檔（通常是獨立的 PDF，從全國法規資料庫的「附件」下載）→ 表格。

- 以 PyMuPDF 的 page.find_tables() 抽表（Word 轉出的 PDF 效果最好，例如升降機標準的挫曲係數表）。
- 沒有文字層（掃描檔）→ 標 SCANNED，列入人工清單；本研究不做 OCR（列入限制）。
- 每個表輸出 rows 與 markdown；附表與條文的連結（哪幾條「依附表」）以 manifest 的 appendix_of 欄位為準。
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field


@dataclass
class AppendixDoc:
    file: str
    pages: int
    tables: list[dict] = field(default_factory=list)   # {page, rows, n_rows, n_cols}
    text: str = ""
    flags: list[str] = field(default_factory=list)


def parse_appendix_pdf(path: str, min_chars_per_page: int = 20) -> AppendixDoc:
    import pymupdf
    with pymupdf.open(path) as doc:
        out = AppendixDoc(file=path, pages=doc.page_count)
        texts = []
        for i, page in enumerate(doc):
            t = page.get_text("text")
            texts.append(t)
            try:
                for tb in page.find_tables().tables:
                    rows = [[(c or "").strip() for c in r] for r in tb.extract()]
                    out.tables.append({"page": i + 1, "rows": rows, "n_rows": len(rows),
                                       "n_cols": max((len(r) for r in rows), default=0)})
            except Exception as e:  # noqa: BLE001  find_tables 在少數 PDF 會失敗
                out.flags.append(f"TABLE_ERROR_p{i + 1}:{type(e).__name__}")
        out.text = "\n".join(texts)
        if sum(len(t.strip()) for t in texts) < min_chars_per_page * max(1, doc.page_count):
            out.flags.append("SCANNED")
        if not out.tables:
            out.flags.append("NO_TABLE_FOUND")
    return out


def rows_to_markdown(rows: list[list[str]]) -> str:
    if not rows:
        return ""
    w = max(len(r) for r in rows)
    rows = [[(c or "").replace("|", "\\|").replace("\n", " ") for c in r] + [""] * (w - len(r)) for r in rows]
    return "\n".join(["| " + " | ".join(rows[0]) + " |", "|" + "---|" * w] + ["| " + " | ".join(r) + " |" for r in rows[1:]])


# ---- 附表分類（決定處理方式）。先看檔名標題，標題只有「附表一」時看 PDF 前 300 字 ----
APPENDIX_KINDS = {
    "lookup": "查表係數（挫曲係數、減低率、效率、減壓表…）→ 結構化表格；連到公式變數（LOOKUP_IN）",
    "threshold": "數值門檻（容許濃度、臨界量、管制值…）→ 物質／條件 × 數值節點；驗證器可用",
    "list": "適用對象清單（有機溶劑、特定化學物質、危害性化學品…）→ 實體節點；決定條文是否適用",
    "classification": "分類與配置（事業之分類、特別危害健康作業、人力配置、檢查項目…）→ 類別節點；適用條件",
    "curriculum": "訓練課程與資格（課程、時數、師資…）→ MANAGEMENT；只連結不展開",
    "form": "表單格式（申請書、紀錄表、報備書…）→ 只保留中繼資料，不進推理",
    "figure": "附圖 → 只保留中繼資料（不做影像理解）",
    "other": "其他 → 人工判斷",
}
_KIND_RULES = [
    ("form", r"申請書|報告書|紀錄表|名冊|參考格式|協議書|報備書|申報表|合格證明|詢問書|資料內容|變更申請|補發|記載內容|執行紀錄|標示之格式"),
    ("curriculum", r"課程|時數|師資|資格|學歷"),
    ("lookup", r"係數|效率|減低率|減壓表|時間表|休息時間|限度|深度|代號|組群|遺漏減壓|巡潛|熱指數|加速度|等級"),
    ("threshold", r"容許|濃度|臨界量|管制值|噪音量|消費量|運作總量|換氣能力|製造或輸入量"),
    ("list", r"清單|一覽表|化學品$|有機溶劑$|特定化學物質$|管制性化學品$|分類與標示要項|設備及器具|儀器設備"),
    ("classification", r"分類|特別危害|認定表|人員表|人力配置|服務頻率|檢查項目|裝備表|適性|採行措施|評估表|製程安全資訊|控制措施|勞工參與|標準作業程序|教育訓練|承攬管理|啟動前|機械完整性|動火|變更管理|事故調查|緊急應變|符合性稽核|商業機密|收費基準|資訊項目"),
    ("figure", r"附圖"),
]


# 只用於「內文」的補充規則（標題規則 _KIND_RULES 先試；都沒中才用這些）。
# 來源：機械設備器具安全標準、壓力容器安全檢查構造標準的「標題只有編號」附表（P1 實測內文前段）。
_CONTENT_RULES = [
    ("list", r"不得使用之材料"),
    ("lookup", r"直徑.{0,6}單位|周速度|接觸寬度|試驗片數量|化學成分|撐縫片|安定度區分|最大停止時間|安裝器具"),
    ("classification", r"規費項目|費額|應採措施|特定粉塵發生源"),
    ("figure", r"堆高機.{0,12}(?:最高速度|傾斜軸|中心線)|(?:傾斜軸|安定度軸)"),
]
# 沒有表、沒有掃描、內文只有標題的短檔（例：附表十二窄道式堆高機）＝向量圖，以內文長度判斷
_FIGURE_MAX_CHARS = 40
_NUMBER_ONLY_RE = re.compile(r"^(?:附表|附圖|附件)[\s零〇一二三四五六七八九十百0-9之]*$")


def is_number_only_title(title: str) -> bool:
    """檔名標題只有編號（「附表」「附表十二」「附表二十五之一」），沒有說明文字。"""
    return bool(_NUMBER_ONLY_RE.match((title or "").strip()))


def _compact(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def classify_appendix_ex(title: str, first_text: str = "", n_first: int = 300, n_tables: int | None = None,
                         scanned: bool = False) -> tuple[str, str]:
    """回傳 (kind, basis)。basis：
    - by_filename：標題文字（非純編號）命中 _KIND_RULES；
    - by_content ：標題只有編號、或標題沒命中而改用內文前 n_first 字（空白已移除）命中 _KIND_RULES／_CONTENT_RULES；
    - unresolved ：仍為 other（標題與內文都沒有可用線索，例如掃描檔）。
    標題是「附圖」（檔名即說明）→ figure／by_filename。n_tables 有給且為 0、非掃描、內文 ≤ 40 字 → figure／by_content。
    """
    if (title or "").strip().startswith("附圖"):
        return "figure", "by_filename"
    if not is_number_only_title(title):
        for kind, pat in _KIND_RULES:
            if re.search(pat, title or ""):
                return kind, "by_filename"
    ft = _compact(first_text)[:n_first]
    if ft:
        for rules in (_KIND_RULES, _CONTENT_RULES):
            for kind, pat in rules:
                if re.search(pat, ft):
                    return kind, "by_content"
    if n_tables == 0 and not scanned and 0 < len(ft) <= _FIGURE_MAX_CHARS:
        return "figure", "by_content"
    return "other", "unresolved"


def classify_appendix(title: str, first_text: str = "") -> str:
    """title：檔名中「附表…」之後的部分（含「附表X」）；標題沒有說明時用內文前 300 字再判斷一次。"""
    for text in (title, first_text[:300]):
        for kind, pat in _KIND_RULES:
            if text and re.search(pat, text):
                return kind
    return "other"
