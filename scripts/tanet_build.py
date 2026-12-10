#!/usr/bin/env python3
r"""tanet_build.py — 把受限語法的 markdown 轉成 TANET 2026 定稿格式的 .docx。

用法：
    python scripts/tanet_build.py report/report_tanet.md \
        --template docs/tanet/TANET_定稿格式.docx \
        --out report/KG-GSE_TANET.docx

markdown 語法（只支援下列子集；其他語法會原樣當成文字）：
- 開頭 YAML 區塊（--- ... ---）：title, title_en(選), authors, affiliations(list),
  abstract, keywords, abstract_en, keywords_en
- `# 1. 緒論`：第一層標題（12pt 粗體；編號請自己寫在文字裡）
- `## 1.1 研究問題`：第二層標題（11pt 粗體）
- `### (1) 小標`：第三層（10pt 粗體）
- 一般段落：10pt、左右對齊、首行縮排 0.75 cm；連續的行會合併成一段
- `- 項目` / `1. 項目`：條列（以「•」或「(1)」開頭、懸掛縮排；不使用 Word 自動編號）
- `$$ ... $$`：獨立公式（可多行），自動依序編號 (1)(2)…，放在無框線的 1×2 表格。
  欄寬只有 7.75 cm：超過約 40 個字元寬的公式，在結尾 `$$` 後加 ` {.wide}` 讓該式跨兩欄，
  或拆成兩條公式。定界符請用 `\left( … \right)`，不要用 `\Big(`（轉成 Word 公式時會變成怪的括號配對）
- 行內：`$x$` 公式、`**粗體**`、`*斜體*`、`` `程式` ``
- 表格：pipe table；表名寫在表格「前一行」：`Table: 表 1 ……`；
  表名後加 `{.wide}` → 該表跨兩欄（前後自動插入連續分節）
- 圖：`![圖 1 ……](path/to/fig.png){width=7.5cm}`；加 `.wide` → 跨兩欄（寬度預設 15 cm）
- `# 參考文獻`（或 `# References`）之後的段落：references 樣式（8pt）；每條以 `[n] ` 開頭
- `<!-- comment -->` 會被忽略

依賴：python-docx、pyyaml、pandoc（只用來把 LaTeX 轉成 Word 原生公式 OMML）。
"""
import argparse, copy, os, re, subprocess, sys, tempfile, zipfile

import yaml
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from lxml import etree

W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
M_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
EA_FONT = '標楷體'
LATIN_FONT = 'Times New Roman'
COL_W_CM = 7.75
GAP_TWIPS = 283  # 0.5 cm
TEXT_W_CM = 16.0


# ───────────────────────── markdown 解析 ─────────────────────────
def split_front_matter(text):
    if text.startswith('---'):
        end = text.find('\n---', 3)
        if end > 0:
            meta = yaml.safe_load(text[3:end]) or {}
            return meta, text[end + 4:]
    return {}, text


def join_lines(lines):
    out = ''
    for ln in lines:
        ln = ln.strip()
        if not out:
            out = ln
        elif re.search(r'[A-Za-z0-9.,;:)\]]$', out) and re.match(r'^[A-Za-z0-9(\[]', ln):
            out += ' ' + ln
        else:
            out += ln
    return out


