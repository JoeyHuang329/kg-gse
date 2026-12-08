""".claude/hooks/guard.py：鎖定前攔下所有 test 開頭的 split（CC-1），鎖定後保護 configs/final/ 與 configs/final_t3/（CC-4）。
另測 stages.common 的 is_test_split／require_test_lock（程式層第二道）。"""
import json, subprocess, sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / ".claude" / "hooks" / "guard.py"
SPLIT = "--" + "split"   # 避免本檔內容被當成指令字串誤判（只有 Bash 指令會被檢查，這裡只是保險）


def run_guard(payload: dict, project: Path) -> subprocess.CompletedProcess:
    env = {"CLAUDE_PROJECT_DIR": str(project), "PATH": "", "SYSTEMROOT": ""}
    return subprocess.run([sys.executable, str(GUARD)], input=json.dumps(payload), text=True,
                          capture_output=True, env=env)


def bash(cmd: str) -> dict:
    return {"tool_name": "Bash", "tool_input": {"command": cmd}}


@pytest.mark.parametrize("split", ["test", "test_t3", "test_t3_150", "test_t3_60", "TEST_t3_60"])
@pytest.mark.parametrize("form", ["{s} {v}", "{s}={v}", "{s}  {v}", "{s} '{v}'", "{s} \"{v}\""])
def test_blocks_test_splits_before_lock(tmp_path, split, form):
    cmd = "python -m kggse.stages.run_t3 --config configs/final_t3/t3_g1.yaml " + form.format(s=SPLIT, v=split)
    r = run_guard(bash(cmd), tmp_path)
    assert r.returncode == 2, (cmd, r.stderr)


@pytest.mark.parametrize("cmd", ["echo 'split: test_t3_150' > x.yaml", "python x.py --cfg - <<< 'split:test_t3_60'"])
def test_blocks_yaml_style_split(tmp_path, cmd):
    assert run_guard(bash(cmd), tmp_path).returncode == 2


@pytest.mark.parametrize("cmd", [f"python -m kggse.stages.embed --config configs/embed.yaml {SPLIT} val_tune",
                                 f"python -m x {SPLIT} train", "python -m pytest -q tests/test_leakage.py",
                                 "grep -n train_split configs/data.yaml"])
def test_allows_non_test(tmp_path, cmd):
    assert run_guard(bash(cmd), tmp_path).returncode == 0


def test_allows_test_split_after_lock(tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "TEST_LOCK.json").write_text("{}", encoding="utf-8")
    assert run_guard(bash(f"python -m x {SPLIT} test_t3_60"), tmp_path).returncode == 0


@pytest.mark.parametrize("sub", ["configs/final/t1_box.yaml", "configs/final_t3/t3_g1.yaml", "configs/final/eval.yaml"])
def test_locked_configs_protected_after_lock(tmp_path, sub):
    payload = {"tool_name": "Edit", "tool_input": {"file_path": str(tmp_path / sub)}}
    assert run_guard(payload, tmp_path).returncode == 0            # 鎖定前可改
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "TEST_LOCK.json").write_text("{}", encoding="utf-8")
    assert run_guard(payload, tmp_path).returncode == 2            # 鎖定後不可改
    other = {"tool_name": "Edit", "tool_input": {"file_path": str(tmp_path / "configs/finalize.yaml")}}
    assert run_guard(other, tmp_path).returncode == 0


def test_staged_lock_protects_only_locked_stage(tmp_path):
    """CC-4 分段鎖定：只鎖了 t1 時 configs/final_t3/ 仍可寫；鎖了 t3 之後兩者都不可寫。"""
    (tmp_path / "results").mkdir()
    lock = tmp_path / "results" / "TEST_LOCK.json"
    lock.write_text(json.dumps({"stages": [{"stage": "t1"}]}), encoding="utf-8")
    ed = lambda sub: {"tool_name": "Write", "tool_input": {"file_path": str(tmp_path / sub)}}
    assert run_guard(ed("configs/final/t1_b1.yaml"), tmp_path).returncode == 2
    assert run_guard(ed("configs/final_t3/t3_g1.yaml"), tmp_path).returncode == 0
    lock.write_text(json.dumps({"stages": [{"stage": "t1"}, {"stage": "t3"}]}), encoding="utf-8")
    assert run_guard(ed("configs/final_t3/t3_g1.yaml"), tmp_path).returncode == 2


# ---- stages.common（程式層） ----
from kggse.stages import common  # noqa: E402


@pytest.mark.parametrize("s,exp", [("test", True), ("test_t3", True), ("test_t3_150", True), ("test_t3_60", True),
                                   ("val_tune", False), ("calib", False), ("train", False), (None, False), ("", False)])
def test_is_test_split(s, exp):
    assert common.is_test_split(s) is exp


@pytest.mark.parametrize("split", ["test_t3_150", "test_t3_60", "test"])
def test_require_test_lock_blocks_without_lock(tmp_path, monkeypatch, split):
    monkeypatch.setattr(common, "ROOT", tmp_path)
    with pytest.raises(SystemExit, match="尚未鎖定"):
        common.require_test_lock({"_path": "x.yaml", "_sha256": "h"}, split, None)
    common.require_test_lock({"_path": "x.yaml", "_sha256": "h"}, "val_tune", 5)   # 非 test 不檢查


def test_require_test_lock_checks_hash_and_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "ROOT", tmp_path)
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "TEST_LOCK.json").write_text(json.dumps({"configs": {"t3_g1.yaml": "h"}}), encoding="utf-8")
    common.require_test_lock({"_path": "configs/final_t3/t3_g1.yaml", "_sha256": "h"}, "test_t3_60", None)
    with pytest.raises(SystemExit):
        common.require_test_lock({"_path": "configs/final_t3/t3_g1.yaml", "_sha256": "other"}, "test_t3_60", None)
    with pytest.raises(SystemExit):
        common.require_test_lock({"_path": "configs/final_t3/t3_g1.yaml", "_sha256": "h"}, "test_t3_150", 10)


def test_open_run_meta_and_test_once(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "ROOT", tmp_path)
    monkeypatch.setattr(common, "git_commit", lambda: "abc")
    cfg = {"run_id": "t3_g1_test_t3", "_path": "configs/final_t3/t3_g1.yaml", "_sha256": "h"}
    run = common.open_run(cfg, "test_t3_60", n_cases=60)
    meta = json.loads((run / "meta.json").read_text(encoding="utf-8"))
    assert meta["split"] == "test_t3_60" and meta["n_cases"] == 60
    assert meta["config_path"] == cfg["_path"] and meta["config_sha256"] == "h"
    common.close_run(run)
    with pytest.raises(SystemExit, match="只跑一次"):
        common.open_run(cfg, "test_t3_60")
