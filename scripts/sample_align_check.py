"""人工抽查檔（3-3 → 3-4 前；不進 git，含條文原文）：

1. data/interim/kg/align_check10.csv（V-07；64 的 3-4 第 2 步）
   test gold 中「train 出現過的 concept → 不同版本 ID 的條文」：每個 concept 一組（old_id＝train 中該 concept 最常見的條 ID，
   new_id＝test gold 的條 ID，兩者不同）。只從「內容有變」的組抽（對齊鏈上有 SAME 以外的類型，或去掉標點與項次標記後文字不同；
   內容沒變的組不需要人工判斷：同一義務是必然的），
   不足 10 組才補文字相同的組；seed 20261127。score＝沿相鄰版本對齊鏈的最小對齊分數（M2 alignment）；kinds＝鏈上的對齊類型。
   使用者填「同一義務？」（y／n）＋note。錯 ≥ 3 組 → 提高 data.yaml alignment.keep_tau（V-07；CC-19 起 concept_min_score 已刪除）。
2. data/interim/kg/refers_check10.csv（M2 遺留驗收「REFERS_TO 抽 10 條」）
   REFERS_TO 以（來源條, 來源項, 參照字串）為一組（範圍參照「第五條至第八條」→ 多個目標）；依 ref_kind 分層
   （internal 4、relative 3、external 3），每部法規最多一組；seed 20261127。使用者填「正確？」（y／n）＋note。
已填寫（判定欄非空）的檔案不覆寫。

用法：python scripts/sample_align_check.py
"""
from __future__ import annotations
import collections, csv, difflib, json, random, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.annotation import judged, read_rows, write_rows  # noqa: E402

INTERIM = ROOT / "data" / "interim"
V1 = ROOT / "data" / "processed" / "v1"
KG = INTERIM / "kg"
SEED = 20261127
ALIGN_COLS = ["old_id", "old_text", "new_id", "new_text", "score", "同一義務？", "note",
              "concept_id", "kinds", "text_ratio", "n_train_cases", "n_test_cases"]
REFERS_COLS = ["source_id", "source_text", "anchor", "target_ids", "flags", "正確？", "note", "target_text", "ref_kind"]


