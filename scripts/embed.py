"""句向量（61 §2.4、62 §3；4-2a）。可續跑的 CLI，由使用者在本機終端機執行。

文件端（--what docs）：data/interim/cand/doc_ids.json 的條文（任何候選全集曾出現的條文）＋包含對用到的 basis 節點。
  - docs_ctx：條＝text_with_context；basis＝CC-22 文字（data/interim/emb/node_texts.jsonl，已 NFKC）。
  - docs_plain：條＝「法規名：條文」（docs_plain.jsonl）；basis 沒有 plain 版本，沿用 CC-22 文字。
  文件端不加指令前綴。
全節點（--what nodes；4-3 前置 A）：node_texts.jsonl 的全部節點（條、項、款、目、母法依據；graph_agg 的特徵）。
  docs_ctx 已有的節點（條＋basis，文字相同）直接沿用其向量，不重算；其餘節點計算後合併。
  輸出 nodes_ctx.npy＋node_ids.json（node_texts.jsonl 的順序）＋nodes_ctx_meta.json。
查詢端（--what cases --split <s>）：train／val_tune／calib 的 X_main（NFKC），加 62 §3 的查詢前綴。
  任何 test 開頭的 split 一律拒絕：鎖定後才可計算（CC-1）。

模型：Qwen/Qwen3-Embedding-0.6B（預設讀本機 models/Qwen3-Embedding-0.6B），fp16、last-token pooling（左側補齊）、L2 正規化，
max_length 1024（超過截斷並計數）；依長度排序後分批；每 500 筆寫一次 checkpoint（<name>.parts/），中斷後重跑會從斷點續算。
輸出：data/interim/emb/<name>.npy＋<name>_ids.json＋<name>_meta.json（name ∈ docs_ctx、docs_plain、cases_<split>）。

用法：
  python scripts/embed.py --what docs --batch-size 16
  python scripts/embed.py --what cases --split train --batch-size 16      # val_tune、calib 同
  python scripts/embed.py --what nodes --batch-size 16                   # 全節點（4-3 前置 A）
  python scripts/embed.py --what docs --limit 20 --out-dir /tmp/x         # 冒煙測試
"""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.stages.common import guard_split  # noqa: E402
from kggse.textnorm import norm_text  # noqa: E402

V1 = ROOT / "data" / "processed" / "v1"
EMB = ROOT / "data" / "interim" / "emb"
CAND = ROOT / "data" / "interim" / "cand"
QUERY_PREFIX = "Instruct: 根據職業災害案情，找出可能被違反的職業安全衛生法規條文\nQuery: "
CHUNK = 500
DEFAULT_MODEL = ROOT / "models" / "Qwen3-Embedding-0.6B"


def refuse_test(split: str | None, limit: int | None = None, run_id: str | None = None) -> None:
    """test 開頭的 split：鎖定後才可計算（/lock-final t1 之後；CC-1）→ common.guard_split（TEST_LOCK＋eval.yaml 雜湊、不得 --limit）。"""
    guard_split(split, limit, run_id=run_id)


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def doc_texts() -> dict[str, tuple[list[str], list[str]]]:
    ids = json.loads((CAND / "doc_ids.json").read_text(encoding="utf-8"))
    nt = {r["node_id"]: r["text"] for r in load_jsonl(EMB / "node_texts.jsonl")}
    pl = {r["node_id"]: r["text"] for r in load_jsonl(EMB / "docs_plain.jsonl")}
    all_ids = ids["articles"] + ids["basis"]
    missing = [i for i in all_ids if i not in nt]
    if missing:
        raise SystemExit(f"node_texts.jsonl 缺 {len(missing)} 個節點（例：{missing[:3]}）；先跑 make_node_texts.py")
    return {"docs_ctx": (all_ids, [nt[i] for i in all_ids]),
            "docs_plain": (all_ids, [pl.get(i, nt[i]) for i in all_ids])}


def node_texts() -> tuple[list[str], list[str]]:
    rows = load_jsonl(EMB / "node_texts.jsonl")
    return [r["node_id"] for r in rows], [r["text"] for r in rows]


