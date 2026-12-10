"""台灣法規引用解析器（最小可用版）。
輸入：報告中的引用字串（可含全形字、換行、國字數字、「暨」雙層引用、壓縮列舉）。
輸出：CitationRef 清單，每筆含正規化法規名、條/之/項/款/目、角色與旗標。"""
from __future__ import annotations
import re, unicodedata
from pathlib import Path
from dataclasses import dataclass, field, asdict

from .textnorm import norm_text

# ---- 1. 法規名稱別名表（實作時改由全國法規資料庫的沿革欄位 + 語料挖掘自動擴充） ----
BUILTIN_ALIASES: dict[str, tuple[str, list[str]]] = {   # 內建表：測試 fixture／aliases.json 不存在時的後備
    # 別名: (正規名稱, 旗標)
    "職業安全衛生法": ("職業安全衛生法", []),
    "職安法": ("職業安全衛生法", ["ABBREV"]),
    "本法": ("<ANAPHORA_LAW>", ["ANAPHORA"]),
    "職業安全衛生": ("職業安全衛生法", ["TYPO_MISSING_FA"]),          # 前期資料中的缺字
    "勞工安全衛生法": ("職業安全衛生法", ["OLD_NAME", "RENUMBER_CHECK"]),
    "職業安全衛生設施規則": ("職業安全衛生設施規則", []),
    "設施規則": ("職業安全衛生設施規則", ["ABBREV"]),
    "勞工安全衛生設施規則": ("職業安全衛生設施規則", ["OLD_NAME", "RENUMBER_CHECK"]),
    "營造安全衛生設施標準": ("營造安全衛生設施標準", []),
    "營造標準": ("營造安全衛生設施標準", ["ABBREV"]),
    "職業安全衛生管理辦法": ("職業安全衛生管理辦法", []),
    "勞工安全衛生組織管理及自動檢查辦法": ("職業安全衛生管理辦法", ["OLD_NAME", "RENUMBER_CHECK"]),
    "職業安全衛生教育訓練規則": ("職業安全衛生教育訓練規則", []),
    "勞工安全衛生教育訓練規則": ("職業安全衛生教育訓練規則", ["OLD_NAME", "RENUMBER_CHECK"]),
    "勞工健康保護規則": ("勞工健康保護規則", []),
    "起重升降機具安全規則": ("起重升降機具安全規則", []),
    "勞動基準法": ("勞動基準法", []),
    # 範圍外法規（3-2 裁決 4：與勞動基準法同列 OUT_OF_SCOPE，分開計數）
    "勞工保險條例": ("勞工保險條例", []),
    "勞保條例": ("勞工保險條例", ["ABBREV"]),
    "就業服務法": ("就業服務法", []),
    "勞工職業災害保險及保護法": ("勞工職業災害保險及保護法", []),
    "職災保險法": ("勞工職業災害保險及保護法", ["ABBREV"]),
    # CC-11：非職安法體系 → OUT_OF_SCOPE
    "屋內線路裝置規則": ("屋內線路裝置規則", []),
    "用戶用電設備裝置規則": ("用戶用電設備裝置規則", []),
    "電業法": ("電業法", []),
    "勞動基準法施行細則": ("勞動基準法施行細則", []),
    "職業安全衛生法施行細則": ("職業安全衛生法施行細則", []),   # 與 aliases.json 相同；讓測試在沒有 data/ 的 clone 也成立
    "就業保險法": ("就業保險法", []),
    "勞動檢查法": ("勞動檢查法", []),
    "吊籠作業通報自治條例": ("吊籠作業通報自治條例", []),
    # 2014 改名前的舊名（照 OLD_NAME 規則處理：UNRESOLVED）
    "勞工作業場所容許濃度標準": ("勞工作業場所容許暴露標準", ["OLD_NAME", "RENUMBER_CHECK"]),
}
PARENT_LAWS = {"職業安全衛生法"}                         # 「暨」後的母法
JI_IMPLICIT_PARENT = "職業安全衛生法"                      # 「暨」後沒寫法規名時的法規
MANAGEMENT_LAWS = {"職業安全衛生管理辦法", "職業安全衛生教育訓練規則", "勞工健康保護規則"}  # 需由裁決清單確認
MGMT_ARTS_IN_PARENT = {20, 21, 23, 25, 32, 34}             # 職安法中的管理類條文（B5-ext 已裁決；注意 2025 修法條號）
BASIS_ARTS_IN_PARENT = {6, 51}                             # 職安法中的依據條文（第 6 條；第 51 條：B5-ext 已裁決）
ENFORCEMENT_RULES = "職業安全衛生法施行細則"                # 角色跟著同一括號「暨」後的母法條文（B5-ext）
ENFORCEMENT_DEFAULT_ROLE = {31: "MANAGEMENT"}              # 沒有「暨」時的預設（CC-11／B5-ext：第 31 條 → MANAGEMENT）
PENALTY_ARTS_IN_PARENT = set(range(40, 50))
OUT_OF_SCOPE_LAWS = {"勞動基準法", "勞工保險條例", "就業服務法", "勞工職業災害保險及保護法",          # 3-2 裁決 4
                     "屋內線路裝置規則", "用戶用電設備裝置規則", "電業法", "勞動基準法施行細則", "就業保險法",
                     "勞動檢查法", "吊籠作業通報自治條例"}                                              # CC-11