def parse_blocks(body):
    body = re.sub(r'<!--.*?-->', '', body, flags=re.S)
    lines = body.split('\n')
    blocks, para, i = [], [], 0

    def flush():
        nonlocal para
        if para:
            blocks.append(('p', join_lines(para)))
            para = []

    pending_caption = None
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if not s:
            flush(); i += 1; continue
        m = re.match(r'^(#{1,3})\s+(.*)$', s)
        if m:
            flush(); blocks.append(('h%d' % len(m.group(1)), m.group(2).strip())); i += 1; continue
        if s.startswith('$$'):
            flush()
            def _wide(x):
                x = x.rstrip()
                if x.endswith('{.wide}'):
                    return x[:-7].rstrip(), True
                return x, False
            buf, wide = _wide(s[2:])
            if buf.endswith('$$') and len(buf.strip()) > 2:
                blocks.append(('eq', (buf[:-2].strip(), wide))); i += 1; continue
            i += 1
            parts = [buf]
            while i < len(lines) and not _wide(lines[i].strip())[0].endswith('$$'):
                parts.append(lines[i]); i += 1
            if i < len(lines):
                last, wide = _wide(lines[i].strip())
                parts.append(last[:-2])
            blocks.append(('eq', ('\n'.join(p for p in parts if p.strip()).strip(), wide))); i += 1; continue
        if s.startswith('Table:'):
            flush(); pending_caption = s[len('Table:'):].strip(); i += 1; continue
        if s.startswith('|'):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                rows.append(lines[i].strip()); i += 1
            cells = [[c.strip() for c in r.strip('|').split('|')] for r in rows]
            cells = [r for r in cells if not all(re.fullmatch(r':?-{2,}:?', c or '--') for c in r)]
            cap = pending_caption or ''
            wide = '{.wide}' in cap
            cap = cap.replace('{.wide}', '').strip()
            blocks.append(('table', {'caption': cap, 'rows': cells, 'wide': wide}))
            pending_caption = None
            continue
        m = re.match(r'^!\[(.*?)\]\((.*?)\)(\{(.*?)\})?$', s)
        if m:
            flush()
            attrs = m.group(4) or ''
            wm = re.search(r'width=([\d.]+)cm', attrs)
            wide = '.wide' in attrs
            blocks.append(('img', {'caption': m.group(1), 'path': m.group(2),
                                   'width': float(wm.group(1)) if wm else (15.0 if wide else 7.5),
                                   'wide': wide}))
            i += 1; continue
        m = re.match(r'^([-*]|\d+\.)\s+(.*)$', s)
        if m and not para:
            mark = m.group(1)
            item = [m.group(2)]
            i += 1
            while i < len(lines) and lines[i].startswith('  ') and lines[i].strip() and \
                    not re.match(r'^([-*]|\d+\.)\s+', lines[i].strip()):
                item.append(lines[i]); i += 1
            label = '•' if mark in '-*' else '(%s)' % mark[:-1]
            blocks.append(('li', (label, join_lines(item)))); continue
        if re.match(r'^\[\d+\]\s', s):
            flush()
        para.append(s); i += 1
    flush()
    return blocks


INLINE_RE = re.compile(r'(\$[^$\n]+?\$|\*\*[^*]+?\*\*|\*[^*\s][^*]*?\*|`[^`]+?`)')


def inline_tokens(text):
    out = []
    for part in INLINE_RE.split(text):
        if not part:
            continue
        if part.startswith('$') and part.endswith('$') and len(part) > 2:
            out.append(('math', part[1:-1]))
        elif part.startswith('**') and part.endswith('**'):
            out.append(('b', part[2:-2]))
        elif part.startswith('*') and part.endswith('*') and len(part) > 2:
            out.append(('i', part[1:-1]))
        elif part.startswith('`') and part.endswith('`'):
            out.append(('code', part[1:-1]))
        else:
            out.append(('t', part))
    return out


# ───────────────────────── LaTeX → OMML（pandoc） ─────────────────────────
def latex_to_omml(display_list, inline_list):
    """回傳 (display_xml_list, inline_xml_list)：皆為 lxml element（m:oMathPara / m:oMath）。"""
    if not display_list and not inline_list:
        return [], []
    md = []
    for j, s in enumerate(display_list):
        md.append('MARKD%d\n\n$$%s$$\n' % (j, s))
    for j, s in enumerate(inline_list):
        md.append('MARKI%d\n\n$%s$\n' % (j, s))
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, 'm.md'); dst = os.path.join(td, 'm.docx')
        open(src, 'w', encoding='utf-8').write('\n'.join(md))
        subprocess.run(['pandoc', src, '-o', dst], check=True)
        xml = zipfile.ZipFile(dst).read('word/document.xml')
    root = etree.fromstring(xml)
    paras = root.findall('.//{%s}p' % W_NS)
    disp, inl = [None] * len(display_list), [None] * len(inline_list)
    cur = None
    for p in paras:
        txt = ''.join(p.itertext()).strip()
        mk = re.fullmatch(r'MARK([DI])(\d+)', txt)
        if mk:
            cur = (mk.group(1), int(mk.group(2))); continue
        if cur is None:
            continue
        kind, j = cur
        if kind == 'D':
            el = p.find('.//{%s}oMathPara' % M_NS)
            if el is None:
                el = p.find('.//{%s}oMath' % M_NS)
            disp[j] = el
        else:
            inl[j] = p.find('.//{%s}oMath' % M_NS)
        cur = None
    for lst, name in ((disp, 'display'), (inl, 'inline')):
        bad = [k for k, v in enumerate(lst) if v is None]
        if bad:
            sys.exit('公式轉換失敗（%s）：第 %s 個' % (name, bad))
    return disp, inl


