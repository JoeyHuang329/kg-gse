"""M7 表格（61 §7.1、62 §9）：數字全部由程式填入，不手抄。

表 1  資料與圖譜統計（v1 切分 × source × period；legal_nodes／legal_edges 的類型計數）
表 1b 引用核對（資料階段已產生：results/tables/t1b_citation_verify.md；這裡只確認存在並連結）
表 2  T1 主表：R@20／R@50（RRF 召回）、ex-F1 [95% CI]、macro-F1、tail-F1 [95% CI]、CRC 平均集合大小、實際 FNR
表 2m 4 項主要比較（差、95% CI、單尾 p、Holm）
表 3  T1 消融與 source × period 2×2（top-k ex-F1；格子 n < 10 只報 n 與點估計）、CRC vs top-k、φ 的貢獻、敏感度
表 4  T3：H1／H2「比率（筆數）」、引用 P／R／F1、不在 gold 引用率 [CI]、解析失敗、空集合、秒／案、成本；比較 ③ 與 P／R／F1 並列
表 5  人工抽查 h3_40（merge_h3.py 的結果；沒有就留待填）
表 6  代表性（representativeness.py 的結果；沒有公開網資料就註明）

第二階段：python scripts/make_tables.py --stage p2（表 10；make_tables_p2.py）
用法：python scripts/make_tables.py --eval results/eval_test.json --t1-dir runs/t1_test --cand runs/t1_test/cand/candidates_test.jsonl
          --gold-split test --out-dir results/tables [--t3-cost t3_b12=t3_b12_test] [--h3 …] [--repr …] [--tag test]
"""
from __future__ import annotations
import argparse, json, math, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from evaluate import mean_ci, ratio_ci, t1_rows, tail_nd  # noqa: E402
from kggse.stages.common import runs_root  # noqa: E402

NAMES = {"t1_b0": "B0 頻率", "t1_b1": "B1 BM25", "t1_b2": "B2 句向量", "t1_rrf": "RRF", "t1_b5": "B5 學習融合（無幾何）",
         "t1_box_phi": "**BOX＋φ（本方法）**", "t1_a1_phi": "A1 點向量＋φ", "t1_a15_phi": "A15 盒子無聚合＋φ",
         "t1_box_nophi": "BOX（無 φ）", "t1_a1_nophi": "A1（無 φ）", "t1_a15_nophi": "A15（無 φ）",
         "t3_g1": "**G1（本方法）**", "t3_b11": "B11（η=0）", "t3_b8": "B8 Qwen3-8B 自由生成", "t3_b12": "B12 Claude Sonnet 5.5"}


def f(x, d=3):
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{d}f}"


def ci(c):
    return "" if not c else f" [{f(c[0])}, {f(c[1])}]"


def pv(p, nb):
    return "—" if p is None else (f"< {1 / nb:.4f}" if p == 0 else f"{p:.4f}")


