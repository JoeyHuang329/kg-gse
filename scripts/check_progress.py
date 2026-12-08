"""研究進度檢查：看 repo 的實際檔案狀態，判斷 R1–R10 各階段做到哪裡、卡在哪裡、下一步是什麼。

用法（在 repo 根目錄）：
    python scripts/check_progress.py                 # 快速檢查（不跑測試、不重算雜湊）
    python scripts/check_progress.py --tests         # 另外執行 pytest
    python scripts/check_progress.py --deep          # 另外驗證凍結資料的 SHA256SUMS、TEST_LOCK 雜湊、切分互斥
    python scripts/check_progress.py --json          # 也輸出 results/progress_check.json
    python scripts/check_progress.py --track full    # 改用完整版 R1–R10 的階段（預設 mvs：最低限度 M1–M7）
輸出：終端機摘要＋ results/progress_check.md。只讀檔案（results/ 之外不寫入；絕不碰 data/raw）。
只用 Python 標準函式庫，所以環境還沒裝好也能跑。

判定原則：每個階段列出「必要產物」（檔案存在且非空、筆數合理）與「建議產物」；
必要產物全部通過 → ✅；部分通過 → 🟡；都沒有 → ⬜。第一個不是 ✅ 的階段就是「現在該做的」。
檔名有彈性：Claude Code 實作時若把產物放在略有不同的位置，用多個候選樣式比對（glob）。
"""
from __future__ import annotations
import argparse, csv, datetime as dt, glob, hashlib, json, os, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEADLINES = {"實驗完成（含 12/10）": "2026-12-10", "學生組成果報告繳交": "2026-12-11"}


# ---------------------------------------------------------------- 小工具
def g(*patterns: str) -> list[Path]:
    out = []
    for p in patterns:
        out += [Path(x) for x in glob.glob(str(ROOT / p), recursive=True)]
    return sorted({p for p in out if p.is_file() and p.stat().st_size > 0})


def nlines(p: Path, cap: int = 10_000_000) -> int:
    n = 0
    with p.open("rb") as f:
        for _ in f:
            n += 1
            if n >= cap:
                break
    return n


def first_json(p: Path) -> dict | None:
    try:
        with p.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    return json.loads(line)
    except Exception:
        return None
    return None


def sh(cmd: list[str], timeout: int = 600) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except Exception as e:  # noqa: BLE001
        return -1, f"{type(e).__name__}: {e}"


class Check:
    def __init__(self, name: str, ok: bool | None, detail: str = "", required: bool = True):
        self.name, self.ok, self.detail, self.required = name, ok, detail, required

    def icon(self) -> str:
        return {True: "✅", False: "❌", None: "➖"}[self.ok]


def files_check(name: str, patterns: list[str], min_files: int = 1, required: bool = True, min_lines: int = 0) -> Check:
    fs = g(*patterns)
    if not fs:
        return Check(name, False, "找不到：" + " | ".join(patterns), required)
    if len(fs) < min_files:
        return Check(name, False, f"只有 {len(fs)} 個（預期 ≥ {min_files}）", required)
    if min_lines:
        n = sum(nlines(f) for f in fs)
        if n < min_lines:
            return Check(name, False, f"{len(fs)} 個檔、{n} 列（預期 ≥ {min_lines} 列）", required)
        return Check(name, True, f"{len(fs)} 個檔、{n} 列", required)
    return Check(name, True, f"{len(fs)} 個檔" + (f"（例：{fs[0].relative_to(ROOT).as_posix()}）" if len(fs) <= 3 else ""), required)


# ---------------------------------------------------------------- 各區塊檢查
def check_env(run_tests: bool) -> list[Check]:
    cs = [Check("Python ≥ 3.10", sys.version_info >= (3, 10), sys.version.split()[0])]
    try:
        sys.path.insert(0, str(ROOT / "src"))
        import kggse  # noqa: F401
        mods = sorted(p.stem for p in (ROOT / "src" / "kggse").glob("*.py") if p.stem != "__init__")
        need = {"law_pdf", "law_kg", "linking", "pacs", "join", "weighting", "llm_client", "geo", "conformal", "gen_select"}
        miss = sorted(need - set(mods))
        cs.append(Check("kggse 模組（第四輪版本）", not miss, "缺：" + "、".join(miss) if miss else f"{len(mods)} 個模組"))
    except Exception as e:  # noqa: BLE001
        cs.append(Check("kggse 可以 import", False, f"{type(e).__name__}: {e}（先 pip install -e \".[dev]\"）"))
    stages = sorted(p.stem for p in (ROOT / "src" / "kggse" / "stages").glob("*.py") if p.stem not in ("__init__", "common"))
    cs.append(Check("stages/ 已實作的 CLI", bool(stages), "、".join(stages) if stages else "尚未新增任何 stage（R1 起由 Claude Code 新增）", required=False))
    if run_tests:
        code, out = sh([sys.executable, "-m", "pytest", "-q"], timeout=1800)
        last = out.splitlines()[-1] if out else ""
        cs.append(Check("pytest 全部通過", code == 0, last))
    else:
        cs.append(Check("pytest（加 --tests 才執行）", None, "略過", required=False))
    cs.append(Check(".env 存在（金鑰）", (ROOT / ".env").exists(), "不存在 → 複製 .env.example 並填入" if not (ROOT / ".env").exists() else "存在（內容不檢查）", required=False))
    return cs


