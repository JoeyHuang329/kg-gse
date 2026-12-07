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
