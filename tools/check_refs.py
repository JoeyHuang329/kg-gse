"""內文引用 ↔ 參考文獻清單的一一對應檢查（P16-5；docs/plans/85 §3、§8）。

用法：
    python tools/check_refs.py report/report_tanet.md              # 檢查；不一致時 exit 1
    python tools/check_refs.py report/report_tanet.md --renumber   # 依首次引用順序重新編號後覆寫，再檢查

規則：
- 參考文獻章＝「# 參考文獻」到下一個一級標題（附錄）之間；其餘都算內文。
- 內文引用寫成 [12]、[12], [13] 或範圍 [16]–[18]（範圍展開為 16、17、18）。
- 新加入、尚未編號的文獻可以用大寫暫名，例如內文 [Q2B]、清單「[Q2B] H. Ren …」；--renumber 會一併換成數字。
- 通過條件：內文首次引用的順序恰為 1, 2, …, n；清單依序列出 1…n，沒有漏列、沒有多餘、沒有重複。
"""
from __future__ import annotations
import argparse, re, sys
from pathlib import Path

REF_HEAD = "# 參考文獻"
KEY = r"(?:\d+|[A-Z][A-Z0-9-]*)"
CITE_RE = re.compile(rf"\[({KEY})\](?:\s*[–-]\s*\[({KEY})\])?")
ENTRY_RE = re.compile(rf"^\[({KEY})\]\s", re.M)


def split(md: str) -> tuple[str, str, str]:
    """回傳（參考文獻之前的內文, 參考文獻章, 之後的附錄）。"""
    i = md.index(REF_HEAD)
    j = md.find("\n# ", i + len(REF_HEAD))
    if j < 0:
        j = len(md)
    return md[:i], md[i:j], md[j:]


def _key(k: str):
    return int(k) if k.isdigit() else k


def cited_keys(body: str) -> list:
    """內文引用，依出現順序（範圍展開）。"""
    out = []
    for m in CITE_RE.finditer(body):
        a, b = _key(m[1]), _key(m[2]) if m[2] else None
        if b is not None and isinstance(a, int) and isinstance(b, int):
            out.extend(range(a, b + 1))
        else:
            out.append(a)
            if b is not None:
                out.append(b)
    return out


def first_order(keys: list) -> list:
    seen = []
    for k in keys:
        if k not in seen:
            seen.append(k)
    return seen


def listed_keys(refs: str) -> list:
    return [_key(k) for k in ENTRY_RE.findall(refs)]


def check(md: str) -> list[str]:
    """回傳問題清單；空清單＝通過。"""
    body, refs, tail = split(md)
    first = first_order(cited_keys(body + tail))
    listed = listed_keys(refs)
    probs = []
    if first != list(range(1, len(first) + 1)):
        probs.append(f"內文首次引用順序不是 1..n：{first}")
    dup = sorted({k for k in listed if listed.count(k) > 1}, key=str)
    if dup:
        probs.append(f"清單重複：{dup}")
    missing = [k for k in first if k not in listed]
    unused = [k for k in listed if k not in first]
    if missing:
        probs.append(f"內文有引用但清單沒有：{missing}")
    if unused:
        probs.append(f"清單有但內文沒有引用：{unused}")
    if not missing and not unused and listed != first:
        probs.append(f"清單順序與首次引用順序不同：{listed}")
    return probs


def renumber(md: str) -> tuple[str, dict]:
    """依首次引用順序重新編號；回傳（新文字, 舊→新對照）。"""
    body, refs, tail = split(md)
    first = first_order(cited_keys(body + tail))
    mapping = {k: i + 1 for i, k in enumerate(first)}

    def sub_cite(m):
        a = mapping[_key(m[1])]
        if not m[2]:
            return f"[{a}]"
        b = mapping[_key(m[2])]
        if isinstance(_key(m[1]), int) and isinstance(_key(m[2]), int):
            inner = [mapping[k] for k in range(_key(m[1]), _key(m[2]) + 1)]
            if inner != list(range(a, b + 1)):
                raise ValueError(f"範圍 {m[0]} 重新編號後不連續：{inner}")
        sep = m[0][len(m[1]) + 2: len(m[0]) - len(m[2]) - 2]             # 兩個括號之間的「–」與空白
        return f"[{a}]{sep}[{b}]"

    new_body, new_tail = CITE_RE.sub(sub_cite, body), CITE_RE.sub(sub_cite, tail)
    # 清單：切成「標頭＋條目」，依新編號排序
    parts = ENTRY_RE.split(refs)
    head, entries = parts[0], {}
    for k, txt in zip(parts[1::2], parts[2::2]):
        k = _key(k)
        if k not in mapping:
            raise ValueError(f"清單中的 [{k}] 沒有被引用")
        entries[mapping[k]] = txt.rstrip("\n")
    missing = [k for k in first if mapping[k] not in entries]
    if missing:
        raise ValueError(f"內文有引用但清單沒有：{missing}")
    new_refs = head + "\n\n".join(f"[{n}] {entries[n]}" for n in sorted(entries)) + "\n\n"
    return new_body + new_refs + new_tail.lstrip("\n"), mapping


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("md", type=Path)
    ap.add_argument("--renumber", action="store_true")
    a = ap.parse_args(argv)
    md = a.md.read_text(encoding="utf-8")
    if a.renumber:
        md, mapping = renumber(md)
        a.md.write_text(md, encoding="utf-8")
        changed = {k: v for k, v in mapping.items() if k != v}
        print("重新編號（舊→新）：" + ("、".join(f"{k}→{v}" for k, v in changed.items()) or "無變動"))
    probs = check(md)
    body, refs, tail = split(md)
    n = len(listed_keys(refs))
    if probs:
        print("\n".join("✗ " + p for p in probs))
        return 1
    print(f"✓ 內文引用 {len(cited_keys(body + tail))} 處、{n} 筆文獻，首次引用順序 1–{n}，一一對應")
    return 0


if __name__ == "__main__":
    sys.exit(main())