def law_texts() -> dict[str, str]:
    out = {}
    for f in sorted((INTERIM / "laws").glob("*@*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        for a in d["articles"]:
            out[f"{d['version_id']}/{a['key']}"] = " ".join((a.get("text_flat") or a.get("text") or "").split())
            for p in a.get("paragraphs") or []:
                def flat(n):
                    return n.get("text", "") + "".join(flat(c) for c in n.get("children", []))
                out[f"{d['version_id']}/{a['key']}/p{p['num']}"] = " ".join(flat(p).split())
    # CC-18a：項、款、目節點的文字（ID 與圖譜一致：只有一項的條，款＝<條>/p1/s<k>）
    for l in (KG / "legal_nodes.jsonl").read_text(encoding="utf-8").splitlines():
        n = json.loads(l)
        if n.get("type") in ("Paragraph", "Subparagraph", "Item", "BasisCategory") and n.get("text"):
            out.setdefault(n["node_id"], " ".join(n["text"].split()))
    return out


_DETAIL_ONLY = re.compile(r"^第[^條]+[項款目]$")


def refers_groups() -> "collections.OrderedDict":
    """REFERS_TO →（來源條, 來源項, 參照字串）組；列舉沿用的後續項款（「第十五條第一項、第二項」的「第二項」、
    「前條第二款、第三款」的「第三款」）併入前一組（CC-18b：它們是另外的邊，抽查時要一起看）。"""
    groups, last = collections.OrderedDict(), None
    for l in (KG / "legal_edges.jsonl").read_text(encoding="utf-8").splitlines():
        e = json.loads(l)
        if e["rel"] != "REFERS_TO":
            continue
        k = (e["src"], e.get("src_paragraph"), e["raw"])
        if (k not in groups and last is not None and last[:2] == k[:2] and _DETAIL_ONLY.match(e["raw"] or "")
                and e.get("via") in ("carried", "relative")):
            groups[last]["edges"].append(e)
            groups[last]["continuation"].append(e["dst"])
            continue
        g = groups.setdefault(k, {"edges": [], "kind": e["ref_kind"], "continuation": []})
        g["edges"].append(e)
        last = k
    return groups


def target_text(dsts, texts) -> str:
    return " ‖ ".join(f"{d}: {texts.get(d, '')[:150]}" for d in dsts[:4]) + (" ‖ …" if len(dsts) > 4 else "")


def alignment_chain():
    """(old_vid, old_key) → (new_vid, new_key, score, kind)：相鄰版本的對齊表。"""
    nxt = {}
    for p in json.loads((INTERIM / "alignment" / "pairs.json").read_text(encoding="utf-8")):
        with (INTERIM / "alignment" / p["file"]).open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if r["old_key"] and r["new_key"]:
                    nxt[(p["old"], r["old_key"])] = (p["new"], r["new_key"], float(r["score"] or 0), r["kind"])
    return nxt


def chain(nxt, old_id: str, new_id: str):
    vid, key = old_id.rsplit("/", 1)
    tv, tk = new_id.rsplit("/", 1)
    scores, kinds, seen = [], [], set()
    while (vid, key) != (tv, tk) and (vid, key) in nxt and (vid, key) not in seen:
        seen.add((vid, key))
        vid, key, s, k = nxt[(vid, key)]
        scores.append(s)
        kinds.append(k)
    if (vid, key) != (tv, tk):
        return None, ";".join(kinds) + ";NOT_REACHED"
    return (min(scores) if scores else 1.0), ";".join(kinds)


def load(split):
    return [json.loads(l) for l in (V1 / f"{split}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


def make_align(texts) -> int:
    path = KG / "align_check10.csv"
    if judged(read_rows(path), ("同一義務？", "note")):
        print("align_check10.csv 已填寫，不覆寫")
        return 0
    train, test = load("train"), load("test")
    tr_ids = collections.defaultdict(collections.Counter)      # concept → Counter(train 條 ID)
    for c in train:
        for a in c["gold_specific"]:
            if c["concepts"].get(a):
                tr_ids[c["concepts"][a]][a] += 1
    te = collections.defaultdict(collections.Counter)
    for c in test:
        for a in c["gold_specific"]:
            cid = c["concepts"].get(a)
            if cid in tr_ids and a not in tr_ids[cid]:
                te[cid][a] += 1
    nxt = alignment_chain()
    cands = []
    for cid in sorted(te):
        old_id = tr_ids[cid].most_common(1)[0][0]
        new_id = te[cid].most_common(1)[0][0]
        ot, nt = texts.get(old_id, ""), texts.get(new_id, "")
        score, kinds = chain(nxt, old_id, new_id)
        ratio = difflib.SequenceMatcher(None, ot, nt, autojunk=False).ratio()
        cands.append({"old_id": old_id, "old_text": ot, "new_id": new_id, "new_text": nt,
                      "score": "" if score is None else round(score, 4), "concept_id": cid, "kinds": kinds,
                      "text_ratio": round(ratio, 4), "n_train_cases": sum(tr_ids[cid].values()),
                      "n_test_cases": sum(te[cid].values())})
    norm = lambda t: re.sub(r"[^\u4e00-\u9fff0-9A-Za-z]", "", re.sub(r"(?:^|\s)\d+\s", "", t))   # 去掉項次標記與標點
    is_changed = lambda r: any(k != "SAME" for k in str(r["kinds"]).split(";") if k) or norm(r["old_text"]) != norm(r["new_text"])
    changed = [r for r in cands if is_changed(r)]
    same = [r for r in cands if not is_changed(r)]
    rnd = random.Random(SEED)
    pick = rnd.sample(changed, min(10, len(changed)))
    if len(pick) < 10:
        pick += rnd.sample(same, min(10 - len(pick), len(same)))
    write_rows(path, ALIGN_COLS, pick)
    print(f"align_check10：候選 concept {len(cands)}（文字不同 {len(changed)}、相同 {len(same)}）→ 抽 {len(pick)}；"
          f"鏈未接通 {sum(1 for r in cands if str(r['kinds']).endswith('NOT_REACHED'))}")
    return len(pick)


def make_refers(texts) -> int:
    path = KG / "refers_check10.csv"
    groups = refers_groups()
    old = read_rows(path)
    if judged(old, ("正確？", "note")):
        # 已填寫：判定不動；只補空的 target_text（CC-18a）並列出併入的後續項款（continuation_ids，CC-18b）
        by_src = {}
        for (src, para, raw), g in groups.items():
            by_src[(f"{src}/{para}" if para else src, g["edges"][0]["dst"])] = g
        for o in old:
            g = by_src.get((o["source_id"], o["target_ids"].split(";")[0]))
            dsts = o["target_ids"].split(";") + (g["continuation"] if g else [])
            if not (o.get("target_text") or "").split(": ", 1)[-1].strip():
                o["target_text"] = target_text(o["target_ids"].split(";"), texts)
            o["continuation_ids"] = ";".join(g["continuation"]) if g else ""
            o["continuation_text"] = target_text(g["continuation"], texts) if g and g["continuation"] else ""
        write_rows(path, REFERS_COLS + ["continuation_ids", "continuation_text"], old)
        print(f"refers_check10.csv 已填寫：判定不動，補 target_text 與 continuation_ids（{sum(1 for o in old if o['continuation_ids'])} 列有後續項款）")
        return 0
    by_kind = collections.defaultdict(list)
    for k, g in groups.items():
        by_kind[g["kind"]].append((k, g))
    rnd = random.Random(SEED)
    quota = {"internal": 4, "relative": 3, "external": 3}
    rows, used_laws = [], set()
    for kind, n in quota.items():
        items = sorted(by_kind[kind], key=lambda x: x[0])
        rnd.shuffle(items)
        for (src, para, raw), g in items:
            law = src.split("@")[0]
            if law in used_laws:
                continue
            used_laws.add(law)
            e0 = g["edges"][0]
            dsts = [e["dst"] for e in g["edges"]]
            flags = sorted({f"via={e['via']}" for e in g["edges"]} | {f"prefix={e['prefix']}" for e in g["edges"] if e.get("prefix")}
                           | {f for e in g["edges"] for f in (e.get("flags") or [])}
                           | {k for e in g["edges"] for k in ("target_deleted", "paragraph_missing", "kuan_missing") if e.get(k)})
            rows.append({"source_id": f"{src}/{para}" if para else src,
                         "source_text": texts.get(f"{src}/{para}") or texts.get(src, ""),
                         "anchor": e0.get("ctx", raw), "target_ids": ";".join(dsts), "flags": ";".join(flags),
                         "target_text": target_text(dsts, texts),
                         "ref_kind": kind})
            if sum(1 for r in rows if r["ref_kind"] == kind) >= n:
                break
    write_rows(path, REFERS_COLS, rows)
    print(f"refers_check10：{len(rows)} 組（{collections.Counter(r['ref_kind'] for r in rows)}）；REFERS_TO 組數 {len(groups)}")
    return len(rows)


def main() -> int:
    texts = law_texts()
    KG.mkdir(parents=True, exist_ok=True)
    make_align(texts)
    make_refers(texts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
