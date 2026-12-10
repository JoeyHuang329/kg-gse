"""報告工具（P16-0；76 §3）的單元測試：數字一致性檢查、報告不含內部代號、引用編號與參考文獻一致。"""
from __future__ import annotations
import re, sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tools"))


# ---- 報告數字檢查 ----
def test_check_report_numbers_extract_and_match(tmp_path):
    import check_report_numbers as C
    rep = tmp_path / "r.md"
    rep.write_text("---\ntitle: x\nabstract: |\n  {{待填 0.999}}\n---\n# 1.2 標題\n"
                   "ex-F1 為 0.561，比 0.5114 高；一致 99.7%；11/15 可辯護；共 1,245 案；Sonnet 5.5；不存在 0.12345。\n"
                   "$$x=0.777$$\n# 參考文獻\n[1] vol. 0.888\n", encoding="utf-8")
    nums = [t for _, t, _ in C.report_numbers(rep.read_text(encoding="utf-8"))]
    assert nums == ["0.561", "0.5114", "99.7%", "11/15", "1,245", "0.12345"]
    src = tmp_path / "s.md"
    src.write_text("| a | 0.56112 | 0.997 | 11/15 | 1245 |\n", encoding="utf-8")
    S = C.Sources([src])
    assert S.find("0.561")[0] == "四捨五入" and S.find("99.7%")[0] == "精確"
    assert S.find("11/15")[0] == "精確" and S.find("1,245")[0] == "精確"
    assert S.find("0.5114")[0] == "找不到" and S.find("0.12345")[0] == "找不到"


def test_check_report_numbers_multiline_aligned_block_closes():
    """P16-5：多行 $$\\begin{aligned} … \\end{aligned}$$ 之後的數字仍要檢查（P16-4 起曾整段漏掉）。"""
    import check_report_numbers as C
    t = "前 0.111\n\n$$\\begin{aligned}\nx &= 0.222\\\\\ny &= 3.5\n\\end{aligned}$$\n\n後 0.333\n"
    assert [n for _, n, _ in C.report_numbers(t)] == ["0.111", "0.333"]


def test_check_report_numbers_skips_section_cross_refs():
    """P16-7：「（7.7）」是節的交叉引用，不是數據；不是節號的 (0.120) 照常檢查。"""
    import check_report_numbers as C
    t = "# 7. 結果\n\n## 7.7 錯誤分析\n\n召回 0.120（7.7）；比例 (0.250)；另見 7.7 節的 0.9。\n"
    assert [n for _, n, _ in C.report_numbers(t)] == ["0.120", "0.250", "7.7", "0.9"]


def test_report_has_no_internal_codes():
    f = ROOT / "report" / "report_tanet.md"
    if not f.exists():
        pytest.skip("報告尚未建立")
    t = f.read_text(encoding="utf-8")
    import re
    for pat in (r"\bCC-\d", r"\bV-\d", r"\bW-\d", r"run_id", r"test_t3", r"_p2\b", r"test_rest_218", r"val_tune"):
        assert not re.search(pat, t), pat


def test_report_citations_numbered_in_order_and_listed():
    """85 §3：依首次引用順序編號，內文引用與文獻清單一一對應（tools/check_refs.py）。"""
    f = ROOT / "report" / "report_tanet.md"
    if not f.exists():
        pytest.skip("報告尚未建立")
    import check_refs as R
    assert R.check(f.read_text(encoding="utf-8")) == []


def test_check_refs_tool_detects_and_renumbers():
    import check_refs as R
    md = ("# 1\nA [2]，B [1]、[Q2B]；範圍 [3]–[4]。\n\n# 參考文獻\n\n[1] one\n\n[2] two\n\n[3] three\n\n"
          "[4] four\n\n[Q2B] q\n\n[9] unused\n\n# 附錄\n表 [95% CI] 不是引用。\n")
    probs = R.check(md)
    assert any("1..n" in p for p in probs) and any("[9]" in p for p in probs)
    with pytest.raises(ValueError):                                       # 未被引用的 [9] 不能默默丟掉
        R.renumber(md)
    md2, mapping = R.renumber(md.replace("[9] unused\n\n", ""))
    assert mapping == {2: 1, 1: 2, "Q2B": 3, 3: 4, 4: 5}
    assert "A [1]，B [2]、[3]；範圍 [4]–[5]。" in md2
    assert "[1] two\n\n[2] one\n\n[3] q\n\n[4] three\n\n[5] four\n\n# 附錄" in md2
    assert R.check(md2) == []


def test_report_math_uses_left_right_not_big():
    """83 §3：\\Big 轉成 Word 公式時括號配對會錯 → 一律用 \\left … \\right。"""
    f = ROOT / "report" / "report_tanet.md"
    if not f.exists():
        pytest.skip("報告尚未建立")
    t = f.read_text(encoding="utf-8")
    assert not re.search(r"\\[Bb]ig+[lr]?[\[\(\{\|\]\)\}\\]", t)
    assert "測試只執行一次" not in t
    # email 只允許出現在第 1 個隸屬單位的聯絡信箱（85 §0 第 1 項，研究者 12/10 決定公開）
    mails = re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", t)
    assert len(mails) <= 1
    if mails:
        line = next(l for l in t.splitlines() if mails[0] in l)
        assert line.strip().startswith('- "1 ')
