"""由 manifest 產生 DATA_SOURCES.md 的檔案清單段落（公開重現用）。只讀 data/raw，輸出到 results/DATA_SOURCES_table.md。"""
from __future__ import annotations
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rows(p: Path):
    if not p.exists():
        return []
    with p.open(encoding="utf-8-sig") as f:
        return [r for r in csv.DictReader(f) if r.get("file") and not r["file"].startswith("#")]


def main() -> None:
    out = ["## 法規 PDF（data/raw/laws/）", "", "| 檔名 | 法規名稱 | 類型 | 修正日 | 施行日 | 來源 | 下載日 | SHA-256（前 12 碼） |", "|---|---|---|---|---|---|---|---|"]
    for r in rows(ROOT / "data/raw/laws/manifest_laws.csv"):
        out.append(f"| {r['file']} | {r.get('law_name','')} | {r.get('doc_type','')} | {r.get('amended_on','')} | {r.get('effective_from','')} | {r.get('source_url','')} | {r.get('downloaded_on','')} | {(r.get('sha256') or '')[:12]} |")
    out += ["", "## 職災案例 PDF（data/raw/os_docs/）", "", "| 檔名 | 發布單位 | 類型 | 民國年 | 標題 | 來源 | 下載日 | SHA-256（前 12 碼） |", "|---|---|---|---|---|---|---|---|"]
    for r in rows(ROOT / "data/raw/os_docs/manifest_os_docs.csv"):
        out.append(f"| {r['file']} | {r.get('publisher','')} | {r.get('doc_kind','')} | {r.get('year_roc','')} | {r.get('title','')} | {r.get('source_url','')} | {r.get('downloaded_on','')} | {(r.get('sha256') or '')[:12]} |")
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results/DATA_SOURCES_table.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("-> results/DATA_SOURCES_table.md")


if __name__ == "__main__":
    main()
