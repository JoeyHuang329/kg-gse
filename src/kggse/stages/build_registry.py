"""P2：版本登錄（registry）、缺版本檢查、沿革範本、manifest 建議、別名表。

    python -m kggse.stages.build_registry --config configs/data.yaml

輸入  data/interim/laws/<版本ID>.json（parse_laws 的輸出）、data/raw/laws/manifest_laws.csv（只讀；含 `# 沿革` 註解列）、
      configs/version_overrides.yaml、data/interim/inventory/manifest_suggestions_laws.csv（若有）、configs/law_classes.yaml
輸出  data/interim/versions/registry.json            每版本：effective_from＋來源、旗標（NOT_YET_EFFECTIVE…）、區間、條文層級施行日（enact）
      data/interim/versions/missing_versions.md      沿革 vs 版本：缺哪一版（沿革未提供就寫「沿革未提供」，不猜）
      data/interim/versions/enactment_report.md      NOT_YET_EFFECTIVE 版本／條文、施行條推得日期與版本日期不一致、抽不出來的施行條
      data/interim/versions/enactment_history_template.csv   給人填的沿革範本（`# 沿革` 列格式；貼回 manifest）
      data/interim/versions/manifest_suggestions_laws.csv    manifest 建議列（補上 effective_from、renamed_from、notes）
      data/interim/laws/aliases.json                 別名表（citations.py 優先載入）
`# 沿革` 列格式（寫在 manifest_laws.csv，任何位置）：
    # 沿革,<法規名>,<YYYY-MM-DD 修正>,<YYYY-MM-DD 公布>,<YYYY-MM-DD 施行>[,<備註>]
一次修正一列；公布日、施行日可空。manifest 填好後重跑本階段，missing_versions.md 才會有缺版本結果。
"""
from __future__ import annotations
import csv, json
from collections import Counter, defaultdict
from pathlib import Path

from .common import ROOT, load_config, parse_args

TEMPLATE_COLS = ["marker", "law_name", "amended_on", "promulgated_on", "effective_from", "note",
                 "row_status", "version_file", "effective_source", "flags", "text_enact_date_hint"]


def _paths(cfg: dict) -> dict[str, Path]:
    interim = ROOT / cfg.get("interim", "data/interim")
    return {"raw": ROOT / cfg.get("raw_laws", "data/raw/laws"), "laws": interim / "laws", "inv": interim / "inventory",
            "out": interim / "versions"}


def roc_tuple_to_iso(t) -> str | None:
    if not t or len(t) != 3:
        return None
    return f"{t[0] + 1911:04d}-{t[1]:02d}-{t[2]:02d}"


def history_from_pdf(versions: list[dict]) -> dict[str, list[dict]]:
    """單一法規列印版（SINGLE）PDF 內的沿革 → {法規: [{amended_on, promulgated_on, effective_from, desc}]}。
    取每部法規 effective_from 最晚、且有 extra.history 的版本（沿革最完整）。"""
    out: dict[str, list[dict]] = {}
    best: dict[str, dict] = {}
    for d in versions:
        h = (d.get("extra") or {}).get("history")
        if h and (d["law"] not in best or d["effective_from"] > best[d["law"]]["effective_from"]):
            best[d["law"]] = d
    for law, d in best.items():
        h = d
        out[law] = [{"amended_on": roc_tuple_to_iso(e.get("date")), "promulgated_on": roc_tuple_to_iso(e.get("promulgated")),
                     "effective_from": roc_tuple_to_iso(e.get("effective")), "desc": "；".join(e.get("desc", []))}
                    for e in h["extra"]["history"] if e.get("date")]
    return out


def enact_hint(e: dict | None) -> str:
    if not e or not e.get("found"):
        return ""
    b = e.get("base") or {}
    if b.get("kind") == "date" and b.get("date"):
        return f"{b['date']}（施行條{'' if e.get('basis') == 'dated' else '，不含修正日的子句，可能是首次發布版'}）"
    if b.get("kind") == "promulgation":
        return "自發布日施行"
    return ""


def base_date_mismatch(v_eff: str, e: dict | None) -> str | None:
    """施行條的基準日與版本 effective_from 不一致 → 回傳施行條基準日；否則 None。"""
    if not e or not e.get("found"):
        return None
    b = e.get("base") or {}
    if b.get("kind") != "date" or not b.get("date") or b["date"] == v_eff:
        return None
    if e.get("basis") == "dated" or b["date"] > v_eff:
        return b["date"]
    return None


