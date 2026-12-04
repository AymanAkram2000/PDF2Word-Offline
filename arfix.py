# Rebuilds logical Arabic text from glyph positions (the PDF text is stored in visual order).
import re
from bidi.algorithm import get_display
AR = re.compile(u'[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]')
MIRROR = {'(': ')', ')': '(', '[': ']', ']': '[', '{': '}', '}': '{', '<': '>', '>': '<', '\u00ab': '\u00bb', '\u00bb': '\u00ab'}

def _union(bb):
    return [min(b[0] for b in bb), min(b[1] for b in bb), max(b[2] for b in bb), max(b[3] for b in bb)]

def fix_line(line):
    spans = line.get('spans', [])
    items = []  # (char record, span index)
    for si, s in enumerate(spans):
        for c in s.get('chars', []):
            items.append((c, si))
    if not items:
        return
    if not AR.search(''.join(c['c'] for c, _ in items)):
        return
    items.sort(key=lambda it: (it[0]['bbox'][0] + it[0]['bbox'][2]) / 2.0)
    # add spaces where the PDF only has a gap (no space glyph)
    spaced = []
    for k, (c, si) in enumerate(items):
        if k > 0:
            p, psi = items[k - 1]
            size = spans[si].get('size', 10) or 10
            gap = c['bbox'][0] - p['bbox'][2]
            if gap > 0.12 * size and p['c'] != ' ' and c['c'] != ' ':
                spaced.append((dict(c, c=' ', bbox=[p['bbox'][2], c['bbox'][1], c['bbox'][0], c['bbox'][3]]), psi))
        spaced.append((c, si))
    items = spaced
    vis = ''.join(c['c'] for c, _ in items)
    logical = get_display(vis, base_dir='R')
    used = [False] * len(items)
    order = []
    for ch in logical:
        pick = None
        for i, (c, si) in enumerate(items):
            if not used[i] and (c['c'] == ch or MIRROR.get(c['c']) == ch):
                pick = i
                break
        if pick is None:
            for i in range(len(items)):
                if not used[i]:
                    pick = i
                    break
        if pick is None:
            continue
        used[pick] = True
        order.append((dict(items[pick][0], c=ch), items[pick][1]))
    # group consecutive chars of the same source span
    new_spans = []
    cur = None
    for rec, si in order:
        if cur is not None and rec['c'].isspace():
            cur[1].append(rec)
            continue
        if cur is None or cur[0] != si:
            cur = [si, []]
            new_spans.append(cur)
        cur[1].append(rec)
    out = []
    for si, recs in new_spans:
        s = dict(spans[si])
        s['chars'] = recs
        s['bbox'] = _union([r['bbox'] for r in recs])
        if 'text' in s:
            s['text'] = ''.join(r['c'] for r in recs)
        out.append(s)
    line['spans'] = out

def fix_blocks(blocks):
    for b in blocks:
        if b.get('type') != 0:
            continue
        for line in b.get('lines', []):
            try:
                fix_line(line)
            except Exception:
                pass
    return blocks

def install():
    from pdf2docx.page import RawPageFitz as R
    orig = R.RawPageFitz._preprocess_text
    def patched(self, **settings):
        return fix_blocks(orig(self, **settings))
    R.RawPageFitz._preprocess_text = patched
