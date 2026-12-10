from svgkit import SVG
S = SVG(1200, 540)
BL, GR, OR = "#3a6aa8", "#3f8a55", "#b8732e"
S.text(300, 34, "(a) 條文是盒子、案件是點（以二維示意 D＝64）", 20, weight="bold")
S.rect(30, 55, 540, 420, "#fff", "#ccc", 1, rx=4)
# 母法款（大盒）
S.rect(60, 85, 440, 340, "#D6E4F7", BL, 2, rx=2, op=0.45)
S.text(70, 110, "母法條款 P（授權依據）", 17, "start", fill=BL, weight="bold")
# 子條文
S.rect(95, 140, 210, 150, "#CDEBD6", GR, 2, rx=2, op=0.7)
S.text(105, 163, "條文 p₁", 17, "start", fill=GR, weight="bold")
S.rect(240, 215, 220, 170, "#CDEBD6", GR, 2, rx=2, op=0.55)
S.text(450, 375, "條文 p₂", 17, "end", fill=GR, weight="bold")
S.rect(330, 98, 150, 80, "#eee", "#888", 1.6, rx=2, dash="5,4", op=0.8)
S.text(405, 145, "條文 p₃", 17, fill="#666")
# 案件點
S.add('<circle cx="275" cy="255" r="8" fill="#b8732e" stroke="#fff" stroke-width="2"/>')
S.text(290, 250, "案件 x", 17, "start", fill=OR, weight="bold")
S.text(300, 445, "x 落在 p₁、p₂ 內 → g(x,p) 高；落在 p₃ 外 → g 低", 16, fill="#333")
S.text(520, 470, "", 1)
# 圍邊說明
S.text(300, 500, "子條文盒子包含於母法盒子（以 Gumbel 盒子的 L_sub 訓練）", 16, fill=BL)
# (b) 校準與 CRC
S.text(900, 34, "(b) 校準後的 q(x,p) 與 CRC 門檻", 20, weight="bold")
X0, Y0, H = 650, 430, 340
S.arrow(X0, Y0, X0, Y0-H-20, color="#555", sw=1.4)
S.arrow(X0, Y0, 1180, Y0, color="#555", sw=1.4)
S.text(X0-8, Y0-H-26, "q", 17, "end", fill="#333", italic=True)
S.text(1180, Y0+24, "候選（依 q 排序）", 15, "end", fill="#333")
import math
qs = [0.93, 0.81, 0.62, 0.44, 0.30, 0.21, 0.15, 0.11, 0.08, 0.06, 0.05, 0.04, 0.035, 0.025, 0.02, 0.015, 0.012, 0.01]
gold = {0, 1, 4, 9}
thr = 0.03
def ys(q):  # 平方根刻度以看清低值
    return Y0 - H*math.sqrt(q)
bw = 26
for i, q in enumerate(qs):
    x = X0 + 14 + i*(bw+3)
    keep = q >= thr
    col = GR if keep else "#bbb"
    S.rect(x, ys(q), bw, Y0-ys(q), col, col, 1, rx=1, op=0.85 if keep else 0.6)
    if i in gold:
        S.text(x+bw/2, ys(q)-6, "★", 15, fill=OR)
yt = ys(thr)
S.path(f"M{X0},{yt} L1175,{yt}", color="#c0392b", sw=2, dash="7,5", head=False)
S.text(1175, yt-8, "門檻 q ＝ 0.03", 16, "end", fill="#c0392b", weight="bold")
S.text(X0+14+6*(bw+3), Y0-H+30, "保留集合 C(x)（綠）", 17, "start", fill=GR, weight="bold")
S.text(X0+14+6*(bw+3), Y0-H+56, "★：gold 條文", 16, "start", fill=OR)
S.text(915, 478, "門檻由校準集決定，使平均漏失 gold 的比例 ≤ α＝0.1", 16, fill="#333")
S.text(915, 504, "（縱軸為平方根刻度；條數為示意）", 15, fill="#666")
S.save("fig3_box_crc.svg")
