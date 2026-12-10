"""W-19：compare_p2test_logs 只讀非 gold 摘要行；遇到 gold 欄位就停止；同一 run 取最後一次 done。"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cmp_logs", ROOT / "scripts" / "compare_p2test_logs.py")
cmp_logs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cmp_logs)


def test_summaries_last_done_wins(tmp_path):
    p = tmp_path / "a.log"
    p.write_text("x：0 案已完成\nLoading weights: 100%\n"
                 '{"run": "r1", "status": "paused", "n_done": 10, "avg_cited": 1.0}\n'
                 '{"run": "r1", "status": "done", "n_done": 218, "h1_rate": 0.0, "avg_cited": 1.922}\n', encoding="utf-8")
    s = cmp_logs.summaries([p])
    assert s["r1"]["n_done"] == 218 and s["r1"]["avg_cited"] == 1.922


def test_summaries_rejects_gold_fields(tmp_path):
    p = tmp_path / "b.log"
    p.write_text('{"run": "r1", "status": "done", "precision": 0.5}\n', encoding="utf-8")
    with pytest.raises(SystemExit):
        cmp_logs.summaries([p])


def test_same_rounding():
    assert cmp_logs.same(1.9220183, 1.922, "avg_cited")
    assert not cmp_logs.same(1.93, 1.922, "avg_cited")
    assert not cmp_logs.same(None, 1.0, "avg_cited")
