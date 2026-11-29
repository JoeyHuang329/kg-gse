"""法規版本登錄：哪一個版本在某一天有效？

版本 ID 規則：<正規法規名>@<施行日 YYYY-MM-DD>，例如「職業安全衛生法@YYYY-MM-DD」。
有效區間：[effective_from, 下一版的 effective_from)。effective_from 優先用 manifest 的「施行日期」，
沒有時用「修正（公布／發布）日期」並打 EFFECTIVE_DATE_ASSUMED 旗標（多數法規自公布日或發布日施行，
但有些條文另定施行日，例如升降機標準「修正條文自 103 年 7 月 3 日施行」；這種情況請在 manifest 填施行日期）。

事故案件綁定「事故發生日當時有效的版本」（行為時法）。這是研究設定，不是法律意見；
裁處時與行為時不同的情況（行政罰法第 5 條「從新從輕」）列為研究限制。

第四輪（DECISIONS R4-9／R4-10／R4-11）加入：
- effective_from 優先序（`resolve_effective_from`）：manifest.effective_from > configs/version_overrides.yaml >
  manifest.amended_on（EFFECTIVE_DATE_ASSUMED）> PDF 表頭施行日期 > PDF 表頭修正（發布）日期（EFFECTIVE_DATE_ASSUMED）。
- manifest 沿革註解列（`parse_history_rows`）：`# 沿革,<法規名>,<修正日>,<公布日>,<施行日>[,<備註>]`，一列一次修正；
  公布日、施行日可留空。舊格式 `# 沿革,<法規名>,<YYYY-MM-DD;YYYY-MM-DD…>`（修正日清單）也接受。
  有沿革 → `VersionRegistry.missing_versions` 才能檢查缺哪一版；沒有沿革 → 回報「沿革未提供」，不猜。
- NOT_YET_EFFECTIVE：版本施行日晚於 as_of（參數，不寫死）。條文層級見 kggse.enactment。
"""
from __future__ import annotations
import csv
import json
from bisect import bisect_right
from dataclasses import dataclass, field, replace, asdict
from pathlib import Path

SCOPE_START = "2014-07-03"          # 職安法施行日；事件期間起點（configs/data.yaml event_window.start）


@dataclass(frozen=True)
class VersionInfo:
    law: str
    effective_from: str          # ISO 日期
    amended_on: str | None = None
    source_file: str = ""
    flags: tuple[str, ...] = ()
    promulgated_on: str | None = None
    effective_source: str = ""   # manifest.effective_from / version_overrides / manifest.amended_on / pdf_header.施行日期 / pdf_header.修正日期
    name_at_version: str | None = None

    @property
    def vid(self) -> str:
        return f"{self.law}@{self.effective_from}"


@dataclass(frozen=True)
class HistoryEntry:
    """manifest「# 沿革」註解列的一筆（一次修正）。"""
    law: str
    amended_on: str
    promulgated_on: str | None = None
    effective_from: str | None = None
    note: str = ""

    @property
    def effective_or_amended(self) -> str:
        return self.effective_from or self.amended_on


def _iso_ok(s: str | None) -> bool:
    import re
    return bool(s and re.fullmatch(r"\d{4}-\d{2}-\d{2}", s))


# ------------------------------------------------------------------ manifest／overrides
def read_manifest_rows(path: Path | str) -> dict[str, dict]:
    """manifest_laws.csv 的資料列（file → 欄位字典）。`#` 開頭的註解列與空檔都安全。"""
    path = Path(path)
    if not path.exists():
        return {}
    out: dict[str, dict] = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            fn = (r.get("file") or "").strip()
            if fn and not fn.startswith("#"):
                out[fn] = {k: (v or "").strip() for k, v in r.items() if k}
    return out


def parse_history_rows(rows: list[list[str]]) -> dict[str, list[HistoryEntry]]:
    """從 csv 的原始列（list[str]）取出「# 沿革」列。

    新格式：`# 沿革,<法規名>,<修正日>,<公布日>,<施行日>[,<備註>]`（一次修正一列；日期 YYYY-MM-DD，公布日、施行日可空）。
    舊格式：`# 沿革,<法規名>,<YYYY-MM-DD;YYYY-MM-DD;…>`（只有修正日清單）。
    日期格式不對的列會被略過並記入 `__bad__`（法規名鍵），不丟例外。"""
    out: dict[str, list[HistoryEntry]] = {}
    bad: list[HistoryEntry] = []
    for r in rows:
        if not r or not r[0].lstrip().startswith("#"):
            continue
        marker = r[0].lstrip("# \t").strip()
        if marker != "沿革" or len(r) < 3:
            continue
        law = r[1].strip()
        cells = [c.strip() for c in r[2:]]
        if len(cells) >= 1 and ";" in cells[0]:
            for d in (x.strip() for x in cells[0].split(";") if x.strip()):
                (out.setdefault(law, []) if _iso_ok(d) else bad).append(HistoryEntry(law, d))
            continue
        am = cells[0] if cells else ""
        pr = cells[1] if len(cells) > 1 else ""
        ef = cells[2] if len(cells) > 2 else ""
        note = cells[3] if len(cells) > 3 else ""
        if not _iso_ok(am) or (pr and not _iso_ok(pr)) or (ef and not _iso_ok(ef)):
            bad.append(HistoryEntry(law, am, pr or None, ef or None, note))
            continue
        out.setdefault(law, []).append(HistoryEntry(law, am, pr or None, ef or None, note))
    for lst in out.values():
        lst.sort(key=lambda h: h.amended_on)
    if bad:
        out["__bad__"] = bad
    return out


