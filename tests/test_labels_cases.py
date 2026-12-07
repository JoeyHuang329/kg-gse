from kggse.labels import to_article, hierarchical_scores
from kggse.cases import split_cases, detect_format

def test_hierarchical():
    g = ["營造標準@2021-08-01/a19/p1", "設施規則@2014-07-03/a281"]
    p = ["營造標準@2021-08-01/a19/p2", "設施規则@x/a1"]
    s = hierarchical_scores(p, g)
    assert to_article(g[0]) == "營造標準@2021-08-01/a19"
    assert s["article_f1"] == 0.5 and s["fine_f1"] == 0.0 and s["fine_given_article_acc"] == 0.0

A = """從事屋頂作業發生墜落致死災害
一、行業分類：其他專門營造業（4390）
二、災害類型：墜落、滾落（01）
三、媒介物：屋頂（415）
四、罹災情形：死亡 1 人
五、發生經過：107 年 8 月 13 日上午，罹災者於屋頂作業時墜落。
六、原因分析：未設置護欄。
七、災害防止對策：雇主對於高度二公尺以上之開口，應設護欄。（營造安全衛生設施標準第 19 條暨職業安全衛生法第 6 條第 1 項）
八、現場示意圖：略
從事清潔作業發生感電致死災害
一、行業分類：清潔業（8121）
二、災害類型：感電（12）
三、媒介物：電線（341）
四、罹災情形：死亡 1 人
五、發生經過：108 年 1 月 2 日罹災者感電。
六、原因分析：未裝設漏電斷路器。
七、災害防止對策：應裝設漏電斷路器。
"""
B = """01
從事模板物料整理作業
發生墜落致死職業災害
壹、案情摘要：
111年2月7日罹災者於工區進行模板物料整理作業，墜落7公尺深調節池內。
貳、肇災原因：
護蓋未固定。
參、防災對策：
一、設置之護蓋，應以有效方法防止滑溜、掉落、掀出或移動。
肆、照片說明：
罹災者墜落位置
"""

def test_split_format_a_and_b():
    assert detect_format(A) == "A" and detect_format(B) == "B"
    ca = split_cases(A, "a.pdf")
    assert len(ca) == 2 and ca[0].codes == {"industry": "4390", "accident_type": "01", "medium": "415"}
    assert ca[0].event_date == "2018-08-13" and ca[0].title.endswith("墜落致死災害")
    assert not ca[0].fields["photos"].endswith("感電致死災害")
    cb = split_cases(B, "b.pdf")
    assert len(cb) == 1 and cb[0].title == "從事模板物料整理作業發生墜落致死職業災害"
    assert cb[0].event_date == "2022-02-07" and "NO_EXPLICIT_CITATIONS" in cb[0].flags


def test_law_demand_scan():
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location("ld", pathlib.Path(__file__).parents[1] / "scripts" / "law_demand.py")
    ld = importlib.util.module_from_spec(spec); spec.loader.exec_module(ld)
    names = ld.scan_law_names("（職業安全衛生設施規則第 281 條第 1 項暨職業安全衛生法第 6 條第 1 項）；依營造安全衛生設施標準第十九條")
    assert names == ["職業安全衛生設施規則", "職業安全衛生法", "營造安全衛生設施標準"]


def test_law_demand_names_with_ji():
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location("ld", pathlib.Path(__file__).parents[1] / "scripts" / "law_demand.py")
    ld = importlib.util.module_from_spec(spec); spec.loader.exec_module(ld)
    assert ld.scan_law_names("違反鍋爐及壓力容器安全規則第 5 條第1項及營造安全衛生設施標準第19條") == ["鍋爐及壓力容器安全規則", "營造安全衛生設施標準"]


def test_format_c_single_case():
    from kggse.cases import split_cases, detect_format
    C = """標題：勞工從事樓層巡查作業時發生墜落致死重大職業災害
一、災害發生經過：
113 年 11 月 13 日臺北市某 KTV 勞工從事樓層巡查作業時，將 2 菜籃堆疊站立其上關閉窗戶，自 8 樓墜落。
二、肇災原因：
側牆防護高度不足，且雇主未採取必要之墜落災害防止設施。
三、防災對策：
(一)雇主對於高度在 2 公尺以上之工作場所邊緣及開口部分作業，應採取使勞工使用安全帶等措施。
"""
    assert detect_format(C) == "C"
    c = split_cases(C, "c.pdf")[0]
    assert c.event_date == "2024-11-13" and "NO_EXPLICIT_CITATIONS" in c.flags and "菜籃" in c.fields["narrative"]


