from kggse.textnorm import norm_text, count_compat, compat_chars, load_fold, use_fold, BUILTIN_FOLD


def test_kangxi_and_compat_ideograph_nfkc():
    # ⼀ U+2F00、⼈ U+2F08 康熙部首；﨑 U+FA11 是相容表意字但 NFKC 不變 → 只驗證康熙與 U+F900 區的一般情況
    assert norm_text("⼀、⾏業分類") == "一、行業分類"
    assert norm_text("⼈") == "人"
    assert norm_text("豈") == "豈"          # U+F900 → U+8C48


def test_radical_supplement_fold():
    assert norm_text("中華⺠國") == "中華民國"       # U+2EA0 沒有 NFKC 對應，靠折疊表
    assert norm_text("⻘年") == "青年"


def test_fullwidth_digits_brackets_and_spaces():
    assert norm_text("第１２條（設施）") == "第12條(設施)"
    assert norm_text("114年　2月  19日") == "114年 2月 19日"
    assert norm_text("a\nb") == "a\nb"           # 不動換行


def test_idempotent():
    for s in ["⼀、⾏業分類：未分類其他資訊供應服務業(6399)", "中華⺠國１０３年　９月", "", "第\n1 項"]:
        once = norm_text(s)
        assert norm_text(once) == once


def test_count_compat():
    c = count_compat("⼀⼈⺠豈一")
    assert c == {"kangxi": 2, "radical_supp": 1, "compat_ideo": 1}
    assert compat_chars("⼀⼀⺠") == {"⼀": 2, "⺠": 1}


def test_fold_file(tmp_path):
    f = tmp_path / "compat_chars.json"
    f.write_text('{"fold": {"⺮": "竹"}}', encoding="utf-8")
    t = load_fold(f)
    assert t["⺮"] == "竹" and t["⺠"] == "民"
    try:
        use_fold(t)
        assert norm_text("⺮") == "竹"
    finally:
        use_fold()
    assert load_fold(tmp_path / "missing.json") == BUILTIN_FOLD
