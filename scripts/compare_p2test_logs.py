"""W-19：p2test 遺失的那次執行（Colab log）與重跑（log＋meta）的非 gold 摘要逐 run 對照。

只讀 log 中 run_t3 結尾印出的 JSON 摘要行（h1_rate、h2_rate、parse_failure_rate、avg_cited、avg_seconds、n_done），
以及 runs/<run_id>/meta.json 的 metrics（同一組非 gold 欄位）；不讀 outputs、不讀 gold。
avg_seconds 只列不比（受 GPU 負載影響）。舊 log 沒有涵蓋的 run 標「無對照」；不一致照實列出。

用法：python scripts/compare_p2test_logs.py --old <遺失那次的 log> --new <重跑的 log …> \
        --out-md results/p2/w19_log_compare.md --out-json results/p2/w19_log_compare.json
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.stages.common import read_lock, runs_root  # noqa: E402

KEYS = ["n_done", "h1_rate", "h2_rate", "parse_failure_rate", "avg_cited"]
GOLD_WORDS = ("precision", "recall", "f1", "gold_", "not_in_gold", "ex_f1")


def summaries(paths: list[Path]) -> dict[str, dict]:
    """log 中 status＝done 的 JSON 摘要行；同一 run 出現多次取最後一次。含 gold 欄位就報錯（log 不應有）。"""
    out = {}
    for p in paths:
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not (line.startswith("{") and '"run"' in line):
                continue
            d = json.loads(line)
            bad = [k for k in d if any(w in k.lower() for w in GOLD_WORDS)]
            if bad:
                raise SystemExit(f"{p.name} 含 gold 欄位 {bad}；停止")
            if d.get("status") == "done":
                out[d["run"]] = d
    return out


def same(a, b, key) -> bool:
    if a is None or b is None:
        return False
    return round(float(a), 4) == round(float(b), 4) if key != "n_done" else int(a) == int(b)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", nargs="+", type=Path, required=True)
    ap.add_argument("--new", nargs="+", type=Path, required=True)
    ap.add_argument("--out-md", type=Path, required=True)
    ap.add_argument("--out-json", type=Path, required=True)
    a = ap.parse_args()
    old, new = summaries(a.old), summaries(a.new)
    lock = read_lock() or {}
    rids = [v for k, v in lock.get("run_ids", {}).items() if k.startswith("p2_")]
    rows = []
    for rid in rids:
        mf = runs_root() / rid / "meta.json"
        meta = json.loads(mf.read_text(encoding="utf-8")).get("metrics", {}) if mf.exists() else {}
        o, n = old.get(rid), new.get(rid)
        r = {"run_id": rid, "old": o, "new_log": n, "meta": meta or None}
        if o is None and n is None:
            r["verdict"] = "不在 Colab（本機 run）" if meta else "無資料"
        elif o is None:
            r["verdict"] = "無對照"
        else:
            diff = [k for k in KEYS if not same(o.get(k), (n or {}).get(k), k)]
            r["diff_old_vs_new"] = diff
            r["verdict"] = "一致" if not diff else "不一致：" + "、".join(diff)
        if n is not None and meta:
            r["diff_newlog_vs_meta"] = [k for k in KEYS[1:] if not same(n.get(k), meta.get(k), k)]
        rows.append(r)
    a.out_json.parent.mkdir(parents=True, exist_ok=True)
    a.out_json.write_text(json.dumps({"old_logs": [p.name for p in a.old], "new_logs": [p.name for p in a.new],
                                      "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")

    def cell(d, k):
        return "—" if d is None or d.get(k) is None else (f"{d[k]}" if k == "n_done" else f"{float(d[k]):.4f}")
    lines = ["# W-19：p2test 遺失執行 vs 重跑的非 gold 摘要對照", "",
             f"舊（遺失那次）：{', '.join(p.name for p in a.old)}；新（重跑）：{', '.join(p.name for p in a.new)}。"
             "log 檔名的時間是 Colab 的 UTC。", "",
             "每格為「舊／新」；avg_seconds 只列不比。新 log 與重跑 run 的 meta.metrics 另外核對（最後一欄）。", "",
             "| run_id | n_done | h1_rate | h2_rate | parse_failure_rate | avg_cited | avg_seconds | 判定 | 新 log＝meta |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        o, n = r["old"], r["new_log"]
        cs = [f"{cell(o, k)}／{cell(n, k)}" for k in KEYS + ["avg_seconds"]]
        chk = "—" if "diff_newlog_vs_meta" not in r else ("✓" if not r["diff_newlog_vs_meta"] else "✗ " + "、".join(r["diff_newlog_vs_meta"]))
        lines.append(f"| {r['run_id']} | " + " | ".join(cs) + f" | {r['verdict']} | {chk} |")
    lines += ["", f"由 scripts/compare_p2test_logs.py 產生；不要手改。"]
    a.out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
