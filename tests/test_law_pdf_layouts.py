"""全國法規資料庫 PDF 的三種版面（合成資料，不放真實 PDF）。

PLAIN   ：「法規名稱：…」單欄文字（既有格式，test_law_pdf.py 已測）
COLUMNS ：「歷史法規所有條文」列印頁：左欄條號、右欄內文，pymupdf 的 text 模式會把四個條號集中在頁首、
          內文沒有條號 → 原本 parse_law_pdf 得到「條文全空」。需依座標重組。
SINGLE  ：「單一法規」列印頁（職業安全衛生法）：國字條號「第一條」、全形空格縮排、沒有項編號、頁尾夾在內文中。
"""
import pytest

from kggse.law_pdf import (PageLine, detect_layout, columns_lines_to_text, single_text_to_text,
                           parse_law_text, parse_law_pdf, check_version, roc_to_iso)

L = PageLine


def _columns_page():
    # 刻意打亂順序（真實 PDF 的 block 順序就是條號在前、內文在後）
    return [
        L(94, 220, 134, 231, "第 1 條"), L(82, 280, 134, 291, "第 1-1 條"),
        L(94, 464, 134, 475, "第 2 條"), L(94, 500, 134, 511, "第 3 條"),
        L(47, 98, 145, 109, "歷史法規所有條文"),
        L(47, 131, 229, 142, "法規名稱：示範安全標準"),
        L(47, 152, 247, 163, "修正日期：民國 110 年 01 月 06 日"),
        L(80, 192, 161, 203, "第 一 章 總則"),
        L(433, 72, 543, 80, "列印時間：115/11/29 02:21"),
        L(191, 220, 460, 232, "本標準依職業安全衛生法第六條第三項規定訂定之。"), L(173, 220, 180, 232, "1"),
        L(191, 244, 496, 256, "本標準未規定者，適用其他規定。"), L(173, 245, 180, 256, "2"),
        L(191, 280, 320, 291, "本標準用詞，定義如下："),
        L(191, 305, 543, 316, "一、露天開挖：指於室外採人工或機械實施土、砂、岩石等之開挖，"),
        L(213, 324, 541, 335, "包括基礎開挖。"),
        L(191, 366, 460, 377, "二、露天開挖作業：指使勞工從事露天開挖之作業。"),
        L(191, 464, 402, 475, "本標準適用於從事營造作業之有關事業。"),
        L(191, 500, 496, 511, "雇主應依下列規定辦理："), L(173, 500, 180, 511, "1"),
        L(191, 524, 437, 535, "一、於施工規劃階段納入考量。"),
        L(191, 560, 496, 571, "前項規定，於施工期間須切實辦理。"), L(173, 560, 180, 571, "2"),
        L(24, 17, 452, 26, "2026/11/29 凌晨2:21"),
        L(241, 17, 461, 26, "示範安全標準 歷史法規所有條文-全國法規資料庫"),
        L(24, 819, 571, 827, "https://law.moj.gov.tw/LawClass/LawOldVer.aspx?media=print&pcode=N0060"),
        L(560, 819, 571, 827, "1/1"),
    ]


def test_columns_reconstruction():
    text, info = columns_lines_to_text([_columns_page()])
    lv = parse_law_text(text)
    assert lv.law == "示範安全標準" and roc_to_iso(lv.header["修正日期"]) == "2021-01-06"
    keys = [a.key for a in lv.articles]
    assert keys == ["a1", "a1-1", "a2", "a3"]
    a = lv.by_key()
    assert a["a1"].chapter.startswith("第一章")
    assert [p["num"] for p in a["a1"].paragraphs] == [1, 2]
    assert "訂定之" in a["a1"].paragraphs[0]["text"] and "1" not in a["a1"].paragraphs[0]["text"]
    kuan = a["a1-1"].paragraphs[0]["children"]
    assert [k["num"] for k in kuan] == [1, 2] and "包括基礎開挖" in kuan[0]["text"]
    assert a["a2"].text.startswith("本標準適用於") and len(a["a2"].paragraphs) == 1
    assert [p["num"] for p in a["a3"].paragraphs] == [1, 2]
    assert check_version(lv) == []
    # 頁首頁尾不可混進條文
    assert all("law.moj" not in x.text and "列印時間" not in x.text for x in lv.articles)


def test_columns_box_table_kept():
    page = [
        L(95, 198, 136, 209, "第 1 條"), L(47, 133, 258, 144, "法規名稱：示範標準"),
        L(47, 154, 252, 166, "修正日期：民國 103 年 06 月 27 日"),
        L(163, 198, 450, 209, "容許濃度依下表："),
        L(163, 232, 546, 243, "    ┌──────────┬──────┐"),
        L(163, 251, 546, 263, "    │容許濃度            │變量係數    │"),
        L(163, 270, 546, 281, "    ├──────────┼──────┤"),
        L(163, 290, 546, 301, "    │未滿 1              │3           │"),
        L(163, 309, 546, 320, "    └──────────┴──────┘"),
    ]
    text, _ = columns_lines_to_text([page])
    a = parse_law_text(text).articles[0]
    assert a.tables and a.tables[0]["rows"][1][0] == "未滿1"


