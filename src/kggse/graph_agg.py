"""簡化的 R-GCN 式關係聚合（1 層、關係平均；V-05）。

    h'_p = [ h_p ‖ (1/|R_p|) Σ_{r∈R_p} W_r · mean_{u∈N_r(p)} h_u ]

- 只有 1 層，沒有注意力；W_r 不含偏差，所以沒有鄰居的關係貢獻 0。
- |R_p| 只計 p 在該關係下「有鄰居」的關係種類；孤立節點 → [h_p ‖ 0]。
- 鄰接矩陣用 torch.sparse（COO，列正規化＝平均），不依賴 PyG。
- 報告中稱為「簡化的 R-GCN 式關係聚合」，不稱 RGAT。

關係（62 §4）：HAS_PART、REFERS_TO、DELEGATED_BY、SAME_CONCEPT，四種都雙向：
正向鍵為關係名，反向鍵為「<關係>^-1」，各有自己的 W_r。邊的方向沿用 legal_edges（src → dst）：
- HAS_PART（父 → 子）：正向＝父節點聚合子節點。has_part_depth=1（預設）只聚合直接子節點（條←項、項←款、款←目；
  中間層不在 node_index 時往下找到最近的、在 index 中的子孫）；has_part_depth="all" 取遞移閉包（條直接聚合其下所有項、款、目）。
  閉包下，款多的條（例：職安法 a6/p1 有 14 款）其均值主要由款決定，項的權重被稀釋；兩種設定只在 val_tune 比較（4-3）。
- REFERS_TO／DELEGATED_BY（來源條 → 被參照條／母法條）：正向＝來源聚合目標；反向＝目標聚合來源。
- SAME_CONCEPT（條 → Concept 節點）：Concept 節點通常不在 node_index（沒有文字特徵），
  此時改為「同一 concept 的條文彼此相連」（hub 收縮）。收縮後的關係是對稱的，反向矩陣與正向相同，
  所以只產生一個鍵 SAME_CONCEPT（不另給反向 W，避免同一資訊在 |R_p| 中算兩次）。

端點不在 node_index 時（例：REFERS_TO 指到項，但 node_index 只有條），沿 HAS_PART 往上找到最近的、
在 node_index 中的祖先（lift）；找不到就丟掉這條邊。自環一律去掉。
"""
from __future__ import annotations
from collections import defaultdict
from typing import Iterable, Mapping

import torch
import torch.nn as nn

DEFAULT_RELATIONS = ("HAS_PART", "REFERS_TO", "DELEGATED_BY", "SAME_CONCEPT")
INV = "^-1"


def _sparse_mean(pairs: Iterable[tuple[int, int]], n: int) -> torch.Tensor:
    """(row, col) 配對 → 列正規化的 [n, n] COO 稀疏矩陣（每列的值＝1/度數）。"""
    pairs = sorted(set(pairs))
    if not pairs:
        return torch.sparse_coo_tensor(torch.zeros((2, 0), dtype=torch.long), torch.zeros(0), (n, n), check_invariants=True).coalesce()
    idx = torch.tensor(pairs, dtype=torch.long).T
    deg = torch.bincount(idx[0], minlength=n).float()
    val = 1.0 / deg[idx[0]]
    return torch.sparse_coo_tensor(idx, val, (n, n), check_invariants=True).coalesce()


def build_adjacency(legal_edges: Iterable[Mapping], node_index: Mapping[str, int],
                    relations: Iterable[str] = DEFAULT_RELATIONS, *, bidirectional: bool = True,
                    has_part_depth: int | str = 1, hub_relations: Iterable[str] = ("SAME_CONCEPT",),
                    lift: bool = True) -> dict[str, torch.Tensor]:
    """legal_edges（含 src、dst、rel 的 dict）＋ node_index（node_id → 列號）→ {關係鍵: 稀疏鄰接}。

    回傳的每個矩陣 A_r 形狀 [N, N]，A_r[p, u] = 1/|N_r(p)|（u ∈ N_r(p)），所以 A_r @ h ＝ 鄰居平均。"""
    if has_part_depth not in (1, "all"):
        raise ValueError('has_part_depth 只能是 1 或 "all"')
    edges = list(legal_edges)
    relations = list(relations)
    hubs = set(hub_relations)
    n = len(node_index)
    parent: dict[str, str] = {}
    children: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        if e["rel"] == "HAS_PART":
            parent[e["dst"]] = e["src"]
            children[e["src"]].append(e["dst"])

    def up(x: str) -> int | None:
        seen = set()
        while x not in node_index:
            if not lift or x not in parent or x in seen:
                return None
            seen.add(x)
            x = parent[x]
        return node_index[x]

    out: dict[str, torch.Tensor] = {}
    for rel in relations:
        fwd: set[tuple[int, int]] = set()
        if rel == "HAS_PART":
            for p_id, i in node_index.items():
                stack = list(children.get(p_id, ()))
                while stack:
                    c = stack.pop()
                    if c in node_index and node_index[c] != i:
                        fwd.add((i, node_index[c]))
                        if has_part_depth == 1:
                            continue                     # 只到最近一層在 index 中的子孫
                    stack.extend(children.get(c, ()))
            hub_mode = False
        else:
            hub_members: dict[str, set[int]] = defaultdict(set)
            for e in edges:
                if e["rel"] != rel:
                    continue
                s = up(e["src"])
                if s is None:
                    continue
                if rel in hubs and e["dst"] not in node_index:
                    hub_members[e["dst"]].add(s)
                    continue
                d = up(e["dst"])
                if d is not None and d != s:
                    fwd.add((s, d))
            hub_mode = bool(hub_members)
            for members in hub_members.values():
                for a in members:
                    for b in members:
                        if a != b:
                            fwd.add((a, b))
        out[rel] = _sparse_mean(fwd, n)
        if bidirectional and not hub_mode:
            out[rel + INV] = _sparse_mean(((d, s) for s, d in fwd), n)
    return out


