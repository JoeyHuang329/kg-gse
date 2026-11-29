"""P2：圖譜抽查清單（固定種子 20261129；分層、盡量分散法規）。

    python -m kggse.stages.spot_checks --config configs/data.yaml

輸出  data/interim/kg/spot_refers_to_20.md   REFERS_TO 20 筆（internal 6、relative 6、external 8；external 都是跨法規）
      data/interim/kg/spot_defines_20.md     DEFINES 20 筆（來源條文片段、Term 節點、定義文字）
      data/interim/kg/spot_formula_5.md      公式 5 筆（含至少 1 個 STACKED_FRACTION、1 個 LOOKUP_IN；並含吊籠 §9 變數 F）
每筆：來源節點 ID、來源條文片段（關鍵字前後 40 字，關鍵字以【】標出）、解析出的目標節點 ID、目標條文原文（截斷）、勾選欄。
抽查結果（人工勾選）交回後，把正確率寫進資料卡。
"""
from __future__ import annotations
import json, random, re
from collections import defaultdict
from pathlib import Path

from .common import ROOT, load_config, parse_args

SEED = 20261129
CHECK = "☐ 正確　☐ 錯誤"


def load_kg(kg_dir: Path):
    nodes = {}
    for l in (kg_dir / "legal_nodes.jsonl").read_text(encoding="utf-8").splitlines():
        d = json.loads(l)
        nodes[d["node_id"]] = d
    edges = [json.loads(l) for l in (kg_dir / "legal_edges.jsonl").read_text(encoding="utf-8").splitlines()]
    return nodes, edges


def spread(items: list, n: int, key, rng: random.Random) -> list:
    """分散抽樣：依 key（法規）分組、組內洗牌、輪流各取一個。"""
    groups: dict = defaultdict(list)
    for it in items:
        groups[key(it)].append(it)
    for g in groups.values():
        rng.shuffle(g)
    order = sorted(groups)
    rng.shuffle(order)
    out = []
    while len(out) < n and any(groups.values()):
        for k in order:
            if groups[k] and len(out) < n:
                out.append(groups[k].pop())
    return out


def trunc(t: str | None, n: int = 200) -> str:
    t = re.sub(r"\s+", " ", t or "").strip()
    return t if len(t) <= n else t[:n] + "…"


def node_text(nodes: dict, nid: str) -> str:
    """節點原文；項／款若有子節點，把子節點（款、目）原文接在後面（Paragraph 節點的 text 只有項的引言）。"""
    n = nodes.get(nid)
    if not n:
        return "（節點不存在）"
    base = n.get("text_norm") or n.get("text") or n.get("definition") or n.get("expr") or ""
    if n["type"] in ("Paragraph", "Subparagraph"):
        kids = sorted((k for k in nodes if k.startswith(nid + "/") and k.count("/") == nid.count("/") + 1 and nodes[k]["type"] in ("Subparagraph", "BasisCategory", "Item")),
                      key=lambda k: nodes[k].get("num", 0))
        base += "".join(" " + (nodes[k].get("text_norm") or nodes[k].get("text") or "") for k in kids)
    return base


def write_refers(nodes, edges, rng, path: Path) -> list[dict]:
    pool = defaultdict(list)
    for e in edges:
        if e["rel"] == "REFERS_TO" and e.get("ctx"):
            pool[e["ref_kind"]].append(e)
    law = lambda e: e["src"].split("@")[0]
    ext = [e for e in pool["external"] if e["src"].split("@")[0] != e["dst"].split("@")[0]]
    pick = spread(pool["internal"], 6, law, rng) + spread(pool["relative"], 6, law, rng) + spread(ext, 8, law, rng)
    L = ["# 抽查：REFERS_TO（20 筆；internal 6、relative 6、external 8）", "",
         f"種子 {SEED}；依法規分散抽樣。請判斷：**來源片段中標【】的參照，是否真的指向「解析出的目標」**（條號、項、法規與版本）。",
         "external 的目標版本＝來源版本施行日當時有效的版本；若來源版本日期是假設的（EFFECTIVE_DATE_ASSUMED），版本選擇可能受影響，請在備註欄說明。", ""]
    for i, e in enumerate(pick, 1):
        dst_art = e.get("dst_article") or e["dst"]
        L += [f"### [{i}] {e['ref_kind']}（{e.get('via') or '無前綴'}）", "",
              f"- 來源節點：`{e['src']}`（{e.get('src_paragraph') or '全條'}）",
              f"- 來源條文片段：{e['ctx']}",
              f"- 解析出的目標：`{e['dst']}`",
              f"- 目標條文原文（{'項' if nodes[e['dst']]['type'] != 'Article' else '條'}）：{trunc(node_text(nodes, e['dst']), 220)}",
              "", CHECK, ""]
    path.write_text("\n".join(L), encoding="utf-8")
    return pick