def write_template(path: Path, reg, versions: list[dict], hist_pdf: dict, enact: dict, history_manifest: dict) -> dict:
    from ..versions import SCOPE_START
    rows: list[dict] = []
    by_law: dict[str, list[dict]] = defaultdict(list)
    for d in versions:
        by_law[d["law"]].append(d)
    for law in sorted(by_law):
        have = sorted(by_law[law], key=lambda d: d["effective_from"])
        if law in hist_pdf:
            hs = sorted((e for e in hist_pdf[law] if e["amended_on"]), key=lambda e: e["effective_from"] or e["amended_on"])
            upto = [e for e in hs if (e["effective_from"] or e["amended_on"]) <= SCOPE_START]
            for e in ([upto[-1]] if upto else []) + [e for e in hs if (e["effective_from"] or e["amended_on"]) > SCOPE_START]:
                eff = e["effective_from"] or ""
                note = e["desc"]
                match = next((d for d in have if d["amended_on"] == e["amended_on"]), None)
                if match and not eff and match["effective_from_source"] == "version_overrides":
                    eff = match["effective_from"]      # PDF 沿革沒寫施行日；採 configs/version_overrides.yaml 的使用者裁決
                    note += f"（施行日 {eff} 來自 {match.get('override', {}).get('decision', 'version_overrides')} 裁決：{match.get('override', {}).get('note', '')}）"
                rows.append({"marker": "# 沿革", "law_name": law, "amended_on": e["amended_on"] or "",
                             "promulgated_on": e["promulgated_on"] or "", "effective_from": eff, "note": note,
                             "row_status": "PDF沿革預填" + ("；有版本檔" if match else "；無版本檔（範圍外或缺版本）"),
                             "version_file": match["source_file"] if match else "", "effective_source": "pdf_history",
                             "flags": "", "text_enact_date_hint": ""})
        else:
            for d in have:
                eff = d["effective_from"] if d["effective_from_source"] != "pdf_header.修正日期" else ""
                rows.append({"marker": "# 沿革", "law_name": law, "amended_on": d["amended_on"] or "",
                             "promulgated_on": d.get("promulgated_on") or "", "effective_from": eff,
                             "note": "", "row_status": "有版本檔（請核對沿革）", "version_file": d["source_file"],
                             "effective_source": d["effective_from_source"], "flags": ";".join(d["flags"]),
                             "text_enact_date_hint": enact_hint(enact.get(d["version_id"]))})
            for _ in range(3):
                rows.append({"marker": "# 沿革", "law_name": law, "amended_on": "", "promulgated_on": "", "effective_from": "",
                             "note": "", "row_status": f"請填：沿革中 {SCOPE_START} 之後、上列沒有的其他修正（沒有就留空）",
                             "version_file": "", "effective_source": "", "flags": "", "text_enact_date_hint": ""})
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=TEMPLATE_COLS)
        w.writeheader()
        w.writerows(rows)
    return {"n_rows": len(rows), "n_laws": len(by_law)}


