# 小型 SVG 繪圖工具（報告圖用）
import html
FONT = "Noto Sans CJK TC, Microsoft JhengHei, PingFang TC, sans-serif"
def tw(s, fs):  # 粗估文字寬度
    return sum(fs if ord(c) > 0x2E80 else fs*0.56 for c in s)
class SVG:
    def __init__(s, w, h):
        s.w, s.h, s.el = w, h, []
    def add(s, x): s.el.append(x)
    def rect(s, x, y, w, h, fill="#fff", stroke="#444", sw=1.6, rx=8, dash=None, op=1):
        d = f' stroke-dasharray="{dash}"' if dash else ''
        s.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" fill-opacity="{op}" stroke="{stroke}" stroke-width="{sw}"{d}/>')
    def text(s, x, y, t, fs=20, anchor="middle", weight="normal", fill="#111", italic=False):
        st = ' font-style="italic"' if italic else ''
        s.add(f'<text x="{x}" y="{y}" font-size="{fs}" text-anchor="{anchor}" font-weight="{weight}" fill="{fill}"{st} font-family="{FONT}">{html.escape(t)}</text>')
    def box(s, x, y, w, h, lines, fill="#fff", stroke="#444", fs=20, bold_first=True, sw=1.6, dash=None):
        s.rect(x, y, w, h, fill, stroke, sw, dash=dash)
        n = len(lines); lh = fs*1.3
        y0 = y + h/2 - (n-1)*lh/2 + fs*0.35
        for i, t in enumerate(lines):
            s.text(x+w/2, y0+i*lh, t, fs if i == 0 else fs-2, weight="bold" if (i == 0 and bold_first) else "normal",
                   fill="#111" if i == 0 else "#333")
    def arrow(s, x1, y1, x2, y2, color="#444", sw=1.8, dash=None, label=None, lfs=17, loff=(0, -6), head=True):
        d = f' stroke-dasharray="{dash}"' if dash else ''
        m = ' marker-end="url(#ah)"' if head else ''
        s.add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}"{d}{m}/>')
        if label:
            s.text((x1+x2)/2+loff[0], (y1+y2)/2+loff[1], label, lfs, fill="#333")
    def path(s, d, color="#444", sw=1.8, dash=None, head=True, fill="none"):
        da = f' stroke-dasharray="{dash}"' if dash else ''
        m = ' marker-end="url(#ah)"' if head else ''
        s.add(f'<path d="{d}" fill="{fill}" stroke="{color}" stroke-width="{sw}"{da}{m}/>')
    def save(s, fn):
        defs = ('<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                '<path d="M0,0 L10,5 L0,10 z" fill="#444"/></marker>'
                '<radialGradient id="soft" cx="50%" cy="50%" r="60%"><stop offset="70%" stop-color="#3a78c2" stop-opacity="0.22"/>'
                '<stop offset="100%" stop-color="#3a78c2" stop-opacity="0"/></radialGradient></defs>')
        open(fn, 'w', encoding='utf-8').write(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{s.w}" height="{s.h}" viewBox="0 0 {s.w} {s.h}">'
            f'<rect width="100%" height="100%" fill="#fff"/>{defs}' + ''.join(s.el) + '</svg>')
