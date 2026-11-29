"""專案狀態摘要（給 /status、/phase、/budget 與人看）。只讀檔，不修改任何東西。"""
from __future__ import annotations
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def ledger():
    f = ROOT / "runs" / "_ledger" / "llm_ledger.jsonl"
    rs = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()] if f.exists() else []
    return rs


def main() -> None:
    args = set(sys.argv[1:])
    prog = (ROOT / "PROGRESS.md").read_text(encoding="utf-8") if (ROOT / "PROGRESS.md").exists() else ""
    m = re.search(r"^- 階段：(.*)$", prog, re.M)
    stage = m.group(1).strip() if m else "?"
    versions = sorted(p.name for p in (ROOT / "data" / "processed").glob("v*") if p.is_dir()) if (ROOT / "data" / "processed").exists() else []
    raw_l = len(list((ROOT / "data" / "raw" / "laws").rglob("*.pdf")))
    raw_d = len(list((ROOT / "data" / "raw" / "os_docs").rglob("*.pdf")))
    runs = sorted(p.name for p in (ROOT / "runs").iterdir() if p.is_dir() and not p.name.startswith("_")) if (ROOT / "runs").exists() else []
    rs = ledger()
    paid = sum(r.get("usd", 0) for r in rs if not r.get("cached"))
    lock = (ROOT / "results" / "TEST_LOCK.json").exists()
    print(f"階段：{stage}｜資料版本：{', '.join(versions) or '無'}｜raw PDF：法規 {raw_l}、案例 {raw_d}｜runs：{len(runs)}｜"
          f"API：US${paid:.2f}（{len(rs)} 筆）｜TEST_LOCK：{'是' if lock else '否'}")
    if "--brief" in args:
        return
    if "--budget" in args:
        agg = {}
        for r in rs:
            k = (r.get("provider"), r.get("task"))
            a = agg.setdefault(k, {"calls": 0, "cached": 0, "in": 0, "out": 0, "usd": 0.0})
            a["calls"] += 1; a["cached"] += int(bool(r.get("cached")))
            a["in"] += r.get("in_tok", 0); a["out"] += r.get("out_tok", 0)
            a["usd"] += 0 if r.get("cached") else r.get("usd", 0)
        print("provider | task | calls | cached | in_tok | out_tok | usd")
        for (p, t), a in sorted(agg.items(), key=lambda x: str(x[0])):
            print(f"{p} | {t} | {a['calls']} | {a['cached']} | {a['in']} | {a['out']} | {a['usd']:.4f}")
        return
    for title in ("下一步（下一個工作階段第一件事）", "待使用者確認"):
        mm = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", prog, re.M | re.S)
        if mm:
            print(f"\n## {title}\n" + "\n".join(l for l in mm.group(1).strip().splitlines()[:10]))
    if runs:
        print("\n最近的 runs：" + ", ".join(runs[-8:]))


if __name__ == "__main__":
    main()
