"""「重大職業災害公開網」（政府資料開放平臺 A17000000J-030238；API https://pacs.osha.gov.tw/api/v1/getdangerocupation）→ 正規化的事故母體表。

這份資料**沒有發生經過、沒有違反條文**，所以它不是模型的輸入或標籤，而是：
1. 母體（sampling frame）：每年全國重大職災的行業、災害類型、檢查機構、縣市分布 → 評估代表性與事後加權（docs/plans/53）
2. 連結鍵：與處分紀錄（違反法規）、勞檢單位的案例報告（發生經過）對接
3. 冷啟動輸入 X_meta：行業別＋災害類型＋工程名稱＋場所（肇災處）——沒有報告時唯一能用的描述

已知資料品質問題（115 年檔實測）：
- CJK 相容表意字（U+F9F4「林」、U+F937「路」、U+F963「北」）→ 必須 NFKC 正規化，否則名稱比對失敗
- 空白紀錄（只有序號、機構、日期）；罹災人數 0；統編欄位有尾端空白、"-"、"無"、"00000000"
- 遮蔽不一致：「林○○」「龔**」「陳OO」「王○旺」，也有未遮蔽的自然人姓名，甚至疑似身分證字號格式的「業主統一編號」
  → 衍生資料一律不保存事業單位名稱以外的人名與任何身分證號格式字串（docs/plans/52）
"""
from __future__ import annotations
import hashlib, json, re, unicodedata
from dataclasses import dataclass, field, asdict
from pathlib import Path

PERSON_ID_RE = re.compile(r"^[A-Z][12]\d{8}$")
MASK_RE = re.compile(r"[○〇O]{1,3}|\*{2,}|＊{2,}")
INDUSTRY_RE = re.compile(r"^(?P<code>[A-S])?(?P<major>[^()（）]*)[（(](?P<minor>[^()（）]+)[)）]$")


def nfkc(s) -> str:
    return unicodedata.normalize("NFKC", s or "").strip()


def clean_ban(s: str) -> str | None:
    """統一編號：8 碼數字才保留；身分證格式 → None（並由呼叫端計數）；其他 → None。"""
    s = nfkc(s).replace(" ", "")
    return s if re.fullmatch(r"\d{8}", s) and s != "00000000" else None


@dataclass
class FrameCase:
    frame_id: str                  # pacs-<年度>-<序號>
    event_date: str | None         # ISO
    year: int | None
    agency: str
    agency_code: str
    county_code: str
    industry_code: str | None      # A–S（行業大類字母）
    industry_major: str
    industry_minor: str
    accident_type: str
    n_victims: int | None
    org_name: str                  # 事業單位（NFKC；保留遮蔽字）
    org_ban: str | None            # 8 碼統編
    owner_ban: str | None
    project: str
    site: str
    address: str
    flags: list = field(default_factory=list)

    def x_meta(self) -> str:
        """冷啟動輸入：不含事業單位、業主、地址（避免記住名稱）。"""
        parts = [f"行業：{self.industry_major}（{self.industry_minor}）" if self.industry_minor else "",
                 f"災害類型：{self.accident_type}", f"工程：{self.project}" if self.project else "",
                 f"肇災處：{self.site}" if self.site else ""]
        return "；".join(p for p in parts if p)


def parse_record(r: dict) -> FrameCase:
    flags = []
    raw_date = nfkc(str(r.get("發生日期", "")))
    iso = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:8]}" if re.fullmatch(r"\d{8}", raw_date) else None
    if iso is None:
        flags.append("NO_DATE")
    ind = nfkc(r.get("行業別", ""))
    m = INDUSTRY_RE.match(ind)
    code, major, minor = (m.group("code"), nfkc(m.group("major")), nfkc(m.group("minor"))) if m else (None, ind, "")
    if not ind:
        flags.append("NO_INDUSTRY")
    acc = nfkc(r.get("災害類型", ""))
    if not acc:
        flags.append("NO_ACCIDENT_TYPE")
    nv = r.get("罹災人數（數量）")
    try:
        nv = int(nv)
    except (TypeError, ValueError):
        nv = None
    if nv == 0:
        flags.append("ZERO_VICTIMS")
    org = nfkc(r.get("事業單位", ""))
    if not org:
        flags.append("NO_ORG")
    if MASK_RE.search(org):
        flags.append("ORG_MASKED")
    for k in ("業主統一編號", "事業單位統一編號"):
        if PERSON_ID_RE.match(nfkc(r.get(k, "")).replace(" ", "")):
            flags.append("PERSON_ID_LIKE_REMOVED")
    if any(0xF900 <= ord(c) <= 0xFAFF for v in r.values() if isinstance(v, str) for c in v):
        flags.append("COMPAT_IDEOGRAPH_NORMALIZED")
    year = int(r["年度"]) if str(r.get("年度", "")).isdigit() else (int(iso[:4]) if iso else None)
    clean = lambda v: "" if nfkc(v) in ("-", "無", "") else nfkc(v)
    return FrameCase(frame_id=f"pacs-{year}-{r.get('序號')}", event_date=iso, year=year,
                     agency=nfkc(r.get("勞動檢查機構", "")), agency_code=nfkc(str(r.get("agencyCode", ""))),
                     county_code=nfkc(str(r.get("縣市", ""))), industry_code=code, industry_major=major, industry_minor=minor,
                     accident_type=acc, n_victims=nv, org_name=org, org_ban=clean_ban(r.get("事業單位統一編號", "")),
                     owner_ban=clean_ban(r.get("業主統一編號", "")), project=clean(r.get("工程名稱", "")),
                     site=clean(r.get("場所（肇災處）", "")), address=clean(r.get("地址", "")), flags=flags)


def load_frame(paths: list[str | Path]) -> list[FrameCase]:
    """讀多個年度檔；同一事件出現在兩個年度檔時（以 日期＋機構＋事業單位＋災害類型 判斷）只保留一筆。"""
    out, seen = [], set()
    for p in sorted(map(Path, paths)):
        data = json.loads(Path(p).read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):     # API 可能包一層
            data = next((v for v in data.values() if isinstance(v, list)), [])
        for r in data:
            c = parse_record(r)
            key = (c.event_date, c.agency, c.org_name, c.accident_type)
            if key in seen and c.org_name:
                continue
            seen.add(key)
            out.append(c)
    return out


def to_public_row(c: FrameCase) -> dict:
    """可公開的衍生列：不含事業單位名稱、統編、業主、地址（只保留雜湊鍵供重現連結）。"""
    d = asdict(c)
    d["org_key"] = hashlib.sha256(c.org_name.encode()).hexdigest()[:12] if c.org_name else None
    for k in ("org_name", "org_ban", "owner_ban", "address"):
        d.pop(k)
    return d
