"""圖 3（75 §3.4）：第二階段錯誤分解（test_rest_218；G1、G1v2、B11v2、B8C；每一條 gold 條次）。

分段（互斥；與 p2_posthoc.error_decomp 相同定義）：命中；① 不在 RRF 前 50；② 在前 50 但不在本方法 CRC 集合；③ 在 CRC 集合但沒被選。
B8C 的證據卡是 CRC 集合依 q 前 15 張，另列 ③ 中「不在其 15 張證據卡」的筆數。
來源：data/interim/p2/per_case/<run_id>.jsonl（score_t3 逐案）、runs/t1_test/cand/candidates_test.jsonl（RRF 排序）、
data/interim/t3/test_rest_218/cand_g1.jsonl（CRC 集合；鎖定的 T3 輸入）、runs/t3p2_b8c_rest_p2test（card_ids）。
輸出：results/p2/error_decomp_p2.md／.json（表格版）、results/figures/fig3_error_decomp.svg（標準函式庫 SVG；不需要 matplotlib）。
配色：與 plot_tail_recall 相同的 4 色（dataviz 驗證：CVD 與一般視覺分離度 PASS；對比 WARN → 每段直接標數字、另附表格版）。

用法：python scripts/fig3_error_decomp_p2.py
"""
from __future__ import annotations
import json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.stages.common import runs_root  # noqa: E402
from kggse.t3 import load_jsonl  # noqa: E402

PC = ROOT / "data" / "interim" / "p2" / "per_case"
METHODS = [("G1（第一階段設定）", "t3p2_g1_rest_p2test"), ("G1v2（本方法）", "t3p2_g1v2_rest_p2test"),
           ("B11v2（η＝0）", "t3p2_b11v2_rest_p2test"), ("B8C（證據卡＝CRC）", "t3p2_b8c_rest_p2test")]
SEGS = [("hit", "命中", "#257de0"), ("s1", "① 不在 RRF 前 50", "#f47230"), ("s2", "② 前 50 內、不在 CRC 集合", "#00b894"),
        ("s3", "③ 在 CRC 集合、沒被選", "#f2a600")]
TEXT, TEXT2, AXIS = "#191919", "#666666", "#bdbdbd"


def decomp() -> dict:
    rrf = {r["case_id"]: r["ranked"] for r in load_jsonl(ROOT / "runs" / "t1_test" / "cand" / "candidates_test.jsonl")}
    crc = {r["case_id"]: {x["id"] for x in r["candidates"]}
           for r in load_jsonl(ROOT / "data" / "interim" / "t3" / "test_rest_218" / "cand_g1.jsonl")}
    cards = {r["case_id"]: set(r["card_ids"]) for r in load_jsonl(runs_root() / "t3p2_b8c_rest_p2test" / "outputs.jsonl")}
    res = {}
    for name, rid in METHODS:
        cnt = Counter()
        for r in load_jsonl(PC / f"{rid}.jsonl"):
            cid, pred = r["case_id"], set(r["pred"])
            for g in r["gold"]:
                if g in pred:
                    cnt["hit"] += 1
                    continue
                seg = "s1" if g not in set(rrf[cid][:50]) else ("s2" if g not in crc[cid] else "s3")
                cnt[seg] += 1
                if "b8c" in rid and seg == "s3" and g not in cards[cid]:
                    cnt["s3_not_in_cards"] += 1
        cnt["n_gold"] = sum(cnt[k] for k, _, _ in SEGS)
        res[name] = dict(cnt)
    return res


REPORT_NAMES = {"G1（第一階段設定）": "約束生成（第一階段設定）", "G1v2（本方法）": "約束生成（修正停止準則）",
                "B11v2（η＝0）": "無幾何先驗（修正停止準則）", "B8C（證據卡＝CRC）": "開源模型＋幾何候選集合"}
REPORT_SEGS = {"hit": "命中", "s1": "不在召回前 50 名", "s2": "前 50 名內、不在 CRC 集合", "s3": "在 CRC 集合內、沒被選"}


