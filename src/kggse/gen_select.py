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
                     scorer=None):
    """逐槽選擇條文，直到「結束選項」勝出。回傳 [(條文, 分數明細)]。
    scorer：計分函式（預設 continuation_logprobs；run_t3 用 continuation_logprobs_cached）。"""
    scorer = scorer or continuation_logprobs
    chosen, trace = [], []
    dom_cache: dict[str, float] = {}
    while len(chosen) < max_k:
        remaining = [c for c in cands if c not in chosen]
        options = remaining + [end_option]
        prefix = context + "".join(f"{open_tag}{c}{close_tag}" for c in chosen) + open_tag
        lp = scorer(model, tok, prefix, [o + close_tag for o in options])
        if use_pmi:
            need = [o for o in options if o not in dom_cache]
            for o, v in zip(need, scorer(model, tok, domain_prefix, [o + close_tag for o in need])):
                dom_cache[o] = v
            lp = [a - dom_cache[o] for a, o in zip(lp, options)]
        prior = [eta * math.log(max(q[c], 1e-6)) for c in remaining] + [eta * math.log(q_end)]
        total = [a + b for a, b in zip(lp, prior)]
        best = max(range(len(options)), key=lambda i: total[i])
        trace.append({o: (round(a, 3), round(b, 3)) for o, a, b in zip(options, lp, prior)})
        if options[best] == end_option:
            break
        chosen.append(options[best])
    return chosen, trace
