"""圖譜節點的編碼文字（CC-22；4-2a 句向量的唯一輸入來源）。全部先 NFKC（norm_text）。

- 條（Article）：text_with_context。
- 項、款、目（Paragraph／Subparagraph／Item）：「法規名｜第N條第M項（第K款）：該節點原文」。
- 母法依據（BasisCategory，以及被當作包含對 basis 的項）：CC-22「法規名｜章｜條項款：項首句＋本節點與下層文字」。
- docs_plain（消融用，只有條）：「法規名：條文」。
"""
from __future__ import annotations

from .textnorm import norm_text

CONTEXT_MAX = 1800


def label(node_id: str, art: dict) -> str:
    """節點 ID → 「第6條第1項第5款」（a11-1 → 第11條之1）。"""
    key = art.get("key") or node_id.split("/")[1]
    num = key[1:]
    s = f"第{num.split('-')[0]}條" + (f"之{num.split('-')[1]}" if "-" in num else "")
    for p in node_id.split("/")[2:]:
        s += {"p": "第{}項", "s": "第{}款", "i": "第{}目"}.get(p[:1], "{}").format(p[1:])
    return s


def _order(ch: str):
    tail = ch.rsplit("/", 1)[-1]
    return (tail[:1], int(tail[1:]) if tail[1:].isdigit() else 0, tail)


def flat(nid: str, N: dict, children: dict) -> str:
    """節點與其所有下層節點的文字（款、目依編號數值排序）。"""
    return " ".join([N[nid].get("text", "") or ""] +
                    [flat(c, N, children) for c in sorted(children.get(nid, []), key=_order) if c in N]).strip()


def basis_text(nid: str, N: dict, children: dict) -> str:
    """CC-22：母法依據節點的替代文字。條節點有 text_with_context 時直接用它。"""
    node = N[nid]
    if node.get("text_with_context"):
        return norm_text(node["text_with_context"])
    parts = nid.split("/")
    art = N.get("/".join(parts[:2]))
    if art is None:
        return norm_text(node.get("text", ""))
    lead = N.get("/".join(parts[:3]), {}).get("text", "") + " " if len(parts) >= 4 else ""
    chapter = art.get("chapter") if art.get("chapter") not in (None, "None") else None
    head = "｜".join(x for x in (art.get("law"), chapter, label(nid, art)) if x)
    return norm_text(head + "：" + lead + flat(nid, N, children))[:CONTEXT_MAX]


def part_text(nid: str, N: dict) -> str:
    """項、款、目：「法規名｜第N條第M項（第K款）：該節點原文」。"""
    parts = nid.split("/")
    art = N.get("/".join(parts[:2]), {})
    return norm_text(f"{N[nid].get('law') or art.get('law', '')}｜{label(nid, art)}：{N[nid].get('text', '') or ''}")[:CONTEXT_MAX]


def plain_text(nid: str, N: dict) -> str:
    """docs_plain（V-11 消融）：法規名：條文（只有條）。"""
    n = N[nid]
    return norm_text(f"{n.get('law', '')}：{n.get('text', '') or ''}")[:CONTEXT_MAX]