def check_repo() -> list[Check]:
    cs = []
    code, out = sh(["git", "rev-parse", "--is-inside-work-tree"])
    if code != 0:
        return [Check("git repo", False, "不是 git repo → git init 並 commit")]
    code, st = sh(["git", "status", "--porcelain"])
    dirty = [l for l in st.splitlines() if l.strip()]
    cs.append(Check("工作目錄乾淨（無未 commit 變更）", not dirty, f"{len(dirty)} 個變更（先 commit 或請 Claude /handoff）" if dirty else "乾淨", required=False))
    code, tracked = sh(["git", "ls-files"])
    bad = [f for f in tracked.splitlines() if re.search(r"(^|/)\.env$", f) or f.startswith("data/raw/") and f.lower().endswith((".pdf", ".json"))]
    cs.append(Check("沒有把 .env 或原始資料 commit 進 git", not bad, "已追蹤：" + "、".join(bad[:5]) if bad else "OK"))
    code, log = sh(["git", "log", "-1", "--format=%cs %s"])
    cs.append(Check("最後一次 commit", None, log or "（無）", required=False))
    plans = ROOT / "docs" / "plans"
    mojibake = [p.name for p in plans.glob("*.md") if re.search(r"[鋆捱皜]", p.name)] if plans.exists() else []
    cs.append(Check("docs/plans 沒有亂碼檔名", not mojibake, "刪除：" + "、".join(mojibake) if mojibake else "OK", required=False))
    need = ["15_第四輪_資料來源重估與法規知識圖譜建構.md", "20_裁決清單.md", "41_原始資料下載與放置規範.md"]
    miss = [n for n in need if not (plans / n).exists()]
    cs.append(Check("docs/plans 有第四輪文件", not miss, "缺：" + "、".join(miss) + "（用第四輪 zip 覆蓋 docs/）" if miss else "OK", required=False))
    return cs


