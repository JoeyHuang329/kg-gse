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
