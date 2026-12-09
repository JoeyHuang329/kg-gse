"""第二階段切分（74 §2.3(a)；W-02）。不改 v1；只產生新檔。

- test_rest_218＝v1 test 的 case_id − test_t3_150 的 case_id；依 case_id 排序後以 seed 20261127 洗牌，洗牌後的順序即固定執行順序。
  寫入 data/processed/v1_p2/test_rest_218.jsonl（v1 test 的原列，依執行順序；含 gold，只在本機）與 splits_p2.json，
  並寫 data/processed/v1_p2/p2.SHA256SUMS（不叫 SHA256SUMS：v1_p2 不是凍結的資料版本，
  tests/test_leakage 只把 v*/SHA256SUMS 當作凍結版本檢查）。
- val60：configs/t3/common.yaml 的 val_cases_ids（第一輪的 20 案，順序不變）放最前，其餘 105 案依 case_id 排序後以同一 seed
  洗牌取 40 案接在後面。寫入 configs/t3/common_p2.yaml（common.yaml 的內容＋val60_ids；common.yaml 本身不改）。
只讀案件 ID 與 v1 的列，不跑任何模型。重跑時結果必須與既有檔案相同（不同就停止）。

用法：python scripts/make_splits_p2.py
"""
from __future__ import annotations
import hashlib, json, random, sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.t3 import load_jsonl  # noqa: E402

V1 = ROOT / "data" / "processed" / "v1"
OUT = ROOT / "data" / "processed" / "v1_p2"
COMMON = ROOT / "configs" / "t3" / "common.yaml"
COMMON_P2 = ROOT / "configs" / "t3" / "common_p2.yaml"
SEED = 20261127
N_VAL60 = 60


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rest_order(test_ids: list[str], t150_ids: list[str], seed: int = SEED) -> list[str]:
    rest = sorted(set(test_ids) - set(t150_ids))
    random.Random(seed).shuffle(rest)
    return rest


def val60_order(val_ids: list[str], first20: list[str], n: int = N_VAL60, seed: int = SEED) -> list[str]:
    if len(set(first20)) != len(first20) or not set(first20) <= set(val_ids):
        raise SystemExit("val_cases_ids 不是 val_tune 的子集或有重複")
    rest = sorted(set(val_ids) - set(first20))
    random.Random(seed).shuffle(rest)
    return list(first20) + rest[: n - len(first20)]


def write_if_same(p: Path, text: str) -> None:
    if p.exists() and p.read_text(encoding="utf-8") != text:
        raise SystemExit(f"{p.relative_to(ROOT)} 已存在且內容不同（切分是固定的，不可改寫）")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def main() -> int:
    test = load_jsonl(V1 / "test.jsonl")
    t150 = load_jsonl(V1 / "test_t3_150.jsonl")
    order = rest_order([c["case_id"] for c in test], [c["case_id"] for c in t150])
    if len(order) != len(test) - len(t150) or set(order) & {c["case_id"] for c in t150}:
        raise SystemExit("test_rest 的案數或交集不對")
    by = {c["case_id"]: c for c in test}
    name = f"test_rest_{len(order)}"
    if name != "test_rest_218":
        raise SystemExit(f"案數 {len(order)} ≠ 218（74 §2.3 驗收）")
    write_if_same(OUT / f"{name}.jsonl", "".join(json.dumps(by[i], ensure_ascii=False) + "\n" for i in order))

    common = yaml.safe_load(COMMON.read_text(encoding="utf-8"))
    val = load_jsonl(V1 / "val_tune.jsonl")
    v60 = val60_order([c["case_id"] for c in val], common["val_cases_ids"])
    splits = {"what": "第二階段切分（74 §2.3(a)；W-02）。v1 不改。", "seed": SEED,
              "sources": {"v1_test.jsonl": sha(V1 / "test.jsonl"), "v1_test_t3_150.jsonl": sha(V1 / "test_t3_150.jsonl"),
                          "v1_val_tune.jsonl": sha(V1 / "val_tune.jsonl"), "configs/t3/common.yaml": sha(COMMON)},
              "test_rest_218": {"n": len(order), "rule": "v1 test − test_t3_150；case_id 排序後以 seed 洗牌；洗牌順序＝執行順序",
                                "case_ids": order},
              "val60": {"n": len(v60), "rule": "common.yaml 的 val_cases_ids（20，順序不變）＋其餘 105 案排序後以 seed 洗牌取 40",
                        "case_ids": v60}}
    write_if_same(OUT / "splits_p2.json", json.dumps(splits, ensure_ascii=False, indent=1) + "\n")
    sums = "".join(f"{sha(OUT / f)}  data/processed/v1_p2/{f}\n" for f in (f"{name}.jsonl", "splits_p2.json"))
    write_if_same(OUT / "p2.SHA256SUMS", sums)

    head = COMMON.read_text(encoding="utf-8").rstrip()
    txt = ("# 第二階段（P14；74 §2.3）：configs/t3/common.yaml 的內容＋val60_ids（由 scripts/make_splits_p2.py 產生，不要手改）。\n"
           "# 提示模板 v2、few-shot、解碼設定與第一階段相同；G1v2 的 q_end／min_k／max_k 寫在各方法設定檔。\n"
           + head + "\n# ---- 由 make_splits_p2.py 寫入（固定，不要手改） ----\n"
           + yaml.safe_dump({"val60_ids": v60}, allow_unicode=True, sort_keys=False))
    write_if_same(COMMON_P2, txt)
    print(json.dumps({"test_rest_218": len(order), "first5": order[:5], "val60": len(v60), "val60_first20_same": v60[:20] ==
                      common["val_cases_ids"], "sha256": {l.split()[1]: l.split()[0][:12] for l in sums.splitlines()}},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