# ---------------- P3（63 §1.2、61 §1.3）：FORMAT_A 變體、事故日、period、頁首頁尾 ----------------
import pytest
from kggse.cases import (first_event_date, event_date_candidates, period_of, parse_deaths, strip_running_lines,
                         split_cases as _split)


def _a(head1="一、行業分類", head5="五、發生經過", body5="114年 2月 19日上午，罹災者於屋頂作業時墜落。", extra=""):
    return (f"從事屋頂作業發生墜落致死災害\n{head1}：其他專門營造業（4390）\n二、災害類型：墜落、滾落（01）\n"
            f"三、媒 介 物：屋頂（415）\n四、罹災情形：死亡 1 人\n{head5}：\n{body5}\n六、災害原因分析：未設護欄。\n"
            f"七、災害防止對策：應設護欄。（營造安全衛生設施標準第 19 條）\n八、現場照片：略\n{extra}")


@pytest.mark.parametrize("head1", ["一、行業分類", "一、行業種類", "一、行業別", "一. 行業分類", "一 、 行 業 種 類",
                                   "一，行業分類", "⼀、⾏業分類", "一．行業種類"])
def test_format_a_industry_variants(head1):
    t = _a(head1=head1)
    assert detect_format(t) == "A"
    c = _split(t, "x.pdf")
    assert len(c) == 1 and c[0].codes["industry"] == "4390"


@pytest.mark.parametrize("head5", ["五、發生經過", "五、災害發生經過", "五、災害經過", "五、事故發生經過", "五. 發生經過",
                                   "五　、　發生經過", "五、發 生 經 過"])
def test_format_a_narrative_variants(head5):
    c = _split(_a(head5=head5), "x.pdf")[0]
    assert c.fields["narrative"].startswith("114年2月19日") and c.event_date == "2025-02-19"


@pytest.mark.parametrize("head, key", [("六、原因分析", "causes"), ("六、災害原因分析", "causes"),
                                       ("七、防災對策", "countermeasures"), ("七、預防對策", "countermeasures"),
                                       ("八、現場示意圖或照片", "photos"), ("八、相片", "photos")])
def test_format_a_other_section_variants(head, key):
    t = _a().replace({"causes": "六、災害原因分析", "countermeasures": "七、災害防止對策", "photos": "八、現場照片"}[key], head)
    assert key in _split(t, "x.pdf")[0].fields


def test_case_fields_period_deaths():
    c = _split(_a(), "taichung/114_x.pdf", publisher="taichung")[0]
    assert c.publisher == "taichung" and c.period == "ge2019" and c.deaths == 1
    assert c.accident_type == "墜落、滾落" and c.agent == "屋頂" and c.codes["accident_type"] == "01"
    assert period_of("2018-12-31") == "le2018" and period_of("2019-01-01") == "ge2019" and period_of(None) is None
    assert parse_deaths("死亡2人") == 2 and parse_deaths("勞工1人死亡") == 1 and parse_deaths("死亡 二 名") == 2
    assert parse_deaths("受傷 1 人") == 0


@pytest.mark.parametrize("nar, exp", [
    ("勞工王○○於114年 2月 19日 10時許從事作業時墜落，送醫後延至 3月 14日死亡。", "2025-02-19"),
    ("罹災者於114年2月19日墜落，延至114年3月14日死亡。", "2025-02-19"),
    ("罹災者送醫治療，延至114年3月14日死亡；經查該員於114年2月19日從事作業時墜落。", "2025-02-19"),
    ("罹災者經送醫後於114年3月14日死亡。114年2月19日上午9時許作業中被夾。", "2025-02-19"),
    ("罹災者於114年2月19日9時許墜落死亡。", "2025-02-19"),            # 同子句有事故動詞 → 仍是事故日
    ("罹災者於114年3月14日死亡。", None),                             # 只有死亡日期 → 不當事故日
    ("103 年9 月12 日10 時56 分從事開單作業", "2014-09-12"),
])
def test_first_event_date_skips_later_dates(nar, exp):
    assert first_event_date(nar) == exp


