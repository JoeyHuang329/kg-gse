"""核對鎖定紀錄（results/TEST_LOCK.json）與目前的設定檔：不需要任何原始資料或模型。

用法：python tools/verify_lock.py [--lock results/TEST_LOCK.json]

檢查：
1. TEST_LOCK 中每個設定檔（t1、t3、p2 三段，共 29 個）都存在於 configs/final*/，且 SHA-256 與鎖定時相同。
2. 每段鎖定的 git commit 存在於本 repo 的歷史中（有 git 時）。
3. 若本機有 data/interim/frozen_aux/*.SHA256SUMS（只在研究者本機），一併核對清單本身的雜湊與清單內每個檔案。
   沒有這些檔案時只顯示「略過」，不算失敗（第三方沒有原始資料是正常的）。
exit code：0＝全部相符；1＝有不符。
"""
from __future__ import annotations
import argparse, hashlib, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIRS = ["configs/final", "configs/final_t3", "configs/final_p2"]


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def find_config(name: str) -> list[Path]:
    return [ROOT / d / name for d in CONFIG_DIRS if (ROOT / d / name).is_file()]


def check_configs(lock: dict) -> list[str]:
    probs = []
    for name, h in lock["configs"].items():
        hits = find_config(name)
        if len(hits) != 1:
            probs.append(f"設定檔 {name}：在 {CONFIG_DIRS} 中找到 {len(hits)} 個")
        elif sha256(hits[0]) != h:
            probs.append(f"設定檔 {hits[0].relative_to(ROOT)}：SHA-256 與鎖定時不同")
    return probs


def check_commits(lock: dict) -> list[str]:
    probs = []
    for st in lock.get("stages", []):
        c = st.get("git_commit")
        r = subprocess.run(["git", "cat-file", "-e", f"{c}^{{commit}}"], cwd=ROOT, capture_output=True)
        if r.returncode != 0:
            probs.append(f"{st['stage']} 鎖定的 commit {c[:8]} 不在本 repo 歷史中")
    return probs


def check_manifests(lock: dict) -> tuple[list[str], list[str]]:
    probs, skipped = [], []
    for st in lock.get("stages", []):
        for kind in ("aux_manifests", "local_manifests"):
            for rel, h in (st.get(kind) or {}).items():
                m = ROOT / rel
                if not m.exists():
                    skipped.append(rel)
                    continue
                if sha256(m) != h:
                    probs.append(f"{rel}：清單本身的 SHA-256 與鎖定時不同")
                    continue
                for line in m.read_text(encoding="utf-8").splitlines():
                    if not line.strip() or line.startswith("#"):
                        continue
                    fh, fn = line.split(maxsplit=1)
                    f = ROOT / fn.lstrip("*")
                    if not f.exists() or sha256(f) != fh:
                        probs.append(f"{rel}：{fn} 不存在或內容不同")
    return probs, skipped


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lock", default=str(ROOT / "results" / "TEST_LOCK.json"))
    a = ap.parse_args(argv)
    lock = json.loads(Path(a.lock).read_text(encoding="utf-8"))
    probs = check_configs(lock)
    print(f"設定檔：{len(lock['configs'])} 個，不符 {len(probs)} 個")
    cp = check_commits(lock)
    print(f"鎖定 commit：{', '.join(st['stage'] + '=' + st['git_commit'][:8] for st in lock['stages'])}"
          + ("（都在歷史中）" if not cp else ""))
    mp, skipped = check_manifests(lock)
    if skipped:
        print(f"凍結輸入清單：本機沒有 {len(skipped)} 份（需要原始資料，第三方略過）")
    probs += cp + mp
    if probs:
        print("\n".join("✗ " + p for p in probs))
        return 1
    print("✓ 與 TEST_LOCK 相符")
    return 0


if __name__ == "__main__":
    sys.exit(main())
