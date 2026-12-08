"""CC-9：掃描所有版本的施行條款 → configs/article_effective_overrides.yaml（草稿，使用者看過後定案）。

來源兩種：
  1. 施行條（registry.json 的 enact，由 kggse.enactment 解析）：
     - 基準日（「…外，自 <日期> 施行」）與版本表頭日期不同 → scope=version
     - 條文例外（「除第 N 條…自 <日期> 施行」）→ scope=article；
       條號後接「第 K 項」→ scope=paragraph（paragraphs 列出）；接附表／款／目／編號 → scope=subpart（不套用，只列出）
  2. 一般條文中的施行句（例：營造標準第 18 條第 4 項「第二項…之規定，自中華民國一百零四年七月三日施行」）：
     句中有「第 K 項」→ scope=paragraph（同一條）；「前項」→ 前一項；「本條」→ scope=article；其他 → scope=unclear（不套用）
只收日期晚於版本表頭日期（effective_from）的項目；更早的對綁定沒有作用（綁定取 max）。
綁定規則（kggse.labels.LawIndex.bind_ref）：版本 V 中某條（項）的施行日＝max(V.effective_from, 最具體的覆寫日)；
事故日早於它 → 改綁前一版本；沒有前一版本 → UNRESOLVED_NO_VERSION。PDF 沒有施行條款 → 假設表頭修正日即施行日。

用法：python scripts/make_article_effective_overrides.py [--status draft|final]
  status 預設沿用現有檔案（CC-12：使用者已審，status＝final；重新產生不會把它改回 draft）。
"""
from __future__ import annotations
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kggse.enactment import ACTION_RE, DATE_RE, _N, _num, date_to_iso  # noqa: E402

INTERIM = ROOT / "data" / "interim"
OUT = ROOT / "configs" / "article_effective_overrides.yaml"
PARA_RE = re.compile(rf"第(?P<p>{_N})項(?:至第(?P<q>{_N})項)?")
# 項之後接這些 → 只有項的一部分（附表、款、目）或附條件（「所定…者」）：不是整項 → subpart／conditional，不套用
SUBPART_AFTER = r"(附表|第\S{1,4}款|第\S{1,4}目|編號|所定|所列|中|已另定|另定)"


