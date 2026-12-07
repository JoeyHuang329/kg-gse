"""make_splits 的純函式：遮蔽、去重文字、界線、分層排序（合成資料）。"""
import importlib.util, random
from pathlib import Path

spec = importlib.util.spec_from_file_location("make_splits", Path(__file__).resolve().parents[1] / "scripts" / "make_splits.py")
ms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ms)


def test_mask_citations_removes_brackets_and_masks_residual():
    t = ms.mask_citations("未設護欄(職業安全衛生設施規則第224條第1項)，違反第二百二十四條及第21條之1規定。", "〔條號〕")
    assert "224" not in t and "(" not in t and t.count("〔條號〕") == 2


def test_dedup_text_ignores_deidentification_style():
    a = {"narrative": "民國106年10月26日,勞工劉罹災者從事檢修", "cause": "(一)未停止運轉。"}
    b = {"narrative": "106年10月26日,勞工劉○○從事檢修", "cause": "一.未停止運轉。"}
    assert ms.dedup_text(a) == ms.dedup_text(b)


def test_dedup_merges_cross_source_and_keeps_more_complete():
    base = {"event_date": "2017-10-26", "accident_type": "物體飛落", "deaths": 1, "narrative": "勞工從事氣壓衝床耐壓管漏氣檢修作業時未停止運轉" * 3,
            "cause": "直接原因被擊中", "labels": {"gold_specific": ["x"]}, "included": True}
    a = {**base, "case_id": "osha-1", "source": "osha", "title": "t"}
    b = {**base, "case_id": "taichung-1", "source": "taichung", "title": "t", "industry": "金屬鍛造業"}
    groups, uf, review, _ = ms.dedup([a, b], 0.8, (0.5, 0.8))
    (mem,) = groups.values()
    assert len(mem) == 2 and sorted(mem, key=ms.keep_key)[0]["case_id"] == "taichung-1"     # 欄位較完整


def test_choose_boundaries_on_years():
    by_year = {2014: 100, 2015: 300, 2016: 300, 2017: 250, 2018: 250, 2019: 120}
    ty, vy, _ = ms.choose_boundaries(by_year, sum(by_year.values()), (0.25, 0.30), (0.15, 0.20))
    assert ty == 2018 and vy == 2017


def test_sample_t3_prefix_has_min_ge2019():
    rnd = random.Random(0)
    test = [{"case_id": f"c{i}", "period": "ge2019" if i < 120 else "le2018",
             "accident_type": rnd.choice(["墜落", "感電", "被夾"])} for i in range(370)]
    order, info = ms.sample_t3(test, 150, 60, 30, 20261127)
    assert len(order) == 150 and len({c["case_id"] for c in order}) == 150
    assert sum(1 for c in order[:60] if c["period"] == "ge2019") >= 30
