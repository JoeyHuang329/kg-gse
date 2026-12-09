"""方法 G1（建議）：控制器驅動的逐槽精確 PoE 引用選擇。
每個引用槽：對「候選條文字串 + 結束選項」逐一做 teacher-forcing 計分，
score = [log p_LM(str|ctx) − log p_LM(str|domain)]  (PMI_DC 消除表面形式偏差)
        + η · log q(x,p)                              (幾何先驗)
"""
from __future__ import annotations
import copy, math, torch

@torch.no_grad()
def continuation_logprobs(model, tok, prefix: str, conts: list[str], batch_size: int = 8) -> list[float]:
    """回傳 log p(cont | prefix)（逐 token 加總）。前綴與續寫分開切詞再串接，所有候選共用同一前綴切法。"""
    dev = next(model.parameters()).device
    pre = tok(prefix, add_special_tokens=False).input_ids
    outs: list[float] = []
    for i in range(0, len(conts), batch_size):
        chunk = [tok(c, add_special_tokens=False).input_ids for c in conts[i:i + batch_size]]
        L = max(len(pre) + len(c) for c in chunk)
        pad = tok.pad_token_id if tok.pad_token_id is not None else 0
        ids = torch.full((len(chunk), L), pad, dtype=torch.long)
        att = torch.zeros((len(chunk), L), dtype=torch.long)
        for j, c in enumerate(chunk):
            seq = pre + c; ids[j, :len(seq)] = torch.tensor(seq); att[j, :len(seq)] = 1
        logits = model(input_ids=ids.to(dev), attention_mask=att.to(dev)).logits.float()
        logp = torch.log_softmax(logits[:, :-1], -1)
        for j, c in enumerate(chunk):
            pos = torch.arange(len(pre) - 1, len(pre) - 1 + len(c), device=dev)
            tgt = torch.tensor(c, device=dev)
            outs.append(logp[j, pos, tgt].sum().item())
    return outs

def _cache_kw(model) -> str:
    """transformers 5.x 把 forward 的 past_key_values 改名為 cache（舊名會警告、5.40 移除）。"""
    import inspect
    return "cache" if "cache" in inspect.signature(model.forward).parameters else "past_key_values"


def _crop_to(cache, length: int) -> None:
    """把 cache 裁回 length 個 token。transformers 5.x 的 crop 只接受負數（從尾端移除幾個 token）；舊版接受正數（保留長度）。"""
    extra = cache.get_seq_length() - length
    if extra <= 0:
        return
    try:
        cache.crop(-extra)
    except (ValueError, TypeError):
        cache.crop(length)


@torch.no_grad()
def continuation_logprobs_cached(model, tok, prefix: str, conts: list[str], batch_size: int = 1) -> list[float]:
    """與 continuation_logprobs 相同（log p(cont | prefix)，前綴與續寫分開切詞），但前綴只前向一次（05 §3「共用前綴 KV cache」）。
    batch_size＝1（預設）：逐一計算續寫，每次算完把 cache 裁回前綴長度（DynamicCache.crop），不複製 cache；
    batch_size＞1：前綴 cache 複製並重複到批次大小（batch_repeat_interleave；長前綴時很佔顯存）。
    第一個續寫 token 的機率取自前綴最後一個位置的 logits。數值與不共用版本的差異以測試確認（< 1e-3）。"""
    dev = next(model.parameters()).device
    kw = _cache_kw(model)
    pre = tok(prefix, add_special_tokens=False).input_ids
    try:                                       # 只取最後一個位置的 logits（CC-30 c：長前綴的全序列 logits 會 OOM 後重試）
        out = model(input_ids=torch.tensor([pre], device=dev), use_cache=True, logits_to_keep=1)
    except TypeError:
        out = model(input_ids=torch.tensor([pre], device=dev), use_cache=True)
    cache = getattr(out, "cache", None)
    if cache is None:
        cache = out.past_key_values
    last = torch.log_softmax(out.logits[0, -1].float(), -1)
    P = len(pre)
    pad = tok.pad_token_id if tok.pad_token_id is not None else 0
    res: list[float] = []
    if batch_size <= 1:
        for c in conts:
            ids = tok(c, add_special_tokens=False).input_ids
            v = last[ids[0]].item()
            if len(ids) > 1:
                lo = model(input_ids=torch.tensor([ids[:-1]], device=dev), use_cache=True, **{kw: cache}).logits[0].float()
                lp = torch.log_softmax(lo, -1)
                v += lp[torch.arange(len(ids) - 1, device=dev), torch.tensor(ids[1:], device=dev)].sum().item()
                _crop_to(cache, P)
            res.append(v)
        return res
    for i in range(0, len(conts), batch_size):
        chunk = [tok(c, add_special_tokens=False).input_ids for c in conts[i:i + batch_size]]
        n, L = len(chunk), max(len(c) for c in chunk)
        ids = torch.full((n, L), pad, dtype=torch.long)
        att = torch.zeros((n, P + L), dtype=torch.long)
        att[:, :P] = 1
        for j, c in enumerate(chunk):
            ids[j, :len(c)] = torch.tensor(c); att[j, P:P + len(c)] = 1
        c2 = copy.deepcopy(cache)
        c2.batch_repeat_interleave(n)
        lp = torch.log_softmax(model(input_ids=ids.to(dev), attention_mask=att.to(dev), use_cache=True,
                                     **{kw: c2}).logits.float(), -1)
        for j, c in enumerate(chunk):
            v = last[c[0]].item()
            if len(c) > 1:
                pos = torch.arange(0, len(c) - 1, device=dev)
                v += lp[j, pos, torch.tensor(c[1:], device=dev)].sum().item()
            res.append(v)
        del c2
    return res


