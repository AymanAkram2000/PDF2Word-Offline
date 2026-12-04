import sys, os, re, logging
from pdf2docx import Converter
try:
    import arfix; arfix.install()
except Exception:
    pass
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
AR = re.compile(u'[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]')
ARF = "Arial"

def fix_par(p):
    el = p._p
    txt = p.text
    if not AR.search(txt):
        return
    pPr = el.get_or_add_pPr()
    for b in pPr.findall(qn('w:bidi')): pPr.remove(b)
    bidi = OxmlElement('w:bidi')
    # schema order: bidi must come before jc; insert before jc/spacing/ind if present
    anchor = None
    for tag in ('w:adjustRightInd','w:snapToGrid','w:spacing','w:ind','w:contextualSpacing','w:mirrorIndents','w:suppressOverlap','w:jc','w:textDirection','w:textAlignment','w:outlineLvl','w:rPr'):
        a = pPr.find(qn(tag))
        if a is not None: anchor = a; break
    if anchor is not None: anchor.addprevious(bidi)
    else: pPr.append(bidi)
    ind = pPr.find(qn('w:ind'))
    if ind is not None:
        l, r_ = ind.get(qn('w:left')), ind.get(qn('w:right'))
        if r_ is not None: ind.set(qn('w:left'), r_)
        if l is not None: ind.set(qn('w:right'), l)
    jc = pPr.find(qn('w:jc'))
    if jc is not None:
        v = jc.get(qn('w:val'))
        if v in ('right', 'left'): jc.set(qn('w:val'), 'left')   # 'left' = leading edge (physical right) in an RTL paragraph
    elif ind is not None:
        pass
    for r in el.iter(qn('w:r')):
        rPr = r.find(qn('w:rPr'))
        if rPr is None:
            rPr = OxmlElement('w:rPr'); r.insert(0, rPr)
        t = ''.join(x.text or '' for x in r.iter(qn('w:t')))
        if not AR.search(t): continue
        f = rPr.find(qn('w:rFonts'))
        if f is None:
            f = OxmlElement('w:rFonts'); rPr.insert(0, f)
        f.set(qn('w:cs'), f.get(qn('w:ascii')) or ARF)
        sz = rPr.find(qn('w:sz'))
        if sz is not None and rPr.find(qn('w:szCs')) is None:
            s2 = OxmlElement('w:szCs'); s2.set(qn('w:val'), sz.get(qn('w:val'))); sz.addnext(s2)
        bb = rPr.find(qn('w:b'))
        if bb is not None and bb.get(qn('w:val')) not in ('0','false') and rPr.find(qn('w:bCs')) is None:
            rPr.append(OxmlElement('w:bCs'))
        for tt in r.iter(qn('w:t')):
            x = tt.text or ''
            m = re.match(u'^\\s*([.\u060C\u061B\u061F:!]+)\\s*(.*)$', x, re.S)
            if m and AR.search(m.group(2)):
                tt.text = m.group(2) + m.group(1)
        if rPr.find(qn('w:rtl')) is None:
            rtl = OxmlElement('w:rtl')
            # rtl goes after most props; append at end is tolerated by Word except before lang; fine
            lang = rPr.find(qn('w:lang'))
            (lang.addprevious(rtl) if lang is not None else rPr.append(rtl))

def fix_doc(path):
    d = Document(path)
    allp = list(d.paragraphs)
    def walk(tables):
        for t in tables:
            for r in t.rows:
                for c in r.cells:
                    allp.extend(c.paragraphs)
                    walk(c.tables)
    walk(d.tables)
    for s in d.sections:
        allp.extend(s.header.paragraphs); allp.extend(s.footer.paragraphs)
    for p in allp: fix_par(p)
    for t in d.tables:
        for tr in t._tbl.iter(qn('w:trHeight')):
            tr.set(qn('w:hRule'), 'atLeast')
    d.save(path)

def convert(pdf, outdir=None, progress=None):
    base = os.path.splitext(os.path.basename(pdf))[0]
    folder = outdir or os.path.dirname(pdf)
    out = os.path.join(folder, base + '.docx')
    n = 1
    while os.path.exists(out):
        out = os.path.join(folder, base + '_%d.docx' % n); n += 1
    cv = Converter(pdf)
    try:
        total = max(1, len(cv.fitz_doc))
        if progress:
            import logging as _lg
            class H(_lg.Handler):
                cnt = 0
                def emit(self, rec):
                    m = re.match(r'\((\d+)/(\d+)\) Page', rec.getMessage())
                    if m:
                        H.cnt += 1
                        progress(min(95, int(95.0 * H.cnt / (2.0 * total))))
            h = H(); h.setLevel(_lg.INFO)
            root = _lg.getLogger(); root.addHandler(h); root.setLevel(_lg.INFO)
        cv.convert(out)
    finally:
        cv.close()
        if progress:
            try: root.removeHandler(h)
            except Exception: pass
    try: fix_doc(out)
    except Exception: pass
    return out

if __name__ == '__main__':
    ok = 0; bad = []
    for f in sys.argv[1:]:
        try:
            print('OK|' + convert(f)); ok += 1
        except Exception as e:
            print('ERR|%s|%s' % (f, e))
        sys.stdout.flush()