# ───────────────────────── docx 組裝 ─────────────────────────

TBLPR_ORDER = ['tblStyle', 'tblpPr', 'tblOverlap', 'bidiVisual', 'tblStyleRowBandSize',
               'tblStyleColBandSize', 'tblW', 'jc', 'tblCellSpacing', 'tblInd', 'tblBorders',
               'shd', 'tblLayout', 'tblCellMar', 'tblLook', 'tblCaption', 'tblDescription']


def order_tblpr(tblPr):
    kids = list(tblPr)
    for k in kids:
        tblPr.remove(k)
    def key(e):
        name = etree.QName(e).localname
        return TBLPR_ORDER.index(name) if name in TBLPR_ORDER else 99
    for k in sorted(kids, key=key):
        tblPr.append(k)


def set_table_widths(t, widths_cm):
    """表寬、格線寬、每格寬一致（Word 與 LibreOffice 都照這個排）。"""
    tblPr = t._tbl.tblPr
    for old in tblPr.findall(qn('w:tblW')):
        tblPr.remove(old)
    tw = OxmlElement('w:tblW'); tw.set(qn('w:w'), str(int(sum(widths_cm) * 567))); tw.set(qn('w:type'), 'dxa')
    tblPr.append(tw)
    lay = tblPr.find(qn('w:tblLayout'))
    if lay is None:
        lay = OxmlElement('w:tblLayout'); tblPr.append(lay)
    lay.set(qn('w:type'), 'fixed')
    grid = t._tbl.tblGrid
    for gc, w in zip(grid.findall(qn('w:gridCol')), widths_cm):
        gc.set(qn('w:w'), str(int(w * 567)))
    for row in t.rows:
        for c, w in zip(row.cells, widths_cm):
            c.width = Cm(w)
    order_tblpr(tblPr)


def text_width_units(s):
    s = re.sub(r'[*`$]', '', s)
    return sum(2 if ord(ch) > 0x2E80 else 1 for ch in s)

def set_run_font(run, size=None, bold=None, italic=None, mono=False):
    rpr = run._r.get_or_add_rPr()
    rf = rpr.find(qn('w:rFonts'))
    if rf is None:
        rf = OxmlElement('w:rFonts'); rpr.insert(0, rf)
    latin = 'Courier New' if mono else LATIN_FONT
    rf.set(qn('w:ascii'), latin); rf.set(qn('w:hAnsi'), latin)
    rf.set(qn('w:eastAsia'), EA_FONT); rf.set(qn('w:cs'), LATIN_FONT)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def no_numbering(p):
    ppr = p._p.get_or_add_pPr()
    num = OxmlElement('w:numPr')
    nid = OxmlElement('w:numId'); nid.set(qn('w:val'), '0')
    num.append(nid); ppr.append(num)


