"""5-1：T3 元件（選項字串、證據卡、解析與 H1／H2、共用前綴 KV cache、test 保護）。"""
import json
import subprocess
import sys
from pathlib import Path

import pytest
import torch

from kggse.gen_select import continuation_logprobs, continuation_logprobs_cached, select_citations
from kggse.t3 import answer_str, build_cards, build_messages, cite_str, judge_citations, parse_output

ROOT = Path(__file__).resolve().parents[1]


def test_cite_str_and_answer():
    assert cite_str("職業安全衛生設施規則@2014-07-01/a224") == "職業安全衛生設施規則第224條"
    assert cite_str("營造安全衛生設施標準@2014-06-26/a11-1") == "營造安全衛生設施標準第11條之1"
    assert answer_str(["A@1/a2"]) == "適用條文：<cite>A第2條</cite><cite>〔無其他適用條文〕</cite>"     # 模板 v2（CC-30 a）
    assert answer_str(["A@1/a2"], end=False) == "適用條文：<cite>A第2條</cite>"
    with pytest.raises(ValueError):
        cite_str("A@1/a2/p1")


def test_build_cards_numbering_and_table():
    nodes = [{"node_id": "A@1/a2", "type": "Article", "text": "x", "tables": [{"markdown": "|a|\n|---|\n" + "長" * 50}]},
             {"node_id": "A@1/a2/p1", "type": "Paragraph", "num": 1, "text": "雇主應如下："},
             {"node_id": "A@1/a2/p1/s1", "type": "Subparagraph", "num": 1, "text": "一、甲。"},
             {"node_id": "A@1/a2/p2", "type": "Paragraph", "num": 2, "text": "前項乙。"},
             {"node_id": "A@1/a3", "type": "Article", "text": "單一條文。"}]
    c = build_cards(nodes, ["A@1/a2", "A@1/a3"], table_chars=10)
    assert c["A@1/a2"].splitlines()[:4] == ["【A第2條】", "第1項：雇主應如下：", "　一、甲。", "第2項：前項乙。"]
    assert "（截斷）" in c["A@1/a2"] and c["A@1/a3"] == "【A第3條】\n單一條文。"
    sysm, user = build_messages("SYS", {"X_main": "案情"}, ["A@1/a3"], c,
                                [{"X_main": "範例", "card_ids": ["A@1/a2"], "answer_ids": ["A@1/a2"]}])
    assert "＝＝範例1＝＝" in user and "<cite>A第2條</cite>" in user and user.endswith("【答案】") and "q" not in user.lower()


def test_parse_output_cite_tags_and_fallback():
    refs, n = parse_output("適用條文：<cite>職業安全衛生設施規則第224條</cite><cite>營造安全衛生設施標準第19條</cite>")
    assert n == 2 and [(r.law, r.article) for r in refs] == [("職業安全衛生設施規則", 224), ("營造安全衛生設施標準", 19)]
    refs, n = parse_output("本案違反職業安全衛生設施規則第二百二十四條。")
    assert n == 0 and refs and refs[0].article == 224
    assert parse_output("無法判斷")[0] == []
    refs, n = parse_output("適用條文：<cite>營造安全衛生設施標準第19條</cite><cite>〔無其他適用條文〕</cite>")
    assert n == 1 and [r.article for r in refs] == [19]                       # 結束選項不是引用
    assert parse_output("適用條文：<cite>〔無其他適用條文〕</cite>") == ([], 0)


@pytest.fixture(scope="module")
def idx():
    if not (ROOT / "data" / "interim" / "versions" / "registry.json").exists():
        pytest.skip("沒有 data/interim")
    from kggse.labels import LawIndex
    return LawIndex.load(ROOT / "data" / "interim", ROOT / "configs" / "law_classes.yaml",
                         ROOT / "configs" / "article_effective_overrides.yaml")


def test_judge_valid_h1_h2_out_of_scope(idx):
    law = "職業安全衛生設施規則"
    date = "2017-06-01"
    vid = idx.bind(law, date, "a224")
    late = idx.registry.by_law[law][-1]
    only_late = sorted(set(idx.articles[late.vid]) - set(idx.articles[vid]))
    assert only_late, "需要一條只在新版存在的條文來測 H2"
    m = only_late[0]
    num = m[1:].replace("-", "條之") if "-" in m else m[1:]
    text = (f"<cite>{law}第224條</cite><cite>{law}第9999條</cite><cite>勞動基準法第8條</cite>"
            f"<cite>{law}第{num}{'' if '條之' in num else '條'}</cite><cite>不存在之法規第1條</cite>")
    refs, _ = parse_output(text)
    gold = {f"{vid}/a224"}
    j = judge_citations(refs, date, idx, gold)
    st = {(r["law"], r["article"]): r["status"] for r in j["citations"]}
    assert st[(law, "a224")] == "VALID" and st[(law, "a9999")] == "H1" and st[(law, m)] == "H2"
    assert "OUT_OF_SCOPE" in st.values()
    assert j["n_not_in_gold"] == 0 and j["pred"] == sorted(gold) and not j["parse_failure"]
    assert judge_citations([], date, idx, gold)["parse_failure"]
    assert not judge_citations([], date, idx, gold, explicit_empty=True)["parse_failure"]   # 明確答「沒有」


