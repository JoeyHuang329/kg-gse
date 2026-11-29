import json
from kggse.citation_verify import ArticleMatcher
from kggse.linking import ContentLinker, ArticleMeta
from kggse.pacs import parse_record, to_public_row
from kggse.join import join_frame_penalties, norm_org
from kggse.appendix import classify_appendix

V = "設施規則@2019-01-01"; W = "營造標準@2021-01-01"; OLD = "設施規則@2014-07-03"
TEXTS = {V: {"a281": "雇主對於在高度二公尺以上之高處作業，勞工有墜落之虞者，應使勞工確實使用安全帶、安全帽及其他必要之防護具。",
             "a224": "雇主對於高度在二公尺以上之工作場所邊緣及開口部分，勞工有遭受墜落危險之虞者，應設有適當強度之護欄、護蓋等防護設備。"},
         W: {"a11-1": "雇主對於進入營繕工程工作場所作業人員，應提供適當安全帽，並使其正確戴用。",
             "a48": "雇主使勞工於高度二公尺以上施工架上從事作業時，工作臺寬度應在四十公分以上並舖滿密接之踏板。",
             "a49": "雇主使勞工於高度二公尺以上施工架上從事作業時，工作臺寬度應在六十公分以上。"},
         OLD: {"a281": "舊版條文：雇主對於鍋爐房應設置出入口。"}}

def make():
    m = ArticleMatcher(TEXTS)
    meta = ContentLinker.build_meta(TEXTS, law_of_vid=lambda v: v.split("@")[0])
    return ContentLinker(m, meta)

def test_numbers_break_ties_between_near_duplicate_articles():
    L = make()
    r = L.link("對於勞工於2公尺以上施工架上從事作業時，工作臺寬度未在40公分以上", [V, W])
    assert r.best == (W, "a48") and r.ranked[0][3]["num"] > r.ranked[1][3].get("num", 0)

def test_only_versions_in_force_and_name_consistency():
    L = make()
    r = L.link("未使勞工確實使用安全帶", [V, W], law_hint={"設施規則"})
    assert r.best == (V, "a281") and r.name_consistent is True
    r2 = L.link("對於進入營繕工程工作場所作業人員，未提供適當安全帽並使其正確戴用", [V, W], law_hint={"設施規則"})
    assert r2.best == (W, "a11-1") and r2.name_consistent is False   # 名稱提示錯了，但內容仍連到正確條文
    assert all(x[0] != OLD for x in L.link("鍋爐房出入口", [V, W]).ranked)

def test_pacs_record_normalization():
    rec = {"序號": 67, "事業單位統一編號": "28910199 ", "事業單位": "山林重工有限公司", "行業別": "C製造業(其他通用機械設備製造業)",
           "災害類型": "爆炸", "罹災人數（數量）": 1, "業主": "", "業主統一編號": "G220435455", "工程名稱": "", "場所（肇災處）": "苗栗縣銅鑼鄉",
           "縣市": "2271", "地址": "", "勞動檢查機構": "中區職業安全衛生中心", "年度": "2026", "發生日期": "20260213", "agencyCode": "02"}
    c = parse_record(rec)
    assert c.org_name == "山林重工有限公司" and c.org_ban == "28910199" and c.owner_ban is None
    assert c.event_date == "2026-02-13" and c.industry_code == "C" and c.industry_minor == "其他通用機械設備製造業"
    assert "PERSON_ID_LIKE_REMOVED" in c.flags and "COMPAT_IDEOGRAPH_NORMALIZED" in c.flags
    pub = to_public_row(c)
    assert "org_name" not in pub and "owner_ban" not in pub and "G220435455" not in json.dumps(pub, ensure_ascii=False)
    assert "肇災處：苗栗縣銅鑼鄉" in c.x_meta() and "山林" not in c.x_meta()

def test_join_frame_penalty():
    frame = [{"frame_id": "f1", "org_name": "三通裝卸股份有限公司", "event_date": "2026-03-01", "county": "高雄市", "site_text": "碼頭"},
             {"frame_id": "f2", "org_name": "林○○(即興豐昌企業社)", "event_date": "2026-07-09", "county": "宜蘭縣"},
             {"frame_id": "f3", "org_name": "不存在公司", "event_date": "2026-01-01"}]
    pens = [{"pen_id": "p1", "org_name": "三通裝卸股份有限公司(張○○)", "decision_date": "115/10/28", "county": "高雄市", "place": "碼頭", "doc_no": "X1"},
            {"pen_id": "p2", "org_name": "三通裝卸股份有限公司(張○○)", "decision_date": "115/10/28", "county": "高雄市", "place": "碼頭", "doc_no": "X1"},
            {"pen_id": "p3", "org_name": "三通裝卸股份有限公司", "decision_date": "110/01/01", "county": "高雄市", "doc_no": "OLD"}]
    res = {r.frame_id: r for r in join_frame_penalties(frame, pens)}
    assert res["f1"].status == "MATCHED" and set(res["f1"].penalty_ids) == {"p1", "p2"}   # 處分早於事故的 p3 被排除
    assert res["f2"].status == "MASKED_NO_NAME" and res["f3"].status == "UNMATCHED"
    assert norm_org("三通裝卸股份有限公司(張秀昭)") == "三通裝卸"

def test_appendix_kinds_from_real_titles():
    assert classify_appendix("附表一挫曲係數") == "lookup"
    assert classify_appendix("附表一空氣中有害物容許濃度") == "threshold"
    assert classify_appendix("附表一有機溶劑") == "list"
    assert classify_appendix("附表八作業環境監測機構認可申請書") == "form"
    assert classify_appendix("附表十二特殊作業安全衛生教育訓練課程與時數") == "curriculum"
    assert classify_appendix("附表一事業之分類") == "classification"
    assert classify_appendix("附表三", "一、降伏點245牛頓／平方公厘以下之鋼材 λ 0 1 2 挫曲係數") == "lookup"
