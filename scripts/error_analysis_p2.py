"""P16-6（docs/plans/86 §3）：事後描述分析，只讀既有輸出、KG 與標籤；不執行任何模型、不重新推論、不做檢定。

(1) 表 9：第二階段評估樣本（218 案）依災害類型的引用 F1／非標註引用率（三個方法）。
    災害類型用 representativeness.canon（與表 1 相同的代碼↔名稱對應）；案數 ≥ 15 的類型各自一列，其餘併為「其他」。
    指標與 run_t3.summarize 相同（跨案加總 TP 後計算；非標註引用率＝不在 gold 的有效引用 ÷ 有效引用）。
(2) 依 gold 條文所屬法規（條次最多的前 5 部＋其他）：約束生成（修正停止準則）的 gold 召回，
    以及「在 CRC 集合內卻沒被選」占該法規 gold 條次的比例（與圖 4 錯誤分解同一定義：fig3_error_decomp_p2.py）。
(3) 版本化的反事實：測試集（368 案）每個 gold 條次，若候選全集只用該法規在 KG 中的最新版本，
    (a) 同條號、同概念（concept_id 相同）；(b) 條號存在但概念不同；(c) 條號不存在或已刪除。報告 (b)＋(c) 的比例。

輸入：data/interim/p2/per_case/<run>.jsonl（score_t3 逐案輸出）、data/processed/v1/{test,cases_v1}.jsonl（標籤與災害類型欄位）、
data/processed/v1/legal_nodes.jsonl（KG）、runs/t1_test/cand/candidates_test.jsonl、data/interim/t3/test_rest_218/cand_g1.jsonl。
輸出：results/p2/error_analysis_p2.json、results/tables/t9_error_by_type.md（只有統計，不含案件文字）。

用法：python scripts/error_analysis_p2.py
"""
from __future__ import annotations
import json, re, sys, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from kggse.t3 import load_jsonl  # noqa: E402
import representativeness as REP  # noqa: E402
from run_t3 import summarize  # noqa: E402

PC = ROOT / "data" / "interim" / "p2" / "per_case"
V1 = ROOT / "data" / "processed" / "v1"
METHODS = [("約束生成（修正停止準則）", "t3p2_g1v2_rest_p2test"),
           ("開源模型自由生成＋事後過濾", "t3p2_b8_rest_p2test_F"),
           ("商用模型＋幾何候選集合", "t3p2_b12c_rest_p2test")]
MIN_N = 15
TOP_LAWS = 5
OTHER = "其他"


def law_of(art_id: str) -> str:
    return art_id.split("@", 1)[0]


def by_type(rows_by_method: dict[str, list[dict]], ctype: dict[str, str]) -> list[dict]:
    n = Counter(ctype[r["case_id"]] for r in next(iter(rows_by_method.values())))
    big = [t for t, k in sorted(n.items(), key=lambda x: (-x[1], x[0])) if k >= MIN_N and t != REP.UNMAPPED]
    group = lambda cid: ctype[cid] if ctype[cid] in big else OTHER
    out = []
    for g in big + [OTHER]:
        row = {"type": g}
        for name, rows in rows_by_method.items():
            sub = [r for r in rows if group(r["case_id"]) == g]
            s = summarize(sub)
            row["n_cases"] = len(sub)
            row["n_gold"] = sum(len(r["gold"]) for r in sub)
            row[name] = {"cite_f1": s["cite_f1"], "not_in_gold_rate": s["not_in_gold_rate"]}
        out.append(row)
    allrow = {"type": "全部", "n_cases": len(next(iter(rows_by_method.values()))),
              "n_gold": sum(len(r["gold"]) for r in next(iter(rows_by_method.values())))}
    for name, rows in rows_by_method.items():
        s = summarize(rows)
        allrow[name] = {"cite_f1": s["cite_f1"], "not_in_gold_rate": s["not_in_gold_rate"]}
    return out + [allrow]


