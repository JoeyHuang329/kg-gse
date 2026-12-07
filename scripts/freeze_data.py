"""凍結資料版本（/freeze-data；硬規則 6）：data/interim + make_splits 產物 → data/processed/<v>/，產生 SHA256SUMS。

用法：python scripts/freeze_data.py v1
前提：已依序跑完 build_kg、parse_cases、build_labels、verify_citations、make_splits、make_datacard（凍結前最後一次）。
輸出（data/processed/<v>/，不進 git）：
  legal_nodes.jsonl、legal_edges.jsonl（data/interim/kg）、aliases.json（data/interim/laws）、
  cases_<v>.jsonl（所有切分的案件記錄＝train∪val_tune∪calib∪test，含 split、X_main、四層標籤、concepts）、
  make_splits 已寫的 {train,val_tune,calib,test,test_t3_150,test_t3_60}.jsonl、splits_<v>.json、DATA_CARD.md、
  SHA256SUMS（上述每個檔；格式「<sha256>  <檔名>」）。
已有 SHA256SUMS（已凍結）→ 停止：要改資料就升版本（v2）。
"""
from __future__ import annotations
import hashlib, json, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPLITS = ("train", "val_tune", "calib", "test")


def main(argv: list[str]) -> int:
    if len(argv) != 1 or not argv[0].startswith("v"):
        print("用法：python scripts/freeze_data.py v1")
        return 2
    v = argv[0]
    out = ROOT / "data" / "processed" / v
    if (out / "SHA256SUMS").exists():
        print(f"{out} 已凍結（有 SHA256SUMS）→ 停止；資料變更請升版本")
        return 1
    need = [out / f"{s}.jsonl" for s in SPLITS + ("test_t3_150", "test_t3_60")] + [out / f"splits_{v}.json", out / "DATA_CARD.md"]
    miss = [p.name for p in need if not p.exists()]
    if miss:
        print("缺少：", miss, "（先跑 make_splits.py、make_datacard.py）")
        return 1
    for src, name in ((ROOT / "data/interim/kg/legal_nodes.jsonl", "legal_nodes.jsonl"),
                      (ROOT / "data/interim/kg/legal_edges.jsonl", "legal_edges.jsonl"),
                      (ROOT / "data/interim/laws/aliases.json", "aliases.json")):
        shutil.copyfile(src, out / name)
    sp = json.loads((out / f"splits_{v}.json").read_text(encoding="utf-8"))["splits"]
    with (out / f"cases_{v}.jsonl").open("w", encoding="utf-8") as f:
        n = 0
        for s in SPLITS:
            recs = [json.loads(l) for l in (out / f"{s}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
            assert [r["case_id"] for r in recs] == sp[s], f"{s}.jsonl 與 splits_{v}.json 不一致"
            for r in recs:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                n += 1
    files = sorted(p for p in out.iterdir() if p.is_file() and p.name != "SHA256SUMS")
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}" for p in files]
    (out / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"凍結 {v}：{len(files)} 個檔、cases_{v} {n} 案 → {out / 'SHA256SUMS'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