def paragraphs_after(clause: str, article: int, sub: int | None) -> list[int] | None:
    """施行條子句中「第<article>條(之<sub>)第K項（、第L項…）」→ [K, L…]；不是項層級 → None。"""
    for m in re.finditer(rf"第(?P<a>{_N})條(?:之(?P<s>{_N}))?", clause):
        if _num(m.group("a")) != article or ((_num(m.group("s")) if m.group("s") else None) != sub):
            continue
        rest = clause[m.end():]
        out, pos = [], 0
        while True:
            pm = PARA_RE.match(rest, pos)
            if not pm:
                break
            p = _num(pm.group("p"))
            q = _num(pm.group("q")) if pm.group("q") else p
            out += list(range(p, q + 1))
            pos = pm.end()
            if rest[pos:pos + 1] in ("、", "及") and rest[pos + 1:pos + 2] == "第":
                pos += 1
                continue
            break
        if out and not re.match(SUBPART_AFTER, rest[pos:pos + 6]):
            return out
        return None
    return None


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", choices=("draft", "final"), default=None)
    ap.add_argument("--force", action="store_true", help="覆寫 kg-v1 已登記的檔案（CC-23）")
    args = ap.parse_args()
    sys.path.insert(0, str(ROOT / "src"))
    from kggse.frozen_aux import guard_overwrite
    guard_overwrite([OUT], args.force)   # CC-23
    status = args.status
    if status is None and OUT.exists():
        import yaml as _y
        status = (_y.safe_load(OUT.read_text(encoding="utf-8")) or {}).get("status")
    status = status or "draft"
    reg = json.loads((INTERIM / "versions" / "registry.json").read_text(encoding="utf-8"))
    eff = {v["vid"]: v["effective_from"] for v in reg["versions"]}
    law_of = {v["vid"]: v["law"] for v in reg["versions"]}
    entries, no_clause = [], []
    for vid, e in sorted(reg["enact"].items()):
        if not e.get("found"):
            no_clause.append(vid)
        src = e.get("enact_article")
        b = e.get("base") or {}
        if b.get("kind") == "date" and b.get("date") and b["date"] > eff[vid]:
            entries.append({"law": law_of[vid], "version": vid, "scope": "version", "effective_from": b["date"],
                            "source_article": src, "applied": True, "clause": f"自{b.get('expr', '')}施行"})
        for k, a in sorted((e.get("article_dates") or {}).items()):
            if a["effective_from"] <= eff[vid]:
                continue
            ent = {"law": law_of[vid], "version": vid, "article": k, "effective_from": a["effective_from"],
                   "source_article": src, "clause": a["clause"][-120:]}
            if not a["partial"]:
                ent.update(scope="article", applied=True)
            else:
                art, _, sub = k[1:].partition("-")
                ps = paragraphs_after(a["clause"], int(art), int(sub) if sub else None)
                ent.update(scope="paragraph", paragraphs=ps, applied=True) if ps else ent.update(scope="subpart", applied=False)
            entries.append(ent)
    # 一般條文中的施行句
    for f in sorted((INTERIM / "laws").glob("*@*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        vid = d["version_id"]
        enact_key = (reg["enact"].get(vid) or {}).get("enact_article")
        for a in d["articles"]:
            if a.get("deleted") or a["key"] == enact_key:
                continue
            for p in a.get("paragraphs") or []:
                t = re.sub(r"\s+", "", p.get("text", ""))
                for am in ACTION_RE.finditer(t):
                    dm = DATE_RE.search(am.group(1))
                    if not dm:
                        continue
                    iso = date_to_iso(dm)
                    if not iso or iso <= eff[vid]:
                        continue
                    head = t[:am.start()]
                    ent = {"law": d["law"], "version": vid, "article": a["key"], "effective_from": iso,
                           "source_article": f"{a['key']}/p{p['num']}", "clause": (head + am.group(0))[-120:]}
                    pm = list(PARA_RE.finditer(head))
                    seg = re.split(r"[；。]", head)[-1]
                    if seg.rstrip("，,").endswith("者") or (pm and re.match(SUBPART_AFTER, head[pm[-1].end():pm[-1].end() + 6])):
                        ent.update(scope="conditional", applied=False)   # 例：「…勞工總人數在二百人至二百九十九人者，自…施行」
                    elif pm:
                        ps = []
                        for m in pm:
                            q = _num(m.group("q")) if m.group("q") else _num(m.group("p"))
                            ps += list(range(_num(m.group("p")), q + 1))
                        ent.update(scope="paragraph", paragraphs=sorted(set(ps)), applied=True)
                    elif "前項" in head and p["num"] > 1:
                        ent.update(scope="paragraph", paragraphs=[p["num"] - 1], applied=True)
                    elif "本條" in head:
                        ent.update(scope="article", applied=True)
                    else:
                        ent.update(scope="unclear", applied=False)
                    entries.append(ent)
    import yaml
    head = ("# CC-9 條文施行日覆寫（scripts/make_article_effective_overrides.py 自動產生；CC-12：使用者已審定，status: final）\n"
            "# scope: version（整個版本）／article（該條）／paragraph（該條的這些項）／subpart（附表、款、目或「所定…」：不套用）／conditional（「…者，自…施行」：不套用）／unclear（不套用）\n"
            "# applied: true 的項目在綁版本時生效：施行日＝max(版本表頭日期, 最具體的覆寫日)；事故日早於它 → 前一版本；沒有 → UNRESOLVED_NO_VERSION\n"
            "# PDF 沒有施行條款的版本：假設表頭修正日即施行日（下方 versions_without_enact_clause）\n"
            "# CC-12：subpart 與 conditional 不套用——附表、款、目層級與依事業規模分段施行的條款未納入版本判定（寫進資料卡）\n")
    body = {"status": status, "decided_by": "CC-12" if status == "final" else None, "n_entries": len(entries),
            "n_applied": sum(1 for x in entries if x["applied"]),
            "by_scope": {s: sum(1 for x in entries if x["scope"] == s) for s in ("version", "article", "paragraph", "subpart", "conditional", "unclear")},
            "entries": entries, "versions_without_enact_clause": no_clause}
    OUT.write_text(head + yaml.safe_dump(body, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8")
    print(json.dumps({k: body[k] for k in ("n_entries", "n_applied", "by_scope")}, ensure_ascii=False),
          "no_clause:", len(no_clause))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
