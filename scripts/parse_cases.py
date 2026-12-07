"""報告 PDF → 案件（61 §1.3、63 §1.2；P3）。只讀 data/raw。

用法：python scripts/parse_cases.py [--config configs/data.yaml]
輸入：data/raw/os_docs/reports/{osha,taichung}/*.pdf（跳過 reports/pacs/、FORMAT_B／C、UNKNOWN、沒有任何條號的檔）
輸出（data/interim/cases/）：
  cases_raw.jsonl       事故日 ≥ event_window.start 的案件（每案：case_id、source、period、event_date、段落、旗標…）
  cases_excluded.jsonl  被排除的案件（NO_EVENT_DATE／BEFORE_WINDOW），只有中繼資料與原因
  files.csv             每個 PDF 的處理結果（格式、案件數、跳過原因）
  unknown_formats.md    UNKNOWN 檔逐份原因（找到哪些段落標題、缺哪些）
  sample10.csv          隨機 10 案（seed 20261127）供人工對照案名、事故日、段落邊界
  parse_report.md       案件數 × source × period、NO_EVENT_DATE、DATE_MISMATCH
case_id：<source>-<民國年>-<檔案序 3 碼>-<案序 2 碼>（docs/context/01）；民國年取檔名／檔案所屬年度。
"""
from __future__ import annotations
import argparse, collections, csv, json, random, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.cases import (FORMATS, clean_pages, collect_type_names, detect_format, pdf_pages_raw, period_of,  # noqa: E402
                         split_cases, strip_running_lines, type_tab_agrees, header_title,
                         find_names, mask_known_names, scan_names, name_contexts, use_name_decisions,
                         cause_contains_measures)
from kggse.textnorm import norm_text  # noqa: E402

REPORTS = ROOT / "data" / "raw" / "os_docs" / "reports"
OUT = ROOT / "data" / "interim" / "cases"
PUBLISHERS = ("osha", "taichung")          # pacs：MVS 跳過（使用者 e）
SINGLE = {"taichung"}                      # 單案報告的來源（一檔通常一案）
CITE_RE = re.compile(r"第\s*\d+\s*條")


def year_roc_of(name: str) -> int | None:
    m = re.match(r"^(\d{3})_", name) or re.search(r"(?<!\d)(1[01]\d)\s*年", name)
    return int(m.group(1)) if m else None