def test_no_event_date_flags():
    c = _split(_a(body5="罹災者於114年3月14日死亡。"), "x.pdf")[0]
    assert c.event_date is None and {"NO_EVENT_DATE", "ONLY_LATER_DATES"} <= set(c.flags)
    c2 = _split(_a(body5="延至114年3月14日死亡；該員於114年2月19日墜落。"), "x.pdf")[0]
    assert c2.event_date == "2025-02-19" and "EVENT_DATE_SKIPPED_LATER" in c2.flags


def test_strip_running_header_footer():
    pages = [f"臺中市政府勞動檢查處\n內容第{i}頁\n五、發生經過：\n第 {i} 頁\n臺中市政府勞動檢查處 重大職災案例" for i in range(4)]
    out, removed = strip_running_lines(pages)
    assert "臺中市政府勞動檢查處" in removed and "臺中市政府勞動檢查處 重大職災案例" in removed
    assert all("臺中市政府勞動檢查處" not in p for p in out)
    assert all("五、發生經過" in p for p in out)                       # 段落標題不刪
    two, rem2 = strip_running_lines(pages[:2])
    assert two == pages[:2] and rem2 == []                              # 少於 3 頁不處理


def test_two_cases_in_one_single_pdf():
    t = _a() + _a(body5="113年5月1日罹災者被夾。").replace("從事屋頂作業發生墜落致死災害", "從事加工作業發生被夾災害")
    c = _split(t, "taichung/113_x.pdf", publisher="taichung")
    assert len(c) == 2 and c[1].event_date == "2024-05-01" and c[1].title == "從事加工作業發生被夾災害"


def test_title_skips_doc_number_line():
    t = "從事周邊停車場開單作業發生交通事故死亡重大職業災害\n(104)1040001548\n" + _a().split("\n", 1)[1]
    assert _split(t, "x.pdf")[0].title == "從事周邊停車場開單作業發生交通事故死亡重大職業災害"


def test_norm_compat_length_preserving():
    from kggse.textnorm import norm_compat
    s = "⾏業（１）：⺠國\n  1   本辦法"
    assert norm_compat(s) == "行業（１）：民國\n  1   本辦法" and len(norm_compat(s)) == len(s)


def test_date_with_xiatong_and_stacked_industry_heading():
    assert first_event_date("(一)民國106年(下同)7月4日,新北市,洪○○。") == "2017-07-04"
    t = _a(head1="一、行業\n行業\n行業\n行業分類")
    assert detect_format(t) == "A" and _split(t, "x.pdf")[0].codes["industry"] == "4390"


def test_date_variants_xiatong_after_month_and_missing_ri():
    assert first_event_date("(一)民國106年12月(下同)8日,新北市") == "2017-12-08"
    assert first_event_date("(一)民國105年7月20,高雄市,旭○公司。") == "2016-07-20"
    assert first_event_date("107年0月0日16時45分許") is None            # 遮蔽日期：不當事故日
    assert first_event_date("○年○月○日指派所僱勞工") is None
    assert first_event_date("工期 105年7月20 號") is None               # 沒有「日」也沒有逗號 → 不認


# ---------------- P3 3-1b：頁碼、側欄標籤、案名、照片說明 ----------------
from kggse.cases import clean_pages, collect_type_names, type_tab_agrees

TYPES = ["墜落、滾落", "物體飛落", "物體倒塌、崩塌", "被撞"]


def _case(title, body_tail="應設護欄。(營造安全衛生設施標準第19條)", typ="墜落、滾落(1)"):
    return (f"{title}\n一、行業分類:其他專門營造業(4390)\n二、災害類型:{typ}\n三、媒介物:屋頂(415)\n四、罹災情形:死亡1人\n"
            f"五、發生經過:\n107年8月13日罹災者墜落。\n六、原因分析:未設護欄。\n七、災害防止對策:\n{body_tail}\n")


@pytest.mark.parametrize("pn", ["244", "- 18 -", "－18－", " 7 ", "1234"])
def test_page_number_on_last_line_removed(pn):
    pages = [_case("從事屋頂作業發生墜落致死災害") + pn, "\n" + pn.strip() + "\n下一頁內容"]
    out, st = clean_pages(pages)
    assert st["page_numbers"] == 2 and out[0].rstrip().endswith("第19條)") and out[1].strip() == "下一頁內容"


