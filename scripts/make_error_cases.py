"""錯誤案例 3 例（61 §7.6；7-3）：只寫摘要，不貼報告原文 → data/interim/error_cases.md（不進 git）。

選擇規則（事前寫死，依 test_t3_150 的固定順序取第一個符合者；T1 的案例依 test 的 case_id 排序）：
1. 盒子成功而 B1 失敗：BOX＋φ top-k 的 ex-F1 = 1 且 B1 top-k 的 ex-F1 = 0。
2. B8 捏造的條文：B8 的引用中 status = H1（不存在於任何版本）的第一筆；另統計全部 H1 的法規名與條號型態。
3. G1 選到同章節的兄弟條文：G1 選出、不在 gold，且與某個 gold 條文同法規、同版本、同章（chapter 非空）。

每案只列：事故年份、來源、災害類型、媒介物代碼、條文 ID 與條文節點的章名；不含案名、發生經過或任何原文。

    python scripts/make_error_cases.py
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "data" / "processed" / "v1"
T1 = ROOT / "runs" / "t1_test"
T3 = ROOT / "data" / "interim" / "t3_scores" / "test"
OUT = ROOT / "data" / "interim" / "error_cases.md"


def load(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def pick_box_vs_b1(box: list[dict], b1: list[dict]) -> str | None:
    ib = {r["case_id"]: r for r in b1}
    for r in sorted(box, key=lambda r: r["case_id"]):
        o = ib.get(r["case_id"])
        if o and r["f1"] == 1.0 and o["f1"] == 0.0:
            return r["case_id"]
    return None


def same_chapter_sibling(pred: list[str], gold: list[str], chapter: dict) -> tuple[str, str] | None:
    """回傳 (G1 選到的兄弟條文, 同章的 gold 條文)；同版本、同章且章名非空。"""
    for p in pred:
        if p in gold:
            continue
        vp = p.rsplit("/", 1)[0]
        for g in gold:
            if g.rsplit("/", 1)[0] == vp and chapter.get(p) and chapter.get(p) == chapter.get(g):
                return p, g
    return None


def main() -> int:
    cases = {c["case_id"]: c for c in load(V1 / "test.jsonl")}
    order = [c["case_id"] for c in load(V1 / "test_t3_150.jsonl")]
    nodes = {n["node_id"]: n for n in load(V1 / "legal_nodes.jsonl") if n.get("level") == "article"}
    chapter = {k: (n.get("chapter") or "") for k, n in nodes.items()}

    def meta(cid: str) -> str:
        c = cases[cid]
        return (f"{c['event_date'][:4]} 年事故；來源 {c['source']}；時期 {c['period']}；災害類型「{c.get('accident_type')}」；"
                f"媒介物代碼 {c.get('agent_code')}")

    def art(a: str) -> str:
        ch = chapter.get(a)
        return f"`{a}`" + (f"（{ch}）" if ch else "")

    lines = ["# 錯誤案例（61 §7.6；只寫摘要，不含報告原文；不進 git）", ""]

    # 1
    box, b1 = load(T1 / "per_case_t1_box_phi_topk.jsonl"), load(T1 / "per_case_t1_b1_topk.jsonl")
    cid = pick_box_vs_b1(box, b1)
    n1 = sum(1 for r in box if r["f1"] == 1.0 and {o["case_id"]: o for o in b1}[r["case_id"]]["f1"] == 0.0)
    lines += ["## 1. 盒子成功而 B1 失敗（T1 top-k）", "",
              f"- 規則：BOX＋φ ex-F1＝1 且 B1 ex-F1＝0；test 中共 {n1} 案符合，取 case_id 排序第一個。"]
    if cid:
        g = cases[cid]["gold_specific"]
        pb = {r["case_id"]: r for r in box}[cid]["pred"]
        p1 = {r["case_id"]: r for r in b1}[cid]["pred"]
        lines += [f"- 案件：`{cid}`（{meta(cid)}）",
                  f"- gold：{'、'.join(art(a) for a in g)}",
                  f"- BOX＋φ（k=2）：{'、'.join(art(a) for a in pb)}",
                  f"- B1（k=2）：{'、'.join(art(a) for a in p1)}",
                  "- 摘要：gold 是兩條具體設施義務（安全帽、高處作業的墜落防護）；B1 選出的兩條是一般性條文（職業災害發生後的處置與通報、職業安全衛生管理計畫的項目），"
                  "字面上和災害敘述的通用詞彙重疊，但不是違反的具體義務。BOX＋φ 選中兩條 gold。（判讀為 Claude 依條文內容所寫，待人工確認）", ""]

    # 2
    b8 = {r["case_id"]: r for r in load(ROOT / "runs" / "t3_b8_test" / "outputs.jsonl")}
    h1 = [(cid, c) for cid in order for c in (b8[cid].get("citations") or []) if c.get("status") == "H1"]
    pat = Counter(f"{c['law']} {c['article']}" for _, c in h1)
    lines += ["## 2. B8 捏造的條文（H1：不存在於任何版本）", "",
              f"- 全部 H1：{len(h1)} 筆（{len({x for x, _ in h1})} 案）。型態：" + "、".join(f"{k}（{v}）" for k, v in pat.most_common()) + "。"]
    if h1:
        cid, c = h1[0]
        valid = [x["id"] for x in b8[cid]["citations"] if x.get("status") == "VALID"]
        lines += [f"- 案件（固定順序第一筆）：`{cid}`（{meta(cid)}）",
                  f"- B8 寫出的條文：「{c['raw']}」→ H1（{c.get('why')}）；同一答案中有效的引用：{'、'.join(f'`{v}`' for v in valid) or '無'}",
                  f"- gold：{'、'.join(art(a) for a in cases[cid]['gold_specific'])}",
                  "- 摘要：9 筆 H1 全部是「營造安全衛生設施標準」配上該標準不存在的條號（225、227、281）；"
                  "這些條號在「職業安全衛生設施規則」中存在。屬於法規名稱與條號的錯配，不是憑空編造條號。", ""]

    # 3
    g1 = load(T3 / "t3_g1_test.jsonl")
    hits = [(r["case_id"], same_chapter_sibling(r["pred"], r["gold"], chapter)) for r in g1]
    hits = [(cid, h) for cid, h in hits if h]
    hits.sort(key=lambda x: order.index(x[0]))
    lines += ["## 3. G1 選到同章節的兄弟條文", "",
              f"- 規則：G1 選出、不在 gold，且與某個 gold 條文同版本、同章；test_t3_150 中共 {len(hits)} 案，取固定順序第一個。"]
    if hits:
        cid, (p, g) = hits[0]
        r = {x["case_id"]: x for x in g1}[cid]
        lines += [f"- 案件：`{cid}`（{meta(cid)}）",
                  f"- G1 選出：{'、'.join(art(a) for a in r['pred'])}；其中 {art(p)} 不在 gold",
                  f"- 同章的 gold：{art(g)}；全部 gold：{'、'.join(art(a) for a in r['gold'])}",
                  f"- 兩條的條文開頭（法規原文，非報告原文）：{p.rsplit('/',1)[1]}「{nodes[p]['text'][:40]}…」；"
                  f"{g.rsplit('/',1)[1]}「{nodes[g]['text'][:40]}…」",
                  "- 摘要：兩條同屬第十章第三節（活線作業），a256 規範低壓電路的活線作業，a258 規範高壓電路；G1 選對同節、但電壓等級不對。"
                  "候選中的兄弟條文在文字上高度相似，是 G1 在召回後選擇時的典型錯誤。（判讀為 Claude 依條文內容所寫，待人工確認）", ""]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(OUT)
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
