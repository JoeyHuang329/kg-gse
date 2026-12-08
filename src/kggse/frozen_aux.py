"""CC-23：M4 會讀的圖譜與對齊產物的快照（kg-v1）。

v1（data/processed/v1）凍結了案件與 legal_nodes／legal_edges 的副本；但 M4 也會讀 data/interim 中的對齊產物
（concepts、相鄰版本對齊表、母法款別）與兩個設定檔。這些檔案的 SHA256 登記在
data/interim/frozen_aux/kg-v1.SHA256SUMS（不寫進 data/processed/v1/）。

- 產生這些檔案的程式（build_kg、align_versions、make_article_effective_overrides）在輸出前呼叫 guard_overwrite：
  要寫的路徑已登記且檔案存在 → 預設拒絕（SystemExit），需要 --force。
- check_progress --deep 用 verify() 檢查雜湊一致。
"""
from __future__ import annotations
import hashlib
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = "kg-v1"
MANIFEST = ROOT / "data" / "interim" / "frozen_aux" / f"{SNAPSHOT}.SHA256SUMS"
FILES = ["data/interim/kg/legal_nodes.jsonl", "data/interim/kg/legal_edges.jsonl", "data/interim/kg/basis_categories.json",
         "configs/article_effective_overrides.yaml", "configs/law_classes.yaml"]
DIRS = ["data/interim/alignment"]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def snapshot_files(root: Path = ROOT) -> list[str]:
    out = list(FILES)
    for d in DIRS:
        out += sorted(str(p.relative_to(root)).replace("\\", "/") for p in (root / d).glob("*") if p.is_file())
    return out


def write_manifest(root: Path = ROOT, manifest: Path = MANIFEST, force: bool = False) -> list[str]:
    if manifest.exists() and not force:
        raise SystemExit(f"{manifest} 已存在（{SNAPSHOT} 已固定）；要重寫請加 --force")
    files = snapshot_files(root)
    missing = [f for f in files if not (root / f).exists()]
    if missing:
        raise SystemExit(f"缺檔：{missing}")
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text("".join(f"{sha256(root / f)}  {f}\n" for f in files), encoding="utf-8")
    return files


def read_manifest(manifest: Path = MANIFEST) -> dict[str, str]:
    if not manifest.exists():
        return {}
    out = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if line.strip():
            h, f = line.split("  ", 1)
            out[f] = h
    return out


def verify(root: Path = ROOT, manifest: Path = MANIFEST) -> tuple[int, list[str]]:
    """回傳 (登記檔數, 問題清單)。問題：缺檔、雜湊不同；登記的資料夾中多出未登記的檔案。"""
    reg = read_manifest(manifest)
    bad = [f"{f}：缺檔" if not (root / f).exists() else f"{f}：雜湊不同"
           for f, h in reg.items() if not (root / f).exists() or sha256(root / f) != h]
    for d in DIRS:
        for p in (root / d).glob("*"):
            rel = str(p.relative_to(root)).replace("\\", "/")
            if p.is_file() and rel not in reg:
                bad.append(f"{rel}：未登記")
    return len(reg), bad


def guard_overwrite(paths: Iterable[Path | str], force: bool = False, root: Path = ROOT,
                    manifest: Path = MANIFEST) -> None:
    """paths（檔案或資料夾）中有已登記在 kg-v1 且存在的檔案 → 拒絕覆寫，除非 force。"""
    reg = read_manifest(manifest)
    if not reg or force:
        return
    hits = []
    for p in paths:
        rel = str(Path(p).resolve().relative_to(root.resolve())).replace("\\", "/")
        hits += [f for f in reg if (f == rel or f.startswith(rel.rstrip("/") + "/")) and (root / f).exists()]
    if hits:
        raise SystemExit(f"拒絕覆寫 {SNAPSHOT} 已登記的檔案（CC-23）：{hits[:5]}{' …' if len(hits) > 5 else ''}；"
                         "確定要重建請加 --force（之後須升版本並重寫 kg 快照）")


# ---------------- 通用：檔案清單 manifest（t1_inputs 等；4-4 審查第 3 點） ----------------
def write_list_manifest(manifest: Path, files: Iterable[str], root: Path = ROOT, force: bool = False) -> list[str]:
    """把 files（相對 root）的 SHA256 寫進 manifest（sha256sum 格式）。已存在且未加 force → 拒絕。"""
    files = sorted(dict.fromkeys(files))
    if manifest.exists() and not force:
        raise SystemExit(f"{manifest} 已存在；要重寫請加 --force")
    missing = [f for f in files if not (root / f).exists()]
    if missing:
        raise SystemExit(f"缺檔：{missing[:5]}")
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text("".join(f"{sha256(root / f)}  {f}\n" for f in files), encoding="utf-8")
    return files


def verify_list(manifest: Path, root: Path = ROOT) -> tuple[int, list[str]]:
    """回傳 (登記檔數, 問題清單)；manifest 不存在 → (0, ["manifest 不存在"])。"""
    if not manifest.exists():
        return 0, [f"{manifest.name}：manifest 不存在"]
    reg = read_manifest(manifest)
    bad = [f"{f}：缺檔" if not (root / f).exists() else f"{f}：雜湊不同"
           for f, h in reg.items() if not (root / f).exists() or sha256(root / f) != h]
    return len(reg), bad