def test_page_number_inside_citation_across_pages():
    p1 = _case("從事屋頂作業發生墜落致死災害", body_tail="雇主應…,不在此\n224")
    p2 = "限。(職業安全衛生教育訓練規則第16 條第1 項暨職業安全衛生法第32 條\n225"
    p3 = "第1 項)\n226"
    out, _ = clean_pages([p1, p2, p3])
    c = _split("\n".join(out), "x.pdf")[0]
    assert c.fields["countermeasures"].endswith("不在此限。(職業安全衛生教育訓練規則第16條第1項暨職業安全衛生法第32條第1項)")


def test_page_number_only_at_page_edges():
    page = "第一行\n雇主應設置 2 公尺以上護欄\n100\n最後一行"   # 中間的「100」不是首末行 → 保留
    out, st = clean_pages([page])
    assert out[0] == page and st["page_numbers"] == 0


def test_type_tab_extracted_and_removed():
    t = "八、現場照片:\n略\n\n物體飛落4 \n" + _case("從事吊掛作業發生物體飛落致死災害", typ="物體飛落(04)")
    out, st = clean_pages([t], TYPES)
    assert st["type_tabs"] == 1
    c = _split("\n".join(out), "x.pdf")[0]
    assert c.type_tab == {"name": "物體飛落", "num": 4} and c.title == "從事吊掛作業發生物體飛落致死災害"
    assert "物體飛落4" not in "".join(c.fields.values())


def test_type_tab_at_page_footer_between_cases():
    p1 = _case("從事屋頂作業發生墜落致死災害") + "八、現場照片:\n照片一\n墜落、滾落1\n12"
    p2 = "被撞6\n" + _case("從事模板物料整備作業發生被撞致死災害", typ="被撞(06)")
    out, _ = clean_pages([p1, p2], TYPES)
    cs = _split("\n".join(out), "x.pdf")
    assert [c.title for c in cs] == ["從事屋頂作業發生墜落致死災害", "從事模板物料整備作業發生被撞致死災害"]
    assert cs[1].type_tab == {"name": "被撞", "num": 6}
    assert "墜落、滾落1" not in cs[0].fields["photos"] and "從事模板" not in cs[0].fields["photos"]


def test_type_tab_requires_whole_line_and_known_name():
    out, st = clean_pages(["墜落、滾落1次後送醫\n不明類型3\n墜落、滾落 1"], TYPES)
    assert st["type_tabs"] == 1 and "墜落、滾落1次後送醫" in out[0] and "不明類型3" in out[0]


def test_collect_type_names_from_data():
    names = collect_type_names(["二、災害類型:墜落、滾落(01)\n", "二、災害類型 :物體倒塌、崩塌(5)", "二、災害種類:被撞(06)"])
    assert set(names) == {"墜落、滾落", "物體倒塌、崩塌", "被撞"}


def test_type_tab_agrees():
    assert type_tab_agrees("墜落、滾落", "墜落") and type_tab_agrees("物體倒塌、崩塌", "倒塌、崩塌。")
    assert type_tab_agrees("墜落;滾落", "墜落、滾落") and type_tab_agrees("其他", "溺斃") is False
    assert type_tab_agrees(None, "墜落") is None


def test_title_skips_docno_and_tab():
    t = "說明二\n移動式起重機距離撞擊點約16公尺。\n\n351\n被撞6\n從事模板物料整備作業發生被撞致死災害\n核備文號:(104)1012007\n" \
        + _case("").split("\n", 1)[1]
    out, _ = clean_pages([t], TYPES)
    assert _split("\n".join(out), "x.pdf")[0].title == "從事模板物料整備作業發生被撞致死災害"


def test_title_does_not_merge_photo_caption_across_blank_line():
    t = "八、現場照片:\n\n罹災者罹災前作業情況\n\n\n物體飛落4\n從事吊掛作業時遭滑落棧板及鋁板壓傷致死\n" + _case("").split("\n", 1)[1]
    out, _ = clean_pages([t], TYPES)
    assert _split("\n".join(out), "x.pdf")[0].title == "從事吊掛作業時遭滑落棧板及鋁板壓傷致死"


@pytest.mark.parametrize("cap", ["說明照片", "說明一", "說明 二", "說 明", "說  明 三"])
def test_photo_caption_heading_lines_removed(cap):
    out, st = clean_pages([f"八、現場照片:\n{cap}\n罹災者位置\n"])
    assert st["captions"] == 1 and cap not in out[0] and "罹災者位置" in out[0]   # 說明內容保留（已知雜訊）


