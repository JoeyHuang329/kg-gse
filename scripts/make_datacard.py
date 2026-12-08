"""資料卡（61 §1.8、03 §8；V-02、V-03、V-07、V-09；CC-6、CC-7、CC-9、CC-12～CC-14）→ data/processed/v1/DATA_CARD.md。

只寫數字與規則，不含報告原文、案情段落、人名或人工判定的內容文字（V-14）。
人工檔（suspect_v3、align_check10、refers_check10）還沒填時，對應段落寫「待填」；填好後重跑即可。
凍結（/freeze-data）前最後一次執行；凍結後不得就地修改（硬規則 6）。

用法：python scripts/make_datacard.py
"""
from __future__ import annotations
import collections, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.annotation import read_rows  # noqa: E402

CASES = ROOT / "data" / "interim" / "cases"
CIT = ROOT / "data" / "interim" / "citations"
KG = ROOT / "data" / "interim" / "kg"
V1 = ROOT / "data" / "processed" / "v1"
SPLITS = ("train", "val_tune", "calib", "test")


def pct(a, b):
    return f"{a}/{b}（{a / b:.1%}）" if b else f"{a}/0"


def table(head: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
    return out


def load_split(s):
    return [json.loads(l) for l in (V1 / f"{s}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


def judged_counts(rows, col):
    c = collections.Counter((r.get(col) or "").strip() for r in rows)
    return c, sum(v for k, v in c.items() if k)


def type_names(sp) -> dict[str, str]:
    """代碼 → 資料中最常見的類型名稱（只供顯示）。"""
    c = collections.defaultdict(collections.Counter)
    for xs in sp.values():
        for x in xs:
            if x.get("accident_code") not in (None, ""):
                c[str(int(x["accident_code"]))][x.get("accident_type") or ""] += 1
    return {k: v.most_common(1)[0][0] for k, v in c.items()}


def concept_rule_lines(sp, train_c) -> list[str]:
    """CC-16：concept 的實際連結規則，以及 test gold 中依賴低分（< 0.5）對齊步的跨版本連結數。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location("sac", ROOT / "scripts" / "sample_align_check.py")
    sac = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sac)
    nxt = sac.alignment_chain()
    tr = collections.defaultdict(collections.Counter)
    for x in sp["train"]:
        for a in x["gold_specific"]:
            if x["concepts"].get(a):
                tr[x["concepts"][a]][a] += 1
    pairs = {(tr[c].most_common(1)[0][0], a) for x in sp["test"] for a in x["gold_specific"]
             for c in [x["concepts"].get(a)] if c in train_c and a not in tr[c]}
    scores = [sac.chain(nxt, o, n)[0] for o, n in pairs]
    low = sum(1 for s in scores if s is not None and s < 0.5)
    return ["- **concept 的實際連結規則（CC-16）**：相鄰版本的條文以字元 2–3-gram TF-IDF 餘弦相似度做一對一指派（匈牙利演算法；"
            "同條號在指派時加 0.15，只影響「誰配誰」），配對的原始相似度 ≥ 0.35 就沿用同一 concept_id；0.35–0.5 只標 NEEDS_REVIEW，"
            "不切斷 concept。這些門檻寫在 data.yaml 的 alignment（keep_tau、same_number_bonus、review_below；CC-19）。"
            "例：設施規則 a29-5（2014→2020，0.4418）同條號、相似度 ≥ 0.35 → 同一 concept；人工判定為同一義務。",
            f"- test gold 的跨版本 concept 連結（train 最常見的條 ID → test 的不同版本 ID）{len(pairs)} 組，其中對齊鏈上最低分 < 0.5 的 {low} 組。",
            "- 版本對齊抽查只抽「內容有變」的組，只能估計假陽性（把不同義務連成同一 concept），無法估計假陰性（同一義務沒連上）。", ""]


def main() -> int:
    if (V1 / "SHA256SUMS").exists():
        print("v1 已凍結（SHA256SUMS 存在），不覆寫 DATA_CARD.md（硬規則 6）")
        return 1
    import yaml
    ls = json.loads((CASES / "label_stats.json").read_text(encoding="utf-8"))
    sr = json.loads((CASES / "splits_report.json").read_text(encoding="utf-8"))
    cfg = yaml.safe_load((ROOT / "configs" / "data.yaml").read_text(encoding="utf-8"))
    ovr = yaml.safe_load((ROOT / "configs" / "article_effective_overrides.yaml").read_text(encoding="utf-8"))
    excl = collections.Counter(json.loads(l).get("reason") for l in (CASES / "cases_excluded.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())
    sp = {s: load_split(s) for s in SPLITS}
    L = ["# DATA_CARD v1（scripts/make_datacard.py 產生；凍結於 data-v1）", "",
         "只含統計與規則；原文、人名與人工判定內容在 data/interim（不進 git，V-14）。", ""]

    # 1. 來源與納入
    L += ["## 1. 來源與納入", "",
          f"- 案件來源：職安署彙編（FORMAT_A，osha）與臺中市單案報告（taichung）。108、109 年彙編（FORMAT_B，無條號）與 reports/pacs 全部跳過（不做 silver）。",
          f"- 收錄條件：事故日 ≥ {cfg['event_window']['start']}（職安法施行日）。排除：事故日早於此日 {excl.get('BEFORE_WINDOW', 0)} 案；"
          f"抓不到事故日 {excl.get('NO_EVENT_DATE', 0)} 案（CC-6：不以檔案年度近似，列為限制）。",
          f"- 收錄案件 {ls['n_cases']}；至少一個 SPECIFIC 可在事故日版本解析（進評估）{ls['n_included']}；SPECIFIC 為 0 → 不進評估。"
          f"去重後進入切分 {sr['n_pool_included']} 案。",
          f"- 時期依事故日（CC-2）：le2018／ge2019（界線 {cfg['period']['boundary']}）；來源另計。", ""]

    # 2. 去重
    mr = sr.get("merged_pairs_by_rule", {})
    L += ["## 2. 去重（CC-3、CC-13）", "",
          f"- 合併組數 {sr['n_dup_groups_merged']}（其中跨來源 osha × taichung {sr['n_cross_source_groups']} 組）；丟棄重複 {sr['n_dropped_duplicates']} 案。",
          f"- 合併規則（配對數）：同區塊 5-gram Jaccard > {cfg['dedup']['jaccard_5gram']} → {mr.get('jaccard', 0)}；"
          f"同事故日＋正規化案名相同＋Jaccard ≥ {cfg['dedup'].get('same_title_min_jaccard')} → {mr.get('same_date_title', 0)}；"
          f"使用者裁決（dedup_review）→ {mr.get('manual_same', 0)}。",
          f"- 待人工檢視的配對：{sr['n_review_pairs']}。保留者規則：有明確條號 > 條號較多 > 欄位較完整 > 文字較長 > case_id。",
          "- 去重比對文字先去掉去識別化寫法（「劉罹災者」vs「劉○○」）、「民國」、標點與列舉符號。", ""]

    # 3. 切分
    b = sr["boundaries"]
    rows = []
    for s in SPLITS:
        c = collections.Counter((x["source"], x["period"]) for x in sp[s])
        rows.append([s, c[("osha", "le2018")], c[("taichung", "le2018")], c[("taichung", "ge2019")], len(sp[s])])
    acc = [d for d in sr["boundary_diag"] if "accepted" in d]
    L += ["## 3. 切分（事前規則；03 §6、62 §2）", "",
          f"- 單位：dup_group；界線取在事故年份上。test＝{b['test_from_year']} 年起（{sr['test_frac']:.2%}，規則 {cfg['split_rule']['test_frac']}）；"
          f"val＝{b['val_from_year']}" + (f"–{b['test_from_year'] - 1}" if b['test_from_year'] - 1 > b['val_from_year'] else "") + f" 年（{sr['val_frac']:.2%}，規則 {cfg['split_rule']['val_frac']}"
          + ("；略高於上限，CC-14 接受" if acc else "") + f"）；train＝其前。val 依單位以 seed {b['seed']} 對半分 val_tune／calib。", ""]
    L += table(["split", "osha le2018", "taichung le2018", "taichung ge2019", "合計"], rows) + [""]
    t3 = b["t3"]
    names = type_names(sp)
    comp = collections.Counter()
    for k, v in t3.get("strata_first60", {}).items():
        per, code = k.split("|")
        comp[(per, code)] += v
    codes = sorted({c for _, c in comp}, key=lambda c: (-sum(comp[(p, c)] for p in ("ge2019", "le2018")), c))
    L += [f"- test_t3_150：依（period × 災害類型代碼）比例分層（CC-15：代碼為整數；缺代碼 → 名稱對應 {t3.get('stratum_source', {}).get('name_map', 0)} 案；"
          f"仍缺 →「其他」{t3.get('stratum_source', {}).get('其他', 0)} 案）。test_t3_60＝其前 60：各時期內再依類型比例分配；"
          f"ge2019 {t3['ge2019_in_first']} 案（規則 ≥ {cfg['split_rule']['test_t3']['min_ge2019_in_first']}）。", "", "test_t3_60 的組成：", ""]
    L += table(["代碼", "類型", "le2018", "ge2019", "合計"],
               [[c, names.get(c, ""), comp[("le2018", c)], comp[("ge2019", c)], comp[("le2018", c)] + comp[("ge2019", c)]] for c in codes]) + [""]
    L += [
          f"- test 對 train 的 X_main 5-gram Jaccard：最大 {sr['test_vs_train_max_jaccard']['max']}、p95 {sr['test_vs_train_max_jaccard']['p95']}；≥ 0.5 者 {sr['test_vs_train_max_jaccard']['n_ge_0.5']}。", ""]

    # 4. 標籤
    n_art = ls["n_gold_specific"]
    L += ["## 4. 標籤（V-03）", "",
          f"- gold_specific（條，主評估）{n_art}；每案平均 {ls['specific_per_case']['mean_included']}（進評估案件）。",
          f"- 寫到項或款的條：{pct(ls['articles_with_fine'], n_art)}；有項款的條平均 {ls['mean_fine_per_article_with_fine']} 個項款 ID；gold_specific_fine {ls['n_gold_specific_fine']}。",
          f"- 有母法依據（gold_basis）的案件比例 {ls['gold_basis_coverage']:.1%}；母法直接義務子集（職安法第 5、16、24、26、27、37 條等，B5-ext）引用 {ls['parent_direct'].get('refs')} 次、{ls['parent_direct'].get('cases')} 案。",
          f"- 缺 concept_id 的 gold 條：{ls['concept_missing']}。", "", "角色分布（引用次數）：", ""]
    L += table(["角色", "次數"], [[k, v] for k, v in ls["roles"].items()]) + ["", "UNRESOLVED（不進 gold）：", ""]
    L += table(["原因", "次數"], [[k, v] for k, v in ls["unresolved"].items()]) + [""]
    L += ["範圍外法規（OUT_OF_SCOPE，與「認不出的法規名」分開計）：" + "、".join(f"{k} {v}" for k, v in ls["out_of_scope_by_law"].items()), ""]

    # 5. 版本綁定
    bs = ovr.get("by_scope", {})
    L += ["## 5. 版本綁定（CC-9、CC-12）", "",
          f"- 以事故日綁定有效版本；條文（或項）施行日＝max(版本表頭日期, 施行條款所定日期)；事故日早於施行日 → 前一版本；沒有前一版本 → UNRESOLVED_NO_VERSION（{ls['unresolved'].get('UNRESOLVED_NO_VERSION', 0)} 筆）。",
          f"- 施行日覆寫表（status: {ovr.get('status')}）：{ovr['n_entries']} 筆，套用 {ovr['n_applied']}（version {bs.get('version')}、article {bs.get('article')}、paragraph {bs.get('paragraph')}）；"
          f"不套用 subpart {bs.get('subpart')}、conditional {bs.get('conditional')}。",
          f"- **限制**：施行日以施行條款為準；PDF 沒有施行條款的版本（{len(ovr.get('versions_without_enact_clause', []))} 個）假設修正日即施行日。"
          "附表、款、目層級與依事業規模分段施行的條款未納入版本判定。", ""]

    # 6. concept（V-09）
    train_c = {x["concepts"].get(a) for x in sp["train"] for a in x["gold_specific"]} - {None}
    te = [(a, x["concepts"].get(a)) for x in sp["test"] for a in x["gold_specific"]]
    seen = sum(1 for _, c in te if c in train_c)
    nocon = sum(1 for _, c in te if c is None)
    train_ids = {a for x in sp["train"] for a in x["gold_specific"]}
    diff_id = sum(1 for a, c in te if c in train_c and a not in train_ids)
    L += ["## 6. 跨版本：test gold 與 train 的 concept（V-09）", "",
          f"- test gold 條次 {len(te)}：concept 在 train 出現過 {pct(seen, len(te))}；其中條 ID（版本）與 train 不同 {diff_id}；"
          f"concept 未在 train 出現 {len(te) - seen - nocon}；無 concept（新版才有、無法對應）{nocon}。",
          ]
    L += concept_rule_lines(sp, train_c)

    # 7. 人工核對
    r50 = read_rows(CIT / "review50.csv")
    c50, _ = judged_counts(r50, "ok?")
    n_n = sum(1 for r in r50 if (r.get("ok?") or "").upper() == "N")
    n_fixed = sum(1 for r in r50 if (r.get("ok?") or "").upper() == "N" and r.get("changed_since_review"))
    L += ["## 7. 人工核對", "",
          f"- 引用解析 review50（osha 35、taichung 15）：修正前正確率 {pct(c50.get('Y', 0), len(r50))}；"
          f"判錯的 {n_n} 列中 {n_fixed} 列在修正後的重跑結果改變，且與核對者的更正一致（修正後正確率 {pct(c50.get('Y', 0) + n_fixed, len(r50))}；"
          "此為推論，未重新人工核對）。錯誤類型：" + "、".join(f"{k} {v}" for k, v in collections.Counter(r.get('error_type') for r in r50 if r.get('error_type')).items()) + "。"]
    v3 = read_rows(CIT / "suspect_v3.csv")
    cv3, nj = judged_counts(v3, "判定")
    L.append(f"- 引用核對 SUSPECT（suspect_v3，3-3 修正後產生，共 {len(v3)} 筆；只報判定，不報精確度——樣本太小，且 "
             f"{sum(1 for r in v3 if r.get('in_v2_superseded') == 'y')} 筆的配對也在修正依據 suspect20_v2）：" +
             ("、".join(f"{k} {v}" for k, v in cv3.items() if k) if nj else "待填") +
             "。判定為「配對錯誤」的 osha-107-003-161 是報告漏寫「條」（「第25第1.2項」）造成句子跨過括號，已修正，重跑後為 CONSISTENT；"
             "判「不一致」的 taichung-108-002-01 重跑後歸入 VERSION_TEXT（CC-17）。")
    L.append("- suspect20_dev 與 suspect20_v2_superseded 是開發樣本（核對器依它們修改），不用來估計核對器精確度。")
    al = read_rows(KG / "align_check10.csv")
    ca, na = judged_counts(al, "同一義務？")
    L.append(f"- 版本對齊抽查 align_check10（內容有變的組，{len(al)} 組）：" + ("、".join(f"{k} {v}" for k, v in ca.items() if k) if na else "待填") +
             f" → 對齊規則維持（keep_tau {cfg['alignment']['keep_tau']}、review_below {cfg['alignment']['review_below']}；CC-16、CC-19）。")
    rf = read_rows(KG / "refers_check10.csv")
    cr, nr = judged_counts(rf, "正確？")
    L.append(f"- REFERS_TO 抽查 refers_check10（{len(rf)} 組）：" + ("、".join(f"{k} {v}" for k, v in cr.items() if k) if nr else "待填") +
             "。抽查後修正（CC-18）：跨法規參照改依來源條（項）的施行日（CC-9 覆寫）選目標版本，目標版本也須已施行"
             "（例：施行細則@2026-06-26 自 2026-07-01 施行 → 職安法@2026-07-01）；項款目標的文字與列舉沿用的後續項款原本就在圖譜中，"
             "只是抽查檔沒帶出，已補。")
    L.append("")

    # 8. 引用核對分布
    t1b = (ROOT / "results" / "tables" / "t1b_citation_verify.md").read_text(encoding="utf-8").splitlines()
    L += ["## 8. 引用核對分布（V-02；表 1b）", ""] + [l for l in t1b if l.startswith("|")] + [""]
    L += ["- VERSION_TEXT（CC-17，取代 SUSPECT_VERSION）：句子含有只出現在非事故日版本（同條同項款）的文字（≥ 6 字，以 4 字片段計，不要求順序）；"
          "只比對報告檔案年度次年年底前已公布的版本。SUSPECT 與 VERSION_TEXT 只統計，不修改 gold。",
          "- 引用偵測接受漏寫「條」的寫法（「第25第1.2項」→ 第 25 條第 1、2 項）：資料中 32 處，新增 gold_specific 2 條、gold_basis 6 案。", ""]

    # 9. 限制
    L += ["## 9. 已知限制", "",
          f"- 抓不到事故日的 {excl.get('NO_EVENT_DATE', 0)} 案排除（CC-6）。",
          "- 施行日假設與未納入的附表／款／目層級施行條款（見 §5）。",
          "- 人名遮蔽採規則＋停用詞＋使用者抽查，未逐筆人工確認，仍有殘留風險（CC-7）。",
          "- 跨頁插入句中的照片說明文字無法可靠判斷，保留在文字中（已知雜訊）。",
          f"- test 的 ge2019 案件只有 {sum(1 for x in sp['test'] if x['period'] == 'ge2019')} 案，且全部來自臺中市；時期與來源在 test 中高度重疊。",
          "- 引用核對器以文字相似度判定，門檻未調參；SUSPECT 只統計，不修改 gold_specific。", ""]
    V1.mkdir(parents=True, exist_ok=True)
    (V1 / "DATA_CARD.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:12]))
    print(f"... → {V1 / 'DATA_CARD.md'}（{len(L)} 行）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