class CharTok:
    """測試用的字元級 tokenizer（不需下載）。"""
    pad_token_id = 0

    def __call__(self, text, add_special_tokens=False):
        class R:
            pass
        r = R()
        r.input_ids = [1 + (ord(ch) % 250) for ch in text]
        return r


@pytest.fixture(scope="module")
def tiny():
    from transformers import Qwen3Config, Qwen3ForCausalLM
    torch.manual_seed(0)
    cfg = Qwen3Config(vocab_size=256, hidden_size=64, intermediate_size=128, num_hidden_layers=2, num_attention_heads=4,
                      num_key_value_heads=2, head_dim=16, max_position_embeddings=512)
    return Qwen3ForCausalLM(cfg).eval(), CharTok()


def test_kv_cached_scores_match_uncached(tiny):
    model, tok = tiny
    prefix = "案情：從屋頂墜落。適用條文：<cite>"
    conts = ["甲規則第1條</cite>", "乙標準第22條之1</cite>", "〔無其他適用條文〕</cite>", "丙</cite>", "丁法第3條</cite>"]
    a = continuation_logprobs(model, tok, prefix, conts, batch_size=2)
    for bs in (1, 2):
        b = continuation_logprobs_cached(model, tok, prefix, conts, batch_size=bs)
        assert max(abs(x - y) for x, y in zip(a, b)) < 1e-3


def test_select_citations_same_with_cached_scorer(tiny):
    model, tok = tiny
    cands = ["甲規則第1條", "乙標準第2條", "丙辦法第3條"]
    q = {c: v for c, v in zip(cands, (0.9, 0.5, 0.1))}
    r1, _ = select_citations(model, tok, "案情：…", cands, q, 1.0, max_k=3)
    r2, _ = select_citations(model, tok, "案情：…", cands, q, 1.0, max_k=3, scorer=continuation_logprobs_cached)
    assert r1 == r2


@pytest.mark.skipif(any(s.get("stage") == "t3" for s in (json.loads((ROOT / "results" / "TEST_LOCK.json").read_text(encoding="utf-8"))
                                                         if (ROOT / "results" / "TEST_LOCK.json").exists() else {}).get("stages", [])),
                    reason="T3 已鎖定")
def test_run_t3_refuses_test_before_t3_lock(tmp_path):
    cfg = tmp_path / "x.yaml"
    cfg.write_text("run_id: t3_g1_test\nmethod: g1\nsplit: " + "te" + "st_t3_60\ncommon: configs/t3/common.yaml\ninputs: x\n",
                   encoding="utf-8")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "run_t3.py"), "--config", str(cfg)], capture_output=True,
                       text=True, cwd=ROOT)
    assert r.returncode != 0 and ("鎖定" in r.stderr + r.stdout or "TEST_LOCK" in r.stderr + r.stdout)


def test_run_t3_refuses_limit_and_model_override_on_test():
    src = (ROOT / "scripts" / "run_t3.py").read_text(encoding="utf-8")
    assert ('guard_split(split, a.limit, lock_config=cfg["_path"], stage=cfg.get("lock_stage", f"t3_{method}"), run_id=run_id,'
            in src)                                   # 第二階段：stage 鍵可由設定檔 lock_stage 指定（預設不變）
    assert 'mode="resume")' in src
    assert "if a.model or a.run_id:" in src


def test_runs_symlink_to_drive_and_fsync(tmp_path, monkeypatch):
    """Colab 方案甲：runs 是指向 Drive 的符號連結 → 寫進目標；連結目標不存在（Drive 沒掛載）→ 停止。append 後 fsync。"""
    import kggse.stages.common as common
    drive = tmp_path / "drive" / "runs"
    drive.mkdir(parents=True)
    (tmp_path / "runs").symlink_to(drive)
    monkeypatch.setattr(common, "ROOT", tmp_path)
    run = common.open_run({"run_id": "t3_x_val"}, "val_tune", n_cases=1)
    assert (drive / "t3_x_val" / "meta.json").exists() and run.resolve() == (drive / "t3_x_val").resolve()
    calls = []
    real = common.os.fsync
    monkeypatch.setattr(common.os, "fsync", lambda fd: (calls.append(fd), real(fd)))
    common.append_jsonl(run / "outputs.jsonl", [{"case_id": "a"}])
    assert calls and (drive / "t3_x_val" / "outputs.jsonl").read_text(encoding="utf-8").strip()
    (tmp_path / "runs").unlink()
    (tmp_path / "runs").symlink_to(tmp_path / "not_mounted" / "runs")
    with pytest.raises(SystemExit, match="Drive"):
        common.open_run({"run_id": "t3_y_val"}, "val_tune")