COLUMNS_FOOTER = ["2026/11/29 凌晨2:21", "示範標準 歷史法規所有條文-全國法規資料庫"]

SINGLE = """示範法
中華民國 63 年 4 月 2 日
制定34條
中華民國 63 年 4 月 16 日公布
中華民國 108 年 4 月 26 日
修正第3, 6條
中華民國 108 年 5 月 15 日公布
中華民國 108 年 6 月 15 日施行
中華民國 114 年 12 月 2 日
增訂第15之1條
中華民國 114 年 12 月 19 日公布
民國108年4月26日(非現行條文)
第一章 總則
第一條
\u3000\u3000為防止職業災害，特制定本法。
第二條
\u3000\u3000本法用詞，定義如下：
\u3000\u3000一、工作者：指勞工、自營作業者及其他受工作場所負責人指揮或監督從事勞動之人
員。
\u3000\u3000二、勞工：指受僱從事工作獲致工資者。
\u3000\u3000前項用詞，由中央主管機關補充。
2026/11/28 晚上11:08
示範法 版本:108042600
file:///C:/Users/x/Downloads/lawsingle.htm
1/2

第十五條之一
\u3000\u3000雇主應採取必要措施。
\u3000\u3000前項措施，由中央主管機關定之。
第二章 安全衛生設施
第十六條
（刪除）
2026/11/28 晚上11:08
示範法 版本:108042600
file:///C:/Users/x/Downloads/lawsingle.htm
2/2
"""


def test_single_layout():
    assert detect_layout(SINGLE) == "SINGLE"
    text, info = single_text_to_text([SINGLE])
    lv = parse_law_text(text)
    assert lv.law == "示範法"
    assert roc_to_iso(lv.header["修正日期"]) == "2019-04-26"
    assert roc_to_iso(lv.header["公布日期"]) == "2019-05-15" and roc_to_iso(lv.header["施行日期"]) == "2019-06-15"
    assert [a.key for a in lv.articles] == ["a1", "a2", "a15-1", "a16"]
    a = lv.by_key()
    assert a["a1"].chapter.startswith("第一章") and a["a16"].chapter.startswith("第二章")
    assert a["a1"].text.strip() == "為防止職業災害，特制定本法。"
    # 項：每個縮排且非「一、」開頭的行是一項；款內換行續寫
    assert [p["num"] for p in a["a2"].paragraphs] == [1, 2]
    kuan = a["a2"].paragraphs[0]["children"]
    assert len(kuan) == 2 and kuan[0]["text"].endswith("從事勞動之人員。")
    assert [p["num"] for p in a["a15-1"].paragraphs] == [1, 2]
    assert a["a16"].deleted
    assert not any("file:///" in x.text or "版本:" in x.text for x in lv.articles)
    assert info["history"] and info["status"] == "非現行條文"


def test_detect_layout():
    assert detect_layout("法規名稱：甲\n修正日期：民國 103 年 06 月 27 日\n") == "PLAIN"
    assert detect_layout("第 1 條\n第 2 條\n歷史法規所有條文\n法規名稱：甲\n修正日期：民國 103 年 12 月 30 日\n") == "COLUMNS"
    assert detect_layout("第 1 條\n第 2 條\n 第 3 條\n所有條文\n法規名稱：甲\n修正日期：民國 106 年 10 月 02 日\n") == "COLUMNS"


def test_end_to_end_columns_pdf(tmp_path):
    """合成 PDF（內建 CJK 字型）走完 parse_law_pdf：左欄條號、右欄內文。"""
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    page = doc.new_page()
    def put(x, y, t):
        page.insert_text((x, y), t, fontname="china-t", fontsize=10)
    put(47, 110, "歷史法規所有條文"); put(47, 142, "法規名稱：合成標準"); put(47, 163, "修正日期：民國 103 年 12 月 30 日")
    put(95, 209, "第 1 條"); put(95, 262, "第 2 條")
    put(195, 209, "本標準依職業安全衛生法訂定之。")
    put(195, 262, "雇主應設置護欄。")
    put(176, 262, "1")
    put(195, 290, "前項護欄高度不得低於九十公分。")
    put(176, 290, "2")
    put(24, 26, "2026/11/28 晚上11:28"); put(24, 827, "https://law.moj.gov.tw/LawClass/LawOldVer.aspx")
    f = tmp_path / "合成標準_103年修正.pdf"
    doc.save(str(f))
    lv = parse_law_pdf(str(f))
    assert lv.layout == "COLUMNS" and lv.law == "合成標準" and lv.n_pages == 1
    assert [a.key for a in lv.articles] == ["a1", "a2"] and [a.page for a in lv.articles] == [1, 1]
    assert lv.articles[0].text.strip() == "本標準依職業安全衛生法訂定之。"
    assert [p["num"] for p in lv.articles[1].paragraphs] == [1, 2]
    assert lv.source_sha256 and check_version(lv) == []


