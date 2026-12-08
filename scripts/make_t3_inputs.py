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
test 開頭的 split：TEST_LOCK.json 必須已含 t3 階段（/lock-final t3 之後；CC-4）。

用法：python scripts/make_t3_inputs.py --split val_tune
"""
from __future__ import annotations
import argparse, hashlib, json, random, sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.stages.common import is_test_split, read_lock  # noqa: E402
from kggse.t1 import platt_q  # noqa: E402
from kggse.t3 import build_cards, load_jsonl  # noqa: E402

V1 = ROOT / "data" / "processed" / "v1"
CAND = ROOT / "data" / "interim" / "cand"
OUT = ROOT / "data" / "interim" / "t3"
COMMON = ROOT / "configs" / "t3" / "common.yaml"
SEED = 20261127


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    a = ap.parse_args()
    common = yaml.safe_load(COMMON.read_text(encoding="utf-8"))
    if is_test_split(a.split):
        lock = read_lock() or {}
        if not any(s.get("stage") == "t3" for s in lock.get("stages", [])):
            raise SystemExit("拒絕 test：T3 尚未鎖定（先 /lock-final t3；CC-4）")
    out = OUT / a.split
    out.mkdir(parents=True, exist_ok=True)

    # 案件
    if a.split == "val_tune":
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
    keep = ("case_id", "event_date", "source", "period", "accident_type", "X_main", "gold_specific", "gold_specific_consistent")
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
    else:
        g1 = load_jsonl(ROOT / "runs" / "t1_test" / "g1_candidates_test_t3_150.jsonl")
        rrf = {r["case_id"]: r["ranked"][:10] for r in load_jsonl(ROOT / "runs" / "t1_test" / "cand" / "candidates_test.jsonl")}
    g1_ids = {r["case_id"] for r in g1}
    missing = [c["case_id"] for c in cases if c["case_id"] not in g1_ids]
    if missing:
        raise SystemExit(f"{len(missing)} 案沒有 G1 候選：{missing[:3]}")
    (out / "cand_g1.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in g1 if r["case_id"] in
                                               {c["case_id"] for c in cases}), encoding="utf-8")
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
        fews.append({"case_id": cid, "X_main": c["X_main"], "card_ids": cards, "answer_ids": gold})
    (out / "fewshot.jsonl").write_text("".join(json.dumps(f, ensure_ascii=False) + "\n" for f in fews), encoding="utf-8")

    # 證據卡
    need = {x["id"] for r in g1 if r["case_id"] in {c["case_id"] for c in cases} for x in r["candidates"]}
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
    COMMON.write_text(head + "\n# ---- 由 make_t3_inputs.py 寫入（固定，不要手改） ----\n" +
                      yaml.safe_dump(tail, allow_unicode=True, sort_keys=False), encoding="utf-8")
    sizes = [len(r["candidates"]) for r in g1 if r["case_id"] in {c["case_id"] for c in cases}]
    print(json.dumps({"split": a.split, "n_cases": len(cases), "g1_avg": round(sum(sizes) / len(sizes), 2),
                      "g1_max": max(sizes), "n_cards": len(cards), "fewshot_ids": common["fewshot_ids"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
