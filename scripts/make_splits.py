"""去重、切分、X_main（P5；61 §1.6、62 §2–§3、63 §2；CC-3；data.yaml 的 dedup、split_rule、test_t3）。

用法：python scripts/make_splits.py [--config configs/data.yaml]（先跑 build_labels.py、verify_citations.py）
輸入：data/interim/cases/cases_labeled.jsonl
輸出：
  data/processed/v1/{train,val_tune,calib,test,test_t3_150,test_t3_60}.jsonl   每案只含 ID／中繼欄位、X_main、標籤（不含對策）
  data/processed/v1/splits_v1.json            每個切分的 case_id 清單（test_t3 為固定順序）＋界線與規則
  data/interim/cases/dup_groups.csv           每組成員、保留者、保留理由（含原文欄位 → 不進 git）
  data/interim/cases/dedup_review.csv         同區塊、Jaccard 在 review_band 的配對（使用者填「同一事故？」；不自動合併）
  data/interim/cases/splits_report.json       切分表、界線、比例、test 對 train 的 Jaccard 分布（只有數字）
規則：
  去重兩步（CC-3）：區塊鍵（event_date, accident_type, deaths）→ 區塊內「發生經過＋原因分析」字元 5-gram Jaccard > 0.8 合併（傳遞閉包）。
  另外（CC-13）：同 event_date＋正規化後案名相同＋Jaccard ≥ 0.5 → 直接合併；dedup.manual_same（使用者裁決）→ 合併。
  保留者：有明確條號（gold_specific 數多）> 欄位較完整 > 文字較長 > case_id（固定）。同一 dup_group 只保留一筆。
  切分單位：dup_group；review_band 的配對雖不合併，但視為同一切分單位（避免同一事故跨 val_tune／calib）。
  界線：依事故年份；test＝最新年份起、比例落在 test_frac 的界線（找不到 → 停止）；val＝其前、比例落在 val_frac
  （62 §2「約」：沒有年份落在區間內 → 取最接近的年份並標 VAL_FRAC_OUTSIDE_RANGE；
  該年份等於 split_rule.val_accepted 時不標旗標，改記 accepted（CC-14：val＝2017、20.02%））；val 依單位以 seed 對半分 val_tune／calib。
  test_t3_150：test 中依（period × 災害類型代碼）比例分層抽樣（最大餘數法）、seed；固定順序；前 60（test_t3_60）＝
  在 150 中各時期內再依類型比例分配（最大餘數法），其中
  （CC-15：代碼＝accident_code 整數；缺 → 名稱正規化後對應到最常見代碼；仍缺 →「其他」）
  ge2019 至少 min_ge2019_in_first（test 中 ge2019 不足時全取）。
"""
from __future__ import annotations
import argparse, collections, csv, hashlib, json, random, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

CASES = ROOT / "data" / "interim" / "cases"
OUT = ROOT / "data" / "processed" / "v1"
SPLITS = ("train", "val_tune", "calib", "test", "test_t3_150", "test_t3_60")
FIELDS_FOR_COMPLETENESS = ("title", "industry", "accident_type", "accident_code", "agent", "agent_code", "deaths",
                           "narrative", "cause", "measures_raw")
_NUM = r"[\d一二三四五六七八九十百千〇零兩]+"
CIT_BRACKET_RE = re.compile(rf"[（(][^（）()]*?第\s*{_NUM}\s*條[^（）()]*?[)）]")
ART_RE = re.compile(rf"第\s*{_NUM}\s*條(?:\s*之\s*{_NUM})?")


# ---------------------------------------------------------------- 文字
def norm_type(s: str | None) -> str:
    return re.sub(r"[\s。．.、，,（）()\d]", "", s or "")


def grams(text: str, n: int = 5) -> set[str]:
    t = re.sub(r"\s+", "", text or "")
    return {t[i:i + n] for i in range(max(0, len(t) - n + 1))}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


DEID_RE = re.compile(r"罹災者|民國|發生於|[○〇OＯ＊*□×Ｘ]")


