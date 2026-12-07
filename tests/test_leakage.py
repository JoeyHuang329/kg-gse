"""洩漏與個資測試（docs/context/03 §7、61 §1.6）。沒有對應的資料檔時 skip。
3-1c：人名遮蔽。3-3：切分與 dup_group 互斥、test_t3 子集、X_main 無條號、5-gram Jaccard、period、身分證、統計只用 train。
3-4 凍結：SHA256SUMS 與檔案一致、cases_<v>＝四個切分的聯集、凍結的圖譜不含只能用 train 統計建的邊。"""
import csv, json
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "data" / "interim" / "cases"
PROCESSED = ROOT / "data" / "processed"
YES = {"y", "yes", "是", "1", "v", "✓", "ok"}


def _name_rows():
    f = CASES / "name_scan.csv"
    if not f.exists():
        pytest.skip("沒有 name_scan.csv（先跑 scripts/parse_cases.py）")
    with f.open(encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _yes_names() -> set[str]:
    """使用者確認為姓名者：name_decisions.csv 的 y（3-1d 起 name_scan 只列未處理項目）＋name_scan 的 confirmed?=y。"""
    out = set()
    f = CASES / "name_decisions.csv"
    if f.exists():
        with f.open(encoding="utf-8-sig") as fh:
            out |= {r["name"] for r in csv.DictReader(fh) if (r.get("decision") or "").strip().lower() in YES}
    f = CASES / "name_scan.csv"
    if f.exists():
        with f.open(encoding="utf-8-sig") as fh:
            out |= {r["name"] for r in csv.DictReader(fh) if (r.get("confirmed?") or "").strip().lower() in YES}
    return out


def _texts(paths):
    for p in paths:
        if p.is_file() and p.suffix in (".jsonl", ".json", ".csv", ".md", ".txt"):
            yield p, p.read_text(encoding="utf-8", errors="ignore")


def test_masked_names_absent_from_cases_raw():
    """parse_cases 遮蔽過的姓名（action=MASKED）不得留在 cases_raw.jsonl 的任何欄位。"""
    names = {r["name"] for r in _name_rows() if r["action"] == "MASKED"} | _yes_names()
    f = CASES / "cases_raw.jsonl"
    if not names or not f.exists():
        pytest.skip("沒有被遮蔽的姓名或 cases_raw.jsonl")
    text = f.read_text(encoding="utf-8")
    left = sorted(n for n in names if n in text)
    assert not left, f"cases_raw 中仍有已遮蔽的姓名：{left[:10]}"


def test_confirmed_names_absent_from_processed():
    """name_scan.csv 中使用者確認為姓名（confirmed? = y／是）者，不得出現在 data/processed/ 的任何檔案。"""
    names = sorted(_yes_names())
    files = list(PROCESSED.rglob("*")) if PROCESSED.exists() else []
    if not names or not files:
        pytest.skip("沒有已確認的姓名或尚無 data/processed/")
    hits = [(p.relative_to(ROOT).as_posix(), n) for p, t in _texts(files) for n in names if n in t]
    assert not hits, f"processed 中含已確認的姓名：{hits[:10]}"


# ---------------------------------------------------------------- 3-3：切分與洩漏（63 §5、§6；61 §1.6）
import re
V1 = PROCESSED / "v1"
SPLIT_FILES = ("train", "val_tune", "calib", "test", "test_t3_150", "test_t3_60")


def _split(name):
    f = V1 / f"{name}.jsonl"
    if not f.exists():
        pytest.skip("沒有 data/processed/v1（先跑 scripts/make_splits.py）")
    return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]


def _all():
    return {s: _split(s) for s in SPLIT_FILES}


def test_splits_and_dup_groups_disjoint():
    d = _all()
    base = ("train", "val_tune", "calib", "test")
    ids = {s: {r["case_id"] for r in d[s]} for s in base}
    grp = {s: {r["dup_group"] for r in d[s]} for s in base}
    for i, a in enumerate(base):
        for b in base[i + 1:]:
            assert not ids[a] & ids[b], (a, b)
            assert not grp[a] & grp[b], (a, b)
    for s in base:                                          # 同一 dup_group 只保留一筆
        assert len(grp[s]) == len(d[s]), s


