"""SessionStart hook：把「現在在哪個階段、下一步、待確認、花費」注入新對話（含 /compact、/clear 之後）。
stdout 的內容會成為 Claude 的上下文；保持精簡（< 60 行）。"""
from __future__ import annotations
import json, os, re, datetime as dt
from pathlib import Path

root = Path(os.environ.get("CLAUDE_PROJECT_DIR", ".")).resolve()


def section(md: str, title: str, max_lines: int = 12) -> str:
    m = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", md, flags=re.M | re.S)
    if not m:
        return ""
    lines = [l for l in m.group(1).strip().splitlines() if l.strip()][:max_lines]
    return "\n".join(lines)


def main() -> None:
    out = [f"[session_context] 今天 {dt.date.today().isoformat()}；專案 {root.name}"]
    p = root / "PROGRESS.md"
    if p.exists():
        md = p.read_text(encoding="utf-8")
        for t in ("現在", "下一步（下一個工作階段第一件事）", "待使用者確認"):
            s = section(md, t)
            if s:
                out.append(f"## {t}\n{s}")
    led = root / "runs" / "_ledger" / "llm_ledger.jsonl"
    if led.exists():
        usd = 0.0
        for l in led.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(l)
                if not r.get("cached"):
                    usd += float(r.get("usd", 0))
            except Exception:
                pass
        out.append(f"API 累計花費：US${usd:.2f}")
    out.append("硬規則：data/raw 唯讀｜不碰 .env｜不 git push｜TEST_LOCK 前不跑 test｜付費 API 只經 llm_client｜不用前期程式")
    if (root / "results" / "TEST_LOCK.json").exists():
        out.append("注意：test 已鎖定，configs/final/ 不可修改。")
    print("\n".join(out))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
