"""stages 共用工具：設定檔、run 目錄與 meta、可續跑的 JSONL、test 鎖。"""
from __future__ import annotations
import argparse, hashlib, json, os, platform, subprocess, time, datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TEST_SPLITS = {"test", "test_t3", "test_t3_150", "test_t3_60"}   # 已知名稱（文件用）；判定一律用 is_test_split


def is_test_split(split: str | None) -> bool:
    """CC-1：所有 `test` 開頭的 split（test、test_t3、test_t3_150、test_t3_60…）都受鎖定保護。"""
    return bool(split) and str(split).strip().lower().startswith("test")


def parse_args(desc: str, extra=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=desc)
    ap.add_argument("--config", required=True)
    ap.add_argument("--split", default=None, help="覆寫 config 的 split（只允許 val_tune/calib/train；test 必須寫在 config 中）")
    ap.add_argument("--limit", type=int, default=None, help="只跑前 N 案（除錯用；test 不允許）")
    if extra:
        extra(ap)
    return ap.parse_args()


def load_config(path: str) -> dict:
    import yaml
    cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    cfg["_path"] = str(path)
    cfg["_sha256"] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    return cfg


def git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    except Exception:
        return "unknown"


def require_test_lock(cfg: dict, split: str, limit: int | None) -> None:
    """程式層的 test 保護（hook 之外的第二道）：test 只能用 LOCK 清單中的 config、不得 --limit、不得重跑。"""
    if not is_test_split(split):
        return
    lock = ROOT / "results" / "TEST_LOCK.json"
    if not lock.exists():
        raise SystemExit("test 尚未鎖定：先完成 val 調參並執行 /lock-final")
    locked = json.loads(lock.read_text(encoding="utf-8"))["configs"]
    name = Path(cfg["_path"]).name
    if locked.get(name) != cfg["_sha256"]:
        raise SystemExit(f"{name} 不在 TEST_LOCK 中或內容已變更")
    if limit is not None:
        raise SystemExit("test 不允許 --limit")


def runs_root() -> Path:
    """runs/ 的實際位置。Colab 方案甲把 runs 設成指向 Drive 的符號連結：連結存在但目標不存在（Drive 沒掛載）→ 停止，
    不在本機建一個同名資料夾（否則結果會寫到暫存磁碟、斷線即消失）。"""
    p = ROOT / "runs"
    if p.is_symlink() and not p.exists():
        raise SystemExit(f"runs 是指向 {os.readlink(p)} 的符號連結，但目標不存在（Drive 尚未掛載？）")
    return p.resolve() if p.is_symlink() else p