class Builder:
    def __init__(self, template):
        self.doc = Document(template)
        body = self.doc.element.body
        self.final_sect = body.find(qn('w:sectPr'))
        for el in list(body):
            if el is not self.final_sect:
                body.remove(el)
        self.eq_no = 0
        self.inline_math = []   # 依出現順序收集
        self.inline_slots = []  # (run 元素的父段落, 插入位置) 之後填入
        self.display_slots = []

    # ---- sections
    def _sect(self, cols, start='continuous'):
        s = copy.deepcopy(self.final_sect)
        t = s.find(qn('w:type'))
        if t is None:
            t = OxmlElement('w:type'); s.insert(0, t)
        t.set(qn('w:val'), start)
        c = s.find(qn('w:cols'))
        if c is None:
            c = OxmlElement('w:cols'); s.append(c)
        for k in list(c.attrib):
            del c.attrib[k]
        c.set(qn('w:space'), str(GAP_TWIPS))
        if cols > 1:
            c.set(qn('w:num'), str(cols))
        return s

    def section_break(self, cols, start='continuous'):
        """結束「目前這一節」：目前這一節的欄數＝cols。"""
        p = self.doc.add_paragraph(style='內文1')
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.keep_with_next = True    # 標題後緊接跨欄圖表時，標題不與圖表分頁（86：附錄不再強制換頁）
        r = p.add_run(''); set_run_font(r, size=1)
        p._p.get_or_add_pPr().append(self._sect(cols, start))

    def finish(self, cols=2):
        s = self._sect(cols, 'continuous')
        body = self.doc.element.body
        body.replace(self.final_sect, s)
        self.final_sect = s

    # ---- text
    def add_inline(self, p, text, size=10, bold=False):
        for kind, val in inline_tokens(text):
            if kind == 'math':
                self.inline_math.append(val)
                anchor = OxmlElement('w:r')  # 佔位
                p._p.append(anchor)
                self.inline_slots.append(anchor)
                continue
            r = p.add_run(val)
            set_run_font(r, size=size, bold=bold or kind == 'b', italic=(kind == 'i'),
                         mono=(kind == 'code'))

    def para(self, text, indent=True, size=10, align='justify', bold=False, style='內文1'):
        p = self.doc.add_paragraph(style=style)
        pf = p.paragraph_format
        pf.alignment = {'justify': WD_ALIGN_PARAGRAPH.JUSTIFY, 'center': WD_ALIGN_PARAGRAPH.CENTER,
                        'left': WD_ALIGN_PARAGRAPH.LEFT}[align]
        if indent:
            pf.first_line_indent = Cm(0.75)
        self.add_inline(p, text, size=size, bold=bold)
        return p

    def heading(self, level, text):
        size = {1: 12, 2: 11, 3: 10}[level]
        p = self.doc.add_paragraph(style='內文1')
        pf = p.paragraph_format
        pf.keep_with_next = True
        pf.space_before = Pt(8 if level == 1 else 4)
        pf.space_after = Pt(3)
        self.add_inline(p, text, size=size, bold=True)
        return p

    def list_item(self, label, text):
        p = self.doc.add_paragraph(style='內文1')
        pf = p.paragraph_format
        pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pf.left_indent = Cm(0.6); pf.first_line_indent = Cm(-0.6)
        r = p.add_run(label + ' '); set_run_font(r, size=10)
        self.add_inline(p, text)

    def reference(self, text):
        p = self.doc.add_paragraph(style='references')
        no_numbering(p)
        pf = p.paragraph_format
        pf.left_indent = Cm(0.65); pf.first_line_indent = Cm(-0.65)
        self.add_inline(p, text, size=8)

    def caption(self, text):
        p = self.doc.add_paragraph(style='標號1')
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.keep_together = True    # 兩行的表名不要被拆到兩欄（85 §5.3）
        self.add_inline(p, text, size=10, bold=True)
        return p

    # ---- equation
    def equation(self, latex, wide=False):
        if wide:
            self.section_break(2)
            self.eq_no += 1
            p = self.doc.add_paragraph(style='內文1')
            pf = p.paragraph_format
            pf.space_before = Pt(3); pf.space_after = Pt(3)
            ts = pf.tab_stops
            from docx.enum.text import WD_TAB_ALIGNMENT
            ts.add_tab_stop(Cm(TEXT_W_CM / 2), WD_TAB_ALIGNMENT.CENTER)
            ts.add_tab_stop(Cm(TEXT_W_CM), WD_TAB_ALIGNMENT.RIGHT)
            r = p.add_run('\t'); set_run_font(r, size=10)
            anchor = OxmlElement('w:r'); p._p.append(anchor)
            r2 = p.add_run('\t(%d)' % self.eq_no); set_run_font(r2, size=10)
            self.display_slots.append((anchor, latex))
            self.section_break(1)
            return
        self.eq_no += 1
        t = self.doc.add_table(rows=1, cols=2)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        p0 = t.rows[0].cells[0].paragraphs[0]
        p0.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self.display_slots.append((p0, latex))
        p1 = t.rows[0].cells[1].paragraphs[0]
        p1.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r = p1.add_run('(%d)' % self.eq_no); set_run_font(r, size=10)
        for cell in t.rows[0].cells:
            tcPr = cell._tc.get_or_add_tcPr()
            va = OxmlElement('w:vAlign'); va.set(qn('w:val'), 'center'); tcPr.append(va)
        self._borders(t, none=True)
        total = TEXT_W_CM if wide else COL_W_CM
        set_table_widths(t, [total - 1.0, 1.0])
        if wide:
            self.section_break(1)

    # ---- table
    def _borders(self, t, none=False):
        tblPr = t._tbl.tblPr
        b = OxmlElement('w:tblBorders')
        for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
            e = OxmlElement('w:%s' % edge)
            if none or edge in ('left', 'right', 'insideV', 'insideH'):
                e.set(qn('w:val'), 'nil')
            else:
                e.set(qn('w:val'), 'single'); e.set(qn('w:sz'), '8'); e.set(qn('w:color'), '000000')
            b.append(e)
        tblPr.append(b)

    def table(self, caption, rows, wide):
        if wide:
            self.section_break(2)
        if caption:
            self.caption(caption)
        ncol = max(len(r) for r in rows)
        t = self.doc.add_table(rows=len(rows), cols=ncol)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        self._borders(t)
        total = TEXT_W_CM if wide else COL_W_CM
        if wide:
            need = [max(text_width_units(r[ci]) if ci < len(r) else 0 for r in rows) + 2 for ci in range(ncol)]
            need = [min(n, 40) for n in need]
            widths = [total * n / sum(need) for n in need]
        else:
            # 單欄表（7.75 cm）：先保留每欄的儲存格邊界，再依內文寬度分配；表頭允許折成兩行，數字不折行（86 表 9）
            pad = 0.4
            body = [max((text_width_units(r[ci]) if ci < len(r) else 0) for r in rows[1:]) if len(rows) > 1 else 0
                    for ci in range(ncol)]
            head = [text_width_units(rows[0][ci]) if ci < len(rows[0]) else 0 for ci in range(ncol)]
            need = [min(max(b, (h + 1) // 2), 40) + 1 for b, h in zip(body, head)]
            widths = [pad + (total - ncol * pad) * n / sum(need) for n in need]
        size = 8 if not wide else 8.5
        for ri, row in enumerate(rows):
            for ci in range(ncol):
                txt = row[ci] if ci < len(row) else ''
                cell = t.cell(ri, ci)
                p = cell.paragraphs[0]
                p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT if ci == 0 else WD_ALIGN_PARAGRAPH.CENTER
                bold = ri == 0
                self.add_inline(p, txt.replace('**', '') if bold else txt, size=size, bold=bold)
                if ri == 0:  # 表頭下框線
                    tcPr = cell._tc.get_or_add_tcPr()
                    tb = OxmlElement('w:tcBorders')
                    bt = OxmlElement('w:bottom'); bt.set(qn('w:val'), 'single'); bt.set(qn('w:sz'), '4')
                    tb.append(bt); tcPr.append(tb)
        set_table_widths(t, widths)
        for ri, row in enumerate(t.rows):  # 表格不要被拆到兩欄
            trPr = row._tr.get_or_add_trPr()
            cs = OxmlElement('w:cantSplit'); trPr.append(cs)
            if ri < len(t.rows) - 1:
                for c in row.cells:
                    for cp in c.paragraphs:
                        cp.paragraph_format.keep_with_next = True
        spacer = self.doc.add_paragraph(style='內文1')
        spacer.paragraph_format.space_after = Pt(2)
        if wide:
            self.section_break(1)

    def image(self, caption, path, width, wide):
        if wide:
            self.section_break(2)
        p = self.doc.add_paragraph(style='內文1')
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next = True
        p.add_run().add_picture(path, width=Cm(width))
        if caption:
            self.caption(caption)
        if wide:
            self.section_break(1)

    # ---- math fill
    def fill_math(self):
        disp, inl = latex_to_omml([l for _, l in self.display_slots], self.inline_math)
        for (slot, _), el in zip(self.display_slots, disp):
            if not hasattr(slot, '_p'):      # 跨欄公式：行內 oMath 放在 tab 之間
                om = el.find('{%s}oMath' % M_NS) if el.tag.endswith('oMathPara') else el
                slot.addnext(copy.deepcopy(om)); slot.getparent().remove(slot)
            else:
                slot._p.append(copy.deepcopy(el))
        for anchor, el in zip(self.inline_slots, inl):
            anchor.addnext(copy.deepcopy(el))
            anchor.getparent().remove(anchor)


def tight(p, size_pt, before=0, after=0):
    """標題區段落：固定行高（字級×1.3）、不對齊文件格線（84 §4.1）；避免 16pt 標題佔兩條格線造成的大行距。"""
    pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    pf.line_spacing = Pt(round(size_pt * 1.3))
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pPr = p._p.get_or_add_pPr()
    for old in pPr.findall(qn('w:snapToGrid')):
        pPr.remove(old)
    sg = OxmlElement('w:snapToGrid')
    sg.set(qn('w:val'), '0')
    pPr.append(sg)
    return p


def build(md_path, template, out):
    text = open(md_path, encoding='utf-8').read()
    meta, body = split_front_matter(text)
    base = os.path.dirname(os.path.abspath(md_path))
    B = Builder(template)

    # 標題區（單欄）
    tight(B.para(meta.get('title', ''), indent=False, size=16, align='center', bold=True), 16, after=4)
    if meta.get('title_en'):
        tight(B.para(meta['title_en'], indent=False, size=12, align='center', bold=True), 12, after=4)
    tight(B.para(meta.get('authors', ''), indent=False, size=12, align='center', bold=True), 12, after=2)
    affs = meta.get('affiliations', []) or []
    for i, a in enumerate(affs):
        tight(B.para(a, indent=False, size=10, align='center'), 10, after=2 if i == len(affs) - 1 else 0)
    for head, ab, kw_label, kw in (('摘要', meta.get('abstract'), '關鍵詞：', meta.get('keywords')),
                                   ('Abstract', meta.get('abstract_en'), 'Keywords: ', meta.get('keywords_en'))):
        if not ab:
            continue
        # 摘要區：只縮段前段後（P16-7：讓英文 Keywords 留在第 1 頁；字級與行距不變）
        h = B.para(head, indent=False, size=12, align='center', bold=True)
        h.paragraph_format.space_before = Pt(4)
        h.paragraph_format.space_after = Pt(0)
        for chunk in str(ab).strip().split('\n\n'):
            ap = B.para(' '.join(chunk.split('\n')) if head == 'Abstract' else join_lines(chunk.split('\n')))
            ap.paragraph_format.space_before = Pt(0)
            ap.paragraph_format.space_after = Pt(0)
        if kw:
            p = B.doc.add_paragraph(style='內文1')
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            r = p.add_run(kw_label); set_run_font(r, size=10, bold=True)
            B.add_inline(p, kw)
    B.section_break(1, start='nextPage')

    in_refs = False
    for kind, val in parse_blocks(body):
        if kind in ('h1', 'h2', 'h3'):
            lvl = int(kind[1])
            in_refs = lvl == 1 and re.sub(r'^[\d.\s]+', '', val) in ('參考文獻', 'References')
            B.heading(lvl, val)
        elif kind == 'p':
            (B.reference if in_refs else B.para)(val)
        elif kind == 'li':
            B.reference('%s' % val[1]) if in_refs else B.list_item(*val)
        elif kind == 'eq':
            B.equation(*val)
        elif kind == 'table':
            B.table(val['caption'], val['rows'], val['wide'])
        elif kind == 'img':
            path = val['path'] if os.path.isabs(val['path']) else os.path.join(base, val['path'])
            B.image(val['caption'], path, val['width'], val['wide'])
    B.finish(cols=2)
    B.fill_math()
    B.doc.save(out)
    print('寫入', out, '｜公式', B.eq_no, '條｜行內公式', len(B.inline_math), '個')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('md')
    ap.add_argument('--template', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    build(a.md, a.template, a.out)
