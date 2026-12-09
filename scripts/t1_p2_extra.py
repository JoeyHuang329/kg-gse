"""第二階段 T1 穩健性 P2（75 §2.3；71 §3、§5；W-11、W-13）：只在滾動驗證上做，1 個種子（20261127）。**不碰 test**。

(a) 結構化階層盒子（表 10d）：
  - 章、法規（版本）也有盒子：章＝「法規名｜第 X 章 章名」、法規＝「法規名：第 1 條條文」的句向量（Qwen3-Embedding-0.6B，
    文件端、無前綴），經**同一個投影**產生盒子：h'＝[h ‖ 0]（與沒有鄰居的條文相同的聚合輸出），不增加獨立參數。
  - 包含損失（Gumbel，同 log_cond_prob）：條 ⊆ 章、章 ⊆ 法規（條沒有章 → 條 ⊆ 法規）；負例：條不在同一法規的其他章
    （−log(1−P)）。同章兄弟條文**不設互斥**。每個 batch 各抽 256 對，權重＝λ_sub。
  - 比較：BOX＋φ＋結構盒子 vs BOX＋φ（p0 的 box_d64、種子 20261127），fold 1、fold 2；主要看 tail-F1。
(b) X_hard（表 10e）：輸入只保留案名、行業、災害類型、媒介物（含代碼）與「發生經過」，去掉「原因分析」。
  - 重新計算 train／val_tune／calib 的 X_hard 句向量（含查詢前綴；data/interim/rolling_xhard/emb/），
    以同一套 rolling_folds 程式重建 fold F1、F2 的候選與 φ（BM25、句向量、共現都改用 X_hard）。
  - 方法：B1、RRF（不需訓練）、BOX＋φ、A1＋φ（1 個種子）；和 X_main（p0）並列，報各方法的下降幅度。

輸出：results/p2/rolling/p2_struct.json、p2_xhard.json（含 table_md，給 make_tables --stage p2 的表 10d、10e）。
用法：python scripts/t1_p2_extra.py --what struct|xhard|both
"""
from __future__ import annotations
import argparse, json, random, re, sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import t1_rolling as R  # noqa: E402

KG = ROOT / "data" / "interim" / "kg"
EMB = ROOT / "data" / "interim" / "emb"
V1 = ROOT / "data" / "processed" / "v1"
SEED = 20261127
STRUCT_EMB = ROOT / "data" / "interim" / "rolling" / "struct_emb"
XH = ROOT / "data" / "interim" / "rolling_xhard"
N_PAIRS = 256


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def encoder():
    from embed import DEFAULT_MODEL, Encoder
    return Encoder(str(DEFAULT_MODEL) if DEFAULT_MODEL.exists() else "Qwen/Qwen3-Embedding-0.6B", max_length=1024)


def encode_texts(enc, texts: list[str], bs: int = 16) -> np.ndarray:
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    out = np.zeros((len(texts), 0), np.float32)
    vecs = {}
    for i in range(0, len(order), bs):
        idx = order[i:i + bs]
        V = enc.encode([texts[j] for j in idx])
        for j, v in zip(idx, V):
            vecs[j] = v
    return np.stack([vecs[i] for i in range(len(texts))]) if texts else out


# ---------------------------------------------------------------- (a) 結構化階層盒子
def chapter_of(a: dict) -> str:
    return (a.get("chapter") or "").split(" / ")[0].strip()


def struct_nodes():
    """→ (章鍵清單, 章文字, 法規版本清單, 法規文字, {條 node_id: (章索引或 None, 法規索引)})。只用文件端的條。"""
    from kggse.textnorm import norm_text
    docs = set(json.loads((EMB / "docs_ctx_ids.json").read_text(encoding="utf-8")))
    nodes = load_jsonl(KG / "legal_nodes.jsonl")
    arts = [n for n in nodes if n.get("type") == "Article"]
    first = {}
    for a in arts:
        if a.get("key") == "a1":
            first[a["version"]] = a.get("text_norm") or ""
    use = [a for a in arts if a["node_id"] in docs]
    versions = sorted({a["version"] for a in use})
    chaps = sorted({(a["version"], chapter_of(a)) for a in use if chapter_of(a)})
    vi = {v: i for i, v in enumerate(versions)}
    ci = {c: i for i, c in enumerate(chaps)}
    law_of = {v: v.split("@")[0] for v in versions}
    ctext = [norm_text(f"{law_of[v]}｜{c}") for v, c in chaps]
    vtext = [norm_text(f"{law_of[v]}：{first.get(v, '')}") for v in versions]
    amap = {a["node_id"]: (ci.get((a["version"], chapter_of(a))), vi[a["version"]]) for a in use}
    return chaps, ctext, versions, vtext, amap


