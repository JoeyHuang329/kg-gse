from svgkit import SVG
S = SVG(1200, 640)
BL, GR, OR = "#3a6aa8", "#3f8a55", "#b8732e"
S.text(600, 34, "職業安全衛生設施規則：兩個版本的子圖（示意）", 22, weight="bold")
# 母法
S.box(20, 70, 190, 70, ["職業安全衛生法", "某一版本"], fill="#D6E4F7", stroke=BL, sw=2)
S.box(35, 200, 160, 54, ["第 6 條"])
S.arrow(115, 140, 115, 198, label="HAS_PART", lfs=15, loff=(42, 4))
# 版本 v1
X1 = 245
S.box(X1, 64, 240, 82, ["版本 v₁", "施行日 t₁", "（表頭日期與施行條款取較晚者）"], fill="#D6E4F7", stroke=BL, sw=2.2, fs=19)
S.box(X1+40, 200, 160, 54, ["第 i 條"])
S.box(X1+40, 300, 160, 54, ["第 1 項"])
S.box(X1+40, 400, 160, 54, ["第 1 款"])
S.box(X1+30, 500, 180, 60, ["數值門檻・附表", "公式・變數"], fill="#F1F1F1")
for y1, y2 in ((146, 198), (254, 298), (354, 398)):
    S.arrow(X1+120, y1, X1+120, y2)
S.arrow(X1+120, 454, X1+120, 498)
S.text(X1+128, 178, "HAS_PART", 15, "start", fill="#555")
# 授權：v1 → 職安法第 6 條
S.path(f"M{X1},120 L212,120 L212,227 L197,227", color=BL, sw=1.8)
S.text(115, 280, "DELEGATED_BY（授權依據）", 15, fill=BL)
# 版本 v2
X2 = 745
S.box(X2, 64, 240, 82, ["版本 v₂", "施行日 t₂（> t₁）", "（修正後的新版本）"], fill="#D6E4F7", stroke=BL, sw=2.2, fs=19)
S.box(X2+40, 200, 160, 54, ["第 i′ 條"])
S.box(X2+40, 300, 160, 54, ["第 1 項"])
S.box(X2+40, 400, 160, 54, ["第 j 條"])
S.arrow(X2+120, 146, X2+120, 198); S.arrow(X2+120, 254, X2+120, 298)
S.path(f"M{X2+200},327 L{X2+222},327 L{X2+222},427 L{X2+202},427", color="#555", sw=1.8)
S.text(X2+120, 386, "REFERS_TO（援引）", 15, fill="#555")
# 版本之間
S.arrow(X1+240, 105, X2-2, 105, color=BL, sw=2.2, label="NEXT_VERSION", lfs=16, loff=(0, -8))
S.path(f"M{X1+200},227 L{X2+40},227", color=GR, sw=2.4, dash="8,5", head=False)
S.text((X1+200+X2+40)/2, 218, "SAME_CONCEPT（同一義務，條號可能改變）", 16, fill=GR)
# 案件（中間）
S.box(530, 300, 170, 70, ["案件 A", "事故日 t₁ ≤ t < t₂"], fill="#F9DEC1", stroke=OR, sw=2)
S.box(530, 420, 170, 70, ["案件 B", "事故日 t ≥ t₂"], fill="#F9DEC1", stroke=OR, sw=2)
S.path(f"M530,335 L{X1+215},335 L{X1+215},256", color=OR, sw=2.2)
S.text(X1+222, 290, "gold", 16, "start", fill=OR, weight="bold")
S.path(f"M700,455 L{X2-25},455 L{X2-25},240 L{X2+38},240", color=OR, sw=2.2)
S.text(X2-18, 420, "gold", 16, "start", fill=OR, weight="bold")
S.text(615, 525, "gold 綁定事故日當時有效的版本", 16, fill=OR)
# 右側圖例
S.rect(1005, 64, 180, 430, "#FAFAFA", "#bbb", 1.2, rx=10)
S.text(1095, 92, "全圖規模", 19, weight="bold")
rows = ["61 部法規・133 個版本", "條 8,390・項 12,019", "款 15,650・目 1,775", "附表 274・公式 141",
        "", "HAS_PART 38,815", "REFERS_TO 8,304", "SAME_CONCEPT 8,130", "NEXT_VERSION 5,251", "DELEGATED_BY 170"]
for k, t in enumerate(rows):
    if t: S.text(1095, 126 + k*34, t, 16, fill="#333")
S.text(600, 612, "候選全集 U(t)：取事故日 t 有效版本中的義務類條文；任何只從 U(t) 選擇的方法都不會捏造或用錯版本。", 17, fill="#333")
S.save("fig2_kg.svg")