def _fixed_scorer(table):
    """測試用計分：依（前綴最後一段, 續寫）查表；回傳逐 token 加總的 log p。"""
    def f(model, tok, prefix, conts):
        return [table[("dom" if prefix == "D" else "ctx", c)] for c in conts]
    return f


class SpaceTok:
    def __call__(self, text, add_special_tokens=False):
        class R:
            pass
        r = R()
        r.input_ids = list(range(len(text.split("|"))))      # 「|」分隔的段數＝token 數
        return r


def test_select_citations_lm_norm_mean_and_trace():
    tok = SpaceTok()
    cands = ["a|a|a|a|a|a|a|a|a", "b"]                     # 候選 a 有 10 個 token（含 close_tag 段）、結束選項 2 個
    table = {("ctx", cands[0] + "|"): -2.0, ("ctx", cands[1] + "|"): -9.0, ("ctx", "E|"): -3.0,
             ("dom", cands[0] + "|"): -40.0, ("dom", cands[1] + "|"): -10.0, ("dom", "E|"): -12.0}
    q = {cands[0]: 0.5, cands[1]: 0.5}
    kw = dict(domain_prefix="D", open_tag="", close_tag="|", end_option="E", q_end=0.5, max_k=1, scorer=_fixed_scorer(table))
    ch, tr = select_citations(None, tok, "C", cands, q, 1.0, lm_norm="sum", **kw)
    assert ch == [cands[0]]                                 # sum：PMI 38 vs 結束 9 → 長候選勝
    assert tr[0]["opts"][cands[0]] == [-2.0, -40.0, round(1.0 * __import__("math").log(0.5), 4), 10] and tr[0]["pick"] == cands[0]
    ch, tr = select_citations(None, tok, "C", cands, q, 1.0, lm_norm="mean", **kw)
    assert ch == [] and tr[0]["pick"] is None               # mean：候選 3.8／token vs 結束 4.5／token → 結束選項勝
    assert tr[0]["opts"][cands[0]][:2] == [-0.2, -4.0] and tr[0]["opts"]["E"][:2] == [-1.5, -6.0]


def test_select_citations_q_threshold_stop():
    tok = SpaceTok()
    cands = ["x", "y"]
    table = {("ctx", "x|"): -1.0, ("ctx", "y|"): -1.0, ("ctx", "E|"): -50.0,
             ("dom", "x|"): -9.0, ("dom", "y|"): -9.0, ("dom", "E|"): -9.0}
    q = {"x": 0.9, "y": 0.2}
    kw = dict(domain_prefix="D", open_tag="", close_tag="|", end_option="E", q_end=0.5, max_k=2, scorer=_fixed_scorer(table))
    assert select_citations(None, tok, "C", cands, q, 1.0, **kw)[0] == ["x", "y"]               # end_option：結束選項一直輸
    ch, tr = select_citations(None, tok, "C", cands, q, 1.0, stop_rule="q_threshold", **kw)
    assert ch == ["x"] and tr[-1]["pick"] is None                                              # y 的 q 0.2 < 0.5 → 停
    with pytest.raises(ValueError):
        select_citations(None, tok, "C", cands, q, 1.0, lm_norm="max", **kw)


def test_replay_q_threshold_is_prefix_of_path():
    sys.path.insert(0, str(ROOT / "scripts"))
    from summarize_t3 import END, replay_q_threshold
    tr = [{"opts": {"x": [0, 0, 0, 1], "y": [-1, 0, 0, 1], END: [-5, 0, 0, 1]}, "pick": "x"},
          {"opts": {"y": [0, 0, 0, 1], END: [-5, 0, 0, 1]}, "pick": "y"}]
    r = {"trace": tr, "chosen_ids": ["L@1/a1", "L@1/a2"], "q": {"x": 0.9, "y": 0.3}, "gold": ["L@1/a1"]}
    assert replay_q_threshold([r], 0.0)[0]["chosen_ids"] == ["L@1/a1", "L@1/a2"]       # q_end=0 → 與原路徑相同
    out = replay_q_threshold([r], 0.5)[0]
    assert out["chosen_ids"] == ["L@1/a1"] and out["n_not_in_gold"] == 0 and not out["parse_failure"]
