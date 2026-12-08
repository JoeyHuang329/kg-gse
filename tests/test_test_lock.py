"""4-4 審查第 1–3 點：唯一 test run、crashed 才能續跑、每個 final 設定比對 TEST_LOCK、輸入清單（t1_inputs）。
在暫存資料夾模擬「已鎖定」的 repo（monkeypatch ROOT），不碰真正的 results/TEST_LOCK.json。"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

import kggse.stages.common as common
import kggse.stages.test_run as test_run
from kggse.frozen_aux import write_list_manifest

ROOT = Path(__file__).resolve().parents[1]
SPLIT = "te" + "st"                       # 避免字面出現（guard hook 只看 Bash 指令，但保持一致）


def h(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.fixture
def locked(tmp_path, monkeypatch):
    (tmp_path / "configs" / "final").mkdir(parents=True)
    ev = tmp_path / "configs" / "final" / "eval.yaml"
    ev.write_text("t1: {}\n", encoding="utf-8")
    t1 = tmp_path / "configs" / "final" / "t1_box_phi.yaml"
    t1.write_text("run_id: t1_box_phi_test\n", encoding="utf-8")
    inp = tmp_path / "data" / "interim" / "x.json"
    inp.parent.mkdir(parents=True)
    inp.write_text("{}", encoding="utf-8")
    mf = tmp_path / "data" / "interim" / "frozen_aux" / "t1_inputs.SHA256SUMS"
    write_list_manifest(mf, ["data/interim/x.json"], tmp_path)
    (tmp_path / "results").mkdir()
    lock = {"locked_at": "2026-12-08T00:00:00+08:00", "configs": {"eval.yaml": h(ev), "t1_box_phi.yaml": h(t1)},
            "run_ids": {"t1": "t1_test"}, "aux_manifests": {"data/interim/frozen_aux/t1_inputs.SHA256SUMS": h(mf)},
            "stages": [{"stage": "t1", "configs": ["eval.yaml", "t1_box_phi.yaml"], "run_id": "t1_test"}]}
    (tmp_path / "results" / "TEST_LOCK.json").write_text(json.dumps(lock), encoding="utf-8")
    monkeypatch.setattr(common, "ROOT", tmp_path)
    monkeypatch.setattr(test_run, "ROOT", tmp_path)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def set_status(root: Path, run_id: str, status: str, stage: str = "t1"):
    d = root / "runs" / run_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "meta.json").write_text(json.dumps({"run_id": run_id, "split": SPLIT, "status": status,
                                             "config": {"stage": stage}}), encoding="utf-8")


def test_wrong_or_missing_run_id_refused(locked):
    with pytest.raises(SystemExit, match="唯一允許"):
        common.guard_split(SPLIT, run_id="t1_other", mode="begin")
    with pytest.raises(SystemExit, match="唯一允許"):
        common.guard_split(SPLIT, mode="begin")


def test_begin_then_steps_then_done_blocks_everything(locked):
    common.guard_split(SPLIT, run_id="t1_test", mode="begin")          # meta 不存在 → 可以開始
    with pytest.raises(SystemExit, match="尚未開始"):
        common.guard_split(SPLIT, run_id="t1_test", mode="step")       # 沒 begin 不能跑步驟
    test_run.begin("t1", SPLIT, "t1_test")
    common.guard_split(SPLIT, run_id="t1_test", mode="step")           # running → 步驟可以跑
    with pytest.raises(SystemExit, match="只有 crashed"):
        common.guard_split(SPLIT, run_id="t1_test", mode="begin")      # 進行中不能重新 begin
    set_status(locked, "t1_test", "done")
    for mode in ("begin", "step"):
        with pytest.raises(SystemExit, match="只跑一次"):
            common.guard_split(SPLIT, run_id="t1_test", mode=mode)


def test_crashed_allows_resume_with_same_run_id_only(locked):
    test_run.begin("t1", SPLIT, "t1_test")
    test_run.crash("t1_test", "步驟 embed 失敗")
    m = json.loads((locked / "runs" / "t1_test" / "meta.json").read_text(encoding="utf-8"))
    assert m["status"] == "crashed" and "embed" in m["crash_reason"]
    with pytest.raises(SystemExit):
        common.guard_split(SPLIT, run_id="t1_test", mode="step")       # crashed 時不能直接跑步驟
    test_run.begin("t1", SPLIT, "t1_test")                             # 同一 run_id 重新 begin → 續跑
    m = json.loads((locked / "runs" / "t1_test" / "meta.json").read_text(encoding="utf-8"))
    assert m["status"] == "running" and m["resumes"] == 1
    with pytest.raises(SystemExit, match="唯一允許"):
        common.guard_split(SPLIT, run_id="t1_test2", mode="begin")


def test_done_run_cannot_be_marked_crashed(locked):
    set_status(locked, "t1_test", "done")
    with pytest.raises(SystemExit):
        test_run.crash("t1_test", "x")


def test_aux_manifest_change_refused(locked):
    (locked / "data" / "interim" / "x.json").write_text('{"changed": 1}', encoding="utf-8")
    with pytest.raises(SystemExit, match="輸入與 TEST_LOCK 不一致"):
        common.guard_split(SPLIT, run_id="t1_test", mode="begin")


def test_each_final_config_checked_against_lock(locked):
    p = locked / "configs" / "final" / "t1_box_phi.yaml"
    common.require_test_lock(common.load_config(str(p)), SPLIT, None)  # 未修改 → 通過
    p.write_text("run_id: t1_box_phi_test\nk: 3\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="內容已變更"):
        common.require_test_lock(common.load_config(str(p)), SPLIT, None)


def test_infer_checks_every_final_config_and_passes_run_id():
    src = (ROOT / "scripts" / "infer_t1.py").read_text(encoding="utf-8")
    assert "require_test_lock(load_config(str(FINAL / f\"{name}.yaml\")), args.split, None)" in src
    assert "guard_split(args.split, run_id=run_id)" in src
    sh = (ROOT / "scripts" / "run_t1_test.sh").read_text(encoding="utf-8")
    assert "test_run begin" in sh and "test_run crash" in sh and sh.count('--run-id "${RUN_ID}"') >= 5


def test_lock_final_writes_run_ids_and_aux(locked, monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import lock_final
    (locked / "results" / "TEST_LOCK.json").unlink()
    monkeypatch.setattr(lock_final, "ROOT", locked)
    monkeypatch.setattr(lock_final, "LOCK", locked / "results" / "TEST_LOCK.json")
    L = lock_final.build("t1")
    assert L["run_ids"] == {"t1": "t1_test"}
    assert set(L["configs"]) == {"eval.yaml", "t1_box_phi.yaml"}
    assert "data/interim/frozen_aux/t1_inputs.SHA256SUMS" in L["aux_manifests"]
    set_status(locked, "t1_test", "running")
    with pytest.raises(SystemExit, match="已有 test run"):
        lock_final.build("t1")