def struct_embeddings(device=None):
    STRUCT_EMB.mkdir(parents=True, exist_ok=True)
    f = STRUCT_EMB / "struct.npz"
    chaps, ctext, versions, vtext, amap = struct_nodes()
    if not f.exists():
        enc = encoder()
        np.savez(f, chap=encode_texts(enc, ctext), law=encode_texts(enc, vtext))
        (STRUCT_EMB / "struct_meta.json").write_text(json.dumps(
            {"n_chapters": len(chaps), "n_versions": len(versions), "model": "Qwen3-Embedding-0.6B", "prefix": None},
            ensure_ascii=False, indent=1), encoding="utf-8")
        del enc
    z = np.load(f)
    return chaps, z["chap"], versions, z["law"], amap


def struct_hook_factory(stats: dict):
    chaps, Hc, versions, Hl, amap = struct_embeddings()

    def hook(model, data, cfg, dev):
        import torch
        d_agg = cfg["model"].get("d_agg", 256) if model.agg is not None else 0
        def lift(H):
            H = torch.from_numpy(H).float().to(dev)
            return torch.cat([H, H.new_zeros(H.shape[0], d_agg)], 1) if d_agg else H
        HC, HL = lift(Hc), lift(Hl)
        art_ch, art_law, ch_law, neg = [], [], [], []
        law_chaps = defaultdict(list)
        for (v, c), i in zip(chaps, range(len(chaps))):
            law_chaps[versions.index(v)].append(i)
        for i, (v, c) in enumerate(chaps):
            ch_law.append((i, versions.index(v)))
        for a, row in data.row.items():
            if row >= data.n_doc or a not in amap:
                continue
            c, l = amap[a]
            if c is None:
                art_law.append((row, l))
            else:
                art_ch.append((row, c))
                others = [x for x in law_chaps[l] if x != c]
                if others:
                    neg.append((row, others))
        stats.update(n_art_chapter=len(art_ch), n_art_law=len(art_law), n_chapter_law=len(ch_law), n_neg_rows=len(neg),
                     n_chapters=len(chaps), n_versions=len(versions))
        lam = float(cfg["loss"]["lambda_sub"])

        def extra(model, P_, rng):
            from kggse.geo import hierarchy_loss, hierarchy_neg_loss
            loss = P_.new_zeros(())
            if art_ch:
                s = rng.sample(art_ch, min(N_PAIRS, len(art_ch)))
                loss = loss + hierarchy_loss(model.geo, HC[[c for _, c in s]], P_[[r for r, _ in s]])
            if art_law:
                s = rng.sample(art_law, min(N_PAIRS, len(art_law)))
                loss = loss + hierarchy_loss(model.geo, HL[[l for _, l in s]], P_[[r for r, _ in s]])
            s = rng.sample(ch_law, min(N_PAIRS, len(ch_law)))
            loss = loss + hierarchy_loss(model.geo, HL[[l for _, l in s]], HC[[c for c, _ in s]])
            if neg:
                s = rng.sample(neg, min(N_PAIRS, len(neg)))
                loss = loss + hierarchy_neg_loss(model.geo, HC[[rng.choice(o) for _, o in s]], P_[[r for r, _ in s]])
            return lam * loss
        return extra
    return hook


