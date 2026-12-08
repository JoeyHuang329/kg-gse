"""P2：相鄰版本條文對齊、concept_id、人工確認清單。

    python -m kggse.stages.align_versions --config configs/data.yaml

範圍：施行日 ≥ scope_start（預設 2014-07-03）的版本，加上 scope_start 當天仍有效的那一版（`VersionRegistry.in_scope`）。
輸入  data/interim/versions/registry.json、data/interim/laws/<版本ID>.json
輸出  data/interim/alignment/<法規>__<舊>__<新>.csv      old_key,new_key,kind,score,also,review（舊／新＝版本 effective_from）
      data/interim/alignment/concepts.json                {版本ID: {條 key: concept_id}}（concept_id 沿版本鏈產生）
      data/interim/alignment/pairs.json                   對齊的版本對清單（build_kg 用）
      data/interim/alignment/alignment_summary.md         各法規各 kind 數量、需人工確認數
      data/interim/alignment/alignment_review.md          給隊友的人工確認清單（中文、自足可讀）
      data/interim/kg/basis_categories.json               職安法第 6 條第 1 項各款（三版）＋款層級對齊
對齊結果不自動「修正」：RENUMBERED／SPLIT／MERGE／score<0.5（有配對者）一律列進 alignment_review.md。
"""
from __future__ import annotations
import csv, json, re
from collections import Counter, defaultdict
from pathlib import Path

from .common import ROOT, load_config, parse_args

REVIEW_KINDS = {"RENUMBERED", "SPLIT", "MERGE"}
CLASS_ORDER = ["obligation", "structure", "parent", "management", "procedure"]     # procedure 最後
CLASS_ZH = {"obligation": "義務類（SPECIFIC 候選）", "structure": "構造／檢查標準類", "parent": "母法與施行細則",
            "management": "管理類", "procedure": "行政程序類（不進候選）", "unclassified": "未分類"}
KIND_ZH = {"RENUMBERED": "條號改變（內容相近）", "SPLIT": "一條拆成多條", "MERGE": "多條合併成一條", "MODIFIED": "同條號但內容有修改"}


def law_class_map(cfg: dict) -> dict[str, str]:
    import yaml
    p = ROOT / cfg.get("law_classes", "configs/law_classes.yaml")
    d = yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {}
    m = {}
    for c in CLASS_ORDER:
        for l in d.get(c, []) or []:
            m[l] = c
    return m


def article_text(a: dict) -> str:
    """對齊用文字：條文（表格以〔表格〕代替）＋表格儲存格文字。刪除條文不進對齊。"""
    t = a.get("text_flat") or a["text"]
    cells = " ".join(c for tb in a.get("tables", []) for row in tb.get("rows", []) for c in row)
    return (t + " " + cells).strip()


def key_label(key: str | None) -> str:
    """a12-1 → 第 12-1 條"""
    if not key:
        return "—"
    m = re.fullmatch(r"a(\d+)(?:-(\d+))?", key)
    return f"第 {m.group(1)}{('-' + m.group(2)) if m.group(2) else ''} 條" if m else key


def needs_review(r) -> bool:
    if r.kind in REVIEW_KINDS:
        return True
    return r.old_key is not None and r.new_key is not None and r.score < REVIEW_SCORE


REVIEW_SCORE = 0.5


def trunc(t: str, n: int) -> str:
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= n else t[:n] + "…"


def esc(t: str) -> str:
    return t.replace("|", "｜").replace("\n", " ")


