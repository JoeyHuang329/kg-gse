"""方法 G1（建議）：控制器驅動的逐槽精確 PoE 引用選擇。
每個引用槽：對「候選條文字串 + 結束選項」逐一做 teacher-forcing 計分，
score = [log p_LM(str|ctx) − log p_LM(str|domain)]  (PMI_DC 消除表面形式偏差)
        + η · log q(x,p)                              (幾何先驗)
"""
from __future__ import annotations
import math, torch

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

def select_citations(model, tok, context: str, cands: list[str], q: dict[str, float], eta: float,
                     domain_prefix: str = "適用條文：<cite>", open_tag: str = "<cite>", close_tag: str = "</cite>",
                     end_option: str = "〔無其他適用條文〕", q_end: float = 0.5, max_k: int = 8, use_pmi: bool = True):
    """逐槽選擇條文，直到「結束選項」勝出。回傳 [(條文, 分數明細)]。"""
    chosen, trace = [], []
    dom_cache: dict[str, float] = {}
    while len(chosen) < max_k:
        remaining = [c for c in cands if c not in chosen]
        options = remaining + [end_option]
        prefix = context + "".join(f"{open_tag}{c}{close_tag}" for c in chosen) + open_tag
        lp = continuation_logprobs(model, tok, prefix, [o + close_tag for o in options])
        if use_pmi:
            need = [o for o in options if o not in dom_cache]
            for o, v in zip(need, continuation_logprobs(model, tok, domain_prefix, [o + close_tag for o in need])):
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
