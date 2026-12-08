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


def open_run(cfg: dict, split: str, n_cases: int | None = None) -> Path:
    """建立／續用 runs/<run_id>/，寫 meta.json。meta 含 split、n_cases、設定檔路徑與雜湊（V-12 時間規則與 --deep 用）。"""
    run = ROOT / "runs" / cfg["run_id"]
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
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


DEFAULT_LOCK_CONFIG = "configs/final/eval.yaml"


def guard_split(split: str | None, limit: int | None = None, lock_config: str | None = None) -> None:
    """管線各步驟（句向量、候選全集、召回、推論）的 test 保護（CC-1）：split 不是 test 開頭 → 直接通過；
    是 → TEST_LOCK.json 必須存在，且 lock_config（預設 configs/final/eval.yaml）的雜湊在鎖定清單中、不得 --limit。"""
    if not is_test_split(split):
        return
    if not (ROOT / "results" / "TEST_LOCK.json").exists():
        raise SystemExit(f"拒絕 {split}：test 尚未鎖定（先 /lock-final t1；CC-1）")
    path = ROOT / (lock_config or DEFAULT_LOCK_CONFIG)
    require_test_lock(load_config(str(path)), str(split), limit)