# ---------------- COLUMNS：內文沒有項號時的分項啟發式（PARA_SPLIT_HEURISTIC） ----------------
def _cols_article_page():
    """右欄行寬 163→546。危險性機械及設備檢查費收費標準第 4 條的形狀：兩項、項 1 末行短且以「。」結尾。
    第 5 條：項（以「：」結尾）＋兩款（最後一款短行「。」結尾）＋新的一項（沒有款／目標記）。
    第 6 條：單項、折行，末行短且以「。」結尾（不可切）。第 7 條：已有項號（不套用啟發式）。"""
    full = lambda y, t: L(163, y, 546, y + 11, t)
    return [
        L(47, 133, 258, 144, "法規名稱：示範標準"), L(47, 154, 252, 166, "修正日期：民國 103 年 06 月 27 日"),
        L(95, 198, 136, 209, "第 4 條"),
        full(198, "危險性機械之竣工檢查、定期檢查、重新檢查、使用檢查及變更檢查之檢"),
        L(163, 217, 258, 228, "查費，如附表一。"),
        full(236, "既有危險性機械之檢查費，依前項竣工檢查或使用檢查之檢查費，加收百"),
        L(163, 255, 222, 266, "分之二十。"),
        L(95, 290, 136, 301, "第 5 條"),
        L(163, 290, 400, 301, "雇主應辦理下列事項："),
        full(309, "一、設置護欄並於每日作業前確認其完整，必要時應由專人實施檢查及補"),
        L(185, 328, 260, 339, "修。"),
        L(163, 347, 300, 358, "二、設置警告標示。"),
        L(163, 366, 330, 377, "前款設施，應定期檢查。"),
        L(95, 400, 136, 411, "第 6 條"),
        full(400, "本標準所稱單項條文，其內容很長而必須折行才能寫完，所以第一行會寫滿整個"),
        full(419, "版面寬度，第二行也寫滿整個版面寬度，直到最後一行才會比較短一點。"),
        L(163, 438, 250, 449, "最後一行。"),
        L(95, 480, 136, 491, "第 7 條"),
        L(191, 480, 300, 491, "甲項。"), L(173, 480, 180, 491, "1"),
        L(191, 499, 300, 510, "乙項。"), L(173, 499, 180, 510, "2"),
    ]


def test_columns_paragraph_split_heuristic():
    text, info = columns_lines_to_text([_cols_article_page()])
    lv = parse_law_text(text)
    a = lv.by_key()
    assert [p["num"] for p in a["a4"].paragraphs] == [1, 2]
    assert a["a4"].paragraphs[0]["text"].endswith("如附表一。") and a["a4"].paragraphs[1]["text"].startswith("既有危險性機械")
    # 最後一款之後接新項：款 1 折行續寫、款 2 之後的「前款設施…」是第 2 項
    p5 = a["a5"].paragraphs
    assert [p["num"] for p in p5] == [1, 2] and [k["num"] for k in p5[0]["children"]] == [1, 2]
    assert p5[0]["children"][0]["text"].endswith("補修。") and p5[1]["text"].startswith("前款設施")
    assert [p["num"] for p in a["a6"].paragraphs] == [1] and a["a6"].paragraphs[0]["text"].endswith("最後一行。")
    assert [p["num"] for p in a["a7"].paragraphs] == [1, 2]            # 原有項號照舊
    assert info["para_split_idx"] == [0, 1]                           # 第 4、5 條（依出現順序）
    ev = {e["idx"]: e for e in info["para_eval"]}
    assert ev[3]["heur"] == 2 and ev[3]["true"] == 2                   # 有項號的條：啟發式的結果與真值並列，供評估


def _cols_two_articles(body_lines):
    full = lambda y, t: L(163, y, 546, y + 11, t)
    out = [L(47, 133, 258, 144, "法規名稱：示範標準"), L(47, 154, 252, 166, "修正日期：民國 103 年 06 月 27 日"),
           L(95, 198, 136, 209, "第 1 條")]
    y = 198
    for x1, t in body_lines:
        out.append(L(163, y, x1, y + 11, t))
        y += 19
    return out


