"""法規別名表（data/interim/laws/aliases.json）。

來源（依序；同一別名多個來源 → 合併 sources、旗標取聯集）：
  registry      正規名（manifest／registry／版本 JSON 的 law）
  header        PDF 表頭名稱（`law_name_at_version`），與正規名不同時 → 旗標由 old_names 決定（OLD_NAME）
  filename      檔名中的名稱（`law_name_in_filename`），被截斷或與正規名不同 → TRUNCATED_FILENAME
  law_classes   configs/law_classes.yaml 的 aliases（檔名截斷 → 正規名；TRUNCATED_FILENAME）與 old_names（DECISIONS R4-8；OLD_NAME）
  builtin       citations.py 內建表（簡稱 ABBREV、2014 年改名前的舊名 OLD_NAME＋RENUMBER_CHECK、缺字 TYPO_MISSING_FA、本法 ANAPHORA）
旗標：ABBREV／OLD_NAME／TYPO_ALIAS（law_classes.typo_aliases，CC-8）／TRUNCATED_FILENAME／RENUMBER_CHECK／TYPO_*／ANAPHORA。
輸出格式：{"generated_from": …, "entries": {別名: {"canonical": 正規名, "flags": […], "sources": […]}}}
citations.py 啟動時優先載入這個檔；檔不存在就用內建表（測試 fixture）。最長匹配由 citations._REF_RE 保證。
"""
from __future__ import annotations
import json
from pathlib import Path


def build_aliases(versions: list[dict], law_classes: dict, builtin: dict[str, tuple[str, list[str]]]) -> dict:
    """versions：版本 JSON（至少 law、law_name_at_version、law_name_in_filename）。"""
    ent: dict[str, dict] = {}

    def add(alias: str, canonical: str, flags: list[str], source: str) -> None:
        if not alias:
            return
        e = ent.setdefault(alias, {"canonical": canonical, "flags": [], "sources": []})
        if e["canonical"] != canonical and not canonical.startswith("<"):
            e.setdefault("conflicts", []).append({"canonical": canonical, "source": source})
            return
        e["flags"] = sorted(set(e["flags"]) | set(flags))
        if source not in e["sources"]:
            e["sources"].append(source)

    old_names = (law_classes or {}).get("old_names", {}) or {}
    cls_aliases = (law_classes or {}).get("aliases", {}) or {}
    for d in versions:
        canon = d["law"]
        add(canon, canon, [], "registry")
        hdr = d.get("law_name_at_version")
        if hdr and hdr != canon:
            add(hdr, canon, ["OLD_NAME"] if hdr in old_names else ["NAME_AT_VERSION"], "header")
        fn = d.get("law_name_in_filename")
        if fn and fn != canon:
            add(fn, canon, ["TRUNCATED_FILENAME"] if canon.startswith(fn) else ["FILENAME_NAME"], "filename")
    for a, c in cls_aliases.items():
        add(a, c, ["TRUNCATED_FILENAME"], "law_classes")
    for a, c in old_names.items():
        add(a, c, ["OLD_NAME"], "law_classes")
    for a, c in ((law_classes or {}).get("typo_aliases", {}) or {}).items():   # CC-8：報告中的法規名錯字
        add(a, c, ["TYPO_ALIAS"], "law_classes")
    corpus = {d["law"] for d in versions}
    for a, (c, fl) in builtin.items():
        add(a, c, list(fl), "builtin")
        if c in corpus or c.startswith("<"):
            continue
        ent[a].setdefault("notes", []).append("canonical 不在法規語料（例：不在範圍的勞動基準法）")
    return {"generated_from": "registry+headers+filenames+law_classes+builtin", "n": len(ent),
            "entries": dict(sorted(ent.items()))}


def write_aliases(path: Path, table: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(table, ensure_ascii=False, indent=1), encoding="utf-8")


def load_aliases_file(path: Path) -> dict[str, tuple[str, list[str]]] | None:
    """aliases.json → citations.ALIASES 格式；檔不存在或壞掉回傳 None（呼叫端用內建表）。"""
    path = Path(path)
    if not path.exists():
        return None
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return {a: (e["canonical"], list(e.get("flags", []))) for a, e in d["entries"].items()}
    except Exception:  # noqa: BLE001
        return None
