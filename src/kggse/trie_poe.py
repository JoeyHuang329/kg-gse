"""方法 G2（補充）：token 層級前綴樹約束 + 望遠鏡相消的幾何先驗（適合候選集合很大時）。
使用方式：控制器在輸出 <cite> 後呼叫 generate(..., logits_processor=[TriePoEProcessor(...)])，
直到產生結束 token 序列。"""
from __future__ import annotations
import math, torch
from transformers import LogitsProcessor

class TokenTrie:
    def __init__(self):
        self.root: dict = {}
    def insert(self, ids: list[int], key: str, prior: float):
        node = self.root
        node.setdefault("_mass", []).append(prior)
        for t in ids:
            node = node.setdefault(t, {})
            node.setdefault("_mass", []).append(prior)
        node["_end"] = key
    def walk(self, ids: list[int]):
        node = self.root
        for t in ids:
            if t not in node:
                return None
            node = node[t]
        return node

def _logmass(node) -> float:
    return math.log(sum(node["_mass"]))

class TriePoEProcessor(LogitsProcessor):
    """prompt_len：進入引用區段時的序列長度（之後生成的 token 皆受約束）。
    每步：只允許 trie 子節點；對子節點 v 加上 g(prefix∘v) − g(prefix)，其中 g = log Σ π。"""
    def __init__(self, trie: TokenTrie, prompt_len: int, eta: float = 1.0):
        self.trie, self.prompt_len, self.eta = trie, prompt_len, eta
    def __call__(self, input_ids: torch.LongTensor, scores: torch.FloatTensor) -> torch.FloatTensor:
        out = torch.full_like(scores, float("-inf"))
        for b in range(input_ids.shape[0]):
            node = self.trie.walk(input_ids[b, self.prompt_len:].tolist())
            if node is None:
                continue
            children = [k for k in node if isinstance(k, int)]
            if not children:                      # 已完成一個完整字串：交給 EOS／停止條件
                continue
            base = _logmass(node)
            for t in children:
                out[b, t] = scores[b, t] + self.eta * (_logmass(node[t]) - base)
        return out

def build_trie(tok, strings: list[str], priors: dict[str, float], end_text: str = "</cite>") -> TokenTrie:
    """priors 為 π(p)（未正規化，例如 q(x,p)）。每個字串後接結束文字 → 無前綴碼。"""
    trie = TokenTrie()
    for s in strings:
        trie.insert(tok(s + end_text, add_special_tokens=False).input_ids, s, priors[s])
    return trie