ALIASES: dict[str, tuple[str, list[str]]] = dict(BUILTIN_ALIASES)
ALIASES_PATH = Path(__file__).resolve().parents[2] / "data" / "interim" / "laws" / "aliases.json"
_LAW_PAT = ""
_REF_RE = None  # type: ignore[assignment]


def use_aliases(table: dict[str, tuple[str, list[str]]] | None = None, path: Path | str | None = None) -> int:
    """切換別名表並重建「最長匹配」的正規表示式。table 給定 → 用它；否則從 path（預設 aliases.json）載入，
    檔不存在／壞掉 → 內建表。回傳別名數。"""
    global ALIASES, _LAW_PAT, _REF_RE
    if table is None:
        from .aliases import load_aliases_file
        table = load_aliases_file(Path(path) if path else ALIASES_PATH)
    ALIASES = dict(table) if table else dict(BUILTIN_ALIASES)
    _LAW_PAT = "|".join(sorted(map(re.escape, ALIASES), key=len, reverse=True))
    _REF_RE = re.compile(
        rf"(?P<law>{_LAW_PAT})?第(?P<art>\d+)條(?:之(?P<sub>\d+))?"
        r"(?:第(?P<para>[\d、,.及]+)項)?(?:第(?P<kuan>[\d、,.及]+)款)?(?:第(?P<mu>\d+)目)?"
    )
    return len(ALIASES)