def test_t3_subsets_and_order():
    d = _all()
    test = {r["case_id"] for r in d["test"]}
    t150 = [r["case_id"] for r in d["test_t3_150"]]
    t60 = [r["case_id"] for r in d["test_t3_60"]]
    assert set(t150) <= test and len(set(t150)) == len(t150)
    assert t60 == t150[:len(t60)]                           # 前 60 是 150 的固定前綴
    import yaml
    t3 = yaml.safe_load((ROOT / "configs" / "data.yaml").read_text(encoding="utf-8"))["split_rule"]["test_t3"]
    n_ge = sum(1 for r in d["test"] if r["period"] == "ge2019")
    need = t3["min_ge2019_in_first"] if n_ge >= t3["min_ge2019_in_first"] else n_ge
    assert sum(1 for r in d["test_t3_60"] if r["period"] == "ge2019") >= min(need, len(t60))


def test_splits_json_matches_files():
    f = V1 / "splits_v1.json"
    if not f.exists():
        pytest.skip("沒有 splits_v1.json")
    sp = json.loads(f.read_text(encoding="utf-8"))["splits"]
    for s in SPLIT_FILES:
        assert sp[s] == [r["case_id"] for r in _split(s)], s


def test_x_main_has_no_article_numbers_or_countermeasures():
    for s in SPLIT_FILES:
        for r in _split(s):
            assert not re.search(r"第\s*\d+\s*條", r["X_main"]), (s, r["case_id"])
            assert "對策" not in r["X_main"].split("原因分析：")[0], (s, r["case_id"])
            assert set(r) >= {"X_main", "gold_specific", "event_date", "period", "dup_group"}


def _grams(t, n=5):
    t = re.sub(r"\s+", "", t)
    return {t[i:i + n] for i in range(max(0, len(t) - n + 1))}


def test_test_vs_train_max_jaccard_below_threshold():
    tr = [_grams(r["X_main"]) for r in _split("train")]
    worst = 0.0
    for r in _split("test"):
        g = _grams(r["X_main"])
        for h in tr:
            j = len(g & h) / len(g | h) if g and h else 0.0
            worst = max(worst, j)
    assert worst < 0.8, worst


def test_period_matches_event_date():
    for s in SPLIT_FILES:
        for r in _split(s):
            assert r["period"] == ("le2018" if r["event_date"] < "2019-01-01" else "ge2019"), r["case_id"]


def test_no_national_id_in_processed():
    files = list(V1.rglob("*")) if V1.exists() else []
    if not files:
        pytest.skip("沒有 data/processed/v1")
    hits = [p.name for p, t in _texts(files) if re.search(r"(?<![A-Za-z0-9])[A-Z][12]\d{8}(?!\d)", t)]
    assert not hits, hits


def test_cooccurrence_stats_fit_on_train_only():
    """共現等統計檔（data/interim/stats/**/*.json）須在 meta 寫 fit_split，且只能是 train（M4 起產生；沒有就 skip）。"""
    files = list((ROOT / "data" / "interim" / "stats").rglob("*.json"))
    if not files:
        pytest.skip("尚無統計檔（M4）")
    for f in files:
        meta = json.loads(f.read_text(encoding="utf-8")).get("meta", {})
        assert meta.get("fit_split") == "train", f.name


# ---------------------------------------------------------------- 3-4 凍結（scripts/freeze_data.py）
def _frozen():
    vs = sorted(p.parent for p in PROCESSED.glob("v*/SHA256SUMS"))
    if not vs:
        pytest.skip("尚未凍結（沒有 data/processed/v*/SHA256SUMS）")
    return vs


def test_frozen_hashes_match():
    import hashlib
    for v in _frozen():
        lines = [l.split(None, 1) for l in (v / "SHA256SUMS").read_text(encoding="utf-8").splitlines() if l.strip()]
        listed = {name.strip() for _, name in lines}
        assert listed == {p.name for p in v.iterdir() if p.is_file() and p.name != "SHA256SUMS"}, "SHA256SUMS 沒涵蓋全部檔案"
        for h, name in lines:
            assert hashlib.sha256((v / name.strip()).read_bytes()).hexdigest() == h, f"{v.name}/{name} 雜湊不符"


def test_frozen_cases_equal_union_of_splits():
    for v in _frozen():
        sp = json.loads((v / f"splits_{v.name}.json").read_text(encoding="utf-8"))["splits"]
        ids = [json.loads(l)["case_id"] for l in (v / f"cases_{v.name}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        assert len(ids) == len(set(ids))
        assert set(ids) == set().union(*(set(sp[s]) for s in ("train", "val_tune", "calib", "test")))


def test_frozen_graph_has_no_train_statistics_edges():
    bad = {"BASIS_CATEGORY", "CO_CITED", "BASIS_OF"}        # 只能用 train 統計建（kg_builder 註）；不得進凍結圖譜
    for v in _frozen():
        with (v / "legal_edges.jsonl").open(encoding="utf-8") as f:
            assert not any(json.loads(l)["rel"] in bad for l in f)
