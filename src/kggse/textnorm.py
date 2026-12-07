"""文字正規化（61 §1.1、63 §1.1）：NFKC＋部首補充字元折疊＋空白壓縮。

為什麼不只做 NFKC：
- 康熙部首（U+2F00–U+2FDF，例：⼀ → 一）與相容表意字（U+F900–U+FAFF）NFKC 會轉成標準字。
- 「部首補充」（U+2E80–U+2EFF，例：⺠）大多數**沒有** NFKC 對應，NFKC 之後仍是外觀相同、編碼不同的字。
  這類字用折疊表處理；折疊表只收資料中實際出現的字（統計腳本產生 → 人工確認 → data/interim/compat_chars.json）。

函式：
- norm_text(s, fold=None)：NFKC → 折疊 → 連續的空白／Tab／全形空白壓成一個半形空白（不動換行）。冪等。
- count_compat(s)：回傳 {"kangxi", "radical_supp", "compat_ideo"} 三個區段的字元數（NFKC 之前的原文）。
- load_fold(path)：讀折疊表 JSON（{"⺠": "民", ...} 或 {"fold": {...}}）；檔不存在 → 內建表。
"""
from __future__ import annotations
import json, re, unicodedata
from pathlib import Path

# 內建：常見且無 NFKC 對應的部首補充字元（外觀與右側標準字相同）。其餘由 compat_chars.json 補。
# 只收「非簡化」部首（簡化部首如 ⻩、⻨ 對應的是簡體字，不自動折疊）。
BUILTIN_FOLD: dict[str, str] = {"⺠": "民", "⻘": "青", "⻝": "食", "⻑": "長", "⻄": "西"}
FOLD_PATH = Path(__file__).resolve().parents[2] / "data" / "interim" / "compat_chars.json"

RANGES = {
    "kangxi": (0x2F00, 0x2FDF),
    "radical_supp": (0x2E80, 0x2EFF),
    "compat_ideo": (0xF900, 0xFAFF),
}
_WS = re.compile(r"[ \t　 ]+")


def load_fold(path: Path | str | None = None) -> dict[str, str]:
    p = Path(path) if path else FOLD_PATH
    table = dict(BUILTIN_FOLD)
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            d = d.get("fold", d) if isinstance(d, dict) else {}
            table.update({k: v for k, v in d.items() if isinstance(k, str) and isinstance(v, str) and len(k) == 1})
        except (json.JSONDecodeError, OSError):
            pass
    return table


_FOLD = load_fold()
_TRANS = str.maketrans(_FOLD)


def use_fold(table: dict[str, str] | None = None, path: Path | str | None = None) -> int:
    """切換折疊表（測試或設定檔指定路徑用）。回傳表的大小。"""
    global _FOLD, _TRANS
    _FOLD = dict(table) if table is not None else load_fold(path)
    _TRANS = str.maketrans(_FOLD)
    return len(_FOLD)


def norm_text(s: str, fold: dict[str, str] | None = None) -> str:
    if not s:
        return s or ""
    t = unicodedata.normalize("NFKC", s)
    t = t.translate(str.maketrans(fold) if fold is not None else _TRANS)
    return _WS.sub(" ", t)


def count_compat(s: str) -> dict[str, int]:
    out = {k: 0 for k in RANGES}
    for ch in s or "":
        o = ord(ch)
        for k, (lo, hi) in RANGES.items():
            if lo <= o <= hi:
                out[k] += 1
                break
    return out


def compat_chars(s: str) -> dict[str, int]:
    """各相容字元（原字）出現次數，給統計腳本產生折疊表候選用。"""
    out: dict[str, int] = {}
    for ch in s or "":
        o = ord(ch)
        if any(lo <= o <= hi for lo, hi in RANGES.values()):
            out[ch] = out.get(ch, 0) + 1
    return out


def norm_compat(s: str, fold: dict[str, str] | None = None) -> str:
    """只轉三個相容區段（康熙部首、部首補充、相容表意字）的字元，其餘（全形標點、空白、換行）一律不動。
    逐字 1→1（NFKC 後長度不是 1 的字保留原字），所以字元位移（例：refs 的 at）不變。法規端讀取時使用。"""
    if not s:
        return s or ""
    tb = fold if fold is not None else _FOLD
    out = []
    for ch in s:
        o = ord(ch)
        if any(lo <= o <= hi for lo, hi in RANGES.values()):
            r = tb.get(ch) or unicodedata.normalize("NFKC", ch)
            out.append(r if len(r) == 1 else ch)
        else:
            out.append(ch)
    return "".join(out)


def norm_compat_obj(o):
    """遞迴套用 norm_compat 到 dict／list 中的所有字串值（不改 key）。"""
    if isinstance(o, str):
        return norm_compat(o)
    if isinstance(o, dict):
        return {k: norm_compat_obj(v) for k, v in o.items()}
    if isinstance(o, list):
        return [norm_compat_obj(v) for v in o]
    return o
