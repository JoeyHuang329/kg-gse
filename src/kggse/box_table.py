"""框線字元表格（┌─┬─┐│├┼┤└┴┘）→ 列與儲存格。

全國法規資料庫匯出的法規 PDF 會把條文內的表格畫成框線字元（例：升降機安全檢查構造標準第 5 條）。
本模組把一個框線表格區塊轉成 list[list[str]]，並回報是否為不規則表格（合併儲存格）。

演算法：
1. 以「├…┤」「└…┘」等水平分隔線把區塊切成「列」。
2. 每列內的每一行以「│」切成欄；同一欄的多行文字串接成一個儲存格。
3. 若某列的欄數與表頭不同（常見於合併儲存格），標記 IRREGULAR，儲存格仍保留，交給人工或 LLM 修正。
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field

BOX_CHARS = set("┌┬┐├┼┤└┴┘─│")
_HSEP = re.compile(r"^[\s]*[┌├└][─┬┼┴┤┐┘\s]*[┐┤┘]?\s*$")


def is_box_line(line: str) -> bool:
    s = line.strip()
    return bool(s) and (s[0] in "┌├└│" or s.count("│") >= 2)


@dataclass
class BoxTable:
    rows: list[list[str]]
    flags: list[str] = field(default_factory=list)
    cells: list[dict] = field(default_factory=list)   # 格網解析才有：[{r0,r1,c0,c1,text}]，保留真正的跨列／跨欄範圍

    def to_markdown(self) -> str:
        if not self.rows:
            return ""
        w = max(len(r) for r in self.rows)
        rows = [r + [""] * (w - len(r)) for r in self.rows]
        esc = lambda c: c.replace("|", "\\|")
        out = ["| " + " | ".join(esc(c) for c in rows[0]) + " |", "|" + "---|" * w]
        out += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows[1:]]
        return "\n".join(out)


_VBORDER = re.compile(r"[│├┼┤]")
_SEPCELL = re.compile(r"^[─\s]+$")


def _raw_cells(line: str) -> list[str]:
    parts = _VBORDER.split(line.strip())
    if parts and parts[0] == "":
        parts = parts[1:]
    if parts and parts[-1].strip() == "":
        parts = parts[:-1]
    return parts


def _parse_box_table_legacy(block: str) -> BoxTable:
    """（舊版，格網解析失敗時的後備）支援「列內局部分隔線」造成的跨列儲存格（rowspan）：例如左欄「縱彈性係數 E」跨「鋼材／鋁合金」兩列。"""
    lines = [l for l in block.split("\n") if l.strip()]
    groups: list[list[str]] = []
    cur: list[str] = []
    for l in lines:
        if _HSEP.match(l):
            if cur:
                groups.append(cur)
                cur = []
        else:
            cur.append(l)
    if cur:
        groups.append(cur)
    rows: list[list[str]] = []
    flags: set[str] = set()
    for g in groups:
        ncol = max(len(_raw_cells(l)) for l in g)
        sub: list[dict[int, str]] = [dict()]
        idx = [0] * ncol
        for l in g:
            parts = _raw_cells(l)
            if len(parts) != ncol:
                flags.add("IRREGULAR_ROW")
            for j, cell in enumerate(parts):
                if _SEPCELL.match(cell) and "─" in cell:     # 這一欄在此換到下一個子列
                    idx[j] += 1
                    flags.add("ROWSPAN")
                    while len(sub) <= idx[j]:
                        sub.append(dict())
                    continue
                t = re.sub(r"\s+", "", cell)
                if t:
                    sub[idx[j]][j] = sub[idx[j]].get(j, "") + t
        n = len(sub)
        for r in range(n):
            row = []
            for j in range(ncol):
                # 跨列欄位：沿用最近一個有內容的子列
                k = min(r, idx[j])
                row.append(sub[k].get(j, ""))
            rows.append(row)
    if rows and any(len(r) != len(rows[0]) for r in rows):
        flags.add("IRREGULAR")
    return BoxTable(rows=rows, flags=sorted(flags))


# ---------------------------------------------------------------------------------------------
# 格網解析（處理跨欄表頭、整列備註、分隔線右側夾文字）
# 原理：把每行文字換算成「顯示欄位」（框線字元與全形字寬 2、ASCII 寬 1；若這樣換算後各行總寬不齊，
# 改用框線寬 1 再試），以純框線行的 ┬┼┴ 位置當作欄界，文字行的 │ 吸附到最近的欄界，
# 兩個相鄰儲存格若中間沒有框線就合併（colspan／rowspan），最後沿用既有語意輸出：
# 跨列 → 每列複製；跨欄 → 只放在最左欄，其餘留空。
# ---------------------------------------------------------------------------------------------
import unicodedata

_STRUCT = set("┌┬┐├┼┤└┴┘│")
_SNAP_TOL = 3


def _cw(ch: str, box_w: int) -> int:
    if ch in BOX_CHARS:
        return box_w
    return 2 if unicodedata.east_asian_width(ch) in "WFA" else 1


def _segments(line: str, box_w: int):
    """回傳 (bars, segs)：bars＝[(x, idx)] 框線字元位置；segs[i]＝第 i 與 i+1 條框線之間的文字。"""
    x, bars, segs, cur = 0, [], [], []
    for ch in line:
        if ch in _STRUCT:
            if bars:
                segs.append("".join(cur))
            bars.append(x)
            cur = []
        else:
            cur.append(ch)
        x += _cw(ch, box_w)
    return bars, segs, x


def _parse_box_table_grid(block: str) -> BoxTable | None:
    lines = [l.strip() for l in block.split("\n") if l.strip()]
    if len(lines) < 3:
        return None
    best = None
    for box_w in (2, 1):                       # 先試框線寬 2（真實 PDF）、再試 1（手寫範例）
        widths = [_segments(l, box_w)[2] for l in lines]
        spread = max(widths) - min(widths)
        if best is None or spread < best[0]:
            best = (spread, box_w)
    box_w = best[1]
    info = [_segments(l, box_w) for l in lines]
    pure = [i for i, l in enumerate(lines) if set(l) <= BOX_CHARS | {" "}]
    if not pure:
        return None
    canon = sorted({x for i in pure for x in info[i][0]})
    # 同一欄界在不同純框線行可能差 1–2 格 → 合併
    merged: list[int] = []
    for x in canon:
        if merged and x - merged[-1] <= 1:
            continue
        merged.append(x)
    canon = merged
    if len(canon) < 2:
        return None

    def snap(x: int) -> int | None:
        j = min(range(len(canon)), key=lambda k: abs(canon[k] - x))
        return j if abs(canon[j] - x) <= _SNAP_TOL else None

    n_units = len(canon) - 1
    # 每行 → 儲存格段落：[(u0, u1, text, is_rule)]
    rows_segs: list[list[tuple[int, int, str, bool]]] = []
    for (bars, segs, _), line in zip(info, lines):
        idx = [snap(x) for x in bars]
        items = []
        for k, seg in enumerate(segs):
            a, b = idx[k], idx[k + 1]
            if a is None or b is None or b <= a:
                continue
            body = seg.strip()
            is_rule = bool(body) and set(body) <= {"─"}
            items.append((a, b, "" if is_rule else seg, is_rule))
        if not items:
            return None
        rows_segs.append(items)
    # 節點與合併
    parent: dict[tuple[int, int], tuple[int, int]] = {}

    def find(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    def union(a, b):
        parent.setdefault(a, a); parent.setdefault(b, b)
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    text_of: dict[tuple[int, int], str] = {}
    is_rule_line = []
    for y, items in enumerate(rows_segs):
        rule_here = False
        for a, b, text, is_rule in items:
            if is_rule:
                rule_here = True
                continue
            for u in range(a, b):
                node = (y, u)
                parent.setdefault(node, node)
                text_of[node] = text if u == a else ""
                if u > a:
                    union((y, a), node)
        is_rule_line.append(rule_here)
    for (y, u) in list(parent):
        if (y + 1, u) in parent:
            union((y, u), (y + 1, u))
    # 列帶：第 k 條「含水平線的行」之後的行屬於帶 k
    band_of, k = [], 0
    for y in range(len(rows_segs)):
        band_of.append(k)
        if is_rule_line[y]:
            k += 1
    cells: dict[tuple[int, int], dict] = {}
    for node in sorted(parent):
        r = find(node)
        c = cells.setdefault(r, {"nodes": []})
        c["nodes"].append(node)
    used_bands = sorted({band_of[y] for (y, _) in parent})
    bidx = {b: i for i, b in enumerate(used_bands)}
    out_cells, flags = [], set()
    grid = [["" for _ in range(n_units)] for _ in used_bands]
    for c in cells.values():
        nodes = sorted(c["nodes"])
        txt = "".join(re.sub(r"\s+", "", text_of.get(n, "")) for n in nodes)
        r0 = min(bidx[band_of[y]] for y, _ in nodes); r1 = max(bidx[band_of[y]] for y, _ in nodes)
        c0 = min(u for _, u in nodes); c1 = max(u for _, u in nodes)
        if r1 > r0:
            flags.add("ROWSPAN")
        if c1 > c0:
            flags.add("COLSPAN")
        out_cells.append({"r0": r0, "r1": r1, "c0": c0, "c1": c1, "text": txt})
        for r in range(r0, r1 + 1):
            if not grid[r][c0]:
                grid[r][c0] = txt
    out_cells.sort(key=lambda d: (d["r0"], d["c0"]))
    if not grid or not any(any(r) for r in grid):
        return None
    return BoxTable(rows=grid, flags=sorted(flags), cells=out_cells)


def parse_box_table(block: str) -> BoxTable:
    """框線表格 → rows。先用格網解析（跨欄表頭、整列備註等）；失敗時退回舊版逐列解析並加 GRID_FALLBACK 旗標。"""
    try:
        t = _parse_box_table_grid(block)
    except Exception:  # noqa: BLE001
        t = None
    if t is not None:
        return t
    t = _parse_box_table_legacy(block)
    t.flags = sorted(set(t.flags) | {"GRID_FALLBACK"})
    return t


def extract_box_blocks(text: str) -> list[tuple[int, int, str]]:
    """回傳 (起始行, 結束行, 區塊文字)。連續的框線行視為一個表格。"""
    lines = text.split("\n")
    out, i = [], 0
    while i < len(lines):
        if lines[i].strip().startswith("┌"):
            j = i
            while j + 1 < len(lines) and (is_box_line(lines[j + 1]) or _HSEP.match(lines[j + 1] or "")):
                j += 1
                if lines[j].strip().startswith("└"):
                    break
            out.append((i, j, "\n".join(lines[i:j + 1])))
            i = j + 1
        else:
            i += 1
    return out
