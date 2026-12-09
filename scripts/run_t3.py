"""T3 執行（5-1；62 §5、§6；05 MVS v2）：G1、B11、B8、B12、qual、G1-fine。可續跑，每 10 案 append。

  python scripts/run_t3.py --config configs/t3/g1_eta1_val.yaml [--limit 3] [--model Qwen/Qwen3-0.6B --run-id smoke_g1]
  python scripts/run_t3.py --config configs/t3/b12_val.yaml --dry-run           # 只印提示與預估 token／費用，不呼叫
  python scripts/run_t3.py --config configs/t3/b12_val.yaml --allow-paid        # 實際呼叫（使用者執行；預算 CLAUDE_BUDGET_USD）

輸入（make_t3_inputs.py 產生；Colab 資料包也是這些）：<inputs>/cases.jsonl、cand_g1.jsonl（CRC 集合＋q）、cand_b8.jsonl（RRF 前 10）、
cards.json、fewshot.jsonl、children.json；判定 H1／H2 用 data/interim/versions、laws、alignment/concepts.json、configs 的
law_classes.yaml 與 article_effective_overrides.yaml（LawIndex；CC-9）。
- G1：gen_select.select_citations，PMI_DC＋η·log q，結束選項 q_end＝0.5，max_k＝min(|S|, 8)；前綴 KV cache 共用（kv_cache）。
- 第二階段（74 §2.2、§2.4）：G1 系列 method＝g1v2｜g1v2a1q（η 取設定檔）、b11v2（η＝0）；設定檔可覆寫 q_end、min_k、max_k、
  cand_g1_file（G1v2-A1q：cand_g1_a1.jsonl）；空集合記 empty_reason（no_candidates｜end_chosen）。
  鎖定 stage 鍵取設定檔的 lock_stage（第二階段 p2_<方法>_<rest|t150>），預設 t3_<method>。
- B8C、B12C（74 §2.4）：提示、模板、few-shot、解碼與 B8／B12 完全相同，只有證據卡改成本方法的 CRC 集合（cand_g1，依 q 由高到低，
  最多 max_cards＝15 張；被截斷的案數記在 meta 的 cards_truncated）。解析後的引用經 filter_citations(set)：只保留證據卡中的條文，
  丟掉的寫進 dropped（過濾前的 H1／H2 另記 pre_n_h1、pre_n_h2）。B12C 與 B12 一樣需要 --allow-paid（使用者執行）。
- B11：G1、η＝0。B8：Qwen3-8B 自由生成（max_new_tokens 400、貪婪），citations.py 解析；解析失敗計數、不丟掉。
- B12：Claude Sonnet 5.5，經 kggse.llm_client（提示與條文同 B8；預算上限；超過即停止並寫檔）。
- qual：讀 G1 run 的輸出，生成 3–5 句理由（max_new_tokens 300；不算指標）。G1-fine（選做）：G1 選出條文的項款子選擇（子節點 q 均勻）。
每案輸出：選出的條文、引用判定（VALID／H1／H2／OUT_OF_SCOPE）、不在 gold、秒數、token 數（G1 另記前向次數）。
test 開頭的 split：TEST_LOCK 必須含本設定（/lock-final t3）、run_id 必須是 TEST_LOCK 的 run_ids["t3_<method>"]、不得 --limit、
不得換模型；已完成的 test run 不可重跑（common.guard_split mode="resume"）。
--stop-after N（5-3；V-12）：依固定順序處理到第 N 案就停止，狀態記為 paused；同一 run_id 再執行時從第 N+1 案續跑。test 也允許。
test 的輸入不含 gold（gold 不離開本機）：每案只寫預測與 H1／H2／OUT_OF_SCOPE 判定（不需要 gold），不在 gold 與 P／R／F1 由
scripts/score_t3.py 在本機計算。每案記錄 done_at（含時區；V-12 時間規則依此判定）。例外中止 → 狀態 crashed 並寫明原因。
qual（test）：需要 t3_g1_test 已依固定順序完成前 qual_first_n（60）案；對其中 G1 有選出條文的案件生成理由，qual_3 在本機以 gold 挑選。
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, sys, time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.stages.common import append_jsonl, close_run, done_ids, guard_split, is_test_split, open_run, runs_root  # noqa: E402
from kggse.t3 import ANSWER_PREFIX, END_OPTION, build_messages, cite_str, filter_citations, judge_citations, load_jsonl, parse_output  # noqa: E402

FLUSH = 10


def load_cfg(path: str) -> dict:
    raw = Path(path).read_bytes()
    cfg = yaml.safe_load(raw.decode("utf-8"))
    p = Path(path).resolve()
    cfg["_path"] = str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(path)
    cfg["_sha256"] = hashlib.sha256(raw).hexdigest()
    cfg["_common"] = yaml.safe_load((ROOT / cfg["common"]).read_text(encoding="utf-8"))
    return cfg


class HF:
    """Qwen3（HF transformers）：chat template（thinking 關閉）、G1 計分、貪婪生成。"""

    def __init__(self, name: str, dtype: str, device: str):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(name)
        import transformers
        dt = getattr(torch, dtype) if device != "cpu" else torch.float32
        major, minor = (int(x) for x in transformers.__version__.split(".")[:2])
        kw = "dtype" if (major, minor) >= (4, 56) else "torch_dtype"      # 4.56 起改名 dtype；更舊版只認 torch_dtype
        self.model = AutoModelForCausalLM.from_pretrained(name, **{kw: dt}).to(device).eval()
        if next(self.model.parameters()).dtype != dt:
            raise SystemExit(f"模型 dtype 是 {next(self.model.parameters()).dtype}，不是 {dt}")
        self.versions = {"transformers": transformers.__version__, "torch": torch.__version__,
                         "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None}
        self.n_forward = 0

    def chat(self, system: str, user: str) -> str:
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        return self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)

    def n_tokens(self, text: str) -> int:
        return len(self.tok(text, add_special_tokens=False).input_ids)

    def scorer(self, batch: int):
        from kggse.gen_select import continuation_logprobs_cached

        def f(model, tok, prefix, conts):
            self.n_forward += 1 + (len(conts) + batch - 1) // batch
            return continuation_logprobs_cached(model, tok, prefix, conts, batch_size=batch)
        return f

    def generate(self, prompt: str, max_new_tokens: int) -> tuple[str, int]:
        torch = self.torch
        ids = self.tok(prompt, return_tensors="pt", add_special_tokens=False).to(self.model.device)
        with torch.no_grad():
            out = self.model.generate(**ids, max_new_tokens=max_new_tokens, do_sample=False, temperature=None, top_p=None,
                                      top_k=None, pad_token_id=self.tok.pad_token_id or self.tok.eos_token_id)
        gen = out[0, ids["input_ids"].shape[1]:]
        return self.tok.decode(gen, skip_special_tokens=True), int(gen.shape[0])


B12_TOKEN_MARGIN = 1.25      # est_tokens 對 Claude 的實際輸入低估約 15%（val：估 5,834、實際約 6,700）→ 預檢時放大


def b12_precheck(cases, run_id, a, com, b8c, cards, fews, system_tmpl) -> None:
    """鎖定前審查 B-2：開始（或續跑）前先比對「剩下案件的預估費用上限 ≤ 剩餘預算」；不足就拒絕，不建立 run、不呼叫 API。
    預估上限＝每案輸入 est_tokens×1.25＋輸出 max_tokens（全部以上限計）。預算＝環境變數 CLAUDE_BUDGET_USD（llm_client）。"""
    from kggse.llm_client import est_tokens, from_config
    if not a.allow_paid:
        raise SystemExit("B12 需要 --allow-paid（付費 API）")
    cl = from_config(str(ROOT / "configs" / "llm.yaml"))
    done = done_ids(runs_root() / run_id / "outputs.jsonl")
    todo = plan_todo(cases, done, a.stop_after)
    if not todo:
        return
    ins = [est_tokens("".join(build_messages(system_tmpl, c, b8c(c), cards, fews))) for c in todo]
    avg_in = int(sum(ins) / len(ins) * B12_TOKEN_MARGIN)
    need = cl.projected_cost(len(todo), avg_in, com["b12"]["max_tokens"], com["b12"]["provider"])
    spent = cl.ledger.total_usd()
    left = cl.cap_usd - spent
    print(f"B12 預檢：{len(todo)} 案，預估上限 USD {need:.2f}；預算 {cl.cap_usd:.2f}、已花 {spent:.4f}、剩 {left:.2f}")
    if cl.cap_usd <= 0 or need > left:
        raise SystemExit(f"拒絕：預估上限 USD {need:.2f} > 剩餘預算 USD {left:.2f}（設定 .env 的 CLAUDE_BUDGET_USD；"
                         "沒有建立或更動 run）")


def plan_todo(cases: list[dict], done: set[str], stop_after: int | None) -> list[dict]:
    """依固定順序剩下的案件；--stop-after N → 只到第 N 案（已完成的案件也算在 N 之內）。"""
    if stop_after is not None and stop_after < 1:
        raise SystemExit("--stop-after 必須 ≥ 1")
    todo = [c for c in cases if c["case_id"] not in done]
    if stop_after is None:
        return todo
    first = {c["case_id"] for c in cases[:stop_after]}
    return [c for c in todo if c["case_id"] in first]


def answer_text(chosen: list[str], com: dict) -> str:
    """G1 的輸出字串；模板 v2（CC-30 a）起以結束選項收尾，與 few-shot 答案一致（解析時略過結束選項）。"""
    end = f"<cite>{END_OPTION}</cite>" if com["prompt"].get("end_cite", False) else ""
    return ANSWER_PREFIX + "".join(f"<cite>{s}</cite>" for s in chosen) + end


def summarize(rows: list[dict]) -> dict:
    """run 層級的指標（62 §6）：引用 P／R／F1（micro）、不在 gold 的引用率、H1／H2 率、解析失敗率、example-F1、平均秒數。
    沒有 gold 的列（test 在 Colab／本機執行時）只算不需要 gold 的項目；含 gold 的指標由 score_t3.py 計算。"""
    if not rows:
        return {}
    if any(r.get("gold") is None for r in rows):
        cited = sum(r["n_cited"] for r in rows)
        return {"n_cases": len(rows), "h1_rate": sum(r["n_h1"] for r in rows) / cited if cited else 0.0,
                "h2_rate": sum(r["n_h2"] for r in rows) / cited if cited else 0.0,
                "parse_failure_rate": sum(r["parse_failure"] for r in rows) / len(rows),
                "avg_cited": cited / len(rows), "avg_seconds": sum(r["seconds"] for r in rows) / len(rows),
                "note": "無 gold：P／R／F1、不在 gold 引用率由 scripts/score_t3.py 在本機計算"}
    tp = sum(len(set(r["pred"]) & set(r["gold"])) for r in rows)
    npred = sum(len(r["pred"]) for r in rows)
    ngold = sum(len(r["gold"]) for r in rows)
    cited = sum(r["n_cited"] for r in rows)
    valid = sum(r["n_valid"] for r in rows)
    p = tp / npred if npred else 0.0
    rc = tp / ngold if ngold else 0.0

    def ex(r):
        P, G = set(r["pred"]), set(r["gold"])
        return 1.0 if not P and not G else (2 * len(P & G) / (len(P) + len(G)) if (P or G) else 0.0)
    return {"n_cases": len(rows), "cite_p": p, "cite_r": rc, "cite_f1": 2 * p * rc / (p + rc) if p + rc else 0.0,
            "ex_f1": sum(ex(r) for r in rows) / len(rows),
            "not_in_gold_rate": (sum(r["n_not_in_gold"] for r in rows) / valid) if valid else None,
            "h1_rate": sum(r["n_h1"] for r in rows) / cited if cited else 0.0,
            "h2_rate": sum(r["n_h2"] for r in rows) / cited if cited else 0.0,
            "parse_failure_rate": sum(r["parse_failure"] for r in rows) / len(rows),
            "avg_seconds": sum(r["seconds"] for r in rows) / len(rows)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--method", default=None, help="g1|b11|b8|b12|qual|g1_fine|g1v2|g1v2a1q|b11v2|b8c|b12c（預設取設定檔）")
    ap.add_argument("--split", default=None, help="預設取設定檔")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--model", default=None, help="換模型（冒煙測試用；test 禁止）")
    ap.add_argument("--run-id", default=None, help="覆寫 run_id（冒煙測試用；test 禁止）")
    ap.add_argument("--inputs", default=None, help="覆寫輸入資料夾（Colab：解壓後的路徑）")
    ap.add_argument("--dry-run", action="store_true", help="B12：只印提示與預估，不呼叫 API")
    ap.add_argument("--allow-paid", action="store_true", help="B12：允許付費呼叫（使用者執行）")
    ap.add_argument("--device", default=None)
    ap.add_argument("--stop-after", type=int, default=None, help="依固定順序處理到第 N 案就停（狀態 paused；同一 run_id 再執行會續跑）")
    a = ap.parse_args()
    cfg = load_cfg(a.config)
    com = cfg["_common"]
    method = a.method or cfg["method"]
    split = a.split or cfg["split"]
    if method != cfg["method"] or split != cfg["split"]:
        if is_test_split(split):
            raise SystemExit("test 不得以參數覆寫設定檔的 method／split")
    run_id = a.run_id or cfg["run_id"]
    if is_test_split(split):
        if a.model or a.run_id:
            raise SystemExit("test 不得換模型或覆寫 run_id")
        if a.inputs:
            raise SystemExit("test 不得以 --inputs 換輸入資料夾（guard 驗證的是設定檔指定的資料夾；鎖定前審查 B-3）")
        guard_split(split, a.limit, lock_config=cfg["_path"], stage=cfg.get("lock_stage", f"t3_{method}"), run_id=run_id,
                    mode="resume")
    inputs = Path(a.inputs) if a.inputs else ROOT / cfg["inputs"]
    cases = load_jsonl(inputs / "cases.jsonl")
    limit = a.limit if a.limit is not None else cfg.get("limit_cases")
    if limit:
        cases = cases[:limit]
    cards = json.loads((inputs / "cards.json").read_text(encoding="utf-8"))
    fews = load_jsonl(inputs / "fewshot.jsonl")
    g1c = {r["case_id"]: r["candidates"] for r in load_jsonl(inputs / cfg.get("cand_g1_file", "cand_g1.jsonl"))}
    b8c = {r["case_id"]: r["candidates"] for r in load_jsonl(inputs / "cand_b8.jsonl")}
    system_tmpl = (ROOT / com["prompt"]["system"]).read_text(encoding="utf-8")

    max_cards = int(cfg.get("max_cards", MAX_CARDS))
    card_ids = make_card_fn(method, g1c, b8c, max_cards)
    if method in ("b12", "b12c") and a.dry_run:
        from kggse.llm_client import est_tokens, from_config
        cl = from_config(str(ROOT / "configs" / "llm.yaml"))
        ests = []
        for i, c in enumerate(cases):
            sysm, user = build_messages(system_tmpl, c, card_ids(c), cards, fews)
            ests.append(est_tokens(sysm + user))
            if i == 0:
                print("＝＝＝ system ＝＝＝\n" + sysm + "\n＝＝＝ user（第 1 案）＝＝＝\n" + user)
        avg = sum(ests) / len(ests)
        cost = cl.projected_cost(len(cases), int(avg), com["b12"]["max_tokens"], com["b12"]["provider"])
        print(json.dumps({"n_cases": len(cases), "est_in_tokens_avg": round(avg), "est_in_tokens_max": max(ests),
                          "max_out_tokens": com["b12"]["max_tokens"], "est_usd_upper": round(cost, 4),
                          "note": "est_tokens 為保守估計（中文 1 字≈1.1 token）；輸出以 max_tokens 上限計"}, ensure_ascii=False))
        return 0

    from kggse.labels import LawIndex
    idx = LawIndex.load(ROOT / "data" / "interim", ROOT / "configs" / "law_classes.yaml",
                        ROOT / "configs" / "article_effective_overrides.yaml")
    prior, qual_keep = {}, None
    if method in ("qual", "g1_fine"):
        src = runs_root() / cfg["g1_run"] / "outputs.jsonl" if cfg.get("g1_run") else None
        if src is None or not src.exists():
            raise SystemExit(f"{method} 需要 G1 的輸出（設定檔 g1_run）：{src}")
        prior = {r["case_id"]: r for r in load_jsonl(src)}
        if method == "qual" and cfg.get("qual_first_n"):
            first = [c["case_id"] for c in cases[:int(cfg["qual_first_n"])]]
            miss = [x for x in first if x not in prior]
            if miss:
                raise SystemExit(f"qual 需要 {cfg['g1_run']} 依固定順序完成前 {cfg['qual_first_n']} 案（還缺 {len(miss)} 案）；"
                                 "先跑 G1 的 --stop-after 60")
            qual_keep = set(first)
    if method in ("b12", "b12c") and not a.dry_run:
        b12_precheck(cases, run_id, a, com, card_ids, cards, fews, system_tmpl)
    mcfg = dict(cfg)
    mcfg["run_id"] = run_id
    if a.model:
        mcfg["model_override"] = a.model
    run = open_run(mcfg, split, n_cases=len(cases))
    out_f = run / "outputs.jsonl"
    done = done_ids(out_f)
    todo = plan_todo(cases, done, a.stop_after)
    if qual_keep is not None:
        todo = [c for c in todo if c["case_id"] in qual_keep]
    print(f"{run_id}：{len(done)} 案已完成，剩 {len(cases) - len(done)} 案" +
          (f"；本次處理到第 {a.stop_after} 案為止（{len(todo)} 案）" if a.stop_after is not None else ""))

    hf = None
    if method in G1_FAMILY + ("b8", "b8c", "qual", "g1_fine"):
        hf = HF(a.model or com["model"]["name"], com["model"]["dtype"], a.device or ("cuda" if __import__("torch").cuda.is_available() else "cpu"))
    client = None
    if method in ("b12", "b12c"):
        from kggse.llm_client import BudgetExceeded, from_config
        client = from_config(str(ROOT / "configs" / "llm.yaml"))
    children = json.loads((inputs / "children.json").read_text(encoding="utf-8")) if (inputs / "children.json").exists() else {}

    buf, stopped = [], None
    try:
        _loop(todo, a, cfg, com, method, run_id, hf, client, prior, children, g1c, card_ids, cards, fews, system_tmpl, idx, out_f, buf)
    except _Budget as e:
        stopped = str(e)
        if buf:
            append_jsonl(out_f, buf)
    except BaseException as e:
        if buf:
            append_jsonl(out_f, buf)
        if not isinstance(e, KeyboardInterrupt):
            close_run(run, "crashed", reason=f"{type(e).__name__}: {e}"[:500], crashed_at=_now())
        raise
    rows = load_jsonl(out_f) if out_f.exists() else []
    summ = summarize(rows)
    if stopped:
        close_run(run, "stopped_budget", reason=stopped, metrics=summ)
        print(f"⚠ 停止：{stopped}（已完成 {len(rows)} 案，已寫檔）")
        return 0
    full = len(rows) >= len(cases) or (method == "qual" and cfg.get("qual_first_n"))
    status = "done" if full else ("paused" if a.stop_after is not None and len(rows) >= a.stop_after else "running")
    extra = {}
    if method in ("b8c", "b12c"):
        extra = {"max_cards": max_cards, "cards_truncated": sum(1 for c in cases if len(g1c[c["case_id"]]) > max_cards),
                 "n_filtered_total": sum(r.get("n_filtered", 0) for r in rows)}
    close_run(run, status, metrics=summ, versions=getattr(hf, "versions", None), n_done=len(rows), **extra)
    print(json.dumps({"run": run_id, "status": status, "n_done": len(rows),
                      **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in summ.items()}}, ensure_ascii=False))
    return 0


class _Budget(Exception):
    pass


G1_FAMILY = ("g1", "b11", "g1v2", "g1v2a1q", "b11v2")


def g1_params(cfg: dict, com: dict) -> dict:
    """G1 系列的選擇參數：設定檔（第二階段）覆寫 common 的 g1 區塊；q_end 不可是 TBD（74 §2.7）。"""
    q_end = cfg.get("q_end", com["g1"]["q_end"])
    if not isinstance(q_end, (int, float)) or not 0 < float(q_end) < 1:
        raise SystemExit(f"q_end 必須是 (0, 1) 的數值（收到 {q_end!r}）")
    return {"q_end": float(q_end), "min_k": int(cfg.get("min_k", 0)), "max_k": int(cfg.get("max_k", com["g1"]["max_k"]))}


def empty_reason(chosen: list, trace: list, strs: list) -> str | None:
    """空集合的原因（74 §2.2）：no_candidates（CRC 集合是空的）｜end_chosen（第一槽選了結束選項）；非空 → None。"""
    if chosen:
        return None
    if not strs:
        return "no_candidates"
    return (trace[-1].get("empty_reason") if trace else None) or "end_chosen"


def _now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


MAX_CARDS = 15


def make_card_fn(method: str, g1c: dict, b8c: dict, max_cards: int = MAX_CARDS):
    """證據卡的條文 ID：B8／B12＝RRF 前 10（cand_b8）；B8C／B12C＝本方法的 CRC 集合（cand_g1，依 q 由高到低）前 max_cards 張。"""
    if method in ("b8c", "b12c"):
        def f(c):
            return [x["id"] for x in sorted(g1c[c["case_id"]], key=lambda x: -x["q"])][:max_cards]
        return f
    return lambda c: b8c[c["case_id"]]


def _loop(todo, a, cfg, com, method, run_id, hf, client, prior, children, g1c, card_ids, cards, fews, system_tmpl, idx, out_f, buf):
    for c in todo:
        t0 = time.time()
        has_gold = "gold_specific" in c
        gold = set(c.get("gold_specific") or [])
        rec = {"case_id": c["case_id"], "method": method, "event_date": c["event_date"], "gold": sorted(gold) if has_gold else None}
        if method in G1_FAMILY:
            from kggse.gen_select import select_citations
            cand = g1c[c["case_id"]]
            ids = [x["id"] for x in cand]
            sysm, user = build_messages(system_tmpl, c, ids, cards, fews)
            ctx = hf.chat(sysm, user) + ANSWER_PREFIX
            strs = [cite_str(x) for x in ids]
            q = {cite_str(x["id"]): x["q"] for x in cand}
            hf.n_forward = 0
            eta = float(cfg.get("eta", 1.0)) if method in ("g1", "g1v2", "g1v2a1q") else 0.0
            gp = g1_params(cfg, com)
            chosen, trace = select_citations(hf.model, hf.tok, ctx, strs, q, eta, domain_prefix=com["g1"]["domain_prefix"],
                                             end_option=END_OPTION, q_end=gp["q_end"],
                                             max_k=min(len(strs), gp["max_k"]), use_pmi=com["g1"]["pmi"],
                                             scorer=hf.scorer(com["g1"]["score_batch"]),
                                             lm_norm=com["g1"].get("lm_norm", "sum"),
                                             stop_rule=cfg.get("stop_rule", com["g1"].get("stop_rule", "end_option")),
                                             min_k=gp["min_k"]) if strs else ([], [])
            back = dict(zip(strs, ids))
            text = answer_text(chosen, com)
            rec.update(output=text, n_candidates=len(strs), n_forward=hf.n_forward, prompt_tokens=hf.n_tokens(ctx),
                       eta=eta, chosen_ids=[back[s] for s in chosen], q={s: q[s] for s in strs},
                       end_chosen=bool(trace) and trace[-1]["pick"] is None, trace=trace)
            if gp["min_k"] or method not in ("g1", "b11"):          # 第一階段的輸出欄位不變
                rec.update(q_end=gp["q_end"], min_k=gp["min_k"], max_k=gp["max_k"],
                           empty_reason=empty_reason(chosen, trace, strs))
        elif method in ("b8", "b8c"):
            sysm, user = build_messages(system_tmpl, c, card_ids(c), cards, fews)
            prompt = hf.chat(sysm, user)
            text, ntok = hf.generate(prompt, com["b8"]["max_new_tokens"])
            rec.update(output=text, prompt_tokens=hf.n_tokens(prompt), gen_tokens=ntok)
        elif method in ("b12", "b12c"):
            from kggse.llm_client import BudgetExceeded
            sysm, user = build_messages(system_tmpl, c, card_ids(c), cards, fews)
            try:
                r = client.chat([{"role": "user", "content": user}], task=method, system=sysm,
                                max_tokens=com["b12"]["max_tokens"], allow_paid=a.allow_paid, only=[com["b12"]["provider"]])
            except BudgetExceeded as e:
                raise _Budget(f"budget: {e}")
            text = r["text"]
            rec.update(output=text, prompt_tokens=r["in_tok"], gen_tokens=r["out_tok"], usd=r.get("usd", 0.0),
                       cached=r.get("cached"), stop_reason=r.get("stop_reason"))
        elif method == "qual":
            g = prior.get(c["case_id"])
            if not g:
                continue
            ids = g.get("chosen_ids") or []
            if cfg.get("qual_first_n") and not ids:
                continue                                    # test：只對 G1 有選出條文的案件生成理由
            sysm, user = build_messages(system_tmpl, c, [x["id"] for x in g1c[c["case_id"]]], cards, fews)
            prompt = hf.chat(sysm, user + "\n" + g["output"] + "\n\n請用 3–5 句說明為什麼本案適用上述條文（只依案情事實與條文內容）。")
            text, ntok = hf.generate(prompt, com["qual"]["max_new_tokens"])
            rec.update(output=g["output"], rationale=text, chosen_ids=ids, gen_tokens=ntok)
        elif method == "g1_fine":
            from kggse.gen_select import select_citations
            g = prior.get(c["case_id"])
            if not g:
                continue
            sysm, user = build_messages(system_tmpl, c, [x["id"] for x in g1c[c["case_id"]]], cards, fews)
            base = hf.chat(sysm, user) + g["output"] + "\n適用項款："
            fine = {}
            for aid in g.get("chosen_ids") or []:
                kids = children.get(aid) or []
                if len(kids) < 2:
                    continue
                labs = [f"{cite_str(aid)}{lab}" for _, lab in kids]
                qu = {s: 1.0 / len(labs) for s in labs}
                pick, _ = select_citations(hf.model, hf.tok, base, labs, qu, 0.0, domain_prefix="適用項款：<cite>",
                                           end_option="〔無其他項款〕", q_end=0.5, max_k=len(labs), use_pmi=True,
                                           scorer=hf.scorer(com["g1"]["score_batch"]))
                fine[aid] = [kids[labs.index(s)][0] for s in pick]
            rec.update(output=g["output"], chosen_ids=g.get("chosen_ids"), fine=fine)
        refs, ntags = parse_output(rec["output"])
        empty = ntags == 0 and END_OPTION in (rec["output"] or "")
        j = judge_citations(refs, c["event_date"], idx, gold, explicit_empty=empty)
        if method in ("b8c", "b12c"):                        # 74 §2.4：只保留證據卡（候選集合）中的條文
            shown = card_ids(c)
            j = filter_citations(j, "set", set(shown))
            rec.update(card_ids=shown, n_cards=len(shown), n_set=len(g1c[c["case_id"]]))
        rec.update(j, n_cite_tags=ntags, seconds=round(time.time() - t0, 2), done_at=_now())
        if not has_gold:                                     # 沒有 gold：不寫任何依 gold 的欄位（score_t3.py 在本機重算）
            rec["n_not_in_gold"] = None
            for x in rec["citations"]:
                x.pop("in_gold", None)
        buf.append(rec)
        if len(buf) >= FLUSH:
            append_jsonl(out_f, buf)
            buf.clear()
    if buf:
        append_jsonl(out_f, buf)
        buf.clear()


if __name__ == "__main__":
    raise SystemExit(main())
