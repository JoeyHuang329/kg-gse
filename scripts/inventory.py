"""盤點 data/raw/：法規 PDF（各版本＋附表）、事故母體 JSON（公開網）、案例報告 PDF、處分紀錄（CSV/JSON）。

用法：python scripts/inventory.py            （只讀 data/raw，輸出到 data/interim/inventory/）
輸出：
  inventory.csv                     每個檔案一列（雜湊、頁數、文字層、格式、推定的法規名／民國年／附表類型）
  manifest_problems.md              命名、未登錄、hash 不符、疑似截斷的法規名稱、同法同年多檔
  manifest_suggestions_laws.csv     依檔名自動推定的 manifest 列（amended_on 需人工從「沿革」補成完整日期）
  frame_summary.md                  公開網 JSON：每年筆數、災害類型、機構、資料品質旗標
接受兩種法規檔名（以使用者目前的命名為主）：
  <法規名稱>_<民國年>年修正.pdf         例：職業安全衛生設施規則_113年修正.pdf
  <法規名稱>_附表<編號與標題>.pdf         例：勞工作業場所容許暴露標準_附表一空氣中有害物容許濃度.PDF
  （亦接受舊規範 <法規名稱>__YYYY-MM-DD.pdf）
本腳本絕不寫入 data/raw/。
"""
from __future__ import annotations
import csv, json, re, sys, hashlib, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "interim" / "inventory"
LAW_YEAR_RE = re.compile(r"^(?P<law>.+?)_(?P<roc>\d{2,3})年(?P<amend>修正)?\.pdf$", re.I)
LAW_DATE_RE = re.compile(r"^(?P<law>.+?)__(?P<date>\d{4}-\d{2}-\d{2})\.pdf$", re.I)
APPX_RE = re.compile(r"^(?P<law>.+?)_(?P<app>(?:附表|附圖|附件).*)\.pdf$", re.I)
FRAME_RE = re.compile(r"^A17000000J-030238-.+?_重大職業災害公開網(?P<roc>\d{2,3})年\.json$")


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read_manifest(p: Path) -> dict[str, dict]:
    if not p.exists():
        return {}
    with p.open(encoding="utf-8-sig") as f:
        return {r["file"]: r for r in csv.DictReader(f) if r.get("file") and not r["file"].startswith("#")}


def pdf_info(p: Path) -> dict:
    import pymupdf
    with pymupdf.open(p) as doc:
        texts = [pg.get_text("text") for pg in doc]
    full = "\n".join(texts)
    return {"pages": len(texts), "chars": len(full), "scanned_guess": len(full) < 30 * max(1, len(texts)), "_text": full}


def os_doc_meta(rel: str, name: str, n_cases: int) -> dict:
    """報告 PDF 的 publisher（依 reports/<publisher>/ 資料夾）、year_roc（檔名）、doc_kind。檔名不必符合 41 的命名規範。"""
    parts = rel.split("/")
    publisher = parts[1] if len(parts) > 2 and parts[0] == "reports" else "other"
    m = (re.match(r"^(\d{3})_", name) or re.search(r"(?<!\d)(1[01]\d)年", name)
         or re.match(r"^(1[01]\d)\d{6,7}\.pdf$", name, re.I))
    out = {"publisher": publisher, "doc_kind": "compilation" if publisher == "osha" or n_cases > 1 else "single"}
    if m:
        out["year_roc"] = int(m.group(1))
    return out


