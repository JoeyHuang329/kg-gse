"""PreToolUse 守門員（跨平台：只用 Python 標準函式庫）。

擋下（exit 2，理由會回饋給 Claude）：
1. 寫入或刪改 data/raw/（原始 PDF 與 manifest 唯讀）
2. 讀取或寫入 .env（.env.example 除外）
3. git push、git add 到 .env 或 data/
4. 沒有 results/TEST_LOCK.json 時執行任何帶 `test` 開頭 split 的指令（`--split test`、`--split test_t3_150`、
   `--split=test_t3_60`、`split: test…`；CC-1）
5. TEST_LOCK 存在後修改 configs/final/ 或 configs/final_t3/（CC-4 分段鎖定）
其餘一律放行（exit 0）。hook 本身出錯時也放行（不阻斷工作），permissions 的 deny 規則是第二道防線。
"""
from __future__ import annotations
import json, os, re, sys
from pathlib import Path


def block(msg: str) -> None:
    print(f"[guard] 已阻擋：{msg}", file=sys.stderr)
    sys.exit(2)


def norm(p: str) -> str:
    return p.replace("\\", "/")


# `_` 是單字字元，舊的 `test\b` 攔不到 test_t3_150／test_t3_60 → 改成 test\w*（CC-1）
TEST_SPLIT_RE = re.compile(r"""--split\s*[ =]\s*["']?test\w*|\bsplit\s*:\s*["']?test\w*""", re.I)
LOCKED_DIRS = ("configs/final/", "configs/final_t3/", "configs/final_p2/")
STAGE_DIRS = {"t1": "configs/final/", "t3": "configs/final_t3/", "p2": "configs/final_p2/"}    # CC-4：分段鎖定，各段只保護自己的設定目錄


def locked_dirs(lock: Path) -> tuple:
    """TEST_LOCK 有 stages 時，只保護已鎖定 stage 的目錄；沒有 stages（舊格式或空檔）時保護全部。"""
    try:
        stages = {s.get("stage") for s in json.loads(lock.read_text(encoding="utf-8")).get("stages", [])}
    except Exception:
        stages = set()
    if not stages:
        return LOCKED_DIRS
    return tuple(d for st, d in STAGE_DIRS.items() if st in stages)


def runs_test_split(cmd: str) -> bool:
    return bool(TEST_SPLIT_RE.search(norm(cmd)))


def is_locked_config(rel_path: str) -> bool:
    return norm(rel_path).startswith(LOCKED_DIRS)


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    tool = data.get("tool_name", "")
    ti = data.get("tool_input", {}) or {}
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR", data.get("cwd", "."))).resolve()
    lock = root / "results" / "TEST_LOCK.json"

    def rel(p: str) -> str:
        try:
            return norm(str(Path(p).resolve().relative_to(root)))
        except Exception:
            return norm(p)

    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit", "Read"):
        path = ti.get("file_path") or ti.get("notebook_path") or ""
        r = rel(path)
        name = Path(path).name
        if name.startswith(".env") and name != ".env.example":
            block(f"{tool} {r}：.env 含金鑰，請改用環境變數（由使用者自行編輯 .env）")
        if tool != "Read" and r.startswith("data/raw/"):
            block(f"{tool} {r}：data/raw/ 是唯讀的原始資料；請把建議寫到 data/interim/ 並告知使用者")
        if tool != "Read" and lock.exists() and norm(r).startswith(locked_dirs(lock)):
            block(f"{tool} {r}：test 已鎖定（results/TEST_LOCK.json），final 設定不可再改")
        sys.exit(0)

    if tool == "Bash":
        cmd = ti.get("command", "")
        c = norm(cmd)
        if re.search(r"\bgit\s+push\b", c):
            block("git push 由使用者手動執行")
        if re.search(r"(^|[\s;&|])(cat|type|more|less|head|tail|Get-Content)\s+[^|;&]*\.env(\s|$)", c) or re.search(r"\bprintenv\b|\benv\s*$", c):
            block("不要讀取或印出 .env／環境變數")
        m = re.search(r"\bgit\s+add\b(.*)", c)
        if m:
            for tok in m.group(1).split():
                if re.search(r"(^|/)\.env($|\.)", tok) and not tok.endswith(".env.example"):
                    block("不要把 .env 加進 git")
                if tok.startswith(("data/", "./data/")) and not re.search(r"(manifest_[a-z_]+\.csv|README\.md)$", tok):
                    block("data/ 只有 manifest_*.csv 與 README.md 可以進 git（其餘是資料或可重建產物）")
                if tok in ("-A", "--all", ".", "*"):
                    block("請明確列出要加入的檔案（避免誤加 .env 或資料）")
        if "data/raw" in c and re.search(r"(\brm\b|\bmv\b|\bdel\b|\bmove\b|\bsed\s+-i|\btruncate\b|>\s*\S*data/raw|\bcp\b[^;&|]*\s\S*data/raw\S*\s*$|Remove-Item|Set-Content|Out-File)", c):
            block("不可修改 data/raw/（唯讀）")
        if runs_test_split(c) and not lock.exists():
            block("尚未鎖定 test（請先完成 val 調參並執行 /lock-final）")
        sys.exit(0)
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
