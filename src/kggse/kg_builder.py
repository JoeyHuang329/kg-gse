"""法規知識圖譜建構（P2；schema 見 docs/plans/15 §4）。純函式，不讀寫檔案（stages/build_kg.py 負責 I/O）。

輸入：版本 JSON（parse_laws）、附表 JSON、VersionRegistry（含條文層級施行日）、concept 對照、版本對齊列、母法款別表、校正表、設定。
輸出：nodes（list[dict]）、edges（list[dict]）、unresolved（解析不到的連結，**不連邊**）、stats。

節點 type：Law／LawVersion／Article／Paragraph／Subparagraph／Item／Concept／BasisCategory／Term／NumericConstraint／
Formula／Variable／Appendix／AppendixRow／Exception／Table。
**不建** BASIS_CATEGORY、CO_CITED、BASIS_OF 邊（只能用 train 統計，P5 之後；洩漏測試會檢查）。

約定
- BasisCategory：職安法第 6 條第 1 項各款。ID 與條文切分的「款」相同（`<版本 ID>/a6/p1/s<k>`），所以這些款只輸出一個節點，
  type=BasisCategory、level=subparagraph（不再另出 Subparagraph 節點）。
- 用詞（R4-13）：Term 屬於定義它的那一版（`<版本 ID>/term:<詞>`）；USES_TERM 只在同一版本內；跨法規同詞只建 USES_TERM_CANDIDATE
  （不進 text_with_context）；版本沒有定義條、別的版本有 → 不跨版本套用，只在 LawVersion 打 DEFINITIONS_IN_OTHER_VERSION_ONLY。
- 校正（R4-14）：節點 `text` 是 PDF 原文；`text_norm` 是校正版；有差異才打 SOURCE_CORRECTED。
- REFERS_TO：src＝條（`src_paragraph` 記項）；dst＝目標條，或目標項（`dst_article` 一律記條）。external 解析到「來源條（項）施行日當時
  有效」的目標法規版本（CC-18c：施行日依 configs/article_effective_overrides.yaml，與 CC-9 一致；目標版本也要已施行）；解析不到 → unresolved（原因碼見 UNRESOLVED_REASONS），不連邊。
- CITES_APPENDIX：附表檔名沒有版本 → 綁最新版本（R4-3）；舊版本引用時邊上標 APPENDIX_VERSION_ASSUMED；條文引用但沒有附表檔 → 建 Appendix 節點並標
  APPENDIX_FILE_MISSING（R4-12）。
"""
from __future__ import annotations
import re
from collections import Counter, defaultdict
from dataclasses import asdict

from .basis_category import PARENT_LAW, ARTICLE_KEY, PARAGRAPH_NUM
from .enactment import article_effective
from .law_kg import (extract_numbers, extract_definitions, extract_formulas, extract_refs, extract_exceptions)
from .text_corrections import apply_corrections
from .textnorm import norm_compat
from .versions import VersionRegistry

UNRESOLVED_REASONS = {
    "EXTERNAL_LAW_NOT_IN_CORPUS": "目標法規不在語料（例：勞動基準法、規費法）或「同法」指代不明",
    "NO_TARGET_VERSION_AT_DATE": "目標法規在來源版本施行日當時沒有有效版本（缺版本或日期早於最早版本）",
    "TARGET_ARTICLE_MISSING": "目標版本沒有該條",
    "NO_PREVIOUS_PARAGRAPH": "「前項」之前沒有項",
    "NO_PREVIOUS_ARTICLE": "「前條」之前沒有條",
    "NO_DELEGATION_SENTENCE": "第 1 條沒有「…訂定」句",
    "DETAIL_NOT_FOUND": "承接或指明的項／款在目標版本不存在（不亂連）",
    "RANGE_TOO_LONG": "條／項／款範圍超過展開上限（range_max_articles）：只連兩端點",
    "RANGE_INVALID": "範圍終點在起點之前",
    "OLD_NAME_RENUMBER_CHECK": "引用的是改名前的舊法名（別名旗標 RENUMBER_CHECK）：舊條號與現行條號是否等價是法律判斷，不自動連",
}
HEADER_UNITS = {"ppm": ("ppm", 1.0), "mg/m3": ("mass_conc", 1.0), "mg/m³": ("mass_conc", 1.0), "f/cc": ("fiber_conc", 1.0),
                "公斤": ("mass", 1.0), "公噸": ("mass", 1000.0), "kg": ("mass", 1.0)}
_ANY_APPX_RE = re.compile(r"(?:附表|附圖|附件)(?:[0-9]+|[一二三四五六七八九十百零〇]+)?(?:之(?:[0-9]+|[一二三四五六七八九十]+))?")


def art_key_label(a: dict) -> str:
    return f"第{a['article']}" + (f"-{a['article_sub']}" if a.get("article_sub") else "") + "條"


def ctx_snippet(text: str, at: int, raw: str, n: int = 40) -> str:
    """關鍵字（raw）前後各 n 字，關鍵字以【】標出（抽查清單用）。"""
    return text[max(0, at - n):at] + "【" + text[at:at + len(raw)] + "】" + text[at + len(raw):at + len(raw) + n]