def write_manifest_suggestions(out: Path, inv_csv: Path, versions: list[dict], laws_by_file: dict) -> int:
    """沿用 inventory 的建議並補上 effective_from（與 amended_on 不同時）、renamed_from、notes。回傳列數；沒有 inventory 檔就回傳 -1。"""
    if not inv_csv.exists():
        return -1
    with inv_csv.open(encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        fields = rd.fieldnames or []
        rows = list(rd)
    by_file = {d["source_file"]: d for d in versions}
    prev_name: dict[str, str] = {}
    for law in sorted({d["law"] for d in versions}):
        seq = sorted((d for d in versions if d["law"] == law), key=lambda d: d["effective_from"])
        for a, b in zip(seq, seq[1:]):
            if a.get("law_name_at_version") and b.get("law_name_at_version") and a["law_name_at_version"] != b["law_name_at_version"]:
                prev_name[b["source_file"]] = a["law_name_at_version"]
    n = 0
    for r in rows:
        d = by_file.get(r.get("file", ""))
        if not d:
            continue
        notes = [r["notes"]] if r.get("notes") else []
        if not r.get("amended_on") and d.get("amended_on"):
            r["amended_on"] = d["amended_on"]                       # 單一法規列印版（職安法）inventory 沒帶修正日 → 用 PDF 表頭
        if d["effective_from"] != d["amended_on"] and d["effective_from_source"] in ("version_overrides", "manifest.effective_from"):
            r["effective_from"] = d["effective_from"]
            if d.get("override"):
                notes.append(f"{d['override'].get('decision', '')}：{d['override'].get('note', '')}")
        if d.get("law_name_at_version") and d["law_name_at_version"] != d["law"]:
            r["law_name"] = d["law_name_at_version"]            # manifest 的 law_name＝該版本當時名稱
            notes.append(f"正規名 {d['law']}（R4-8）")
        if r.get("file") in prev_name:
            r["renamed_from"] = prev_name[r["file"]]
        if d.get("promulgated_on") and d["promulgated_on"] != d["amended_on"]:
            notes.append(f"公布日 {d['promulgated_on']}")
        r["notes"] = "；".join(x for x in notes if x)
        n += 1
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return n


def run(cfg: dict) -> dict:
    from ..versions import (VersionRegistry, read_manifest_rows, read_manifest_history, load_overrides,
                            resolve_effective_from, SCOPE_START)
    from ..enactment import parse_enactment, article_effective
    from ..aliases import build_aliases, write_aliases
    from ..citations import BUILTIN_ALIASES
    from .parse_laws import load_versions
    import yaml
    P = _paths(cfg)
    P["out"].mkdir(parents=True, exist_ok=True)
    as_of = str(cfg.get("as_of", "2026-11-29"))
    scope_start = str(cfg.get("alignment", {}).get("scope_start", SCOPE_START))
    vdict = load_versions(P["laws"])
    versions = list(vdict.values())
    manifest_path = P["raw"] / "manifest_laws.csv"
    mrows = read_manifest_rows(manifest_path)
    history = read_manifest_history(manifest_path)
    overrides = load_overrides(ROOT / cfg.get("version_overrides", "configs/version_overrides.yaml"))
    warnings: list[str] = []
    # 1) 重新解析 effective_from，確認與版本 JSON 一致（不一致＝manifest／overrides 改了但沒重跑 parse_laws --force）
    for d in versions:
        h = d.get("header", {})
        from ..law_pdf import roc_to_iso
        eff, src, _ = resolve_effective_from(mrows.get(d["source_file"]), overrides.get(d["source_file"]),
                                             roc_to_iso(h.get("施行日期", "")), d.get("amended_on"))
        if eff != d["effective_from"]:
            warnings.append(f"{d['version_id']}：JSON 的 effective_from={d['effective_from']}，重新解析得 {eff}（{src}）→ 請 parse_laws --force")
    reg = VersionRegistry.from_version_dicts(versions, as_of=as_of)
    nye_versions = [v.vid for v in reg.versions() if "NOT_YET_EFFECTIVE" in v.flags]
    # 2) 條文層級施行日
    enact: dict[str, dict] = {}
    for d in versions:
        e = parse_enactment(d["articles"], d.get("amended_on"))
        art_eff = {}
        for a in d["articles"]:
            r = article_effective(e, a["key"], d["effective_from"], as_of)
            if r["source"] != "version" or r["not_yet_effective"]:
                art_eff[a["key"]] = r
        e["articles"] = art_eff
        e["n_not_yet_effective"] = sum(1 for r in art_eff.values() if r["not_yet_effective"])
        e["header_partly_not_yet"] = "PARTLY_NOT_YET_EFFECTIVE" in d.get("flags", [])
        enact[d["version_id"]] = e
    reg.enact = enact
    (P["out"] / "registry.json").write_text(json.dumps(reg.to_json(), ensure_ascii=False, indent=1), encoding="utf-8")

    # 3) 缺版本 / 沿革
    missing = reg.missing_versions({k: v for k, v in history.items() if not k.startswith("__")}, scope_start)
    no_hist = reg.laws_without_history(history)
    hist_pdf = history_from_pdf(versions)
    write_missing_md(P["out"] / "missing_versions.md", reg, history, missing, no_hist, hist_pdf, scope_start, as_of, manifest_path)
    # 4) 施行條報告
    write_enact_md(P["out"] / "enactment_report.md", reg, versions, enact, as_of)
    # 5) 範本與建議
    tmpl = write_template(P["out"] / "enactment_history_template.csv", reg, versions, hist_pdf, enact, history)
    n_sug = write_manifest_suggestions(P["out"] / "manifest_suggestions_laws.csv", P["inv"] / "manifest_suggestions_laws.csv", versions, {})
    # 6) 別名
    lc = ROOT / cfg.get("law_classes", "configs/law_classes.yaml")
    law_classes = yaml.safe_load(lc.read_text(encoding="utf-8")) if lc.exists() else {}
    table = build_aliases(versions, law_classes, BUILTIN_ALIASES)
    write_aliases(P["laws"] / "aliases.json", table)
    flag_counts = Counter(f for v in reg.versions() for f in v.flags)
    src_counts = Counter(v.effective_source for v in reg.versions())
    stats = {"n_versions": len(versions), "n_laws": len(reg.by_law), "effective_source": dict(src_counts),
             "not_yet_effective_versions": nye_versions,
             "not_yet_effective_articles": {vid: e["n_not_yet_effective"] for vid, e in enact.items() if e["n_not_yet_effective"]},
             "flags": dict(flag_counts), "missing_versions": len(missing), "laws_without_history": len(no_hist),
             "manifest_history_laws": len([k for k in history if not k.startswith("__")]),
             "template": tmpl, "manifest_suggestions_rows": n_sug, "aliases": table["n"], "warnings": warnings}
    return stats


def write_missing_md(path: Path, reg, history, missing, no_hist, hist_pdf, scope_start, as_of, manifest_path) -> None:
    L = ["# 缺版本檢查（build_registry）", "",
         f"- 基準日 as_of：{as_of}；範圍起點：{scope_start}（施行日 ≥ 起點的版本，加上起點當天仍有效的那一版）",
         f"- 版本數：{len(reg.versions())}；法規數：{len(reg.by_law)}",
         f"- manifest 沿革列（`# 沿革`）涵蓋的法規：{len([k for k in history if not k.startswith('__')])} 部（{manifest_path.name}）", ""]
    if history.get("__bad__"):
        L += ["## 格式錯誤的沿革列", ""] + [f"- {h.law}: {h.amended_on} / {h.promulgated_on} / {h.effective_from}" for h in history["__bad__"]] + [""]
    L += ["## 沿革未提供", ""]
    if no_hist:
        L += [f"**{len(no_hist)} 部法規沿革未提供**（manifest 沒有 `# 沿革` 列）。因此**無法判斷是否缺版本**；程式不猜。",
              "請填 `data/interim/versions/enactment_history_template.csv`（每部法規已列出現有版本，另有空白列給沿革中的其他修正），"
              "把 `# 沿革` 列貼進 `data/raw/laws/manifest_laws.csv` 後重跑 build_registry。", ""]
        pdfh = [l for l in no_hist if l in hist_pdf]
        if pdfh:
            L += [f"（其中 {len(pdfh)} 部的 PDF 內含沿革，已預填在範本：{', '.join(pdfh)}）", ""]
        L += ["<details><summary>法規清單</summary>", ""] + [f"- {l}（{len(reg.by_law[l])} 版）" for l in no_hist] + ["", "</details>", ""]
    else:
        L += ["（全部法規都有沿革）", ""]
    if hist_pdf:
        L += ["## PDF 內建沿革的檢查（單一法規列印版）", ""]
        pdf_hist = {l: [__import__('kggse.versions', fromlist=['HistoryEntry']).HistoryEntry(l, e["amended_on"], e["promulgated_on"], e["effective_from"], e["desc"])
                        for e in es if e["amended_on"]] for l, es in hist_pdf.items()}
        pm = reg.missing_versions(pdf_hist, scope_start)
        for l in pdf_hist:
            L.append(f"- {l}：PDF 沿革 {len(pdf_hist[l])} 筆；範圍內缺版本 {len([m for m in pm if m['law'] == l and 'version' not in m])} 筆；"
                     f"有版本但沿革沒有 {len([m for m in pm if m['law'] == l and 'version' in m])} 筆")
        for m in pm:
            L.append(f"  - ⚠ {m['law']} {m['amended_on']}：{m['reason']}")
        L.append("")
    L += ["## 缺版本（manifest 沿革 vs 版本檔）", ""]
    if not any(not k.startswith("__") for k in history):
        L += ["沿革未提供 → 沒有結果（不是「沒有缺」）。", ""]
    elif missing:
        L += ["| 法規 | 修正日 | 公布日 | 施行日 | 問題 |", "|---|---|---|---|---|"]
        L += [f"| {m['law']} | {m['amended_on']} | {m.get('promulgated_on') or ''} | {m.get('effective_from') or ''} | {m['reason']} |" for m in missing]
        L.append("")
    else:
        L += ["沿革有列的法規：範圍內沒有缺版本。", ""]
    path.write_text("\n".join(L), encoding="utf-8")


def write_enact_md(path: Path, reg, versions: list[dict], enact: dict, as_of: str) -> None:
    L = ["# 施行日報告（R4-11：NOT_YET_EFFECTIVE；build_registry）", "",
         f"- 基準日 as_of = {as_of}（config 參數）。版本層級：施行日晚於基準日 → NOT_YET_EFFECTIVE；條文層級：從施行條抽出個別條文施行日。", ""]
    nyv = [v for v in reg.versions() if "NOT_YET_EFFECTIVE" in v.flags]
    L += [f"## 1. NOT_YET_EFFECTIVE 版本（版本層級）：{len(nyv)}", ""] + ([f"- {v.vid}" for v in nyv] or ["（無）"]) + [""]
    L += ["## 2. 表頭註記「部分或全部條文尚未生效」的版本與條文層級結果", "",
          "| 版本 | 施行條 | 未到施行日的條數 | 條（施行日；partial＝只有該條的一部分，例如某項或附表） |", "|---|---|---|---|"]
    tot_art = 0
    for d in sorted(versions, key=lambda d: d["version_id"]):
        e = enact[d["version_id"]]
        if not e["header_partly_not_yet"] and not e["n_not_yet_effective"]:
            continue
        nye = {k: r for k, r in e["articles"].items() if r["not_yet_effective"]}
        tot_art += len(nye)
        desc = "、".join(f"{k}（{r['effective_from']}{'，partial' if r['partial'] else ''}）" for k, r in nye.items()) or "**抽不出（需人工確認）**"
        L.append(f"| {d['version_id']} | {e['enact_article'] or '—'} | {len(nye)} | {desc} |")
    L += ["", f"合計未到施行日的條（跨版本）：{tot_art}。`partial`：施行條只指到該條的某項、款或附表編號（例：第二條附表一編號十五…），"
          "本研究以整條標 NOT_YET_EFFECTIVE 並保留 `partial`，是否要細到項／附表列請使用者決定。", ""]
    L += ["## 3. 施行條抽不出或模糊（列入待確認；程式不猜）", ""]
    any_amb = False
    for d in sorted(versions, key=lambda d: d["version_id"]):
        e = enact[d["version_id"]]
        items = e["ambiguous"] + ([{"clause": "", "reason": e["note"]}] if e["note"] and (e["header_partly_not_yet"]) else [])
        for it in items:
            any_amb = True
            L.append(f"- {d['version_id']}：{it['reason']}｜`{it['clause'][:90]}`")
    if not any_amb:
        L.append("（無）")
    L += ["", "## 4. 施行條推得的基準日 ≠ 版本 effective_from（可能是沿革未填造成的假設日期）", "",
          "版本 effective_from 目前＝PDF 表頭修正日期（EFFECTIVE_DATE_ASSUMED），而施行條說「自 X 施行」。**不自動改**；"
          "沿革範本的 `text_enact_date_hint` 欄有同樣的資訊，請使用者填施行日。", "",
          "| 版本 | effective_from（來源） | 施行條基準日 | 子句類型 |", "|---|---|---|---|"]
    n_mis = 0
    for d in sorted(versions, key=lambda d: d["version_id"]):
        mis = base_date_mismatch(d["effective_from"], enact[d["version_id"]])
        if mis:
            n_mis += 1
            L.append(f"| {d['version_id']} | {d['effective_from']}（{d['effective_from_source']}） | {mis} | {enact[d['version_id']].get('basis')} |")
    L += ["", f"共 {n_mis} 版。"]
    path.write_text("\n".join(L), encoding="utf-8")


def main() -> None:
    args = parse_args("P2 build_registry")
    cfg = load_config(args.config)
    stats = run(cfg)
    print(json.dumps(stats, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
