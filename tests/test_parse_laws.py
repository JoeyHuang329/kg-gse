"""parse_laws 階段的小型端對端測試：合成 PDF（內建 CJK 字型）→ 版本 JSON、附表 JSON（含 by_content 分類）、續跑、報告。"""
import json
import pytest

pymupdf = pytest.importorskip("pymupdf")

from kggse.appendix import classify_appendix_ex, is_number_only_title
from kggse.stages import parse_laws as PL
from kggse.stages.law_parse_report import write_report, write_spot_check


def _put(page, x, y, t, size=10):
    page.insert_text((x, y), t, fontname="china-t", fontsize=size)


def make_law_pdf(path):
    doc = pymupdf.open()
    page = doc.new_page()
    _put(page, 47, 110, "歷史法規所有條文"); _put(page, 47, 142, "法規名稱：合成安全標準")
    _put(page, 47, 163, "修正日期：民國 103 年 12 月 30 日")
    _put(page, 80, 190, "第 一 章 總則")
    _put(page, 95, 209, "第 1 條"); _put(page, 95, 262, "第 2 條"); _put(page, 95, 320, "第 3 條")
    _put(page, 191, 209, "本標準依職業安全衛生法訂定之。")
    _put(page, 191, 262, "雇主應設置護欄。"); _put(page, 173, 262, "1")
    _put(page, 191, 290, "前項護欄高度不得低於九十公分。"); _put(page, 173, 290, "2")
    _put(page, 191, 320, "挫曲係數依附表一規定。")
    _put(page, 24, 26, "2026/11/28 晚上11:28"); _put(page, 24, 827, "https://law.moj.gov.tw/LawClass/LawOldVer.aspx")
    doc.save(str(path))


def make_appendix_pdf(path):
    doc = pymupdf.open()
    page = doc.new_page()
    _put(page, 72, 80, "附表一", 12); _put(page, 72, 100, "挫曲係數", 12)
    for i, row in enumerate([["λ", "ω"], ["20", "1.00"], ["30", "1.04"]]):
        for j, t in enumerate(row):
            r = pymupdf.Rect(72 + j * 80, 120 + i * 24, 72 + (j + 1) * 80, 120 + (i + 1) * 24)
            page.draw_rect(r)
            _put(page, r.x0 + 6, r.y1 - 8, t)
    doc.save(str(path))


def make_blank_appendix_pdf(path):
    doc = pymupdf.open()
    doc.new_page()          # 沒有文字層、也沒有表 → SCANNED
    doc.save(str(path))


