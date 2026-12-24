# /// script
# requires-python = ">=3.11"
# ///
"""Draw Podarcis timeline tables as SVG figures.

A Markdown table whose header has `Date` and `Track` columns is a timeline: one milestone per row, oldest first.
An optional `Builds on` column lists, comma-separated, what a milestone takes work from. On a track's first row it
draws a branch, on later rows a merge. A name that is not a track of the table must link to its page and is drawn
as an outside stub, so the drawing leaves that column out; every other column is shown as is. `podarcis check` calls `sync` for each page, so the SVG next
to the page (`assets/<page>_timeline.svg`) always follows its table.
"""
import colorsys
import datetime
import hashlib
import re
import sys
from html import escape
from pathlib import Path

VERSION = '17'  # bump when the drawing changes, so check redraws every timeline
FENCE_RE = re.compile(r'^\s*(```|~~~)')
CITE_RE = re.compile(r'\[\^[^\]]+\]')
DATE_RE = re.compile(r'\d{4}(-(0[1-9]|1[0-2])(-\d{2})?)?')
LINK_RE = re.compile(r'\[([^\]]+)\]\([^)]*\)')
STAMP_RE = re.compile(r'<!-- podarcis-timeline (\w+) -->')
SVG_RE = re.compile(r'_timeline(-\d+)?\.svg$')
CANON = {'date': 'Date', 'track': 'Track', 'builds on': 'Builds on'}
MON = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()


def plain(cell: str) -> str:
    """Cell text without footnotes, links, math, or Markdown emphasis."""
    s = CITE_RE.sub('', cell)
    s = LINK_RE.sub(r'\1', s)
    s = re.sub(r'\$([^$]*)\$', lambda m: m[1].replace('\\times', '×').replace('\\', ''), s)
    return s.replace('**', '').replace('\\|', '|').replace('`', '').strip()


def tables(text: str) -> list[dict]:
    """Timeline tables of a page: canonical header, rows of raw cells keyed by column, and 1-based lines."""
    found, cur, fence = [], None, False
    for n, line in enumerate(text.splitlines(), 1):
        if FENCE_RE.match(line):
            fence = not fence
        if fence or not line.lstrip().startswith('|'):
            cur = None
            continue
        cells = [c.strip() for c in re.split(r'(?<!\\)\|', line.strip())[1:-1]]
        if cur is not None:
            if not all(re.fullmatch(r':?-+:?', c) for c in cells):
                cur['rows'].append({'line': n} | dict(zip(cur['head'], cells + [''] * len(cur['head']))))
            cur['raw'].append(line)
        elif {'date', 'track'} <= {c.lower() for c in cells}:
            cur = {'line': n, 'head': [CANON.get(c.lower(), c) for c in cells], 'rows': [], 'raw': [line]}
            found.append(cur)
    return found


def parents(row: dict) -> list[str]:
    """Raw `Builds on` items of a row, split on commas outside link text."""
    return [p.strip() for p in re.split(r',(?![^\[]*\])', row.get('Builds on', '')) if p.strip()]


def issues(table: dict) -> list[tuple[int, str, str]]:
    """(line, code, message) for every row that breaks the timeline format."""
    out, prev, seen = [], '', set()
    tracks = {plain(r['Track']) for r in table['rows']}
    for r in table['rows']:
        d, n = plain(r['Date']), r['line']
        if not DATE_RE.fullmatch(d):
            out.append((n, 'timeline_date', f'Date {d!r} is not YYYY, YYYY-MM, or YYYY-MM-DD.'))
        elif d < prev:
            out.append((n, 'timeline_order', f'Date {d} comes after {prev}; list milestones oldest first.'))
        prev = max(prev, d) if DATE_RE.fullmatch(d) else prev
        if not plain(r['Track']):
            out.append((n, 'timeline_track', 'Row has no Track.'))
        if not any(CITE_RE.search(v) for k, v in r.items() if k != 'line'):
            out.append((n, 'timeline_uncited', 'Milestone row cites no [^id].'))
        for p in parents(r):
            name = plain(p)
            if name in tracks and name not in seen:
                out.append((n, 'timeline_builds_on', f'{name} has no row before this one, so nothing to build on yet.'))
            elif name not in tracks and not LINK_RE.fullmatch(p):
                out.append((n, 'timeline_builds_on', f'{name!r} is not a Track of this table; link its page if it lives outside it.'))
        seen.add(plain(r['Track']))
    return out


