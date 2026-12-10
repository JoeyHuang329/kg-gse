"""報告數字一致性檢查（76 §3 的 4-2）：只檢查，不修改。

從報告（預設 report/report_tanet.md）抽出：
- 小數（含百分比，例：0.561、99.7%、−0.004）；
- 「n/m」形式（例：11/15；全形斜線亦可）；
- 有千分位逗號的整數（例：1,245、38,815）。
跳過：YAML 前言中的 {{待填}}、行間公式（$$…$$）、參考文獻章、HTML 註解、`程式碼`、章節編號、模型版本（Sonnet 5.5 等）。行內公式（$…$）中的數字照常檢查。

來源（預設）：results/ 下所有 .md 與 .json（含 tables/、p2/；不含人寫的 draft_*.md 與 report_draft.md）、
data/processed/v1/DATA_CARD.md（make_datacard 產生），
以及鎖定的設定檔 configs/final*/ *.yaml（超參數、λ̂、門檻；結果中標「設定」）。
比對規則：
- 精確：來源中有同一個字串（去千分位後；百分比與小數互換，例：99.7% ↔ 0.997）；
- 四捨五入：來源中有數值 v，round(v, 報告的小數位數) 等於報告的數字（只對 ≥ 2 位小數判定；1 位小數太容易巧合，列為「低精度」）；
- n/m：來源中有同一個「n/m」字串，或來源同時有 n 與 m（弱，標「分別出現」）。
輸出：每個數字一行（行號、數字、狀態、來源檔）；最後列出「找不到來源」的清單。有找不到的 → exit 1。

用法：python scripts/check_report_numbers.py [--report report/report_tanet.md] [--out data/interim/report_numbers.md]
"""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NUM_RE = re.compile(r"(?<![\w.])([−-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?%?|[−-]?\d+\.\d+%?|\d+\s*[/／]\s*\d+)(?![\w])")
SRC_NUM_RE = re.compile(r"[−-]?\d[\d,]*(?:\.\d+)?%?")


def default_sources() -> list[Path]:
    out = sorted(p for p in (ROOT / "results").rglob("*") if p.suffix in (".md", ".json") and p.is_file())
    out = [p for p in out if p.name != "report_draft.md" and not p.name.startswith("draft_")]   # 草稿（人寫的文字）不算來源
    dc = ROOT / "data" / "processed" / "v1" / "DATA_CARD.md"
    if dc.exists():
        out.append(dc)
    for d in sorted(ROOT.glob("configs/final*")):
        out += sorted(d.glob("*.yaml"))
    return out


def norm_num(tok: str) -> tuple[float, int, bool] | None:
    """字串 → (數值, 小數位數, 是否百分比)；百分比的數值已除以 100、小數位數已加 2。"""
    t = tok.replace("−", "-").replace(",", "").strip()
    pct = t.endswith("%")
    t = t.rstrip("%")
    try:
        v = float(t)
    except ValueError:
        return None
    d = len(t.split(".")[1]) if "." in t else 0
    return (v / 100, d + 2, True) if pct else (v, d, False)


def walk_json(x, acc: list):
    if isinstance(x, dict):
        for k, v in x.items():
            walk_json(k, acc); walk_json(v, acc)
    elif isinstance(x, list):
        for v in x:
            walk_json(v, acc)
    elif isinstance(x, bool) or x is None:
        return
    elif isinstance(x, (int, float)):
        acc.append(repr(x))
    elif isinstance(x, str):
        acc.append(x)


class Sources:
    def __init__(self, paths: list[Path]):
        self.texts: dict[str, str] = {}
        self.values: list[tuple[float, str, str]] = []                    # (數值, 原字串, 檔名)
        self.exact: dict[str, set[str]] = {}
        for p in paths:
            rel = str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)
            raw = p.read_text(encoding="utf-8", errors="replace")
            if p.suffix == ".json":
                acc: list = []
                try:
                    walk_json(json.loads(raw), acc)
                    raw = "\n".join(acc)
                except json.JSONDecodeError:
                    pass
            self.texts[rel] = raw
            for tok in SRC_NUM_RE.findall(raw):
                n = norm_num(tok)
                if n is None:
                    continue
                self.values.append((n[0], tok, rel))
                for key in self._keys(tok, n):
                    self.exact.setdefault(key, set()).add(rel)

    @staticmethod
    def _keys(tok: str, n) -> set[str]:
        v, d, _ = n
        return {f"{v:.{d}f}"} if d else {str(int(round(v))) if abs(v - round(v)) < 1e-12 else repr(v)}

    def find(self, tok: str) -> tuple[str, list[str]]:
        if re.search(r"[/／]", tok):
            a, b = re.split(r"\s*[/／]\s*", tok)
            hits = [f for f, t in self.texts.items() if re.search(rf"(?<!\d){a}\s*[/／]\s*{b}(?!\d)", t)]
            if hits:
                return "精確", hits
            ha = {f for v, s, f in self.values if v == float(a)}
            hb = {f for v, s, f in self.values if v == float(b)}
            both = sorted(ha & hb)
            return ("分別出現", both) if both else ("找不到", [])
        n = norm_num(tok)
        if n is None:
            return "找不到", []
        v, d, _ = n
        for key in self._keys(tok, n):
            if key in self.exact:
                return "精確", sorted(self.exact[key])
        if d >= 2:
            hits = sorted({f for x, s, f in self.values if abs(round(x, d) - v) < 10 ** (-d) / 2 - 1e-12 or round(x, d) == round(v, d)})
            if hits:
                return "四捨五入", hits
        elif d == 1:
            hits = sorted({f for x, s, f in self.values if round(x, 1) == round(v, 1)})
            return ("低精度", hits) if hits else ("找不到", [])
        return "找不到", []