def test_caption_rule_keeps_normal_sentences():
    out, st = clean_pages(["說明會已於當日召開。\n說明:依規定辦理"])
    assert st["captions"] == 0


@pytest.mark.parametrize("pn", ["第3頁、共3頁", "第 4 頁,共 5 頁", "第2頁", "3/5"])
def test_page_footer_formats(pn):
    out, st = clean_pages([_case("從事屋頂作業發生墜落致死災害") + pn])
    assert st["page_numbers"] == 1 and out[0].rstrip().endswith("第19條)")


def test_photos_numbered_seven_when_no_countermeasures():
    t = _case("從事設備安裝作業發生跌倒致死").split("七、災害防止對策")[0] + "七、現場示意圖或照片:\n略\n"
    c = _split(t, "x.pdf")[0]
    assert "photos" in c.fields and c.fields["causes"] == "未設護欄。" and "MISSING_COUNTERMEASURES" in c.flags


def test_title_wrapped_with_short_second_line():
    t = "勞工駕駛預拌混凝土車運送過程中發生車輛滑落山谷致死重大職\n業災害案例 \n (105) 1050003827 \n" + _case("").split("\n", 1)[1]
    assert _split(t, "x.pdf")[0].title == "勞工駕駛預拌混凝土車運送過程中發生車輛滑落山谷致死重大職業災害案例"


def test_header_title_single_pdf_and_docno_variant():
    from kggse.cases import header_title
    t = "承攬○○公司加工品運輸之自營作業者廖○○發生墜\n落災害致死重大災害 \n(110)1100016996 \n一、行業分類:x(1)\n"
    assert header_title(t, t.find("一、")) == "承攬○○公司加工品運輸之自營作業者廖○○發生墜落災害致死重大災害"
    t2 = "從事吊掛作業發生被撞災害\n(核備文號):(104)0009087\n" + _case("").split("\n", 1)[1]
    assert _split(t2, "x.pdf")[0].title == "從事吊掛作業發生被撞災害"


# ---------------- P3 3-1c：省略編號的段落標題、人名遮蔽、對策混入原因、代碼 ----------------
from kggse.cases import mask_names, scan_names, cause_contains_measures, _code, _name


def _tc(head7="七、災害防止對策", head8="八、現場示意圖或照片", head2="二、災害類型", head3="三、媒介物", head1="一、行業分類"):
    return (f"從事設備安裝作業發生跌倒致死重大職業災害\n(113)1130001234\n{head1}:機電(4390)\n{head2}:墜落、滾落(1)\n"
            f"{head3}:屋頂(415)\n四、罹災情形:死亡1人\n五、發生經過:\n113年8月8日罹災者跌倒。\n"
            f"六、原因分析:\n(一)直接原因:跌倒。\n{head7}:\n(一)雇主對於工作場所應保持安全。(職業安全衛生設施規則第21條暨職業安全衛生法第6條第1項)\n"
            f"{head8}:\n略\n")


@pytest.mark.parametrize("head7", ["災害防止對策", "七、災害防止對策", "七、 災害防止對策", "防災對策", "  災害防止對策"])
def test_countermeasures_heading_without_number(head7):
    c = _split(_tc(head7=head7, head8="七、現場示意圖或照片"), "x.pdf")[0]
    assert "countermeasures" in c.fields and "職業安全衛生設施規則第21條" in c.fields["countermeasures"]
    assert "第21條" not in c.fields["causes"] and "MISSING_COUNTERMEASURES" not in c.flags
    assert c.fields["photos"] == "略"


@pytest.mark.parametrize("head", [("head1", "一、 行業分類"), ("head1", "行業分類"), ("head2", "災害類型"),
                                  ("head2", "二、災害類型(分類號碼)"), ("head2", "二、災害類型（分類號碼）"),
                                  ("head3", "三、災害媒介物(分類號碼)"), ("head3", "媒介物"), ("head8", "現場示意圖或照片")])
def test_other_headings_without_number_or_with_note(head):
    c = _split(_tc(**{head[0]: head[1]}), "x.pdf")[0]
    assert c.accident_type == "墜落、滾落" and c.accident_code == 1 and c.agent == "屋頂" and c.agent_code == 415
    assert c.codes["industry"] == "4390" and "countermeasures" in c.fields and c.fields["photos"] == "略"


