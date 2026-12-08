"""召回表（4-2b）：data/interim/cand/recall_<split>{,_plain}.json → results/tables/t1_recall_<split>.md（只有統計，V-14）。

用法：python scripts/make_recall_table.py [--split val_tune]
"""
from __future__ import annotations
import argparse, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAND = ROOT / "data" / "interim" / "cand"
KS = ("R@20", "R@30", "R@50", "R@100")
METHODS = ("B0", "B1", "B2", "cooc", "RRF")


def table(rows: dict, title: str) -> list[str]:
    out = [f"**{title}**", "", "| 方法 | " + " | ".join(KS) + " | 案數 |", "|---|" + "---|" * (len(KS) + 1)]
    for m in METHODS:
        if m in rows:
            v = rows[m]
            out.append(f"| {m} | " + " | ".join("—" if v[k] is None else f"{v[k]:.3f}" for k in KS) + f" | {v['n_cases']} |")
    return out + [""]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="val_tune")
    a = ap.parse_args()
    r = json.loads((CAND / f"recall_{a.split}.json").read_text(encoding="utf-8"))
    ti = r["tail_info"]
    md = [f"# T1 召回（{a.split}，n={r['n_cases']}；RRF＝{'＋'.join(r['fused'])}，k={r['rrf_k']}）", ""]
    for st, name in (("all", "全部"), ("head", "頭部"), ("tail", "尾部")):
        for den, dn in (("all_gold", "全部 gold"), ("in_universe", "全集內 gold")):
            md += table(r["recall"][st][den], f"{name}｜分母：{dn}")
    pp = CAND / f"recall_{a.split}_plain.json"
    if pp.exists():
        p = json.loads(pp.read_text(encoding="utf-8"))
        md += table({"B2": p["recall"]["all"]["all_gold"]["B2"], "RRF": p["recall"]["all"]["all_gold"]["RRF"]},
                    "B2-plain 消融（文件端＝法規名＋條文；V-11）｜全部｜全部 gold")
    md += ["註：",
           f"- 來源與時期：{r['sources']}、{r['periods']}。val 全部來自職安署 2017 年案件，沒有臺中市、也沒有 ge2019 案件；"
           "近年（ge2019）與臺中市的召回只能在 test 估計。",
           f"- 尾部：train concept 頻率後 50%（同頻率不切開），{ti['n_tail']}/{ti['n_labels']} 個 gold 條文（{ti['frac']:.1%}），"
           f"切點頻率 {ti['cutoff_freq']}，其中 {ti['n_zero']} 個 train 未出現。該層沒有 gold 的案件不計。",
           "- 兩種分母相同：train／val_tune／calib 的候選全集天花板為 100%。",
           "- B0 只作 baseline，不進 RRF。"]
    out = ROOT / "results" / "tables" / f"t1_recall_{a.split}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
