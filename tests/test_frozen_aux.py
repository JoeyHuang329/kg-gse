"""CC-23 kg-v1 快照與 CC-22 節點文字（合成資料）。"""
from pathlib import Path

import pytest

from kggse import frozen_aux as fa
from kggse.node_text import basis_text, label, part_text


def make_root(tmp: Path) -> Path:
    for f in fa.FILES:
        (tmp / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp / f).write_text(f"content {f}", encoding="utf-8")
    (tmp / "data/interim/alignment").mkdir(parents=True, exist_ok=True)
    (tmp / "data/interim/alignment/concepts.json").write_text("{}", encoding="utf-8")
    return tmp


def test_manifest_verify_and_detect_change(tmp_path):
    root = make_root(tmp_path)
    man = root / "data/interim/frozen_aux/kg-v1.SHA256SUMS"
    files = fa.write_manifest(root, man)
    assert "data/interim/alignment/concepts.json" in files
    assert fa.verify(root, man) == (len(files), [])
    with pytest.raises(SystemExit):
        fa.write_manifest(root, man)                       # 已固定 → 需要 force
    (root / "configs/law_classes.yaml").write_text("changed", encoding="utf-8")
    (root / "data/interim/alignment/extra.csv").write_text("x", encoding="utf-8")
    n, bad = fa.verify(root, man)
    assert any("law_classes" in b and "雜湊" in b for b in bad) and any("extra.csv" in b and "未登記" in b for b in bad)


def test_guard_overwrite(tmp_path):
    root = make_root(tmp_path)
    man = root / "data/interim/frozen_aux/kg-v1.SHA256SUMS"
    fa.guard_overwrite([root / "data/interim/kg/legal_nodes.jsonl"], root=root, manifest=man)   # 未登記前不擋
    fa.write_manifest(root, man)
    for target in (root / "data/interim/kg/legal_nodes.jsonl", root / "data/interim/alignment"):
        with pytest.raises(SystemExit):
            fa.guard_overwrite([target], root=root, manifest=man)
        fa.guard_overwrite([target], force=True, root=root, manifest=man)
    fa.guard_overwrite([root / "data/interim/kg/kg_stats.md"], root=root, manifest=man)       # 未登記的檔可寫


def test_node_text_labels_and_basis_text():
    art = {"node_id": "L@1/a6", "type": "Article", "law": "職業安全衛生法", "key": "a6", "chapter": "第二章 安全衛生設施", "text": "…"}
    N = {"L@1/a6": art,
         "L@1/a6/p1": {"node_id": "L@1/a6/p1", "law": "職業安全衛生法", "text": "雇主對下列事項應有必要措施："},
         "L@1/a6/p1/s5": {"node_id": "L@1/a6/p1/s5", "law": "職業安全衛生法", "text": "五、防止墜落。"}}
    assert label("L@1/a6/p1/s5", art) == "第6條第1項第5款"
    assert label("L@1/a11-1/p2", {"key": "a11-1"}) == "第11條之1第2項"
    t = basis_text("L@1/a6/p1/s5", N, {})
    assert t.startswith("職業安全衛生法|第二章 安全衛生設施|第6條第1項第5款:") and "雇主對下列事項" in t and "防止墜落" in t   # NFKC：｜→|
    assert part_text("L@1/a6/p1", N) == "職業安全衛生法|第6條第1項:雇主對下列事項應有必要措施:"
