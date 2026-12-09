"""Colab 資料包（5-1）：data/interim/colab/bundle_<split>.tar.gz＋.sha256。

內容（路徑與 repo 相同，在 Colab 的 repo 根目錄解壓即可）：
- data/interim/t3/<split>/：cases.jsonl（X_main、gold、事故日）、cand_g1.jsonl（CRC 集合＋q）、cand_b8.jsonl（RRF 前 10）、
  cards.json（證據卡所需的條文文字）、fewshot.jsonl（2 個 train 案件）、children.json（G1-fine 用）
- H1／H2 判定與引用解析：data/interim/versions/registry.json、data/interim/laws/*@*.json、data/interim/laws/aliases.json、
  data/interim/alignment/concepts.json、data/interim/compat_chars.json（設定檔 law_classes.yaml、article_effective_overrides.yaml 在 git）
- bundle_manifest/bundle_<tag>.SHA256SUMS（包內每個檔；路徑相對 repo 根目錄，與 docs/plans/67 格 4 一致）
產生時自動檢查（任何一項不過就停止、不產生）：
- 不含 test：路徑不含 test；案件 ID 都不在 test 切分；split 為 test 開頭時拒絕（test 包在 /lock-final t3 之後由 6-2 產生）；
- 不含人名：案件文字（cases、fewshot）以 cases.find_names 掃描為 0，且 name_decisions.csv 中確認的姓名都不出現；
- 不含身分證格式字串（[A-Z][12]\\d{8}）：所有文字檔。

test_t3_150（5-3）：TEST_LOCK 中沒有 t3 階段 → 拒絕。成員＝t3_inputs.SHA256SUMS 中的資料檔（configs/ 在 git，不放；兩份清單先驗證）；
  另檢查：cases.jsonl 沒有任何 gold 欄位（gold 不離開本機）、案件 ID 正好是 v1 的 test_t3_150（固定順序）。輸出 bundle_test.tar.gz。

第二階段（74 §2.8、§3.1）：
- --stage p2val：data/interim/t3/val60/（val60 輸入）＋configs/t3/common_p2.yaml＋H1／H2 判定檔 → bundle_p2val.tar.gz。
  檢查同 val（不含 test 路徑與案件、人名、身分證格式）。
- --stage p2test：TEST_LOCK 必須已有 p2；成員＝t3p2_inputs.SHA256SUMS 中的資料檔＋該清單（兩份 p2 清單先驗證）；
  檢查 test_rest_218 與 test_t3_150 的 cases.jsonl 都沒有 gold、順序與切分檔相同、人名 → bundle_p2test.tar.gz。

用法：python scripts/make_colab_bundle.py --split val_tune ｜ --split test_t3_150 ｜ --stage p2val ｜ --stage p2test
"""
from __future__ import annotations
import argparse, csv, hashlib, io, json, re, sys, tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.stages.common import is_test_split, read_lock  # noqa: E402

OUT = ROOT / "data" / "interim" / "colab"
PID = re.compile(r"(?<![A-Za-z0-9])[A-Z][12]\d{8}(?!\d)")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def test_members() -> list[Path]:
    """test：TEST_LOCK 的 t3 清單（先驗證）→ 資料檔。"""
    from kggse.frozen_aux import read_manifest, sha256, verify_list
    lock = read_lock() or {}
    st = [x for x in lock.get("stages", []) if x.get("stage") == "t3"]
    if not st:
        raise SystemExit("拒絕：TEST_LOCK 中沒有 t3 階段（先 /lock-final t3；CC-4）")
    mans = {**st[0].get("aux_manifests", {}), **st[0].get("local_manifests", {})}
    for rel, h in mans.items():
        if sha256(ROOT / rel) != h or verify_list(ROOT / rel, ROOT)[1]:
            raise SystemExit(f"{rel} 與 TEST_LOCK 不一致")
    inputs = [r for r in mans if r.endswith("t3_inputs.SHA256SUMS")][0]
    # 清單本身也放進包：Colab 端的 guard_split 驗證「清單的雜湊＝TEST_LOCK」與「清單中每個檔」（configs/ 由 git 提供）
    return [ROOT / f for f in read_manifest(ROOT / inputs) if f.startswith("data/")] + [ROOT / inputs]


