"""LLM 裁定器（74 §2.6；W-08）：判斷「不在 gold」的引用是真的誤用、可辯護，還是無法判斷。

- 單位：一個案件一次呼叫。輸入＝案情、gold 條文全文（含項款）、待判條文清單（該案所有方法的「不在 gold」引用，
  **跨方法去重、以 (seed, case_id) 洗牌、只用代號 C1、C2…，不標示來源方法**）。輸出 JSON：[{article_id, label, reason}]。
- 提示：configs/final_p2/judge_prompt.txt（改寫自 h3_40 的評分說明；p2 鎖定時納入 t3p2_sources 清單）。
- 模型：claude_sonnet（claude-sonnet-5-5；與 B12 相同；不送 temperature，CC-29），只經 kggse.llm_client；付費呼叫需要 --allow-paid
  （**使用者執行**）。預算＝帳本累計制（CLAUDE_BUDGET_USD）；預算用完（BudgetExceeded）就停止，已完成的案件照寫。
- 續跑：輸出檔中已有的案件略過（快取命中不重複扣費）。

模式：
  --validate h3_40：h3_40 的 35 筆（同一案的項目合成一次呼叫；案情、條文文字與評分者看到的相同），和 rater1（必要）、rater2
    （若有）比較三類一致率、Cohen's κ、二元（誤用 vs 非誤用）κ → results/p2/judge_validation.{md,json}（只有統計）。
    原始輸出 → data/interim/p2/judge/validate_h3_40.jsonl。與 test 無關，不需要鎖定。
  --eval configs/final_p2/eval_p2.yaml：test_rest_218 的正式裁定。前提：TEST_LOCK 已有 p2 且 p2 清單（含 judge_prompt）一致；
    results/p2/judge_validation.json 的 κ（三類）≥ judge.kappa_run_min（74 §2.6 門檻）。案件依 test_rest_218 的固定隨機順序
    （seed＝judge.order_seed＝20261127）逐案裁定；待判條文取自 --per-case-dir 中 eval 登記的方法（score_t3 的逐案檔）。
    原始輸出 → data/interim/p2/judge/judge_rest.jsonl；代號與方法的對照 → judge_key_rest.jsonl（本機，不進提示）。
  --dry-run：印出第 1 案的提示與全部案件的 token／費用估計，不呼叫 API。

用法：
  python scripts/judge_citations.py --validate h3_40 --dry-run
  python scripts/judge_citations.py --validate h3_40 --allow-paid          # 使用者執行（約 USD 0.3）
  python scripts/judge_citations.py --eval configs/final_p2/eval_p2.yaml --allow-paid   # 使用者執行（鎖定後；用剩下的預算）
"""
from __future__ import annotations
import argparse, csv, json, random, re, sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.metrics import cohen_kappa  # noqa: E402
from kggse.t3 import cite_str, load_jsonl  # noqa: E402

PROMPT = ROOT / "configs" / "final_p2" / "judge_prompt.txt"
HE = ROOT / "data" / "interim" / "human_eval"
JD = ROOT / "data" / "interim" / "p2" / "judge"
RES = ROOT / "results" / "p2"
PROVIDER = "claude_sonnet"
MAX_TOKENS = 1500
SEED = 20261127
LABELS = ("misuse", "defensible", "undecidable")
H3_MAP = {"真的誤用": "misuse", "可辯護的合理引用": "defensible", "無法判斷": "undecidable"}


# ---------------------------------------------------------------- 提示與解析（純函式，測試用）
def blind_items(case_id: str, items: list[tuple[str, str]], seed: int = SEED) -> list[dict]:
    """items：[(article_id, 條文文字)]（可能跨方法重複）→ 去重、以 (seed, case_id) 洗牌、給代號 C1…。不含任何方法資訊。"""
    seen, uniq = set(), []
    for aid, txt in items:
        if aid not in seen:
            seen.add(aid)
            uniq.append((aid, txt))
    uniq.sort()
    random.Random(f"{seed}|{case_id}").shuffle(uniq)
    return [{"code": f"C{i}", "article_id": aid, "text": txt} for i, (aid, txt) in enumerate(uniq, 1)]