def test_columns_split_ignores_arabic_sublist_and_formula_lines():
    # 目底下的「1.」「2.」子項：短行「。」之後的「2.…」不是新項（危險性機械及設備安全檢查規則第 72 條的形狀）
    body = [(546, "（二）以熔接製造或修改者應具備下列各項設備及其相關附屬設施並符合規定"), (546, "      1.全部熔接製造或修改：彎板機、熔接機、衝床、退火爐、萬能試驗機、水壓試"),
            (426, "      驗機、水壓試驗設備及放射線檢查設備。"), (546, "      2.部分熔接製造或修改：彎板機、熔接機、衝床、萬能試驗機、水壓試驗設備及放射"),
            (378, "      線檢查設備。")]
    text, info = columns_lines_to_text([_cols_two_articles(body)])
    assert info["para_split_idx"] == [] and "\n2   " not in text
    # 公式：短行「。」之後是「總和＝」「σk：容許挫曲應力。」→ 不切（PLAIN 版本對照為 1 項）
    body = [(546, "作業環境空氣中有二種以上有害物存在而其相互間效應非屬於相乘效應或獨立效應"), (300, "時，應視為相加效應。"),
            (200, "總和＝"), (546, "甲有害物成分之濃度乙有害物成分之濃度甲有害物成分之濃度乙有害物成分之"), (250, "式中之σk：容許挫曲應力。"), (250, "σca：容許抗壓應力。")]
    text, info = columns_lines_to_text([_cols_two_articles(body)])
    assert info["para_split_idx"] == []


def test_columns_split_after_colon_line_and_table_not_formula():
    # 短行以「：」結尾、下一行不是款／目／表格 → 新項（危險性機械及設備安全檢查規則第 99 條）；框線表格的「─」不算公式
    body = [(546, "檢查機構實施第一種壓力容器之熔接檢查時，應就製造人檢附之書件先行審查合格後，"), (546, "依熔接檢查項目實施現場實物檢查，製造人或其指派人員應在場並備妥相關書件資料及"),
            (300, "實施現場實物檢查時應備妥下列事項："), (300, "實施現場實物檢查時，製造人應在場。"), (546, "容許濃度依下表規定辦理，不得有任何一項超過其表列之數值，並應依規定逐項填寫"),
            (400, "如下表："), (546, "┌────────┬───────┐"), (546, "│名稱            │值            │"), (546, "└────────┴───────┘")]
    text, info = columns_lines_to_text([_cols_two_articles(body)])
    lv = parse_law_text(text)
    assert [p["num"] for p in lv.articles[0].paragraphs] == [1, 2, 3] and info["para_split_idx"] == [0]
    # 反例一：款標記行以「：」結尾，後面接的是該款內文（危險性機械及設備安全檢查規則第 4 條）
    body = [(546, "本規則適用於下列容量之危險性設備：下列各款所列設備均屬之，並應依規定辦理之事項"), (546, "三、高壓氣體特定設備：下列各款所列設備均屬之，並應依規定辦理之事項如下所述"),
            (300, "三、高壓氣體特定設備："), (546, "指供高壓氣體之製造設備及其支持構造物，其容器以每平方公分之公斤數單位所表示之"), (300, "設計壓力數值超過零點零四者。")]
    _, info = columns_lines_to_text([_cols_two_articles(body)])
    assert info["para_split_idx"] == []
    # 反例二：「…下表規定之時間：」後面接沒有標點的表格標題行（職業安全衛生設施規則第 302 條）
    body = [(546, "雇主僱用勞工從事局部振動作業，應使勞工使用防振把手等之防振設備外，並應使勞工每日"), (400, "振動暴露時間不超過下表規定之時間："), (300, "局部振動每日容許暴露時間表"),
            (546, "┌────────────┬─────────────────┐"), (546, "│每日容許暴露時間        │水平及垂直各方向局部振動          │"), (546, "└────────────┴─────────────────┘")]
    _, info = columns_lines_to_text([_cols_two_articles(body)])
    assert info["para_split_idx"] == []


def test_columns_para_split_flag_in_parse_law_pdf(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    page = doc.new_page()
    def put(x, y, t):
        page.insert_text((x, y), t, fontname="china-t", fontsize=10)
    put(47, 110, "歷史法規所有條文"); put(47, 142, "法規名稱：合成標準"); put(47, 163, "修正日期：民國 103 年 12 月 30 日")
    put(95, 209, "第 1 條")
    full = "危" * 30
    put(163, 209, full); put(163, 224, full); put(163, 239, "第一項到此結束。")
    put(163, 254, "第二項開始。")
    put(24, 827, "https://law.moj.gov.tw/x")
    f = tmp_path / "合成標準_103年修正.pdf"
    doc.save(str(f))
    lv = parse_law_pdf(str(f))
    a = lv.articles[0]
    assert [p["num"] for p in a.paragraphs] == [1, 2] and "PARA_SPLIT_HEURISTIC" in a.flags
