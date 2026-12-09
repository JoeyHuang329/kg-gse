"""第二階段的 T3 輸入清單（74 §2.3(c)、§2.7）：/lock-final p2 時，兩份清單本身的 SHA256 寫進 TEST_LOCK.json 的 p2 階段。

- data/interim/frozen_aux/t3p2_inputs.SHA256SUMS（aux_manifests；到處驗證，包含 Colab）：p2 test 資料包的內容＝
  data/interim/t3/test_rest_218/*（第二階段新產生）＋ data/interim/t3/test_t3_150/*（第一階段的既有輸入，原樣沿用、不重寫；
  t150 的事後項目用）＋ configs/t3/common_p2.yaml、prompt_system.txt ＋ H1／H2 判定用的版本登錄、法規 JSON、別名表、
  concepts.json、compat_chars.json。
- data/interim/frozen_aux/t3p2_sources.SHA256SUMS（local_manifests；只在本機驗證）：產生上面那些檔的來源與裁定器提示＝
  data/processed/v1_p2/（test_rest_218.jsonl、splits_p2.json）、runs/t1_export_p2 的兩個匯出檔、runs/t1_test 的 RRF 候選、
  v1 的 train、train 候選、legal_nodes、configs/final_p2/judge_prompt.txt（若已存在）。
p2 已鎖定時拒絕重寫。val60 不在清單內（val 不受鎖定）。

用法：python scripts/freeze_t3p2_inputs.py [--force]
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from kggse.frozen_aux import verify_list, write_list_manifest  # noqa: E402
from kggse.stages.common import read_lock  # noqa: E402

FA = ROOT / "data" / "interim" / "frozen_aux"
INPUTS = FA / "t3p2_inputs.SHA256SUMS"
SOURCES = FA / "t3p2_sources.SHA256SUMS"
P1_INPUTS = FA / "t3_inputs.SHA256SUMS"
REST = "test_rest_218"


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT)).replace("\\", "/")


def input_files() -> list[str]:
    t3 = ROOT / "data" / "interim" / "t3" / REST
    files = [rel(p) for p in sorted(t3.glob("*")) if p.is_file() and p.name != "name_scan.md"]
    if len(files) < 7:
        raise SystemExit(f"{rel(t3)} 不完整（先執行 make_t3_inputs.py --split {REST} --stage p2）")
    n, bad = verify_list(P1_INPUTS, ROOT)                     # 第一階段的既有輸入必須原封不動
    if bad or not n:
        raise SystemExit(f"t3_inputs.SHA256SUMS 不一致：{bad[:3]}")
    from kggse.frozen_aux import read_manifest
    p1 = [f for f in read_manifest(P1_INPUTS) if f != "configs/t3/common.yaml"]
    return files + p1 + ["configs/t3/common_p2.yaml"]


def source_files() -> list[str]:
    out = ["data/processed/v1_p2/test_rest_218.jsonl", "data/processed/v1_p2/splits_p2.json",
           "runs/t1_export_p2/g1_candidates_test_rest_218.jsonl", "runs/t1_export_p2/g1_candidates_a1_test_rest_218.jsonl",
           "runs/t1_test/cand/candidates_test.jsonl", "data/processed/v1/train.jsonl",
           "data/interim/cand/candidates_train.jsonl", "data/interim/kg/legal_nodes.jsonl"]
    jp = ROOT / "configs" / "final_p2" / "judge_prompt.txt"
    return out + ([rel(jp)] if jp.exists() else [])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if any(s.get("stage") == "p2" for s in (read_lock() or {}).get("stages", [])):
        raise SystemExit("p2 已鎖定：t3p2_inputs／t3p2_sources 不可再改")
    n1 = write_list_manifest(INPUTS, input_files(), ROOT, force=a.force)
    n2 = write_list_manifest(SOURCES, source_files(), ROOT, force=a.force)
    for m in (INPUTS, SOURCES):
        n, bad = verify_list(m, ROOT)
        if bad:
            raise SystemExit(f"{rel(m)} 驗證失敗：{bad[:3]}")
    print(f"{rel(INPUTS)}：{len(n1)} 個檔；{rel(SOURCES)}：{len(n2)} 個檔（verify_list 全部通過）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