def read_manifest_history(path: Path | str) -> dict[str, list[HistoryEntry]]:
    path = Path(path)
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        return parse_history_rows(list(csv.reader(f)))


def load_overrides(path: Path | str) -> dict[str, dict]:
    """configs/version_overrides.yaml → {來源檔名: {effective_from, promulgated_on, flags, decision, note}}。"""
    import yaml
    path = Path(path)
    if not path.exists():
        return {}
    d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {o["file"]: o for o in d.get("overrides", []) if o.get("file")}


def resolve_effective_from(manifest_row: dict | None, override: dict | None, hdr_effective: str | None,
                           amended_iso: str | None) -> tuple[str | None, str, list[str]]:
    """回傳 (effective_from, 來源, 旗標)。優先序見模組說明。"""
    mrow, ov = manifest_row or {}, override or {}
    flags: list[str] = []
    if mrow.get("effective_from"):
        return mrow["effective_from"], "manifest.effective_from", flags
    if ov.get("effective_from"):
        flags += list(ov.get("flags") or []) + ["EFFECTIVE_FROM_OVERRIDE"]
        return str(ov["effective_from"]), "version_overrides", flags
    if mrow.get("amended_on"):
        return mrow["amended_on"], "manifest.amended_on", ["EFFECTIVE_DATE_ASSUMED"]
    if hdr_effective:
        return hdr_effective, "pdf_header.施行日期", ["EFFECTIVE_FROM_PDF_HEADER"]
    return amended_iso, "pdf_header.修正日期", ["EFFECTIVE_DATE_ASSUMED"]