def dedup_text(c: dict) -> str:
    """去重比對用的文字：發生經過＋原因分析，去掉去識別化寫法（「劉罹災者」vs「劉○○」）、「民國」、
    標點與列舉符號（「(一)」vs「一.」）——兩來源對同一事故只差在這些（3-3：osha-106-003-64 × taichung-106-003-01）。"""
    t = DEID_RE.sub("", (c.get("narrative") or "") + (c.get("cause") or ""))
    return re.sub(r"[^\u4e00-\u9fff0-9A-Za-z]", "", t)


def mask_citations(text: str, token: str) -> str:
    """移除括號引用（含「第N條」的括號）；殘留的「第N條（之M）」→ token（62 §3）。"""
    t = CIT_BRACKET_RE.sub("", text or "")
    return ART_RE.sub(token, t)


def x_main(c: dict, token: str) -> str:
    """案名＋行業／災害類型／媒介物（文字與代碼）＋發生經過＋原因分析（62 §3）。不含對策、照片說明、檔名。"""
    def code(v):
        return f"（代碼 {v}）" if v not in (None, "") else ""
    parts = [f"案名：{c.get('title') or ''}", f"行業：{c.get('industry') or ''}",
             f"災害類型：{c.get('accident_type') or ''}{code(c.get('accident_code'))}",
             f"媒介物：{c.get('agent') or ''}{code(c.get('agent_code'))}",
             f"發生經過：{c.get('narrative') or ''}", f"原因分析：{c.get('cause') or ''}"]
    return mask_citations("\n".join(parts), token)


# ---------------------------------------------------------------- 去重
class UF:
    def __init__(self, items):
        self.p = {i: i for i in items}

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def keep_key(c: dict) -> tuple:
    """保留者排序鍵（小者優先）：有明確條號 > 欄位較完整 > 文字較長 > case_id。"""
    n_gold = len(c["labels"]["gold_specific"])
    filled = sum(1 for f in FIELDS_FOR_COMPLETENESS if c.get(f) not in (None, "", []))
    return (-int(n_gold > 0), -n_gold, -filled, -len(dedup_text(c)), c["case_id"])


def norm_title(s: str | None) -> str:
    """CC-13 用的案名正規化：去掉空白、標點、去識別化符號與尾端「案例」。"""
    t = re.sub(r"[^\u4e00-\u9fff0-9A-Za-z]", "", DEID_RE.sub("", s or ""))
    return re.sub(r"(之)?案例$", "", t)


def dedup(cases: list[dict], thr: float, band: tuple[float, float], same_title_min: float | None = None,
          manual_same=(), manual_different=()):
    """回傳 (groups, uf_unit, review, merged_pairs)。merged_pairs＝(a, b, jaccard, rule)。
    合併規則（任一）：①同區塊且 Jaccard > thr（CC-3）；②同 event_date、正規化後案名相同、Jaccard ≥ same_title_min（CC-13）；
    ③manual_same（使用者裁決）。dedup_review 只列同區塊、Jaccard 在 band、且不符合以上規則也未經裁決的配對。"""
    by_id = {c["case_id"]: c for c in cases}
    pair_key = lambda a, b: tuple(sorted((a, b)))
    same = {pair_key(*p) for p in manual_same if p[0] in by_id and p[1] in by_id}
    diff = {pair_key(*p) for p in manual_different}
    blocks = collections.defaultdict(list)
    by_date = collections.defaultdict(list)
    for c in cases:
        blocks[(c["event_date"], norm_type(c.get("accident_type")), c.get("deaths"))].append(c)
        by_date[c["event_date"]].append(c)
    g = {c["case_id"]: grams(dedup_text(c)) for c in cases}
    uf_dup, uf_unit = UF(list(by_id)), UF(list(by_id))
    review, merged_pairs, seen = [], [], set()

    def merge(a, b, jac, rule):
        uf_dup.union(a, b)
        uf_unit.union(a, b)
        merged_pairs.append((a, b, round(jac, 4), rule))
        seen.add(pair_key(a, b))

    for a, b in sorted(same):
        merge(a, b, jaccard(g[a], g[b]), "manual_same")
    if same_title_min is not None:
        for mem in by_date.values():
            for i in range(len(mem)):
                for j in range(i + 1, len(mem)):
                    a, b = mem[i]["case_id"], mem[j]["case_id"]
                    if pair_key(a, b) in seen | diff:
                        continue
                    ta = norm_title(mem[i].get("title"))
                    if ta and ta == norm_title(mem[j].get("title")):
                        jac = jaccard(g[a], g[b])
                        if jac >= same_title_min:
                            merge(a, b, jac, "same_date_title")
    for key, mem in blocks.items():
        for i in range(len(mem)):
            for j in range(i + 1, len(mem)):
                a, b = mem[i], mem[j]
                k = pair_key(a["case_id"], b["case_id"])
                if k in seen:
                    continue
                jac = jaccard(g[a["case_id"]], g[b["case_id"]])
                if jac > thr and k not in diff:
                    merge(a["case_id"], b["case_id"], jac, "jaccard")
                elif band[0] <= jac <= band[1] and k not in diff:
                    uf_unit.union(a["case_id"], b["case_id"])
                    review.append((a, b, round(jac, 4)))
    # 經傳遞閉包已在同一組的 review 配對不必再列
    review = [(a, b, j) for a, b, j in review if uf_dup.find(a["case_id"]) != uf_dup.find(b["case_id"])]
    groups = collections.defaultdict(list)
    for c in cases:
        groups[uf_dup.find(c["case_id"])].append(c)
    return groups, uf_unit, review, merged_pairs


