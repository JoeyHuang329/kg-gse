"""T1 final 設定（4-4；62 §10；CC-4、CC-26、CC-27）→ configs/final/t1_*.yaml。

數值全部取自 results/t1_val_tune.json（scripts/summarize_t1.py 的輸出；val_tune 選 k、calib 擬合 Platt 與 CRC λ̂），
不手抄。每個檔記錄：模型與超參數（val 訓練設定檔的內容與 SHA256）、checkpoint 路徑與 SHA256、top-k 的 k、Platt (a, b)、
CRC 的 α 與 λ̂、候選 K=50、φ 的定義版本、data-v1 與 kg-v1 的雜湊。
TEST_LOCK.json 存在時拒絕執行（鎖定後 final 不可改；CC-4）。

用法：python scripts/make_final_t1.py
"""
from __future__ import annotations
import hashlib, json, sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
FINAL = ROOT / "configs" / "final"

# final 名稱 → (summarize 的結果鍵, 角色, 方法說明)
PLAN = {
    "t1_b0": ("B0", "primary", "train concept 頻率（以 RRF 前 50 為候選重排；同分以 RRF 名次決勝）"),
    "t1_b1": ("B1", "primary", "BM25 字元二元組"),
    "t1_b2": ("B2", "primary", "Qwen3-Embedding-0.6B 餘弦（text_with_context）"),
    "t1_rrf": ("RRF", "primary", "RRF(k=60)：B1＋共現＋B2"),
    "t1_b5": ("B5", "primary", "學習融合 wᵀφ＋b（無幾何項；CC-26）"),
    "t1_box_phi": ("BOX", "primary", "本方法：盒子＋關係聚合＋L_sub（CC-28 a+b+c）＋φ（CC-26）"),
    "t1_a1_phi": ("A1", "primary", "點向量＋同聚合＋鄰近損失（margin 負例）＋φ"),
    "t1_a15_phi": ("A15", "primary", "盒子、無聚合（CC-28 a+c）＋φ"),
    "t1_box_nophi": ("BOX-r1", "exploratory", "第一輪最佳 BOX（無 φ）：看 φ 的貢獻"),
    "t1_a1_nophi": ("A1-r1", "exploratory", "第一輪最佳 A1（無 φ）"),
    "t1_a15_nophi": ("A15-r1", "exploratory", "第一輪最佳 A15（無 φ）"),
}
BASELINE_SCORE = {"B0": "B0_score", "B1": "B1_score", "B2": "B2_score", "RRF": "rrf"}
PHI_NAMES = ["z_B1", "z_B2", "z_cooc", "rr_B1", "rr_B2", "rr_cooc", "rr_RRF"]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    if (ROOT / "results" / "TEST_LOCK.json").exists():
        raise SystemExit("TEST_LOCK.json 已存在：final 設定不可再改（CC-4）")
    res = json.loads((ROOT / "results" / "t1_val_tune.json").read_text(encoding="utf-8"))["results"]
    common = {
        "task": "T1", "split": "test", "data_version": "v1",
        "data": {"v1_SHA256SUMS_sha256": sha(ROOT / "data/processed/v1/SHA256SUMS"),
                 "kg_v1_manifest_sha256": sha(ROOT / "data/interim/frozen_aux/kg-v1.SHA256SUMS"),
                 "doc_embeddings": {"docs_ctx.npy": sha(ROOT / "data/interim/emb/docs_ctx.npy"),
                                    "nodes_ctx.npy": sha(ROOT / "data/interim/emb/nodes_ctx.npy")}},
        "encoder": {"model": "Qwen/Qwen3-Embedding-0.6B", "fp16": True, "pooling": "last_token", "max_length": 1024},
        "retrieval": {"K": 50, "rrf_k": 60, "cooc_alpha": 5, "config": "configs/retrieval.yaml",
                      "config_sha256": sha(ROOT / "configs/retrieval.yaml")},
        "candidates": "所有方法共用 RRF 前 K=50（62 §4）",
    }
    FINAL.mkdir(parents=True, exist_ok=True)
    written = []
    for name, (key, role, desc) in PLAN.items():
        r = res[key]
        ci = r["crc_info"]
        cfg = {"run_id": f"{name}_test", "method": key, "role": role, "description": desc, **common,
               "topk": {"k": int(r["k"]), "chosen_on": "val_tune example-F1（k ∈ 1..10，同分取小）"},
               "platt": {"a": ci["platt"][0], "b": ci["platt"][1], "fit_on": "calib"},
               "crc": {"alpha": ci["alpha"], "alpha_requested": ci["alpha_requested"], "lambda_hat": ci["lambda"],
                       "threshold_q": 1 - ci["lambda"], "feasible": ci["feasible"], "fit_on": "calib"},
               "val_tune_reference": {"ex_f1_topk": r["topk"]["ex_f1"], "tail_f1_topk": r["topk"]["tail_f1"],
                                      "crc_avg_size": r["crc"]["avg_size"]}}
        if key in BASELINE_SCORE:
            cfg["score"] = {"field": BASELINE_SCORE[key], "tie_break": "− rank_rrf × 1e-9"}
        else:
            tag = r["config"]
            tc = ROOT / "configs" / "t1" / f"{tag}.yaml"
            ck = ROOT / "runs" / f"t1_{tag}_val" / "best.pt"
            tcfg = yaml.safe_load(tc.read_text(encoding="utf-8"))
            cfg.update({"train_config": f"configs/t1/{tag}.yaml", "train_config_sha256": sha(tc),
                        "model": tcfg["model"], "loss": tcfg["loss"], "train": tcfg["train"], "seed": tcfg["seed"],
                        "checkpoint": f"runs/t1_{tag}_val/best.pt", "checkpoint_sha256": sha(ck),
                        "best_epoch": r.get("best_epoch")})
            if tcfg["model"].get("phi") or tcfg["model"]["type"] == "linear":
                cfg["phi"] = {"version": "CC-26 v1", "names": PHI_NAMES, "code": "scripts/retrieve.py: phi_features",
                              "z_scope": "每案候選全集", "rank_reciprocal": "1/(60+名次)"}
            if r.get("phi_weights"):
                cfg["phi_weights_reference"] = r["phi_weights"]
        out = FINAL / f"{name}.yaml"
        out.write_text(f"# T1 final（4-4；{role}）：{desc}。由 scripts/make_final_t1.py 產生，數值取自 results/t1_val_tune.json。\n"
                       + yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
        written.append(out.name)
    print("\n".join(written))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
