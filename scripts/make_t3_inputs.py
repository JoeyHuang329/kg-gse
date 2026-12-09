"""T3 輸入（5-1）：案件、G1／B8 候選、證據卡、few-shot → data/interim/t3/<split>/（run_t3 與 Colab 資料包只讀這裡）。

- val_tune：依固定順序的 20 案（sorted case_id 以 seed 20261127 抽樣，抽出的順序即執行順序），寫進 configs/t3/common.yaml。
- G1／B11 候選＝本方法（configs/final/t1_box_phi.yaml）的 CRC 集合，附 q：
    val_tune：runs/<訓練 run>/scores_val_tune.jsonl 的分數＋final 設定的 Platt 與 λ̂（與 test 管線相同的算法；檢查 checkpoint 雜湊）；
    test：runs/t1_test/g1_candidates_test_t3_150.jsonl（T1 test 已鎖定並完成）。
- B8／B12 候選＝RRF 前 10（val_tune：data/interim/cand/candidates_val_tune.jsonl；test：runs/t1_test/cand/candidates_test.jsonl）。
- few-shot：2 個 train 案件（固定 ID，寫在 configs/t3/common.yaml；第一次執行時依規則選出）：
    gold 1–2 條且都在該案 RRF 前 10、X_main 250–700 字、兩案災害類型不同；依 seed 洗牌後取前兩個。
    證據卡＝gold＋RRF 前幾名非 gold，共 4 張（順序依 RRF 名次）。
- 證據卡（cards.json）：所有用到的條文（t3.build_cards）。
test 開頭的 split（5-3）：在 /lock-final t3 **之前**產生，因為 TEST_LOCK 的 t3 輸入清單（t3_inputs.SHA256SUMS）就是這個資料夾。
  條件：TEST_LOCK 已含 t1 階段且 t1_test 已完成（G1 候選來自它）；T3 已鎖定 → 拒絕（輸入已凍結，不可重寫）。
  name_decisions.csv 中確認的姓名在這一層遮蔽成 ○○○（鎖定前審查 B-1；v1 不改）。
  test 的 cases.jsonl **不含 gold**（gold 不離開本機；指標由 scripts/score_t3.py 在本機計算）；不改寫 configs/t3/common.yaml。

第二階段（74 §2.3(c)；P14）：
- `--split test_rest_218 --stage p2`：只要 p2 未鎖定就允許（T1 已鎖定、t1_export_p2 已完成且為 export_only）。輸出到
  data/interim/t3/test_rest_218/：cases（v1_p2 的執行順序；不含 gold；確認的姓名遮蔽）、cand_g1.jsonl（BOX＋φ CRC＋q，
  runs/t1_export_p2）、cand_g1_a1.jsonl（A1＋φ，G1v2-A1q 選做）、cand_b8.jsonl（runs/t1_test 的 RRF 前 10）、證據卡、few-shot、子節點。
  **不得改寫 test_t3_150 的既有輸入**（p2 只接受 test_rest_218）；清單由 scripts/freeze_t3p2_inputs.py 寫 t3p2_inputs.SHA256SUMS。
- `--split val_tune --subset val60`：configs/t3/common_p2.yaml 的 val60_ids（順序即執行順序）→ data/interim/t3/val60/；
  G1 候選與 val_tune 路徑同一算法；另附 cand_g1_a1.jsonl（A1＋φ 的 val 分數）。不改寫 common.yaml。

用法：python scripts/make_t3_inputs.py --split val_tune
      python scripts/make_t3_inputs.py --split test_rest_218 --stage p2
      python scripts/make_t3_inputs.py --split val_tune --subset val60
"""
from __future__ import annotations
import argparse, hashlib, json, random, sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.stages.common import is_test_split, read_lock  # noqa: E402
from kggse.t1 import platt_q  # noqa: E402
from kggse import cases as C  # noqa: E402
from kggse.t3 import build_cards, load_jsonl  # noqa: E402

V1 = ROOT / "data" / "processed" / "v1"
CAND = ROOT / "data" / "interim" / "cand"
OUT = ROOT / "data" / "interim" / "t3"
COMMON = ROOT / "configs" / "t3" / "common.yaml"
COMMON_P2 = ROOT / "configs" / "t3" / "common_p2.yaml"
V1_P2 = ROOT / "data" / "processed" / "v1_p2"
EXPORT_P2 = ROOT / "runs" / "t1_export_p2"
SEED = 20261127


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def confirmed_names() -> set[str]:
    """name_decisions.csv 與 name_decisions_t3.csv（CC-34）中 decision＝y 的姓名（檔頭有 BOM）。"""
    import csv
    ys = set()
    for name in ("name_decisions.csv", "name_decisions_t3.csv"):     # 後者：CC-34 只在 T3 輸入層遮蔽的姓名（v1 不改）
        f = ROOT / "data" / "interim" / "cases" / name
        if f.exists():
            with f.open(encoding="utf-8-sig") as fh:
                ys |= {r["name"].strip() for r in csv.DictReader(fh) if (r.get("decision") or "").strip().lower() == "y"}
    if not ys:
        raise SystemExit("name_decisions.csv 沒有讀到任何確認的姓名")
    return ys


