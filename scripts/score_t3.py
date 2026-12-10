"""T3 指標的本機計算（5-3）：Colab 的 test 輸出不含 gold，gold 只在本機（data/processed/v1）。

對每個 run 的 outputs.jsonl：依 v1 的固定順序取前 N 案（V-12：60 或 150），每案從輸出字串重新解析引用、以事故日判定
VALID／H1／H2／OUT_OF_SCOPE（kggse.t3.judge_citations），再用本機 gold 算不在 gold、引用 P／R／F1（run_t3.summarize）。
test 開頭的 split：先驗證 TEST_LOCK 中 t3 的兩份輸入清單（t3_inputs、t3_sources）。

案件順序取自 data/interim/t3/<split>/cases.jsonl（T3 的固定順序），gold 取自 data/processed/v1/<split>.jsonl。

第二階段（74 §2.4）：--filter none|universe|set（kggse.t3.filter_citations）。universe＝B8F、B12F；set＝只保留 --set-file 中該案的
候選（B8C、B12C 的集合過濾；--set-file 為 jsonl：{case_id, candidates: [id 或 {id, …}]}）。過濾時結果鍵與逐案檔名加上 --suffix
（預設 F／C），並另報「過濾前 H1、H2 筆數」（pre_h1、pre_h2）與「被過濾掉的引用數」（n_filtered）。
--gold-split 可用第二階段的 test_rest_218（gold 取自 data/processed/v1_p2）；--stage p2 時驗證 TEST_LOCK 的 p2 清單。

用法（6-3 會再加上時間規則的樣本判定）：
  python scripts/score_t3.py --runs t3_g1_test t3_b8_test --gold-split test_t3_150 --first 60
  python scripts/score_t3.py --runs t3_b8_test t3_b12_test --gold-split test_t3_150 --filter universe   # B8F、B12F（事後）
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from kggse.stages.common import is_test_split, read_lock, runs_root  # noqa: E402
from kggse.t3 import END_OPTION, FILTERS, filter_citations, judge_citations, load_jsonl, parse_output  # noqa: E402
from run_t3 import summarize  # noqa: E402


def verify_t3_lock(stage: str = "t3") -> None:
    from kggse.frozen_aux import sha256, verify_list
    lock = read_lock() or {}
    st = [s for s in lock.get("stages", []) if s.get("stage") == stage]
    if not st:
        raise SystemExit(f"{stage} 尚未鎖定")
    for rel, h in {**st[0].get("aux_manifests", {}), **st[0].get("local_manifests", {})}.items():
        if sha256(ROOT / rel) != h:
            raise SystemExit(f"{rel} 與 TEST_LOCK 不一致")
        n, bad = verify_list(ROOT / rel, ROOT)
        if bad:
            raise SystemExit(f"{rel}：{bad[:3]}")


def gold_source(split: str) -> Path:
    """gold 與事故日的來源：test_rest_218 → v1_p2；val60（val_tune 的 60 案子集；74 §2.8）→ v1/val_tune；其餘 → v1/<split>。"""
    if split == "test_rest_218":
        return ROOT / "data" / "processed" / "v1_p2" / f"{split}.jsonl"
    return ROOT / "data" / "processed" / "v1" / ("val_tune.jsonl" if split == "val60" else f"{split}.jsonl")


def name_suffix(filt: str, suffix: str | None) -> str:
    """結果鍵與逐案檔名的後綴：未指定 → none 無後綴、universe「_F」、set「_C」；指定空字串 → 無後綴；其他 → 「_<suffix>」。"""
    if suffix is None:
        return "" if filt == "none" else "_" + {"universe": "F", "set": "C"}[filt]
    return "_" + suffix if suffix else ""


def load_set_file(p: str | Path) -> dict[str, set[str]]:
    return {r["case_id"]: {x["id"] if isinstance(x, dict) else x for x in r["candidates"]} for r in load_jsonl(Path(p))}


def rescore(rows: list[dict], cases: list[dict], idx, first: int | None = None, filt: str = "none",
            sets: dict[str, set[str]] | None = None) -> list[dict]:
    """rows（任意順序、可能缺案）→ 依 cases 的固定順序，取前 first 案中已完成的列，附 gold 並重算判定（再依 filt 過濾）。"""
    order = [c["case_id"] for c in cases][:first] if first else [c["case_id"] for c in cases]
    byid = {r["case_id"]: r for r in rows}
    gold = {c["case_id"]: set(c["gold_specific"]) for c in cases}
    date = {c["case_id"]: c["event_date"] for c in cases}
    out = []
    for cid in order:
        r = byid.get(cid)
        if r is None:
            continue
        refs, ntags = parse_output(r["output"])
        empty = ntags == 0 and END_OPTION in (r["output"] or "")
        j = judge_citations(refs, date[cid], idx, gold[cid], explicit_empty=empty)
        if filt != "none":
            if filt == "set" and cid not in (sets or {}):
                raise SystemExit(f"--set-file 沒有 {cid}")
            j = filter_citations(j, filt, (sets or {}).get(cid))
        out.append({**r, **j, "gold": sorted(gold[cid])})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--gold-split", required=True)
    ap.add_argument("--first", type=int, default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--decision", default=None, help="apply_time_rule 的判定檔：取其 sample 決定 --first（150／60）")
    ap.add_argument("--per-case-dir", default=None, help="逐案結果（含 gold 判定）寫到這個資料夾：<run>.jsonl（evaluate.py 讀）")
    ap.add_argument("--allow-partial", action="store_true", help="允許固定順序的前 N 案有缺（只用於診斷；正式指標不可）")
    ap.add_argument("--filter", default="none", choices=FILTERS, help="事後過濾（74 §2.4）")
    ap.add_argument("--set-file", default=None, help="--filter set 的候選集合（jsonl）")
    ap.add_argument("--suffix", default=None, help="結果名稱後綴（預設 none→無、universe→F、set→C）；給空字串＝不加後綴（B8C／B12C 的方法輸出本身）")
    ap.add_argument("--stage", default="t3", choices=["t3", "p2"], help="test 時驗證哪一個鎖定階段的清單")
    a = ap.parse_args()
    if a.filter == "set" and not a.set_file:
        raise SystemExit("--filter set 需要 --set-file")
    sets = load_set_file(a.set_file) if a.set_file else None
    suffix = name_suffix(a.filter, a.suffix)
    if is_test_split(a.gold_split):
        verify_t3_lock(a.stage)
    if a.decision:
        d = json.loads(Path(a.decision).read_text(encoding="utf-8"))
        first = {"test_t3_150": 150, "test_t3_60": 60}.get(d["sample"])
        if first is None and str(d["sample"]).startswith("first_"):
            first = int(str(d["sample"])[6:])
        if first is None:
            raise SystemExit(f"判定為 {d['sample']}：沒有可用的樣本（照實報告）")
        if a.first and a.first != first:
            raise SystemExit("--first 與判定檔不一致")
        a.first = first
    from kggse.labels import LawIndex
    idx = LawIndex.load(ROOT / "data" / "interim", ROOT / "configs" / "law_classes.yaml",
                        ROOT / "configs" / "article_effective_overrides.yaml")
    # 順序＝T3 輸入的固定順序（val：20 案；test：test_t3_150）；gold 與事故日取自 v1（本機）
    order = [c["case_id"] for c in load_jsonl(ROOT / "data" / "interim" / "t3" / a.gold_split / "cases.jsonl")]
    gsrc = gold_source(a.gold_split)
    v1 = {c["case_id"]: c for c in load_jsonl(gsrc)}
    cases = [v1[i] for i in order]
    res = {}
    for rid in a.runs:
        rows = load_jsonl(runs_root() / rid / "outputs.jsonl")
        sc = rescore(rows, cases, idx, a.first, a.filter, sets)
        want = a.first or len(cases)
        if len(sc) != want and not a.allow_partial:      # 鎖定前審查 B-7：缺案不靜默略過
            raise SystemExit(f"{rid}：前 {want} 案中只有 {len(sc)} 案有輸出；加 --allow-partial 才計算（並如實報告）")
        name = rid + suffix
        res[name] = {"n_scored": len(sc), "first": a.first, "filter": a.filter, **summarize(sc)}
        if a.filter != "none":
            res[name].update(pre_h1=sum(r["pre_n_h1"] for r in sc), pre_h2=sum(r["pre_n_h2"] for r in sc),
                             n_filtered=sum(r["n_filtered"] for r in sc), n_empty=sum(1 for r in sc if not r["pred"]))
        if a.per_case_dir:
            pdir = Path(a.per_case_dir); pdir.mkdir(parents=True, exist_ok=True)
            keep = ("case_id", "pred", "gold", "n_cited", "n_valid", "n_h1", "n_h2", "n_out_of_scope", "n_not_in_gold",
                    "parse_failure", "seconds")
            if a.filter != "none":
                keep = keep + ("pre_n_h1", "pre_n_h2", "n_filtered")
            with (pdir / f"{name}.jsonl").open("w", encoding="utf-8") as f:
                for r in sc:
                    c = v1[r["case_id"]]
                    f.write(json.dumps({**{k: r.get(k) for k in keep}, "source": c.get("source"), "period": c.get("period")},
                                       ensure_ascii=False) + "\n")
        print(json.dumps({"run": name, **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in res[name].items()}},
                         ensure_ascii=False))
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