def build_user(case_text: str, gold_text: str, blinded: list[dict]) -> str:
    lines = ["【案情】", case_text.strip(), "", "【原報告列出的違反條文（gold，僅供對照）】", gold_text.strip() or "（無）", "",
             "【待判條文】"]
    for b in blinded:
        lines += [f"[{b['code']}]", b["text"].strip(), ""]
    lines.append("請依規則逐條判定，只輸出 JSON 陣列。")
    return "\n".join(lines)


def parse_labels(text: str, codes: list[str]) -> dict[str, dict]:
    """模型輸出 → {代號: {label, reason}}；解析不到的代號不在結果中（呼叫端記為 parse_error）。"""
    m = re.search(r"\[.*\]", text or "", re.S)
    if not m:
        return {}
    try:
        arr = json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}
    out = {}
    for x in arr if isinstance(arr, list) else []:
        if not isinstance(x, dict):
            continue
        c, lab = str(x.get("article_id", "")).strip(), str(x.get("label", "")).strip().lower()
        if c in codes and lab in LABELS and c not in out:
            out[c] = {"label": lab, "reason": str(x.get("reason", ""))[:200]}
    return out


def run_units(client, system: str, units: list[dict], out_path: Path, allow_paid: bool, task: str) -> dict:
    """units：[{case_id, user, blinded}]（固定順序）。已在 out_path 的案件略過；BudgetExceeded → 停止並回報。"""
    from kggse.llm_client import BudgetExceeded
    done = {r["case_id"] for r in load_jsonl(out_path)} if out_path.exists() else set()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    n_new, stopped = 0, None
    for u in units:
        if u["case_id"] in done:
            continue
        try:
            r = client.chat([{"role": "user", "content": u["user"]}], task=task, system=system, max_tokens=MAX_TOKENS,
                            allow_paid=allow_paid, only=[PROVIDER])
        except BudgetExceeded as e:
            stopped = f"budget: {e}"
            break
        codes = [b["code"] for b in u["blinded"]]
        lab = parse_labels(r["text"], codes)
        rec = {"case_id": u["case_id"], "items": [{"code": b["code"], "article_id": b["article_id"],
                                                    **lab.get(b["code"], {"label": None, "reason": "parse_error"})}
                                                   for b in u["blinded"]],
               "n_items": len(codes), "n_parsed": len(lab), "usd": r.get("usd", 0.0), "cached": r.get("cached"),
               "stop_reason": r.get("stop_reason")}
        with out_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        n_new += 1
    n_total = len(load_jsonl(out_path)) if out_path.exists() else 0
    return {"n_new": n_new, "n_done": n_total, "n_units": len(units), "stopped": stopped}


def dry_run(client, system: str, units: list[dict]) -> int:
    from kggse.llm_client import est_tokens
    ests = [est_tokens(system + u["user"]) for u in units]
    outs = [min(MAX_TOKENS, 60 + 70 * len(u["blinded"])) for u in units]       # 每條約 70 token 的 JSON＋理由
    print("＝＝＝ system ＝＝＝\n" + system + "\n＝＝＝ user（第 1 案）＝＝＝\n" + units[0]["user"])
    est = sum(client.projected_cost(1, i, o, PROVIDER) for i, o in zip(ests, outs))
    upper = client.projected_cost(len(units), int(sum(ests) / len(ests)), MAX_TOKENS, PROVIDER)
    print(json.dumps({"n_cases": len(units), "n_items": sum(len(u["blinded"]) for u in units),
                      "est_in_tokens_avg": round(sum(ests) / len(ests)), "est_usd": round(est, 4), "est_usd_upper": round(upper, 4),
                      "note": "est_usd：輸出以每條約 70 token 估；upper：輸出以 max_tokens 上限計（llm_client 的預算檢查用上限）"},
                     ensure_ascii=False))
    return 0