def pick_fewshot(seed: int) -> list[str]:
    train = load_jsonl(V1 / "train.jsonl")
    top = {r["case_id"]: r["ranked"][:10] for r in load_jsonl(CAND / "candidates_train.jsonl")}
    ok = [c for c in train if 1 <= len(c["gold_specific"]) <= 2 and set(c["gold_specific"]) <= set(top[c["case_id"]])
          and 250 <= len(c["X_main"]) <= 700]
    ok.sort(key=lambda c: c["case_id"])
    random.Random(seed).shuffle(ok)
    out, types = [], set()
    for c in ok:
        if c.get("accident_code") in types:
            continue
        out.append(c["case_id"]); types.add(c.get("accident_code"))
        if len(out) == 2:
            break
    return out


def check_p2_test(split: str) -> None:
    """第二階段 test 輸入的條件（74 §2.3(c)；§0.3 #6）：T1 已鎖定；p2 尚未鎖定；只接受 test_rest_218；t1_export_p2 已完成。"""
    lock = read_lock() or {}
    stages = {s.get("stage") for s in lock.get("stages", [])}
    if "t1" not in stages:
        raise SystemExit("拒絕：T1 尚未鎖定")
    if "p2" in stages:
        raise SystemExit("拒絕：p2 已鎖定，第二階段的 test 輸入已凍結（t3p2_inputs.SHA256SUMS），不可重寫")
    if split != "test_rest_218":
        raise SystemExit(f"拒絕：--stage p2 只產生 test_rest_218（{split} 的既有輸入直接沿用，不重寫）")
    m = EXPORT_P2 / "meta.json"
    meta = json.loads(m.read_text(encoding="utf-8")) if m.exists() else {}
    if meta.get("status") != "done" or meta.get("purpose") != "export_only":
        raise SystemExit("拒絕：runs/t1_export_p2 尚未完成（先 scripts/export_g1_candidates_p2.py）")


