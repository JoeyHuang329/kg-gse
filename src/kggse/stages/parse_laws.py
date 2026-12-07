"""P1：法規 PDF → 結構化 JSON（版本＋附表）、解析報告、人工抽樣表。

    python -m kggse.stages.parse_laws --config configs/data.yaml [--force] [--only <子字串>] [--workers 8]

輸入  data/raw/laws/*.pdf（版本檔與附表檔；manifest_laws.csv 有列就以它為準，沒有列就用 PDF 表頭並打旗標）
輸出  data/interim/laws/<版本ID>.json          每個版本一個（條／項／款／目、框線表格、公式、數值、參照、但書…）
      data/interim/laws/_index.jsonl           續跑用索引（來源檔 sha256 → 輸出檔）
      data/interim/appendix/<法規>__<附表編號>.json   每個附表一個
      data/interim/appendix/appendix_types.csv
      data/interim/laws/parse_report.md、spot_check_10.md
版本 ID = <正規法規名>@<effective_from>（docs/context/01_data_contract.md）。
  - 正規法規名：檔名名稱（使用者的分組）；檔名被截斷時用 PDF 表頭（aliases 或前綴比對）。檔名與表頭不同但不是截斷
    （例：船舶清艙解體職業安全規則 ↔ 表頭「船舶清艙解體勞工安全規則」）→ 以檔名為準、表頭存 law_name_at_version、
    打 NAME_DIFFERS_FILE_VS_HEADER，並列入報告「待使用者確認」。
  - effective_from：manifest.effective_from → manifest.amended_on → PDF 表頭「施行日期」（僅單一法規列印版有）
    → PDF 表頭修正／發布日期（打 EFFECTIVE_DATE_ASSUMED）。manifest 補齊後請 --force 重跑（ID 會變）。
"""
from __future__ import annotations
import csv, json, random, re, sys, unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

from .common import ROOT, load_config, parse_args

LAW_YEAR_RE = re.compile(r"^(?P<law>.+?)_(?P<roc>\d{2,3})年(?P<amend>修正)?\.pdf$", re.I)
LAW_DATE_RE = re.compile(r"^(?P<law>.+?)__(?P<date>\d{4}-\d{2}-\d{2})\.pdf$", re.I)
APPX_RE = re.compile(r"^(?P<law>.+?)_(?P<app>(?:附表|附圖|附件).*)\.pdf$", re.I)
# 國字編號要依文法比對（百／十／個位各至多一位），否則「附表九一般體格…」「附表十四一般安全…」會把「一般」的「一」吃進編號
_CN_NUM = r"(?:[一二三四五六七八九]?百)?(?:[零〇]?[一二三四五六七八九]?十)?[一二三四五六七八九]?"
_CN_NE = rf"(?=[零〇一二三四五六七八九十百]){_CN_NUM}"          # 非空的國字數字
_NO = rf"(?:[0-9]+|{_CN_NUM})(?:之(?:[0-9]+|{_CN_NE}))?"
APPX_NO_RE = re.compile(rf"^(?P<label>附表|附圖|附件)(?P<no>{_NO})(?P<rest>.*)$")
APPX_TOKEN_RE = re.compile(rf"(附表|附圖|附件)({_NO})")
SEED = 20261129


# ------------------------------------------------------------------ 設定與 manifest
def _paths(cfg: dict) -> dict[str, Path]:
    interim = ROOT / cfg.get("interim", "data/interim")
    return {"raw": ROOT / cfg.get("raw_laws", "data/raw/laws"), "laws": interim / "laws",
            "app": interim / "appendix", "inv": interim / "inventory"}


