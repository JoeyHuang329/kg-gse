"""qual_3 的整理（V-04；eval.yaml t3.qual_3；CC-32 (5)）：不算指標，只供質性分析。

規則（eval.yaml，決定性、不抽樣）：依 test_t3_60 的固定順序，取前 3 個「G1 至少選對一條 gold_specific」的案件。
gold 只在本機：用 score_t3.py 的 G1 逐案檔（已判定）挑案件，再從 qual run（Colab 對 G1 前 60 案中有選出條文的案件都生成了理由）取理由。
輸出（不進 git；V-14）：data/interim/qual/qual3.md——每案：事故日、案情摘要、G1 選出的條文（標出是否在 gold）、gold 條文、
理由全文，以及給使用者勾選的欄位（理由是否只依案情與條文、是否有事實錯誤、是否可用於報告）。

用法：python scripts/make_qual3.py --g1-scores data/interim/t3_scores/test/t3_g1_test.jsonl --qual-run t3_qual_test --split test_t3_150 --first 60
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.stages.common import runs_root  # noqa: E402
from kggse.t3 import cite_str, load_jsonl  # noqa: E402


def pick(order: list[str], g1: dict[str, dict], qual: dict[str, dict], k: int = 3) -> list[str]:
    out = []
    for cid in order:
        r = g1.get(cid)
        if r and set(r["pred"]) & set(r["gold"]) and cid in qual:
            out.append(cid)
            if len(out) == k:
                break
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--g1-scores", required=True)
    ap.add_argument("--qual-run", required=True)
    ap.add_argument("--split", default="test_t3_150")
    ap.add_argument("--first", type=int, default=60)
    ap.add_argument("--out", default=str(ROOT / "data" / "interim" / "qual" / "qual3.md"))
    a = ap.parse_args()
    cases = load_jsonl(ROOT / "data" / "interim" / "t3" / a.split / "cases.jsonl")
    order = [c["case_id"] for c in cases][:a.first]
    byid = {c["case_id"]: c for c in cases}
    g1 = {r["case_id"]: r for r in load_jsonl(Path(a.g1_scores))}
    qual = {r["case_id"]: r for r in load_jsonl(runs_root() / a.qual_run / "outputs.jsonl")}
    sel = pick(order, g1, qual)
    lines = [f"# qual_3（{a.split} 的前 {a.first} 案，依固定順序取前 3 個「G1 至少選對一條 gold」的案件）", "",
             f"選出：{len(sel)} 案（規則見 configs/final/eval.yaml t3.qual_3；不算指標，V-04）。", ""]
    for i, cid in enumerate(sel, 1):
        c, r, q = byid[cid], g1[cid], qual[cid]
        gold = set(r["gold"])
        lines += [f"## 案例 {i}（{cid}；事故日 {c['event_date']}）", "", "**案情摘要**", "", c["X_main"].strip(), "",
                  "**G1 選出的條文**：" + "、".join(f"{cite_str(x)}{'（在 gold）' if x in gold else '（不在 gold）'}" for x in r["pred"]),
                  "", "**gold**：" + "、".join(cite_str(x) for x in r["gold"]), "", "**理由（Qwen3-8B）**", "", (q.get("rationale") or "").strip(), "",
                  "**請勾選**", "- [ ] 理由只依案情事實與條文內容（沒有引入外部資訊）",
                  "- [ ] 理由沒有事實錯誤", "- [ ] 可以放進報告（摘要後）", "- 備註：", ""]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{a.out}：{len(sel)} 案 {sel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
