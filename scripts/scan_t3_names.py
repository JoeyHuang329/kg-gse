"""T3 鎖定前審查 B-1（2026-12-09）：以新句型掃描未遮蔽的人名，列出候選（不自動判定）。

新句型（parse_cases 的 (0)(a)(b) 沒涵蓋）：
  N1：「(使)角色詞＋姓氏開頭的 3 字＋動作／部位詞」（例：使罹災者＋全名＋戴用…；罹災者＋全名＋胸腹部…）
  （尾字涵蓋動作、部位、傷勢詞，以及列舉與標點）
候選的 3 字須通過 cases._is_name（姓氏開頭、NAME_STOP 停用詞、name_decisions 的 n）。原報告已去識別的「陳員」「林罹災者」「陳姓」不算。

判定記在 data/interim/cases/name_decisions_t3.csv（CC-34；v1 已凍結，不放進 name_decisions.csv，否則 test_leakage 會要求 v1 改版）。
輸出 data/interim/cases/t3_name_scan.csv（不進 git）：scope、case_id、field、candidate、context（前後各 12 字）、in_decisions。
scope：test_t3_150（T3 輸入：cases＋fewshot）、val_tune20（已送 Colab）、b12_val5（已送 API）、v1_<split>（只計數）。

第二階段（74 §2.3(d)）：`--split test_rest_218`（或 val60）只掃 data/interim/t3/<split>/ 的 cases＋fewshot（已依 name_decisions 遮蔽後的
T3 輸入），用 N1 句型與 cases.find_names（parse_cases 的規則）兩種方式；命中寫 data/interim/t3/<split>/name_scan.md（含前後文，
不進 git），終端機只印計數。判定仍記在 name_decisions_t3.csv（CC-34），確認後重跑 make_t3_inputs 才會遮蔽。

用法：python scripts/scan_t3_names.py
      python scripts/scan_t3_names.py --split test_rest_218
"""
from __future__ import annotations
import csv, json, re, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse import cases as C  # noqa: E402

ROLE = r"(?:罹災者|勞工|員工|目擊者|證人|技術員|雇主|負責人|工地主任|領班|司機|工人|現場人員)"
TAIL = (r"(?=戴|佩|穿|使用|操作|駕駛|胸|腹|頭|頸|肩|手|腳|足|腿|背|臉|面|身|全身|受|傷|死|於|在|從|自|站|攀|進|至|到|"
        r"、|及|與|和|等|,|，|。|之|的|因|遭|被|正|則|即|也|亦|共同|稱|表示|說)")
N1 = re.compile(r"使?" + ROLE + r"(?P<name>[一-鿿]{3})" + TAIL)
OUT = ROOT / "data" / "interim" / "cases" / "t3_name_scan.csv"
DEC = ROOT / "data" / "interim" / "cases" / "name_decisions.csv"


def decisions() -> tuple[set[str], set[str]]:
    y, n = set(), set()
    for dec in (DEC, DEC.with_name("name_decisions_t3.csv")):
        if dec.exists():
            with dec.open(encoding="utf-8-sig") as f:
                for r in csv.DictReader(f):
                    (y if r["decision"].strip().lower() == "y" else n).add(r["name"].strip())
    return y, n


def scan(text: str):
    for m in N1.finditer(text or ""):
        nm = m.group("name")
        if "○" in nm or not C._is_name(nm):
            continue
        yield nm, text[max(0, m.start() - 12):m.end() + 12]