# ---------------------------------------------------------------- 切分
def choose_boundaries(units_by_year: dict[int, int], total: int, test_frac, val_frac, val_accepted: dict | None = None):
    """回傳 (test_start_year, val_start_year, 診斷表)。全部候選界線列入診斷；找不到 → None。"""
    years = sorted(units_by_year)
    diag, test_y, val_y = [], None, None
    for y in years:
        f = sum(units_by_year[x] for x in years if x >= y) / total
        diag.append({"test_from": y, "test_frac": round(f, 4)})
        if test_y is None and test_frac[0] <= f <= test_frac[1]:
            test_y = y
    if test_y is None:
        return None, None, diag
    best = None
    for y in reversed([x for x in years if x < test_y]):
        f = sum(units_by_year[x] for x in years if y <= x < test_y) / total
        diag.append({"val_from": y, "val_frac": round(f, 4)})
        if val_frac[0] <= f <= val_frac[1]:
            val_y = y
            break
        dist = val_frac[0] - f if f < val_frac[0] else f - val_frac[1]
        if best is None or dist < best[0]:
            best = (dist, y)
    if val_y is None and best is not None:
        # 62 §2 寫「約 15–20%」：沒有年份落在區間內 → 取最接近區間的年份界線，並在報告標 VAL_FRAC_OUTSIDE_RANGE
        val_y = best[1]
        if val_accepted and int(val_accepted.get("val_from_year", -1)) == val_y:
            diag.append({"val_from": val_y, "accepted": val_accepted.get("ref", "accepted"), "distance": round(best[0], 4)})
        else:
            diag.append({"val_from": val_y, "flag": "VAL_FRAC_OUTSIDE_RANGE", "distance": round(best[0], 4)})
    return test_y, val_y, diag


def allocate(counts: dict, n: int) -> dict:
    """比例分配（最大餘數法）。"""
    tot = sum(counts.values())
    if tot <= n:
        return dict(counts)
    raw = {k: n * v / tot for k, v in counts.items()}
    out = {k: min(counts[k], int(raw[k])) for k in counts}
    rest = sorted(counts, key=lambda k: (-(raw[k] - int(raw[k])), str(k)))
    i = 0
    while sum(out.values()) < n:
        k = rest[i % len(rest)]
        if out[k] < counts[k]:
            out[k] += 1
        i += 1
    return out


def round_robin(by_stratum: dict, rnd: random.Random) -> list:
    """各層內隨機排序，再依層輪流取（任何前綴都大致分層）；層的順序以 seed 打亂。"""
    order = sorted(by_stratum, key=str)
    rnd.shuffle(order)
    queues = {k: list(v) for k, v in by_stratum.items()}
    out = []
    while any(queues.values()):
        for k in order:
            if queues[k]:
                out.append(queues[k].pop(0))
    return out


