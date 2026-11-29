"""法規版本登錄：哪一個版本在某一天有效？

版本 ID 規則：<正規法規名>@<施行日 YYYY-MM-DD>，例如「職業安全衛生法@YYYY-MM-DD」。
有效區間：[effective_from, 下一版的 effective_from)。effective_from 優先用 manifest 的「施行日期」，
沒有時用「修正（公布／發布）日期」並打 EFFECTIVE_DATE_ASSUMED 旗標（多數法規自公布日或發布日施行，
但有些條文另定施行日，例如升降機標準「修正條文自 103 年 7 月 3 日施行」；這種情況請在 manifest 填施行日期）。

事故案件綁定「事故發生日當時有效的版本」（行為時法）。這是研究設定，不是法律意見；
裁處時與行為時不同的情況（行政罰法第 5 條「從新從輕」）列為研究限制。
"""
from __future__ import annotations
from dataclasses import dataclass, field
from bisect import bisect_right


@dataclass(frozen=True)
class VersionInfo:
    law: str
    effective_from: str          # ISO 日期
    amended_on: str | None = None
    source_file: str = ""
    flags: tuple[str, ...] = ()

    @property
    def vid(self) -> str:
        return f"{self.law}@{self.effective_from}"


@dataclass
class VersionRegistry:
    by_law: dict[str, list[VersionInfo]] = field(default_factory=dict)

    def add(self, v: VersionInfo) -> None:
        lst = self.by_law.setdefault(v.law, [])
        if any(x.effective_from == v.effective_from for x in lst):
            raise ValueError(f"duplicate version {v.vid}")
        lst.append(v)
        lst.sort(key=lambda x: x.effective_from)

    def version_at(self, law: str, date: str) -> VersionInfo | None:
        """回傳 date 當天有效的版本；date 早於最早版本時回傳 None（＝資料缺版本，需補下載）。"""
        lst = self.by_law.get(law, [])
        i = bisect_right([x.effective_from for x in lst], date) - 1
        return lst[i] if i >= 0 else None

    def interval(self, v: VersionInfo) -> tuple[str, str | None]:
        lst = self.by_law[v.law]
        i = lst.index(v)
        return v.effective_from, (lst[i + 1].effective_from if i + 1 < len(lst) else None)

    def coverage_gaps(self, law: str, dates: list[str]) -> list[str]:
        """哪些案件日期找不到有效版本（通常表示缺了更舊的版本 PDF）。"""
        return sorted({d for d in dates if self.version_at(law, d) is None})
