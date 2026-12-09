"""表 6 代表性（V-10；61 §7.5；62 §8）：test 與「重大職業災害公開網」107–115 年的災害類型分布，TVD 與 coverage gaps。只描述、不加權主結果。

- 母體：data/raw/os_docs/frame_pacs/*.json（kggse.pacs.load_frame；跨年度檔去重；空白類型另計）。只用災害類型與年度，不保存任何名稱。
- 樣本：data/processed/v1/<split>.jsonl 的 accident_code／accident_type（事故的描述性欄位，不是標籤、不是模型輸出）。
- 類型正規化（使用者 6-3 裁決）：分類對應**從資料本身建立**——cases_v1 全部案件的（代碼, 名稱）配對中，
  每個代碼取出現次數最多的名稱（同票取與標準表一致者，否則取字典序最小，並記為 tie）。
  有有效代碼（出現在資料對應中）→ 該代碼的名稱；沒有代碼（含公開網）→ 名稱完全相同、或資料中該名稱變體最常配的代碼、
  再不行以名稱前綴對應；對不上的歸「未對應」並計數。
  職災統計的標準分類表（STANDARD）只作為對照：與資料對應不一致的代碼列在 mapping_vs_standard。
輸出：results/representativeness.json（只有比例與計數；make_tables 的表 6 讀它）。

用法：python scripts/representativeness.py [--split test] [--out results/representativeness.json]
"""
from __future__ import annotations
import argparse, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.pacs import load_frame  # noqa: E402
from kggse.weighting import coverage_gaps, distribution, tvd  # noqa: E402

STANDARD = {1: "墜落、滾落", 2: "跌倒", 3: "衝撞", 4: "物體飛落", 5: "物體倒塌、崩塌", 6: "被撞", 7: "被夾、被捲", 8: "被刺、割、擦傷",
            9: "踩踏", 10: "溺斃", 11: "與高溫、低溫之接觸", 12: "與有害物等之接觸", 13: "感電", 14: "爆炸", 15: "物體破裂", 16: "火災",
            17: "不當動作", 18: "其他", 19: "不能歸類", 20: "公路交通事故", 21: "鐵路交通事故", 22: "船舶、航空器交通事故", 23: "其他交通事故"}
UNMAPPED = "未對應"


def norm_name(name) -> str:
    """名稱正規化：NFKC、去空白、去括號註記（「溺斃(嗆水溺斃)」→「溺斃」）、半形逗號→頓號。"""
    import re, unicodedata
    n = unicodedata.normalize("NFKC", str(name or "")).replace(" ", "").replace(",", "、")
    n = re.sub(r"\(.*?\)", "", n)
    return n.rstrip("(").strip()


