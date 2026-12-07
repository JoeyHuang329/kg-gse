"""統計相容字元（61 §1.1、63 §1.1）：康熙部首、部首補充、相容表意字。

用法：python scripts/count_compat_chars.py
掃描：data/interim/laws/*.json（所有字串欄位）＋ data/raw/os_docs/reports/**/*.pdf 的抽取文字（原文，未正規化；只讀）。
輸出：data/interim/compat_chars.json
  {"fold": {...現行折疊表（內建＋既有 json 的 fold，人工確認過）...},
   "candidates": {字元: {"name", "nfkc", "count", "sources"}}   ← 部首補充字中 NFKC 不變、且不在 fold 的；**不自動加入 fold**
   "summary": {...}, "per_char": {...}}
人工確認後，把候選搬進 "fold"（下一次執行會保留 fold）。
"""
from __future__ import annotations
import collections, json, sys, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.textnorm import RANGES, compat_chars, load_fold, FOLD_PATH  # noqa: E402


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from _strings(v)


def kind_of(ch: str) -> str:
    o = ord(ch)
    return next(k for k, (lo, hi) in RANGES.items() if lo <= o <= hi)


def main() -> int:
    per = collections.Counter()
    src = collections.defaultdict(collections.Counter)
    for f in sorted((ROOT / "data/interim/laws").glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        for s in _strings(d):
            for ch, n in compat_chars(s).items():
                per[ch] += n; src[ch]["laws"] += n
    from kggse.cases import pdf_text_raw
    n_pdf = 0
    for p in sorted((ROOT / "data/raw/os_docs/reports").rglob("*")):
        if p.suffix.lower() != ".pdf":
            continue
        n_pdf += 1
        pub = p.relative_to(ROOT / "data/raw/os_docs/reports").parts[0]
        for ch, n in compat_chars(pdf_text_raw(str(p))).items():
            per[ch] += n; src[ch][f"reports/{pub}"] += n
    fold = load_fold()
    existing = {}
    if FOLD_PATH.exists():
        try:
            existing = json.loads(FOLD_PATH.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            existing = {}
    fold.update(existing.get("fold", {}))
    cands = {}
    for ch, n in per.items():
        nf = unicodedata.normalize("NFKC", ch)
        if kind_of(ch) == "radical_supp" and nf == ch and ch not in fold:
            cands[ch] = {"name": unicodedata.name(ch, "?"), "nfkc": nf, "count": n, "sources": dict(src[ch])}
    summary = {k: {"distinct": sum(1 for c in per if kind_of(c) == k), "count": sum(n for c, n in per.items() if kind_of(c) == k)}
               for k in RANGES}
    summary["by_source"] = {s: sum(src[c][s] for c in per) for s in sorted({s for c in per for s in src[c]})}
    summary["n_report_pdfs"] = n_pdf
    out = {"fold": dict(sorted(fold.items())), "candidates": cands, "summary": summary,
           "per_char": {c: {"kind": kind_of(c), "nfkc": unicodedata.normalize("NFKC", c), "count": n, "sources": dict(src[c])}
                        for c, n in per.most_common()}}
    FOLD_PATH.parent.mkdir(parents=True, exist_ok=True)
    FOLD_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for k in RANGES:
        print(f"{k:13s} 相異 {summary[k]['distinct']:4d}  次數 {summary[k]['count']:6d}")
    print("依來源：" + "、".join(f"{s} {n}" for s, n in summary["by_source"].items()))
    print("前 20：" + "  ".join(f"{c}→{unicodedata.normalize('NFKC', c)}×{n}" for c, n in per.most_common(20)))
    print(f"部首補充候選（NFKC 無對應、未在 fold）：{len(cands)} → " + "  ".join(f"{c}×{v['count']}" for c, v in cands.items()))
    print(f"-> {FOLD_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