def load(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def table1(out: Path, note: str) -> None:
    v1 = ROOT / "data" / "processed" / "v1"
    rows = ["# 表 1 資料與法規圖譜統計（v1；data-v1、kg-v1）", "", "## 案件（source × period × 切分）", "",
            "| 切分 | osha·le2018 | taichung·le2018 | taichung·ge2019 | 合計 |", "|---|---|---|---|---|"]
    for sp in ("train", "val_tune", "calib", "test", "test_t3_150", "test_t3_60"):
        cs = load(v1 / f"{sp}.jsonl")
        c = Counter(f"{x.get('source')}·{x.get('period')}" for x in cs)
        rows.append(f"| {sp} | {c['osha·le2018']} | {c['taichung·le2018']} | {c['taichung·ge2019']} | {len(cs)} |")
    nodes = Counter(json.loads(l).get("type") for l in (v1 / "legal_nodes.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())
    edges = Counter(json.loads(l).get("type") or json.loads(l).get("rel") for l in
                    (v1 / "legal_edges.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())
    rows += ["", "## 法規圖譜（節點、邊的類型）", "", "| 節點類型 | 數量 |", "|---|---|"]
    rows += [f"| {k} | {v:,} |" for k, v in nodes.most_common()]
    rows += ["", "| 邊類型 | 數量 |", "|---|---|"] + [f"| {k} | {v:,} |" for k, v in edges.most_common()]
    rows += ["", "- 表 1b（引用核對）見 `t1b_citation_verify.md`（資料階段產生，鎖定前；V-02）。", note]
    (out / "t1_data.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


def recall_rrf(cand: Path, gold_split: str) -> dict:
    gold = {c["case_id"]: set(c["gold_specific"]) for c in load(ROOT / "data" / "processed" / "v1" / f"{gold_split}.jsonl")}
    rs = {20: [], 50: []}
    for r in load(cand):
        g = gold.get(r["case_id"])
        if not g:
            continue
        for k in rs:
            rs[k].append(len(set(r["ranked"][:k]) & g) / len(g))
    return {k: (sum(v) / len(v) if v else None) for k, v in rs.items()}


def table2(out, ev, t1d, met, rec, nb, seed, note):
    rows = [f"# 表 2 T1 主表（{met['split']}，n＝{met['n_cases']}）", "",
            "| 方法 | R@20 | R@50 | ex-F1 [95% CI] | macro-F1 | tail-F1 [95% CI] | CRC 平均集合大小 | CRC 實際 FNR |",
            "|---|---|---|---|---|---|---|---|"]
    for m in ev["t1"]["methods_primary"]:
        r = met["results"][m]
        tk = t1_rows(t1d, m, "topk")
        e = mean_ci([x["f1"] for x in tk], nb, seed)
        num, den = tail_nd(tk)
        t = ratio_ci(num, den, nb, seed)
        R20, R50 = (rec[20], rec[50]) if m == "t1_rrf" else (None, None)
        rows.append(f"| {NAMES.get(m, m)}（k={r['k']}） | {f(R20)} | {f(R50)} | {f(e['mean'])}{ci(e['ci'])} | {f(r['topk']['macro_f1'])} | "
                    f"{f(t['value'])}{ci(t['ci'])} | {f(r['crc']['avg_size'], 2)} | {f(r['crc']['fnr'])} |")
    ti = met.get("tail_info") or {}
    rows += ["", f"- top-k：k 由 val_tune 選定（configs/final/t1_*.yaml）；CRC：α=0.1、λ̂ 由 calib 決定。",
             f"- tail＝{met['split']} gold 條文中 train concept 頻率的後 50%（同頻率不切開）：{ti.get('n_tail')}／{ti.get('n_labels')} 個條文，"
             f"切點頻率 {ti.get('cutoff_freq')}，train 未出現 {ti.get('n_zero')} 個。",
             "- R@K 只對召回排序（RRF 前 100）有定義；學習方法在 RRF 前 50 內重排。", note]
    (out / "t2_t1.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


def table2m(out, res, nb, note):
    rows = ["# 表 2m 主要比較（4 項；單尾；Holm α=0.05；案件層級成對 bootstrap）", "",
            "| # | 比較 | 指標 | n | A | B | 差（A−B） [95% CI] | 單尾 p | Holm | 方向符合假設 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for k, v in res["main"]["comparisons"].items():
        if v.get("status"):
            rows.append(f"| {k} | {v['name']} | {v['metric']} | — | — | — | {v['status']} | — | — | — |")
            continue
        rows.append(f"| {k} | {v['name']} | {v['metric']} | {v['n']} | {f(v['a'])} | {f(v['b'])} | {f(v['diff'])}{ci(v['ci'])} | "
                    f"{pv(v['p'], nb)} | {'拒絕 H0' if v['holm_reject'] else '不拒絕'} | {'是' if v.get('direction_as_hypothesized') else '否'} |")
    c3 = res["main"]["comparisons"].get("3", {})
    if c3.get("n"):
        rows += ["", f"- 比較 ③ 為比例型指標（Σ不在 gold／Σ有效引用）：有效重抽 {c3['n_valid_boot']}；兩邊分母皆 0 略過 {c3['n_skipped_both_zero']}、"
                 f"一邊為 0 略過 {c3['n_skipped_one_zero']}；沒有任何有效引用的案件：G1 {c3['n_cases_a_no_valid_citation']}、"
                 f"B8 {c3['n_cases_b_no_valid_citation']}。**必須與表 4 的引用 P／R／F1 一起解讀**（G1 選得少）。"]
    rows += [f"- bootstrap {res['n_boot']} 次、seed {res['seed']}；p＝0 表示 {res['n_boot']} 次重抽中沒有一次方向相反。", note]
    (out / "t2m_main_comparisons.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


def table3(out, ev, res, met, note):
    ex = res["exploratory"]
    rows = ["# 表 3 T1 消融與分期／分來源（top-k ex-F1；格子 n < 10 只報 n 與點估計）", "",
            "| 設定 | ex-F1（全部） | osha·le2018 | taichung·le2018 | taichung·ge2019 | tail-F1 | CRC ex-F1 | CRC 平均集合大小 |",
            "|---|---|---|---|---|---|---|---|"]
    for m in ev["t1"]["methods_primary"] + ev["t1"]["methods_exploratory"]:
        r = met["results"][m]
        cells = ex["c"][m]["topk"]

        def cell(key):
            c = cells.get(key) or {"n": 0}
            if not c["n"]:
                return "n=0"
            e = c["ex_f1"]
            return f"{f(e['mean'])}{ci(e['ci'])}（n={c['n']}）" if c["ci_reported"] else f"{f(e['mean'])}（n={c['n']}，不報 CI）"
        rows.append(f"| {NAMES.get(m, m)} | {f(r['topk']['ex_f1'])} | {cell('osha×le2018')} | {cell('taichung×le2018')} | "
                    f"{cell('taichung×ge2019')} | {f(r['topk']['tail_f1'])} | {f(r['crc']['ex_f1'])} | {f(r['crc']['avg_size'], 2)} |")
    rows += ["", "## φ 的貢獻（*_phi − *_nophi；探索性 b）", "", "| 配對 | ex-F1 差 [95% CI] | tail-F1 差 [95% CI] |", "|---|---|---|"]
    rows += [f"| {k} | {f(v['ex_f1_diff'])}{ci(v['ex_f1_ci'])} | {f(v['tail_f1_diff'])}{ci(v['tail_f1_ci'])} |" for k, v in ex["b"].items()]
    rows += ["", "## CRC 效率（α=0.1；探索性 a）", "", "| 方法 | 平均集合大小 [95% CI] | 實際 FNR [95% CI] |", "|---|---|---|"]
    rows += [f"| {NAMES.get(m, m)} | {f(v['avg_set_size']['mean'], 2)}{ci(v['avg_set_size']['ci'])} | {f(v['fnr']['mean'])}{ci(v['fnr']['ci'])} |"
             for m, v in ex["a"].items()]
    rows += ["", "## 敏感度：gold_specific_consistent（探索性 d；top-k ex-F1）", "", "| 方法 | ex-F1 [95% CI] |", "|---|---|"]
    rows += [f"| {NAMES.get(m, m)} | {f(v['mean'])}{ci(v['ci'])} |" for m, v in ex["d"].items()]
    rows += ["", "- osha·ge2019 恆為空（職安署彙編只到 107 年），不列；時期與來源的效果在 test 中無法完全分開（CC-2、V-09）。",
             "- " + ex.get("d_note", ""), note]
    (out / "t3_t1_ablation.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


def table4(out, res, costs, nb, note):
    t3 = res["t3"]
    dec = res.get("decision") or {}
    rows = [f"# 表 4 T3（樣本：{dec.get('sample', '—')}；依 V-12 時間規則）", "",
            "| 方法 | n | H1 比率（筆數） | H2 比率（筆數） | 引用 P | 引用 R | 引用 F1 | 不在 gold 引用率 [95% CI] | 解析失敗率 | 空集合案數 | 平均引用數 | 秒／案 | 成本（USD） |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for m in ("t3_g1", "t3_b11", "t3_b8", "t3_b12"):
        v = t3.get(m)
        if not v:
            rows.append(f"| {NAMES[m]} | 未提供 |" + " |" * 11)
            continue
        ng = v["not_in_gold"]
        rows.append(f"| {NAMES[m]} | {v['n_cases']} | {f(v['h1_rate'])}（{v['n_h1']}） | {f(v['h2_rate'])}（{v['n_h2']}） | {f(v['cite_p'])} | "
                    f"{f(v['cite_r'])} | {f(v['cite_f1'])} | {f(ng['value'])}{ci(ng['ci'])} | {f(v['parse_failure_rate'])} | "
                    f"{v['n_empty_pred']} | {f(v['avg_pred'], 2)} | {f(v['avg_seconds'], 1)} | {f(costs.get(m), 3) if m in costs else '—（Colab）'} |")
    c3 = res["main"]["comparisons"].get("3", {})
    if c3.get("n"):
        rows += ["", f"- 比較 ③（G1 vs B8，不在 gold 引用率，越低越好）：差 {f(c3['diff'])}{ci(c3['ci'])}，單尾 p {pv(c3['p'], nb)}，"
                 f"Holm {'拒絕 H0' if c3['holm_reject'] else '不拒絕'}。G1 偏保守（空集合與平均引用數見上），**此比較須與引用 P／R／F1 一起解讀**。"]
    tx = res.get("t3_exploratory") or {}
    e = tx.get("e_g1_vs_b11")
    if e:
        rows += ["", "## G1 vs B11：只差幾何先驗（探索性；不做檢定、不做 Holm）", "",
                 f"同一份 BOX＋φ CRC 候選、同一提示與結束選項；G1 η=4，B11 η=0。n＝{e['n']}；空集合案數 G1 {e['empty_a']}、B11 {e['empty_b']}。", "",
                 "| 指標 | G1 | B11 | 差（G1−B11） [95% CI] |", "|---|---|---|---|"]
        for k, lab in (("p", "引用 P"), ("r", "引用 R"), ("f1", "引用 F1")):
            v = e[k]
            rows.append(f"| {lab} | {f(v['a'])} | {f(v['b'])} | {f(v['diff'])}{ci(v['ci'])} |")
    st = tx.get("c_t3_strata")
    if st:
        rows += ["", "## source × period（探索性 c；格子 n < 10 只報 n 與點估計）", "",
                 "| 方法 | 格子 | n | 引用 P | 引用 R | 引用 F1 | 不在 gold 引用率 [95% CI] | 空集合 |", "|---|---|---|---|---|---|---|---|"]
        for m in ("t3_g1", "t3_b11", "t3_b8", "t3_b12"):
            for cell, v in (st.get(m) or {}).items():
                if not v.get("n"):
                    continue
                ng = v["not_in_gold"]
                rows.append(f"| {NAMES[m]} | {cell} | {v['n']} | {f(v['cite_p'])} | {f(v['cite_r'])} | {f(v['cite_f1'])} | "
                            f"{f(ng['value'])}{ci(ng['ci']) if v['ci_reported'] else '（不報 CI）'} | {v['n_empty_pred']} |")
        rows.append("- osha×ge2019 恆為空；時期與來源在 test 中部分混淆（CC-2、V-09）。")
    rows += ["- H1＝不存在於任何版本的條文；H2＝存在但不在事故日有效版本（CC-9 施行日覆寫）；比率＝筆數 ÷ 全部引用筆數（去重後）。"
             "G1／B11 的 H1、H2 為構造性 0，只報告、不檢定。",
             "- 空集合：G1／B11 第一槽就選結束選項（明確答「沒有」，不算解析失敗）；B8／B12 只寫結束選項時同理。", note]
    (out / "t4_t3.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


def table5(out, h3, note):
    rows = ["# 表 5 人工抽查 h3_40（盲化；V-06）", "", "| 方法 | n | 真的誤用 [Wilson 95% CI] | 可辯護的合理引用 | 無法判斷 |", "|---|---|---|---|---|"]
    if not h3:
        rows.append("| G1 | {{h3_g1_n}} | {{h3_g1_misuse}} | {{h3_g1_defensible}} | {{h3_g1_unknown}} |")
        rows.append("| B8 | {{h3_b8_n}} | {{h3_b8_misuse}} | {{h3_b8_defensible}} | {{h3_b8_unknown}} |")
        rows.append("")
        rows.append("- 人工評分尚未回收（merge_h3.py 產生後重跑本程式）。")
    else:
        for m in sorted(h3["by_method"], key=lambda x: (x != "G1", x)):
            v = h3["by_method"][m]
            ko = v.get("defensible_key_omission")
            dfs = f"{v['defensible']}" + (f"（其中關鍵漏列 {ko}）" if ko is not None else "")
            rows.append(f"| {m} | {v['n']} | {v['misuse']}（{f(v['misuse_rate'])}）{ci(v['misuse_ci'])} | {dfs} | {v['unknown']} |")
        rows += ["", "- 評分者：外部法律系學生一位（盲化，不知道方法名稱）。",
                 f"- G1 抽樣筆數：{h3.get('g1_sampled')}（CC-33：不足 20 筆全取）。" +
                 (f" Cohen's κ（兩位評分者）＝{f(h3['kappa'])}（n={h3['kappa_n']}）。" if h3.get("kappa") is not None else " 只有一位評分者，不算 κ（評分者間一致性未估計）。"),
                 "- 「關鍵漏列」：選填欄 key_omission（CC-36，標註進行中加入），判「可辯護」且評分者認為是本案關鍵、原報告應列而漏列者；只作描述，不進主要指標。"]
    rows.append(note)
    (out / "t5_h3.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


def table6(out, rep, note):
    rows = ["# 表 6 代表性（test vs 重大職業災害公開網 107–115 年；V-10；只描述、不加權主結果）", ""]
    if not rep or rep.get("status") != "ok":
        rows += [f"- {(rep or {}).get('status', '尚未執行 representativeness.py')}", note]
    else:
        rows += ["| 災害類型 | test 比例 | 公開網比例 | 差 |", "|---|---|---|---|"]
        rows += [f"| {r['type']} | {f(r['test'])} | {f(r['frame'])} | {f(r['diff'])} |" for r in rep["rows"]]
        rows += ["", f"- TVD＝{f(rep['tvd'])}；test 缺少的類型（公開網占比 ≥ {rep['gap_min_share']}）：{'、'.join(rep['gaps']) or '無'}。",
                 f"- test n＝{rep['n_test']}；公開網 n＝{rep['n_frame']}（{rep['frame_years']}）。"]
        cl = rep.get("classification")
        if cl:
            mm = "；".join(f"代碼 {d['code']}：資料「{d['data'] or '（未出現）'}」／標準「{d['standard'] or '—'}」" for d in cl["mapping_vs_standard"])
            un = "、".join(f"{k or '（空白）'} {v}" for k, v in cl["unmapped_frame_names"].items())
            rows += [f"- 分類來源：{cl['source']}（{cl['n_pairs']} 個代碼＋名稱配對）。無效代碼（範圍外）：{cl['invalid_codes'] or '無'}；"
                     f"同票代碼：{cl['ties'] or '無'}。",
                     f"- 與標準分類表不一致：{mm or '無'}。",
                     f"- 未對應（不計入比例）：test {rep['n_unmapped_test']} 案；公開網 {rep['n_unmapped_frame']} 案（{un}）。"]
        rows.append(note)
    (out / "t6_representativeness.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["m7", "p2"], default="m7",
                    help="m7＝第一階段表 1–7（預設，行為不變）；p2＝第二階段表（目前：表 10；見 make_tables_p2.py）")
    ap.add_argument("--eval")
    ap.add_argument("--t1-dir")
    ap.add_argument("--cand")
    ap.add_argument("--gold-split")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--t3-cost", nargs="*", default=[], help="method=run_id：成本取該 run 每案 usd 的合計（B12）")
    ap.add_argument("--h3", default=None)
    ap.add_argument("--repr", default=None)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    if a.stage == "p2":
        import make_tables_p2
        out = Path(a.out_dir or ROOT / "results" / "tables")
        out.mkdir(parents=True, exist_ok=True)
        make_tables_p2.run(out, f"\n<!-- 由 scripts/make_tables.py --stage p2 產生{('（' + a.tag + '）') if a.tag else ''}；不要手改 -->")
        print("寫入：", sorted(p.name for p in out.glob("t*.md") if p.name.startswith(("t10", "t8_p2", "t8b_p2", "t9_judge"))))
        return 0
    miss = [k for k in ("eval", "t1_dir", "cand", "gold_split", "out_dir") if getattr(a, k) is None]
    if miss:
        ap.error("--stage m7 需要 " + "、".join("--" + k.replace("_", "-") for k in miss))
    import yaml
    ev = yaml.safe_load((ROOT / "configs" / "final" / "eval.yaml").read_text(encoding="utf-8"))
    res = json.loads(Path(a.eval).read_text(encoding="utf-8"))
    t1d = Path(a.t1_dir) if Path(a.t1_dir).is_absolute() else ROOT / a.t1_dir
    met = json.loads((t1d / "metrics.json").read_text(encoding="utf-8"))
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    note = f"\n<!-- 由 scripts/make_tables.py 產生{('（' + a.tag + '）') if a.tag else ''}；不要手改 -->"
    nb, seed = res["n_boot"], res["seed"]
    costs = {}
    for kv in a.t3_cost:
        m, rid = kv.split("=", 1)
        p = runs_root() / rid / "outputs.jsonl"
        costs[m] = sum(r.get("usd") or 0 for r in load(p)) if p.exists() else None
    cand = Path(a.cand) if Path(a.cand).is_absolute() else ROOT / a.cand
    table1(out, note)
    table2(out, ev, t1d, met, recall_rrf(cand, a.gold_split), nb, seed, note)
    table2m(out, res, nb, note)
    table3(out, ev, res, met, note)
    table4(out, res, costs, nb, note)
    table5(out, json.loads(Path(a.h3).read_text(encoding="utf-8")) if a.h3 and Path(a.h3).exists() else None, note)
    table6(out, json.loads(Path(a.repr).read_text(encoding="utf-8")) if a.repr and Path(a.repr).exists() else None, note)
    print("寫入：", sorted(p.name for p in out.glob("t*.md")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