@pytest.fixture()
def workspace(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    make_law_pdf(raw / "合成安全標準_103年修正.pdf")
    make_appendix_pdf(raw / "合成安全標準_附表一.PDF")
    make_blank_appendix_pdf(raw / "合成安全標準_附表二.PDF")
    cfg = {"raw_laws": str(raw), "interim": str(tmp_path / "interim"), "law_classes": "configs/law_classes.yaml"}
    return cfg, raw, tmp_path


def test_classify_appendix_ex_paths():
    assert is_number_only_title("附表十二") and is_number_only_title("附表二十五之一") and is_number_only_title("附表")
    assert not is_number_only_title("附表一有機溶劑")
    assert classify_appendix_ex("附表一有機溶劑") == ("list", "by_filename")
    # 標題只有編號 → 內文（空白移除後）
    assert classify_appendix_ex("附表三", "一、降伏點245 牛頓 挫 曲 係 數") == ("lookup", "by_content")
    # 標題有說明但沒命中規則 → 內文
    assert classify_appendix_ex("附表九配橫型堆高機", "附表九 配衡型堆高機 V：最高速度（km/h） X-Y：平台之傾斜軸") == ("figure", "by_content")
    # 沒有線索 → unresolved；附圖檔名即說明
    assert classify_appendix_ex("附表一", "") == ("other", "unresolved")
    assert classify_appendix_ex("附圖", "") == ("figure", "by_filename")
    # 無表、非掃描、內文只有標題的短檔＝向量圖
    assert classify_appendix_ex("附表十二窄道式堆高機", "附表十二 窄道式堆高機", n_tables=0, scanned=False) == ("figure", "by_content")
    assert classify_appendix_ex("附表十二窄道式堆高機", "", n_tables=0, scanned=True) == ("other", "unresolved")
    # 「附表九一般體格…」不可把「一般」的「一」吃進編號
    m = PL.APPX_NO_RE.match("附表九一般體格、健康檢查項目表")
    assert m.group("label") + m.group("no") == "附表九"
    assert PL.APPX_NO_RE.match("附表二十五之一").group("no") == "二十五之一"


def test_end_to_end(workspace):
    cfg, raw, tmp = workspace
    stats = PL.run(cfg, workers=2)
    assert stats["errors"] == [] and stats["law_pdfs"] == 1 and stats["appendix_pdfs"] == 2
    laws = tmp / "interim" / "laws"
    f = laws / "合成安全標準@2014-12-30.json"          # 版本 ID = 正規名@effective_from（manifest 空 → 表頭日期）
    d = json.loads(f.read_text(encoding="utf-8"))
    assert d["version_id"] == "合成安全標準@2014-12-30" and d["layout"] == "COLUMNS"
    assert "EFFECTIVE_DATE_ASSUMED" in d["flags"] and "MANIFEST_MISSING" in d["flags"]
    assert d["amended_on"] == "2014-12-30" and d["source_sha256"] and d["n_articles"] == 3
    assert d["numbering"]["gaps"] == [] and d["check_version"] == []
    a2 = next(a for a in d["articles"] if a["key"] == "a2")
    assert a2["node_id"] == "合成安全標準@2014-12-30/a2" and a2["page"] == 1
    assert [p["id"] for p in a2["paragraphs"]] == ["p1", "p2"]
    assert any(n["dim"] == "length" and abs(n["value"] - 0.9) < 1e-9 for n in a2["numbers"])
    a3 = next(a for a in d["articles"] if a["key"] == "a3")
    assert a3["appendix_tokens"] == ["附表一"] and a3["chapter"].startswith("第一章")

    ap = json.loads((tmp / "interim" / "appendix" / "合成安全標準__附表一.json").read_text(encoding="utf-8"))
    assert ap["kind"] == "lookup" and ap["kind_basis"] == "by_content" and ap["title_number_only"]
    assert ap["bound_version"] == d["version_id"] and ap["appendix_id"] == d["version_id"] + "/appendix/附表一"
    assert "APPENDIX_VERSION_ASSUMED" in ap["flags"] and ap["cited_by_latest"] == ["a3"]
    assert ap["tables"][0]["rows"][1] == ["20", "1.00"] and not ap["scanned"]
    blank = json.loads((tmp / "interim" / "appendix" / "合成安全標準__附表二.json").read_text(encoding="utf-8"))
    assert blank["scanned"] and blank["kind"] == "other" and blank["kind_basis"] == "unresolved"
    assert "NOT_CITED_BY_LATEST_VERSION" in blank["flags"]
    csv_text = (tmp / "interim" / "appendix" / "appendix_types.csv").read_text(encoding="utf-8-sig")
    assert "lookup" in csv_text and "by_content" in csv_text

    # 續跑：第二次不應重寫版本 JSON
    before = f.stat().st_mtime_ns
    PL.run(cfg, workers=2)
    assert f.stat().st_mtime_ns == before
    # --force 會重寫；--only 只動符合的檔
    PL.run(cfg, force=True, only="附表二", workers=2)
    assert f.stat().st_mtime_ns == before

    # 報告與抽樣可產生
    rp = write_report(cfg, stats)
    text = rp.read_text(encoding="utf-8")
    assert "by_content" in text and "合成安全標準 | 1 | 2014-12-30(3)" in text and "仍為 other（1）" in text
    sp = write_spot_check(cfg, 20261129)
    assert "來源 PDF" in sp.read_text(encoding="utf-8")
    assert (tmp / "interim" / "laws" / "manifest_fixes.md").exists()


def test_manifest_overrides_header_date(workspace):
    cfg, raw, tmp = workspace
    (raw / "manifest_laws.csv").write_text(
        "file,law_name,doc_type,amended_on,effective_from,appendix_of,renamed_from,source_url,downloaded_on,sha256,notes\n"
        "# 範例列\n"
        "合成安全標準_103年修正.pdf,合成安全標準,law_text,2014-12-30,2015-01-01,,,,,,\n", encoding="utf-8")
    PL.run(cfg, workers=2)
    d = json.loads((tmp / "interim" / "laws" / "合成安全標準@2015-01-01.json").read_text(encoding="utf-8"))
    assert d["effective_from"] == "2015-01-01" and d["effective_from_source"] == "manifest.effective_from"
    assert "MANIFEST_MISSING" not in d["flags"] and "EFFECTIVE_DATE_ASSUMED" not in d["flags"]


def test_resolve_law_name():
    al = {"某規則之認可及管理": "某規則之認可及管理規則"}
    assert PL.resolve_law_name("某規則之認可及管理", "某規則之認可及管理規則", al) == ("某規則之認可及管理規則", ["NAME_TRUNCATED_FILENAME"])
    assert PL.resolve_law_name("甲辦法", "甲辦法施行細則", {}) == ("甲辦法施行細則", ["NAME_TRUNCATED_FILENAME"])
    assert PL.resolve_law_name("船舶清艙解體職業安全規則", "船舶清艙解體勞工安全規則", {}) == ("船舶清艙解體職業安全規則", ["NAME_DIFFERS_FILE_VS_HEADER"])
    assert PL.resolve_law_name("甲辦法", "甲辦法", {}) == ("甲辦法", [])
