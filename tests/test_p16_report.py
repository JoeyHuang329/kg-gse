"""報告工具（P16-0；76 §3）的單元測試：數字一致性檢查、報告不含內部代號、引用編號與參考文獻一致。"""
from __future__ import annotations
import re, sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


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


def test_report_has_no_internal_codes():
    f = ROOT / "report" / "report_tanet.md"
    if not f.exists():
        pytest.skip("報告尚未建立")
    t = f.read_text(encoding="utf-8")
    import re
    for pat in (r"\bCC-\d", r"\bV-\d", r"\bW-\d", r"run_id", r"test_t3", r"_p2\b", r"test_rest_218", r"val_tune"):
        assert not re.search(pat, t), pat


def test_report_citations_numbered_in_order_and_listed():
    f = ROOT / "report" / "report_tanet.md"
    if not f.exists():
        pytest.skip("報告尚未建立")
    t = f.read_text(encoding="utf-8")
    body, refs = t.split("# 參考文獻", 1)
    cited = [int(x) for x in re.findall(r"\[(\d+)\]", body)]
    first = []
    for n in cited:
        if n not in first:
            first.append(n)
    assert first == list(range(1, len(first) + 1))                      # 依第一次引用的順序編號、連續
    listed = [int(x) for x in re.findall(r"^\[(\d+)\]", refs, flags=re.M)]
    assert listed == first                                               # 每一筆都被引用、沒有多餘


def test_report_math_uses_left_right_not_big():
    """83 §3：\\Big 轉成 Word 公式時括號配對會錯 → 一律用 \\left … \\right。"""
    f = ROOT / "report" / "report_tanet.md"
    if not f.exists():
        pytest.skip("報告尚未建立")
    t = f.read_text(encoding="utf-8")
    assert not re.search(r"\\[Bb]ig+[lr]?[\[\(\{\|\]\)\}\\]", t)
    assert "測試只執行一次" not in t
    assert not re.search(r"[\w.]+@[\w.]+\.\w+", t)                        # 不放 email（正式 docx 由使用者填）