def load(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def scan_split(split: str) -> int:
    """第二階段：只掃一個 T3 輸入資料夾；輸出 name_scan.md（data/ 下），回報計數。"""
    y, n = decisions()
    C.use_name_decisions(yes=(), no=n)
    t3 = ROOT / "data" / "interim" / "t3" / split
    cs = load(t3 / "cases.jsonl")
    few = load(t3 / "fewshot.jsonl")
    hits, seen = [], set()
    for src, rows in (("cases", cs), ("fewshot", few)):
        for c in rows:
            txt = c.get("X_main") or ""
            found = [(nm, ctx, "N1") for nm, ctx in scan(txt)]
            for nm in C.find_names(txt):
                if "○" in nm:
                    continue
                i = txt.find(nm)
                found.append((nm, txt[max(0, i - 12):i + len(nm) + 12], "find_names"))
            for nm, ctx, rule in found:
                if (c["case_id"], nm) in seen:
                    continue
                seen.add((c["case_id"], nm))
                hits.append({"src": src, "case_id": c["case_id"], "candidate": nm, "rule": rule, "context": ctx,
                             "in_decisions": "y" if nm in y else ("n" if nm in n else "")})
    md = [f"# {split} 人名掃描（74 §2.3(d)；含案情前後文，只放 data/ 下，不進 git）", "",
          f"- 案件 {len(cs)} 案＋few-shot {len(few)} 案；命中 {len(hits)} 筆（{len({h['case_id'] for h in hits})} 案）。",
          "- in_decisions：y＝已在 name_decisions 確認為人名（輸入層應已遮蔽；出現代表遮蔽失敗）；n＝已確認不是人名；空白＝新命中。",
          "- 判定請記在 data/interim/cases/name_decisions_t3.csv（name, decision＝y/n），再重跑 make_t3_inputs.py --split "
          f"{split} --stage p2。", "", "| # | 來源 | case_id | 候選 | 規則 | 前後文 | in_decisions |", "|---|---|---|---|---|---|---|"]
    md += [f"| {i} | {h['src']} | {h['case_id']} | {h['candidate']} | {h['rule']} | {h['context'].replace('|', '｜')} | "
           f"{h['in_decisions']} |" for i, h in enumerate(hits, 1)]
    (t3 / "name_scan.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    from collections import Counter as _C
    print(json.dumps({"split": split, "n_cases": len(cs), "n_hits": len(hits), "n_cases_with_hits": len({h["case_id"] for h in hits}),
                      "by_rule": dict(_C(h["rule"] for h in hits)), "by_decision": dict(_C(h["in_decisions"] or "new" for h in hits)),
                      "out": str((t3 / "name_scan.md").relative_to(ROOT))}, ensure_ascii=False))
    return 0


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--split":
        return scan_split(sys.argv[2])
    y, n = decisions()
    C.use_name_decisions(yes=(), no=n)          # 已確認的 y 另外標示；這裡只看規則能否找到
    rows, counts = [], Counter()
    t3 = ROOT / "data" / "interim" / "t3"
    scopes = [("test_t3_150", load(t3 / "test_t3_150" / "cases.jsonl") + load(t3 / "test_t3_150" / "fewshot.jsonl")),
              ("val_tune20", load(t3 / "val_tune" / "cases.jsonl") + load(t3 / "val_tune" / "fewshot.jsonl")),
              ("b12_val5", load(t3 / "val_tune" / "cases.jsonl")[:5] + load(t3 / "val_tune" / "fewshot.jsonl"))]
    v1 = ROOT / "data" / "processed" / "v1"
    for sp in ("train", "val_tune", "calib", "test"):
        scopes.append((f"v1_{sp}", load(v1 / f"{sp}.jsonl")))
    for scope, cs in scopes:
        seen = set()
        for c in cs:
            for nm, ctx in scan(c.get("X_main") or ""):
                if (c["case_id"], nm) in seen:
                    continue
                seen.add((c["case_id"], nm))
                counts[scope] += 1
                rows.append({"scope": scope, "case_id": c["case_id"], "field": "X_main", "candidate": nm,
                             "context": ctx, "in_decisions": "y" if nm in y else ""})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["scope", "case_id", "field", "candidate", "context", "in_decisions"])
        w.writeheader(); w.writerows(rows)
    print(json.dumps({"out": str(OUT.relative_to(ROOT)), "candidates_by_scope": dict(counts)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
