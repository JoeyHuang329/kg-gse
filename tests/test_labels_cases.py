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
