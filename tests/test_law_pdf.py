from kggse.law_pdf import parse_law_text, check_version, roc_to_iso
from kggse.box_table import parse_box_table

LAW = """法規名稱：示範安全標準
修正日期：民國 103 年 06 月 27 日
   第 一 章 總則
第 1 條
本標準依職業安全衛生法第六條第三項規定訂定之。
第 2 條
1   機械構造特殊者，得經中央主管機關認可後，免除本標準之適用。
2   前項認可，應以書面為之。
   第 二 章 結構部分
      第 一 節 材料
第 3 條
材料計算應使用之常數如下：
┌──────────┬──────┐
│常數種類            │常數值      │
├──────────┼──────┤
│縱彈性係數 E        │     206,000│
│單位：牛頓          │ (2,100,000)│
└──────────┴──────┘
第 3-1 條
雇主應使勞工遵守下列事項：
一、確認護欄完整。
二、使用安全帶。
第 4 條
（刪除）
"""

def test_header_articles_chapters():
    lv = parse_law_text(LAW)
    assert lv.law == "示範安全標準" and roc_to_iso(lv.header["修正日期"]) == "2014-06-27"
    keys = [a.key for a in lv.articles]
    assert keys == ["a1", "a2", "a3", "a3-1", "a4"]
    a = lv.by_key()
    assert a["a3"].chapter.startswith("第二章") and "第一節" in a["a3"].chapter
    assert len(a["a2"].paragraphs) == 2 and a["a2"].paragraphs[1]["num"] == 2
    assert a["a4"].deleted
    assert [s["num"] for s in a["a3-1"].paragraphs[0]["children"]] == [1, 2]
    assert check_version(lv) == []

def test_box_table_rows():
    lv = parse_law_text(LAW)
    t = lv.by_key()["a3"].tables[0]
    assert t["rows"][0] == ["常數種類", "常數值"]
    assert t["rows"][1] == ["縱彈性係數E單位：牛頓", "206,000(2,100,000)"]
    assert "HAS_BOX_TABLE" in lv.by_key()["a3"].flags

def test_irregular_table_flag():
    blk = "┌───┬───┬───┐\n│A  │B  │C  │\n├───┼───┼───┤\n│x  │y  │z  │\n│   ├───┼───┤\n│   │y2 │z2 │\n└───┴───┴───┘"
    t = parse_box_table(blk)
    assert t.rows == [["A", "B", "C"], ["x", "y", "z"], ["x", "y2", "z2"]] and "ROWSPAN" in t.flags

def test_rowspan_like_moj_pdf():
    blk = ("┌────────┬───┬────┐\n│縱彈性係數 E    │鋼材  │ 206,000│\n│單位：牛頓      ├───┼────┤\n"
           "│                │鋁合金│  69,000│\n└────────┴───┴────┘")
    t = parse_box_table(blk)
    assert t.rows == [["縱彈性係數E單位：牛頓", "鋼材", "206,000"], ["縱彈性係數E單位：牛頓", "鋁合金", "69,000"]]