def render(table: dict, today: datetime.date) -> str:
    """The table as an SVG: a lane per track, a row per milestone, and the table's other columns beside the graph.

    Dates become the time axis on the left, each track name opens its milestone text, and the edges draw Builds on,
    so none of those three takes a column.
    """
    cols = [c for c in table['head'] if c not in ('Date', 'Track', 'Builds on')] or ['Track']
    raw = table['rows']
    rows = [{c: plain(r[c]) for c in {'Date', 'Track', *cols}} for r in raw]
    lead = cols[0] != 'Track'  # the first column's text opens with the track name
    now = today.isoformat()
    padded = lambda d: d + '-01-01'[len(d) - 4:] if len(d) < 10 else d
    future = [padded(r['Date']) > now for r in rows]
    months = lambda d: int(d[:4]) * 12 + (int(d[5:7]) if len(d) >= 7 else 1)

    def period(d: str, unit: str) -> str | None:
        if unit == 'year':
            return d[:4]
        if len(d) < 7:
            return None
        m = int(d[5:7])
        if unit == 'quarter':
            return f'Q{(m - 1) // 3 + 1}'
        if unit == 'month':
            return MON[m - 1]
        return f'W{datetime.date.fromisoformat(d).isocalendar()[1]:02d}' if len(d) == 10 else None

    span = months(rows[-1]['Date']) - months(rows[0]['Date'])
    dividers = ['year'] if span > 60 else ['year', 'quarter'] if span > 12 else ['year', 'month'] if span > 3 else ['month', 'week']

    # A track joins the family of the first track it builds on in its first row; families share a hue.
    idx: dict[str, list[int]] = {}
    for i, r in enumerate(rows):
        idx.setdefault(r['Track'], []).append(i)
    pars = [[plain(p) for p in parents(r)] for r in raw]
    parent = {t: next((p for p in pars[ix[0]] if p in idx and p != t), None) for t, ix in idx.items()}
    order, depth, family = [], {}, {}

    def visit(t: str, d: int, f: int) -> None:
        order.append(t)
        depth[t], family[t] = d, f
        for c in idx:
            if parent[c] == t:
                visit(c, d + 1, f)

    for k, root in enumerate(t for t in idx if not parent[t]):
        visit(root, 0, k)
    col = {t: k for k, t in enumerate(order)}

    # Every track gets its own hue: families take neighbouring stretches of the colour wheel with a gap between
    # them, so relatives look alike and no two tracks share a colour. Mid lightness reads on dark and light pages.
    step = 360 / (len(order) + len(set(family.values())))
    color, slot = {}, 0
    for k, t in enumerate(order):
        slot += k > 0 and family[t] != family[order[k - 1]]
        r, g, b = colorsys.hls_to_rgb((265 + step * (k + slot)) % 360 / 360, 0.58, 0.62)
        color[t] = '#%02x%02x%02x' % (round(r * 255), round(g * 255), round(b * 255))

    font = "Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif"
    # Every size follows the font size; ch is the mean glyph width of a proportional sans at that size.
    fs = 28
    sm, ch, line_h, pad, lane = 0.85 * fs, 0.5 * fs, 1.4 * fs, 0.6 * fs, 1.3 * fs
    gut = (4.2 if any(len(r['Date']) == 10 for r in rows) else 2.8) * fs  # room for '23 Apr' or 'Apr'
    gx = gut + 8
    tx = gx + lane * len(order) + 18
    # Viewers shrink the figure to the page width, so text reads large only when the figure is few characters
    # wide: long cells wrap at about 65 characters.
    text = [{c: f"{r['Track']} {r[c]}" if lead and k == 0 else r[c] for k, c in enumerate(cols)} for r in rows]
    bold = lambda c, r: len(r['Track']) // 5 + 1 if lead and c == cols[0] else 0  # bold track names run wider
    width = {c: min(max(len(c), *(len(x[c]) + bold(c, r) for x, r in zip(text, rows))) * ch + 24, 34 * fs) for c in cols}
    w = tx + sum(width.values()) + 16

    def wrap(s: str, cw: float, extra: int = 0) -> list[str]:
        """Lines of s that fit cw, the first one `extra` characters shorter to make room for the bold track name."""
        per, lines, cur = max(int((cw - 24) / ch), 8), [], ''
        for word in s.split():
            if cur and len(cur) + 1 + len(word) > per - (0 if lines else extra):
                lines.append(cur)
                cur = word
            else:
                cur = f'{cur} {word}'.strip()
        return lines + [cur]

    head = fs + max(len(t) for t in order) * 0.5 * sm + 10  # track names rotated over the lanes
    items, y, prev = [], head + 1.6 * fs, {}
    for i, r in enumerate(rows):
        for level, unit in enumerate(dividers):
            p = period(r['Date'], unit)
            key = (period(r['Date'], dividers[0]), p) if level else p
            if p and prev.get(unit) != key:
                items.append(('major' if level == 0 else 'minor', y, p))
                y += 1.9 * fs if level == 0 else 6
                prev[unit] = key
        lines = {c: wrap(text[i][c], width[c], bold(c, r)) for c in cols}
        h = line_h * max(len(v) for v in lines.values()) + 2 * pad
        items.append(('row', y, i, h, lines))
        y += h
    total_h = y + 24
    dot = {it[2]: it[1] + pad + 0.7 * fs for it in items if it[0] == 'row'}
    lx = lambda t: gx + lane * col[t] + lane / 2
    ring = [0.3 * fs if future[i] else 0.32 * fs if i == idx[r['Track']][0] else 0 for i, r in enumerate(rows)]

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{total_h}" viewBox="0 0 {w} {total_h}" '
        f'font-family="{font}" font-size="{fs}">',
        # No background, so the page shows through: greys are translucent and text follows the viewer's theme.
        '<style>.alt{fill:#808080;fill-opacity:.14}.bd{stroke:#808080;stroke-opacity:.4}.mu{fill:#8c8c8c}'
        '.tx{fill:#dadada}@media (prefers-color-scheme: light){.tx{fill:#222222}}</style>',
    ]
    for t in order:
        svg.append(f'<text transform="translate({lx(t) + 4},{head - 6}) rotate(-60)" font-size="{sm}" '
                   f'font-weight="600" fill="{color[t]}">{escape(t)}</text>')
    x = tx
    for c in cols:
        svg.append(f'<text class="tx" x="{x + 12}" y="{head + 1.05 * fs}" font-weight="700">{escape(c)}</text>')
        x += width[c]
    svg.append(f'<line class="bd" x1="{gut}" y1="{head + 1.6 * fs}" x2="{w - 16}" y2="{head + 1.6 * fs}" stroke-width="{0.1 * fs}"/>')

    for it in items:
        if it[0] == 'major':
            svg.append(f'<rect class="alt" x="16" y="{it[1] + 4}" width="{w - 32}" height="{1.6 * fs}" rx="4"/>')
            svg.append(f'<text class="tx" x="26" y="{it[1] + 4 + 1.1 * fs}" font-size="{0.95 * fs}" font-weight="700">{it[2]}</text>')
        elif it[0] == 'minor':
            svg.append(f'<line class="bd" x1="16" y1="{it[1] + 3}" x2="{w - 16}" y2="{it[1] + 3}"/>')
        else:
            _, ry, i, h, _ = it
            svg.append(f'<line class="bd" x1="{tx}" y1="{ry + h}" x2="{w - 16}" y2="{ry + h}" stroke-opacity="0.6"/>')

    # Lanes run between a track's own nodes, dashed into a milestone still ahead.
    for t in order:
        pts = [(dot[i], future[i], ring[i]) for i in idx[t]]
        for (ya, _, ra), (yb, fb, rb) in zip(pts, pts[1:]):
            ya, yb = ya + ra, yb - rb
            extra = ' stroke-dasharray="4 4"' if fb else ''
            svg.append(f'<line x1="{lx(t)}" y1="{ya}" x2="{lx(t)}" y2="{yb}" stroke="{color[t]}" stroke-width="{0.1 * fs}"{extra}/>')

    # Builds-on edges: down the parent's lane in its colour, then a curve in the branch's (or merge's) colour.
    for i, r in enumerate(rows):
        t = r['Track']
        cx, cy = lx(t), dot[i] - ring[i]
        for frm in pars[i]:
            j = max((j for j in idx.get(frm, []) if j < i), default=None)
            if j is None:
                svg.append(f'<circle class="mu" cx="{cx + 16}" cy="{cy - 22}" r="2.5"/>')
                svg.append(f'<path d="M{cx + 16},{cy - 22} C{cx + 16},{cy - 9} {cx},{cy - 15} {cx},{cy}" fill="none" '
                           f'stroke="#8a8a8a" stroke-width="{0.07 * fs}" stroke-dasharray="3 3"/>')
                continue
            px, py = lx(frm), dot[j] + ring[j]
            bend = max(py, cy - 24)
            curve = color[t] if i == idx[t][0] else color[frm]
            svg.append(f'<line x1="{px}" y1="{py}" x2="{px}" y2="{bend}" stroke="{color[frm]}" stroke-width="{0.1 * fs}"/>')
            svg.append(f'<path d="M{px},{bend} C{px},{cy - 8} {cx},{cy - 16} {cx},{cy}" fill="none" '
                       f'stroke="{curve}" stroke-width="{0.1 * fs}"/>')

    # The left axis names each row's month, or its day when the table gives one, when it differs from the row above.
    def stamp(d: str) -> str:
        return '' if len(d) < 7 else f'{int(d[8:10])} {MON[int(d[5:7]) - 1]}' if len(d) == 10 else MON[int(d[5:7]) - 1]

    shown = None
    for it in items:
        if it[0] != 'row':
            continue
        _, ry, i, h, lines = it
        d = rows[i]['Date']
        if (d[:4], stamp(d)) != shown:
            shown = (d[:4], stamp(d))
            svg.append(f'<text class="mu" x="{gut - 6}" y="{dot[i] + 0.3 * sm}" font-size="{sm}" text-anchor="end">{stamp(d)}</text>')
        t = rows[i]['Track']
        x, yd, c = lx(t), dot[i], color[t]
        if future[i]:
            svg.append(f'<circle cx="{x}" cy="{yd}" r="{ring[i]}" fill="none" stroke="{c}" stroke-width="{0.1 * fs}" stroke-dasharray="2.5 2"/>')
        elif i == idx[t][0]:
            svg.append(f'<circle cx="{x}" cy="{yd}" r="{ring[i]}" fill="none" stroke="{c}" stroke-width="{0.12 * fs}"/>')
        else:
            svg.append(f'<circle cx="{x}" cy="{yd}" r="{0.26 * fs}" fill="{c}"/>')
        svg.append(f'<line class="bd" x1="{x + 8}" y1="{yd}" x2="{tx + 4}" y2="{yd}" stroke-dasharray="1 3"/>')
        cx = tx
        fade = ' opacity="0.75"' if future[i] else ''
        for k, cname in enumerate(cols):
            for li, ln in enumerate(lines[cname]):
                body = escape(ln)
                if k == 0 and li == 0 and (lead or cname == 'Track'):
                    rest = ln[len(t):].strip() if lead else ''
                    body = f'<tspan fill="{c}" font-weight="600">{escape(t)}</tspan>' + (f'<tspan dx="{0.3 * fs}">{escape(rest)}</tspan>' if rest else '')
                svg.append(f'<text class="tx" x="{cx + 12}" y="{ry + pad + 1.05 * fs + line_h * li}"{fade}>{body}</text>')
            cx += width[cname]
    svg.append('</svg>')
    return '\n'.join(svg)