def read_manifest(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    out = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            fn = (r.get("file") or "").strip()
            if fn and not fn.startswith("#"):
                out[fn] = {k: (v or "").strip() for k, v in r.items() if k}
    return out


def load_aliases(cfg: dict) -> dict[str, str]:
    import yaml
    p = ROOT / cfg.get("law_classes", "configs/law_classes.yaml")
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("aliases", {}) if p.exists() else {}


def load_old_names(cfg: dict) -> dict[str, str]:
    """舊名（PDF 表頭名稱）→ 現名。來源：configs/law_classes.yaml 的 old_names（DECISIONS R4-8）。"""
    import yaml
    p = ROOT / cfg.get("law_classes", "configs/law_classes.yaml")
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("old_names", {}) if p.exists() else {}


def resolve_law_name(file_name: str, header_name: str | None, aliases: dict[str, str],
                     old_names: dict[str, str] | None = None) -> tuple[str, list[str]]:
    """回傳 (正規法規名, 旗標)。規則見模組說明。old_names：表頭是已裁決的舊名 → 用現名並打 OLD_NAME_AT_VERSION。"""
    flags: list[str] = []
    if old_names and header_name in old_names and old_names[header_name] in (file_name, aliases.get(file_name)):
        return old_names[header_name], ["OLD_NAME_AT_VERSION"]
    if file_name in aliases:
        flags.append("NAME_TRUNCATED_FILENAME")
        return aliases[file_name], flags
    if not header_name or header_name == file_name:
        return file_name, flags
    if header_name.startswith(file_name):
        flags.append("NAME_TRUNCATED_FILENAME")
        return header_name, flags
    flags.append("NAME_DIFFERS_FILE_VS_HEADER")
    return file_name, flags


def _iso(s: str | None) -> str | None:
    from ..law_pdf import roc_to_iso
    return roc_to_iso(s or "")


# ------------------------------------------------------------------ 版本
def _flat_text(raw: str) -> str:
    from ..box_table import extract_box_blocks
    out = raw
    for _, _, blk in extract_box_blocks(raw):
        out = out.replace(blk, "〔表格〕")
    return out


def _add_ids(nodes: list[dict], prefix: str, levels: str = "psi", depth: int = 0) -> None:
    for n in nodes:
        n["id"] = f"{prefix}/{levels[depth]}{n['num']}" if prefix else f"{levels[depth]}{n['num']}"
        _add_ids(n.get("children", []), n["id"], levels, depth + 1) if depth < 2 else None


def _appendix_tokens(text: str) -> list[str]:
    return sorted({m.group(1) + m.group(2) for m in APPX_TOKEN_RE.finditer(text)})


def numbering_analysis(arts: list[dict], raw_text_by_no: dict[int, str] | None = None) -> dict:
    """條號連續性：跳號（區分已解釋／未解釋）、重複、倒序、有「之N」但缺本條。
    已解釋＝缺的號碼在 PDF 以其他形式出現：(a) 同號的「之N」條存在；(b) 原文有『第 N 條…（刪除）』但標題格式不同。
    （一般的刪除條文在 PDF 內是 `第 N 條／（刪除）`，仍佔一個條號，不算跳號。）"""
    mains = [(a["article"], a["key"]) for a in arts if a["article_sub"] is None]
    subs = {a["article"] for a in arts if a["article_sub"] is not None}
    seen, dups, order = set(), [], []
    prev = 0
    gaps = []
    for no, key in mains:
        if key in seen:
            dups.append(key)
        seen.add(key)
        if no < prev:
            order.append(f"a{prev}->a{no}")
        if no > prev + 1:
            missing = list(range(prev + 1, no))
            for m in missing:
                why = None
                if m in subs:
                    why = "SUB_ARTICLE_PRESENT"
                gaps.append({"after": prev, "missing": m, "explained": bool(why), "why": why})
        prev = max(prev, no)
    sub_wo_base = sorted(s for s in subs if s not in {n for n, _ in mains})
    return {"gaps": gaps, "duplicates": dups, "out_of_order": order, "sub_without_base": sub_wo_base,
            "n_deleted": sum(1 for a in arts if a["deleted"]), "last_article": prev}


def build_version(path: Path, raw_dir: Path, manifest: dict, aliases: dict, known_laws=None,
                  overrides: dict | None = None, old_names: dict | None = None) -> dict:
    from ..law_pdf import parse_law_pdf, check_version, sha256_file
    from ..versions import resolve_effective_from
    from ..law_kg import (extract_numbers, extract_definitions, extract_formulas, extract_refs, extract_exceptions,
                          resolve_parent_law)
    rel = path.relative_to(raw_dir).as_posix()
    m1, m2 = LAW_YEAR_RE.match(path.name), LAW_DATE_RE.match(path.name)
    m = m1 or m2
    file_law = m.group("law")
    lv = parse_law_pdf(str(path))
    lv.source_file = rel
    mrow = manifest.get(rel, {})
    hdr = lv.header
    flags: list[str] = []
    canon, nflags = resolve_law_name(file_law, lv.law, aliases, old_names)
    if mrow.get("law_name"):
        flags.append("LAW_NAME_FROM_MANIFEST")
    flags += nflags
    amended_iso = _iso(hdr.get("修正日期")) or _iso(hdr.get("發布日期")) or _iso(hdr.get("公布日期"))
    if "修正日期" not in hdr:
        flags.append("HEADER_HAS_ONLY_PUBLISH_DATE")
    pub_iso, eff_hdr = _iso(hdr.get("公布日期")), _iso(hdr.get("施行日期"))
    ov = (overrides or {}).get(rel)
    eff, eff_src, eflags = resolve_effective_from(mrow, ov, eff_hdr, amended_iso)
    flags += eflags
    if ov:
        pub_iso = ov.get("promulgated_on") or pub_iso
    if not mrow:
        flags.append("MANIFEST_MISSING")
    if m1 and amended_iso and int(m1.group("roc")) != int(amended_iso[:4]) - 1911:
        flags.append("FILENAME_YEAR_MISMATCH")
    # 檔名缺「修正」（機械類產品型式驗證實施及監督管理辦法_103年.pdf）：DECISIONS R4-3 視為修正版，不再旗標、不再回報
    if "尚未生效" in hdr.get("生效狀態", ""):
        flags.append("PARTLY_NOT_YET_EFFECTIVE")
    vid = f"{canon}@{eff}"
    known = set(known_laws or ()) | {canon, file_law, lv.law}
    a1 = next((a for a in lv.articles if a.key == "a1"), None)
    parent, parent_basis = resolve_parent_law(canon, a1.text if a1 else "", known)
    if parent_basis == "FIRST_NAMED_AMBIGUOUS":
        flags.append("PARENT_LAW_AMBIGUOUS")
    elif parent_basis == "UNRESOLVED":
        flags.append("PARENT_LAW_UNRESOLVED")

    arts = []
    for a in lv.articles:
        flat = _flat_text(a.text)
        paras = a.paragraphs
        _add_ids(paras, "")
        tbl_nums = []
        for t in a.tables:
            tbl_nums += [asdict(n) for n in extract_numbers(t["markdown"].replace("|", " "))]
        arts.append({
            "node_id": f"{vid}/{a.key}", "key": a.key, "article": a.article, "article_sub": a.article_sub,
            "chapter": a.chapter, "page": a.page, "deleted": a.deleted,
            "flags": sorted(set(a.flags + (["LAYOUT_NOTICE"] if "因條文排版無法完整呈現" in a.text else []))),
            "text": a.text, "text_flat": flat, "paragraphs": paras, "tables": a.tables,
            "formulas": [asdict(f) for f in extract_formulas(flat)],
            "numbers": [asdict(n) for n in extract_numbers(flat)], "numbers_in_tables": tbl_nums,
            "definitions": extract_definitions(flat),
            "refs": extract_refs(flat, self_law=canon, parent_law=parent, known_laws=known),
            "appendix_tokens": _appendix_tokens(flat), "exceptions": extract_exceptions(flat),
        })
    return {
        "version_id": vid, "law": canon, "law_name_at_version": lv.law, "law_name_in_filename": file_law,
        "override": ({k: ov[k] for k in ("decision", "note") if k in ov} if ov else None),
        "amended_on": amended_iso, "promulgated_on": pub_iso, "effective_from": eff, "effective_from_source": eff_src,
        "flags": sorted(set(flags)), "header": hdr, "layout": lv.layout,
        "parent_law": parent, "parent_law_basis": parent_basis,
        "source_file": rel, "source_sha256": lv.source_sha256, "n_pages": lv.n_pages,
        "n_articles": len(arts), "check_version": check_version(lv), "numbering": numbering_analysis(arts),
        "extra": lv.extra, "articles": arts,
    }


def _version_worker(args) -> dict:
    path, raw_dir, manifest, aliases, out_dir = (Path(args[0]), Path(args[1]), args[2], args[3], Path(args[4]))
    try:
        d = build_version(path, raw_dir, manifest, aliases, args[5], args[6], args[7])
    except Exception as e:  # noqa: BLE001
        return {"file": path.name, "error": f"{type(e).__name__}: {e}"}
    out = out_dir / f"{d['version_id']}.json"
    out.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return {"file": d["source_file"], "sha256": d["source_sha256"], "out": out.name, "version_id": d["version_id"],
            "law": d["law"], "effective_from": d["effective_from"], "n_articles": d["n_articles"]}


# ------------------------------------------------------------------ 附表
def _appendix_worker(args) -> dict:
    from ..appendix import parse_appendix_pdf, classify_appendix, classify_appendix_ex, rows_to_markdown, is_number_only_title
    path, raw_dir = Path(args[0]), Path(args[1])
    m = APPX_RE.match(path.name)
    rel = path.relative_to(raw_dir).as_posix()
    try:
        doc = parse_appendix_pdf(str(path))
    except Exception as e:  # noqa: BLE001
        return {"file": rel, "error": f"{type(e).__name__}: {e}"}
    title = m.group("app")
    nm = APPX_NO_RE.match(title)
    no = (nm.group("label") + nm.group("no")) if nm else title
    kind, basis = classify_appendix_ex(title, doc.text, n_tables=len(doc.tables), scanned="SCANNED" in doc.flags)
    compact = re.sub(r"\s+", "", doc.text)
    tables = [{"page": t["page"], "n_rows": t["n_rows"], "n_cols": t["n_cols"], "rows": t["rows"],
               "markdown": rows_to_markdown(t["rows"])} for t in doc.tables]
    return {
        "file": rel, "file_law": m.group("law"), "title": title, "appendix_no": no,
        "title_text": nm.group("rest").strip() if nm else "", "title_number_only": is_number_only_title(title),
        "kind": kind, "kind_basis": basis, "kind_by_title_only": classify_appendix(title),
        "scanned": "SCANNED" in doc.flags, "flags": doc.flags, "n_pages": doc.pages,
        "n_tables": len(tables), "text_head": compact[:200], "n_chars": len(compact),
        "tables": tables, "text": doc.text, "source_sha256": args[2],
    }


def _canon_appendix_law(file_law: str, canon_names: set[str], aliases: dict) -> tuple[str, list[str]]:
    if file_law in aliases:
        return aliases[file_law], ["NAME_TRUNCATED_FILENAME"]
    if file_law in canon_names:
        return file_law, []
    cands = sorted(n for n in canon_names if n.startswith(file_law))
    if len(cands) == 1:
        return cands[0], ["NAME_TRUNCATED_FILENAME"]
    return file_law, ["APPENDIX_LAW_NOT_FOUND"]


# ------------------------------------------------------------------ 主流程
def load_index(p: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    if p.exists():
        for l in p.read_text(encoding="utf-8").splitlines():
            if l.strip():
                r = json.loads(l)
                out[r["file"]] = r
    return out


def load_versions(laws_dir: Path) -> dict[str, dict]:
    """version_id → 版本 JSON（整份載入；約 130 檔）。字串值經 textnorm.norm_compat_obj（只轉相容字元、長度不變）。"""
    from ..textnorm import norm_compat_obj
    return {d["version_id"]: d for d in (norm_compat_obj(json.loads(f.read_text(encoding="utf-8")))
                                         for f in sorted(laws_dir.glob("*@*.json")))}


def run(cfg: dict, force: bool = False, only: str | None = None, workers: int = 8) -> dict:
    from ..law_pdf import sha256_file
    P = _paths(cfg)
    P["laws"].mkdir(parents=True, exist_ok=True)
    P["app"].mkdir(parents=True, exist_ok=True)
    manifest = read_manifest(P["raw"] / "manifest_laws.csv")
    aliases = load_aliases(cfg)
    from ..versions import load_overrides
    overrides = load_overrides(ROOT / cfg.get("version_overrides", "configs/version_overrides.yaml"))
    old_names = load_old_names(cfg)
    files = sorted(p for p in P["raw"].iterdir() if p.suffix.lower() == ".pdf")
    law_files = [p for p in files if (LAW_YEAR_RE.match(p.name) or LAW_DATE_RE.match(p.name)) and not APPX_RE.match(p.name)]
    app_files = [p for p in files if APPX_RE.match(p.name)]
    unknown = [p.name for p in files if p not in law_files and p not in app_files]
    sel = (lambda p: only in p.name) if only else (lambda p: True)
    index_p = P["laws"] / "_index.jsonl"
    index = load_index(index_p)
    stats = {"law_pdfs": len(law_files), "appendix_pdfs": len(app_files), "unknown_names": unknown, "errors": []}

    # ---- 版本
    todo = []
    for p in law_files:
        if not sel(p):
            continue
        rel = p.relative_to(P["raw"]).as_posix()
        ent = index.get(rel)
        sha = sha256_file(str(p))
        if not force and ent and ent.get("sha256") == sha and (P["laws"] / ent["out"]).exists():
            continue
        todo.append(p)
    known_laws = sorted({(LAW_YEAR_RE.match(p.name) or LAW_DATE_RE.match(p.name)).group("law") for p in law_files}
                        | set(aliases.values()) | set(old_names.values()) | {r.get("law") for r in index.values() if r.get("law")})
    print(f"[versions] {len(todo)} to parse / {len(law_files)}", flush=True)
    if todo:
        with ProcessPoolExecutor(workers) as ex, index_p.open("a", encoding="utf-8") as fo:
            for r in ex.map(_version_worker, [(str(p), str(P["raw"]), manifest, aliases, str(P["laws"]), known_laws, overrides, old_names) for p in todo]):
                if "error" in r:
                    stats["errors"].append(r)
                    print("  ERROR", r, flush=True)
                    continue
                fo.write(json.dumps(r, ensure_ascii=False) + "\n"); fo.flush()
                index[r["file"]] = r
    # 索引壓縮成最新一筆（同一來源檔只留一行），並移除已被取代的舊輸出檔
    with index_p.open("w", encoding="utf-8") as fo:
        for r in index.values():
            fo.write(json.dumps(r, ensure_ascii=False) + "\n")
    keep = {r["out"] for r in index.values()}
    for f in P["laws"].glob("*@*.json"):
        if f.name not in keep:
            f.unlink()

    # ---- 附表
    versions = load_versions(P["laws"])
    canon_names = {v["law"] for v in versions.values()}
    latest: dict[str, dict] = {}
    for v in versions.values():
        cur = latest.get(v["law"])
        if cur is None or v["effective_from"] > cur["effective_from"]:
            latest[v["law"]] = v
    plan_a = []
    for p in app_files:
        m = APPX_RE.match(p.name)
        canon, _ = _canon_appendix_law(m.group("law"), canon_names, aliases)
        nm = APPX_NO_RE.match(m.group("app"))
        no = (nm.group("label") + nm.group("no")) if nm else m.group("app")
        plan_a.append([p, canon, no, P["app"] / f"{canon}__{no}.json"])
    dup = Counter(x[3].name for x in plan_a)
    for x in plan_a:                     # 同法同編號（不應發生）→ 改用完整標題避免覆蓋
        if dup[x[3].name] > 1:
            x[3] = P["app"] / f"{x[1]}__{APPX_RE.match(x[0].name).group('app')}.json"
    if not only:                         # 清掉舊規則產生、已不在計畫中的附表 JSON
        keep_a = {x[3].name for x in plan_a}
        for f in P["app"].glob("*.json"):
            if f.name not in keep_a:
                f.unlink()
    todo_a = []
    for p, canon, _no, out in plan_a:
        if not sel(p):
            continue
        if not force and out.exists() and json.loads(out.read_text(encoding="utf-8")).get("source_sha256") == sha256_file(str(p)):
            continue
        todo_a.append((p, canon, out))
    print(f"[appendix] {len(todo_a)} to parse / {len(app_files)}", flush=True)
    if todo_a:
        with ProcessPoolExecutor(workers) as ex:
            res = ex.map(_appendix_worker, [(str(p), str(P["raw"]), sha256_file(str(p))) for p, _, _ in todo_a])
            for (p, canon, out), r in zip(todo_a, res):
                if "error" in r:
                    stats["errors"].append(r)
                    print("  ERROR", r, flush=True)
                    continue
                lat = latest.get(canon)
                flags = list(r["flags"])
                _, nf = _canon_appendix_law(r["file_law"], canon_names, aliases)
                flags += nf + ["APPENDIX_VERSION_ASSUMED"]
                mrow = manifest.get(r["file"], {})
                cited = []
                if lat:
                    no = r["appendix_no"]
                    for a in lat["articles"]:
                        toks = set(a["appendix_tokens"])
                        if no in toks or (no in ("附表", "附圖", "附件") and no in {t for t in toks}):
                            cited.append(a["key"])
                else:
                    flags.append("NO_LAW_VERSION")
                if lat and not cited:
                    flags.append("NOT_CITED_BY_LATEST_VERSION")
                r.update({"appendix_id": f"{lat['version_id']}/appendix/{r['appendix_no']}" if lat else None,
                          "law": canon, "bound_version": lat["version_id"] if lat else None,
                          "appendix_of": mrow.get("appendix_of") or None, "cited_by_latest": cited,
                          "flags": sorted(set(flags))})
                out.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    write_appendix_csv(P)
    return stats


def write_appendix_csv(P: dict) -> None:
    inv = {}
    sug = P["inv"] / "manifest_suggestions_laws.csv"
    if sug.exists():
        with sug.open(encoding="utf-8-sig", newline="") as f:
            inv = {r["file"]: r.get("appendix_kind", "") for r in csv.DictReader(f)}
    rows = []
    for f in sorted(P["app"].glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        rows.append({"appendix_id": d["appendix_id"], "json": f.name, "file": d["file"], "law": d["law"],
                     "bound_version": d["bound_version"], "appendix_no": d["appendix_no"], "title": d["title"],
                     "kind": d["kind"], "kind_basis": d["kind_basis"], "kind_by_title_only": d["kind_by_title_only"],
                     "inventory_kind": inv.get(d["file"], ""), "scanned": d["scanned"], "n_pages": d["n_pages"],
                     "n_tables": d["n_tables"], "n_chars": d["n_chars"], "n_cited_by": len(d["cited_by_latest"]),
                     "flags": ";".join(d["flags"])})
    with (P["app"] / "appendix_types.csv").open("w", encoding="utf-8-sig", newline="") as fo:
        w = csv.DictWriter(fo, fieldnames=list(rows[0].keys()) if rows else ["appendix_id"])
        w.writeheader()
        w.writerows(rows)


# ------------------------------------------------------------------ 報告與抽樣（見 law_parse_report.py）
def main() -> None:
    def extra(ap):
        ap.add_argument("--force", action="store_true")
        ap.add_argument("--only", default=None)
        ap.add_argument("--workers", type=int, default=8)
        ap.add_argument("--no-report", action="store_true")
        ap.add_argument("--report-only", action="store_true", help="不解析，只用現有 JSON 重寫報告與抽樣")
    args = parse_args("P1 parse_laws", extra)
    cfg = load_config(args.config)
    if args.report_only:
        idx = load_index(_paths(cfg)["laws"] / "_index.jsonl")
        stats = {"law_pdfs": len(idx), "appendix_pdfs": len(list(_paths(cfg)["app"].glob("*.json"))), "errors": [], "unknown_names": []}
    else:
        stats = run(cfg, force=args.force, only=args.only, workers=args.workers)
    if not args.no_report:
        from .law_parse_report import write_report, write_spot_check
        write_report(cfg, stats)
        write_spot_check(cfg, SEED)
    print(json.dumps({k: (v if not isinstance(v, list) else len(v)) for k, v in stats.items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
