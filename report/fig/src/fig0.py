from svgkit import SVG
S = SVG(1000, 430)
BL, GR, OR, GY = "#3a6aa8", "#3f8a55", "#b8732e", "#777"
def nest(x, y, w, h, fill, stroke, title, sub, sw=2):
    S.rect(x, y, w, h, fill, stroke, sw, rx=14)
    S.text(x+16, y+30, title, 21, "start", "bold", fill=stroke)
    if sub: S.text(x+16, y+56, sub, 18, "start", fill="#333")
nest(10, 10, 620, 410, "#F3F3F3", GY, "LLM 能寫出的任何條文字串", "自由生成：可能不存在、版本錯誤或不適用")
nest(40, 80, 575, 330, "#E3ECF8", BL, "U(t)：事故日 t 有效的義務類條文", "由版本化法規知識圖譜定義")
nest(70, 150, 530, 250, "#EEF6F0", "#5a8a68", "召回前 50 名", "BM25・句向量・共現，以 RRF 融合")
nest(100, 220, 485, 170, "#CDEBD6", GR, "C(x)：幾何候選集合", "盒子適用度 q 排序＋CRC 剪枝（平均 10.68 條）")
nest(130, 292, 440, 88, "#F9DEC1", OR, "輸出的引用", "約束解碼，或任意 LLM＋集合過濾")
# 右側說明
def note(y, head, lines, col):
    S.text(660, y, head, 20, "start", "bold", fill=col)
    for i, t in enumerate(lines):
        S.text(660, y+28+i*25, t, 18, "start", fill="#333")
note(40, "H1 捏造、H2 版本錯置", ["位於 U(t) 之外", "→ 依構造排除（保證）"], BL)
S.path("M655,55 L600,52", color=BL, sw=2)
note(175, "H3 不適用引用", ["位於 U(t) 之內", "→ 以 q 排序、CRC 剪枝、", "　 選擇時以 q 為先驗而降低"], GR)
S.path("M655,205 L588,240", color=GR, sw=2)
note(325, "與模型無關", ["任何 LLM 只要輸出限制在", "C(x) 內，就繼承 H1、H2 的保證"], OR)
S.path("M655,350 L573,335", color=OR, sw=2)
S.save("fig0_concept.svg")