def sync(page: Path, text: str, today: datetime.date, write: bool) -> tuple[list[tuple[int, str, str]], list[Path]]:
    """Check a page's timeline tables and redraw each SVG whose table changed (when write is set).

    Returns the (line, code, message) issues and the SVG paths written.
    """
    out, written = [], []
    for k, table in enumerate(tables(text), 1):
        found = issues(table)
        out += found
        svg_path = page.parent / 'assets' / f'{page.stem}_timeline{"" if k == 1 else f"-{k}"}.svg'
        link = svg_path.relative_to(page.parent).as_posix()
        if not re.search(rf'!\[[^\]]*\]\((\./)?{re.escape(link)}\)', text):
            out.append((table['line'], 'timeline_unlinked', f'Put ![<caption> (original).](./{link}) above the table.'))
        if not table['rows'] or any(code == 'timeline_date' for _, code, _ in found):
            continue
        # Which rows lie ahead joins the stamp, so the figure is redrawn once a planned milestone has passed.
        ahead = ''.join('1' if plain(r['Date']) > today.isoformat()[:len(plain(r['Date']))] else '0' for r in table['rows'])
        key = '\n'.join([VERSION, *table['raw'], ahead])
        stamp = hashlib.sha256(key.encode()).hexdigest()[:16]
        old = STAMP_RE.search(svg_path.read_text(encoding='utf-8')) if svg_path.is_file() else None
        if old and old[1] == stamp:
            continue
        if not write:
            out.append((table['line'], 'timeline_stale', f'{link} is missing or older than its table; run check to redraw it.'))
            continue
        svg_path.parent.mkdir(exist_ok=True)
        svg = render(table, today)
        svg_path.write_text(svg.replace('\n', f'\n<!-- podarcis-timeline {stamp} -->\n', 1), encoding='utf-8')
        written.append(svg_path)
    return out, written


if __name__ == '__main__':
    for arg in sys.argv[1:]:
        p = Path(arg).resolve()
        problems, done = sync(p, p.read_text(encoding='utf-8'), datetime.date.today(), write=True)
        for line, code, msg in problems:
            print(f'{arg}:{line}: {code}: {msg}')
        for d in done:
            print(f'rendered: {d}')
