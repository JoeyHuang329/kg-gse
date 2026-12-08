"""T3 val 表（5-2；CC-30）：runs/t3_[r2_]*_<split>/ → results/tables/t3_<split>[_round1].md 與 results/t3_<split>[_round1].json。

只讀 run 的 meta.json 與 outputs.jsonl（統計與摘要，不含案情原文；V-14）。
η 依事前規則（62 §5）：引用 F1 最高者，同分取較小的 η。
--round r1：第一輪（模板 v1；run t3_<方法>_val）→ *_round1；--round r2（預設）：CC-30 第二輪（模板 v2；run t3_r2_<方法>_val）。
CC-30 備案（只在 r2）：最佳 η 的 G1「結束選項至少被選中一次」的案件 < 25% → 以 trace 重放 q 門檻停止（最佳候選 q < q_end 就停）。
重放是原路徑的截斷（停止規則只會更早停），所以和實際以 stop_rule=q_threshold 執行的結果相同。

用法：python scripts/summarize_t3.py --split val_tune [--round r1]
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from run_t3 import summarize  # noqa: E402

ETAS = {"r1": [0.5, 1.0, 2.0], "r2": [0.5, 1.0, 2.0, 4.0]}
END = "〔無其他適用條文〕"
FALLBACK_MIN_FRAC = 0.25


def order(rnd: str):
    pre = "t3_" if rnd == "r1" else "t3_r2_"
    rows = [(f"{pre}g1_eta{e:g}", f"G1（η={e:g}）") for e in ETAS[rnd]]
    rows += [(f"{pre}b11", "B11（η=0）"), (f"{pre}b8", "B8（Qwen3-8B 自由生成）"), (f"{pre}b12", "B12（Sonnet 5.5）")]
    if rnd == "r1":
        rows.append(("t3_g1_fine", "G1-fine（選做）"))
    return rows


def replay_q_threshold(rows: list[dict], q_end: float = 0.5) -> list[dict]:
    """G1 的 trace → 以 q 門檻停止重放（CC-30 備案）。每槽的最佳候選就是原路徑該槽的 pick（直到原本停下）；
    q 門檻只會讓它更早停，所以結果是原路徑的前綴。回傳與 run 輸出同欄位的案件列（引用判定重算；候選都在事故日全集內）。"""
    out = []
    for r in rows:
        picks = [sl["pick"] for sl in r.get("trace") or [] if sl["pick"] is not None]
        sid = dict(zip(picks, r["chosen_ids"]))
        keep = []
        for sl in r.get("trace") or []:
            tot = {k: v[0] - v[1] + v[2] for k, v in sl["opts"].items()}
            best = max(tot, key=tot.get)
            if best == END or r["q"][best] < q_end:
                break
            keep.append(best)
        ids = [sid[x] for x in keep]
        gold = set(r["gold"])
        out.append({**r, "chosen_ids": ids, "pred": sorted(set(ids)), "n_cited": len(ids), "n_valid": len(ids),
                    "n_h1": 0, "n_h2": 0, "n_not_in_gold": sum(x not in gold for x in ids), "parse_failure": False})
    return out


def load(run: Path):
    meta = json.loads((run / "meta.json").read_text(encoding="utf-8"))
    rows = [json.loads(l) for l in (run / "outputs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    return meta, rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="val_tune")
    ap.add_argument("--round", default="r2", choices=["r1", "r2"])
    a = ap.parse_args()
    tag = "val" if a.split == "val_tune" else a.split
    suffix = "_round1" if a.round == "r1" else ""
    pre = "t3_" if a.round == "r1" else "t3_r2_"
    out, lines = {}, []
    for prefix, label in order(a.round):
        run = ROOT / "runs" / f"{prefix}_{tag}"
        if not (run / "meta.json").exists():
            out[prefix] = None
            lines.append(f"| {label} | 未執行 | | | | | | | | | |")
            continue
        meta, rows = load(run)
        m = summarize(rows)
        n = len(rows)
        g1like = prefix.replace("t3_r2_", "t3_").startswith(("t3_g1", "t3_b11"))
        early = (sum(bool(r["end_chosen"]) if "end_chosen" in r else len(r.get("chosen_ids") or []) < min(r.get("n_candidates", 0), 8)
                     for r in rows) if g1like else None)
        avg_k = sum(len(r.get("pred") or []) for r in rows) / n if n else 0.0
        n_h1 = sum(r.get("n_h1", 0) for r in rows)
        n_h2 = sum(r.get("n_h2", 0) for r in rows)
        out[prefix] = {"status": meta.get("status"), "git_commit": meta.get("git_commit"), "config_sha256": meta.get("config_sha256"),
                       "n_cases": n, **m, "n_h1": n_h1, "n_h2": n_h2, "avg_pred": avg_k, "early_stops": early}
        lines.append(f"| {label} | {n} | {m['h1_rate']:.3f}（{n_h1}） | {m['h2_rate']:.3f}（{n_h2}） | {m['cite_p']:.3f} | {m['cite_r']:.3f} | "
                     f"**{m['cite_f1']:.3f}** | {m['not_in_gold_rate']:.3f} | {m['parse_failure_rate']:.3f} | {avg_k:.2f}"
                     f"{'' if early is None else f'（早停 {early}/{n}）'} | {m['avg_seconds']:.1f} |")
    etas = {e: out.get(f"{pre}g1_eta{e:g}") for e in ETAS[a.round]}
    done = {e: v["cite_f1"] for e, v in etas.items() if v}
    best = max(done.values()) if done else None
    eta = min(e for e, f in done.items() if abs(f - best) < 1e-12) if done else None
    out["eta_selected"] = eta
    out["eta_rule"] = "62 §5：val_tune 引用 F1 最高者；同分取較小的 η"
    fb_lines = []
    if a.round == "r2" and eta is not None:
        meta, rows = load(ROOT / "runs" / f"{pre}g1_eta{eta:g}_{tag}")
        frac = sum(bool(r.get("end_chosen")) for r in rows) / len(rows)
        trig = frac < FALLBACK_MIN_FRAC
        fb = {"end_chosen_frac": frac, "threshold": FALLBACK_MIN_FRAC, "triggered": trig}
        if trig:
            rp = replay_q_threshold(rows)
            m = summarize(rp)
            fb["replay_q_threshold"] = m
            fb_lines.append(f"- CC-30 備案：η={eta:g} 的 G1 結束選項被選中的案件 {frac:.0%} < 25% → **觸發**，以 trace 重放 q 門檻停止："
                            f"引用 F1 {m['cite_f1']:.3f}、不在 gold 引用率 {m['not_in_gold_rate']:.3f}。")
        else:
            fb_lines.append(f"- CC-30 備案：η={eta:g} 的 G1 結束選項被選中的案件 {frac:.0%} ≥ 25% → 未觸發，維持 stop_rule=end_option。")
        out["fallback"] = fb
    head = [f"# T3 val_tune（20 案；seed 20261127）{'— 第一輪（模板 v1，CC-30 之前）' if a.round == 'r1' else '— CC-30 第二輪（模板 v2）'}", "",
            "| 方法 | 案數 | H1 比率（筆數） | H2 比率（筆數） | 引用 P | 引用 R | 引用 F1 | 不在 gold 引用率 | 解析失敗率 | 平均引用數 | 秒／案 |",
            "|---|---|---|---|---|---|---|---|---|---|---|"]
    foot = ["", f"- η 選擇：{out['eta_rule']} → **η = {eta}**（各 η 的引用 F1：{ {k: round(v, 4) for k, v in done.items()} }）。",
            "- H1／H2 比率＝H1（H2）筆數 ÷ 全部引用筆數（去重後）；括號內是筆數。B12 只跑前 5 案（費用確認用；V-08）。",
            "- 引用 P／R／F1 為條層級 micro；H1＝不存在於任何版本，H2＝存在但不在事故日有效版本（CC-9 施行日覆寫）。",
            "- 早停：G1／B11 選了結束選項（在達到 min(|S|, 8) 之前停下）的案數。"] + fb_lines + [
            ("- 秒／案：Colab L4（Qwen3-8B bf16）；第一輪含大量 OOM 後重試的時間。" if a.round == "r1" else
             "- 秒／案：Colab L4（Qwen3-8B bf16；CC-30 c 之後 log 中 OOM 警告 0 則）。") + " B12 為本機 API。",
            "- 空集合：G1／B11 第一槽就選結束選項的案件，預測為空（計入 P／R／F1；不算解析失敗）。",
            "- val 全部來自職安署 2017 年；不含臺中市與 2019 年以後的案件。"]
    tables = ROOT / "results" / "tables"
    tables.mkdir(parents=True, exist_ok=True)
    (tables / f"t3_{tag}{suffix}.md").write_text("\n".join(head + lines + foot) + "\n", encoding="utf-8")
    (ROOT / "results" / f"t3_{tag}{suffix}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(head + lines + foot))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
