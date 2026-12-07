"""內容一致的條文連結：一段「描述某條規定的文字」→ 事故日有效版本中的哪一條？

輸入的文字可能是：
- 報告「災害防止對策」的改寫句（附條號 → 核對；沒附條號 → 推論）
- 處分紀錄的「違反法規內容」（例：「對於碼頭從事鐵管裝卸作業，未依其作業之危害性質，使勞工戴用安全帽。」）
  其「違反法規法條」多半只到職安法第 6 條第 1 項第 k 款（母法依據），具體子法條文要靠內容連結
- 原因分析的「不安全狀況」句

「名稱一致」不等於「內容一致」：報告寫的法規名稱與條號可能錯、可能是舊版號碼。所以分數由多個獨立訊號組成：
  s = s_lex（字元 n-gram 餘弦） + w_num·s_num（數值門檻一致） − w_mis·(句中數值不在條文中)
      + w_law·[法規名稱一致] − w_law_x·[有名稱提示但不一致] + w_b·[母法款別相容]
決策：第一名 ≥ tau 且勝第二名 ≥ margin → LINKED；有候選但不夠確定 → AMBIGUOUS（交 LLM 初判＋人工）；否則 NONE。
權重與門檻只用 train 的人工核對樣本調整（docs/context/03）。之後可加入稠密向量與 reranker 分數作為額外訊號。
"""
from __future__ import annotations
from dataclasses import dataclass, field

from .citation_verify import ArticleMatcher
from .law_kg import extract_numbers
from .textnorm import norm_text


@dataclass
class ArticleMeta:
    law: str                       # 正規法規名
    law_class: str = "obligation"  # obligation / structure / management / procedure / parent
    numbers: frozenset = frozenset()   # {(dim, value)}
    basis_kuan: frozenset = frozenset()  # 相容的職安法第 6 條第 1 項款別（由訓練資料學得或人工指定）


@dataclass
class LinkResult:
    status: str                    # LINKED / AMBIGUOUS / NONE
    best: tuple | None             # (vid, key)
    score: float
    margin: float
    ranked: list = field(default_factory=list)   # [(vid, key, total, parts)]
    name_consistent: bool | None = None


class ContentLinker:
    def __init__(self, matcher: ArticleMatcher, meta: dict, w_num=0.25, w_mis=0.10, w_law=0.10, w_law_x=0.15, w_b=0.08,
                 allowed_classes=("obligation", "structure", "parent", "management")):
        self.m, self.meta = matcher, meta
        self.w = dict(num=w_num, mis=w_mis, law=w_law, law_x=w_law_x, b=w_b)
        self.allowed = set(allowed_classes)

    @staticmethod
    def build_meta(texts: dict, law_of_vid, law_class_of=lambda law: "obligation") -> dict:
        """texts: {vid: {key: text}} → {(vid,key): ArticleMeta}"""
        out = {}
        for vid, arts in texts.items():
            law = law_of_vid(vid)
            for k, t in arts.items():
                out[(vid, k)] = ArticleMeta(law=law, law_class=law_class_of(law),
                                            numbers=frozenset(n.key() for n in extract_numbers(norm_text(t))))
        return out

    def link(self, sentence: str, vids_in_force: list[str], law_hint: set | None = None, basis_kuan: int | None = None,
             tau: float = 0.40, margin: float = 0.08, k: int = 5) -> LinkResult:
        sentence = norm_text(sentence)
        s = self.m.scores(sentence)
        sent_nums = {n.key() for n in extract_numbers(sentence)}
        vset = set(vids_in_force)
        ranked = []
        for i, (vid, key) in enumerate(self.m.index):
            if vid not in vset:
                continue
            meta = self.meta.get((vid, key))
            if meta is None or meta.law_class not in self.allowed:
                continue
            parts = {"lex": float(s[i])}
            if sent_nums:
                hit = len(sent_nums & meta.numbers)
                parts["num"] = self.w["num"] * hit / len(sent_nums)
                parts["mis"] = -self.w["mis"] * (len(sent_nums) - hit) / len(sent_nums)
            if law_hint:
                parts["law"] = self.w["law"] if meta.law in law_hint else -self.w["law_x"]
            if basis_kuan is not None and meta.basis_kuan:
                parts["basis"] = self.w["b"] if basis_kuan in meta.basis_kuan else -self.w["b"]
            ranked.append((vid, key, sum(parts.values()), parts))
        ranked.sort(key=lambda r: -r[2])
        if not ranked:
            return LinkResult("NONE", None, 0.0, 0.0)
        top = ranked[0]
        second = ranked[1][2] if len(ranked) > 1 else 0.0
        mg = top[2] - second
        status = "LINKED" if (top[2] >= tau and mg >= margin) else ("AMBIGUOUS" if top[2] >= tau * 0.6 else "NONE")
        nc = None if not law_hint else (self.meta[(top[0], top[1])].law in law_hint)
        return LinkResult(status, (top[0], top[1]), round(top[2], 4), round(mg, 4), ranked[:k], nc)