def main() -> int:
    from kggse.cases import detect_format, FORMATS
    from kggse.appendix import classify_appendix
    OUT.mkdir(parents=True, exist_ok=True)
    rows, problems, sugg = [], [], []

    # ---------- 法規 ----------
    mf = read_manifest(RAW / "laws" / "manifest_laws.csv")
    law_files = sorted(p for p in (RAW / "laws").rglob("*") if p.suffix.lower() == ".pdf")
    law_names = set()
    parsed = []
    for p in law_files:
        rel = p.relative_to(RAW / "laws").as_posix()
        r = {"area": "laws", "file": rel, "sha256": sha256(p), "bytes": p.stat().st_size}
        m1, m2, m3 = LAW_YEAR_RE.match(p.name), LAW_DATE_RE.match(p.name), APPX_RE.match(p.name)
        try:
            info = pdf_info(p)
        except Exception as e:  # noqa: BLE001
            info = {"error": f"{type(e).__name__}: {e}", "_text": ""}
        text = info.pop("_text", "")
        r.update(info)
        if m3:
            r.update(doc_type="appendix", law_name=m3.group("law"), appendix=m3.group("app"),
                     appendix_kind=classify_appendix(m3.group("app"), text))
        elif m1 or m2:
            m = m1 or m2
            r.update(doc_type="law_text", law_name=m.group("law"),
                     roc_year=int(m1.group("roc")) if m1 else int(m2.group("date")[:4]) - 1911)
            hn = re.search(r"法規名稱[：:]\s*(\S+)", text)
            hd = re.search(r"(修正|公布|發布)日期[：:]\s*民國\s*(\d+)\s*年\s*(\d+)\s*月\s*(\d+)\s*日", text)
            r["pdf_law_name"] = hn.group(1) if hn else ""
            if hd:
                r["pdf_date"] = f"{int(hd.group(2)) + 1911:04d}-{int(hd.group(3)):02d}-{int(hd.group(4)):02d}"
                if m1 and int(hd.group(2)) != int(m1.group("roc")):
                    problems.append(f"- 檔名年份與 PDF 表頭不一致：`{rel}`（表頭 {hd.group(2)} 年）")
            if r["pdf_law_name"] and r["pdf_law_name"] != r["law_name"]:
                problems.append(f"- 檔名法規名稱與 PDF 表頭不同：`{rel}` → 表頭「{r['pdf_law_name']}」（截斷或改名？）")
            if m1 and not m1.group("amend"):
                problems.append(f"- 檔名缺「修正」：`{rel}`（可能是發布版；請在 manifest notes 說明）")
            r["n_articles_guess"] = len(re.findall(r"(?m)^\s*第\s*\d+(?:-\d+)?\s*條\s*$", text))
            law_names.add(r["law_name"])
        else:
            r["doc_type"] = "UNKNOWN"
            problems.append(f"- 命名無法辨識：`laws/{rel}`")
        if rel not in mf:
            sugg.append({"file": rel, "law_name": r.get("pdf_law_name") or r.get("law_name", ""), "doc_type": r.get("doc_type", ""),
                         "amended_on": r.get("pdf_date", ""), "effective_from": "", "appendix_of": "",
                         "appendix_kind": r.get("appendix_kind", ""), "renamed_from": "", "source_url": "",
                         "downloaded_on": "", "sha256": r["sha256"], "notes": ""})
        elif mf[rel].get("sha256") and mf[rel]["sha256"] != r["sha256"]:
            problems.append(f"- hash 不符：`laws/{rel}`")
        rows.append(r)
        parsed.append(r)
    # 附表所屬法規名稱是否存在於全文檔；疑似截斷名稱
    for r in parsed:
        if r.get("doc_type") == "appendix" and r["law_name"] not in law_names:
            problems.append(f"- 附表找不到對應的法規全文檔：`{r['file']}`")
    for a in law_names:
        for b in law_names:
            if a != b and b.startswith(a) and len(b) - len(a) <= 4:
                problems.append(f"- 疑似截斷的法規名稱：「{a}」可能是「{b}」")
    years = collections.defaultdict(list)
    for r in parsed:
        if r.get("doc_type") == "law_text":
            years[(r["law_name"], r.get("roc_year"))].append(r["file"])
    for (law, y), fs in years.items():
        if len(fs) > 1:
            problems.append(f"- 同一法規同一年有多個檔案（同年多次修正？）：{law} {y} 年 → {fs}")
    # 沿革比對：manifest 中「# 沿革,<法規>,<日期;日期;…>」註解列 → 檢查每個修正日期（民國年）都有對應的版本檔
    mpath = RAW / "laws" / "manifest_laws.csv"
    if mpath.exists():
        for line in mpath.read_text(encoding="utf-8-sig").splitlines():
            m = re.match(r"^#\s*沿革\s*,\s*([^,]+?)\s*,\s*(.+)$", line)
            if not m:
                continue
            law, dates = m.group(1), [d.strip() for d in re.split(r"[;；]", m.group(2)) if d.strip()]
            have = {r.get("roc_year") for r in parsed if r.get("doc_type") == "law_text" and r["law_name"] == law}
            for d in dates:
                y = int(d[:4]) - 1911 if re.match(r"\d{4}-", d) else None
                if y and y not in have:
                    problems.append(f"- **缺版本**：{law} 於 {d} 修正（民國 {y} 年），data/raw/laws 沒有對應檔案")
    no_version_appx = sum(1 for r in parsed if r.get("doc_type") == "appendix")
    if no_version_appx:
        problems.append(f"- {no_version_appx} 個附表檔名沒有版本年份：預設屬於該法規**最新版本**（manifest 可改）；舊版附表內容若不同需另外下載")

    # ---------- 案例相關（os_docs） ----------
    mfd = read_manifest(RAW / "os_docs" / "manifest_os_docs.csv")
    sugg_docs = []
    frame_files, frame_summary = [], []
    for p in sorted((RAW / "os_docs").rglob("*")):
        if not p.is_file() or p.name.startswith("manifest_"):
            continue
        rel = p.relative_to(RAW / "os_docs").as_posix()
        r = {"area": "os_docs", "file": rel, "sha256": sha256(p), "bytes": p.stat().st_size}
        if p.suffix.lower() == ".json" and FRAME_RE.match(p.name):
            r["doc_type"] = "frame_pacs"
            frame_files.append(p)
        elif p.suffix.lower() == ".pdf":
            try:
                info = pdf_info(p)
                text = info.pop("_text")
                r.update(info)
                fmt = detect_format(text)
                r.update(doc_type="report", format=fmt or "UNKNOWN",
                         n_cases_guess=len(re.findall(FORMATS[fmt]["start"], text)) if fmt else 0,
                         n_citations=len(re.findall(r"第\s*\d+\s*條", text)))
            except Exception as e:  # noqa: BLE001
                r["error"] = f"{type(e).__name__}: {e}"
        elif p.suffix.lower() in (".csv", ".json", ".xlsx", ".ods"):
            r["doc_type"] = "penalty_or_other"
        else:
            r["doc_type"] = "UNKNOWN"
        if r.get("doc_type") == "report":
            r.update(os_doc_meta(rel, p.name, r.get("n_cases_guess", 0)))
        if rel not in mfd:
            problems.append(f"- 未登錄於 manifest_os_docs：`{rel}`")
            if r.get("doc_type") == "report":
                sugg_docs.append({"file": rel, "publisher": r["publisher"], "doc_kind": r["doc_kind"],
                                  "year_roc": r.get("year_roc", ""), "title": Path(p.name).stem.split("_", 1)[-1],
                                  "source_url": "", "downloaded_on": "", "sha256": r["sha256"],
                                  "notes": f"format={r.get('format')}; 自動推定"})
        rows.append(r)
    if frame_files:
        from kggse.pacs import load_frame
        fr = load_frame(frame_files)
        by_year = collections.Counter(c.year for c in fr)
        flags = collections.Counter(f for c in fr for f in c.flags)
        acc = collections.Counter(c.accident_type for c in fr).most_common(8)
        frame_summary = [f"# 公開網母體摘要（{len(fr)} 筆，{len(frame_files)} 個檔）", "",
                         "| 年 | 筆數 |", "|---|---|"] + [f"| {y} | {n} |" for y, n in sorted(by_year.items(), key=lambda x: (x[0] is None, x[0]))]
        frame_summary += ["", "資料品質旗標：" + "、".join(f"{k} {v}" for k, v in flags.most_common()),
                          "", "災害類型前 8：" + "、".join(f"{k or '（空）'} {v}" for k, v in acc)]
        (OUT / "frame_summary.md").write_text("\n".join(frame_summary) + "\n", encoding="utf-8")
    if not any(r.get("doc_type") == "report" for r in rows):
        problems.append("- **os_docs 沒有任何案例報告 PDF**：公開網 JSON 只有事故中繼資料（無發生經過、無違反條文），"
                        "主任務需要報告（見 docs/plans/41 第四輪）")

    keys = sorted({k for r in rows for k in r})
    with (OUT / "inventory.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)
    if sugg:
        with (OUT / "manifest_suggestions_laws.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(sugg[0])); w.writeheader(); w.writerows(sugg)
    if sugg_docs:
        with (OUT / "manifest_suggestions_os_docs.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(sugg_docs[0])); w.writeheader(); w.writerows(sugg_docs)
    (OUT / "manifest_problems.md").write_text("# manifest 檢查\n\n" + ("\n".join(problems) or "（沒有問題）") + "\n", encoding="utf-8")
    kinds = collections.Counter(r.get("appendix_kind") for r in rows if r.get("doc_type") == "appendix")
    print(f"laws: {sum(r.get('doc_type') == 'law_text' for r in rows)} 版本 / {len(law_names)} 部法規；附表 {sum(kinds.values())}（{dict(kinds)}）")
    print(f"os_docs: frame JSON {len(frame_files)}、報告 PDF {sum(r.get('doc_type') == 'report' for r in rows)}、"
          f"處分／其他 {sum(r.get('doc_type') == 'penalty_or_other' for r in rows)}；problems: {len(problems)}")
    print(f"-> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