# ---------------------------------------------------------------- --validate h3_40
def read_rater(p: Path) -> dict[str, str]:
    with p.open(encoding="utf-8-sig") as f:
        return {r["item_id"]: H3_MAP[r["judgment"].strip()] for r in csv.DictReader(f) if (r.get("judgment") or "").strip() in H3_MAP}


def h3_units() -> tuple[list[dict], dict]:
    with (HE / "h3_40.csv").open(encoding="utf-8-sig") as f:
        rows = {r["item_id"]: r for r in csv.DictReader(f)}
    with (HE / "key.csv").open(encoding="utf-8-sig") as f:
        key = {r["item_id"]: r for r in csv.DictReader(f)}
    by_case = defaultdict(list)
    for iid in sorted(rows):
        by_case[key[iid]["case_id"]].append(iid)
    units, item_map = [], {}
    for cid in sorted(by_case):
        iids = by_case[cid]
        r0 = rows[iids[0]]
        bl = blind_items(cid, [(key[i]["cited_id"], rows[i]["cited_article"]) for i in iids])
        code_of = {b["article_id"]: b["code"] for b in bl}
        for i in iids:
            item_map[i] = (cid, code_of[key[i]["cited_id"]])
        units.append({"case_id": cid, "user": build_user(r0["case_summary"], r0["gold_articles"], bl), "blinded": bl})
    return units, item_map


def validation_stats(judge: dict[str, str], r1: dict[str, str], r2: dict[str, str] | None) -> dict:
    ids = sorted(i for i in r1 if judge.get(i))
    a, b = [judge[i] for i in ids], [r1[i] for i in ids]
    binz = lambda xs: ["misuse" if x == "misuse" else "not_misuse" for x in xs]
    out = {"n_items_rater1": len(r1), "n_compared": len(ids), "n_judge_missing": len([i for i in r1 if not judge.get(i)]),
           "agreement_3": (sum(x == y for x, y in zip(a, b)) / len(ids)) if ids else None,
           "kappa_3": cohen_kappa(a, b) if ids else None, "kappa_binary": cohen_kappa(binz(a), binz(b)) if ids else None,
           "confusion": {f"{x}|{y}": n for (x, y), n in sorted(Counter(zip(a, b)).items())},
           "judge_dist": dict(Counter(a)), "rater1_dist": dict(Counter(b))}
    if r2:
        both = sorted(i for i in r1 if i in r2)
        out["rater2"] = {"n": len(both), "kappa_3_humans": cohen_kappa([r1[i] for i in both], [r2[i] for i in both]) if both else None,
                         "kappa_binary_humans": cohen_kappa(binz([r1[i] for i in both]), binz([r2[i] for i in both])) if both else None}
        j2 = sorted(i for i in r2 if judge.get(i))
        out["rater2"]["kappa_3_judge"] = cohen_kappa([judge[i] for i in j2], [r2[i] for i in j2]) if j2 else None
    return out


def gate_text(k, main=0.6, lo=0.4) -> str:
    if k is None:
        return "無法計算 κ"
    if k >= main:
        return f"κ ≥ {main} → 裁定後精確率可進表 9 主欄"
    if k >= lo:
        return f"{lo} ≤ κ < {main} → 表 9 只放附錄"
    return f"κ < {lo} → 不做正式裁定（表 9 只報驗證結果）"