def val_candidates(final_name: str, cases: list[dict]) -> list[dict]:
    """val_tune 的 CRC 集合＋q（與 val_tune 路徑同一算法）：final 設定的 checkpoint 所在 run 的 scores_val_tune＋Platt＋λ̂。"""
    fin = yaml.safe_load((ROOT / "configs" / "final" / f"{final_name}.yaml").read_text(encoding="utf-8"))
    if sha(ROOT / fin["checkpoint"]) != fin["checkpoint_sha256"]:
        raise SystemExit(f"{final_name} 的 checkpoint 雜湊與 final 設定不符")
    sc = {r["case_id"]: r["scores"] for r in load_jsonl(ROOT / Path(fin["checkpoint"]).parent / "scores_val_tune.jsonl")}
    thr = 1 - fin["crc"]["lambda_hat"]
    rows = []
    for c in cases:
        q = platt_q(sc[c["case_id"]], fin["platt"]["a"], fin["platt"]["b"])
        s = sorted((x for x, v in q.items() if v >= thr), key=lambda x: -q[x])
        rows.append({"case_id": c["case_id"], "event_date": c["event_date"], "candidates": [{"id": x, "q": round(q[x], 6)} for x in s]})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    ap.add_argument("--stage", default=None, choices=["p2"], help="第二階段（74 §2.3(c)）")
    ap.add_argument("--subset", default=None, choices=["val60"], help="val_tune 的子集（74 §2.3(a)）")
    a = ap.parse_args()
    common = yaml.safe_load(COMMON.read_text(encoding="utf-8"))
    test = is_test_split(a.split)
    p2 = a.stage == "p2"
    if a.subset and a.split != "val_tune":
        raise SystemExit("--subset val60 只用於 --split val_tune")
    if test and p2:
        check_p2_test(a.split)
    elif test:
        lock = read_lock() or {}
        stages = {s.get("stage") for s in lock.get("stages", [])}
        if "t1" not in stages:
            raise SystemExit("拒絕 test：T1 尚未鎖定（G1 候選來自 T1 test；CC-4）")
        if "t3" in stages:
            raise SystemExit("拒絕：T3 已鎖定，test 的 T3 輸入已凍結（t3_inputs.SHA256SUMS），不可重寫")
        t1m = ROOT / "runs" / "t1_test" / "meta.json"
        if not t1m.exists() or json.loads(t1m.read_text(encoding="utf-8")).get("status") != "done":
            raise SystemExit("拒絕 test：runs/t1_test 尚未完成")
    out = OUT / (a.subset or a.split)
    out.mkdir(parents=True, exist_ok=True)

    # 案件
    if a.subset == "val60":
        ids60 = yaml.safe_load(COMMON_P2.read_text(encoding="utf-8"))["val60_ids"]
        pool = {c["case_id"]: c for c in load_jsonl(V1 / "val_tune.jsonl")}
        cases = [pool[i] for i in ids60]
    elif test and p2:
        cases = load_jsonl(V1_P2 / f"{a.split}.jsonl")
        order = json.loads((V1_P2 / "splits_p2.json").read_text(encoding="utf-8"))[a.split]["case_ids"]
        if [c["case_id"] for c in cases] != order:
            raise SystemExit(f"{a.split}.jsonl 的順序與 splits_p2.json 不同")
    elif a.split == "val_tune":
        ids = sorted(c["case_id"] for c in load_jsonl(V1 / "val_tune.jsonl"))
        n = int(common["val_cases"]["n"])
        sel = random.Random(int(common["val_cases"]["seed"])).sample(ids, n)
        if common.get("val_cases_ids") and common["val_cases_ids"] != sel:
            raise SystemExit("configs/t3/common.yaml 的 val_cases_ids 與抽樣結果不同")
        common["val_cases_ids"] = sel
        pool = {c["case_id"]: c for c in load_jsonl(V1 / "val_tune.jsonl")}
        cases = [pool[i] for i in sel]
    else:
        cases = load_jsonl(V1 / f"{a.split}.jsonl")
    yes = confirmed_names()
    if test:                                    # 鎖定前審查 B-1：name_decisions 中確認的姓名在 T3 輸入層遮蔽（v1 不改、不升版本）
        cases = [{**c, "X_main": C.mask_known_names(c["X_main"], [n for n in yes if n in c["X_main"]])} for c in cases]
    keep = ("case_id", "event_date", "source", "period", "accident_type", "X_main", "gold_specific", "gold_specific_consistent")
    if test:
        keep = tuple(k for k in keep if not k.startswith("gold"))          # gold 不進 test 輸入（不離開本機）
    (out / "cases.jsonl").write_text("".join(json.dumps({k: c.get(k) for k in keep}, ensure_ascii=False) + "\n" for c in cases),
                                     encoding="utf-8")

    # G1 候選（本方法的 CRC 集合，附 q）
    fin = yaml.safe_load((ROOT / "configs" / "final" / "t1_box_phi.yaml").read_text(encoding="utf-8"))
    if a.split == "val_tune":
        if sha(ROOT / fin["checkpoint"]) != fin["checkpoint_sha256"]:
            raise SystemExit("t1_box_phi 的 checkpoint 雜湊與 final 設定不符")
        run = Path(fin["checkpoint"]).parent
        sc = {r["case_id"]: r["scores"] for r in load_jsonl(ROOT / run / "scores_val_tune.jsonl")}
        thr = 1 - fin["crc"]["lambda_hat"]
        g1 = []
        for c in cases:
            q = platt_q(sc[c["case_id"]], fin["platt"]["a"], fin["platt"]["b"])
            s = sorted((x for x, v in q.items() if v >= thr), key=lambda x: -q[x])
            g1.append({"case_id": c["case_id"], "event_date": c["event_date"], "candidates": [{"id": x, "q": round(q[x], 6)} for x in s]})
        rrf = {r["case_id"]: r["ranked"][:10] for r in load_jsonl(CAND / "candidates_val_tune.jsonl")}
        g1_a1 = val_candidates("t1_a1_phi", cases) if a.subset else None
    elif test and p2:
        g1 = load_jsonl(EXPORT_P2 / f"g1_candidates_{a.split}.jsonl")
        g1_a1 = load_jsonl(EXPORT_P2 / f"g1_candidates_a1_{a.split}.jsonl")
        rrf = {r["case_id"]: r["ranked"][:10] for r in load_jsonl(ROOT / "runs" / "t1_test" / "cand" / "candidates_test.jsonl")}
    else:
        g1 = load_jsonl(ROOT / "runs" / "t1_test" / "g1_candidates_test_t3_150.jsonl")
        rrf = {r["case_id"]: r["ranked"][:10] for r in load_jsonl(ROOT / "runs" / "t1_test" / "cand" / "candidates_test.jsonl")}
        g1_a1 = None
    g1_ids = {r["case_id"] for r in g1}
    missing = [c["case_id"] for c in cases if c["case_id"] not in g1_ids]
    if missing:
        raise SystemExit(f"{len(missing)} 案沒有 G1 候選：{missing[:3]}")
    (out / "cand_g1.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in g1 if r["case_id"] in
                                               {c["case_id"] for c in cases}), encoding="utf-8")
    if g1_a1 is not None:
        keep_ids = {c["case_id"] for c in cases}
        (out / "cand_g1_a1.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in g1_a1
                                                      if r["case_id"] in keep_ids), encoding="utf-8")
    (out / "cand_b8.jsonl").write_text("".join(json.dumps({"case_id": c["case_id"], "candidates": rrf[c["case_id"]]},
                                                          ensure_ascii=False) + "\n" for c in cases), encoding="utf-8")

    # few-shot（固定 ID）
    if not common.get("fewshot_ids"):
        common["fewshot_ids"] = pick_fewshot(SEED)
    tr = {c["case_id"]: c for c in load_jsonl(V1 / "train.jsonl")}
    trtop = {r["case_id"]: r["ranked"] for r in load_jsonl(CAND / "candidates_train.jsonl")}
    fews = []
    for cid in common["fewshot_ids"]:
        c = tr[cid]
        gold = sorted(c["gold_specific"], key=lambda x: trtop[cid].index(x))
        distract = [y for y in trtop[cid] if y not in gold][:4 - len(gold)]
        cards = [x for x in trtop[cid] if x in set(gold) | set(distract)]
        xm = C.mask_known_names(c["X_main"], [n for n in yes if n in c["X_main"]]) if test else c["X_main"]
        fews.append({"case_id": cid, "X_main": xm, "card_ids": cards, "answer_ids": gold})
    (out / "fewshot.jsonl").write_text("".join(json.dumps(f, ensure_ascii=False) + "\n" for f in fews), encoding="utf-8")

    # 證據卡
    need = {x["id"] for r in g1 + (g1_a1 or []) if r["case_id"] in {c["case_id"] for c in cases} for x in r["candidates"]}
    need |= {x for c in cases for x in rrf[c["case_id"]]} | {x for f in fews for x in f["card_ids"]}
    nodes = load_jsonl(ROOT / "data" / "interim" / "kg" / "legal_nodes.jsonl")
    cards = build_cards(nodes, need, int(common["prompt"]["table_chars"]))
    (out / "cards.json").write_text(json.dumps(cards, ensure_ascii=False, indent=0), encoding="utf-8")
    # 項款子節點（G1-fine 選做用）：多項 → 各項；只有一項且有款 → 各款；其餘 → 不進第 2 階段
    import re as _re
    kid = {}
    for n in nodes:
        m = _re.match(r"^(.+?/a\d+(?:-\d+)?)/(p\d+)(?:/(s\d+))?$", n["node_id"])
        if m and m.group(1) in need:
            kid.setdefault(m.group(1), []).append((n["node_id"], m.group(2), m.group(3)))
    children = {}
    for aid, ks in kid.items():
        ps = sorted({p for _, p, s_ in ks if s_ is None}, key=lambda x: int(x[1:]))
        if len(ps) >= 2:
            children[aid] = [[f"{aid}/{p_}", f"第{p_[1:]}項"] for p_ in ps]
        else:
            ss = sorted([(i, s_) for i, _, s_ in ks if s_], key=lambda x: int(x[1][1:]))
            if len(ss) >= 2:
                children[aid] = [[i, f"第{s_[1:]}款"] for i, s_ in ss]
    (out / "children.json").write_text(json.dumps(children, ensure_ascii=False, indent=0), encoding="utf-8")

    head = COMMON.read_text(encoding="utf-8").split("\n# ---- 由 make_t3_inputs.py 寫入")[0].rstrip()
    tail = {"val_cases_ids": common.get("val_cases_ids"), "fewshot_ids": common["fewshot_ids"]}
    if not test and not a.subset:
        COMMON.write_text(head + "\n# ---- 由 make_t3_inputs.py 寫入（固定，不要手改） ----\n" +
                          yaml.safe_dump(tail, allow_unicode=True, sort_keys=False), encoding="utf-8")
    sizes = [len(r["candidates"]) for r in g1 if r["case_id"] in {c["case_id"] for c in cases}]
    print(json.dumps({"split": a.split, "n_cases": len(cases), "g1_avg": round(sum(sizes) / len(sizes), 2),
                      "g1_max": max(sizes), "n_cards": len(cards), "fewshot_ids": common["fewshot_ids"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