def by_law(rows: list[dict], rrf: dict, crc: dict) -> list[dict]:
    cnt: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        pred = set(r["pred"])
        for g in r["gold"]:
            c = cnt[law_of(g)]
            c["n_gold"] += 1
            if g in pred:
                c["hit"] += 1
            elif g not in set(rrf[r["case_id"]][:50]):
                c["s1"] += 1
            elif g not in crc[r["case_id"]]:
                c["s2"] += 1
            else:
                c["s3"] += 1
    top = [l for l, _ in sorted(cnt.items(), key=lambda x: (-x[1]["n_gold"], x[0]))[:TOP_LAWS]]
    groups: dict[str, Counter] = {l: cnt[l] for l in top}
    groups[OTHER] = sum((cnt[l] for l in cnt if l not in top), Counter())
    groups["全部"] = sum(cnt.values(), Counter())
    out = []
    for l, c in groups.items():
        if not c["n_gold"]:                                              # 法規不超過 5 部時「其他」為空
            continue
        out.append({"law": l, "n_gold": c["n_gold"], "recall": c["hit"] / c["n_gold"],
                    "in_crc_not_selected": c["s3"] / c["n_gold"], "not_in_top50": c["s1"] / c["n_gold"],
                    "in_top50_not_in_crc": c["s2"] / c["n_gold"], "n_laws": 1 if l not in (OTHER, "全部") else
                    len([x for x in cnt if x not in top]) if l == OTHER else len(cnt)})
    return out


_PARA_NO = re.compile(r"(?m)^\s*\d+\s{2,}")                           # 新版 PDF 的項次編號「1   」「2   」（排版，不是內容）


def norm_text(t: str | None) -> str:
    """內容比較用（P16-7）：去掉行首項次編號，NFKC 後刪除空白與標點。"""
    t = unicodedata.normalize("NFKC", _PARA_NO.sub("", t or ""))
    return "".join(ch for ch in t if not (ch.isspace() or unicodedata.category(ch)[0] in "PZ"))


def counterfactual_latest(test_cases: list[dict], nodes_path: Path) -> dict:
    """只用 KG 與 gold 標籤。最新版本＝該法規 LawVersion 中 valid_from 最晚者。"""
    latest_ver: dict[str, tuple[str, str]] = {}
    arts: dict[str, dict] = {}
    for r in load_jsonl(nodes_path):
        if r["type"] == "LawVersion":
            cur = latest_ver.get(r["law"])
            if cur is None or r["valid_from"] > cur[0]:
                latest_ver[r["law"]] = (r["valid_from"], r["version"])
        elif r["type"] == "Article":
            arts[r["node_id"]] = {"version": r["version"], "key": r["key"], "concept": r.get("concept_id"),
                                  "law": r["law"], "deleted": bool(r.get("deleted")),
                                  "text": norm_text(r.get("text"))}
    by_ver_key = {(a["version"], a["key"]): a for a in arts.values()}
    cnt, missing = Counter(), 0
    same_version = 0
    for c in test_cases:
        for g in c["gold_specific"]:
            a = arts.get(g)
            if a is None:
                missing += 1
                continue
            lv = latest_ver[a["law"]][1]
            same_version += a["version"] == lv
            b = by_ver_key.get((lv, a["key"]))
            if b is None or b["deleted"]:
                cnt["c_absent"] += 1
            elif b["concept"] == a["concept"]:
                cnt["a_same"] += 1
                if a["version"] != lv and a["text"] != b["text"]:
                    cnt["a_same_text_amended"] += 1                     # 條號、概念相同，事故日版本之後內容已修正
            else:
                cnt["b_other_concept"] += 1
    n = cnt["a_same"] + cnt["b_other_concept"] + cnt["c_absent"]
    return {"n_cases": len(test_cases), "n_gold": n, "gold_not_in_kg": missing, "gold_already_latest": same_version,
            **{k: cnt[k] for k in ("a_same", "b_other_concept", "c_absent")},
            "share_b": cnt["b_other_concept"] / n, "share_c": cnt["c_absent"] / n,
            "share_b_plus_c": (cnt["b_other_concept"] + cnt["c_absent"]) / n,
            "a_same_text_amended": cnt["a_same_text_amended"], "share_a_text_amended": cnt["a_same_text_amended"] / n}


