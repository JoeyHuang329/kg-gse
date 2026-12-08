"""T3 test 的輸入清單（5-3；CC-4）：/lock-final t3 時，兩份清單本身的 SHA256 寫進 TEST_LOCK.json 的 t3 階段。

- data/interim/frozen_aux/t3_inputs.SHA256SUMS（aux_manifests；到處驗證，包含 Colab）：
  Colab 實際讀的檔＝test 資料包的內容。包括：data/interim/t3/test_t3_150/*（案件 X_main 不含 gold、G1 候選＋q、B8 的 RRF 前 10、
  證據卡、few-shot、項款子節點）、configs/t3/prompt_system.txt、configs/t3/common.yaml，以及 H1／H2 判定用的版本登錄、法規 JSON、
  別名表、concepts.json、compat_chars.json。
- data/interim/frozen_aux/t3_sources.SHA256SUMS（local_manifests；只在本機驗證：make_colab_bundle、score_t3、check_progress --deep）：
  產生上面那些檔的來源。包括：runs/t1_test/g1_candidates_test_t3_150.jsonl（T1 test 的 BOX＋φ CRC 集合）、
  runs/t1_test/cand/candidates_test.jsonl（T1 test 的 RRF 候選）、v1 的 test_t3_150／train、train 候選、legal_nodes。
  這些不在 Colab 上，所以 Colab 端的 guard 不驗證它們。
T3 已鎖定時拒絕重寫。

用法：python scripts/freeze_t3_inputs.py [--force]
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.frozen_aux import write_list_manifest  # noqa: E402
from kggse.stages.common import read_lock  # noqa: E402

FA = ROOT / "data" / "interim" / "frozen_aux"
INPUTS = FA / "t3_inputs.SHA256SUMS"
SOURCES = FA / "t3_sources.SHA256SUMS"
SPLIT = "test_t3_150"


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT)).replace("\\", "/")


def input_files() -> list[str]:
    """Colab 讀的檔（＝ test 資料包內容，加上 git 中的提示模板與共用設定）。make_colab_bundle 依這份清單打包。"""
    t3 = ROOT / "data" / "interim" / "t3" / SPLIT
    files = [rel(p) for p in sorted(t3.glob("*")) if p.is_file()]
    if len(files) < 6:
        raise SystemExit(f"{rel(t3)} 不完整（先執行 make_t3_inputs.py --split {SPLIT}）")
    files += ["configs/t3/prompt_system.txt", "configs/t3/common.yaml",
              "data/interim/versions/registry.json", "data/interim/laws/aliases.json",
              "data/interim/alignment/concepts.json", "data/interim/compat_chars.json"]
    files += [rel(p) for p in sorted((ROOT / "data" / "interim" / "laws").glob("*@*.json"))]
    return files


def source_files() -> list[str]:
    return ["runs/t1_test/g1_candidates_test_t3_150.jsonl", "runs/t1_test/cand/candidates_test.jsonl",
            f"data/processed/v1/{SPLIT}.jsonl", "data/processed/v1/train.jsonl",
            "data/interim/cand/candidates_train.jsonl", "data/interim/kg/legal_nodes.jsonl"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if any(s.get("stage") == "t3" for s in (read_lock() or {}).get("stages", [])):
        raise SystemExit("T3 已鎖定：t3_inputs／t3_sources 不可再改")
    n1 = write_list_manifest(INPUTS, input_files(), ROOT, force=a.force)
    n2 = write_list_manifest(SOURCES, source_files(), ROOT, force=a.force)
    print(f"{rel(INPUTS)}：{len(n1)} 個檔；{rel(SOURCES)}：{len(n2)} 個檔")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