def run(cfg: dict, force: bool = False) -> dict:
    global REVIEW_SCORE
    from ..versions import VersionRegistry, SCOPE_START
    from ..version_align import align_versions, align_params, concept_ids
    from ..basis_category import build_basis_table
    from .parse_laws import load_versions
    interim = ROOT / cfg.get("interim", "data/interim")
    out = interim / "alignment"
    from ..frozen_aux import guard_overwrite
    guard_overwrite([out, interim / "kg" / "basis_categories.json"], force)   # CC-23
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*.csv"):
        f.unlink()
    scope_start = str(cfg.get("alignment", {}).get("scope_start", SCOPE_START))
    a_cfg = cfg.get("alignment", {})
    REVIEW_SCORE = float(a_cfg.get("review_below", a_cfg.get("review_score_below", 0.5)))   # CC-19
    a_params = align_params(cfg)
    reg = VersionRegistry.load(interim / "versions" / "registry.json")
    vdict = load_versions(interim / "laws")
    lmap = law_class_map(cfg)
    summary: dict[str, list[dict]] = defaultdict(list)
    review: list[dict] = []
    concepts: dict[str, dict[str, str]] = {}
    pairs: list[dict] = []
    for law, vs in sorted(reg.by_law.items()):
        scoped = [v for v in vs if reg.in_scope(v, scope_start)]
        if not scoped:
            continue
        texts = []
        for v in scoped:
            d = vdict[v.vid]
            texts.append({a["key"]: article_text(a) for a in d["articles"] if not a["deleted"]})
        chain = []
        for (va, ta), (vb, tb) in zip(zip(scoped, texts), zip(scoped[1:], texts[1:])):
            rows = align_versions(ta, tb, **a_params)
            chain.append(rows)
            name = f"{law}__{va.effective_from}__{vb.effective_from}.csv"
            with (out / name).open("w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["old_key", "new_key", "kind", "score", "also", "review"])
                for r in rows:
                    w.writerow([r.old_key or "", r.new_key or "", r.kind, f"{r.score:.4f}", r.also,
                                "NEEDS_REVIEW" if needs_review(r) else ""])
            cnt = Counter(r.kind for r in rows)
            nrev = sum(1 for r in rows if needs_review(r))
            summary[law].append({"old": va.vid, "new": vb.vid, "counts": dict(cnt), "n_review": nrev, "file": name,
                                 "n_old": len(ta), "n_new": len(tb)})
            pairs.append({"law": law, "old": va.vid, "new": vb.vid, "file": name})
            for r in rows:
                if needs_review(r):
                    review.append({"law": law, "old_v": va.vid, "new_v": vb.vid, "row": r, "file": name})
        maps = concept_ids(chain, list(texts[0]), law)
        for v, m in zip(scoped, maps):
            concepts[v.vid] = m
    (out / "concepts.json").write_text(json.dumps(concepts, ensure_ascii=False), encoding="utf-8")
    (out / "pairs.json").write_text(json.dumps(pairs, ensure_ascii=False, indent=1), encoding="utf-8")
    # 母法款別
    kg_dir = interim / "kg"
    kg_dir.mkdir(parents=True, exist_ok=True)
    basis = build_basis_table(vdict, reg)
    (kg_dir / "basis_categories.json").write_text(json.dumps(basis, ensure_ascii=False, indent=1), encoding="utf-8")
    write_summary(out / "alignment_summary.md", summary, scope_start, lmap)
    write_review(out / "alignment_review.md", review, vdict, lmap, basis, scope_start)
    tot = Counter()
    for l, ps in summary.items():
        for p in ps:
            tot.update(p["counts"])
    return {"n_laws_with_pairs": len(summary), "n_pairs": len(pairs), "kinds": dict(tot),
            "n_review_rows": len(review), "review_by_kind": dict(Counter(r["row"].kind if r["row"].kind in REVIEW_KINDS else "LOW_SCORE" for r in review)),
            "basis_versions": [(b["version"], b["n"]) for b in basis["versions"]],
            "n_concepts": len({c for m in concepts.values() for c in m.values()})}


def write_summary(path: Path, summary, scope_start, lmap) -> None:
    kinds = ["SAME", "MODIFIED", "RENUMBERED", "SPLIT", "MERGE", "DELETED", "ADDED"]
    L = ["# 版本對齊摘要（align_versions）", "",
         f"範圍：施行日 ≥ {scope_start} 的版本，加上 {scope_start} 當天仍有效的那一版；對齊相鄰版本（舊→新）。",
         f"需人工確認＝RENUMBERED／SPLIT／MERGE，加上有配對但 score < {REVIEW_SCORE} 的列；DELETED／ADDED 不在確認清單內（只計數）。", "",
         "| 法規 | 類別 | 舊版 | 新版 | " + " | ".join(kinds) + " | 需人工確認 |", "|---|---|---|---|" + "---|" * len(kinds) + "---|"]
    tot = Counter()
    nrev = 0
    for law in sorted(summary, key=lambda l: (CLASS_ORDER.index(lmap.get(l, "management")) if lmap.get(l) else 2.5, l)):
        for p in summary[law]:
            c = p["counts"]
            tot.update(c)
            nrev += p["n_review"]
            L.append(f"| {law} | {lmap.get(law, '未分類')} | {p['old'].split('@')[1]} | {p['new'].split('@')[1]} | "
                     + " | ".join(str(c.get(k, 0)) for k in kinds) + f" | {p['n_review']} |")
    L += ["", f"**合計**：{sum(len(v) for v in summary.values())} 組版本對；" + "，".join(f"{k} {tot.get(k, 0)}" for k in kinds) + f"；需人工確認 {nrev} 列。"]
    n_single = None
    path.write_text("\n".join(L), encoding="utf-8")


def _side(vdict, vid, key) -> tuple[str, str]:
    d = vdict[vid]
    a = next((x for x in d["articles"] if x["key"] == key), None)
    if not a:
        return "（找不到）", ""
    return a["text_flat"] if a.get("text_flat") else a["text"], d["source_file"]


def write_review(path: Path, review, vdict, lmap, basis, scope_start) -> None:
    by_law: dict[str, list] = defaultdict(list)
    for r in review:
        by_law[r["law"]].append(r)
    def order(l):
        c = lmap.get(l)
        return (CLASS_ORDER.index(c) if c else 3.5, l)
    n_by_kind = Counter(r["row"].kind if r["row"].kind in REVIEW_KINDS else "LOW" for r in review)
    L = ["# 版本對齊：人工確認清單", "",
         "## 這份清單是做什麼的", "",
         "同一部法規修法後，條號可能改變、一條被拆成兩條、兩條被合併。程式用文字相似度自動把「舊版的條」對到「新版的條」，"
         "但**下面這些列程式沒有把握**，需要人看過。請看每一列的新舊條文，判斷程式配對得對不對。", "",
         "怎麼確認：", "- 每一列左邊是舊版條文、右邊是新版條文（太長會截斷，完整內容請看標示的 JSON 檔與條號）。",
         "- 若兩邊講的是**同一件事**（只是換了條號或稍作修改），勾「☑ 正確」。",
         "- 若不是同一件事，勾「☑ 錯誤」，並在「正確對應」欄寫新版的正確條號（沒有對應就寫「無」）。",
         "- **請不要直接改程式輸出的 CSV**；把結果交回，由主代理統一處理。", "",
         "列的類型：",
         "- **條號改變（RENUMBERED）**：內容相近但條號不同。常見原因是中間插入或刪除條文，造成後面條號順移。",
         "- **一條拆成多條（SPLIT）**／**多條合併成一條（MERGE）**：程式把一條對到多條（或反過來）。",
         f"- **低分（score < {REVIEW_SCORE}）**：同條號或有配對、但相似度偏低，可能是大幅修改，也可能是配錯。", "",
         f"範圍：施行日 ≥ {scope_start} 的版本，加上 {scope_start} 當天仍有效的那一版。法規依類別排序（義務類、構造類先，行政程序類最後）。", "",
         f"**共 {len(review)} 列**：條號改變 {n_by_kind.get('RENUMBERED', 0)}、拆分 {n_by_kind.get('SPLIT', 0)}、合併 {n_by_kind.get('MERGE', 0)}、低分 {n_by_kind.get('LOW', 0)}。", ""]
    # 目錄
    L += ["## 目錄", "", "| 類別 | 法規 | 版本對 | 列數 |", "|---|---|---|---|"]
    for law in sorted(by_law, key=order):
        pc = Counter((r["old_v"].split("@")[1], r["new_v"].split("@")[1]) for r in by_law[law])
        for (a, b), n in sorted(pc.items()):
            L.append(f"| {CLASS_ZH[lmap.get(law, 'unclassified')]} | {law} | {a} → {b} | {n} |")
    L += [f"| 母法 | 職業安全衛生法 第 6 條第 1 項各款 | 三個版本之間 | 見最後一節 |", ""]
    idx = 0
    cur_class = None
    for law in sorted(by_law, key=order):
        cls = lmap.get(law, "unclassified")
        if cls != cur_class:
            L += [f"## 類別：{CLASS_ZH[cls]}", ""]
            cur_class = cls
        L += [f"### {law}", ""]
        rows = sorted(by_law[law], key=lambda r: (r["old_v"], r["row"].kind, r["row"].old_key or "", r["row"].new_key or ""))
        last = None
        for r in rows:
            rr = r["row"]
            if (r["old_v"], r["new_v"]) != last:
                L += [f"#### 版本 {r['old_v'].split('@')[1]} → {r['new_v'].split('@')[1]}", ""]
                last = (r["old_v"], r["new_v"])
            idx += 1
            ot, of = _side(vdict, r["old_v"], rr.old_key)
            nt, nf = _side(vdict, r["new_v"], rr.new_key)
            tag = KIND_ZH.get(rr.kind, rr.kind) if rr.kind in REVIEW_KINDS else f"低分（{rr.kind}）"
            extra = f"；同一{'舊' if rr.kind == 'SPLIT' else '新'}條另配對到 {key_label(rr.also)}" if rr.also else ""
            L += [f"**[{idx}] {law}：舊 {key_label(rr.old_key)} → 新 {key_label(rr.new_key)}**　〔{tag}，相似度 {rr.score:.2f}{extra}〕", "",
                  f"| 舊版（{r['old_v'].split('@')[1]}，{key_label(rr.old_key)}） | 新版（{r['new_v'].split('@')[1]}，{key_label(rr.new_key)}） |", "|---|---|",
                  f"| {esc(trunc(ot, 200))} | {esc(trunc(nt, 200))} |",
                  f"| `{of}`／{rr.old_key} | `{nf}`／{rr.new_key} |", "",
                  "☐ 正確　☐ 錯誤→正確對應：＿＿＿＿", ""]
    L += write_basis_section(basis)
    path.write_text("\n".join(L), encoding="utf-8")


def write_basis_section(basis: dict) -> list[str]:
    vs = basis["versions"]
    L = ["## 母法款別：職業安全衛生法第 6 條第 1 項各款（三個版本之間）", "",
         "這一節不是程式配對，而是把三個版本的第 6 條第 1 項各款**逐款比對**（款次與文字皆取自 PDF）。"
         "處分紀錄常寫到「第 6 條第 1 項第 N 款」，款次若在版本間變動，標籤就要跟著版本走，所以需要你確認下列變動是否真的存在。", "",
         "| 版本 | 款數 | 有效區間 |", "|---|---|---|"]
    for b in vs:
        L.append(f"| {b['version']} | {b['n']} | {b['effective_from']} ～ {b['valid_to'] or '迄今'} |")
    L.append("")
    if not vs:
        return L + ["（找不到職安法版本）"]
    for al in basis["alignment"]:
        o = next(b for b in vs if b["version"] == al["old_version"])
        n = next(b for b in vs if b["version"] == al["new_version"])
        on = {c["num"]: c for c in o["categories"]}
        nn = {c["num"]: c for c in n["categories"]}
        kinds = Counter(r["kind"] for r in al["rows"])
        L += [f"### {al['old_version']} → {al['new_version']}", "",
              f"款數 {len(on)} → {len(nn)}；" + "，".join(f"{k} {v}" for k, v in sorted(kinds.items())), ""]
        chg = [r for r in al["rows"] if r["kind"] != "SAME"]
        if not chg:
            L += ["**各款款次與文字完全相同，沒有增刪款。**（仍請勾選確認）", "", "☐ 同意　☐ 不同意：＿＿＿＿", ""]
            continue
        for r in chg:
            ot = on[r["old"]]["text"] if r["old"] is not None else "（無）"
            nt = nn[r["new"]]["text"] if r["new"] is not None else "（無）"
            L += [f"- **{r['kind']}**：舊第 {r['old'] if r['old'] is not None else '—'} 款 → 新第 {r['new'] if r['new'] is not None else '—'} 款（相似度 {r['score']}）", "",
                  f"| 舊 | 新 |", "|---|---|", f"| {esc(trunc(ot, 160))} | {esc(trunc(nt, 160))} |", "",
                  "☐ 正確　☐ 錯誤→正確對應：＿＿＿＿", ""]
    return L


def main() -> None:
    args = parse_args("P2 align_versions", lambda ap: ap.add_argument("--force", action="store_true", help="覆寫 kg-v1 已登記的檔案（CC-23）"))
    cfg = load_config(args.config)
    print(json.dumps(run(cfg, force=args.force), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