def type_code_map(cases: list[dict]) -> dict[str, int]:
    """正規化名稱 → 最常見的整數代碼（只用有代碼的案件；CC-15 補缺代碼用）。"""
    cnt = collections.defaultdict(collections.Counter)
    for c in cases:
        if c.get("accident_code") not in (None, ""):
            cnt[norm_type(c.get("accident_type"))][int(c["accident_code"])] += 1
    return {k: v.most_common(1)[0][0] for k, v in cnt.items() if k}


def type_stratum(c: dict, name2code: dict[str, int]) -> str:
    """CC-15：分層用的災害類型＝整數代碼（「(1)」「(01)」同類）；缺代碼 → 名稱的正規化對應；仍缺 → 「其他」。"""
    if c.get("accident_code") not in (None, ""):
        return str(int(c["accident_code"]))
    code = name2code.get(norm_type(c.get("accident_type")))
    return str(code) if code is not None else "其他"


def sample_t3(test: list[dict], n: int, first_n: int, min_ge: int, seed: int, name2code: dict[str, int] | None = None):
    rnd = random.Random(seed)
    strata = collections.defaultdict(list)
    for c in sorted(test, key=lambda c: c["case_id"]):
        strata[(c["period"], type_stratum(c, name2code or {}))].append(c)
    for k in strata:
        rnd.shuffle(strata[k])
    alloc = allocate({k: len(v) for k, v in strata.items()}, n)
    picked = {k: strata[k][:alloc[k]] for k in strata if alloc[k]}
    by_period = collections.defaultdict(dict)
    for (per, t), v in picked.items():
        by_period[per][t] = v
    n_ge_test = sum(1 for c in test if c["period"] == "ge2019")
    n_ge = sum(len(v) for v in by_period.get("ge2019", {}).values())
    n_le = sum(len(v) for v in by_period.get("le2018", {}).values())
    need_ge = min(first_n, min_ge if n_ge_test >= min_ge else n_ge_test, n_ge)
    prop_ge = round(first_n * n_ge / max(1, n_ge + n_le))
    k_ge = min(n_ge, max(need_ge, prop_ge))
    # 前 first_n：各時期內依災害類型「比例」分配（最大餘數法；3-4 修正：原本輪流取，前 60 變成各類型平均、與 test 分布不符）
    first, rest = [], []
    for per, k in (("ge2019", k_ge), ("le2018", first_n - k_ge)):
        d = by_period.get(per, {})
        a = allocate({t: len(v) for t, v in d.items()}, k) if d else {}
        for t, v in d.items():
            first += v[:a.get(t, 0)]
            rest += v[a.get(t, 0):]
    first.sort(key=lambda c: c["case_id"])
    rnd.shuffle(first)
    rest.sort(key=lambda c: c["case_id"])
    rnd.shuffle(rest)
    return first + rest, {"alloc": {f"{p}|{t}": a for (p, t), a in sorted(alloc.items()) if a},
                          "ge2019_in_test": n_ge_test, "ge2019_in_first": sum(1 for c in first if c["period"] == "ge2019")}


