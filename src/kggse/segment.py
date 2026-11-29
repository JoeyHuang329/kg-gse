"""法規條文 → 項／款／目切分（有限狀態機）。
支援兩種項標記：全國法規資料庫 PDF/文字的行首數字（「1   …」），或無編號時以換行分段。"""
from __future__ import annotations
import re
from dataclasses import dataclass, field

KUAN_RE = re.compile(r"^(?:[一二三四五六七八九十]+)、")
MU_RE = re.compile(r"^[（(](?:[一二三四五六七八九十]+)[)）]")
PARA_NUM_RE = re.compile(r"^(\d{1,2})\s{2,}")
TABLE_CHARS = set("┌┬┐├┼┤└┴┘─│")

@dataclass
class Node:
    level: str            # article / paragraph / subparagraph / item
    num: int
    text: str
    children: list = field(default_factory=list)
    flags: list = field(default_factory=list)

def _cn(s: str) -> int:
    from .citations import cn2int
    return cn2int(s)

def segment_article(body: str) -> Node:
    lines = [l.rstrip() for l in body.split("\n") if l.strip()]
    art = Node("article", 0, body)
    if any(ch in TABLE_CHARS for ch in body):
        art.flags.append("HAS_BOX_TABLE")
    if re.search(r"──|√|[σωλτψ]", body):
        art.flags.append("HAS_FORMULA_OR_SYMBOL")
    if "附表" in body:
        art.flags.append("REFERS_APPENDIX")
    numbered = any(PARA_NUM_RE.match(l) for l in lines)
    para, kuan = None, None
    for l in lines:
        s = l.strip()
        m = PARA_NUM_RE.match(l)
        if numbered and m:
            para = Node("paragraph", int(m.group(1)), l[m.end():].strip()); art.children.append(para); kuan = None
            continue
        if para is None:                                  # 單項條文（無項編號）
            para = Node("paragraph", 1, ""); art.children.append(para)
        if KUAN_RE.match(s):
            kuan = Node("subparagraph", _cn(s.split("、")[0]), s); para.children.append(kuan)
        elif MU_RE.match(s) and kuan is not None:
            kuan.children.append(Node("item", _cn(re.sub(r"[（()）]", "", MU_RE.match(s).group(0))), s))
        elif kuan is not None:
            # 續行（折行）：已經開了目就接在最後一個目後面，否則接在款後面
            (kuan.children[-1] if kuan.children else kuan).text += s
        else:
            para.text += s
    return art