# ------------------------------------------------------------------ 登錄
@dataclass
class VersionRegistry:
    by_law: dict[str, list[VersionInfo]] = field(default_factory=dict)
    as_of: str | None = None
    enact: dict[str, dict] = field(default_factory=dict)       # vid → kggse.enactment 結果（條文層級施行日）

    def add(self, v: VersionInfo) -> None:
        lst = self.by_law.setdefault(v.law, [])
        if any(x.effective_from == v.effective_from for x in lst):
            raise ValueError(f"duplicate version {v.vid}")
        lst.append(v)
        lst.sort(key=lambda x: x.effective_from)

    def get(self, vid: str) -> VersionInfo | None:
        law, _, eff = vid.partition("@")
        return next((v for v in self.by_law.get(law, []) if v.effective_from == eff), None)

    def versions(self) -> list[VersionInfo]:
        return [v for lst in self.by_law.values() for v in lst]

    def version_at(self, law: str, date: str) -> VersionInfo | None:
        """回傳 date 當天有效的版本；date 早於最早版本時回傳 None（＝資料缺版本，需補下載）。"""
        lst = self.by_law.get(law, [])
        i = bisect_right([x.effective_from for x in lst], date) - 1
        return lst[i] if i >= 0 else None

    def interval(self, v: VersionInfo) -> tuple[str, str | None]:
        lst = self.by_law[v.law]
        i = lst.index(v)
        return v.effective_from, (lst[i + 1].effective_from if i + 1 < len(lst) else None)

    def next_version(self, v: VersionInfo) -> VersionInfo | None:
        lst = self.by_law[v.law]
        i = lst.index(v)
        return lst[i + 1] if i + 1 < len(lst) else None

    def coverage_gaps(self, law: str, dates: list[str]) -> list[str]:
        """哪些案件日期找不到有效版本（通常表示缺了更舊的版本 PDF）。"""
        return sorted({d for d in dates if self.version_at(law, d) is None})

    # ---- R4-11
    def mark_not_yet_effective(self, as_of: str) -> list[str]:
        """施行日晚於 as_of 的版本打 NOT_YET_EFFECTIVE 旗標；回傳這些版本的 ID。as_of 是參數，不在這裡寫死。"""
        self.as_of = as_of
        hit = []
        for law, lst in self.by_law.items():
            for i, v in enumerate(lst):
                fl = tuple(f for f in v.flags if f != "NOT_YET_EFFECTIVE")
                if v.effective_from > as_of:
                    fl += ("NOT_YET_EFFECTIVE",)
                    hit.append(v.vid)
                lst[i] = replace(v, flags=fl)
        return hit

    def is_not_yet_effective(self, v: VersionInfo) -> bool:
        return "NOT_YET_EFFECTIVE" in v.flags

    # ---- 沿革 → 缺版本
    def missing_versions(self, history: dict[str, list[HistoryEntry]], scope_start: str = SCOPE_START) -> list[dict]:
        """沿革（manifest「# 沿革」列）中、範圍內的修正，哪些沒有對應版本？

        範圍＝施行日（沒填施行日用修正日）≥ scope_start，加上 scope_start 當天仍有效的那一版（施行日 < scope_start 的最後一筆）。
        比對方式：沿革的修正日 == 版本的 amended_on，或沿革的施行日 == 版本的 effective_from。
        法規沒有沿革 → 不在回傳中（呼叫端用 `laws_without_history` 另報「沿革未提供」，不猜）。"""
        out = []
        for law, hist in history.items():
            if law.startswith("__"):
                continue
            vers = self.by_law.get(law, [])
            have_am = {v.amended_on for v in vers if v.amended_on}
            have_ef = {v.effective_from for v in vers}
            hs = sorted(hist, key=lambda h: h.effective_or_amended)
            upto = [h for h in hs if h.effective_or_amended <= scope_start]       # scope_start 當天（含）以前：只需要最後一筆（當天仍有效的那一版）
            need = ([upto[-1]] if upto else []) + [h for h in hs if h.effective_or_amended > scope_start]
            for h in need:
                if h.amended_on in have_am or (h.effective_from and h.effective_from in have_ef):
                    continue
                out.append({"law": law, "amended_on": h.amended_on, "promulgated_on": h.promulgated_on,
                            "effective_from": h.effective_from, "note": h.note,
                            "reason": "沿革有此次修正、但沒有對應的版本 PDF"})
            known = {h.amended_on for h in hist} | {h.effective_from for h in hist if h.effective_from}
            for v in vers:
                if v.effective_from >= scope_start and v.amended_on not in known and v.effective_from not in known:
                    out.append({"law": law, "amended_on": v.amended_on, "promulgated_on": v.promulgated_on,
                                "effective_from": v.effective_from, "note": "",
                                "reason": "有版本 PDF、但沿革沒有這個日期（沿革漏填或日期不一致）", "version": v.vid})
        return out

    def laws_without_history(self, history: dict[str, list[HistoryEntry]]) -> list[str]:
        return sorted(l for l in self.by_law if not history.get(l))

    def in_scope(self, v: VersionInfo, scope_start: str = SCOPE_START) -> bool:
        """範圍內版本：施行日 ≥ scope_start，或 scope_start 當天仍有效的那一版。"""
        if v.effective_from >= scope_start:
            return True
        cur = self.version_at(v.law, scope_start)
        return cur is not None and cur.effective_from == v.effective_from

    # ---- 序列化
    def to_json(self) -> dict:
        return {"as_of": self.as_of,
                "versions": [asdict(v) | {"vid": v.vid, "interval": list(self.interval(v))} for v in self.versions()],
                "enact": self.enact}

    @classmethod
    def from_json(cls, d: dict) -> "VersionRegistry":
        reg = cls(as_of=d.get("as_of"), enact=d.get("enact", {}))
        for r in d["versions"]:
            reg.add(VersionInfo(law=r["law"], effective_from=r["effective_from"], amended_on=r.get("amended_on"),
                                source_file=r.get("source_file", ""), flags=tuple(r.get("flags") or ()),
                                promulgated_on=r.get("promulgated_on"), effective_source=r.get("effective_source", ""),
                                name_at_version=r.get("name_at_version")))
        return reg

    @classmethod
    def load(cls, path: Path | str) -> "VersionRegistry":
        return cls.from_json(json.loads(Path(path).read_text(encoding="utf-8")))

    @classmethod
    def from_version_dicts(cls, versions: list[dict], as_of: str | None = None) -> "VersionRegistry":
        """由 parse_laws 的版本 JSON（至少含 law、effective_from、amended_on…）建登錄。"""
        reg = cls()
        for d in versions:
            reg.add(VersionInfo(law=d["law"], effective_from=d["effective_from"], amended_on=d.get("amended_on"),
                                source_file=d.get("source_file", ""), flags=tuple(sorted(d.get("flags") or ())),
                                promulgated_on=d.get("promulgated_on"), effective_source=d.get("effective_from_source", ""),
                                name_at_version=d.get("law_name_at_version")))
        if as_of:
            reg.mark_not_yet_effective(as_of)
        return reg