def section_probe(text: str) -> dict:
    """UNKNOWN 檔：每個 FORMAT 找到幾個段落標題，以及看起來像段落標題的行（前 12 個）。"""
    found = {fmt: [k for k, p in spec["sections"] if re.search(p, text)] for fmt, spec in FORMATS.items()}
    heads = re.findall(r"(?m)^\s*([一二三四五六七八九十壹貳參肆][、.,，]\s*\S{0,10})", text)
    return {"found": found, "heads": heads[:12]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/data.yaml")
    args = ap.parse_args()
    import yaml
    cfg = yaml.safe_load((ROOT / args.config).read_text(encoding="utf-8"))
    start = cfg.get("event_window", {}).get("start", "2014-07-03")
    boundary = cfg.get("period", {}).get("boundary", "2019-01-01")
    seed = cfg.get("split_rule", {}).get("seed", 20261127)
    OUT.mkdir(parents=True, exist_ok=True)

    files, kept, excluded, unknown, name_rows = [], [], [], [], []
    # 人名判定的人工決定（持久檔，不隨 name_scan 重產而消失）：name,decision(y/n),note
    # 舊版 name_scan.csv 中 confirmed? 欄已填者也併入（y＝人名、n＝誤判）
    dec_f = OUT / "name_decisions.csv"
    decisions: dict[str, str] = {}
    if dec_f.exists():
        with dec_f.open(encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                if r.get("name") and (r.get("decision") or "").strip().lower() in ("y", "n"):
                    decisions[r["name"]] = r["decision"].strip().lower()
    if (OUT / "name_scan.csv").exists():
        with (OUT / "name_scan.csv").open(encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                d = (r.get("confirmed?") or "").strip().lower()
                if d in ("y", "n", "是", "否") and r.get("name"):
                    decisions.setdefault(r["name"], "y" if d in ("y", "是") else "n")
    with dec_f.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh); w.writerow(["name", "decision"])
        w.writerows(sorted(decisions.items()))
    use_name_decisions(yes=[n for n, d in decisions.items() if d == "y"], no=[n for n, d in decisions.items() if d == "n"])
    mask_ctx = []
    seq = collections.Counter()
    raw = {}   # (pub, Path) → 正規化後的逐頁文字
    for pub in PUBLISHERS:
        for p in sorted((REPORTS / pub).glob("*")):
            if p.suffix.lower() == ".pdf":
                raw[(pub, p)] = [norm_text(x) for x in pdf_pages_raw(str(p))]
    # 側欄災害類型標籤的名稱表：取自資料中「二、災害類型」實際出現過的值
    type_names = collect_type_names("\n".join(pg) for pg in raw.values())
    (OUT / "type_names.json").write_text(json.dumps(type_names, ensure_ascii=False, indent=1), encoding="utf-8")
    clean_tot = collections.Counter()
    for (pub, p), pages in raw.items():
            rel = p.relative_to(REPORTS.parent).as_posix()          # reports/<pub>/<file>
            yr = year_roc_of(p.name)
            pages, cst = clean_pages(pages, type_names)             # 頁碼（每頁首末行）、側欄標籤、照片說明標題
            clean_tot.update(cst)
            pages, removed = strip_running_lines(pages) if pub in SINGLE else (pages, [])   # 只對單案 PDF（彙編會誤刪條列）
            text = "\n".join(pages)
            fmt = detect_format(text)
            row = {"file": rel, "source": pub, "year_roc": yr, "format": fmt or "UNKNOWN", "n_cases": 0, "n_kept": 0,
                   "n_citations": len(CITE_RE.findall(text)), "running_lines_removed": len(removed), "skip": ""}
            if fmt is None:
                row["skip"] = "UNKNOWN_FORMAT"
                unknown.append((rel, section_probe(text), len(text)))
            elif fmt != "A":
                row["skip"] = f"FORMAT_{fmt}"
            elif not row["n_citations"]:
                row["skip"] = "NO_CITATIONS"
            files.append(row)
            if row["skip"]:
                continue
            seq[(pub, yr)] += 1
            fno = seq[(pub, yr)]
            cases = split_cases(text, rel, "A", publisher=pub)
            first_start = re.search(FORMATS["A"]["start"], text).start()
            row["n_cases"] = len(cases)
            for c in cases:
                c.period = period_of(c.event_date, boundary)
                if pub in SINGLE and len(cases) > 1:
                    c.flags.append("MULTI_CASE_IN_FILE")
                if pub in SINGLE and c.idx == 0 and (ht := header_title(text, first_start)):
                    c.title = ht                                   # 單案：檔頭全部案名行（避免斷行只取到後半）
                if not c.title and pub in SINGLE:
                    c.title = re.sub(r"^\d{3}_", "", p.stem)
                    c.flags.append("TITLE_FROM_FILENAME")
                if c.event_date and yr and abs((int(c.event_date[:4]) - 1911) - yr) > 1:
                    c.flags.append("DATE_MISMATCH")
                cid = f"{pub}-{yr}-{fno:03d}-{c.idx + 1:02d}"
                # 人名遮蔽（CC-7）：整案文字一起判定（列舉句型可跨行），再遮蔽所有欄位中的同名
                whole = "\n".join([c.title] + list(c.fields.values()))
                masked = find_names(whole)
                for h in name_contexts(whole, masked):
                    mask_ctx.append({"case_id": cid, **h})
                for k, v in list(c.fields.items()) + [("title", c.title)]:
                    for h in scan_names(v, handled=masked):
                        name_rows.append({"case_id": cid, "field": k, **h, "decision": ""})
                if masked:
                    for k in list(c.fields):
                        c.fields[k] = mask_known_names(c.fields[k], masked)
                    c.title = mask_known_names(c.title, masked)
                if masked:
                    c.flags.append("NAME_MASKED")
                if cause_contains_measures(c.fields.get("causes", "")):
                    c.flags.append("CAUSE_CONTAINS_MEASURES")
                rec = {"case_id": cid, "source": pub, "source_file": rel,
                       "year_roc": yr, "fmt": c.fmt, "title": c.title, "event_date": c.event_date, "period": c.period,
                       "industry": c.fields.get("industry"), "accident_type": c.accident_type, "agent": c.agent,
                       "deaths": c.deaths, "codes": c.codes, "accident_code": c.accident_code, "agent_code": c.agent_code,
                       "narrative": c.fields.get("narrative", ""),
                       "cause": c.fields.get("causes", ""), "measures_raw": c.fields.get("countermeasures", ""),
                       "type_tab": c.type_tab, "fields": c.fields, "flags": sorted(set(c.flags))}
                if c.type_tab and type_tab_agrees(c.type_tab["name"], c.accident_type) is False:
                    rec["flags"] = sorted(set(rec["flags"]) | {"TYPE_TAB_MISMATCH"})
                if not c.event_date:
                    excluded.append({k: rec[k] for k in ("case_id", "source", "source_file", "title", "flags")} | {"reason": "NO_EVENT_DATE"})
                elif c.event_date < start:
                    excluded.append({k: rec[k] for k in ("case_id", "source", "source_file", "title", "event_date", "flags")} | {"reason": "BEFORE_WINDOW"})
                elif "countermeasures" not in c.fields:          # 沒有對策段 → 沒有 gold（62 §1）
                    excluded.append({k: rec[k] for k in ("case_id", "source", "source_file", "title", "event_date", "flags")} | {"reason": "MISSING_COUNTERMEASURES"})
                else:
                    kept.append(rec)
                    row["n_kept"] += 1

    # TYPE_CODE_MISMATCH：同一災害類型名稱的代碼（整數）以資料中的眾數為準；不一致者標記
    def tname(x):
        return re.sub(r"[;；,，/]", "、", re.sub(r"[\s。]", "", x or ""))
    by_name = collections.defaultdict(collections.Counter)
    for r in kept:
        if r["accident_type"] and r["accident_code"] is not None:
            by_name[tname(r["accident_type"])][r["accident_code"]] += 1
    modal = {n: c.most_common(1)[0] for n, c in by_name.items()}
    code_mm = []
    for r in kept:
        n = tname(r["accident_type"])
        if r["accident_code"] is not None and n in modal:
            mc, cnt = modal[n]
            if r["accident_code"] != mc and cnt >= 3:
                r["flags"] = sorted(set(r["flags"]) | {"TYPE_CODE_MISMATCH"})
                code_mm.append((r["case_id"], r["accident_type"], r["accident_code"], mc))
    with (OUT / "name_scan.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["case_id", "field", "name", "action", "ctx", "decision"])
        w.writeheader(); w.writerows(name_rows)
    with (OUT / "name_mask_sample20.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["case_id", "name", "ctx", "ok?"])
        w.writeheader()
        w.writerows({**r, "ok?": ""} for r in random.Random(seed).sample(mask_ctx, min(20, len(mask_ctx))))

    with (OUT / "cases_raw.jsonl").open("w", encoding="utf-8") as f:
        for r in kept:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with (OUT / "cases_excluded.jsonl").open("w", encoding="utf-8") as f:
        for r in excluded:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with (OUT / "files.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(files[0])); w.writeheader(); w.writerows(files)

    # UNKNOWN 逐份原因
    lines = [f"# UNKNOWN 格式（{len(unknown)} 份）", ""]
    for rel, pr, n in unknown:
        best = max(pr["found"], key=lambda k: len(pr["found"][k]))
        lines += [f"## `{rel}`（{n} 字）",
                  f"- 最接近 FORMAT_{best}：找到 {pr['found'][best]}；"
                  f"缺 {[k for k, _ in FORMATS[best]['sections'] if k not in pr['found'][best]]}",
                  f"- 行首段落標題：{pr['heads'] or '（無）'}",
                  "- 原因：" + ("沒有任何「一、二、…」段落標題（非 FORMAT_A 版面或掃描）" if not pr["heads"]
                                else "有段落標題但起點「一、行業…」不符（標題寫法不同或缺第一段）"), ""]
    (OUT / "unknown_formats.md").write_text("\n".join(lines), encoding="utf-8")

    # 隨機 10 案（全體）＋臺中市 10 案（ge2019 7、le2018 3）；同一 seed
    def write_sample(path, rows):
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["case_id", "source_file", "title", "event_date", "period", "type_tab", "flags", "narrative_head",
                        "narrative_tail", "cause_head", "cause_tail", "measures_head", "measures_tail", "ok?", "note"])
            for r in rows:
                tt = f"{r['type_tab']['name']}{r['type_tab']['num']}" if r.get("type_tab") else ""
                w.writerow([r["case_id"], r["source_file"], r["title"], r["event_date"], r["period"], tt, ";".join(r["flags"]),
                            r["narrative"][:80], r["narrative"][-40:], r["cause"][:40], r["cause"][-40:],
                            r["measures_raw"][:60], r["measures_raw"][-40:], "", ""])
    write_sample(OUT / "sample10.csv", random.Random(seed).sample(kept, min(10, len(kept))))
    tc = []
    for per, k in (("ge2019", 7), ("le2018", 3)):
        pool = [r for r in kept if r["source"] == "taichung" and r["period"] == per]
        tc += random.Random(seed).sample(pool, min(k, len(pool)))
    write_sample(OUT / "sample10_taichung.csv", tc)

    # 摘要
    tab = collections.Counter((r["source"], r["period"]) for r in kept)
    no_date = sum(1 for r in excluded if r["reason"] == "NO_EVENT_DATE")
    before = sum(1 for r in excluded if r["reason"] == "BEFORE_WINDOW")
    mism = sum(1 for r in kept if "DATE_MISMATCH" in r["flags"])
    skips = collections.Counter(r["skip"] or "OK" for r in files)
    fl = collections.Counter(f for r in kept for f in r["flags"])
    rep = ["# parse_cases 報告", "",
           f"PDF：{len(files)} 份（" + "、".join(f"{k} {v}" for k, v in skips.items()) + "）", "",
           "| source | le2018 | ge2019 | 合計 |", "|---|---|---|---|"]
    for pub in PUBLISHERS:
        rep.append(f"| {pub} | {tab[(pub, 'le2018')]} | {tab[(pub, 'ge2019')]} | {tab[(pub, 'le2018')] + tab[(pub, 'ge2019')]} |")
    rep.append(f"| 合計 | {sum(v for (s, p), v in tab.items() if p == 'le2018')} | "
               f"{sum(v for (s, p), v in tab.items() if p == 'ge2019')} | {len(kept)} |")
    rep += ["", f"- 切出案件：{len(kept) + len(excluded)}；收錄（事故日 ≥ {start}）{len(kept)}",
            f"- 排除：NO_EVENT_DATE {no_date}、BEFORE_WINDOW {before}",
            f"- DATE_MISMATCH（收錄案件中，事故年與檔案年度差 > 1 年）：{mism}",
            f"- 逐頁清理：頁碼 {clean_tot['page_numbers']}、側欄標籤 {clean_tot['type_tabs']}、照片說明標題 {clean_tot['captions']}"
            f"（類型名稱表 {len(type_names)} 個 → type_names.json）",
            f"- 有側欄標籤的收錄案件：{sum(1 for r in kept if r['type_tab'])}；TYPE_TAB_MISMATCH {sum(1 for r in kept if 'TYPE_TAB_MISMATCH' in r['flags'])}",
            f"- 排除 MISSING_COUNTERMEASURES（沒有對策段，無 gold）：{sum(1 for r in excluded if r['reason'] == 'MISSING_COUNTERMEASURES')}",
            f"- 人名遮蔽：{len({(r['case_id'], r['name']) for r in mask_ctx})} 個（案件×姓名）、相異姓名 {len({r['name'] for r in mask_ctx})}、"
            f"案件 {len({r['case_id'] for r in mask_ctx})}（收錄案件中 NAME_MASKED {sum(1 for r in kept if 'NAME_MASKED' in r['flags'])}）；"
            f"name_scan.csv 剩 {len(name_rows)} 筆未處理疑似項",
            f"- CAUSE_CONTAINS_MEASURES：{sum(1 for r in kept if 'CAUSE_CONTAINS_MEASURES' in r['flags'])}；TYPE_CODE_MISMATCH：{len(code_mm)}",
            "- 收錄案件旗標：" + "、".join(f"{k} {v}" for k, v in fl.most_common())]
    (OUT / "parse_report.md").write_text("\n".join(rep) + "\n", encoding="utf-8")
    rates = ["", "| source | n | accident_type | accident_code | agent | agent_code | deaths |", "|---|---|---|---|---|---|---|"]
    for pub in PUBLISHERS:
        S = [r for r in kept if r["source"] == pub]
        pct = lambda k: f"{sum(1 for r in S if r.get(k) not in (None, '')) / max(1, len(S)):.1%}"
        rates.append(f"| {pub} | {len(S)} | {pct('accident_type')} | {pct('accident_code')} | {pct('agent')} | {pct('agent_code')} | {pct('deaths')} |")
    rep += ["", "抽取率（非空比例）："] + rates + ["", "TYPE_CODE_MISMATCH："] + [f"- {a} {b}（{c}，眾數 {d}）" for a, b, c, d in code_mm]
    (OUT / "parse_report.md").write_text("\n".join(rep) + "\n", encoding="utf-8")
    print("\n".join(rep))
    print(f"UNKNOWN：{len(unknown)} 份 → {(OUT / 'unknown_formats.md').relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