_CN = {"零": 0, "〇": 0, "一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}

def cn2int(s: str) -> int:
    """國字數字 → int（支援到千位，如「一百二十八」「十九」）。"""
    total, num = 0, 0
    for ch in s:
        if ch in _CN:
            num = _CN[ch]
        elif ch in "十百千":
            unit = {"十": 10, "百": 100, "千": 1000}[ch]
            total += (num or 1) * unit
            num = 0
    return total + num

def normalize(text: str) -> str:
    t = norm_text(text)                              # NFKC＋部首補充折疊（textnorm）；全形數字/括號 → 半形
    t = re.sub(r"\s+", "", t)                        # 去除換行與空白（PDF 斷行常把「第\n1 項」拆開）
    t = re.sub(r"第([零〇一二兩三四五六七八九十百千]+)(條|項|款|目)", lambda m: f"第{cn2int(m.group(1))}{m.group(2)}", t)
    t = re.sub(r"條之([零〇一二兩三四五六七八九十]+)", lambda m: f"條之{cn2int(m.group(1))}", t)
    # 「第11之1條」（之在條前，臺中市寫法）、「第17-1條」→ 統一成「第11條之1」（＝a11-1）
    t = re.sub(r"第(\d+)(?:之|-)(\d+)條", r"第\1條之\2", t)
    # 漏寫「條」：「第25第1.2項」→「第25條第1.2項」（osha-107-003-161）；只在後面緊接第…項／款時補
    t = re.sub(r"第(\d+)第(?=[\d、,.及]+[項款])", r"第\1條第", t)
    # 項／款的分寫列舉與範圍：「第1項及第2項」→「第1、2項」；「第1款至第3款」「第1至3款」→「第1、2、3款」
    for unit in ("項", "款"):
        rng = re.compile(rf"第(\d+)(?:{unit})?至第?(\d+){unit}")
        t = rng.sub(lambda m: "第" + "、".join(str(i) for i in range(int(m.group(1)), int(m.group(2)) + 1)) + unit
                    if 0 < int(m.group(2)) - int(m.group(1)) <= 20 else m.group(0), t)
        sep = re.compile(rf"第([\d、,.及]+){unit}(?:及|、|與|和|,)第(\d+){unit}")
        while sep.search(t):
            t = sep.sub(lambda m: f"第{m.group(1)}、{m.group(2)}{unit}", t)
    return t

@dataclass
class CitationRef:
    raw: str
    law: str | None
    article: int
    article_sub: int | None = None      # 「第12條之1」的 1
    paragraph: int | None = None        # 項
    subparagraph: int | None = None     # 款
    item: int | None = None             # 目
    role: str = "SPECIFIC"              # SPECIFIC / BASIS / MANAGEMENT / PENALTY / OUT_OF_SCOPE
    flags: list[str] = field(default_factory=list)

    def canonical_id(self) -> str:
        a = f"a{self.article}" + (f"-{self.article_sub}" if self.article_sub else "")
        parts = [self.law or "<UNKNOWN>", a]
        if self.paragraph: parts.append(f"p{self.paragraph}")
        if self.subparagraph: parts.append(f"s{self.subparagraph}")
        if self.item: parts.append(f"i{self.item}")
        return "/".join(parts)

use_aliases()

def _expand(lst: str | None) -> list[int | None]:
    if not lst:
        return [None]
    return [int(x) for x in re.split(r"[、,.及]", lst) if x]

_CONT_RE = re.compile(r"(?:、|及|,|與)第(?P<para>[\d、,.及]+)項(?:第(?P<kuan>[\d、,.及]+)款)?(?!之)(?=[^條]|$)")

# 條號前緊接的「看起來像法規名、但不在別名表」的字串（含錯字：辨法、規定）
_UNKNOWN_LAW_RE = re.compile(r"[\u4e00-\u9fff]{2,}(?:法|條例|規則|標準|辦法|辨法|細則|準則|規定|規程)$")


def parse_segment(seg: str, carry_law: str | None) -> tuple[list[CitationRef], str | None]:
    refs = []
    prev_end = 0
    for m in _REF_RE.finditer(seg):
        flags = []
        if m.group("law"):
            law, fl = ALIASES[m.group("law")]
            flags += fl
            carry_law = law
        elif _UNKNOWN_LAW_RE.search(seg[prev_end:m.start()]) and not re.search(r"(?:同|該|前|上開|前開)(?:法|規則|標準|辦法)$", seg[prev_end:m.start()]):
            # 「…及勞工保險條例第14條」：前面緊接一個不認得的法規名 → 不承接上一部法規（否則會誤標成上一部的條號）
            law, carry_law = None, None
            flags.append("LAW_UNKNOWN_NAME")
        else:
            law = carry_law
            flags.append("LAW_CARRIED" if law else "LAW_MISSING")
        prev_end = m.end()
        paras, kuans = _expand(m.group("para")), _expand(m.group("kuan"))
        if len(kuans) > 1 and ("." in (m.group("kuan") or "")):
            flags.append("COMPRESSED_LIST")
        groups = [(paras, kuans, int(m.group("mu")) if m.group("mu") else None, m.group(0))]
        # 同條的後續項：「第1項第3款、第2項」「第1項第1、3款及第2項第1款」（沒有再寫「第N條」）
        while True:
            cm = _CONT_RE.match(seg, prev_end)
            if not cm:
                break
            groups.append((_expand(cm.group("para")), _expand(cm.group("kuan")), None, m.group(0) + cm.group(0)))
            prev_end = cm.end()
        for ps, ks, mu, raw in groups:
            for p in ps:
                for k in ks:
                    refs.append(CitationRef(raw=raw, law=law, article=int(m.group("art")),
                                            article_sub=int(m.group("sub")) if m.group("sub") else None,
                                            paragraph=p, subparagraph=k, item=mu, flags=list(flags)))
    return refs, carry_law

def assign_role(ref: CitationRef, after_ji: bool) -> str:
    if ref.law in OUT_OF_SCOPE_LAWS:
        return "OUT_OF_SCOPE"
    if ref.law in PARENT_LAWS:
        if ref.article in PENALTY_ARTS_IN_PARENT:
            return "PENALTY"
        if after_ji:
            return "BASIS"
        if ref.article in MGMT_ARTS_IN_PARENT:
            return "MANAGEMENT"
        return "BASIS" if ref.article in BASIS_ARTS_IN_PARENT else "SPECIFIC"   # 母法直接義務（如第37條通報）視為 SPECIFIC
    if ref.law in MANAGEMENT_LAWS:
        return "MANAGEMENT"
    return "SPECIFIC"

def parse_citation_block(block: str) -> list[CitationRef]:
    """解析一個引用區塊，例如括號內的「X 暨 Y」。"""
    t = normalize(block).strip("()")
    parts = t.split("暨")
    out, carry = [], None
    for i, part in enumerate(parts):
        after_ji = i > 0
        if after_ji:
            # 「…暨第N條…」沒寫法規名 → 母法（職業安全衛生法）；不承接「暨」前的子法（3-3 核對器修正 1：
            # osha-106-003-76「設施規則第33條暨第6條第1項」＝設施規則 a33 SPECIFIC＋職安法 a6 BASIS）
            carry = JI_IMPLICIT_PARENT
        refs, carry = parse_segment(part, carry)
        if after_ji:
            for r in refs:                       # 只標到這段第一次明寫法規名之前的引用
                if "LAW_CARRIED" not in r.flags:
                    break
                if r.law == JI_IMPLICIT_PARENT:
                    r.flags = [f for f in r.flags if f != "LAW_CARRIED"] + ["LAW_JI_IMPLICIT_PARENT"]
        for r in refs:
            r.role = assign_role(r, after_ji)
            if after_ji:
                r.flags.append("AFTER_JI")
            if "OLD_NAME" in r.flags and r.role == "BASIS":
                r.flags.append("OLD_PARENT_ARTICLE")   # 勞工安全衛生法第5條 ≈ 職安法第6條，需條號對照
            out.append(r)
    # 施行細則：角色跟著同一括號「暨」後的母法條文（以條文表判定，不套「暨後→BASIS」）；
    # 「暨」後母法條文的角色不一致或沒有「暨」→ 不改（labels.role_undecided 列給使用者）
    parent_roles = {assign_role(r, False) for r in out if r.law in PARENT_LAWS and "AFTER_JI" in r.flags}
    if len(parent_roles) == 1:
        for r in out:
            if r.law == ENFORCEMENT_RULES and "AFTER_JI" not in r.flags:
                r.role = next(iter(parent_roles))
                r.flags.append("ROLE_FROM_JI_PARENT")
    for r in out:
        if (r.law == ENFORCEMENT_RULES and "ROLE_FROM_JI_PARENT" not in r.flags
                and r.article in ENFORCEMENT_DEFAULT_ROLE and not r.article_sub):
            r.role = ENFORCEMENT_DEFAULT_ROLE[r.article]
            r.flags.append("ROLE_ENFORCEMENT_DEFAULT")
    return out

def find_blocks(text: str) -> list[str]:
    """從報告全文找出含「條」的括號區塊（PDF 斷行先在 normalize 中處理）。"""
    t = normalize(text)
    return [m.group(0) for m in re.finditer(r"\([^()]*?第\d+條[^()]*?\)", t)]


SECTIONS_FOR_CITATIONS = ("cause", "measures_raw")   # 61 §1.4：只從原因分析＋對策抽引用，不得用全文


def find_blocks_in_sections(case: dict) -> list[tuple[str, str]]:
    """案件（cases_raw 的一列）→ [(段落名, 括號引用區塊)]。只看原因分析與對策；發生經過等其他段落不抽。"""
    out = []
    for sec in SECTIONS_FOR_CITATIONS:
        for b in find_blocks(case.get(sec) or ""):
            out.append((sec, b))
    return out