def write_validation(stats: dict, raw_path: Path) -> None:
    RES.mkdir(parents=True, exist_ok=True)
    (RES / "judge_validation.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    f = lambda x: "—" if x is None else f"{x:.3f}"
    md = ["# 裁定器驗證（h3_40；74 §2.6）", "",
          f"來源：{raw_path.relative_to(ROOT).as_posix()}（裁定器原始輸出，本機）、data/interim/human_eval/h3_40_rater1.csv（法律系同學）"
          + ("、h3_40_rater2.csv（組員）" if stats.get("rater2") else "") + "。只有統計，不含案件文字。",
          f"模型：{PROVIDER}（claude-sonnet-5-5）；提示：configs/final_p2/judge_prompt.txt；一案一次呼叫、待判條文盲化。", "",
          "| 項目 | 數值 |", "|---|---|",
          f"| 比較筆數（rater1 有判定且裁定器有輸出） | {stats['n_compared']}／{stats['n_items_rater1']} |",
          f"| 裁定器缺輸出（解析失敗） | {stats['n_judge_missing']} |",
          f"| 三類一致率 | {f(stats['agreement_3'])} |", f"| Cohen's κ（三類） | {f(stats['kappa_3'])} |",
          f"| Cohen's κ（二元：誤用 vs 非誤用） | {f(stats['kappa_binary'])} |", "",
          f"- 門檻（74 §2.6，以三類 κ 判斷）：{gate_text(stats['kappa_3'])}。",
          f"- 分布：裁定器 {stats['judge_dist']}；rater1 {stats['rater1_dist']}。",
          f"- 混淆（裁定器|rater1）：{stats['confusion']}。"]
    if stats.get("rater2"):
        r = stats["rater2"]
        md.append(f"- rater2（n={r['n']}）：兩位人類之間 κ（三類）{f(r['kappa_3_humans'])}、二元 {f(r['kappa_binary_humans'])}；"
                  f"裁定器對 rater2 κ（三類）{f(r['kappa_3_judge'])}。")
    else:
        md.append("- 沒有 rater2：不算人類之間的 κ。")
    (RES / "judge_validation.md").write_text("\n".join(md) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- --eval（test_rest_218）
def check_p2_lock(eval_path: Path) -> dict:
    from kggse.frozen_aux import sha256, verify_list
    from kggse.stages.common import read_lock
    lock = read_lock() or {}
    st = [s for s in lock.get("stages", []) if s.get("stage") == "p2"]
    if not st:
        raise SystemExit("拒絕：p2 尚未鎖定（正式裁定的提示與門檻必須先鎖定）")
    for rel, h in {**st[0].get("aux_manifests", {}), **st[0].get("local_manifests", {})}.items():
        if sha256(ROOT / rel) != h or verify_list(ROOT / rel, ROOT)[1]:
            raise SystemExit(f"{rel} 與 TEST_LOCK 不一致")
    if lock.get("configs", {}).get(eval_path.name) != sha256(eval_path):
        raise SystemExit(f"{eval_path.name} 不在 TEST_LOCK 中或內容已變更")
    return yaml.safe_load(eval_path.read_text(encoding="utf-8"))


def eval_units(ev: dict, per_case_dir: Path) -> tuple[list[dict], list[dict]]:
    from kggse.t3 import build_cards
    js = ev["judge"]
    split = ev["eval_set"]
    order = json.loads((ROOT / "data" / "processed" / "v1_p2" / "splits_p2.json").read_text(encoding="utf-8"))[split]["case_ids"]
    rng_order = sorted(order)
    random.Random(int(js.get("order_seed", SEED))).shuffle(rng_order)
    cases = {c["case_id"]: c for c in load_jsonl(ROOT / "data" / "interim" / "t3" / split / "cases.jsonl")}   # 已遮蔽姓名
    gold = {c["case_id"]: sorted(c["gold_specific"]) for c in load_jsonl(ROOT / "data" / "processed" / "v1_p2" / f"{split}.jsonl")}
    runs = js.get("runs") or {}
    cited = defaultdict(lambda: defaultdict(set))                  # case → article → {方法}
    for method, rid in runs.items():
        f = per_case_dir / f"{rid}.jsonl"
        if not f.exists():                                         # 未執行的方法（例如選做、16:00 時間規則）略過
            print(f"略過 {method}：沒有 {f.name}")
            continue
        for r in load_jsonl(f):
            for a in set(r["pred"]) - set(r["gold"]):
                cited[r["case_id"]][a].add(method)
    need = {a for c in cited.values() for a in c} | {a for g in gold.values() for a in g}
    com = yaml.safe_load((ROOT / "configs" / "t3" / "common_p2.yaml").read_text(encoding="utf-8"))
    cards = build_cards(load_jsonl(ROOT / "data" / "interim" / "kg" / "legal_nodes.jsonl"), need, int(com["prompt"]["table_chars"]))
    units, keys = [], []
    for cid in rng_order:
        arts = sorted(cited.get(cid, {}))
        if not arts:
            continue
        bl = blind_items(cid, [(a, cards[a]) for a in arts], int(js.get("order_seed", SEED)))
        gold_text = "\n\n".join(cards[a] for a in gold[cid])
        units.append({"case_id": cid, "user": build_user(cases[cid]["X_main"], gold_text, bl), "blinded": bl})
        keys.append({"case_id": cid, "items": [{"code": b["code"], "article_id": b["article_id"],
                                                "methods": sorted(cited[cid][b["article_id"]])} for b in bl]})
    return units, keys


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--validate", choices=["h3_40"])
    g.add_argument("--eval", default=None)
    ap.add_argument("--per-case-dir", default=str(ROOT / "data" / "interim" / "p2" / "per_case"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--allow-paid", action="store_true")
    a = ap.parse_args()
    from kggse.llm_client import from_config
    client = from_config(str(ROOT / "configs" / "llm.yaml"))
    system = PROMPT.read_text(encoding="utf-8")
    if a.validate:
        units, item_map = h3_units()
        if a.dry_run:
            return dry_run(client, system, units)
        if not a.allow_paid:
            raise SystemExit("付費呼叫需要 --allow-paid（使用者執行）")
        raw = JD / "validate_h3_40.jsonl"
        st = run_units(client, system, units, raw, True, "judge_validate")
        out = {r["case_id"]: {x["code"]: x["label"] for x in r["items"]} for r in load_jsonl(raw)} if raw.exists() else {}
        judge = {iid: out.get(cid, {}).get(code) for iid, (cid, code) in item_map.items()}
        r1 = read_rater(HE / "h3_40_rater1.csv")
        r2p = HE / "h3_40_rater2.csv"
        stats = validation_stats(judge, r1, read_rater(r2p) if r2p.exists() else None)
        stats.update(run=st, model=PROVIDER, prompt_sha256=__import__("hashlib").sha256(PROMPT.read_bytes()).hexdigest())
        write_validation(stats, raw)
        print(json.dumps({k: stats[k] for k in ("n_compared", "agreement_3", "kappa_3", "kappa_binary")} | {"run": st},
                         ensure_ascii=False))
        return 0
    ev_path = Path(a.eval)
    ev = check_p2_lock(ev_path) if not a.dry_run else yaml.safe_load(ev_path.read_text(encoding="utf-8"))
    js = ev["judge"]
    val = RES / "judge_validation.json"
    k = json.loads(val.read_text(encoding="utf-8")).get("kappa_3") if val.exists() else None
    if not a.dry_run and (k is None or k < float(js["kappa_run_min"])):
        raise SystemExit(f"拒絕：裁定器驗證的 κ＝{k}，低於 kappa_run_min {js['kappa_run_min']}（74 §2.6：不做正式裁定）")
    units, keys = eval_units(ev, Path(a.per_case_dir))
    if a.dry_run:
        return dry_run(client, system, units)
    if not a.allow_paid:
        raise SystemExit("付費呼叫需要 --allow-paid（使用者執行）")
    JD.mkdir(parents=True, exist_ok=True)
    (JD / "judge_key_rest.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in keys), encoding="utf-8")
    st = run_units(client, system, units, JD / "judge_rest.jsonl", True, "judge_rest")
    msg = f"預算用完，停止於第 {st['n_done']} 案" if st["stopped"] else "全部完成"
    print(json.dumps({**st, "message": msg}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
