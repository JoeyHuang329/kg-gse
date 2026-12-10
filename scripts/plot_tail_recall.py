"""圖：長尾頻率 vs top-k 召回（74 §2.5；事後）。讀 results/p2/tail_recall.json（p2_posthoc.py 產生），
寫 results/p2/fig_tail_recall.svg（只用標準函式庫產生 SVG，不需要 matplotlib）。

只畫 4 條線（BOX＋φ、A1＋φ、B1、RRF）；其餘方法的數字見 results/p2/tail_recall.md（表格版）。
配色：dataviz 參考調色盤的類別色前 4 格（validate_palette.js：CVD 與一般視覺分離度 PASS；對比 WARN →
每條線都有直接標籤與不同的點形，並附表格版）。

用法：python scripts/plot_tail_recall.py [--out results/figures/fig4_tail_recall.svg]（預設 results/p2/fig_tail_recall.svg）
"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "results" / "p2" / "tail_recall.json"
OUT = ROOT / "results" / "p2" / "fig_tail_recall.svg"
SERIES = [("t1_box_phi", "BOX＋φ（本方法）", "#257de0", "circle"), ("t1_a1_phi", "A1 點向量＋φ", "#f47230", "square"),
          ("t1_b1", "B1 BM25", "#00b894", "triangle"), ("t1_rrf", "RRF", "#f2a600", "diamond")]
TEXT, TEXT2, GRID, AXIS = "#1f1f1f", "#6b6b6b", "#e6e6e6", "#bdbdbd"
W, H, L, R, T, B = 680, 400, 60, 150, 56, 64
YMAX = 0.7


def marker(kind: str, x: float, y: float, color: str) -> str:
    st = f'fill="{color}" stroke="#ffffff" stroke-width="1.5"'
    if kind == "circle":
        return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" {st}/>'
    if kind == "square":
        return f'<rect x="{x - 4.5:.1f}" y="{y - 4.5:.1f}" width="9" height="9" rx="1.5" {st}/>'
    if kind == "triangle":
        return f'<polygon points="{x:.1f},{y - 6:.1f} {x + 5.5:.1f},{y + 4:.1f} {x - 5.5:.1f},{y + 4:.1f}" {st}/>'
    return f'<polygon points="{x:.1f},{y - 6:.1f} {x + 6:.1f},{y:.1f} {x:.1f},{y + 6:.1f} {x - 6:.1f},{y:.1f}" {st}/>'


def main() -> int:
    d = json.loads(SRC.read_text(encoding="utf-8"))
    groups = d["groups"]
    pw, ph = W - L - R, H - T - B
    X = lambda i: L + pw * (i + 0.5) / len(groups)
    Y = lambda v: T + ph * (1 - v / YMAX)
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         f'font-family="Noto Sans TC, Microsoft JhengHei, sans-serif">',
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
         f'<text x="{L}" y="24" font-size="15" fill="{TEXT}" font-weight="600">長尾頻率與 top-k 召回（test；事後）</text>',
         f'<text x="{L}" y="42" font-size="11" fill="{TEXT2}">gold 條文所屬概念在 train 中出現的案次；表格版見 tail_recall.md</text>']
    for v in (0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7):
        s.append(f'<line x1="{L}" x2="{L + pw}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{GRID if v else AXIS}" stroke-width="1"/>')
        s.append(f'<text x="{L - 8}" y="{Y(v) + 4:.1f}" font-size="11" fill="{TEXT2}" text-anchor="end">{v:.1f}</text>')
    for i, g in enumerate(groups):
        s.append(f'<text x="{X(i):.1f}" y="{T + ph + 18}" font-size="12" fill="{TEXT}" text-anchor="middle">{g}</text>')
        s.append(f'<text x="{X(i):.1f}" y="{T + ph + 33}" font-size="10" fill="{TEXT2}" text-anchor="middle">n={d["n_gold"][g]}</text>')
    s.append(f'<text x="{L + pw / 2:.1f}" y="{H - 8}" font-size="11" fill="{TEXT2}" text-anchor="middle">train 概念頻率（案次）</text>')
    s.append(f'<text transform="translate(16,{T + ph / 2:.1f}) rotate(-90)" font-size="11" fill="{TEXT2}" text-anchor="middle">top-k 召回</text>')
    ends = []
    for m, label, color, mk in SERIES:
        ys = [d["recall_topk"][m][g] for g in groups]
        pts = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(ys))
        s.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/>')
        s += [f'<g><title>{label}｜{g}：{v:.3f}</title>{marker(mk, X(i), Y(v), color)}</g>' for i, (g, v) in enumerate(zip(groups, ys))]
        ends.append([Y(ys[-1]), label, color, mk])
    ends.sort()
    for k in range(1, len(ends)):                     # 直接標籤避免重疊：至少相隔 14px
        ends[k][0] = max(ends[k][0], ends[k - 1][0] + 14)
    for y, label, color, mk in ends:
        x = L + pw + 14
        s.append(marker(mk, x, y, color))
        s.append(f'<text x="{x + 10}" y="{y + 4:.1f}" font-size="11" fill="{TEXT}">{label}</text>')
    s.append("</svg>")
    import sys
    out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else OUT
    out = out if out.is_absolute() else ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(s) + "\n", encoding="utf-8")
    print(out.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