def write_defines(nodes, edges, rng, path: Path) -> list[dict]:
    terms = [n for n in nodes.values() if n["type"] == "Term"]
    pick = spread(terms, 20, lambda n: n["law"], rng)
    L = ["# 抽查：DEFINES／Term（20 筆）", "",
         f"種子 {SEED}；依法規分散抽樣。請判斷：**Term 的詞與定義是否正確切出**（詞沒有多切或少切、定義沒有混進下一款或前一款）。", ""]
    for i, n in enumerate(pick, 1):
        art = nodes[n["defined_in"]]
        txt = re.sub(r"\s+", "", art.get("text_norm") or art["text"])
        at = txt.find(n["term"] + "：")
        if at < 0:
            at = txt.find(n["term"])
        from ..kg_builder import ctx_snippet
        L += [f"### [{i}] {n['term']}", "",
              f"- 來源節點（條）：`{n['defined_in']}`",
              f"- 來源條文片段：{ctx_snippet(txt, max(at, 0), n['term'], 40)}",
              f"- 解析出的 Term 節點：`{n['node_id']}`",
              f"- 切出的定義：{trunc(n['definition'], 200)}", "", CHECK, ""]
    path.write_text("\n".join(L), encoding="utf-8")
    return pick


def write_formulas(nodes, edges, rng, path: Path) -> list[dict]:
    forms = [n for n in nodes.values() if n["type"] == "Formula" and "LAYOUT_UNRELIABLE" not in n["flags"]]
    lookup_vars = {e["src"] for e in edges if e["rel"] == "LOOKUP_IN"}
    var_of = defaultdict(list)
    for e in edges:
        if e["rel"] == "VARIABLE_OF":
            var_of[e["dst"]].append(e["src"])
    has_lookup = lambda f: any(v in lookup_vars for v in var_of[f["node_id"]])
    pick: list[dict] = []
    def add(f):
        if f and f not in pick:
            pick.append(f)
    add(next((f for f in forms if "STACKED_FRACTION" in f["flags"] and has_lookup(f) and "升降機" in f["node_id"]), None)
        or next((f for f in forms if "STACKED_FRACTION" in f["flags"]), None))
    add(next((f for f in forms if has_lookup(f) and f not in pick), None))
    add(next((f for f in forms if f["node_id"].startswith("吊籠安全檢查構造標準@2019-11-11/a9/") and any(nodes[v]["symbol"] == "F" for v in var_of[f["node_id"]])), None))
    rest = [f for f in forms if f not in pick]
    for f in spread(rest, 5 - len(pick), lambda f: f["law"], rng):
        add(f)
    L = ["# 抽查：公式（5 筆）", "",
         f"種子 {SEED}（含強制納入：升降機 §8 的三行分數＋LOOKUP_IN、吊籠 §9 的變數 F）。請判斷：算式是否正確（STACKED_FRACTION 是否合併成 (分子)/(分母)）、"
         "變數說明是否完整（含 1. 2. 子項）、『如附表』是否連到正確附表。", ""]
    for i, f in enumerate(pick, 1):
        aid = f["node_id"].rsplit("/formula", 1)[0]
        art = nodes[aid]
        vs = [nodes[v] for v in var_of[f["node_id"]]]
        lk = [e for e in edges if e["rel"] == "LOOKUP_IN" and e["src"] in {v["node_id"] for v in vs}]
        L += [f"### [{i}] {f['node_id']}", "",
              f"- 來源條文（節錄）：{trunc(art.get('text_norm') or art['text'], 420)}",
              f"- 解析出的算式：`{f['expr']}`{'　【STACKED_FRACTION】' if 'STACKED_FRACTION' in f['flags'] else ''}",
              "- 變數：" + "；".join(f"{v['symbol']}＝{trunc(v['description'], 80)}" for v in sorted(vs, key=lambda v: v['symbol'])),
              "- LOOKUP_IN：" + ("；".join(f"{e['src'].rsplit('/', 1)[-1]} → `{e['dst']}`（{trunc(nodes[e['dst']].get('title') or '', 30)}，{nodes[e['dst']].get('kind')}）" for e in lk) or "（無）"),
              "", CHECK, ""]
    path.write_text("\n".join(L), encoding="utf-8")
    return pick


def main() -> None:
    args = parse_args("P2 spot_checks")
    cfg = load_config(args.config)
    kg = ROOT / cfg.get("interim", "data/interim") / "kg"
    nodes, edges = load_kg(kg)
    rng = random.Random(SEED)
    r = write_refers(nodes, edges, random.Random(SEED), kg / "spot_refers_to_20.md")
    d = write_defines(nodes, edges, random.Random(SEED + 1), kg / "spot_defines_20.md")
    f = write_formulas(nodes, edges, random.Random(SEED + 2), kg / "spot_formula_5.md")
    print(json.dumps({"refers_to": len(r), "defines": len(d), "formula": len(f)}))


if __name__ == "__main__":
    main()
