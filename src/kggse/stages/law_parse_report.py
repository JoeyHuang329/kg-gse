"""parse_laws 的報告與人工抽樣表（只讀 data/interim/laws、data/interim/appendix 的 JSON）。"""
from __future__ import annotations
import csv, json, random
from collections import Counter, defaultdict
from pathlib import Path

from .common import ROOT


def _paths(cfg: dict) -> dict[str, Path]:
    interim = ROOT / cfg.get("interim", "data/interim")
    return {"laws": interim / "laws", "app": interim / "appendix", "inv": interim / "inventory",
            "raw": ROOT / cfg.get("raw_laws", "data/raw/laws")}


def _load(P) -> tuple[list[dict], list[dict]]:
    vs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(P["laws"].glob("*@*.json"))]
    vs.sort(key=lambda v: (v["law"], v["effective_from"]))
    aps = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(P["app"].glob("*.json"))]
    return vs, aps


def _md_table(header: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


KINDS = ["list", "form", "threshold", "curriculum", "classification", "lookup", "other", "figure"]
INVENTORY_DIST = {"list": 11, "form": 30, "threshold": 10, "curriculum": 26, "classification": 40,
                  "lookup": 31, "other": 39, "figure": 1}


import re as _re
_SUS = _re.compile(r"。[^。]*(?:前項|前二項|前三項|第一項)")
_PNUM = _re.compile(r"(?m)^\d{1,2}\s{2,}")


def _norm_text(a: dict) -> str:
    return _re.sub(r"\s+", "", _PNUM.sub("", a["text"]))


def paragraph_stats(vs: list[dict]) -> dict:
    """COLUMNS 項切分的評估：(1) 前後比較用的計數；(2) 內部檢查：COLUMNS 中本來就有項號的條，啟發式只看版面能還原多少；
    (3) 交叉檢查：同法規、同條號、條文字完全相同（去空白與項號）而版面不是 COLUMNS（有可靠項號）的版本。"""
    out: dict = {}
    for lay in ("COLUMNS", "PLAIN", "SINGLE"):
        arts = [a for v in vs if v["layout"] == lay for a in v["articles"] if not a["deleted"]]
        out[lay] = {"arts": len(arts), "multi": sum(len(a["paragraphs"]) >= 2 for a in arts),
                    "n_par": sum(len(a["paragraphs"]) for a in arts),
                    "arts_sus": sum(any(_SUS.search(p["text"]) for p in a["paragraphs"]) for a in arts),
                    "heur_split": sum("PARA_SPLIT_HEURISTIC" in a["flags"] for a in arts)}
    # (2) 內部：para_eval
    ev = [e for v in vs if v["layout"] == "COLUMNS" for e in v["extra"].get("para_eval", [])]
    out["internal"] = {"n": len(ev), "equal": sum(e["heur"] == e["true"] for e in ev),
                       "heur_less": sum(e["heur"] < e["true"] for e in ev), "heur_more": sum(e["heur"] > e["true"] for e in ev)}
    # (3) 交叉
    by_law: dict[str, list[dict]] = defaultdict(list)
    for v in vs:
        by_law[v["law"]].append(v)
    rows = []
    for law, vl in by_law.items():
        refs = [v for v in vl if v["layout"] != "COLUMNS"]
        for A in (v for v in vl if v["layout"] == "COLUMNS"):
            for a in A["articles"]:
                if a["deleted"]:
                    continue
                na = _norm_text(a)
                best = None
                for B in refs:
                    b = next((x for x in B["articles"] if x["key"] == a["key"]), None)
                    if b is None or _norm_text(b) != na:
                        continue
                    d = abs(int(A["effective_from"][:4]) * 12 + int(A["effective_from"][5:7]) - int(B["effective_from"][:4]) * 12 - int(B["effective_from"][5:7]))
                    if best is None or d < best[0]:
                        best = (d, B, b)
                if best:
                    rows.append({"A": A["version_id"], "B": best[1]["version_id"], "key": a["key"], "nA": len(a["paragraphs"]),
                                 "nB": len(best[2]["paragraphs"]), "heur": "PARA_SPLIT_HEURISTIC" in a["flags"]})
    out["cross"] = rows
    return out


def paragraph_section(vs: list[dict], base: dict | None) -> list[str]:
    st = paragraph_stats(vs)
    L = ["## 4c. COLUMNS 版面的分項（項）啟發式與交叉檢查", "",
         "COLUMNS 版面匯出檔多數沒有項號（只有換行），原本整條併成 1 項。現在：以句號結尾且短於該檔滿行右緣（眾數 x1 減 8pt）的內文行＝項結束；"
         "下一個內文行若不是款（一、）／目（（一））標記就開新項；整條都沒有項號時才改寫，旗標 `PARA_SPLIT_HEURISTIC`。"
         "已知侷限：項的最後一行剛好寫滿版面寬度者不會被切（少項）；折行恰好落在句號且短於滿行者會誤切（多項，極少）。", ""]
    c, p, sg = st["COLUMNS"], st["PLAIN"], st["SINGLE"]
    b = base or {}
    rows = [["COLUMNS 條數（非刪除）", b.get("COLUMNS.arts", ""), c["arts"]],
            ["COLUMNS 多項條文（≥2 項）", b.get("COLUMNS.multi", ""), c["multi"]],
            ["COLUMNS 項總數", b.get("COLUMNS.n_paragraphs", ""), c["n_par"]],
            ["COLUMNS 被啟發式切分的條（PARA_SPLIT_HEURISTIC）", 0, c["heur_split"]],
            ["COLUMNS 內含「。…前項／前二項／前三項／第一項」的條（疑似項被合併）", b.get("COLUMNS.arts_with_merged_sus", ""), c["arts_sus"]],
            ["對照：PLAIN 同一指標（有項號，視為基準）", b.get("PLAIN.arts_with_merged_sus", ""), f"{p['arts_sus']}／{p['arts']} 條 = {p['arts_sus'] / max(p['arts'], 1):.1%}"],
            ["對照：COLUMNS 同一指標比率", f"{b.get('COLUMNS.arts_with_merged_sus', 0) / max(b.get('COLUMNS.arts', 1), 1):.1%}" if b else "", f"{c['arts_sus'] / max(c['arts'], 1):.1%}"],
            ["對照：PLAIN／SINGLE 多項條文比率", "", f"PLAIN {p['multi'] / max(p['arts'], 1):.1%}、SINGLE {sg['multi'] / max(sg['arts'], 1):.1%}、COLUMNS 現在 {c['multi'] / max(c['arts'], 1):.1%}"]]
    L += [_md_table(["指標", "修正前", "修正後"], rows), ""]
    i = st["internal"]
    L += [f"**內部檢查**（COLUMNS 中本來就有項號的 {i['n']} 條；把項號拿掉、只用版面啟發式重算項數）：項數一致 **{i['equal']}**（{i['equal'] / max(i['n'], 1):.1%}）；"
          f"啟發式較少 {i['heur_less']}（漏切）、較多 {i['heur_more']}（誤切）。注意這些條是「匯出時有顯示項號」的條，與沒有項號的條是否同分布未知。", ""]
    x = st["cross"]
    eq = [r for r in x if r["nA"] == r["nB"]]
    multi = [r for r in x if r["nB"] >= 2]
    multi_eq = [r for r in multi if r["nA"] == r["nB"]]
    single = [r for r in x if r["nB"] == 1]
    single_eq = [r for r in single if r["nA"] == 1]
    L += [f"**交叉檢查**（同法規、同條號、條文字（去空白與項號）完全相同，另一版本版面為 PLAIN／SINGLE＝有可靠項號；每個 COLUMNS 條只取日期最近的一個對照版本）：",
          f"- 可比對條文 {len(x)}；項數一致 **{len(eq)}**（{len(eq) / max(len(x), 1):.1%}）",
          f"- 對照版本為多項（≥2 項）的 {len(multi)} 條：項數一致 {len(multi_eq)}（{len(multi_eq) / max(len(multi), 1):.1%}）；"
          f"COLUMNS 較少（漏切）{sum(r['nA'] < r['nB'] for r in multi)}、較多（誤切）{sum(r['nA'] > r['nB'] for r in multi)}",
          f"- 對照版本為單項的 {len(single)} 條：一致（沒有誤切）{len(single_eq)}（{len(single_eq) / max(len(single), 1):.1%}）", ""]
    bad = [r for r in x if r["nA"] != r["nB"]]
    if bad:
        L += ["不一致清單（前 40 筆；A＝COLUMNS 版本、B＝對照版本）：", "",
              _md_table(["A", "B", "條", "A 項數", "B 項數", "A 為啟發式切分"], [[r["A"], r["B"], r["key"], r["nA"], r["nB"], r["heur"]] for r in bad[:40]]), ""]
    return L


def refs_section(vs: list[dict], base: dict | None) -> list[str]:
    L = ["## 4d. 參照歸屬（internal／external）與「本法」所指母法", "",
         "規則：「本法」＝母法，依該法規第 1 條判定（`（以下簡稱本法）` 前面的法名；沒有簡稱時取第 1 條點名的「…法」）；母法自己（名稱以「法」結尾）的「本法第N條」為 internal。"
         "「本規則／本標準／本辦法／本準則／本細則」與無前綴「第N條」為 internal。名稱不在已知清單者 external 但 target_law 為空（記 target_text）。", ""]
    cnt = Counter(); via = Counter(); unres = Counter()
    for v in vs:
        for a in v["articles"]:
            for r in a["refs"]:
                if r["kind"] in ("internal", "external"):
                    cnt[r["kind"]] += 1
                    via[(r["kind"], r.get("via") or "(無前綴)")] += 1
                    if r["kind"] == "external" and r.get("target_law") is None:
                        unres[r.get("target_text")] += 1
    bi = (base or {}).get("refs", {})
    L += [_md_table(["", "internal", "external"], [["修正前", bi.get("internal", ""), bi.get("external", "")], ["修正後", cnt["internal"], cnt["external"]]]), "",
          "via 分布：" + "；".join(f"{k[0]}:{k[1]}={n}" for k, n in sorted(via.items(), key=lambda t: -t[1])), "",
          f"external 但 target_law 未知（法名不在本資料集，如規費法、勞動檢查法）：{sum(unres.values())} 個；前 10 名：{unres.most_common(10)}", ""]
    latest = {}
    for v in vs:
        latest[v["law"]] = v
    rows = [[law, v["parent_law"] or "（未能判定）", v["parent_law_basis"]] for law, v in latest.items()]
    amb = [r for r in rows if r[2] in ("FIRST_NAMED_AMBIGUOUS", "UNRESOLVED")]
    L += [f"各法規「本法」所指（最新版本；基準 SELF／ABBREV_CLAUSE／ONLY_NAMED 可信，其餘需人工確認）：", "",
          _md_table(["法規", "本法＝", "判定基準"], rows), "",
          f"**需人工確認（{len(amb)}）**：" + ("、".join(f"{r[0]}（{r[1]}／{r[2]}）" for r in amb) or "無"), ""]
    return L


def write_report(cfg: dict, stats: dict) -> Path:
    P = _paths(cfg)
    vs, aps = _load(P)
    L: list[str] = ["# parse_laws 報告", "",
                    f"- 版本 PDF：{stats.get('law_pdfs')}；版本 JSON：{len(vs)}；附表 PDF：{stats.get('appendix_pdfs')}；附表 JSON：{len(aps)}",
                    f"- 解析錯誤：{len(stats.get('errors', []))}；命名無法辨識的 PDF：{len(stats.get('unknown_names', []))}",
                    f"- 條文總數：{sum(v['n_articles'] for v in vs)}（其中「（刪除）」條 {sum(v['numbering']['n_deleted'] for v in vs)}）",
                    f"- 版面：{dict(Counter(v['layout'] for v in vs))}（PLAIN＝單欄；COLUMNS＝歷史法規所有條文列印頁；SINGLE＝單一法規列印頁；見 format_notes.md）",
                    f"- 版本日期來源：{dict(Counter(v['effective_from_source'] for v in vs))}（manifest_laws.csv 目前沒有資料列 → 全部來自 PDF 表頭；版本 ID 暫定）",
                    ""]
    # ---- 每法規版本表
    L += ["## 1. 法規與版本", ""]
    by_law = defaultdict(list)
    for v in vs:
        by_law[v["law"]].append(v)
    rows = [[law, len(vl), "、".join(f"{v['effective_from']}({v['n_articles']})" for v in vl)] for law, vl in by_law.items()]
    L += [f"{len(by_law)} 部法規。括號內為條數。", "", _md_table(["法規", "版本數", "版本（日期(條數)）"], rows), ""]

    # ---- 跳號
    L += ["## 2. 條號連續性（跳號）", ""]
    n_gap_un = sum(1 for v in vs for g in v["numbering"]["gaps"] if not g["explained"])
    n_gap_ex = sum(1 for v in vs for g in v["numbering"]["gaps"] if g["explained"])
    L += [f"- 跳號：未解釋 **{n_gap_un}**、已解釋 {n_gap_ex}。「（刪除）」條在 PDF 內保留條號與標題，因此不算跳號"
          "（另計於上方「（刪除）條」數）。",
          "- 已解釋＝缺的條號有同號的「之 N」條（SUB_ARTICLE_PRESENT）。重複、倒序、有「之 N」但沒有本條者另列。", ""]
    prob = []
    for v in vs:
        nb = v["numbering"]
        warn = [w for w in v["check_version"] if not w.startswith("GAP")]
        if nb["gaps"] or nb["duplicates"] or nb["out_of_order"] or nb["sub_without_base"] or warn:
            prob.append([v["version_id"], "；".join(f"缺a{g['missing']}({'已解釋:' + g['why'] if g['explained'] else '未解釋'})" for g in nb["gaps"]) or "-",
                         "、".join(nb["duplicates"]) or "-", "、".join(nb["out_of_order"]) or "-",
                         "、".join(f"a{x}之N" for x in nb["sub_without_base"]) or "-", "；".join(warn) or "-"])
    L += [_md_table(["版本", "跳號", "重複", "倒序", "有之N無本條", "其他警告"], prob) if prob else "所有版本：無跳號、無重複、無倒序、無空條文。", ""]
    first_not1 = [v["version_id"] for v in vs if v["articles"] and v["articles"][0]["key"] != "a1"]
    L += [f"- 第一條不是 a1 的版本：{first_not1 or '無'}", ""]

    # ---- 名稱
    L += ["## 3. 名稱不一致（檔名 ↔ PDF 表頭）", ""]
    nm = [[v["source_file"], v["law_name_in_filename"], v["law_name_at_version"], v["law"], ",".join(f for f in v["flags"] if f.startswith("NAME_"))]
          for v in vs if v["law_name_in_filename"] != v["law_name_at_version"]]
    L += [_md_table(["來源檔", "檔名名稱", "表頭名稱", "採用的正規名", "旗標"], nm) if nm else "無。", "",
          "- NAME_TRUNCATED_FILENAME：檔名被截斷，正規名採表頭名稱（與 configs/law_classes.yaml aliases 一致）。",
          "- NAME_DIFFERS_FILE_VS_HEADER：檔名與表頭不同且不是截斷（疑似改名）。**程式以檔名為正規名**（＝使用者的分組），"
          "但這個『改名後條號是否等價』是法律判斷，**未處理**，見「待使用者確認」。", ""]
    # ---- 日期
    L += ["## 4. 日期、施行狀態", ""]
    cnt = Counter(f for v in vs for f in v["flags"])
    L += [f"- 旗標統計：{dict(cnt)}", ""]
    ne = [[v["version_id"], v["header"].get("生效狀態", "")] for v in vs if "PARTLY_NOT_YET_EFFECTIVE" in v["flags"]]
    L += ["- 表頭「生效狀態」註記『部分或全部條文尚未生效』的版本（程式未處理條文層級的施行日）：", "",
          _md_table(["版本", "生效狀態"], ne) if ne else "無", ""]
    diff = [[v["version_id"], v["amended_on"], v["promulgated_on"] or "-", v["header"].get("施行日期", "") and v["effective_from"], v["effective_from_source"]]
            for v in vs if v["layout"] == "SINGLE"]
    L += ["- 單一法規列印版（職業安全衛生法）表頭另有公布／施行日期：", "",
          _md_table(["版本", "修正日", "公布日", "施行日(表頭)", "effective_from 來源"], diff), ""]
    # ---- 表格、公式、版面提示
    tb = Counter(); notice = []; art_flags = Counter()
    for v in vs:
        for a in v["articles"]:
            for t in a["tables"]:
                tb["tables"] += 1
                for f in t["flags"]:
                    tb[f] += 1
            for f in a["flags"]:
                art_flags[f] += 1
            if "LAYOUT_NOTICE" in a["flags"]:
                notice.append(f"{v['version_id']}/{a['key']}")
    L += ["## 4b. 條文內框線表格、公式、版面提示", "",
          f"- 框線表格（含各版本重複）：{tb['tables']}；跨列 ROWSPAN {tb['ROWSPAN']}；跨欄 COLSPAN {tb['COLSPAN']}；"
          f"舊版 IRREGULAR 殘留 {tb['IRREGULAR']}（格網解析後應為 0）",
          f"- 條文旗標統計：{dict(art_flags)}",
          f"- HAS_FORMULA_ART：框線字元畫的根號／分數（不是表格），原文保留給公式抽取：{art_flags['HAS_FORMULA_ART']} 條",
          f"- LAYOUT_NOTICE：PDF 內含「（因條文排版無法完整呈現內容，請詳閱完整條文檔案）」，該條的公式／表格可能不完整：{len(notice)} 條", ""]
    if notice:
        L += ["  " + "、".join(notice[:30]) + (" …" if len(notice) > 30 else ""), ""]
    base_p = P["laws"] / "_para_baseline.json"
    base = json.loads(base_p.read_text(encoding="utf-8")) if base_p.exists() else None
    L += paragraph_section(vs, base)
    L += refs_section(vs, base)
    # ---- SCANNED
    L += ["## 5. SCANNED（文字層不足，未做 OCR）", ""]
    sc_law = [v["version_id"] for v in vs if v["n_articles"] == 0]
    sc_app = [a for a in aps if a["scanned"]]
    L += [f"- 版本 PDF：{len(sc_law)} 個（條數為 0 者）{sc_law or ''}",
          f"- 附表 PDF：**{len(sc_app)}** 個（共 {len(aps)}）", "",
          _md_table(["附表檔", "類型", "依據", "頁數", "文字層字數"], [[a["file"], a["kind"], a["kind_basis"], a["n_pages"], a["n_chars"]] for a in sc_app]), ""]
    # ---- 附表類型
    L += ["## 6. 附表類型分布", ""]
    kc = Counter(a["kind"] for a in aps)
    bc = Counter((a["kind"], a["kind_basis"]) for a in aps)
    rows = []
    for k in KINDS:
        rows.append([k, kc.get(k, 0), bc.get((k, "by_content"), 0), bc.get((k, "by_filename"), 0), bc.get((k, "unresolved"), 0),
                     INVENTORY_DIST.get(k, 0), kc.get(k, 0) - INVENTORY_DIST.get(k, 0)])
    rows.append(["合計", len(aps), sum(1 for a in aps if a["kind_basis"] == "by_content"), sum(1 for a in aps if a["kind_basis"] == "by_filename"),
                 sum(1 for a in aps if a["kind_basis"] == "unresolved"), sum(INVENTORY_DIST.values()), ""])
    L += [_md_table(["類型", "數量", "其中 by_content", "by_filename", "unresolved(other)", "inventory 數量", "差"], rows), "",
          "by_filename＝標題文字命中規則；by_content＝標題只有編號（或標題無線索）改用內文前 300 字（已去空白）命中；"
          "unresolved＝仍為 other。", ""]
    # 與 inventory 比較
    inv_csv = P["app"] / "appendix_types.csv"
    ch = []
    if inv_csv.exists():
        with inv_csv.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if r["inventory_kind"] and r["inventory_kind"] != r["kind"]:
                    ch.append([r["file"], r["inventory_kind"], r["kind"], r["kind_basis"]])
    L += [f"### 與 inventory 分類不同的附表（{len(ch)}）", "",
          "差異來源：內文分類改為先去除空白再取前 300 字，並新增 `_CONTENT_RULES`（只對內文、標題規則之後才用）。", "",
          _md_table(["附表檔", "inventory", "本次", "依據"], ch), ""]
    oth = [a for a in aps if a["kind"] == "other"]
    L += [f"### 仍為 other（{len(oth)}）", "",
          _md_table(["附表檔", "標題", "SCANNED", "表數", "內文前 60 字"],
                    [[a["file"], a["title"], a["scanned"], a["n_tables"], a["text_head"][:60]] for a in oth]), ""]
    # ---- 附表對照
    L += ["## 7. 附表檔 ↔ 條文中的「附表N」對照（以各法規最新版本為準；啟發式）", ""]
    latest = {}
    for v in vs:
        latest[v["law"]] = v
    have = defaultdict(set)
    for a in aps:
        have[a["law"]].add(a["appendix_no"])
    miss, unref = [], []
    for law, v in latest.items():
        cited = {t for a in v["articles"] for t in a["appendix_tokens"]}
        files = have.get(law, set())
        m = sorted(t for t in cited if t not in files and t.startswith("附表") and t != "附表")
        u = sorted(t for t in files if t not in cited and not (t == "附表" and "附表" in {c[:2] for c in cited}))
        if m:
            miss.append([law, "、".join(m[:8]) + (f" …（共 {len(m)} 個）" if len(m) > 8 else "")])
        if u:
            unref.append([law, "、".join(u)])
    L += ["條文引用、但沒有附表檔（可能：檔案未下載，或引用的是他法／本條文內的表）：", "",
          _md_table(["法規", "缺少的附表"], miss) if miss else "無", "",
          "有附表檔、但最新版條文沒有引用：", "", _md_table(["法規", "未被引用的附表"], unref) if unref else "無", ""]
    # ---- 待確認
    L += ["## 8. 待使用者確認", ""]
    L += _confirm_items(vs, aps)
    out = P["laws"] / "parse_report.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    with (P["laws"] / "_warnings.jsonl").open("w", encoding="utf-8") as fo:     # docs/context/02 §1：只列出，不自動修
        for v in vs:
            nb = v["numbering"]
            w = {"version_id": v["version_id"], "check_version": v["check_version"], "gaps": nb["gaps"],
                 "duplicates": nb["duplicates"], "out_of_order": nb["out_of_order"], "sub_without_base": nb["sub_without_base"]}
            if any(w[k] for k in w if k != "version_id"):
                fo.write(json.dumps(w, ensure_ascii=False) + "\n")
    write_manifest_fixes(P, vs)
    return out


def _confirm_items(vs: list[dict], aps: list[dict]) -> list[str]:
    items = []
    ren = sorted({(v["law_name_in_filename"], v["law_name_at_version"]) for v in vs if "NAME_DIFFERS_FILE_VS_HEADER" in v["flags"]})
    for a, b in ren:
        items.append(f"檔名「{a}」與 PDF 表頭「{b}」不同。是否視為同一部法規的不同名稱？（程式暫以檔名為正規名；"
                     "若是改名，改名前後條號是否等價需另行判斷，目前**沒有**做任何對照。）")
    old = sorted({(v["law_name_at_version"], v["law"]) for v in vs if "OLD_NAME_AT_VERSION" in v["flags"]})
    for a, b in old:
        items.append(f"〔已裁決 R4-8〕PDF 表頭舊名「{a}」＝現名「{b}」（同一部法規，修法改名）；舊名登錄為 OLD_NAME 別名。"
                     "改名前後的**條號是否等價**仍是法律判斷：由 align_versions 對齊（有改名的相鄰版本）提供候選，需人工確認。")
    items.append("〔已裁決 R4-9／R4-10〕manifest_laws.csv 沒有資料列：effective_from 以 PDF 表頭日期往下做（EFFECTIVE_DATE_ASSUMED）；"
                 "職安法三版用 configs/version_overrides.yaml 的裁決日期。沿革範本見 data/interim/versions/enactment_history_template.csv，"
                 "填好後重跑 build_registry（缺版本檢查才會有結果）。")
    ne = [v["version_id"] for v in vs if "PARTLY_NOT_YET_EFFECTIVE" in v["flags"]]
    if ne:
        items.append(f"〔已裁決 R4-11〕{len(ne)} 個版本的表頭註記「部分或全部條文尚未生效」：納入；"
                     "條文層級施行日由 build_registry 從施行條抽出，見 data/interim/versions/enactment_report.md（抽不出者列在該報告）。")
    nop = [v["source_file"] for v in vs if "HEADER_HAS_ONLY_PUBLISH_DATE" in v["flags"]]
    if nop:
        items.append(f"{len(nop)} 個檔案表頭只有「發布日期」（新訂法規的首版），程式以發布日期當 amended_on。")
    amb = sorted({(v["law"], v["parent_law"], v["parent_law_basis"]) for v in vs if v["parent_law_basis"] in ("FIRST_NAMED_AMBIGUOUS", "UNRESOLVED")})
    if amb:
        items.append("子法第 1 條點名多部法律、沒有「（以下簡稱本法）」，「本法」暫取第一部（是否正確屬法律解讀，請確認）："
                     + "；".join(f"{a}→{b}（{c}）" for a, b, c in amb))
    items.append("〔已裁決 R4-3〕附表確認是最新版，一律綁定該法規最新版本（APPENDIX_VERSION_ASSUMED）；舊版附表內容若不同屬研究限制。")
    items.append("〔已裁決 R4-12〕條文引用但沒有檔案的附表（多為申請表單類，見第 7 節）不補下載；build_kg 建 Appendix 節點並標 APPENDIX_FILE_MISSING。")
    return [f"{i}. {t}" for i, t in enumerate(items, 1)]


def write_manifest_fixes(P: dict, vs: list[dict]) -> Path:
    L = ["# manifest 建議（parse_laws 產生；data/raw 不可改，請使用者自行更新 manifest_laws.csv）", "",
         "- `data/raw/laws/manifest_laws.csv` 目前只有註解範例，沒有任何資料列。parse_laws 暫以 PDF 表頭日期當 effective_from。",
         "- 完整建議列（321 檔）見 `data/interim/inventory/manifest_suggestions_laws.csv`；以下只列需要使用者判斷的項目。", ""]
    rows = []
    for v in vs:
        if v["layout"] == "SINGLE":
            rows.append([v["source_file"], v["amended_on"], v["promulgated_on"] or "", v["header"].get("施行日期", ""),
                         "請確認 effective_from（表頭施行日／公布日／行政院定施行日）"])
    L += ["## 職業安全衛生法（單一法規列印版，沿革完整）", "",
          _md_table(["檔案", "修正日 amended_on", "公布日", "表頭施行日", "建議"], rows), "",
          "- **已裁決（DECISIONS R4-10）**：102 年版 effective_from＝2013-07-03（PDF 無施行日，暫用公布日，旗標 EFFECTIVE_FROM_PROMULGATION）、"
          "108 年版 2019-06-15、114 年版 2026-07-01；放在 configs/version_overrides.yaml（manifest 唯讀且尚空）。manifest 填好後可刪除 override。",
          "- `職業安全衛生法_102年修正.pdf`：修正日 2013-06-18、公布 2013-07-03；本法施行日期由行政院定之（PDF 沒有寫施行日）。"
          "R4-10 裁決暫用公布日 2013-07-03（旗標 EFFECTIVE_FROM_PROMULGATION）；事件期間從 2014-07-03 起，無實質影響。", ""]
    ne = [[v["source_file"], v["header"].get("生效狀態", "")] for v in vs if "PARTLY_NOT_YET_EFFECTIVE" in v["flags"]]
    L += ["## 表頭註記『部分或全部條文尚未生效』", "", _md_table(["檔案", "生效狀態"], ne) if ne else "無", "",
          "建議在 manifest 的 effective_from 填實際施行日，notes 寫明哪些條文另定施行日。", ""]
    ren = sorted({(v["source_file"], v["law_name_in_filename"], v["law_name_at_version"]) for v in vs if "NAME_DIFFERS_FILE_VS_HEADER" in v["flags"]})
    L += ["## 名稱", ""]
    for f, a, b in ren:
        L.append(f"- `{f}`：檔名「{a}」，表頭「{b}」→ manifest `law_name` 請填該版本當時名稱「{b}」，`renamed_from` 欄與正規名由使用者決定。")
    tr = sorted({(v["source_file"], v["law_name_in_filename"], v["law_name_at_version"]) for v in vs if "NAME_TRUNCATED_FILENAME" in v["flags"]})
    for f, a, b in tr:
        L.append(f"- `{f}`：檔名名稱被截斷 → manifest `law_name` 請填「{b}」。")
    nofix = [v["source_file"] for v in vs if "FILENAME_NO_修正" in v["flags"]]
    for f in nofix:
        L.append(f"- `{f}`：檔名缺「修正」，表頭只有發布日期（首次發布版）；建議 notes 填「首次發布」。")
    out = P["laws"] / "manifest_fixes.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return out


# ------------------------------------------------------------------ 抽樣
def _tree(nodes: list[dict], depth: int = 0) -> list[str]:
    names = ["項", "款", "目"]
    out = []
    for n in nodes:
        out.append("  " * depth + f"- **{names[min(depth, 2)]}{n['num']}**（{n.get('id', '')}）：{n['text']}")
        out += _tree(n.get("children", []), depth + 1)
    return out


def _art_label(a: dict) -> str:
    return f"第 {a['article']} 條" + (f"之 {a['article_sub']}" if a["article_sub"] else "")


def write_spot_check(cfg: dict, seed: int = 20261129) -> Path:
    P = _paths(cfg)
    vs, _ = _load(P)
    rng = random.Random(seed)
    cands = []   # (version, article)
    for v in vs:
        for a in v["articles"]:
            if not a["deleted"]:
                cands.append((v, a))
    real_formula = lambda a: [f for f in a["formulas"] if not f["expr"].startswith("<未偵測")]
    strata = [
        ("框線表格（COLUMNS 版面）", lambda v, a: a["tables"] and v["layout"] == "COLUMNS"),
        ("框線表格（PLAIN 版面）", lambda v, a: a["tables"] and v["layout"] == "PLAIN"),
        ("公式", lambda v, a: bool(real_formula(a))),
        ("「附表」參照", lambda v, a: bool(a["appendix_tokens"]) and not a["tables"] and not real_formula(a)),
    ]
    plain = lambda v, a: not a["tables"] and not real_formula(a) and not a["appendix_tokens"] and len(a["text_flat"]) >= 40
    for lay in ("SINGLE", "COLUMNS", "COLUMNS", "PLAIN", "PLAIN", None):
        strata.append((f"一般條文（{lay or '任一'}版面）", (lambda lay: lambda v, a: plain(v, a) and (lay is None or v["layout"] == lay))(lay)))
    chosen, used_laws, used_ids = [], set(), set()
    for label, pred in strata:
        pool = [(v, a) for v, a in cands if pred(v, a) and a["node_id"] not in used_ids]
        if not pool:
            continue
        laws = sorted({v["law"] for v, _ in pool})
        fresh = [l for l in laws if l not in used_laws] or laws
        law = rng.choice(fresh)
        vl = sorted({v["version_id"] for v, _ in pool if v["law"] == law})
        vid = rng.choice(vl)
        sub = sorted((a["node_id"], v, a) for v, a in pool if v["version_id"] == vid and v["law"] == law)
        _, v, a = sub[rng.randrange(len(sub))]
        used_laws.add(law)
        used_ids.add(a["node_id"])
        chosen.append((label, v, a))
    L = ["# 人工對照抽樣（10 條）", "",
         f"固定種子 {seed}，分層隨機：2 條框線表格（COLUMNS／PLAIN 版面各 1）、1 條公式、1 條「附表」參照、6 條一般條文"
         "（版面 SINGLE 1、COLUMNS 2、PLAIN 2、任一 1）；同一法規盡量不重複。請對照原 PDF 檢查：條號、項款目切分、"
         "表格儲存格、公式、有無混入頁首頁尾。頁碼＝條文標題所在頁（1 起算）。", ""]
    for i, (label, v, a) in enumerate(chosen, 1):
        L += [f"## {i}. {v['law']} {_art_label(a)}　〔{label}〕", "",
              f"- 法規名稱：{v['law']}（PDF 表頭：{v['law_name_at_version']}）",
              f"- 版本：{v['version_id']}（修正日 {v['amended_on']}；版面 {v['layout']}）",
              f"- 來源 PDF：`{v['source_file']}`　頁碼：{a['page'] if a['page'] else '（無）'} / 共 {v['n_pages']} 頁",
              f"- 章節：{a['chapter'] or '（無）'}　旗標：{a['flags']}　node_id：`{a['node_id']}`", "",
              "### 解析出的條文（項／款／目）", ""]
        L += _tree(a["paragraphs"]) or [a["text_flat"]]
        L.append("")
        if a["tables"]:
            for j, t in enumerate(a["tables"]):
                L += [f"### 框線表格 {j + 1}（旗標 {t['flags']}）", "", t["markdown"], ""]
        fs = real_formula(a)
        if fs or label == "公式":
            L += ["### 公式抽取", ""]
            for f in a["formulas"]:
                L += [f"- 算式：`{f['expr']}`", f"  - 變數：{f['variables']}", f"  - 查表（LOOKUP_IN）：{f['lookups']}"]
            L.append("")
        if a["appendix_tokens"]:
            L += [f"### 附表參照：{a['appendix_tokens']}", "", f"- refs（附表類）：{[r for r in a['refs'] if r['kind'] == 'appendix']}", ""]
        if a["numbers"]:
            L += [f"### 數值（前 6 個）：" + "；".join(f"{n['raw']}→{n['op']}{n['value']:g}({n['dim']})" for n in a["numbers"][:6]), ""]
        L += ["### 原文字串（含換行，供對照）", "", "```", a["text"][:1500], "```", ""]
    out = P["laws"] / "spot_check_10.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return out
