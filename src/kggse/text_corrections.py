"""來源 PDF 錯字／缺漏的校正（DECISIONS R4-14）。

校正表：configs/text_corrections.yaml（版本 ID 可用 fnmatch 萬用字元、條 key、原字串→校正字串、理由）。
原則：版本 JSON 與節點 `text` 永遠是 PDF 原文；校正版另存 `text_norm`（以及項／款／目、表格的校正版），並打 SOURCE_CORRECTED。
套用在 build_kg，可重建（刪除校正表重跑即回到原文）。校正表的項目沒有在該條找到原字串時不套用、不報錯（記入 unmatched）。
"""
from __future__ import annotations
import copy
import fnmatch
from pathlib import Path


def load_corrections(path: Path | str) -> list[dict]:
    import yaml
    path = Path(path)
    if not path.exists():
        return []
    d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out = []
    for c in d.get("corrections", []) or []:
        if all(k in c for k in ("version_id", "article", "from", "to")):
            out.append(c)
    return out


def _relevant(version_id: str, key: str, corrections: list[dict]) -> list[dict]:
    return [c for c in corrections if c["article"] == key and fnmatch.fnmatchcase(version_id, c["version_id"])]


def _walk_paras(paras: list[dict], fn) -> None:
    for p in paras:
        fn(p)
        _walk_paras(p.get("children", []), fn)


def apply_corrections(version_id: str, art: dict, corrections: list[dict]) -> dict:
    """回傳 {"text_norm","text_flat_norm","tables_norm","paragraph_norm":{id:text},"applied":[{from,to,reason,count}],
    "unmatched":[…]}。沒有任何校正命中時，text_norm 等於原文、applied 為空。"""
    rel = _relevant(version_id, art["key"], corrections)
    text = art.get("text", "")
    flat = art.get("text_flat", text)
    tables = copy.deepcopy(art.get("tables", []))
    para_norm: dict[str, str] = {}
    applied, unmatched = [], []
    for c in rel:
        a, b = c["from"], c["to"]
        n = text.count(a)           # 次數以 text（含表格框線字元）為準；text_flat、項、表格是同一處的另一份表示
        text = text.replace(a, b)
        flat = flat.replace(a, b)
        for t in tables:
            if a in t.get("markdown", ""):
                t["markdown"] = t["markdown"].replace(a, b)
            t["rows"] = [[x.replace(a, b) if isinstance(x, str) else x for x in row] for row in t.get("rows", [])]
            for cell in t.get("cells", []):
                if a in cell.get("text", ""):
                    cell["text"] = cell["text"].replace(a, b)

        def fix(p, a=a, b=b):
            pid = p.get("id", "")
            cur = para_norm.get(pid, p["text"])
            if a in cur:
                para_norm[pid] = cur.replace(a, b)
        _walk_paras(art.get("paragraphs", []), fix)
        (applied if n else unmatched).append({"from": a, "to": b, "reason": c.get("reason", ""), "count": n})
    return {"text_norm": text, "text_flat_norm": flat, "tables_norm": tables, "paragraph_norm": para_norm,
            "applied": applied, "unmatched": unmatched}