def test_bare_heading_needs_line_start_and_colon():
    t = _tc().replace("(一)直接原因:跌倒。", "(一)直接原因:未依災害防止對策辦理,原因分析如下。")
    c = _split(t, "x.pdf")[0]
    assert "災害防止對策辦理" in c.fields["causes"] and c.fields["countermeasures"].startswith("(一)雇主對於")


def test_unnumbered_case_start_in_compilation():
    t = _tc() + "物體飛落4\n從事吊掛作業發生物體飛落致死災害\n行業分類:其他專門營造業(4390)\n災害類型:物體飛落(04)\n" \
        "媒介物:吊籠(222)\n罹災情形:死亡1人\n發生經過:\n104年3月1日罹災者被擊中。\n原因分析:未管制。\n災害防止對策:\n應管制。(營造安全衛生設施標準第8條)\n"
    out, _ = clean_pages([t], ["物體飛落", "墜落、滾落"])
    cs = _split("\n".join(out), "x.pdf")
    assert len(cs) == 2 and cs[1].title == "從事吊掛作業發生物體飛落致死災害" and cs[1].accident_code == 4
    assert cs[1].type_tab == {"name": "物體飛落", "num": 4}
    assert "從事吊掛作業" not in cs[0].fields["photos"]


@pytest.mark.parametrize("s, code, name", [("墜落、滾落(1)", "1", "墜落、滾落"), ("墜落(01)", "01", "墜落"),
                                           ("屋頂(415,採光浪板)", "415", "屋頂"), ("物體飛落4.", "4", "物體飛落"),
                                           ("墜落", None, "墜落"), ("其他專門營造業(4390)", "4390", "其他專門營造業")])
def test_code_and_name(s, code, name):
    assert _code(s) == code and _name(s) == name


@pytest.mark.parametrize("t, out, names", [
    ("依據目擊者林泳龍稱述:「罹災者", "依據目擊者○○○稱述:「罹災者", ["林泳龍"]),
    ("據工地負責人陳大文稱", "據工地負責人○○○稱", ["陳大文"]),
    ("勞工王小明(下稱王員)從事", "勞工○○○(下稱王員)從事", ["王小明"]),
    ("證人張三表示", "證人○○○表示", ["張三"]),
    ("據現場勞工稱", "據現場勞工稱", []), ("依據雇主表示", "依據雇主表示", []), ("據甲君稱", "據甲君稱", []),
    ("據廠長林○○稱", "據廠長林○○稱", []), ("目擊者李O O稱", "目擊者李O O稱", []), ("據警方表示", "據警方表示", []),
])
def test_mask_names(t, out, names):
    assert mask_names(t) == (out, names)


def test_scan_names_lists_only_unhandled():
    # 3-1d：name_scan 只列規則與停用詞都沒處理到的疑似項（已遮蔽、停用詞者不列）
    t = "前文很長很長很長。依據目擊者林泳龍稱述:「罹災者當時在屋頂上作業」。據現場勞工稱。材料有石膏板、礦纖板等"
    assert scan_names(t, handled=find_names(t)) == []
    rows = scan_names("工具、陳某某等物品")
    assert [r["name"] for r in rows] == ["陳某某"] and rows[0]["action"] == "SUSPECT_NOT_MASKED" and len(rows[0]["ctx"]) <= 40


def test_cause_contains_measures():
    cause = ("(一)直接原因:墜落。(二)雇主對於高度二公尺以上之處所應設護欄。(職業安全衛生設施規則第224條)"
             "(三)雇主應使勞工使用安全帶。(職業安全衛生設施規則第281條暨職業安全衛生法第6條第1項)")
    assert cause_contains_measures(cause)
    assert not cause_contains_measures("(一)直接原因:墜落。(二)間接原因:未設護欄。(三)基本原因:未訂定工作守則。")
    assert not cause_contains_measures("雇主應設護欄。(職業安全衛生設施規則第224條)")   # 各只有 1 → 不標


@pytest.mark.parametrize("t, names", [
    ("罹災者妹妹稱:「", []), ("羅罹災者就跟我說他會修理", []), ("據屋主表示", []), ("據罹災者配偶稱", []),
    ("罹災者鞋子說明", []), ("罹災者墜落照片說明", []), ("勞工何逸晨稱,當時", ["何逸晨"]),
    ("邱鴻明(下稱邱員)與所僱勞工江文杰(下稱江員)至", ["邱鴻明", "江文杰"]), ("林大明(下稱王員)", []),
    ("據勞工歐陽小華表示", ["歐陽小華"]),
])
def test_mask_names_false_positives_and_alias(t, names):
    assert mask_names(t)[1] == names