def _code(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def build_mapping(cases: list[dict]) -> dict:
    """從資料的（代碼, 名稱）配對建立對應。回傳 {code_name, variant_code, ties, n_pairs}。"""
    pairs = Counter((_code(c.get("accident_code")), norm_name(c.get("accident_type"))) for c in cases)
    pairs = {k: v for k, v in pairs.items() if k[0] is not None and k[1]}
    by_code: dict[int, Counter] = {}
    for (k, n), v in pairs.items():
        by_code.setdefault(k, Counter())[n] += v
    code_name, ties = {}, {}
    for k, cnt in sorted(by_code.items()):
        top = max(cnt.values())
        best = sorted(n for n, v in cnt.items() if v == top)
        if len(best) > 1:
            ties[k] = best
            best = [n for n in best if n == STANDARD.get(k)] or best
        code_name[k] = best[0]
    # 代碼必須在災害類型代碼的範圍（1–23）；範圍外（如誤填的媒介物代碼 418）視為無效代碼，改用名稱對應
    valid = {k for k in code_name if 1 <= k <= 23}
    code_name = {k: n for k, n in code_name.items() if k in valid}
    variant: dict[str, Counter] = {}
    for (k, n), v in pairs.items():
        if k in code_name:
            variant.setdefault(n, Counter())[k] += v
    variant_code = {n: sorted(cnt.items(), key=lambda x: (-x[1], x[0]))[0][0] for n, cnt in variant.items()}
    return {"code_name": code_name, "variant_code": variant_code, "ties": ties,
            "invalid_codes": sorted(set(by_code) - valid), "n_pairs": sum(pairs.values())}


def canon(name, code=None, mapping: dict | None = None) -> str:
    m = mapping or MAPPING
    cn = m["code_name"]
    k = _code(code)
    if k in cn:
        return cn[k]
    n = norm_name(name)
    if not n:
        return UNMAPPED
    if n in cn.values():
        return n
    if n in m["variant_code"]:
        return cn[m["variant_code"][n]]
    for full in sorted(set(cn.values()), key=len, reverse=True):   # 前綴：「墜落」→「墜落、滾落」
        head = full.split("、")[0]
        if n.startswith(head) or head.startswith(n):
            return full
    return UNMAPPED


def mapping_vs_standard(mapping: dict) -> list[dict]:
    cn = mapping["code_name"]
    return [{"code": k, "data": cn.get(k), "standard": STANDARD.get(k)}
            for k in sorted(set(cn) | set(STANDARD)) if cn.get(k) != STANDARD.get(k)]


MAPPING: dict = {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test")
    ap.add_argument("--frame-glob", default="data/raw/os_docs/frame_pacs/*.json")
    ap.add_argument("--gap-min-share", type=float, default=0.01)
    ap.add_argument("--out", default=str(ROOT / "results" / "representativeness.json"))
    a = ap.parse_args()
    files = sorted(ROOT.glob(a.frame_glob))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not files:
        out.write_text(json.dumps({"status": f"找不到公開網資料（{a.frame_glob}）"}, ensure_ascii=False), encoding="utf-8")
        print("找不到公開網資料")
        return 0
    v1 = ROOT / "data" / "processed" / "v1"
    load = lambda p: [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    MAPPING.update(build_mapping(load(v1 / "cases_v1.jsonl")))
    frame = [c for c in load_frame(files) if c.year and 2018 <= c.year <= 2026]
    f_types = [canon(c.accident_type) for c in frame]
    cases = load(v1 / f"{a.split}.jsonl")
    s_types = [canon(c.get("accident_type"), c.get("accident_code")) for c in cases]
    pf = distribution([t for t in f_types if t != UNMAPPED])
    ps = distribution([t for t in s_types if t != UNMAPPED])
    rows = [{"type": k, "test": ps.get(k, 0.0), "frame": pf.get(k, 0.0), "diff": ps.get(k, 0.0) - pf.get(k, 0.0)}
            for k in sorted(set(pf) | set(ps), key=lambda k: -pf.get(k, 0.0))]
    res = {"status": "ok", "split": a.split, "n_test": len(cases), "n_frame": len(frame),
           "frame_years": "107–115 年（2018–2026；115 年為部分年度）", "n_unmapped_test": s_types.count(UNMAPPED),
           "n_unmapped_frame": f_types.count(UNMAPPED), "tvd": tvd(pf, ps), "gap_min_share": a.gap_min_share,
           "gaps": coverage_gaps(pf, ps, a.gap_min_share), "rows": rows,
           "classification": {"source": "資料本身（cases_v1 的代碼＋名稱配對，每代碼取最常見名稱）；標準分類表只作對照",
                              "code_name": {str(k): v for k, v in MAPPING["code_name"].items()},
                              "ties": {str(k): v for k, v in MAPPING["ties"].items()},
                              "invalid_codes": MAPPING["invalid_codes"], "n_pairs": MAPPING["n_pairs"],
                              "mapping_vs_standard": mapping_vs_standard(MAPPING),
                              "unmapped_frame_names": dict(Counter(norm_name(c.accident_type) for c, t in zip(frame, f_types)
                                                                   if t == UNMAPPED).most_common(20))},
           "frame_files": [p.name for p in files], "frame_years_count": dict(Counter(c.year for c in frame))}
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("n_test", "n_frame", "tvd", "gaps", "n_unmapped_test", "n_unmapped_frame")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