def _flat_ws(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def _full_text(p: dict) -> str:
    return (p.get("text", "") + "".join(_full_text(c) for c in p.get("children", []))).strip()


def num_node_id(n) -> str:
    return f"num:{n.dim}{n.op}{round(n.value, 6)}"


class KGBuilder:
    def __init__(self, versions: dict[str, dict], registry: VersionRegistry, appendices: list[dict] | None = None,
                 concepts: dict[str, dict[str, str]] | None = None, align_pairs: list[dict] | None = None,
                 basis: dict | None = None, corrections: list[dict] | None = None, aliases: dict | None = None,
                 law_classes: dict[str, str] | None = None, as_of: str = "2026-11-29", scope_start: str = "2014-07-03",
                 context_max_chars: int = 1800, table_summary_rows: int = 3, table_summary_chars: int = 400,
                 range_max_articles: int = 60, effective_overrides: dict | None = None):
        self.V = versions
        # CC-9／CC-18c：施行日覆寫（labels.load_effective_overrides 的格式：vid → {version, articles, paragraphs}）
        self.eff_ovr = effective_overrides or {}
        self.reg = registry
        self.app = appendices or []
        self.concepts = concepts or {}
        self.align_pairs = align_pairs or []
        self.basis = basis
        self.corr = corrections or []
        self.law_classes = law_classes or {}
        self.as_of, self.scope_start = as_of, scope_start
        self.cap, self.tbl_rows, self.tbl_chars = context_max_chars, table_summary_rows, table_summary_chars
        self.range_max = range_max_articles               # 「第 X 條至第 Y 條」展開上限；超過 → RANGE_TOO_LONG（只連兩端點，不展開）
        self._kids: dict[str, list[int]] = defaultdict(list)    # 條／項節點 → 其下項／款的編號
        ents = (aliases or {}).get("entries", {})
        self.alias_to_canon = {a: e["canonical"] for a, e in ents.items() if not e["canonical"].startswith("<")}
        self.alias_flags = {a: set(e.get("flags", [])) for a, e in ents.items()}
        laws = {v["law"] for v in versions.values()}
        self.known = set(self.alias_to_canon) | laws
        self.known.discard("本法")
        self.nodes: dict[str, dict] = {}
        self.edges: dict[tuple, dict] = {}
        self.unresolved: list[dict] = []
        self.stats: dict = defaultdict(Counter)
        self._arts: dict[str, dict[str, dict]] = {}       # vid → key → article dict
        self._para_ids: dict[str, set[str]] = {}          # vid → 所有 paragraph node_id
        self._terms: dict[str, dict[str, str]] = {}       # vid → {term: term_node_id}
        self._term_defn: dict[str, dict[str, str]] = {}
        self._corrected: dict[str, dict[str, dict]] = {}  # vid → key → apply_corrections 結果
        self._appendix_by_law: dict[tuple[str, str], dict] = {}
        self._latest: dict[str, str] = {}
        self._pending_lookups: list[tuple[str, str, str, str]] = []

    # ------------------------------------------------------------------ 低階
    def add_node(self, nid: str, ntype: str, **attrs) -> dict:
        if nid in self.nodes:
            self.nodes[nid].update({k: v for k, v in attrs.items() if v is not None and k not in self.nodes[nid]})
            return self.nodes[nid]
        n = {"node_id": nid, "type": ntype, **attrs}
        self.nodes[nid] = n
        return n

    def add_edge(self, src: str, dst: str, rel: str, **attrs) -> None:
        k = (src, dst, rel)
        if k in self.edges:
            e = self.edges[k]
            e["count"] = e.get("count", 1) + 1
            if attrs.get("via") and attrs["via"] != e.get("via") and attrs["via"] not in e.get("vias", []):
                e.setdefault("vias", [e.get("via")]).append(attrs["via"])      # 同一條邊由不同機制（direct／carried／RANGE／relative）產生
            if attrs.get("src_paragraph") and attrs["src_paragraph"] not in e.get("src_paragraphs", []):
                e.setdefault("src_paragraphs", [e.get("src_paragraph")]).append(attrs["src_paragraph"])
            return
        self.edges[k] = {"src": src, "dst": dst, "rel": rel, **attrs}

    def add_unresolved(self, **d) -> None:
        self.unresolved.append(d)
        self.stats["unresolved"][f"{d['rel']}:{d['reason']}"] += 1

    def canon_law(self, name: str | None) -> str | None:
        return self.alias_to_canon.get(name, name) if name else None

    # ------------------------------------------------------------------ 主流程
    def build(self) -> None:
        self._index()
        self._laws_and_versions()
        for vid in sorted(self.V):
            self._version_structure(vid)
        self._terms_pass()
        self._appendices_pass()
        for vid in sorted(self.V):
            self._refs_and_appendix_links(vid)
        for vnid, law, token, vid in self._pending_lookups:          # 變數說明「如附表」→ LOOKUP_IN
            aid2, attrs = self._appendix_target(law, token, vid)
            if aid2:
                self.add_edge(vnid, aid2, "LOOKUP_IN", token=token, **attrs)
            else:
                self.add_unresolved(rel="LOOKUP_IN", src=vnid, reason="TARGET_ARTICLE_MISSING", target_text=token)
        self._delegation_pass()
        self._concept_and_version_edges()
        self._contexts()
        self._stats()

    def _index(self) -> None:
        for vid, d in self.V.items():
            self._arts[vid] = {a["key"]: a for a in d["articles"]}
            self._corrected[vid] = {a["key"]: apply_corrections(vid, a, self.corr) for a in d["articles"]}
        for v in self.reg.versions():
            cur = self._latest.get(v.law)
            if cur is None or v.effective_from > cur:
                self._latest[v.law] = v.effective_from
        for ap in self.app:
            if ap.get("appendix_id"):
                self._appendix_by_law[(ap["law"], ap["appendix_no"])] = ap

    # ------------------------------------------------------------------ Law / LawVersion
    def _laws_and_versions(self) -> None:
        by_law: dict[str, list[str]] = defaultdict(list)
        for vid, d in self.V.items():
            by_law[d["law"]].append(vid)
        for law, vids in by_law.items():
            names = sorted({a for a, c in self.alias_to_canon.items() if c == law and a != law})
            self.add_node(law, "Law", name=law, law_class=self.law_classes.get(law), aliases=names, n_versions=len(vids))
        for vid, d in self.V.items():
            vi = self.reg.get(vid)
            lo, hi = self.reg.interval(vi) if vi else (d["effective_from"], None)
            flags = set(d.get("flags", [])) | set(vi.flags if vi else ())
            enact = self.reg.enact.get(vid, {})
            self.add_node(vid, "LawVersion", level="law_version", law=d["law"], version=vid, valid_from=lo, valid_to=hi,
                          effective_from_source=d.get("effective_from_source"), amended_on=d.get("amended_on"),
                          promulgated_on=d.get("promulgated_on"), law_name_at_version=d.get("law_name_at_version"),
                          parent_law=d.get("parent_law"), source_file=d.get("source_file"), source_sha256=d.get("source_sha256"),
                          n_articles=len(d["articles"]), in_scope=(vi is not None and self.reg.in_scope(vi, self.scope_start)),
                          n_articles_not_yet_effective=enact.get("n_not_yet_effective", 0), flags=sorted(flags))
            self.add_edge(d["law"], vid, "HAS_PART")

    # ------------------------------------------------------------------ 條／項／款／目、表格、數值、公式、但書
    def _version_structure(self, vid: str) -> None:
        d = self.V[vid]
        law = d["law"]
        vn = self.nodes[vid]
        enact = self.reg.enact.get(vid, {})
        is_parent = law == PARENT_LAW
        pids = self._para_ids.setdefault(vid, set())
        for a in d["articles"]:
            aid = a["node_id"] if a.get("node_id") else f"{vid}/{a['key']}"
            cor = self._corrected[vid][a["key"]]
            flags = set(a.get("flags", []))
            if cor["applied"]:
                flags.add("SOURCE_CORRECTED")
            eff = article_effective(enact, a["key"], d["effective_from"], self.as_of)
            if eff["not_yet_effective"]:
                flags.add("NOT_YET_EFFECTIVE")
            if eff["partial"]:
                flags.add("EFFECTIVE_PARTIAL_SCOPE")
            if a.get("deleted"):
                flags.add("DELETED")
            cmap = self.concepts.get(vid, {})
            node = self.add_node(
                aid, "Article", level="article", law=law, version=vid, valid_from=vn["valid_from"], valid_to=vn["valid_to"],
                article=a["article"], article_sub=a.get("article_sub"), key=a["key"], chapter=a.get("chapter"),
                text=a["text"], text_norm=cor["text_norm"], deleted=bool(a.get("deleted")),
                concept_id=cmap.get(a["key"]), effective_from=eff["effective_from"], effective_from_source=eff["source"],
                effective_clause=eff["clause"] or None,
                tables=[{"markdown": t["markdown"]} for t in cor["tables_norm"]],
                flags=sorted(flags), source_sha256=d.get("source_sha256"), page=a.get("page"))
            node["_flat_norm"] = cor["text_flat_norm"]
            node["_tables_norm"] = cor["tables_norm"]
            self.add_edge(vid, aid, "HAS_PART")
            self.stats["corrections"]["applied"] += len(cor["applied"])
            if a.get("deleted"):
                continue
            # 項／款／目
            for p in a.get("paragraphs", []):
                self._para_tree(aid, a, p, 0, cor, is_parent, vid, pids)
            # 但書（項層級：項全文＝項＋其款目）
            for p in a.get("paragraphs", []):
                pid = f"{aid}/{p['id']}"
                for k, cond in enumerate(extract_exceptions(re.sub(r"\s+", "", _full_text(p)))):
                    eid = f"{pid}/exc{k}"
                    self.add_node(eid, "Exception", law=law, version=vid, text=cond)
                    self.add_edge(pid, eid, "HAS_EXCEPTION")
            if not a.get("paragraphs"):
                for k, cond in enumerate(extract_exceptions(re.sub(r"\s+", "", cor["text_flat_norm"]))):
                    eid = f"{aid}/exc{k}"
                    self.add_node(eid, "Exception", law=law, version=vid, text=cond)
                    self.add_edge(aid, eid, "HAS_EXCEPTION")
            # 表格
            for k, t in enumerate(cor["tables_norm"]):
                tid = f"{aid}/table{k}"
                rows = t.get("rows", [])
                self.add_node(tid, "Table", level="table", law=law, version=vid,
                              markdown=t.get("markdown", ""), n_rows=max(0, len(rows) - 1), header=rows[0] if rows else [],
                              flags=list(t.get("flags", [])))
                self.add_edge(aid, tid, "HAS_TABLE")
                for n in extract_numbers(t.get("markdown", "").replace("|", " ")):
                    nid = self._num_node(n)
                    self.add_edge(tid, nid, "HAS_THRESHOLD", raw=n.raw)
            # 公式
            self._formulas(aid, a, vid, law, cor["text_flat_norm"])

    def _para_tree(self, aid, a, p, depth, cor, is_parent, vid, pids, prefix="") -> None:
        nid = f"{aid}/{p['id']}"
        text = p["text"]
        tn = cor["paragraph_norm"].get(p["id"], text)
        fl = ["SOURCE_CORRECTED"] if tn != text else []
        d = self.V[vid]
        vn = self.nodes[vid]
        ntype = ["Paragraph", "Subparagraph", "Item"][min(depth, 2)]
        extra = {}
        if is_parent and a["key"] == ARTICLE_KEY and depth == 1 and p["id"].startswith(f"p{PARAGRAPH_NUM}/"):
            ntype = "BasisCategory"
            extra = {"basis_of": f"{aid}/p{PARAGRAPH_NUM}", "law_name_at_version": d.get("law_name_at_version")}
        self.add_node(nid, ntype, level=["paragraph", "subparagraph", "item"][min(depth, 2)], law=d["law"], version=vid,
                      valid_from=vn["valid_from"], valid_to=vn["valid_to"], article=a["article"], num=p["num"],
                      text=text, text_norm=tn, flags=fl + list(p.get("flags", [])), **extra)
        if depth == 0:
            pids.add(nid)
        parent = aid if depth == 0 else f"{aid}/{p['id'].rsplit('/', 1)[0]}"
        self.add_edge(parent, nid, "HAS_PART")
        if depth <= 1:
            self._kids[parent].append(p["num"])
        for n in extract_numbers(tn):
            self.add_edge(nid, self._num_node(n), "HAS_THRESHOLD", raw=n.raw)
        for c in p.get("children", []):
            self._para_tree(aid, a, c, depth + 1, cor, is_parent, vid, pids)

    def _num_node(self, n) -> str:
        nid = num_node_id(n)
        node = self.add_node(nid, "NumericConstraint", dim=n.dim, op=n.op, value=round(n.value, 6), unit_si=n.dim, n_edges=0)
        node["n_edges"] = node.get("n_edges", 0) + 1
        return nid

    def _formulas(self, aid: str, a: dict, vid: str, law: str, flat: str) -> None:
        fs = extract_formulas(flat)
        k = 0
        for f in fs:
            if f.expr == "<未偵測到算式行>":
                self.stats["formula"]["placeholder_skipped"] += 1
                continue
            stacked = "[STACKED_FRACTION]" in f.expr
            expr = f.expr.replace("[STACKED_FRACTION]", "").strip()
            fid = f"{aid}/formula{k}"
            k += 1
            fl = ["STACKED_FRACTION"] if stacked else []
            if (set(a.get("flags", [])) & {"LAYOUT_NOTICE", "HAS_FORMULA_ART"}) or re.search(r"[│┌└┐┘├┤〔]|因條文排版", expr + flat[:60]):
                fl.append("LAYOUT_UNRELIABLE")     # 條文排版無法完整呈現／框線字元畫的根號分數：算式抽取不可信，需人工對照
            self.add_node(fid, "Formula", law=law, version=vid, expr=expr, flags=fl)
            self.add_edge(aid, fid, "HAS_FORMULA")
            for sym, desc in f.variables.items():
                # 變數節點：同一條中同符號、同說明共用一個節點；同符號但說明不同（例：移動式起重機 §13 的 A）→ 另開 `#2`
                vnid = f"{aid}/var:{sym}"
                n = 1
                while vnid in self.nodes and self.nodes[vnid]["description"] != desc:
                    n += 1
                    vnid = f"{aid}/var:{sym}#{n}"
                self.add_node(vnid, "Variable", law=law, version=vid, symbol=sym, description=desc)
                self.add_edge(vnid, fid, "VARIABLE_OF")
                if sym in f.lookups:
                    self._pending_lookups.append((vnid, law, f.lookups[sym], vid))
        self.stats["formula"]["nodes"] += k

    # ------------------------------------------------------------------ 用詞（R4-13）
    def _terms_pass(self) -> None:
        defined_by_law: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))   # law → term → [term node ids]
        for vid, d in self.V.items():
            terms: dict[str, str] = {}
            for a in d["articles"]:
                if a.get("deleted"):
                    continue
                aid = f"{vid}/{a['key']}"
                for t, defn in extract_definitions(self._corrected[vid][a["key"]]["text_flat_norm"]):
                    if len(t) < 2 or t in terms:
                        if t in terms:
                            self.stats["terms"]["duplicate_term_in_version"] += 1
                        continue
                    tid = f"{vid}/term:{t}"
                    self.add_node(tid, "Term", law=d["law"], version=vid, term=t, definition=defn, defined_in=aid)
                    self.add_edge(aid, tid, "DEFINES")
                    terms[t] = tid
                    self._term_defn.setdefault(vid, {})[t] = defn
                    defined_by_law[d["law"]][t].append(vid)
            self._terms[vid] = terms
        # 同版本內 USES_TERM
        self._uses: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))   # vid → article key → [term]
        for vid, d in self.V.items():
            terms = self._terms.get(vid, {})
            for a in d["articles"]:
                if a.get("deleted"):
                    continue
                aid = f"{vid}/{a['key']}"
                flat = self._corrected[vid][a["key"]]["text_flat_norm"]
                body = re.sub(r"\s+", "", flat)
                for t, tid in terms.items():
                    if self.nodes[tid]["defined_in"] == aid:
                        continue
                    if t in body:
                        self.add_edge(aid, tid, "USES_TERM")
                        self._uses[vid][a["key"]].append(t)
        # R4-13：本版沒有定義條、其他版本有 → 不跨版本，標記
        for law, vids in ((l, [v for v in self.V if self.V[v]["law"] == l]) for l in {d["law"] for d in self.V.values()}):
            have = [v for v in vids if self._terms.get(v)]
            if have:
                for v in vids:
                    if not self._terms.get(v):
                        fl = self.nodes[v]["flags"]
                        if "DEFINITIONS_IN_OTHER_VERSION_ONLY" not in fl:
                            fl.append("DEFINITIONS_IN_OTHER_VERSION_ONLY")
                        self.stats["terms"]["versions_without_definitions_but_other_has"] += 1
        # 跨法規候選：只建 USES_TERM_CANDIDATE
        by_term: dict[str, list[tuple[str, str]]] = defaultdict(list)   # term → [(law, vid)]
        for vid, terms in self._terms.items():
            for t in terms:
                by_term[t].append((self.V[vid]["law"], vid))
        for vid, d in self.V.items():
            own = self._terms.get(vid, {})
            cand_terms: dict[str, list[str]] = {}
            for t, lst in by_term.items():
                if t in own:
                    continue
                picks = self._pick_term_versions(lst, d["law"], d["effective_from"])
                if picks:
                    cand_terms[t] = picks
            for a in d["articles"]:
                if a.get("deleted"):
                    continue
                body = re.sub(r"\s+", "", self._corrected[vid][a["key"]]["text_flat_norm"])
                aid = f"{vid}/{a['key']}"
                for t, tvids in cand_terms.items():
                    if t in body:
                        for tvid in tvids:
                            self.add_edge(aid, f"{tvid}/term:{t}", "USES_TERM_CANDIDATE")

    def _pick_term_versions(self, lst: list[tuple[str, str]], src_law: str, date: str) -> list[str]:
        """候選詞：來源法規以外的法規中、在 date 當時有效的版本所定義的詞（R4-13：只建 CANDIDATE，不進 text_with_context）。"""
        out = []
        for law, vid in sorted(lst):
            if law == src_law:
                continue
            v = self.reg.version_at(law, date)
            if v is not None and v.vid == vid:
                out.append(vid)
        return out

    # ------------------------------------------------------------------ 附表
    def _appendices_pass(self) -> None:
        for ap in self.app:
            aid = ap.get("appendix_id")
            if not aid:
                self.stats["appendix"]["no_law_version"] += 1
                continue
            keep_md = ap["kind"] in ("lookup", "threshold", "list", "classification")
            md = "\n\n".join(t["markdown"] for t in ap.get("tables", []))
            self.add_node(aid, "Appendix", level="appendix_table", law=ap["law"], version=ap.get("bound_version"),
                          appendix_no=ap["appendix_no"], title=ap["title"], kind=ap["kind"], kind_basis=ap.get("kind_basis"),
                          n_tables=ap["n_tables"], n_pages=ap["n_pages"], scanned=ap.get("scanned"),
                          markdown=(md[:4000] + ("…" if len(md) > 4000 else "")) if keep_md else None,
                          flags=sorted(set(ap.get("flags", []))), file=ap["file"], source_sha256=ap.get("source_sha256"))
            if ap.get("bound_version") in self.nodes:
                self.add_edge(ap["bound_version"], aid, "HAS_PART", assumed_latest=True)
            if ap["kind"] in ("list", "threshold"):
                self._appendix_rows(ap, aid)

    def _appendix_rows(self, ap: dict, aid: str) -> None:
        k = 0
        for ti, t in enumerate(ap.get("tables", [])):
            rows = t["rows"]
            nh = 0
            for r in rows[:3]:
                if any(re.fullmatch(r"\d+(?:\.\d+)?", (c or "").strip()) for c in r):
                    break
                nh += 1
            if ti == 0:
                nh = max(nh, 1)
            header = [" ".join(((rows[i][j] or "").replace("\n", "") for i in range(nh) if j < len(rows[i]))).strip()
                      for j in range(max((len(r) for r in rows), default=0))]
            for r in rows[nh:]:
                cells = [re.sub(r"\s+", " ", (c or "").replace("\n", "")).strip() for c in r]
                if not any(cells):
                    continue
                rid = f"{aid}/row{k}"
                k += 1
                self.add_node(rid, "AppendixRow", law=ap["law"], version=ap.get("bound_version"), appendix=aid, table=ti,
                              cells=cells, text=" | ".join(c for c in cells if c), columns=header)
                self.add_edge(aid, rid, "HAS_PART")
                if ap["kind"] == "threshold":
                    for j, c in enumerate(cells):
                        if j >= len(header) or not re.fullmatch(r"\d+(?:\.\d+)?", c):
                            continue
                        hu = next(((u, HEADER_UNITS[u]) for u in HEADER_UNITS if u in header[j].replace(" ", "").lower()), None)
                        if hu:
                            from .law_kg import NumericConstraint
                            n = NumericConstraint(value=float(c) * hu[1][1], unit=hu[0], dim=hu[1][0], op="=", raw=f"{c}{hu[0]}")
                            self.add_edge(rid, self._num_node(n), "HAS_THRESHOLD", raw=n.raw, column=header[j])
        self.stats["appendix"]["rows"] += k

    def _appendix_target(self, law: str, token: str, src_vid: str) -> tuple[str, dict]:
        """附表 token → Appendix 節點 ID（必要時建 APPENDIX_FILE_MISSING 節點）與邊屬性。"""
        latest = self._latest.get(law)
        attrs: dict = {}
        if latest is None:
            return "", {}
        lv = f"{law}@{latest}"
        ap = self._appendix_by_law.get((law, token))
        if ap is None:
            # 條文引用但沒有附表檔（R4-12：不補下載）→ 建節點並標 APPENDIX_FILE_MISSING
            aid = f"{lv}/appendix/{token}"
            self.add_node(aid, "Appendix", level="appendix_table", law=law, version=lv, appendix_no=token, title=None,
                          kind="missing", flags=["APPENDIX_FILE_MISSING"])
            attrs["file_missing"] = True
        else:
            aid = ap["appendix_id"]
        if src_vid != lv:
            attrs["flags"] = ["APPENDIX_VERSION_ASSUMED"]
        return aid, attrs

    # ------------------------------------------------------------------ REFERS_TO / CITES_APPENDIX
    def _refs_and_appendix_links(self, vid: str) -> None:
        d = self.V[vid]
        law = d["law"]
        keys = [a["key"] for a in d["articles"]]
        for ai, a in enumerate(d["articles"]):
            if a.get("deleted"):
                continue
            aid = f"{vid}/{a['key']}"
            cor = self._corrected[vid][a["key"]]
            paras = a.get("paragraphs") or []
            units = [(f"p{p['num']}", p["num"], re.sub(r"\s+", "", _full_text(p))) for p in paras] or [(None, None, re.sub(r"\s+", "", cor["text_flat_norm"]))]
            for pid, pnum, ptxt in units:
                for r in extract_refs(ptxt, self_law=law, parent_law=d.get("parent_law"), known_laws=self.known):
                    if r["kind"] == "appendix" or r.get("range_end"):      # 範圍的終點已由起點展開
                        continue
                    r["ctx"] = ctx_snippet(ptxt, r["at"], r["raw"])
                    self._resolve_ref(vid, d, aid, a, ai, keys, pid, pnum, r)
            # 附表
            toks = a.get("appendix_tokens")
            if toks is None:
                toks = sorted({m.group(0) for m in _ANY_APPX_RE.finditer(cor["text_flat_norm"])})
            for tok in toks:
                aid2, attrs = self._appendix_target(law, tok, vid)
                if aid2:
                    self.add_edge(aid, aid2, "CITES_APPENDIX", token=tok, **attrs)

    # ---- 細項（項／款）與範圍
    def _finest(self, tid: str, para: int | None, kuan: int | None, strict: bool = False):
        """條 tid 之下「最細的存在節點」。回傳 (dst, extra)；strict（承接的裸項／款）且要求的結構不存在 → 回傳 None。
        只寫款、沒寫項：條只有一項時用該項，否則停在條（不猜是哪一項）。"""
        paras = sorted(self._kids.get(tid, []))
        if para is None and kuan is not None and len(paras) == 1:
            para = paras[0]
        if para is None:
            if kuan is not None:
                return None if strict else (tid, {"kuan_missing": kuan})
            return tid, {}
        pn = f"{tid}/p{para}"
        if pn not in self.nodes:
            return None if strict else (tid, {"paragraph_missing": para})
        if kuan is None:
            return pn, {"dst_article": tid}
        sn = f"{pn}/s{kuan}"
        if sn in self.nodes:
            return sn, {"dst_article": tid}
        return None if strict else (pn, {"dst_article": tid, "kuan_missing": kuan})

    def _detail_targets(self, tid: str, r: dict, strict: bool):
        """(targets, rng, too_long)：targets＝[(dst, extra)]；項／款範圍（第 P 項至第 Q 項、第 K 款至第 L 款）依該版本實際存在的節點展開。"""
        P, K, Pt, Kt = r.get("paragraph"), r.get("kuan"), r.get("paragraph_to"), r.get("kuan_to")
        if P is not None and Pt is not None:
            nums = [n for n in sorted(self._kids.get(tid, [])) if P <= n <= Pt]
            if not nums and not strict:
                return [(tid, {"paragraph_missing": P, "paragraph_to": Pt})], True, False
            if len(nums) > self.range_max:
                return [(f"{tid}/p{nums[0]}", {"dst_article": tid}), (f"{tid}/p{nums[-1]}", {"dst_article": tid})], True, True
            return [(f"{tid}/p{n}", {"dst_article": tid}) for n in nums], True, False
        if K is not None and Kt is not None:
            paras = sorted(self._kids.get(tid, []))
            pp = P if P is not None else (paras[0] if len(paras) == 1 else None)
            pn = f"{tid}/p{pp}" if pp is not None else None
            nums = [n for n in sorted(self._kids.get(pn, [])) if K <= n <= Kt] if pn else []
            if not nums and not strict:      # 款範圍落不到任何存在的款（或條有多項、沒寫是哪一項）：停在存在的最細節點並標記，承接的款則 unresolved
                return [(pn if pn and pn in self.nodes else tid, {"dst_article": tid, "kuan_missing": K, "kuan_to": Kt})], True, False
            if len(nums) > self.range_max:
                return [(f"{pn}/s{nums[0]}", {"dst_article": tid}), (f"{pn}/s{nums[-1]}", {"dst_article": tid})], True, True
            return [(f"{pn}/s{n}", {"dst_article": tid}) for n in nums], True, False
        f = self._finest(tid, P, K, strict)
        return ([f] if f else []), False, False

    def _range_keys(self, tvid: str, key: str, rt, end_override: str | None = None):
        """條範圍起訖 key → (keys, reason)。依該版本條序，含「之一」條與已刪除條。"""
        order = [a["key"] for a in self.V[tvid]["articles"]]
        end = end_override or (f"a{rt['article']}" + (f"-{rt['sub']}" if rt.get("sub") else ""))
        if key not in order or end not in order:
            return None, "TARGET_ARTICLE_MISSING", (end if key in order else key)
        i, j = order.index(key), order.index(end)
        if j < i:
            return None, "RANGE_INVALID", end
        return order[i:j + 1], None, end

    def _resolve_ref(self, vid, d, aid, a, ai, keys, pid, pnum, r) -> None:
        kind = r["kind"]
        detail = bool(r.get("detail"))
        mode = ("relative" if kind == "relative" else "RANGE" if (r.get("range_to") or r.get("paragraph_to") or r.get("kuan_to"))
                else "carried" if (r.get("carried") or detail) else "direct")
        base = dict(rel="REFERS_TO", src=aid, src_paragraph=pid, ref_kind=kind, prefix=r.get("via"), mode=mode, src_key=a["key"],
                    raw=r.get("raw"), ctx=r.get("ctx"))
        ea = dict(raw=r.get("raw"), ctx=r.get("ctx"))
        if kind == "relative":
            tgt = r["target"]
            P, K = r.get("paragraph"), r.get("kuan")
            if tgt == "本條":
                if P is None and K is None:
                    self.stats["REFERS_TO"]["self_skipped"] += 1
                    return
                tds, _, _ = self._detail_targets(aid, r, detail)
                if not tds:
                    self.add_unresolved(**base, reason="DETAIL_NOT_FOUND", target_text=r.get("raw"))
                for dst, ex in tds:
                    if dst == f"{aid}/{pid}":
                        self.stats["REFERS_TO"]["self_skipped"] += 1
                        continue
                    self._link(aid, dst, pid, kind, "relative", tgt, **ea, **ex)
                return
            if tgt == "前條":
                if ai == 0:
                    self.add_unresolved(**base, reason="NO_PREVIOUS_ARTICLE", target_text=tgt)
                    return
                tid = f"{vid}/{keys[ai - 1]}"
                tds, _, _ = self._detail_targets(tid, r, detail)
                if not tds:
                    self.add_unresolved(**base, reason="DETAIL_NOT_FOUND", target_text=r.get("raw"))
                for dst, ex in tds:
                    if self._arts[vid][keys[ai - 1]].get("deleted"):
                        ex = {**ex, "target_deleted": True}
                    self._link(aid, dst, pid, kind, "relative", tgt, **ea, **ex)
                return
            m = {"前項": 1, "前二項": 2, "前三項": 3}.get(tgt)
            if m is None or pnum is None:
                self.add_unresolved(**base, reason="NO_PREVIOUS_PARAGRAPH", target_text=tgt)
                return
            got = False
            for k in range(1, m + 1):
                tp = pnum - k
                if tp < 1 or f"{aid}/p{tp}" not in self.nodes:
                    continue
                tds, _, _ = self._detail_targets(aid, {**r, "paragraph": tp, "paragraph_to": None}, detail)
                if not tds:
                    self.add_unresolved(**base, reason="DETAIL_NOT_FOUND", target_text=r.get("raw"))
                for dst, ex in tds:
                    self._link(aid, dst, pid, kind, "relative", tgt, **ea, **ex)
                got = True
            if not got:
                self.add_unresolved(**base, reason="NO_PREVIOUS_PARAGRAPH", target_text=tgt)
            return
        key = f"a{r['article']}" + (f"-{r['sub']}" if r.get("sub") else "")
        if kind == "internal":
            tvid = vid
        else:                                              # external
            if "RENUMBER_CHECK" in self.alias_flags.get(r.get("target_law"), ()):
                self.add_unresolved(**base, reason="OLD_NAME_RENUMBER_CHECK", target_text=r.get("target_law"), article=r["article"])
                return
            tl = self.canon_law(r.get("target_law"))
            if not tl or tl not in self._latest:
                self.add_unresolved(**base, reason="EXTERNAL_LAW_NOT_IN_CORPUS", target_text=r.get("target_text") or r.get("target_law") or r.get("via"),
                                    article=r["article"], paragraph=r.get("paragraph"))
                return
            date = self.effective_of(vid, d["effective_from"], a["key"], pnum)      # CC-18c：來源條（項）的施行日
            tvid = self.version_at_effective(tl, date, key)
            if tvid is None or tvid not in self.V:
                self.add_unresolved(**base, reason="NO_TARGET_VERSION_AT_DATE", target_text=tl, article=r["article"], date=date)
                return
        if key not in self._arts.get(tvid, {}):
            self.add_unresolved(**base, reason="TARGET_ARTICLE_MISSING", target_text=f"{tvid}/{key}", article=r["article"])
            return
        prefix = r.get("via")
        rt = r.get("range_to")
        if rt:                                              # 第 X 條至第 Y 條／至前條：展開為範圍內實際存在的所有條
            end_override = keys[ai - 1] if rt == "前條" and kind == "internal" and ai > 0 else None
            if rt == "前條" and end_override is None:
                self.add_unresolved(**base, reason="TARGET_ARTICLE_MISSING", target_text="前條", article=r["article"])
                return
            ks, why, miss = self._range_keys(tvid, key, rt, end_override)
            if ks is None:
                self.add_unresolved(**base, reason=why, target_text=f"{tvid}/{miss}", article=r["article"])
                return
            too_long = len(ks) > self.range_max
            if too_long:
                self.add_unresolved(**base, reason="RANGE_TOO_LONG", target_text=f"{tvid}/{ks[0]}~{ks[-1]}（{len(ks)} 條）", article=r["article"])
                ks = [ks[0], ks[-1]]
            for k in ks:
                tid = f"{tvid}/{k}"
                if tid == aid:
                    self.stats["REFERS_TO"]["self_skipped"] += 1
                    continue
                ex = {"range": f"{key}~{ks[-1] if not too_long else end_override or ks[-1]}"}
                if self._arts[tvid][k].get("deleted"):
                    ex["target_deleted"] = True
                if too_long:
                    ex["flags"] = ["RANGE_TOO_LONG"]
                self._link(aid, tid, pid, kind, "RANGE", prefix, **ea, **ex)
            return
        tid = f"{tvid}/{key}"
        if tid == aid and kind == "internal":
            self.stats["REFERS_TO"]["self_skipped"] += 1
            return
        tds, rng, too_long = self._detail_targets(tid, r, detail)
        if not tds:
            self.add_unresolved(**base, reason="DETAIL_NOT_FOUND", target_text=f"{tid}/p{r.get('paragraph')}" + (f"/s{r.get('kuan')}" if r.get("kuan") else ""),
                                article=r["article"])
            return
        if too_long:
            self.add_unresolved(**base, reason="RANGE_TOO_LONG", target_text=f"{tid}（項／款範圍）", article=r["article"])
        for dst, ex in tds:
            ex = dict(ex)
            if self._arts[tvid][key].get("deleted"):
                ex["target_deleted"] = True
            if too_long:
                ex["flags"] = ["RANGE_TOO_LONG"]
            self._link(aid, dst, pid, kind, "RANGE" if rng else mode, prefix, **ea, **ex)

    def effective_of(self, vid: str, header: str, akey: str | None = None, pnum: int | None = None) -> str:
        """版本 vid 中某條（項）的施行日＝max(表頭日期, 最具體的覆寫日)（CC-9；與 labels.LawIndex.effective_of 相同）。"""
        e = self.eff_ovr.get(vid) or {}
        dd = None
        if akey and pnum is not None:
            dd = (e.get("paragraphs") or {}).get((akey, pnum))
        if dd is None and akey:
            dd = (e.get("articles") or {}).get(akey)
        if dd is None:
            dd = e.get("version")
        return max(header, dd) if dd else header

    def version_at_effective(self, law: str, date: str, akey: str | None = None) -> str | None:
        """date 當時有效的版本（CC-18c）：表頭日期 ≤ date 的最新版本；該版本（該條）的施行日晚於 date → 往前一版。沒有 → None。"""
        lst = [v for v in self.reg.by_law.get(law, []) if v.effective_from <= date]
        for v in reversed(lst):
            if self.effective_of(v.vid, v.effective_from, akey) <= date:
                return v.vid
        return None

    def _link(self, src, dst, pid, kind, via, prefix=None, **attrs) -> None:
        """via＝建邊機制：direct（明寫條號）／carried（承接前綴或承接條號的裸項款）／RANGE（範圍展開）／relative（前條、前項、本條）；
        prefix＝條號前面的字面前綴（本法、本規則、前條、前項…）。"""
        self.add_edge(src, dst, "REFERS_TO", src_paragraph=pid, ref_kind=kind, via=via, prefix=prefix, **attrs)

    # ------------------------------------------------------------------ DELEGATED_BY
    def _delegation_pass(self) -> None:
        for vid, d in self.V.items():
            law = d["law"]
            if law == d.get("parent_law") and d.get("parent_law_basis") == "SELF":
                continue
            a1 = self._arts[vid].get("a1")
            if not a1:
                continue
            txt = re.sub(r"\s+", "", self._corrected[vid]["a1"]["text_flat_norm"])
            sent = next((s for s in txt.split("。") if "訂定" in s or "定之" in s), None)
            aid = f"{vid}/a1"
            if not sent:
                self.add_unresolved(rel="DELEGATED_BY", src=aid, reason="NO_DELEGATION_SENTENCE", target_text=txt[:60])
                continue
            refs = [r for r in extract_refs(sent, self_law=law, parent_law=d.get("parent_law"), known_laws=self.known)
                    if r["kind"] == "external" and r.get("article") and not r.get("range_end") and not r.get("detail")]
            if not refs:
                self.add_unresolved(rel="DELEGATED_BY", src=aid, reason="NO_DELEGATION_SENTENCE", target_text=sent[:60])
                continue
            for r in refs:
                tl = self.canon_law(r.get("target_law"))
                mode = "carried" if (r.get("carried") or r.get("detail")) else "direct"
                base = dict(rel="DELEGATED_BY", src=aid, article=r["article"], prefix=r.get("via"), mode=mode)
                if "RENUMBER_CHECK" in self.alias_flags.get(r.get("target_law"), ()):
                    self.add_unresolved(**base, reason="OLD_NAME_RENUMBER_CHECK", target_text=r.get("target_law"))
                    continue
                if not tl or tl not in self._latest:
                    self.add_unresolved(**base, reason="EXTERNAL_LAW_NOT_IN_CORPUS", target_text=r.get("target_text") or r.get("target_law"))
                    continue
                tv = self.reg.version_at(tl, d["effective_from"])
                if tv is None or tv.vid not in self.V:
                    self.add_unresolved(**base, reason="NO_TARGET_VERSION_AT_DATE", target_text=tl, date=d["effective_from"])
                    continue
                key = f"a{r['article']}" + (f"-{r['sub']}" if r.get("sub") else "")
                if key not in self._arts[tv.vid]:
                    self.add_unresolved(**base, reason="TARGET_ARTICLE_MISSING", target_text=f"{tv.vid}/{key}")
                    continue
                ks, via = [key], mode
                if r.get("range_to"):
                    ks, why, miss = self._range_keys(tv.vid, key, r["range_to"])
                    if ks is None:
                        self.add_unresolved(**base, reason=why, target_text=f"{tv.vid}/{miss}")
                        continue
                    via = "RANGE"
                    if len(ks) > self.range_max:
                        self.add_unresolved(**base, reason="RANGE_TOO_LONG", target_text=f"{tv.vid}/{ks[0]}~{ks[-1]}")
                        ks = [ks[0], ks[-1]]
                for k in ks:
                    dst = f"{tv.vid}/{k}"
                    extra = {}
                    if r.get("paragraph") and k == key and f"{dst}/p{r['paragraph']}" in self.nodes:
                        extra = {"dst_paragraph": f"{dst}/p{r['paragraph']}"}
                    self.add_edge(aid, dst, "DELEGATED_BY", via=via, prefix=r.get("via"), raw=r.get("raw"), ctx=ctx_snippet(sent, r["at"], r["raw"]), **extra)

    # ------------------------------------------------------------------ Concept / NEXT_VERSION
    def _concept_and_version_edges(self) -> None:
        for vid, m in self.concepts.items():
            if vid not in self.V:
                continue
            for key, cid in m.items():
                self.add_node(cid, "Concept", law=self.V[vid]["law"], n_members=0)
                self.nodes[cid]["n_members"] += 1
                self.add_edge(f"{vid}/{key}", cid, "SAME_CONCEPT")
        for law, lst in self.reg.by_law.items():
            for a, b in zip(lst, lst[1:]):
                if a.vid in self.V and b.vid in self.V:
                    self.add_edge(a.vid, b.vid, "NEXT_VERSION")
        for p in self.align_pairs:
            for r in p["rows"]:
                if r["kind"] in ("SAME", "MODIFIED", "RENUMBERED") and r["old_key"] and r["new_key"]:
                    self.add_edge(f"{p['old']}/{r['old_key']}", f"{p['new']}/{r['new_key']}", "NEXT_VERSION",
                                  align_kind=r["kind"], score=r["score"])

    # ------------------------------------------------------------------ text_with_context
    def _contexts(self) -> None:
        for vid, d in self.V.items():
            for a in d["articles"]:
                aid = f"{vid}/{a['key']}"
                n = self.nodes[aid]
                flat = n.pop("_flat_norm")
                tables = n.pop("_tables_norm")
                if a.get("deleted"):
                    n["text_with_context"] = f"{d['law']}｜{art_key_label(a)}：（刪除）"
                    continue
                head = f"{d['law']}｜{a.get('chapter') or ''}｜{art_key_label(a)}"
                head = head.replace("｜｜", "｜")
                body = _flat_ws(flat)
                ctx = f"{head}：{body}"
                trunc = False
                if len(ctx) > self.cap:
                    ctx, trunc = ctx[: self.cap - 1] + "…", True
                else:
                    used = self._uses.get(vid, {}).get(a["key"], [])
                    pieces = []
                    for t in dict.fromkeys(used):
                        pieces.append(f"{t}：{self._term_defn[vid][t][:120]}")
                    if pieces:
                        add = "【用詞定義】" + "；".join(pieces)
                        if len(ctx) + 1 + len(add) <= self.cap:
                            ctx += "\n" + add
                        else:
                            keep = []
                            for pc in pieces:
                                if len(ctx) + len("\n【用詞定義】") + len("；".join(keep + [pc])) <= self.cap:
                                    keep.append(pc)
                            if keep:
                                ctx += "\n【用詞定義】" + "；".join(keep)
                            trunc = True
                    summ = self._table_summary(tables)
                    if summ:
                        room = self.cap - len(ctx) - 1
                        if room > 20:
                            ctx += "\n" + summ[:room]
                            trunc = trunc or len(summ) > room
                        else:
                            trunc = True
                n["text_with_context"] = norm_compat(ctx)   # 只轉相容字元；完整 NFKC 會把全形標點改半形（待使用者決定，見 PROGRESS）
                if trunc:
                    n["flags"] = sorted(set(n["flags"]) | {"CONTEXT_TRUNCATED"})

    def _table_summary(self, tables: list[dict]) -> str:
        out = []
        for t in tables:
            rows = t.get("rows", [])
            if not rows:
                continue
            hdr = "｜".join(c for c in rows[0] if c)
            body = "；".join("｜".join(c for c in r if c)[:60] for r in rows[1:1 + self.tbl_rows])
            out.append(f"【表格】欄名：{hdr}；共 {max(0, len(rows) - 1)} 列" + (f"；前{min(self.tbl_rows, len(rows) - 1)}列：{body}" if body else ""))
        s = " ".join(out)
        return s[: self.tbl_chars]

    # ------------------------------------------------------------------ 統計
    def _stats(self) -> None:
        for n in self.nodes.values():
            self.stats["nodes"][n["type"]] += 1
        for e in self.edges.values():
            self.stats["edges"][e["rel"]] += 1
        for e in self.edges.values():
            if e["rel"] == "REFERS_TO":
                self.stats["refers_kind"][e.get("ref_kind")] += 1
        for u in self.unresolved:
            if u["rel"] == "REFERS_TO":
                self.stats["unresolved_refs_kind"][u["ref_kind"]] += 1

    def output(self) -> tuple[list[dict], list[dict], list[dict]]:
        nodes = []
        for n in self.nodes.values():
            n = {k: v for k, v in n.items() if not k.startswith("_")}
            nodes.append(n)
        nodes.sort(key=lambda n: (n["type"], n["node_id"]))
        edges = [{k: v for k, v in e.items() if not k.startswith("_")} for e in self.edges.values()]
        edges.sort(key=lambda e: (e["rel"], e["src"], e["dst"]))
        return nodes, edges, self.unresolved
