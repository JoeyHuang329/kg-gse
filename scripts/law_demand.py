"""「要下載哪些法規、哪些年份的版本？」——掃描 data/raw/os_docs 的案例 PDF，統計被引用的法規名稱與年份範圍。

用法：python scripts/law_demand.py
輸出：data/interim/inventory/law_demand.csv（法規名稱, 引用次數, 最早年份, 最晚年份, 是否已在 manifest_laws）
建議：對每部法規，下載「最早年份當時有效的版本」到「最晚年份當時有效的版本」之間的**所有**版本，以及現行版本。
年份用報告的民國年（檔名或案件日期），只是下載指引；正式的版本綁定在 P4 以案件 event_date 計算。
"""
from __future__ import annotations
import csv, re, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
LAW_NAME_RE = re.compile(r"((?:(?![第條項款目暨、])[\u4e00-\u9fff]){2,30}?(?:法施行細則|施行細則|法|規則|標準|辦法|準則|細則))第\s*[\d一二三四五六七八九十百]+\s*條")
STOP_PREFIX = ("依", "違反", "及", "暨", "與", "或", "並", "之", "按", "經", "未依", "依據", "規定", "應依")


def scan_law_names(text: str) -> list[str]:
    from kggse.citations import normalize
    t = normalize(text)
    out = []
    for m in LAW_NAME_RE.finditer(t):
        name = m.group(1)
        for p in STOP_PREFIX:
            if name.startswith(p) and len(name) > len(p) + 2:
                name = name[len(p):]
        out.append(name)
    return out


def main() -> None:
    import pymupdf
    from kggse.cases import split_cases, detect_format
    docs = sorted((ROOT / "data/raw/os_docs").rglob("*.pdf"))
    stats = defaultdict(lambda: {"n": 0, "years": set()})
    for p in docs:
        with pymupdf.open(p) as d:
            text = "\n".join(pg.get_text("text") for pg in d)
        cases = split_cases(text, p.name) if detect_format(text) else []
        units = [(c.event_date[:4] if c.event_date else None, c.fields.get("countermeasures", "") + c.fields.get("causes", ""))
                 for c in cases] or [(None, text)]
        m = re.match(r"[a-z_]+__(\d{2,3})__", p.name)
        file_year = str(int(m.group(1)) + 1911) if m else None
        for y, body in units:
            for name in scan_law_names(body):
                s = stats[name]; s["n"] += 1
                if y or file_year:
                    s["years"].add(int(y or file_year))
    have = set()
    mf = ROOT / "data/raw/laws/manifest_laws.csv"
    if mf.exists():
        with mf.open(encoding="utf-8-sig") as f:
            have = {r.get("law_name", "") for r in csv.DictReader(f) if r.get("file") and not r["file"].startswith("#")}
    out = ROOT / "data/interim/inventory/law_demand.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(stats.items(), key=lambda kv: -kv[1]["n"])
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(["law_name", "n_citations", "first_year", "last_year", "in_manifest"])
        for name, s in rows:
            ys = sorted(s["years"])
            w.writerow([name, s["n"], ys[0] if ys else "", ys[-1] if ys else "", "yes" if name in have else "no"])
    print(f"{len(docs)} PDFs, {len(rows)} 個法規名稱（含簡稱與錯字，需人工合併）-> {out}")
    for name, s in rows[:25]:
        ys = sorted(s["years"]); print(f"  {s['n']:5d}  {name}  {ys[0] if ys else ''}–{ys[-1] if ys else ''}")


if __name__ == "__main__":
    main()