class RelMeanAgg(nn.Module):
    """簡化的 R-GCN 式關係聚合（1 層、關係平均）：h'_p = [h_p ‖ (1/|R_p|) Σ_r W_r · mean_{u∈N_r(p)} h_u]。

    relations：鄰接字典的鍵（含反向鍵，例如 build_adjacency(...) 的 keys()）；每個鍵一個 W_r（無偏差）。
    輸出維度 d_in + d_out。"""

    def __init__(self, d_in: int, d_out: int, relations: Iterable[str]):
        super().__init__()
        self.relations = list(relations)
        self.d_in, self.d_out = d_in, d_out
        self.W = nn.ModuleDict({self._k(r): nn.Linear(d_in, d_out, bias=False) for r in self.relations})

    @staticmethod
    def _k(r: str) -> str:              # ModuleDict 的鍵不能含 "."；"^-1" 可以，但統一轉成安全字元
        return r.replace("^-1", "__inv").replace(".", "_")

    def forward(self, h: torch.Tensor, adj: Mapping[str, torch.Tensor]) -> torch.Tensor:
        agg = h.new_zeros(h.shape[0], self.d_out)
        n_rel = h.new_zeros(h.shape[0], 1)
        for r in self.relations:
            A = adj.get(r)
            if A is None or A._nnz() == 0:
                continue
            A = A.to(h.device, h.dtype)
            agg = agg + self.W[self._k(r)](torch.sparse.mm(A, h))
            has = torch.zeros(h.shape[0], device=h.device, dtype=h.dtype)
            has[A.coalesce().indices()[0]] = 1.0
            n_rel = n_rel + has.unsqueeze(1)
        return torch.cat([h, agg / n_rel.clamp_min(1.0)], dim=-1)


def neighbor_means(h: torch.Tensor, adj: Mapping[str, torch.Tensor], relations: Iterable[str],
                   rows: torch.Tensor | None = None) -> tuple[torch.Tensor, torch.Tensor]:
    """節點特徵 h 固定（句向量）時，鄰居平均 A_r @ h 可以事先算好（4-3）：
    回傳 (means [R, n_rows, d], has [R, n_rows])；has＝該列在關係 r 下有鄰居。rows＝要保留的列（None＝全部）。"""
    ms, hs = [], []
    for r in relations:
        A = adj[r].coalesce()
        m = torch.sparse.mm(A.to(h.dtype), h)
        has = torch.zeros(h.shape[0], dtype=h.dtype)
        if A._nnz():
            has[A.indices()[0]] = 1.0
        ms.append(m if rows is None else m[rows])
        hs.append(has if rows is None else has[rows])
    return torch.stack(ms), torch.stack(hs)


def forward_precomputed(agg: "RelMeanAgg", h_rows: torch.Tensor, means: torch.Tensor, has: torch.Tensor) -> torch.Tensor:
    """與 RelMeanAgg.forward(h, adj)[rows] 相同，但用 neighbor_means 的結果（relations 順序須與 agg.relations 一致）。"""
    out = h_rows.new_zeros(h_rows.shape[0], agg.d_out)
    for i, r in enumerate(agg.relations):
        out = out + agg.W[agg._k(r)](means[i])          # 沒有鄰居的列 means＝0、W 無偏差 → 貢獻 0
    n_rel = has.sum(0).unsqueeze(1).clamp_min(1.0)
    return torch.cat([h_rows, out / n_rel], dim=-1)