def table_md(types: list[dict], laws: list[dict], cf: dict) -> str:
    m0 = METHODS[0][0]
    L = ["# 表 9（事後描述）：第二階段評估樣本依災害類型的引用 F1", "",
         "| 災害類型 | 案數 | gold 條次 | " + " | ".join(n for n, _ in METHODS) + " |",
         "|---|---|---|" + "---|" * len(METHODS)]
    for r in types:
        L.append(f"| {r['type']} | {r['n_cases']} | {r['n_gold']} | "
                 + " | ".join(f"{r[n]['cite_f1']:.3f}" for n, _ in METHODS) + " |")
    L += ["", "非標註引用率：", "",
          "| 災害類型 | " + " | ".join(n for n, _ in METHODS) + " |", "|---|" + "---|" * len(METHODS)]
    for r in types:
        L.append(f"| {r['type']} | " + " | ".join(f"{r[n]['not_in_gold_rate']:.3f}" for n, _ in METHODS) + " |")
    L += ["", f"依 gold 條文所屬法規（{m0}）：", "",
          "| 法規 | gold 條次 | 召回 | 在 CRC 集合內、沒被選 | 不在召回前 50 名 | 前 50 名內、不在 CRC 集合 |", "|---|---|---|---|---|---|"]
    for r in laws:
        L.append(f"| {r['law']} | {r['n_gold']} | {r['recall']:.3f} | {r['in_crc_not_selected']:.3f} | "
                 f"{r['not_in_top50']:.3f} | {r['in_top50_not_in_crc']:.3f} |")
    L += ["", "版本化的反事實（測試集 gold 條次；只用 KG 與標籤）：", "",
          f"- gold 條次 {cf['n_gold']}（{cf['n_cases']} 案）；已是最新版本 {cf['gold_already_latest']}",
          f"- (a) 同條號同概念 {cf['a_same']}；(b) 條號存在、概念不同 {cf['b_other_concept']}（{cf['share_b']:.3f}）；"
          f"(c) 條號不存在或已刪除 {cf['c_absent']}（{cf['share_c']:.3f}）",
          f"- (b)＋(c)：{cf['b_other_concept'] + cf['c_absent']} 條次（{100 * cf['share_b_plus_c']:.1f}%）",
          f"- (a) 中事故日版本之後內容已修正（去項次編號、空白與標點後比較）：{cf['a_same_text_amended']} 條次"
          f"（{100 * cf['share_a_text_amended']:.1f}%）", ""]
    return "\n".join(L)


def main() -> int:
    REP.MAPPING.update(REP.build_mapping(load_jsonl(V1 / "cases_v1.jsonl")))
    test = load_jsonl(V1 / "test.jsonl")
    ctype = {c["case_id"]: REP.canon(c.get("accident_type"), c.get("accident_code")) for c in test}
    rows = {name: load_jsonl(PC / f"{rid}.jsonl") for name, rid in METHODS}
    ids = [{r["case_id"] for r in rs} for rs in rows.values()]
    assert all(s == ids[0] for s in ids) and len(ids[0]) == 218, "三個方法的案件集合應相同（218 案）"
    rrf = {r["case_id"]: r["ranked"] for r in load_jsonl(ROOT / "runs" / "t1_test" / "cand" / "candidates_test.jsonl")}
    crc = {r["case_id"]: {x["id"] for x in r["candidates"]}
           for r in load_jsonl(ROOT / "data" / "interim" / "t3" / "test_rest_218" / "cand_g1.jsonl")}
    types = by_type(rows, ctype)
    laws = by_law(rows[METHODS[0][0]], rrf, crc)
    cf = counterfactual_latest(test, V1 / "legal_nodes.jsonl")
    res = {"note": "事後描述；只讀既有輸出、KG 與標籤；不執行模型、不做檢定", "min_n": MIN_N,
           "by_type": types, "by_law_g1v2": laws, "counterfactual_latest_version": cf}
    (ROOT / "results" / "p2" / "error_analysis_p2.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    md = table_md(types, laws, cf)
    (ROOT / "results" / "tables" / "t9_error_by_type.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