def select_citations(model, tok, context: str, cands: list[str], q: dict[str, float], eta: float,
                     domain_prefix: str = "適用條文：<cite>", open_tag: str = "<cite>", close_tag: str = "</cite>",
                     end_option: str = "〔無其他適用條文〕", q_end: float = 0.5, max_k: int = 8, use_pmi: bool = True,
                     scorer=None, lm_norm: str = "sum", stop_rule: str = "end_option", min_k: int = 0):
    """逐槽選擇條文，直到「結束選項」勝出（或達 max_k）。回傳 (chosen, trace)。
    min_k（第二階段 G1v2；W-03、74 §2.2）：已選條數 < min_k 且還有剩餘候選時，結束選項照常計分、記入 trace，但不參與 argmax
    （q_threshold 規則在此時也不觸發）。剩餘候選為 0 時照常結束。預設 0＝第一階段行為（選擇結果不變）。
    輸出為空集合時，最後一槽的 trace 加上 empty_reason：no_candidates（候選集合是空的）｜end_chosen（第一槽選了結束選項）。
    scorer：計分函式（預設 continuation_logprobs；run_t3 用 continuation_logprobs_cached）。
    lm_norm：sum（逐 token 加總，預設）｜mean（LM 與 domain 的 log p 都除以續寫的 token 數；候選與結束選項相同；CC-30 b）。
    stop_rule：end_option（結束選項勝出才停）｜q_threshold（另外：最佳候選的 q < q_end 也停；CC-30 備案）。
    trace：每槽 {"opts": {選項: [lm, dom, prior, n_tok]}, "pick": 選項或 None}（lm、dom 已依 lm_norm 處理；PMI＝lm−dom）。"""
    scorer = scorer or continuation_logprobs
    if lm_norm not in ("sum", "mean") or stop_rule not in ("end_option", "q_threshold"):
        raise ValueError(f"lm_norm={lm_norm} stop_rule={stop_rule}")
    chosen, trace = [], []
    dom_cache: dict[str, float] = {}
    ntok: dict[str, int] = {}

    def n_of(o):
        if o not in ntok:
            ntok[o] = len(tok(o + close_tag, add_special_tokens=False).input_ids)
        return ntok[o]
    while len(chosen) < max_k:
        remaining = [c for c in cands if c not in chosen]
        options = remaining + [end_option]
        prefix = context + "".join(f"{open_tag}{c}{close_tag}" for c in chosen) + open_tag
        lm = scorer(model, tok, prefix, [o + close_tag for o in options])
        if lm_norm == "mean":
            lm = [v / n_of(o) for v, o in zip(lm, options)]
        dom = [0.0] * len(options)
        if use_pmi:
            need = [o for o in options if o not in dom_cache]
            for o, v in zip(need, scorer(model, tok, domain_prefix, [o + close_tag for o in need])):
                dom_cache[o] = v / n_of(o) if lm_norm == "mean" else v
            dom = [dom_cache[o] for o in options]
        prior = [eta * math.log(max(q[c], 1e-6)) for c in remaining] + [eta * math.log(q_end)]
        total = [a - d + b for a, d, b in zip(lm, dom, prior)]
        must = len(chosen) < min_k and bool(remaining)          # min_k：結束選項（最後一個）不參與 argmax
        best = max(range(len(remaining) if must else len(options)), key=lambda i: total[i])
        pick = options[best]
        if pick != end_option and stop_rule == "q_threshold" and q[pick] < q_end and not must:
            pick = end_option
        trace.append({"opts": {o: [round(a, 4), round(d, 4), round(b, 4), n_of(o)] for o, a, d, b in zip(options, lm, dom, prior)},
                      "pick": None if pick == end_option else pick})
        if pick == end_option:
            break
        chosen.append(pick)
    if not chosen and trace:                                  # max_k＝0 時沒有任何槽，trace 維持空的（與第一階段相同）
        trace[-1]["empty_reason"] = "no_candidates" if not cands else "end_chosen"
    return chosen, trace