def svg(res: dict, report: bool = False) -> str:
    """report＝True：報告用（用語依 76 §1.1、沒有圖內標題與檔案路徑；圖名由報告的 markdown 提供）。"""
    if report:
        res = {REPORT_NAMES.get(k, k): v for k, v in res.items()}
    W, L, R, T, BAR, GAP = (760, 200, 24, 44, 30, 18) if report else (760, 150, 24, 78, 30, 18)
    H = T + len(res) * (BAR + GAP) + 40
    pw = W - L - R
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
         f'font-family="Noto Sans TC, PingFang TC, Microsoft JhengHei, sans-serif" role="img" '
         f'aria-label="{"每一條 gold 條次的去向（第二階段評估樣本）" if report else "圖 3 第二階段錯誤分解：每一條 gold 條次的去向（test_rest_218）"}">',
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
         ("" if report else f'<text x="{L}" y="24" font-size="15" font-weight="600" fill="{TEXT}">圖 3　每一條 gold 條次的去向（test_rest_218，事前登記的評估集）</text>')]
    x = 20 if report else L
    ly = 14 if report else 40
    for key, lab, col in SEGS:                                    # 圖例（一列，在圖上方）
        lab = REPORT_SEGS[key] if report else lab
        o.append(f'<rect x="{x}" y="{ly}" width="12" height="12" rx="2" fill="{col}"/>')
        o.append(f'<text x="{x + 17}" y="{ly + 10}" font-size="12" fill="{TEXT}">{lab}</text>')
        x += 17 + sum(12 if ord(ch) > 0x2e80 else 6.8 for ch in lab) + 20
    for i, (name, c) in enumerate(res.items()):
        y = T + i * (BAR + GAP)
        o.append(f'<text x="{L - 10}" y="{y + BAR / 2 + 4}" font-size="12.5" text-anchor="end" fill="{TEXT}">{name}</text>')
        n = c["n_gold"]
        x0 = L
        for key, lab, col in SEGS:
            lab = REPORT_SEGS[key] if report else lab
            v = c.get(key, 0)
            w = pw * v / n
            if w <= 0:
                continue
            o.append(f'<rect x="{x0 + 1:.1f}" y="{y}" width="{max(w - 2, 0.5):.1f}" height="{BAR}" rx="3" fill="{col}">'
                     f'<title>{name}｜{lab}：{v}／{n}（{v / n:.1%}）</title></rect>')
            if w >= 34:
                o.append(f'<text x="{x0 + w / 2:.1f}" y="{y + BAR / 2 + 4}" font-size="11.5" text-anchor="middle" '
                         f'fill="{TEXT}">{v / n:.0%}</text>')
            x0 += w
    yb = T + len(res) * (BAR + GAP) - GAP + 8
    for t in (0, 0.25, 0.5, 0.75, 1.0):
        xt = L + pw * t
        o.append(f'<line x1="{xt:.1f}" y1="{yb}" x2="{xt:.1f}" y2="{yb + 4}" stroke="{AXIS}"/>')
        o.append(f'<text x="{xt:.1f}" y="{yb + 17}" font-size="11" text-anchor="middle" fill="{TEXT2}">{t:.0%}</text>')
    note = "分母＝各方法相同的 gold 條次數（531）；寬度不足的段不標數字。" if report else \
        "分母＝各方法相同的 gold 條次數；百分比＜約 5% 的段不標數字，見 results/p2/error_decomp_p2.md。"
    o.append(f'<text x="{L}" y="{H - 6}" font-size="11" fill="{TEXT2}">{note}</text>')
    o.append("</svg>")
    return "\n".join(o) + "\n"


def main() -> int:
    res = decomp()
    out = ROOT / "results" / "p2"
    (out / "error_decomp_p2.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    pct = lambda c, k: f"{c.get(k, 0)}（{c.get(k, 0) / c['n_gold']:.1%}）"
    md = ["# 錯誤分解（第二階段；test_rest_218；每一條 gold 條次）", "",
          "分段（互斥）：命中；① 不在 RRF 前 50；② 在前 50 但不在本方法 CRC 集合；③ 在 CRC 集合但沒被選。"
          "B8C 的證據卡＝CRC 集合依 q 前 15 張。不含案件文字。", "",
          "| 方法 | gold 條次 | 命中 | ① 不在 RRF 前 50 | ② 前 50 內、不在 CRC | ③ 在 CRC、沒被選 | 備註 |", "|---|---|---|---|---|---|---|"]
    for name, c in res.items():
        note = f"③ 中 {c.get('s3_not_in_cards', 0)} 筆不在 15 張證據卡" if "B8C" in name else ""
        md.append(f"| {name} | {c['n_gold']} | {pct(c, 'hit')} | {pct(c, 's1')} | {pct(c, 's2')} | {pct(c, 's3')} | {note} |")
    md += ["", "圖：results/figures/fig3_error_decomp.svg。由 scripts/fig3_error_decomp_p2.py 產生；不要手改。"]
    (out / "error_decomp_p2.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    fig = ROOT / "results" / "figures"
    fig.mkdir(parents=True, exist_ok=True)
    (fig / "fig3_error_decomp.svg").write_text(svg(res), encoding="utf-8")
    rep = ROOT / "report" / "fig"
    rep.mkdir(parents=True, exist_ok=True)
    (rep / "fig2_error_decomp.svg").write_text(svg(res, report=True), encoding="utf-8")   # 報告圖 2（PNG 由 Chrome headless 轉）
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
