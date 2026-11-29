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
from dataclasses import dataclass, field

FORMATS = {
    "A": {
        "start": r"一、\s*行業分類",
        "sections": [
            ("industry", r"一、\s*行業分類"), ("accident_type", r"二、\s*災害類型"), ("medium", r"三、\s*媒\s*介\s*物"),
            ("casualty", r"四、\s*罹災情形"), ("narrative", r"五、\s*(?:災害)?發生經過"), ("causes", r"六、\s*(?:災害)?原因分析"),
            ("countermeasures", r"七、\s*(?:災害)?防(?:止|災)對策"), ("photos", r"八、\s*(?:現場)?(?:示意圖|照片)"),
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
ROC_IN_TEXT = re.compile(r"(?:民國)?\s*(\d{2,3})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")


def pdf_text(path: str) -> str:
    """PyMuPDF 一般文字模式。不要用 pdftotext -layout：實測會把右側文字插進括號引用。"""
    import pymupdf
    with pymupdf.open(path) as doc:
        return "\n".join(p.get_text("text") for p in doc)


def detect_format(text: str) -> str | None:
    counts = {k: len(re.findall(v["start"], text)) for k, v in FORMATS.items()}
    k = max(counts, key=counts.get)
    return k if counts[k] > 0 else None


@dataclass
class Case:
    source: str
    idx: int
    fmt: str
    title: str
    fields: dict = field(default_factory=dict)
    codes: dict = field(default_factory=dict)
    event_date: str | None = None
    flags: list[str] = field(default_factory=list)


def _title_before(text: str, pos: int) -> str:
    lines = [l.strip() for l in text[max(0, pos - 200):pos].split("\n") if l.strip()]
    lines = [l for l in lines if not re.fullmatch(r"\d{1,3}|照片說明|.*頁", l)]
    if not lines:
        return ""
    # FORMAT_B 的案名常斷成兩行（「從事模板物料整理作業」「發生墜落致死職業災害」）
    plain = lambda l: len(l) <= 20 and not re.search(r"[：:。；]|^[一二三四五六七八九十壹貳參肆]+、", l)
    if len(lines) >= 2 and plain(lines[-1]) and plain(lines[-2]):
        return lines[-2] + lines[-1]
    return lines[-1]


def first_event_date(narrative: str) -> str | None:
    m = ROC_IN_TEXT.search(narrative or "")
    if not m:
        return None
    y, mo, d = (int(x) for x in m.groups())
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return None
    return f"{y + 1911:04d}-{mo:02d}-{d:02d}"


def split_cases(text: str, source: str, fmt: str | None = None) -> list[Case]:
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
            f[key] = re.sub(r"\s+", "", body.lstrip("：:"))
        # 下一案的案名會落在本案最後一段尾端，裁掉（以下一案起點前的案名長度估計）
        if i + 1 < len(starts):
            nxt_title = _title_before(text, starts[i + 1])
            last = list(f)[-1] if f else None
            if last and nxt_title and f[last].endswith(re.sub(r"\s+", "", nxt_title)):
                f[last] = f[last][: -len(re.sub(r"\s+", "", nxt_title))]
        codes = {k: (re.search(r"[（(](\d+)[)）]", f.get(k, "")) or [None, None])[1]
                 for k in ("industry", "accident_type", "medium")}
        c = Case(source=source, idx=i, fmt=fmt, title=_title_before(text, s), fields=f, codes=codes,
                 event_date=first_event_date(f.get("narrative", "")))
        for need in ("narrative", "countermeasures"):
            if need not in f:
                c.flags.append(f"MISSING_{need.upper()}")
        if fmt in ("B", "C") and not re.search(r"第\s*\d+\s*條", f.get("countermeasures", "")):
            c.flags.append("NO_EXPLICIT_CITATIONS")
        out.append(c)
    return out
