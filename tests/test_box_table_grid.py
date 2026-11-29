"""框線表格的跨欄（colspan）／混合跨列：以真實檔案中的小片段（非整份 PDF）重現舊版 parse_box_table 的失敗。
舊版以「├…┤ 水平線切列、│ 切欄」處理，遇到表頭跨欄（┬ 出現在一般文字列中）或整列備註會得到 IRREGULAR 與錯位。"""
from kggse.box_table import parse_box_table, extract_box_blocks

# 吊籠安全檢查構造標準第 7 條：「焊接效率」跨四欄，下一列才是四個子欄名；最後一列是跨全寬的備註
T_COLSPAN = """┌──┬────┬───────────────┐
│    │        │  焊      接      效      率  │
│焊接│鋼材種類├───┬───┬───┬───┤
│方式│        │容許抗│容許抗│容許彎│容許抗│
│    │        │拉應力│壓應力│曲應力│剪應力│
├──┼────┼───┼───┼───┼───┤
│對接│  Ａ    │0.84  │0.945 │0.84  │0.84  │
├──┼────┼───┼───┼───┼───┤
│焊接│  Ｂ    │0.80  │0.90  │0.80  │0.80  │
├──┴────┴───┴───┴───┴───┤
│備註：表中符號Ａ及Ｂ分別表示：                │
│1.符號Ａ：為 CNS2947  規定之鋼材。            │
└───────────────────────┘"""

# 職業安全衛生設施規則第 268 條：左欄跨三列，右欄先跨三欄再分成甲乙丙
T_NESTED = """┌────────┬───────────┐
│                │最小工作空間（公分）  │
│                ├───────────┤
│對地電壓（伏特）│工    作    環    境  │
│                ├───┬───┬───┤
│                │甲    │乙    │丙    │
├────────┼───┼───┼───┤
│○至一五○      │九○  │九○  │九○  │
├────────┼───┼───┼───┤
│一五一至六○○  │九○  │一○五│一二○│
└────────┴───┴───┴───┘"""

# 升降機安全檢查構造標準第 17 條：最後是跨兩欄的備註（┴ 在分隔線上、備註列只有左右框）
T_NOTE = """┌────────┬─────────────────────┐
│風之狀態        │q 之計算式                                │
├────────┼─────────────────────┤
│暴風            │q ＝400 4√h                              │
├────────┴─────────────────────┤
│備註：                                                      │
│1.h 為升降機自地面起算之受風面高度值（公尺）。但高度未滿 15 │
│  公尺者，以 15 計。                                        │
└──────────────────────────────┘"""

# 容許暴露標準：右欄「備註」跨多列，且分隔線列右側夾有文字（├──┼──┤ppm…│）
T_TEXT_ON_RULE = """┌──────────┬──────┬──────────┐
│容許濃度            │變量係數    │備    註            │
├──────────┼──────┼──────────┤
│未滿 1              │3           │表中容許濃度氣狀物以│
├──────────┼──────┤ppm 、粒狀物以      │
│1 以上，未滿 10     │2           │mg/m、石綿 f/cc 為  │
├──────────┼──────┤單位。              │
│10  以上，未滿 100  │1.5         │                    │
└──────────┴──────┴──────────┘"""


def test_colspan_header_and_wide_note():
    t = parse_box_table(T_COLSPAN)
    assert "IRREGULAR" not in t.flags and "IRREGULAR_ROW" not in t.flags
    assert "COLSPAN" in t.flags and "ROWSPAN" in t.flags
    assert all(len(r) == 6 for r in t.rows)
    assert t.rows[0] == ["焊接方式", "鋼材種類", "焊接效率", "", "", ""]
    assert t.rows[1] == ["焊接方式", "鋼材種類", "容許抗拉應力", "容許抗壓應力", "容許彎曲應力", "容許抗剪應力"]
    assert t.rows[2] == ["對接", "Ａ", "0.84", "0.945", "0.84", "0.84"]
    assert t.rows[-1][0].startswith("備註：表中符號Ａ及Ｂ分別表示：1.符號Ａ") and t.rows[-1][1:] == [""] * 5


def test_nested_header_rowspan_colspan():
    t = parse_box_table(T_NESTED)
    assert all(len(r) == 4 for r in t.rows)
    assert t.rows[0] == ["對地電壓（伏特）", "最小工作空間（公分）", "", ""]
    assert t.rows[1] == ["對地電壓（伏特）", "工作環境", "", ""]
    assert t.rows[2] == ["對地電壓（伏特）", "甲", "乙", "丙"]
    assert t.rows[3] == ["○至一五○", "九○", "九○", "九○"]
    assert t.rows[4] == ["一五一至六○○", "九○", "一○五", "一二○"]


def test_full_width_note_row():
    t = parse_box_table(T_NOTE)
    assert [len(r) for r in t.rows] == [2, 2, 2]
    assert t.rows[0] == ["風之狀態", "q之計算式"]
    assert t.rows[2][0].startswith("備註：1.h為升降機自地面起算") and t.rows[2][0].endswith("以15計。") and t.rows[2][1] == ""


def test_text_next_to_partial_rule():
    t = parse_box_table(T_TEXT_ON_RULE)
    assert all(len(r) == 3 for r in t.rows)
    assert t.rows[1][0] == "未滿1" and t.rows[2][0] == "1以上，未滿10"
    note = "表中容許濃度氣狀物以ppm、粒狀物以mg/m、石綿f/cc為單位。"
    assert t.rows[1][2] == note and t.rows[2][2] == note and t.rows[3][2] == note   # 跨列儲存格沿用既有的「每列複製」語意


def test_misaligned_glyph_width_is_tolerated():
    """某些符號（√、α、○）在 PDF 轉出的文字裡寬度與假設不同，導致文字列比框線短／長 1–2 格；欄位仍要對得上。"""
    blk = ("┌────┬──────┐\n│式      │結果        │\n├────┼──────┤\n"
           "│q ＝√h  │4.0         │\n└────┴──────┘")   # 第二列比框線多 1 格（√ 實際寬 1）
    t = parse_box_table(blk)
    assert [len(r) for r in t.rows] == [2, 2] and t.rows[1][1] == "4.0"


def test_extract_blocks_with_leading_indent():
    text = "前言\n      ┌───┬───┐\n      │甲 │乙 │\n      └───┴───┘\n後記"
    blocks = extract_box_blocks(text)
    assert len(blocks) == 1
    t = parse_box_table(blocks[0][2])
    assert t.rows == [["甲", "乙"]]


def test_bracket_art_is_not_a_table():
    """根號／分數用 ┌ │ ┘ 畫出來的算式不是表格：不產生 tables、不用〔表格〕取代，原行保留給公式抽取。"""
    from kggse.law_pdf import parse_law_text
    txt = ("法規名稱：示範標準\n修正日期：民國 103 年 06 月 27 日\n第 6 條\n"
           "界限細長比，依下式計算：\n        ┌───\nΛ＝│π^2Ｅ，式中之π、Ｅ 分別表示下列之值：\n"
           "        │───\n        │θＦ\n┘\nπ：圓周率。\n")
    a = parse_law_text(txt).articles[0]
    assert a.tables == [] and "HAS_BOX_TABLE" not in a.flags and "HAS_FORMULA_ART" in a.flags
    flat = "\n".join(p["text"] for p in a.paragraphs)
    assert "〔表格〕" not in flat and "π^2Ｅ" in flat
