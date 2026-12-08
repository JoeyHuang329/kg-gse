"""5-3：T3 test 的執行機制（分段鎖定、Colab 端只驗證 t3 的輸入清單、paused 續跑、lock_final 只新增 t3、--stop-after）。
在暫存資料夾模擬 repo（monkeypatch ROOT），不碰真正的 results/TEST_LOCK.json。"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

import kggse.stages.common as common
from kggse.frozen_aux import write_list_manifest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPLIT = "te" + "st_t3_150"


def h(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    (tmp_path / "configs" / "final_t3").mkdir(parents=True)
    g1 = tmp_path / "configs" / "final_t3" / "t3_g1.yaml"
    g1.write_text("run_id: t3_g1_test\n", encoding="utf-8")
    x = tmp_path / "data" / "interim" / "t3" / "x.jsonl"
    x.parent.mkdir(parents=True)
    x.write_text("{}\n", encoding="utf-8")
    fa = tmp_path / "data" / "interim" / "frozen_aux"
    write_list_manifest(fa / "t3_inputs.SHA256SUMS", ["data/interim/t3/x.jsonl"], tmp_path)
    t1m = fa / "t1_inputs.SHA256SUMS"
    t1m.write_text("0" * 64 + "  data/interim/emb/nodes_ctx.npy\n", encoding="utf-8")     # Colab 上不存在的 T1 輸入
    (tmp_path / "results").mkdir()
    lock = {"locked_at": "t0", "configs": {"t3_g1.yaml": h(g1)},
            "run_ids": {"t1": "t1_test", "t3_g1": "t3_g1_test"},
            "aux_manifests": {"data/interim/frozen_aux/t1_inputs.SHA256SUMS": h(t1m),
                              "data/interim/frozen_aux/t3_inputs.SHA256SUMS": h(fa / "t3_inputs.SHA256SUMS")},
            "stages": [{"stage": "t1", "run_id": "t1_test",
                        "aux_manifests": {"data/interim/frozen_aux/t1_inputs.SHA256SUMS": h(t1m)}},
                       {"stage": "t3", "run_ids": {"t3_g1": "t3_g1_test"},
                        "aux_manifests": {"data/interim/frozen_aux/t3_inputs.SHA256SUMS": h(fa / "t3_inputs.SHA256SUMS")}}]}
    (tmp_path / "results" / "TEST_LOCK.json").write_text(json.dumps(lock), encoding="utf-8")
    monkeypatch.setattr(common, "ROOT", tmp_path)
    return tmp_path


def status(root, run_id, st):
    d = root / "runs" / run_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "meta.json").write_text(json.dumps({"run_id": run_id, "split": SPLIT, "status": st}), encoding="utf-8")


def g(**kw):
    common.guard_split(SPLIT, lock_config="configs/final_t3/t3_g1.yaml", stage="t3_g1", mode="resume", **kw)


def test_t3_guard_checks_only_t3_manifest(repo):
    g(run_id="t3_g1_test")                                   # T1 的輸入不在（Colab）→ t3 仍可執行
    assert common.verify_aux_manifests(json.loads((repo / "results/TEST_LOCK.json").read_text()))   # 本機 --deep 仍會發現
    (repo / "data/interim/t3/x.jsonl").write_text("changed\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="不一致"):
        g(run_id="t3_g1_test")


def test_t3_paused_resumes_done_refuses_wrong_id_refused(repo):
    with pytest.raises(SystemExit, match="唯一允許"):
        g(run_id="t3_g1_other")
    for st in ("running", "paused", "crashed"):
        status(repo, "t3_g1_test", st)
        g(run_id="t3_g1_test")
    status(repo, "t3_g1_test", "done")
    with pytest.raises(SystemExit, match="只跑一次"):
        g(run_id="t3_g1_test")


def test_plan_todo_stop_after():
    from run_t3 import plan_todo
    cases = [{"case_id": str(i)} for i in range(10)]
    assert [c["case_id"] for c in plan_todo(cases, set(), 3)] == ["0", "1", "2"]
    assert [c["case_id"] for c in plan_todo(cases, {"0", "1"}, 3)] == ["2"]
    assert plan_todo(cases, {"0", "1", "2"}, 3) == []                          # 已達 N → 不處理
    assert len(plan_todo(cases, {"0", "1", "2"}, None)) == 7                   # 不加 --stop-after → 續跑到最後
    with pytest.raises(SystemExit):
        plan_todo(cases, set(), 0)


def test_run_t3_test_rules_in_source():
    src = (ROOT / "scripts" / "run_t3.py").read_text(encoding="utf-8")
    assert "if a.model or a.run_id:" in src and 'mode="resume"' in src          # test：禁止換模型／run_id；--limit 由 guard 擋
    assert 'close_run(run, "crashed"' in src and "done_at=_now()" in src


def test_lock_final_t3_adds_without_touching_t1(tmp_path, monkeypatch):
    import lock_final
    (tmp_path / "configs" / "final_t3").mkdir(parents=True)
    (tmp_path / "configs" / "final_t3" / "t3_g1.yaml").write_text("run_id: t3_g1_test\n", encoding="utf-8")
    fa = tmp_path / "data" / "interim" / "frozen_aux"
    (tmp_path / "data" / "interim" / "a.json").parent.mkdir(parents=True)
    (tmp_path / "data" / "interim" / "a.json").write_text("{}", encoding="utf-8")
    write_list_manifest(fa / "t3_inputs.SHA256SUMS", ["data/interim/a.json"], tmp_path)
    write_list_manifest(fa / "t3_sources.SHA256SUMS", ["data/interim/a.json"], tmp_path)
    (tmp_path / "results").mkdir()
    old = {"locked_at": "t0", "git_commit": "c", "data_version": "v1", "configs": {"eval.yaml": "e"},
           "run_ids": {"t1": "t1_test"}, "aux_manifests": {"t1m": "x"}, "stages": [{"stage": "t1", "run_id": "t1_test"}]}
    lock = tmp_path / "results" / "TEST_LOCK.json"
    lock.write_text(json.dumps(old), encoding="utf-8")
    monkeypatch.setattr(lock_final, "ROOT", tmp_path)
    monkeypatch.setattr(lock_final, "LOCK", lock)
    monkeypatch.setattr(common, "ROOT", tmp_path)
    L = lock_final.build("t3")
    assert L["stages"][0] == old["stages"][0] and L["locked_at"] == "t0" and L["configs"]["eval.yaml"] == "e"
    st = L["stages"][1]
    assert st["stage"] == "t3" and st["run_ids"]["t3_g1"] == "t3_g1_test" and "t3_sources.SHA256SUMS" in str(st["local_manifests"])
    assert L["run_ids"]["t1"] == "t1_test" and L["run_ids"]["t3_b8"] == "t3_b8_test"
    status(tmp_path, "t3_b8_test", "running")                   # 鎖定前已有 t3 的 test run → 拒絕
    with pytest.raises(SystemExit, match="已有 test run"):
        lock_final.build("t3")