def run_struct(device: str) -> dict:
    stats: dict = {}
    hook = struct_hook_factory(stats)
    out = {"what": "結構化階層盒子（W-11）vs BOX＋φ；1 個種子", "seed": SEED, "folds": {}}
    for fold in R.FOLDS:
        tail, tinfo = R.fold_tail(fold)
        R.train("box_d64", fold, SEED, device, model_hook=hook, tag="box_d64_struct")
        base = R.evaluate_run(R.run_id(fold, "box_d64", SEED), fold, tail)
        new = R.evaluate_run(R.run_id(fold, "box_d64_struct", SEED), fold, tail)
        out["folds"][fold] = {"tail_info": tinfo, "box_d64": base, "box_d64_struct": new}
    out["struct_stats"] = stats
    L = ["| fold | 方法 | ex-F1 | tail-F1 | CRC 集合大小 | CRC FNR |", "|---|---|---|---|---|---|"]
    for fold, fo in out["folds"].items():
        for k, name in (("box_d64", "盒子 D=64（p0，同種子）"), ("box_d64_struct", "＋結構化階層盒子")):
            m = fo[k]
            L.append(f"| {fold} | {name} | {m['topk']['ex_f1']:.3f} | {m['topk']['tail_f1']:.3f} | {m['crc']['avg_size']:.2f} | {m['crc']['fnr']:.3f} |")
    L += ["", f"章盒子 {stats.get('n_chapters')} 個、法規版本盒子 {stats.get('n_versions')} 個；條⊆章 {stats.get('n_art_chapter')} 對、"
          f"條⊆法規（無章）{stats.get('n_art_law')} 對、章⊆法規 {stats.get('n_chapter_law')} 對；種子 {SEED}，只有 1 個種子（與 10b 的種子變異一起解讀）。"]
    out["table_md"] = L
    (R.RES / "p2_struct.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    return out


# ---------------------------------------------------------------- (b) X_hard
def x_hard(x_main: str) -> str:
    """X_main 去掉「原因分析：…」（make_splits.x_main 的最後一段）。"""
    i = x_main.find("\n原因分析：")
    return x_main if i < 0 else x_main[:i]


def build_xhard(device=None) -> None:
    """X_hard 句向量（train／val_tune／calib）＋以 rolling_folds 重建 F1、F2（目錄 data/interim/rolling_xhard/）。"""
    import rolling_folds as RF
    from embed import QUERY_PREFIX
    from kggse.textnorm import norm_text
    emb = XH / "emb"
    emb.mkdir(parents=True, exist_ok=True)
    cases = {sp: load_jsonl(V1 / f"{sp}.jsonl") for sp in ("train", "val_tune", "calib")}
    todo = [sp for sp in cases if not (emb / f"cases_{sp}.npy").exists()]
    if todo:
        enc = encoder()
        for sp in todo:
            texts = [QUERY_PREFIX + norm_text(x_hard(c["X_main"])) for c in cases[sp]]
            np.save(emb / f"cases_{sp}.npy", encode_texts(enc, texts))
            (emb / f"cases_{sp}_ids.json").write_text(json.dumps([c["case_id"] for c in cases[sp]], ensure_ascii=False), encoding="utf-8")
        del enc
    for sp in cases:
        for c in cases[sp]:
            c["X_main"] = x_hard(c["X_main"])
    RF.EMB, RF.OUT, RF.RES = emb, XH, XH / "summary"
    RF.RES.mkdir(parents=True, exist_ok=True)
    if not (XH / "F1" / "cand").exists() or not (XH / "F2" / "cand").exists():
        summ = {"F1": RF.build_fold("F1", RF.f1_parts(cases["train"])),
                "F2": RF.build_fold("F2", {"train": cases["train"], "tune": cases["val_tune"], "eval": cases["calib"]})}
        (XH / "summary" / "folds_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")


def run_xhard(device: str) -> dict:
    build_xhard()
    out = {"what": "X_hard（去掉原因分析）vs X_main；1 個種子", "seed": SEED, "folds": {}}
    main = {}
    for fold in R.FOLDS:                                     # X_main 的結果（p0／基準，同種子）先算好
        tail, _ = R.fold_tail(fold)
        main[fold] = {s: R.evaluate_run(R.run_id(fold, s, SEED), fold, tail) for s in ("box_d64", "point_d256")}
        main[fold].update({b: R.evaluate_scores(R.baseline_scores(fold, "tune", k), R.baseline_scores(fold, "eval", k), fold, tail)[0]
                           for b, k in (("B1", "B1_score"), ("RRF", "rrf"))})
    old = (R.ROLL, R.PREFIX)
    R.ROLL, R.PREFIX = XH, "t1rx"                               # 同一套程式，換資料夾與 run_id 前綴
    R._DATA.clear()
    try:
        for fold in R.FOLDS:
            tail, tinfo = R.fold_tail(fold)                     # tail 由 fold 定義決定，與 X_main 相同（只依 gold 與訓練部分）
            hard = {}
            for s in ("box_d64", "point_d256"):
                R.train(s, fold, SEED, device)
                hard[s] = R.evaluate_run(R.run_id(fold, s, SEED), fold, tail)
            hard.update({b: R.evaluate_scores(R.baseline_scores(fold, "tune", k), R.baseline_scores(fold, "eval", k), fold, tail)[0]
                         for b, k in (("B1", "B1_score"), ("RRF", "rrf"))})
            out["folds"][fold] = {"tail_info": tinfo, "x_main": main[fold], "x_hard": hard}
    finally:
        R.ROLL, R.PREFIX = old
        R._DATA.clear()
    names = {"B1": "BM25", "RRF": "混合召回（RRF）", "box_d64": "盒子 D=64", "point_d256": "點向量 D=256"}
    L = ["| fold | 方法 | ex-F1 X_main | ex-F1 X_hard | 差 | tail-F1 X_main | tail-F1 X_hard |", "|---|---|---|---|---|---|---|"]
    for fold, fo in out["folds"].items():
        for k in ("B1", "RRF", "box_d64", "point_d256"):
            a, b = fo["x_main"][k]["topk"], fo["x_hard"][k]["topk"]
            L.append(f"| {fold} | {names[k]} | {a['ex_f1']:.3f} | {b['ex_f1']:.3f} | {b['ex_f1'] - a['ex_f1']:+.3f} | "
                     f"{a['tail_f1']:.3f} | {b['tail_f1']:.3f} |")
    L += ["", "X_hard＝案名、行業、災害類型、媒介物（含代碼）＋發生經過，去掉原因分析；候選、φ、句向量都以 X_hard 重算；種子 20261127。"]
    out["table_md"] = L
    (R.RES / "p2_xhard.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--what", choices=["struct", "xhard", "both"], default="both")
    ap.add_argument("--device", default=None)
    a = ap.parse_args()
    import torch
    dev = a.device or ("cuda" if torch.cuda.is_available() else "cpu")
    if a.what in ("struct", "both"):
        o = run_struct(dev)
        print("\n".join(o["table_md"]))
    if a.what in ("xhard", "both"):
        o = run_xhard(dev)
        print("\n".join(o["table_md"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