def report_numbers(text: str) -> list[tuple[int, str, str]]:
    """(行號, 數字字串, 該行前後文) ；跳過前言待填、行間公式、參考文獻、註解與程式碼。"""
    out, in_refs, in_math, in_front = [], False, False, False
    lines = text.splitlines()
    sections = {m.group(1) for m in re.finditer(r"(?m)^#{2,3}\s*(\d+\.\d+)\s", text)}   # 本文的節號（交叉引用不是數據）
    for i, line in enumerate(lines, 1):
        s = line.strip()
        if i == 1 and s == "---":
            in_front = True
            continue
        if in_front:
            if s == "---":
                in_front = False
            if "{{" in s:
                continue
        if re.match(r"^#\s*參考文獻", s):
            in_refs = True
        if in_refs:
            continue
        if "$$" in s:                                                        # 行間公式；多行 aligned 的結尾是「\end{aligned}$$」
            if s.count("$$") % 2 == 1:
                in_math = not in_math
            continue
        if in_math:
            continue
        body = re.sub(r"<!--.*?-->|`[^`]*`|\{\{.*?\}\}|\[\d+(?:\]\s*,\s*\[\d+)*\]|fig/\S+|\{[^}]*width[^}]*\}", " ", line)
        body = re.sub(r"^\s*#+\s*[\d.]+", " ", body)                        # 章節編號
        body = re.sub(r"(Sonnet|Opus|Haiku|Qwen\d*|Claude)\s*[\d.]+", " ", body)   # 模型版本
        for m in NUM_RE.finditer(body):
            tok = m.group(1)
            if tok in sections and body[max(0, m.start() - 1):m.start()] in ("（", "(") \
                    and body[m.end():m.end() + 1] in ("）", ")"):
                continue                                                  # 「（7.7）」＝節的交叉引用
            out.append((i, tok, s[:60]))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default="report/report_tanet.md")
    ap.add_argument("--out", default=None, help="明細寫到這個檔（建議 data/interim/…）；預設只印摘要")
    a = ap.parse_args()
    rp = Path(a.report) if Path(a.report).is_absolute() else ROOT / a.report
    src = Sources(default_sources())
    rows = []
    for ln, tok, ctx in report_numbers(rp.read_text(encoding="utf-8")):
        st, files = src.find(tok)
        tag = "（設定）" if files and all(f.startswith("configs/") for f in files) else ""
        rows.append((ln, tok, st + tag, files[:3], ctx))
    miss = [r for r in rows if r[2].startswith("找不到")]
    cnt = {}
    for r in rows:
        k = r[2].replace("（設定）", "")
        cnt[k] = cnt.get(k, 0) + 1
    md = [f"# 報告數字檢查：{rp.relative_to(ROOT) if rp.is_relative_to(ROOT) else rp}", "",
          f"共 {len(rows)} 個數字：" + "、".join(f"{k} {v}" for k, v in sorted(cnt.items())), "",
          "| 行 | 數字 | 狀態 | 來源（前 3 個） |", "|---|---|---|---|"]
    md += [f"| {ln} | {tok} | {st} | {', '.join(fs)} |" for ln, tok, st, fs, _ in rows]
    md += ["", "## 找不到來源", ""] + ([f"- 第 {ln} 行：{tok}（{ctx}）" for ln, tok, _, _, ctx in miss] or ["- 無"])
    if a.out:
        op = Path(a.out) if Path(a.out).is_absolute() else ROOT / a.out
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(md[2])
    print("找不到來源：" + ("無" if not miss else ""))
    for ln, tok, _, _, ctx in miss:
        print(f"  第 {ln} 行：{tok}（{ctx}）")
    return 1 if miss else 0


if __name__ == "__main__":
    raise SystemExit(main())
