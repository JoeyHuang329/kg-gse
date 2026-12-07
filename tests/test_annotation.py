"""人工核對檔：已填判定不被重跑覆蓋；舊欄名對應；annotation_exceptions 已存在就不動。"""
from kggse.annotation import ensure_exceptions, judged, read_rows, write_rows, EXCEPTION_COLS


def test_old_column_names_are_mapped(tmp_path):
    p = tmp_path / "review50.csv"
    p.write_text("﻿case_id,roles,bound_ids,正確?\nx-1,SPECIFIC,v/a1,Y\n", encoding="utf-8")
    rows = read_rows(p)
    assert rows == [{"case_id": "x-1", "role": "SPECIFIC", "version_id": "v/a1", "ok?": "Y"}]
    assert judged(rows, ("ok?",)) and not judged([{"ok?": ""}], ("ok?",))


def test_write_rows_keeps_extra_columns(tmp_path):
    p = tmp_path / "s.csv"
    write_rows(p, ["case_id", "判定"], [{"case_id": "x", "判定": "一致", "status_rerun": "CONSISTENT"}])
    assert read_rows(p) == [{"case_id": "x", "判定": "一致", "status_rerun": "CONSISTENT"}]


def test_ensure_exceptions_never_overwrites(tmp_path):
    p = tmp_path / "annotation_exceptions.csv"
    assert ensure_exceptions(p) is True
    assert p.read_text(encoding="utf-8-sig").strip() == ",".join(EXCEPTION_COLS)
    p.write_text("﻿file,case_id,row,exception_type,detail\nreview50,x,1,OTHER,d\n", encoding="utf-8")
    assert ensure_exceptions(p) is False and len(read_rows(p)) == 1
