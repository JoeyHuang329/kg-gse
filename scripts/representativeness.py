"""表 6 代表性（V-10；61 §7.5；62 §8）：test 與「重大職業災害公開網」107–115 年的災害類型分布，TVD 與 coverage gaps。只描述、不加權主結果。

- 母體：data/raw/os_docs/frame_pacs/*.json（kggse.pacs.load_frame；跨年度檔去重；空白類型另計）。只用災害類型與年度，不保存任何名稱。
- 樣本：data/processed/v1/<split>.jsonl 的 accident_code／accident_type（事故的描述性欄位，不是標籤、不是模型輸出）。
- 類型正規化：先用整數代碼對應標準名稱（職災統計的災害類型分類；與本資料中各代碼最常見的名稱一致），
  沒有代碼時以名稱前綴對應（例：「墜落」→「墜落、滾落」）；對不上的歸「未對應」並計數。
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

CODE = {1: "墜落、滾落", 2: "跌倒", 3: "衝撞", 4: "物體飛落", 5: "物體倒塌、崩塌", 6: "被撞", 7: "被夾、被捲", 8: "被刺、割、擦傷",
        9: "踩踏", 10: "溺斃", 11: "與高溫、低溫之接觸", 12: "與有害物等之接觸", 13: "感電", 14: "爆炸", 15: "物體破裂", 16: "火災",
        17: "不當動作", 18: "其他", 19: "不能歸類", 20: "公路交通事故", 21: "鐵路交通事故", 22: "船舶、航空器交通事故", 23: "其他交通事故"}
NAMES = sorted(set(CODE.values()), key=len, reverse=True)
UNMAPPED = "未對應"


def canon(name: str | None, code=None) -> str:
    if code not in (None, ""):
        try:
            return CODE.get(int(code), UNMAPPED)
        except (TypeError, ValueError):
            pass
    n = (name or "").strip().replace(" ", "").rstrip("(（")
    if not n:
        return UNMAPPED
    if n in CODE.values():
        return n
    for full in NAMES:                       # 前綴：「墜落」→「墜落、滾落」、「被夾」→「被夾、被捲」
        head = full.split("、")[0]
        if n.startswith(head) or head.startswith(n):
            return full
    return UNMAPPED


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
    frame = [c for c in load_frame(files) if c.year and 2018 <= c.year <= 2026]
    f_types = [canon(c.accident_type) for c in frame]
    cases = [json.loads(l) for l in (ROOT / "data" / "processed" / "v1" / f"{a.split}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    s_types = [canon(c.get("accident_type"), c.get("accident_code")) for c in cases]
    pf = distribution([t for t in f_types if t != UNMAPPED])
    ps = distribution([t for t in s_types if t != UNMAPPED])
    rows = [{"type": k, "test": ps.get(k, 0.0), "frame": pf.get(k, 0.0), "diff": ps.get(k, 0.0) - pf.get(k, 0.0)}
            for k in sorted(set(pf) | set(ps), key=lambda k: -pf.get(k, 0.0))]
    res = {"status": "ok", "split": a.split, "n_test": len(cases), "n_frame": len(frame),
           "frame_years": "107–115 年（2018–2026；115 年為部分年度）", "n_unmapped_test": s_types.count(UNMAPPED),
           "n_unmapped_frame": f_types.count(UNMAPPED), "tvd": tvd(pf, ps), "gap_min_share": a.gap_min_share,
           "gaps": coverage_gaps(pf, ps, a.gap_min_share), "rows": rows,
           "frame_files": [p.name for p in files], "frame_years_count": dict(Counter(c.year for c in frame))}
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("n_test", "n_frame", "tvd", "gaps", "n_unmapped_test", "n_unmapped_frame")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