# ---------------------------------------------------------------- 主程式
def record(c: dict, token: str, split: str, group: str) -> dict:
    lab = c["labels"]
    return {"case_id": c["case_id"], "split": split, "dup_group": group, "source": c["source"], "period": c["period"],
            "event_date": c["event_date"], "accident_type": c.get("accident_type"), "accident_code": c.get("accident_code"),
            "agent_code": c.get("agent_code"), "X_main": x_main(c, token),
            "gold_specific": lab["gold_specific"], "gold_specific_fine": lab["gold_specific_fine"],
            "gold_basis": lab["gold_basis"], "gold_specific_consistent": lab["gold_specific_consistent"],
            "parent_direct": lab.get("parent_direct", []), "concepts": lab["concepts"],
            "other_roles": lab.get("other_roles", {})}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/data.yaml")
    args = ap.parse_args()
    import yaml
    cfg = yaml.safe_load((ROOT / args.config).read_text(encoding="utf-8"))
    dd, sr = cfg["dedup"], cfg["split_rule"]
    t3 = sr["test_t3"]
    seed, token = int(sr["seed"]), cfg.get("mask_token", "〔條號〕")
    cases = [json.loads(l) for l in (CASES / "cases_labeled.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

    groups, uf_unit, review, merged_pairs = dedup(
        cases, float(dd["jaccard_5gram"]), tuple(dd["review_band"]), dd.get("same_title_min_jaccard"),
        [tuple(p) for p in dd.get("manual_same") or []], [tuple(p) for p in dd.get("manual_different") or []])
    rule_of = collections.defaultdict(set)
    for a, b, _, r in merged_pairs:
        rule_of[a].add(r)
        rule_of[b].add(r)
    gid_of, keep, dropped, group_rows = {}, [], [], []
    for i, (root, mem) in enumerate(sorted(groups.items(), key=lambda kv: (kv[1][0]["event_date"], kv[0]))):
        gid = f"dg{i + 1:04d}"
        mem = sorted(mem, key=keep_key)
        for c in mem:
            gid_of[c["case_id"]] = gid
        keep.append(mem[0])
        dropped += mem[1:]
        if len(mem) > 1:
            reason = ("有明確條號" if keep_key(mem[0])[0] < keep_key(mem[1])[0] else
                      "條號較多" if keep_key(mem[0])[1] < keep_key(mem[1])[1] else
                      "欄位較完整" if keep_key(mem[0])[2] < keep_key(mem[1])[2] else
                      "文字較長" if keep_key(mem[0])[3] < keep_key(mem[1])[3] else "case_id 順序")
            group_rows.append({"dup_group": gid, "kept": mem[0]["case_id"], "kept_source": mem[0]["source"],
                               "dropped": ";".join(c["case_id"] for c in mem[1:]),
                               "dropped_sources": ";".join(c["source"] for c in mem[1:]),
                               "cross_source": len({c["source"] for c in mem}) > 1, "reason": reason,
                               "merge_rules": ";".join(sorted(set().union(*(rule_of[c["case_id"]] for c in mem)))),
                               "event_date": mem[0]["event_date"], "title_kept": mem[0].get("title"),
                               "n_gold_kept": len(mem[0]["labels"]["gold_specific"]),
                               "n_gold_dropped": ";".join(str(len(c["labels"]["gold_specific"])) for c in mem[1:])})

    # 切分單位＝uf_unit 的根（dup_group ∪ review 配對）；只收 included 的保留者
    pool = [c for c in keep if c["included"]]
    unit_of = {c["case_id"]: uf_unit.find(c["case_id"]) for c in pool}
    unit_year = {}
    for c in pool:
        y = int(c["event_date"][:4])
        unit_year[unit_of[c["case_id"]]] = max(unit_year.get(unit_of[c["case_id"]], 0), y)
    n_by_year = collections.Counter(unit_year[unit_of[c["case_id"]]] for c in pool)
    test_y, val_y, diag = choose_boundaries(n_by_year, len(pool), sr["test_frac"], sr["val_frac"],
                                        sr.get("val_accepted"))
    if test_y is None or val_y is None:
        print(json.dumps({"error": "找不到符合比例的年份界線", "by_year": dict(sorted(n_by_year.items())), "diag": diag},
                         ensure_ascii=False, indent=1))
        return 2
    split_of = {}
    val_units = sorted({unit_of[c["case_id"]] for c in pool if val_y <= unit_year[unit_of[c["case_id"]]] < test_y})
    rnd = random.Random(seed)
    rnd.shuffle(val_units)
    tune_units = set(val_units[: (len(val_units) + 1) // 2])
    for c in pool:
        y = unit_year[unit_of[c["case_id"]]]
        split_of[c["case_id"]] = ("test" if y >= test_y else
                                  ("val_tune" if unit_of[c["case_id"]] in tune_units else "calib") if y >= val_y else "train")
    test = [c for c in pool if split_of[c["case_id"]] == "test"]
    name2code = type_code_map(cases)
    t3_order, t3_info = sample_t3(test, int(t3["n"]), int(t3["first_n"]), int(t3["min_ge2019_in_first"]), seed, name2code)
    t3_info["strata_first60"] = dict(sorted(collections.Counter(
        f"{c['period']}|{type_stratum(c, name2code)}" for c in t3_order[: int(t3["first_n"])]).items()))
    t3_info["stratum_source"] = dict(collections.Counter(
        "code" if c.get("accident_code") not in (None, "") else ("name_map" if norm_type(c.get("accident_type")) in name2code else "其他")
        for c in test))
    ids = {s: sorted(c["case_id"] for c in pool if split_of[c["case_id"]] == s) for s in ("train", "val_tune", "calib", "test")}
    ids["test_t3_150"] = [c["case_id"] for c in t3_order]
    ids["test_t3_60"] = ids["test_t3_150"][: int(t3["first_n"])]

    # 輸出
    OUT.mkdir(parents=True, exist_ok=True)
    by_id = {c["case_id"]: c for c in pool}
    for s in SPLITS:
        with (OUT / f"{s}.jsonl").open("w", encoding="utf-8") as f:
            for cid in ids[s]:
                f.write(json.dumps(record(by_id[cid], token, s if not s.startswith("test_t3") else "test",
                                          gid_of[cid]), ensure_ascii=False) + "\n")
    rule = {"test_from_year": test_y, "val_from_year": val_y, "seed": seed, "test_frac": sr["test_frac"],
            "val_frac": sr["val_frac"], "unit": "dup_group ∪ dedup_review 配對", "t3": t3_info}
    (OUT / "splits_v1.json").write_text(json.dumps({"rule": rule, "splits": ids}, ensure_ascii=False, indent=1), encoding="utf-8")

    with (CASES / "dup_groups.csv").open("w", encoding="utf-8-sig", newline="") as f:
        cols = ["dup_group", "kept", "kept_source", "dropped", "dropped_sources", "cross_source", "reason", "merge_rules", "event_date",
                "n_gold_kept", "n_gold_dropped", "title_kept"]
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(group_rows)
    with (CASES / "dedup_review.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["case_id_a", "source_a", "case_id_b", "source_b", "event_date", "title_a", "title_b",
                    "first80_a", "first80_b", "jaccard", "同一事故？", "note"])
        for a, b, jac in sorted(review, key=lambda x: -x[2]):
            w.writerow([a["case_id"], a["source"], b["case_id"], b["source"], a["event_date"], a.get("title"), b.get("title"),
                        (a.get("narrative") or "")[:80], (b.get("narrative") or "")[:80], jac, "", ""])

    # test 對 train 的最大 5-gram Jaccard
    gx = {c["case_id"]: grams(x_main(c, token)) for c in pool}
    mx = [max((jaccard(gx[t], gx[r]) for r in ids["train"]), default=0.0) for t in ids["test"]]
    table = collections.Counter((split_of[c["case_id"]], c["source"], c["period"]) for c in pool)
    rep = {"n_cases_labeled": len(cases), "n_dup_groups_merged": len(group_rows),
           "n_cross_source_groups": sum(1 for r in group_rows if r["cross_source"]),
           "n_dropped_duplicates": len(dropped), "n_review_pairs": len(review),
           "merged_pairs_by_rule": dict(collections.Counter(r for *_, r in merged_pairs)),
           "n_pool_included": len(pool), "excluded_not_included": sum(1 for c in keep if not c["included"]),
           "by_year_units": dict(sorted(n_by_year.items())), "boundaries": rule, "boundary_diag": diag,
           "split_table": {f"{s}|{src}|{p}": n for (s, src, p), n in sorted(table.items())},
           "split_sizes": {s: len(v) for s, v in ids.items()},
           "test_frac": round(len(ids["test"]) / len(pool), 4),
           "val_frac": round((len(ids["val_tune"]) + len(ids["calib"])) / len(pool), 4),
           "test_vs_train_max_jaccard": {"max": round(max(mx), 4) if mx else None,
                                         "p50": round(sorted(mx)[len(mx) // 2], 4) if mx else None,
                                         "p95": round(sorted(mx)[int(len(mx) * 0.95)], 4) if mx else None,
                                         "n_ge_0.5": sum(1 for x in mx if x >= 0.5), "n_ge_0.8": sum(1 for x in mx if x >= 0.8)},
           "sha256": {s: hashlib.sha256((OUT / f"{s}.jsonl").read_bytes()).hexdigest() for s in SPLITS}}
    (CASES / "splits_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k not in ("sha256", "boundary_diag")}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