def run_nodes(enc: "Encoder | None", out_dir: Path, batch_size: int, limit: int | None = None) -> dict:
    """全節點句向量：沿用 docs_ctx（同一份 node_texts 文字），只算其餘節點。"""
    t0 = time.time()
    ids, texts = node_texts()
    if limit:
        ids, texts = ids[:limit], texts[:limit]
    D = np.load(EMB / "docs_ctx.npy")
    dpos = {d: i for i, d in enumerate(json.loads((EMB / "docs_ctx_ids.json").read_text(encoding="utf-8")))}
    rest = [i for i, n in enumerate(ids) if n not in dpos]
    meta_rest = run("nodes_rest", [ids[i] for i in rest], [texts[i] for i in rest], enc, out_dir, batch_size) if rest else {"truncated": 0}
    R = np.load(out_dir / "nodes_rest.npy") if rest else np.zeros((0, D.shape[1]), np.float32)
    M = np.zeros((len(ids), D.shape[1]), np.float32)
    for j, i in enumerate(rest):
        M[i] = R[j]
    for i, n in enumerate(ids):
        if n in dpos:
            M[i] = D[dpos[n]]
    np.save(out_dir / "nodes_ctx.npy", M)
    (out_dir / "node_ids.json").write_text(json.dumps(ids, ensure_ascii=False), encoding="utf-8")
    meta = {"name": "nodes_ctx", "n": len(ids), "reused_from_docs_ctx": len(ids) - len(rest), "computed": len(rest),
            "truncated_computed": meta_rest.get("truncated", 0), "seconds": round(time.time() - t0, 1),
            "peak_vram_gb": meta_rest.get("peak_vram_gb"), "batch_size": batch_size}
    (out_dir / "nodes_ctx_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return meta


def case_texts(split: str, run_id: str | None = None) -> dict[str, tuple[list[str], list[str]]]:
    refuse_test(split, run_id=run_id)
    cs = load_jsonl(V1 / f"{split}.jsonl")
    return {f"cases_{split}": ([c["case_id"] for c in cs], [QUERY_PREFIX + norm_text(c["X_main"]) for c in cs])}


class Encoder:
    def __init__(self, model: str, max_length: int, device: str | None = None, fp16: bool = True):
        import torch
        from transformers import AutoModel, AutoTokenizer
        self.torch = torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tok = AutoTokenizer.from_pretrained(model, padding_side="left")
        dtype = torch.float16 if (fp16 and self.device == "cuda") else torch.float32
        self.model = AutoModel.from_pretrained(model, torch_dtype=dtype).to(self.device).eval()
        self.max_length = max_length

    def n_tokens(self, texts: list[str]) -> list[int]:
        return [len(x) for x in self.tok(texts, add_special_tokens=True, truncation=False)["input_ids"]]

    def encode(self, texts: list[str]) -> np.ndarray:
        torch = self.torch
        b = self.tok(texts, padding=True, truncation=True, max_length=self.max_length, return_tensors="pt").to(self.device)
        with torch.no_grad():
            h = self.model(**b).last_hidden_state
        v = h[:, -1].float()                                     # 左側補齊 → 最後一個位置就是最後一個 token（last-token pooling）
        v = torch.nn.functional.normalize(v, p=2, dim=-1)
        return v.cpu().numpy().astype(np.float32)


def run(name: str, ids: list[str], texts: list[str], enc: Encoder, out_dir: Path, batch_size: int) -> dict:
    t0 = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)
    parts = out_dir / f"{name}.parts"
    parts.mkdir(exist_ok=True)
    ntok = enc.n_tokens(texts)
    truncated = sum(n > enc.max_length for n in ntok)
    order = sorted(range(len(texts)), key=lambda i: (ntok[i], i))           # 依長度排序（固定順序，續跑時一致）
    (parts / "order.json").write_text(json.dumps({"n": len(texts), "order": order}), encoding="utf-8")
    vecs = [None] * len(texts)
    done = 0
    for ci, start in enumerate(range(0, len(order), CHUNK)):
        f = parts / f"chunk_{ci:05d}.npy"
        idxs = order[start:start + CHUNK]
        if f.exists():
            arr = np.load(f)
        else:
            arr = np.concatenate([enc.encode([texts[i] for i in idxs[j:j + batch_size]])
                                  for j in range(0, len(idxs), batch_size)])
            np.save(f, arr)
        for i, v in zip(idxs, arr):
            vecs[i] = v
        done += len(idxs)
        print(f"  {name}: {done}/{len(texts)}", flush=True)
    M = np.stack(vecs)
    np.save(out_dir / f"{name}.npy", M)
    (out_dir / f"{name}_ids.json").write_text(json.dumps(ids, ensure_ascii=False), encoding="utf-8")
    peak = enc.torch.cuda.max_memory_allocated() / 2**30 if enc.device == "cuda" else 0.0
    meta = {"name": name, "n": len(ids), "dim": int(M.shape[1]), "truncated": truncated, "max_length": enc.max_length,
            "seconds": round(time.time() - t0, 1), "peak_vram_gb": round(peak, 2), "batch_size": batch_size}
    (out_dir / f"{name}_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return meta


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--what", choices=("docs", "cases", "nodes"), required=True)
    ap.add_argument("--split", default=None, help="cases 用：train／val_tune／calib（test* 拒絕）")
    ap.add_argument("--model", default=str(DEFAULT_MODEL) if DEFAULT_MODEL.exists() else "Qwen/Qwen3-Embedding-0.6B")
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--max-length", type=int, default=1024)
    ap.add_argument("--limit", type=int, default=None, help="冒煙測試：只算前 N 筆（輸出到 --out-dir）")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--device", default=None)
    ap.add_argument("--run-id", default=None, help="test 時必填：TEST_LOCK 中唯一允許的 run_id（t1_test）")
    args = ap.parse_args()
    refuse_test(args.split, args.limit, args.run_id)
    if args.what == "cases" and not args.split:
        raise SystemExit("--what cases 需要 --split（train／val_tune／calib）")
    if args.limit and not args.out_dir:
        raise SystemExit("--limit 只用於冒煙測試，請同時給 --out-dir（不寫進 data/interim/emb/）")
    out_dir = Path(args.out_dir) if args.out_dir else EMB
    enc = Encoder(args.model, args.max_length, args.device)
    if args.what == "nodes":
        print(json.dumps(run_nodes(enc, out_dir, args.batch_size, args.limit), ensure_ascii=False))
        return 0
    jobs = doc_texts() if args.what == "docs" else case_texts(args.split, args.run_id)
    for name, (ids, texts) in jobs.items():
        if args.limit:
            ids, texts = ids[:args.limit], texts[:args.limit]
        meta = run(name, ids, texts, enc, out_dir, args.batch_size)
        print(json.dumps(meta, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
