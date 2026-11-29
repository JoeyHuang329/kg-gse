"""以本地訓練的小 BPE 分詞器 + 隨機初始化的小 GPT-2 測試生成控制邏輯（不需下載模型）。"""
import math, torch, pytest
from tokenizers import Tokenizer, models, trainers, pre_tokenizers
from transformers import PreTrainedTokenizerFast, GPT2Config, GPT2LMHeadModel
from kggse.gen_select import select_citations, continuation_logprobs
from kggse.trie_poe import build_trie, TriePoEProcessor

CANDS = ["營造安全衛生設施標準第19條第1項", "營造安全衛生設施標準第11條之1", "職業安全衛生設施規則第281條第1項",
         "職業安全衛生設施規則第224條第1項"]

@pytest.fixture(scope="module")
def lm():
    corpus = CANDS * 20 + ["罹災者於施工架上作業墜落", "<cite>", "</cite>", "〔無其他適用條文〕", "適用條文："] * 20
    t = Tokenizer(models.BPE(unk_token="[UNK]")); t.pre_tokenizer = pre_tokenizers.Split("", "isolated")
    t.train_from_iterator(corpus, trainers.BpeTrainer(vocab_size=300, special_tokens=["[UNK]", "[PAD]"]))
    tok = PreTrainedTokenizerFast(tokenizer_object=t, unk_token="[UNK]", pad_token="[PAD]")
    torch.manual_seed(0)
    model = GPT2LMHeadModel(GPT2Config(vocab_size=tok.vocab_size, n_embd=32, n_layer=2, n_head=2, n_positions=256, bos_token_id=None, eos_token_id=None)).eval()
    return model, tok

def test_g1_returns_only_candidates(lm):
    model, tok = lm
    q = {c: 0.9 if i < 2 else 0.05 for i, c in enumerate(CANDS)}
    chosen, trace = select_citations(model, tok, "案情：罹災者於施工架上作業墜落。", CANDS, q, eta=50.0, q_end=0.5)
    assert set(chosen) <= set(CANDS)
    assert set(chosen[:2]) == set(CANDS[:2])  # 先驗極強時應先選高 q 的兩條（同分時順序由 LM 決定）
    assert len(chosen) == 2                 # 之後結束選項勝出（0.5 > 0.05）

def test_g2_trie_only_generates_allowed_and_telescopes(lm):
    model, tok = lm
    pri = {c: [0.6, 0.3, 0.07, 0.03][i] for i, c in enumerate(CANDS)}
    trie = build_trie(tok, CANDS, pri)
    prompt = tok("案情：罹災者墜落。<cite>", add_special_tokens=False, return_tensors="pt").input_ids
    L = prompt.shape[1]
    proc = TriePoEProcessor(trie, prompt_len=L, eta=1.0)
    ids = prompt.clone(); bias_sum = 0.0
    for _ in range(64):
        with torch.no_grad(): logits = model(ids).logits[:, -1, :]
        new = proc(ids, logits.clone())
        if torch.isinf(new).all():
            break
        nxt = int(new.argmax(-1)); bias_sum += float((new[0, nxt] - logits[0, nxt]).detach())
        ids = torch.cat([ids, torch.tensor([[nxt]])], 1)
    text = tok.decode(ids[0, L:].tolist()).replace(" ", "")
    assert text.endswith("</cite>") and text[:-7] in CANDS
    chosen = text[:-7]
    assert math.isclose(bias_sum, math.log(pri[chosen] / sum(pri.values())), rel_tol=1e-4, abs_tol=1e-4)  # 望遠鏡相消

def test_continuation_logprobs_consistency(lm):
    model, tok = lm
    a = continuation_logprobs(model, tok, "前綴", ["營造", "營造安全"], batch_size=1)
    b = continuation_logprobs(model, tok, "前綴", ["營造", "營造安全"], batch_size=2)
    assert all(abs(x - y) < 1e-4 for x, y in zip(a, b))