def open_run(cfg: dict, split: str, n_cases: int | None = None) -> Path:
    """建立／續用 runs/<run_id>/，寫 meta.json。meta 含 split、n_cases、設定檔路徑與雜湊（V-12 時間規則與 --deep 用）。"""
    run = runs_root() / cfg["run_id"]
    meta_f = run / "meta.json"
    if is_test_split(split) and meta_f.exists():
        meta = json.loads(meta_f.read_text(encoding="utf-8"))
        if meta.get("status") == "done":
            raise SystemExit(f"{cfg['run_id']} 已完成；test 只跑一次")
    run.mkdir(parents=True, exist_ok=True)
    meta = json.loads(meta_f.read_text(encoding="utf-8")) if meta_f.exists() else {}
    meta.update({"run_id": cfg["run_id"], "split": split, "config": cfg, "git_commit": git_commit(),
                 "config_path": cfg.get("_path"), "config_sha256": cfg.get("_sha256"),
                 "n_cases": n_cases if n_cases is not None else meta.get("n_cases"),
                 "host": platform.node(), "python": platform.python_version(), "status": "running",
                 "started_at": meta.get("started_at") or dt.datetime.now().isoformat(timespec="seconds")})
    try:
        import torch
        meta["gpu"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
    except Exception:
        meta["gpu"] = None
    meta_f.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return run


def close_run(run: Path, status: str = "done", **extra) -> None:
    f = run / "meta.json"
    meta = json.loads(f.read_text(encoding="utf-8"))
    meta.update({"status": status, "finished_at": dt.datetime.now().isoformat(timespec="seconds"), **extra})
    f.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def done_ids(path: Path, key: str = "case_id") -> set[str]:
    if not path.exists():
        return set()
    return {json.loads(l)[key] for l in path.read_text(encoding="utf-8").splitlines() if l.strip()}


def append_jsonl(path: Path, rows: list[dict]) -> None:
    """追加寫入後 flush＋fsync（Colab 斷線時，已寫入的案件確實落在 Drive 上）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


DEFAULT_LOCK_CONFIG = "configs/final/eval.yaml"


def read_lock() -> dict | None:
    f = ROOT / "results" / "TEST_LOCK.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def test_runs(stage: str) -> list[dict]:
    """runs/*/meta.json 中 split 為 test 開頭、屬於 stage 的 run（config.stage＝stage，或 run_id＝TEST_LOCK 中該 stage 的 run_id）。"""
    lock = read_lock() or {}
    allowed = (lock.get("run_ids") or {}).get(stage)
    out = []
    for f in sorted((ROOT / "runs").glob("*/meta.json")):
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if is_test_split(m.get("split")) and ((m.get("config") or {}).get("stage") == stage or m.get("run_id") == allowed):
            out.append(m)
    return out


def stage_of(stage: str) -> str:
    """guard 的 stage 鍵 → 鎖定階段：t1 → t1；t3_g1、t3_b8… → t3。"""
    return stage.split("_")[0]


def verify_aux_manifests(lock: dict, stage: str | None = None) -> list[str]:
    """TEST_LOCK 的輸入清單：{manifest 路徑: manifest 的 SHA256} → 問題清單（manifest 本身與其中每個檔都要一致）。
    stage＝None：最上層 aux_manifests 全部（本機 --deep）；
    stage 指定：只驗證該鎖定階段 stages[].aux_manifests（t3 在 Colab 只有資料包，沒有 t1 的輸入，也沒有 t3 的本機來源檔
    local_manifests；後者由 make_t3_inputs、make_colab_bundle、score_t3 與 --deep 在本機驗證）。"""
    from ..frozen_aux import sha256, verify_list
    bad = []
    if stage is None:
        items = dict(lock.get("aux_manifests") or {})
    else:
        st = [x for x in lock.get("stages", []) if x.get("stage") == stage_of(stage)]
        items = dict(st[0]["aux_manifests"] or {}) if st and "aux_manifests" in st[0] else dict(lock.get("aux_manifests") or {})
    for rel, h in items.items():
        mf = ROOT / rel
        if not mf.exists() or sha256(mf) != h:
            bad.append(f"{rel}：manifest 缺檔或雜湊不同")
            continue
        _, b = verify_list(mf, ROOT)
        bad += b
    return bad


# 74 §2.3(b)：只匯出 T1 候選（不產生任何新的評估數字）的確定性重推論。條件：該鎖定階段（t1）已鎖定且唯一的 test run 已完成；
# 下游階段（p2）尚未鎖定（鎖定後匯出即凍結）；split 必須完全相同；不得 --limit；鎖定的輸入清單一致。
EXPORT_ONLY_RUNS = {"t1_export_p2": {"lock_stage": "t1", "split": "test", "requires_done": "t1_test", "before_lock": "p2"}}


def guard_export_only(split: str, limit: int | None, run_id: str) -> None:
    spec = EXPORT_ONLY_RUNS[run_id]
    if split != spec["split"]:
        raise SystemExit(f"拒絕：{run_id} 只能用於 split＝{spec['split']}（收到 {split}）")
    if limit is not None:
        raise SystemExit(f"拒絕：{run_id} 不允許 --limit")
    lock = read_lock() or {}
    stages = {s_.get("stage") for s_ in lock.get("stages", [])}
    if spec["lock_stage"] not in stages:
        raise SystemExit(f"拒絕：{spec['lock_stage']} 尚未鎖定，不能做只匯出的重推論")
    if spec["before_lock"] in stages:
        raise SystemExit(f"拒絕：{spec['before_lock']} 已鎖定，{run_id} 的匯出已凍結")
    if (lock.get("run_ids") or {}).get(spec["lock_stage"]) != spec["requires_done"]:
        raise SystemExit(f"拒絕：TEST_LOCK 的 {spec['lock_stage']} run_id 不是 {spec['requires_done']}")
    mf = ROOT / "runs" / spec["requires_done"] / "meta.json"
    if not mf.exists() or json.loads(mf.read_text(encoding="utf-8")).get("status") != "done":
        raise SystemExit(f"拒絕：{spec['requires_done']} 尚未完成")
    bad = verify_aux_manifests(lock, spec["lock_stage"])
    if bad:
        raise SystemExit(f"拒絕：鎖定的輸入與 TEST_LOCK 不一致：{bad[:5]}")


def guard_split(split: str | None, limit: int | None = None, lock_config: str | None = None, *,
                stage: str = "t1", run_id: str | None = None, mode: str = "step") -> None:
    """管線各步驟（句向量、候選全集、召回、推論）的 test 保護（CC-1；4-4 審查第 1、3 點）。
    split 不是 test 開頭 → 直接通過。是 → 依序檢查：
    1. TEST_LOCK.json 存在；lock_config（預設 configs/final/eval.yaml）的雜湊在鎖定清單中；不得 --limit。
    2. run_id 必須是 TEST_LOCK["run_ids"][stage]（每個 stage 唯一允許的 test run，例：t1 → t1_test）。
    3. TEST_LOCK["aux_manifests"] 登記的輸入清單（例：t1_inputs.SHA256SUMS）與其中每個檔的雜湊一致。
    4. 該 stage 已有完成（status＝done）的 test run → 拒絕（test 只跑一次）。
    5. mode＝"begin"（管線開頭）：runs/<run_id>/meta.json 不存在，或 status＝crashed（只允許從斷點續跑）；
       mode＝"step"（之後的每一步）：meta 必須存在且 status＝running（必須先 begin）；
       mode＝"resume"（T3 單一程序、Colab 斷線後重跑同一指令）：meta 不存在、running、crashed 或 paused 都可以（done 已在第 4 點擋下）。
    第 3 點只驗證本 stage 的輸入清單（stage_of(stage)；T1 鎖定的輸入不在 Colab 上）。"""
    if not is_test_split(split):
        return
    if run_id in EXPORT_ONLY_RUNS:                    # 74 §2.3(b)：只匯出候選的確定性重推論，另有一套更窄的條件
        return guard_export_only(split, limit, run_id)
    lock = read_lock()
    if lock is None:
        raise SystemExit(f"拒絕 {split}：test 尚未鎖定（先 /lock-final {stage}；CC-1）")
    path = ROOT / (lock_config or DEFAULT_LOCK_CONFIG)
    require_test_lock(load_config(str(path)), str(split), limit)
    allowed = (lock.get("run_ids") or {}).get(stage)
    if not allowed:
        raise SystemExit(f"TEST_LOCK.json 沒有 {stage} 的 run_id（run_ids）")
    if run_id != allowed:
        raise SystemExit(f"拒絕 {split}：{stage} 唯一允許的 test run_id 是 {allowed}（收到 {run_id}）")
    bad = verify_aux_manifests(lock, stage)
    if bad:
        raise SystemExit(f"拒絕 {split}：鎖定的輸入與 TEST_LOCK 不一致：{bad[:5]}")
    done = [m["run_id"] for m in test_runs(stage) if m.get("status") == "done"]
    if done:
        raise SystemExit(f"拒絕 {split}：{stage} 已有完成的 test run（{done}）；test 只跑一次")
    meta_f = ROOT / "runs" / run_id / "meta.json"
    status = json.loads(meta_f.read_text(encoding="utf-8")).get("status") if meta_f.exists() else None
    if mode == "resume":
        if status not in (None, "running", "crashed", "paused", "stopped_budget"):   # paused：--stop-after 停下；stopped_budget：提高預算後續跑
            raise SystemExit(f"拒絕 {split}：{run_id} 的狀態是 {status}")
    elif mode == "begin":
        if status not in (None, "crashed"):
            raise SystemExit(f"拒絕 {split}：{run_id} 的狀態是 {status}；只有 crashed 才能從斷點續跑")
    elif status != "running":
        raise SystemExit(f"拒絕 {split}：{run_id} 尚未開始或已結束（狀態 {status}）；先執行 kggse.stages.test_run begin")