def check_raw() -> tuple[list[Check], dict]:
    info, cs = {}, []
    laws = ROOT / "data" / "raw" / "laws"
    pdfs = [p for p in laws.rglob("*") if p.suffix.lower() == ".pdf"] if laws.exists() else []
    versions = [p for p in pdfs if re.search(r"_\d{2,3}年(修正)?\.pdf$|__\d{4}-\d{2}-\d{2}\.pdf$", p.name, re.I)]
    appx = [p for p in pdfs if re.search(r"_(附表|附圖|附件)", p.name)]
    info.update(law_versions=len(versions), law_appendices=len(appx))
    cs.append(Check("法規版本 PDF", len(versions) > 0, f"{len(versions)} 個版本、{len(appx)} 個附表"))
    mf = laws / "manifest_laws.csv"
    if mf.exists():
        with mf.open(encoding="utf-8-sig") as f:
            rows = [r for r in csv.DictReader(f) if r.get("file") and not r["file"].startswith("#")]
        full = sum(bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", (r.get("amended_on") or "").strip())) for r in rows if r.get("doc_type") == "law_text")
        nver = sum(r.get("doc_type") == "law_text" for r in rows)
        url = sum(bool((r.get("source_url") or "").strip()) for r in rows)
        hist = sum(1 for l in mf.read_text(encoding="utf-8-sig").splitlines() if re.match(r"^#\s*沿革", l))
        info.update(manifest_rows=len(rows))
        cs.append(Check("manifest_laws：每個檔都有登錄", len(rows) >= len(pdfs) and len(pdfs) > 0, f"{len(rows)} 列 / {len(pdfs)} 個 PDF（用 data/interim/inventory/manifest_suggestions_laws.csv 補）"))
        cs.append(Check("manifest_laws：版本有完整修正日期", nver > 0 and full == nver, f"{full}/{nver}（R2 版本綁定需要）"))
        cs.append(Check("manifest_laws：來源網址（公開重現用）", len(rows) > 0 and url == len(rows), f"{url}/{len(rows)}", required=False))
        cs.append(Check("manifest_laws：「# 沿革」缺版本檢查列", hist > 0, f"{hist} 部法規有沿革列", required=False))
    else:
        cs.append(Check("manifest_laws.csv 存在", False, "不存在"))
    od = ROOT / "data" / "raw" / "os_docs"
    frame = list(od.rglob("*重大職業災害公開網*.json")) if od.exists() else []
    misplaced = [p for p in frame if p.parent.name != "frame_pacs"]
    reports = [p for p in (od / "reports").rglob("*") if p.suffix.lower() == ".pdf"] if (od / "reports").exists() else []
    loose_pdfs = [p for p in od.glob("*.pdf")] if od.exists() else []
    pens = [p for p in (od / "penalties").rglob("*") if p.is_file() and p.suffix.lower() in (".csv", ".json", ".xlsx", ".ods")] if (od / "penalties").exists() else []
    info.update(frame_files=len(frame), report_pdfs=len(reports) + len(loose_pdfs), penalty_files=len(pens))
    cs.append(Check("公開網 JSON（D-frame）", len(frame) > 0, f"{len(frame)} 個檔" + (f"；{len(misplaced)} 個還沒搬到 frame_pacs/" if misplaced else "")))
    cs.append(Check("**勞檢報告 PDF（D-rep，主任務必要）**", len(reports) + len(loose_pdfs) > 0,
                    f"reports/ 下 {len(reports)} 個" + (f"、os_docs 根目錄 {len(loose_pdfs)} 個（請移到 reports/<publisher>/）" if loose_pdfs else "") +
                    ("" if reports or loose_pdfs else " → 依 41 第四輪 A 下載")))
    cs.append(Check("處分紀錄（D-pen，T1-meta 必要）", len(pens) > 0, f"{len(pens)} 個檔" if pens else "沒有（最低限度版不使用；完整版的 T1-meta 才需要）", required=False))
    return cs, info


STAGES = [
    ("R1", "P0＋P1 盤點與法規解析", [
        ("inventory 已執行", ["data/interim/inventory/inventory.csv"], 1, True, 0),
        ("法規版本 JSON", ["data/interim/laws/*.json", "data/interim/laws/**/*.json"], 1, True, 0),
        ("附表解析結果", ["data/interim/appendix/**/*.json*", "data/interim/appendix/*.csv"], 1, False, 0),
    ]),
    ("R2", "P2 版本、對齊、圖譜", [
        ("legal_nodes", ["data/interim/**/legal_nodes*.jsonl", "data/processed/*/legal_nodes*.jsonl"], 1, True, 100),
        ("legal_edges", ["data/interim/**/legal_edges*.jsonl", "data/processed/*/legal_edges*.jsonl"], 1, True, 100),
        ("版本對齊表", ["data/interim/alignment/*.csv"], 1, False, 0),
        ("law_kg 細節節點（數值／用詞／公式）", ["data/interim/kg/**/*"], 1, False, 0),
        ("aliases.json", ["data/interim/**/aliases*.json", "data/processed/*/aliases*.json"], 1, False, 0),
    ]),
    ("R3", "P3 案例三層資料", [
        ("報告案件 cases_raw", ["data/interim/cases/*.jsonl"], 1, True, 50),
        ("公開網母體 frame", ["data/interim/frame/*.jsonl"], 1, False, 100),
        ("處分紀錄 penalties", ["data/interim/penalties/*.jsonl", "data/interim/**/penalties*.jsonl"], 1, False, 1),
        ("連結 joins", ["data/interim/joins/*.jsonl", "data/interim/**/joins*.jsonl"], 1, False, 1),
    ]),
    ("R4", "P4 標籤與內容一致連結", [
        ("引用解析／標籤", ["data/interim/citations/**/*", "data/interim/cases/*label*.jsonl"], 1, True, 0),
        ("內容一致連結 links", ["data/interim/links/*.jsonl", "data/interim/**/links*.jsonl"], 1, False, 1),
        ("人工核對清單", ["data/interim/**/*review*.md", "data/interim/**/*review*.csv"], 1, False, 0),
    ]),
    ("R5", "P5 切分、洩漏測試、凍結 v1", [
        ("data/processed/v1 的 cases", ["data/processed/v*/cases*.jsonl"], 1, True, 50),
        ("splits", ["data/processed/v*/splits*.json"], 1, True, 0),
        ("SHA256SUMS", ["data/processed/v*/SHA256SUMS*"], 1, True, 0),
        ("DATA_CARD.md", ["data/processed/v*/DATA_CARD.md"], 1, True, 0),
        ("tests/test_leakage.py", ["tests/test_leakage.py"], 1, True, 0),
    ]),
    ("R6", "P6＋P7 召回、RGAT、盒子", [
        ("句向量快取", ["data/interim/emb/**/*.npy", "data/interim/**/*.npy"], 1, True, 0),
        ("T1 val 結果（runs 中 split=val_tune 的 T1）", [], 0, True, 0),   # 特別處理
        ("configs/t1_main.yaml", ["configs/t1_main.yaml"], 1, False, 0),
    ]),
    ("R7", "P8＋P9 校準、CRC、候選、G1", [
        ("候選檔定稿 candidates_{train,val_tune,calib}（含 B2）", ["data/interim/cand/candidates_train.jsonl", "data/interim/cand/candidates_val_tune.jsonl",
                                                         "data/interim/cand/candidates_calib.jsonl"], 3, True, 10),
        ("事實／要件抽取", ["data/interim/**/facts*.jsonl", "data/interim/**/elements*.jsonl", "data/processed/*/facts*.jsonl"], 1, False, 1),
        ("T3 val 結果（runs 中 T3）", [], 0, False, 0),
    ]),
    ("R8", "P10 baselines、調參、final 設定", [
        ("configs/final/*.yaml", ["configs/final/*.yaml", "configs/final_*/*.yaml"], 1, True, 0),
    ]),
    ("R9", "P11 鎖定與 test", [
        ("results/TEST_LOCK.json", ["results/TEST_LOCK.json"], 1, True, 0),
        ("test runs 完成", [], 0, True, 0),
    ]),
    ("R10", "P12＋P13 評估、凍結、重現", [
        ("results/tables", ["results/tables/*.md", "results/tables/*.csv"], 1, True, 0),
        ("results/figures", ["results/figures/*"], 1, False, 0),
        ("結果草稿", ["results/draft_*.md"], 1, False, 0),
    ]),
]

STAGES_MVS = [
    ("M1", "法規解析（12/7 晚）", [
        ("inventory 已執行", ["data/interim/inventory/inventory.csv"], 1, True, 0),
        ("法規版本 JSON", ["data/interim/laws/*.json", "data/interim/laws/**/*.json"], 1, True, 0),
    ]),
    ("M2", "法規圖譜（12/8 上午）", [
        ("legal_nodes", ["data/interim/**/legal_nodes*.jsonl", "data/processed/*/legal_nodes*.jsonl"], 1, True, 100),
        ("legal_edges", ["data/interim/**/legal_edges*.jsonl", "data/processed/*/legal_edges*.jsonl"], 1, True, 100),
        ("圖譜統計", ["data/interim/**/kg_stats*", "results/tables/*kg*"], 1, False, 0),
    ]),
    ("M3", "案例、標籤、切分、凍結 v1（12/8 下午–晚上）", [
        ("報告案件 cases_raw", ["data/interim/cases/*.jsonl"], 1, True, 50),
        ("data/processed/v1 的 cases", ["data/processed/v*/cases*.jsonl"], 1, True, 50),
        ("splits", ["data/processed/v*/splits*.json"], 1, True, 0),
        ("SHA256SUMS", ["data/processed/v*/SHA256SUMS*"], 1, True, 0),
        ("tests/test_leakage.py", ["tests/test_leakage.py"], 1, True, 0),
        ("引用解析人工核對（50 筆）", ["data/interim/citations/review50.csv"], 1, False, 0),
        ("四層標籤 cases_labeled", ["data/interim/cases/cases_labeled.jsonl"], 1, True, 50),
        ("表 1b 引用核對（V-02）", ["results/tables/t1b_citation_verify.md"], 1, True, 0),
        ("SUSPECT 人工判定（3-3 修正後 suspect_v3）", ["data/interim/citations/suspect_v3.csv"], 1, False, 0),
        ("去重人工檢視 dedup_review（CC-13 裁決寫在 data.yaml）", ["data/interim/cases/dedup_review.csv"], 1, False, 0),
        ("版本對齊抽查 align_check10（V-07）", ["data/interim/kg/align_check10.csv"], 1, False, 0),
        ("REFERS_TO 抽查 refers_check10（M2 遺留）", ["data/interim/kg/refers_check10.csv"], 1, False, 0),
        ("DATA_CARD.md", ["data/processed/v*/DATA_CARD.md"], 1, True, 0),
        ("切分檔 train／val_tune／calib／test", ["data/processed/v*/train.jsonl", "data/processed/v*/val_tune.jsonl",
                                                "data/processed/v*/calib.jsonl", "data/processed/v*/test.jsonl"], 4, True, 50),
        ("test_t3_150／test_t3_60", ["data/processed/v*/test_t3_150.jsonl", "data/processed/v*/test_t3_60.jsonl"], 2, True, 10),
    ]),
    ("M4", "T1：召回＋盒子＋圖聚合消融＋CRC（12/9 白天）", [
        ("圖聚合 graph_agg＋測試（V-05）", ["src/kggse/graph_agg.py", "tests/test_graph_agg.py"], 2, True, 0),
        ("包含對 hier_pairs（V-01，只用 train）", ["data/interim/hier/hier_pairs.jsonl"], 1, True, 1),
        ("句向量 docs_ctx＋cases_{train,val_tune,calib}", ["data/interim/emb/docs_ctx.npy", "data/interim/emb/cases_train.npy",
                                                       "data/interim/emb/cases_val_tune.npy", "data/interim/emb/cases_calib.npy"], 4, True, 0),
        ("召回定案 configs/retrieval.yaml（CC-20）", ["configs/retrieval.yaml"], 1, True, 0),
        ("全節點句向量 nodes_ctx（graph_agg 特徵）", ["data/interim/emb/nodes_ctx.npy", "data/interim/emb/node_ids.json"], 2, True, 0),
        ("T1 val 表 results/tables/t1_val_tune.md", ["results/tables/t1_val_tune.md"], 1, True, 0),
        ("T1 final 設定 configs/final/t1_*.yaml（≥ 8）", ["configs/final/t1_*.yaml"], 8, True, 0),
        ("eval.yaml 定稿 configs/final/eval.yaml（CC-27）", ["configs/final/eval.yaml"], 1, True, 0),
        ("test 管線預演紀錄（calib）", ["results/t1_rehearsal_calib.json", "scripts/run_t1_test.sh"], 2, True, 0),
        ("句向量快取", ["data/interim/emb/**/*.npy", "data/interim/**/*.npy"], 1, True, 0),
        ("T1 val 結果（runs 中 split=val_tune 的 T1）", [], 0, True, 0),
        ("候選檔定稿 candidates_{train,val_tune,calib}（含 B2）", ["data/interim/cand/candidates_train.jsonl", "data/interim/cand/candidates_val_tune.jsonl",
                                                         "data/interim/cand/candidates_calib.jsonl"], 3, True, 10),
    ]),
    ("M5", "T3 val：G1 vs B11 vs B8（12/9 晚上，Colab）", [
        ("T3 程式 run_t3＋t3 元件＋測試", ["scripts/run_t3.py", "src/kggse/t3.py", "tests/test_t3.py"], 3, True, 0),
        ("T3 設定 configs/t3（common＋各方法 val）", ["configs/t3/common.yaml", "configs/t3/prompt_system.txt", "configs/t3/*_val.yaml"], 8, True, 0),
        ("T3 輸入（val_tune）data/interim/t3/val_tune", ["data/interim/t3/val_tune/cases.jsonl", "data/interim/t3/val_tune/cand_g1.jsonl",
                                                  "data/interim/t3/val_tune/cand_b8.jsonl", "data/interim/t3/val_tune/cards.json",
                                                  "data/interim/t3/val_tune/fewshot.jsonl"], 5, True, 0),
        ("Colab 資料包 bundle_val＋notebook", ["data/interim/colab/bundle_val.tar.gz", "data/interim/colab/bundle_val.tar.gz.sha256",
                                              "notebooks/colab_t3.md"], 3, True, 0),
        ("T3 val 結果（runs 中 T3）", [], 0, True, 0),
        ("T3 val 表 results/tables/t3_val.md（CC-30 第二輪）", ["results/tables/t3_val.md", "results/t3_val.json"], 2, True, 0),
        ("configs/final/*.yaml", ["configs/final/*.yaml"], 2, True, 0),
    ]),
    ("M6", "鎖定＋test（12/10 上午）", [
        ("results/TEST_LOCK.json", ["results/TEST_LOCK.json"], 1, True, 0),
        ("T3 final 設定 configs/final_t3（g1、b11、b8、b12、qual）", ["configs/final_t3/t3_g1.yaml", "configs/final_t3/t3_b11.yaml",
                                                              "configs/final_t3/t3_b8.yaml", "configs/final_t3/t3_b12.yaml",
                                                              "configs/final_t3/t3_qual.yaml"], 5, True, 0),
        ("T3 test 輸入（不含 gold）＋輸入清單", ["data/interim/t3/test_t3_150/cases.jsonl", "data/interim/frozen_aux/t3_inputs.SHA256SUMS",
                                          "data/interim/frozen_aux/t3_sources.SHA256SUMS"], 3, True, 0),
        ("T3 test 機制（--stop-after、本機計分）＋測試", ["scripts/score_t3.py", "scripts/freeze_t3_inputs.py", "tests/test_t3_test_mech.py"], 3, True, 0),
        ("Colab test 資料包 bundle_test（/lock-final t3 之後）", ["data/interim/colab/bundle_test.tar.gz",
                                                          "data/interim/colab/bundle_test.tar.gz.sha256"], 2, True, 0),
        ("test runs 完成", [], 0, True, 0),
    ]),
    ("M7", "表格、圖、草稿（12/10 下午–晚上）", [
        ("results/tables", ["results/tables/*.md", "results/tables/*.csv"], 2, True, 0),
        ("results/figures", ["results/figures/*"], 1, False, 0),
        ("結果草稿", ["results/draft_*.md"], 1, True, 0),
    ]),
]


def runs_summary() -> dict:
    out = {"val_t1": 0, "val_t3": 0, "test_done": 0, "test_running": 0, "test_crashed": 0, "runs": []}
    for meta in g("runs/*/meta.json"):
        try:
            m = json.loads(meta.read_text(encoding="utf-8"))
        except Exception:
            continue
        task = str((m.get("config") or {}).get("task", "")).upper() or ("T3" if "t3" in meta.parent.name else "T1" if "t1" in meta.parent.name else "?")
        split, status = m.get("split", ""), m.get("status", "")
        out["runs"].append((meta.parent.name, task, split, status))
        smoke = meta.parent.name.startswith(("smoke_", "colab_smoke_", "sim_", "rehearsal"))   # 冒煙測試／預演不算正式結果
        if split == "val_tune" and status == "done" and not smoke:
            out["val_t1" if task.startswith("T1") else "val_t3"] += 1
        if str(split).startswith("test"):   # CC-1：test、test_t3_150、test_t3_60…
            out["test_done" if status == "done" else "test_crashed" if status == "crashed" else "test_running"] += 1
    return out


def check_stages(stages=None) -> tuple[list[tuple[str, str, str, list[Check]]], dict]:
    rs = runs_summary()
    res = []
    for sid, title, items in (stages or STAGES):
        cs = []
        for name, pats, mn, req, ml in items:
            if name.startswith("T1 val"):
                cs.append(Check(name, rs["val_t1"] > 0, f"{rs['val_t1']} 個完成的 T1 val run", req))
            elif name.startswith("T3 val"):
                cs.append(Check(name, rs["val_t3"] > 0, f"{rs['val_t3']} 個完成的 T3 val run", req))
            elif name.startswith("test runs"):
                ok = rs["test_done"] > 0 and rs["test_running"] == 0
                cs.append(Check(name, ok, f"完成 {rs['test_done']}、執行中 {rs['test_running']}、crashed {rs['test_crashed']}", req))
            else:
                cs.append(files_check(name, pats, mn, req, ml))
        req_cs = [c for c in cs if c.required]
        if all(c.ok for c in req_cs):
            status = "✅"
        elif any(c.ok for c in cs):
            status = "🟡"
        else:
            status = "⬜"
        res.append((sid, title, status, cs))
    return res, rs


def deep_checks() -> list[Check]:
    cs = []
    for sums in g("data/processed/v*/SHA256SUMS*"):
        bad, n = [], 0
        for line in sums.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^([0-9a-f]{64})\s+\*?(.+)$", line.strip())
            if not m:
                continue
            n += 1
            f = sums.parent / m.group(2)
            if not f.exists():
                f = ROOT / m.group(2)
            if not f.exists() or hashlib.sha256(f.read_bytes()).hexdigest() != m.group(1):
                bad.append(m.group(2))
        cs.append(Check(f"{sums.parent.name} 雜湊一致", n > 0 and not bad, f"{n} 個檔" + (f"；不符：{bad[:3]}" if bad else "")))
    kg_sums = ROOT / "data" / "interim" / "frozen_aux" / "kg-v1.SHA256SUMS"     # CC-23
    if kg_sums.exists():
        sys.path.insert(0, str(ROOT / "src"))
        from kggse.frozen_aux import verify as kg_verify
        n, bad = kg_verify()
        cs.append(Check("kg-v1 雜湊一致（CC-23）", n > 0 and not bad, f"{n} 個檔" + (f"；問題：{bad[:3]}" if bad else "")))
    for sp in g("data/processed/v*/splits*.json"):
        try:
            d = json.loads(sp.read_text(encoding="utf-8"))
            d = d.get("splits", d) if isinstance(d.get("splits"), dict) else d      # make_splits：{"rule", "splits": {...}}
            keys = [k for k in ("train", "val_tune", "calib", "test") if isinstance(d.get(k), list)]
            if len(keys) < 4:
                cs.append(Check(f"{sp.name} 四個切分都在", False, f"只有 {keys}"))
                continue
            sets = {k: set(d[k]) for k in keys}
            inter = [(a, b, len(sets[a] & sets[b])) for i, a in enumerate(keys) for b in keys[i + 1:] if sets[a] & sets[b]]
            sizes = "、".join(f"{k} {len(sets[k])}" for k in keys)
            cs.append(Check(f"{sp.name} 切分互斥", not inter, sizes + (f"；重疊：{inter}" if inter else "")))
            if isinstance(d.get("test_t3"), list):
                cs.append(Check("test_t3 ⊆ test", set(d["test_t3"]) <= sets.get("test", set()), f"{len(d['test_t3'])} 案"))
            if isinstance(d.get("test_t3_150"), list) and isinstance(d.get("test_t3_60"), list):
                t150, t60 = d["test_t3_150"], d["test_t3_60"]
                cs.append(Check("test_t3_60 ⊆ test_t3_150 ⊆ test（前綴）",
                                set(t150) <= sets["test"] and t150[:len(t60)] == t60, f"{len(t150)}／{len(t60)} 案"))
        except Exception as e:  # noqa: BLE001
            cs.append(Check(f"{sp.name} 可讀", False, str(e)))
    t1_inputs = ROOT / "data" / "interim" / "frozen_aux" / "t1_inputs.SHA256SUMS"     # 4-4 審查第 3 點
    if t1_inputs.exists():
        sys.path.insert(0, str(ROOT / "src"))
        from kggse.frozen_aux import verify_list
        n, bad = verify_list(t1_inputs, ROOT)
        cs.append(Check("t1_inputs 雜湊一致（test 會讀的其他輸入）", n > 0 and not bad, f"{n} 個檔" + (f"；問題：{bad[:3]}" if bad else "")))
    lock = ROOT / "results" / "TEST_LOCK.json"
    if lock.exists():
        try:
            L = json.loads(lock.read_text(encoding="utf-8"))
            bad = []
            for name, h in (L.get("configs") or {}).items():
                cand = g(f"configs/final/{name}", f"configs/final_*/{name}", f"configs/**/{name}")
                if not cand or hashlib.sha256(cand[0].read_bytes()).hexdigest() != h:
                    bad.append(name)
            cs.append(Check("TEST_LOCK 與 final 設定一致", not bad, f"{len(L.get('configs') or {})} 個設定" + (f"；不一致：{bad}" if bad else "")))
            sys.path.insert(0, str(ROOT / "src"))
            from kggse.stages.common import verify_aux_manifests
            aux_bad = verify_aux_manifests(L)
            cs.append(Check("TEST_LOCK 輸入清單一致（aux_manifests）", not aux_bad,
                            f"{len(L.get('aux_manifests') or {})} 份清單" + (f"；問題：{aux_bad[:3]}" if aux_bad else "")))
            extra = []
            for st, rid in (L.get("run_ids") or {}).items():
                for meta in g("runs/*/meta.json"):
                    m = json.loads(meta.read_text(encoding="utf-8"))
                    if str(m.get("split", "")).startswith("test") and (m.get("config") or {}).get("stage") == st and m.get("run_id") != rid:
                        extra.append(m.get("run_id"))
            cs.append(Check("每個 stage 只有 TEST_LOCK 指定的 test run", not extra, "多出：" + "、".join(extra) if extra else "OK"))
            top = L.get("locked_at", "")
            when = {n: st.get("locked_at", top) for st in (L.get("stages") or []) for n in st.get("configs", [])}
            early, unlocked = [], []
            for meta in g("runs/*/meta.json"):
                m = json.loads(meta.read_text(encoding="utf-8"))
                if not str(m.get("split", "")).startswith("test"):
                    continue
                cname = Path(str((m.get("config") or {}).get("_path", ""))).name
                if cname and cname not in (L.get("configs") or {}):
                    unlocked.append(meta.parent.name)
                t = when.get(cname, top)
                if t and m.get("started_at", "") < t:
                    early.append(meta.parent.name)
            cs.append(Check("沒有在鎖定前跑 test", not early, "違規：" + "、".join(early) if early else "OK"))
            cs.append(Check("test runs 都使用已鎖定的設定", not unlocked, "未鎖定：" + "、".join(unlocked) if unlocked else "OK"))
        except Exception as e:  # noqa: BLE001
            cs.append(Check("TEST_LOCK 可讀", False, str(e)))
    pid = re.compile(r"[A-Z][12]\d{8}")
    hits = []
    for p in g("data/processed/**/*.jsonl", "data/processed/**/*.json", "results/**/*.md", "results/**/*.csv"):
        try:
            if p.stat().st_size < 50_000_000 and pid.search(p.read_text(encoding="utf-8", errors="ignore")):
                hits.append(p.relative_to(ROOT).as_posix())
        except Exception:
            pass
    cs.append(Check("輸出中沒有身分證格式字串（52）", not hits, "出現於：" + "、".join(hits[:5]) if hits else "OK"))
    return cs


def budget() -> Check:
    led = ROOT / "runs" / "_ledger" / "llm_ledger.jsonl"
    if not led.exists():
        return Check("API 花費", None, "尚無帳本", required=False)
    usd = 0.0
    for l in led.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(l)
            usd += 0 if r.get("cached") else float(r.get("usd", 0))
        except Exception:
            pass
    cap = None
    envf = ROOT / ".env"
    if envf.exists():
        m = re.search(r"^CLAUDE_BUDGET_USD\s*=\s*([\d.]+)", envf.read_text(encoding="utf-8", errors="ignore"), re.M)
        cap = float(m.group(1)) if m else None
    return Check("API 花費在預算內", cap is None or usd <= cap, f"USD {usd:.2f}" + (f" / 上限 {cap}" if cap else ""), required=False)


NEXT = {
    "RAW": "先補資料：下載有條號的勞檢報告（docs/plans/60 §2：職安署全國重大職災彙編＋臺中市單案報告）放到 data/raw/os_docs/reports/<publisher>/，再執行 python scripts/inventory.py。",
    "R1": "/phase R1（docs/plans/42 第四輪腳本）",
    "R2": "/phase R2", "R3": "/phase R3", "R4": "/phase R4", "R5": "/phase R5",
    "R6": "/phase R6（句向量與掃描在終端機跑）", "R7": "/phase R7", "R8": "/phase R8", "R9": "/lock-final",
    "R10": "/phase R10", "DONE": "全部階段完成：進入寫作（docs/plans/60 §4 的 12/11 時程）。",
    "M1": "/phase M1（docs/plans/60 §3）", "M2": "/phase M2", "M3": "/phase M3", "M4": "/phase M4（句向量在終端機跑）",
    "M5": "/phase M5（Colab）", "M6": "/lock-final → test", "M7": "/phase M7",
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tests", action="store_true")
    ap.add_argument("--deep", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--track", choices=["mvs", "full"], default="mvs")
    a = ap.parse_args()
    today = dt.date.today()
    env, repo = check_env(a.tests), check_repo()
    raw, info = check_raw()
    stages, rs = check_stages(STAGES_MVS if a.track == "mvs" else STAGES)
    deep = deep_checks() if a.deep else []
    bud = budget()

    raw_blocking = [c for c in raw if c.required and c.ok is False]
    current = next((s for s in stages if s[2] != "✅"), None)
    if raw_blocking and (current is None or current[0] in ("R1", "R2", "R3", "M1", "M2", "M3")) and info.get("report_pdfs", 0) == 0:
        nxt = NEXT["RAW"] + "（法規部分可以同時開始：" + NEXT["M1" if a.track == "mvs" else "R1"] + "）"
    else:
        nxt = NEXT[current[0]] if current else NEXT["DONE"]

    broken = [c.name for c in deep if c.ok is False and re.search(r"雜湊|互斥|TEST_LOCK|鎖定前", c.name)]
    if broken:
        nxt = "先處理資料／鎖定完整性問題（" + "、".join(broken) + "）：請 Claude 執行 /audit all，依結果修正；凍結資料有誤時升版 v2，不要就地改。然後才是：" + nxt
    L = [f"# 進度檢查（{today.isoformat()}）", ""]
    for k, d in DEADLINES.items():
        days = (dt.date.fromisoformat(d) - today).days
        L.append(f"- {k}：{d}（剩 {days} 天）")
    L += ["", f"**現在的階段**：{current[0] + ' ' + current[1] if current else '全部完成'}", f"**下一步**：{nxt}", ""]

    def table(title, cs):
        L.extend([f"## {title}", "", "| | 項目 | 說明 |", "|---|---|---|"])
        for c in cs:
            L.append(f"| {c.icon()} | {c.name}{'' if c.required else '（建議）'} | {c.detail} |")
        L.append("")

    table("環境", env)
    table("repo", repo)
    table("原始資料（data/raw）", raw)
    L += ["## 階段", "", "| 階段 | 內容 | 狀態 | 未通過的必要項 |", "|---|---|---|---|"]
    for sid, title, st, cs in stages:
        miss = "、".join(c.name for c in cs if c.required and not c.ok) or "—"
        L.append(f"| {sid} | {title} | {st} | {miss} |")
    L.append("")
    for sid, title, st, cs in stages:
        if st != "✅":
            table(f"{sid} 細項", cs)
    if deep:
        table("深度檢查（--deep）", deep)
    table("預算", [bud])
    if rs["runs"]:
        L += ["## runs", "", "| run | 任務 | split | 狀態 |", "|---|---|---|---|"] + [f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} |" for r in rs["runs"][-20:]] + [""]

    report = "\n".join(L)
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    (out / "progress_check.md").write_text(report + "\n", encoding="utf-8")
    if a.json:
        (out / "progress_check.json").write_text(json.dumps({
            "date": today.isoformat(), "current": current[0] if current else "DONE", "next": nxt, "raw": info,
            "stages": {s[0]: s[2] for s in stages}, "runs": rs}, ensure_ascii=False, indent=2), encoding="utf-8")

    # 終端機：精簡版
    print(f"進度檢查 {today}｜" + "、".join(f"距{k} {(dt.date.fromisoformat(d) - today).days} 天" for k, d in DEADLINES.items()))
    for c in raw:
        if c.required or c.ok is False:
            print(f"  {c.icon()} {c.name.strip('*')}：{c.detail}")
    print("階段：" + " ".join(f"{s[0]}{s[2]}" for s in stages))
    for c in env + repo + deep + [bud]:
        if c.ok is False and (c.required or c in deep):
            print(f"  ❌ {c.name}：{c.detail}")
    print(f"現在：{current[0] + ' ' + current[1] if current else '全部完成'}")
    print(f"下一步：{nxt}")
    print("完整報告：results/progress_check.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