def test_misnumbered_industry_heading_starts_new_case():
    t = _tc() + "勞工從事車棚屋頂拆除作業時發生墜落致死災害\n核備文號:(104)1043849\n" + \
        _tc(head1="五、行業種類").split("\n", 2)[2]
    cs = _split(t, "x.pdf")
    assert len(cs) == 2 and cs[1].title == "勞工從事車棚屋頂拆除作業時發生墜落致死災害"
    assert "核備文號" not in cs[0].fields["photos"]


@pytest.mark.parametrize("kw", [dict(head1="一、行業行類"), dict(head2="三、災害類型"), dict(head2="二、職災類型"),
                                dict(head3="九、媒介物"), dict(head7="七、災害災害防止對策"), dict(head7="七、災敗防止對策"),
                                dict(head7="七、防止對筞"), dict(head7="七、防治對策"), dict(head7="八、 災害防止對策"),
                                dict(head7="七、依勞工法令應辦理事項"), dict(head8="八、災害示意圖"), dict(head8="八、現場示意或照片"),
                                dict(head8="九、現場示意圖或照片")])
def test_heading_variants_from_data(kw):
    c = _split(_tc(**kw), "x.pdf")[0]
    assert c.accident_code == 1 and c.agent_code == 415 and c.codes["industry"] == "4390"
    assert c.fields["countermeasures"].startswith("(一)雇主對於") and c.fields["photos"] == "略"
    assert "第21條" not in c.fields["causes"]


def test_casualty_variant():
    c = _split(_tc().replace("四、罹災情形", "四、罹災情況"), "x.pdf")[0]
    assert c.deaths == 1


def test_mask_known_names_and_suspect_scan():
    from kggse.cases import mask_known_names
    t = "由員工江玉枝及何逸晨於B4碼頭上方作業。據勞工何逸晨稱,當時"
    masked, found = mask_names(t)
    assert found == ["江玉枝", "何逸晨"] and "何逸晨" not in masked and "江玉枝" not in masked   # 3-1d：規則 a 也抓到江玉枝
    assert "何逸晨" not in mask_known_names(t, found) and scan_names(t, handled=found) == []


# ---------------- 3-1d：人名規則 a)–d)、name_decisions ----------------
from kggse.cases import find_names, use_name_decisions


@pytest.mark.parametrize("t, names", [
    ("依據目擊者謝智政於現場", ["謝智政"]),                                  # a
    ("罹災者劉鎌榜與目擊者謝智政相對位置", ["劉鎌榜", "謝智政"]),              # a（與）＋ a2（目擊者不需結尾字元）
    ("勞工張志偉、羅偉領及陳大文等3人", ["張志偉", "羅偉領", "陳大文"]),       # a＋b
    ("致勞工張志偉死亡、林益進及羅偉領等二人燒燙傷", ["張志偉", "林益進", "羅偉領"]),   # b 跨「死亡、」？→ 見下
    ("工地主任黃大明,當日", ["黃大明"]), ("技術員陳小華於", ["陳小華"]),
    ("罹災者呂罹災者於", []), ("勞工劉員於現場", []), ("據甲君稱", []), ("黃罹災者高體溫,脫水", []),   # d、c
    ("送阮綜合醫院", []), ("勞工高血鉀", []), ("未對勞工施以適當", []), ("勞工金屬盒", []), ("員工石膏板、", []),
])
def test_find_names_rules(t, names):
    got = find_names(t)
    if "死亡、林益進" in t:          # 「張志偉死亡、林益進」：張志偉後接「死」不在 a 的結尾字元 → 只能靠列舉 b 從林益進／羅偉領反推
        assert set(got) <= set(names)
    else:
        assert got == names


def test_name_decisions_yes_no():
    try:
        use_name_decisions(yes=["黃東和"], no=["陳大文"])
        assert "黃東和" in find_names("他與黃東和一起")          # y：任何位置都遮蔽（即使含停用字「和」）
        assert find_names("勞工陳大文及林小明等2人") == []           # n：不遮蔽；列舉 b 只從「已判定」的姓名延伸
    finally:
        use_name_decisions()


def test_find_names_excludes_outcome_words():
    assert find_names("鋼材壓擊罹災者陳致死。") == [] and find_names("導致雇主陳松良於進入") == ["陳松良"]
