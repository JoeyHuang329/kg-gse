from kggse.versions import VersionRegistry, VersionInfo
from kggse.version_align import align_versions, concept_ids

def test_version_at_and_gaps():
    reg = VersionRegistry()
    for d in ["2014-07-03", "2019-05-15", "2026-03-01"]:
        reg.add(VersionInfo("示範法", d))
    assert reg.version_at("示範法", "2018-01-01").effective_from == "2014-07-03"
    assert reg.version_at("示範法", "2019-05-15").effective_from == "2019-05-15"
    assert reg.version_at("示範法", "2013-01-01") is None
    assert reg.coverage_gaps("示範法", ["2013-05-01", "2020-01-01"]) == ["2013-05-01"]
    v = reg.version_at("示範法", "2020-01-01")
    assert reg.interval(v) == ("2019-05-15", "2026-03-01")

OLD = {"a5": "雇主對左列事項應有符合標準之必要安全衛生設備：一、防止機械、器具、設備等引起之危害。二、防止爆炸性、發火性等物質引起之危害。",
       "a6": "雇主不得使勞工從事高溫度、異常氣壓、高架作業等有危害健康之虞之作業。",
       "a7": "本法所稱主管機關在中央為行政院勞工委員會。"}
NEW = {"a6": "雇主對下列事項應有符合規定之必要安全衛生設備及措施：一、防止機械、設備或器具等引起之危害。二、防止爆炸性或發火性等物質引起之危害。",
       "a7": "雇主不得使勞工從事高溫度、異常氣壓、高架作業等有危害健康之虞之作業，並應減少工作時間。",
       "a3": "本法所稱主管機關在中央為勞動部；在直轄市為直轄市政府。",
       "a6-1": "雇主應依職業災害之風險實施風險評估並採取預防措施，並保存紀錄三年。"}

def test_align_renumber_and_added():
    rows = {(r.old_key, r.new_key): r.kind for r in align_versions(OLD, NEW)}
    assert rows[("a5", "a6")] == "RENUMBERED"
    assert rows[("a6", "a7")] == "RENUMBERED"
    assert rows[("a7", "a3")] == "RENUMBERED"
    assert rows[(None, "a6-1")] == "ADDED"

def test_concept_ids_follow_renumbering():
    rows = align_versions(OLD, NEW)
    m = concept_ids([rows], list(OLD), "職安法")
    assert m[1]["a6"] == m[0]["a5"] and m[1]["a6-1"] not in m[0].values()


def test_split_merge_also_field():
    old = {"a1": "雇主應設置護欄及安全網，並定期檢查護欄及安全網之狀況，保存紀錄三年。"}
    new = {"a1": "雇主應設置護欄及安全網，並定期檢查護欄及安全網之狀況。",
           "a2": "雇主應定期檢查護欄及安全網之狀況，並保存紀錄三年。"}
    rows = align_versions(old, new, tau=0.35, split_tau=0.3)
    sp = [r for r in rows if r.kind == "SPLIT"]
    assert sp and sp[0].old_key == "a1" and sp[0].also == "a1" and sp[0].new_key == "a2"
