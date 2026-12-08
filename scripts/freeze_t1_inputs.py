"""T1 test 會讀、但不在 data-v1／kg-v1／final 設定雜湊中的輸入 → data/interim/frozen_aux/t1_inputs.SHA256SUMS（4-4 審查第 3 點）。

/lock-final t1 時，這份清單本身的 SHA256 寫進 TEST_LOCK.json 的 aux_manifests；common.guard_split 與 check_progress --deep 都會驗證
（清單的雜湊＋清單中每個檔的雜湊）。TEST_LOCK.json 存在時拒絕重寫。

列入：版本登錄 registry.json、法規 JSON（data/interim/laws/*@*.json，LawIndex 讀的全部）、hier_pairs.jsonl、node_texts.jsonl、
node_ids.json、docs_ctx(_ids)、nodes_ctx.npy、doc_ids.json、train.jsonl 以外的 B0／共現來源（v1 已雜湊）、
本機句向量模型 models/Qwen3-Embedding-0.6B（test 案件句向量用）、configs/geo.yaml、configs/retrieval.yaml。

用法：python scripts/freeze_t1_inputs.py [--force]
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.frozen_aux import write_list_manifest  # noqa: E402

MANIFEST = ROOT / "data" / "interim" / "frozen_aux" / "t1_inputs.SHA256SUMS"


def input_files() -> list[str]:
    rel = lambda p: str(p.relative_to(ROOT)).replace("\\", "/")
    files = ["data/interim/versions/registry.json",
             "data/interim/hier/hier_pairs.jsonl",
             "data/interim/emb/node_texts.jsonl", "data/interim/emb/node_ids.json", "data/interim/emb/nodes_ctx.npy",
             "data/interim/emb/docs_ctx.npy", "data/interim/emb/docs_ctx_ids.json",
             "data/interim/cand/doc_ids.json",
             "configs/geo.yaml", "configs/retrieval.yaml"]
    files += [rel(p) for p in sorted((ROOT / "data" / "interim" / "laws").glob("*@*.json"))]
    model = ROOT / "models" / "Qwen3-Embedding-0.6B"
    files += [rel(p) for p in sorted(model.rglob("*")) if p.is_file() and p.name != "README.md" and ".cache" not in p.parts]
    return files


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if (ROOT / "results" / "TEST_LOCK.json").exists():
        raise SystemExit("TEST_LOCK.json 已存在：t1_inputs 不可再改")
    files = write_list_manifest(MANIFEST, input_files(), ROOT, force=a.force)
    print(f"{MANIFEST.relative_to(ROOT)}：{len(files)} 個檔")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