def check_test(files: list[Path]) -> dict:
    t3 = ROOT / "data" / "interim" / "t3" / "test_t3_150"
    cases = [json.loads(l) for l in (t3 / "cases.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    if any(k.startswith("gold") for c in cases for k in c):
        raise SystemExit("test 的 cases.jsonl 含 gold 欄位")
    order = [json.loads(l)["case_id"] for l in (ROOT / "data/processed/v1/test_t3_150.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    if [c["case_id"] for c in cases] != order:
        raise SystemExit("cases.jsonl 不是 test_t3_150 的固定順序")
    for f in files:
        if f.suffix in (".json", ".jsonl") and '"gold_specific' in f.read_text(encoding="utf-8", errors="ignore") and f.name != "fewshot.jsonl":
            raise SystemExit(f"{f.name} 含 gold_specific")
    return {"n_cases": len(cases), "gold_fields": 0}


def members(split: str) -> list[Path]:
    t3 = ROOT / "data" / "interim" / "t3" / split
    fs = sorted(p for p in t3.glob("*") if p.is_file() and p.suffix != ".md")      # name_scan.md 不進包
    fs += [ROOT / "data/interim/versions/registry.json", ROOT / "data/interim/laws/aliases.json",
           ROOT / "data/interim/alignment/concepts.json", ROOT / "data/interim/compat_chars.json"]
    fs += sorted((ROOT / "data" / "interim" / "laws").glob("*@*.json"))
    return [f for f in fs if f.exists()]


def confirmed_names() -> set[str]:
    """name_decisions.csv＋name_decisions_t3.csv（CC-34：只在 T3 輸入層遮蔽的姓名）中 decision＝y 的姓名。"""
    out = set()
    for name in ("name_decisions.csv", "name_decisions_t3.csv"):
        f = ROOT / "data" / "interim" / "cases" / name
        if not f.exists():
            continue
        with f.open(encoding="utf-8-sig") as fh:                 # 檔頭有 BOM
            out |= {r["name"] for r in csv.DictReader(fh)
                    if (r.get("decision") or r.get("confirmed?") or "").strip().lower() == "y" and r.get("name")}
    return out


def check_names(split: str, files: list[Path]) -> dict:
    """人名與身分證格式字串（val、test 共用）。"""
    from kggse import cases as C
    t3 = ROOT / "data" / "interim" / "t3" / split
    conf = confirmed_names()
    if not conf:
        raise SystemExit("name_decisions.csv 沒有讀到任何確認的姓名（BOM／欄名？）")
    C.use_name_decisions(yes=conf)
    names = []
    for name in ("cases.jsonl", "fewshot.jsonl"):
        for l in (t3 / name).read_text(encoding="utf-8").splitlines():
            if l.strip():
                txt = json.loads(l).get("X_main") or ""
                names += C.find_names(txt) + [n for n in conf if n in txt]
    if names:
        raise SystemExit(f"案件文字中疑似有未遮蔽的人名：{sorted(set(names))[:5]}")
    pid = [f.name for f in files if f.suffix in (".json", ".jsonl") and PID.search(f.read_text(encoding="utf-8", errors="ignore"))]
    if pid:
        raise SystemExit(f"有身分證格式字串：{pid[:3]}")
    return {"n_confirmed_names_checked": len(conf), "name_hits": 0, "pid_hits": 0}


def check(split: str, files: list[Path]) -> dict:
    from kggse import cases as C
    rel = [str(f.relative_to(ROOT)) for f in files]
    bad_path = [r for r in rel if "test" in r.lower()]
    if bad_path:
        raise SystemExit(f"包內有 test 路徑：{bad_path[:3]}")
    test_ids = {json.loads(l)["case_id"] for l in (ROOT / "data/processed/v1/test.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
    t3 = ROOT / "data" / "interim" / "t3" / split
    ids = set()
    for name in ("cases.jsonl", "cand_g1.jsonl", "cand_b8.jsonl", "fewshot.jsonl"):
        ids |= {json.loads(l)["case_id"] for l in (t3 / name).read_text(encoding="utf-8").splitlines() if l.strip()}
    if ids & test_ids:
        raise SystemExit(f"包內有 test 案件：{sorted(ids & test_ids)[:3]}")
    C.use_name_decisions(yes=confirmed_names())
    names, conf = [], confirmed_names()
    for name in ("cases.jsonl", "fewshot.jsonl"):
        for l in (t3 / name).read_text(encoding="utf-8").splitlines():
            if l.strip():
                x = json.loads(l)
                txt = x.get("X_main") or ""
                names += C.find_names(txt)
                names += [n for n in conf if n in txt]
    if names:
        raise SystemExit(f"案件文字中疑似有未遮蔽的人名：{sorted(set(names))[:5]}")
    pid = [r for f, r in zip(files, rel) if f.suffix in (".json", ".jsonl") and PID.search(f.read_text(encoding="utf-8", errors="ignore"))]
    if pid:
        raise SystemExit(f"有身分證格式字串：{pid[:3]}")
    if not conf:
        raise SystemExit("name_decisions.csv 沒有讀到任何確認的姓名（BOM／欄名？）")
    return {"n_case_ids": len(ids), "n_confirmed_names_checked": len(conf), "name_hits": 0, "pid_hits": 0, "test_overlap": 0}


def p2test_members() -> list[Path]:
    from kggse.frozen_aux import read_manifest, sha256, verify_list
    lock = read_lock() or {}
    st = [x for x in lock.get("stages", []) if x.get("stage") == "p2"]
    if not st:
        raise SystemExit("拒絕：TEST_LOCK 中沒有 p2 階段（先 /lock-final p2）")
    mans = {**st[0].get("aux_manifests", {}), **st[0].get("local_manifests", {})}
    for rel, h in mans.items():
        if sha256(ROOT / rel) != h or verify_list(ROOT / rel, ROOT)[1]:
            raise SystemExit(f"{rel} 與 TEST_LOCK 不一致")
    inputs = [r for r in mans if r.endswith("t3p2_inputs.SHA256SUMS")][0]
    return [ROOT / f for f in read_manifest(ROOT / inputs) if f.startswith("data/")] + [ROOT / inputs]


def check_p2test(files: list[Path]) -> dict:
    sp = json.loads((ROOT / "data/processed/v1_p2/splits_p2.json").read_text(encoding="utf-8"))
    out = {}
    for split, order in (("test_rest_218", sp["test_rest_218"]["case_ids"]),
                         ("test_t3_150", [json.loads(l)["case_id"] for l in (ROOT / "data/processed/v1/test_t3_150.jsonl")
                                          .read_text(encoding="utf-8").splitlines() if l.strip()])):
        cases = [json.loads(l) for l in (ROOT / "data/interim/t3" / split / "cases.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        if any(k.startswith("gold") for c in cases for k in c):
            raise SystemExit(f"{split} 的 cases.jsonl 含 gold 欄位")
        if [c["case_id"] for c in cases] != order:
            raise SystemExit(f"{split} 的 cases.jsonl 不是固定順序")
        out[split] = len(cases)
        out.update({f"{split}_{k}": v for k, v in check_names(split, files).items()})
    for f in files:
        if f.suffix in (".json", ".jsonl") and '"gold_specific' in f.read_text(encoding="utf-8", errors="ignore") and f.name != "fewshot.jsonl":
            raise SystemExit(f"{f.name} 含 gold_specific")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="val_tune")
    ap.add_argument("--stage", default=None, choices=["p2val", "p2test"])
    a = ap.parse_args()
    if a.stage == "p2val":
        files = members("val60") + [ROOT / "configs" / "t3" / "common_p2.yaml"]
        chk = check("val60", files)
        return write_bundle("p2val", files, chk)
    if a.stage == "p2test":
        files = p2test_members()
        return write_bundle("p2test", files, check_p2test(files))
    if is_test_split(a.split):
        if a.split != "test_t3_150":
            raise SystemExit("test 資料包只有 test_t3_150（固定順序；V-12 的 60 案是它的前綴）")
        files = test_members()
        chk = check_test(files)
        chk.update(check_names(a.split, files))
    else:
        files = members(a.split)
        chk = check(a.split, files)
    tag = "val" if a.split == "val_tune" else ("test" if is_test_split(a.split) else a.split)
    return write_bundle(tag, files, chk)


def write_bundle(tag: str, files: list[Path], chk: dict) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    tgz = OUT / f"bundle_{tag}.tar.gz"
    sums = "".join(f"{sha(f.read_bytes())}  {f.relative_to(ROOT).as_posix()}\n" for f in files)
    with tarfile.open(tgz, "w:gz") as tf:
        for f in files:
            tf.add(f, arcname=f.relative_to(ROOT).as_posix())
        info = tarfile.TarInfo(f"bundle_manifest/bundle_{tag}.SHA256SUMS")     # 67 格 4 的路徑
        data = sums.encode("utf-8")
        info.size = len(data)
        tf.addfile(info, io.BytesIO(data))
    (OUT / f"bundle_{tag}.tar.gz.sha256").write_text(f"{sha(tgz.read_bytes())}  bundle_{tag}.tar.gz\n", encoding="utf-8")
    raw = sum(f.stat().st_size for f in files)
    print(json.dumps({"bundle": str(tgz.relative_to(ROOT)), "size_mb": round(tgz.stat().st_size / 2**20, 2),
                      "raw_mb": round(raw / 2**20, 2), "n_files": len(files), "checks": chk,
                      "t3_files": [f.name for f in files if "/t3/" in f.as_posix()],
                      "n_law_json": sum("laws/" in f.as_posix() and "@" in f.name for f in files)}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
