"""Render a GitHub-contribution-style SVG of your scrolling habit."""
from collections import Counter
from datetime import date, datetime, timedelta
from html import escape

from .store import ROOT, load_events

OUT = ROOT / "assets" / "scroll-graph.svg"

CELL, GAP = 11, 3
WEEKS = 53
LEFT, TOP = 36, 96
COLORS = ["#1e1a24", "#4a1d34", "#8a2350", "#d42f6d", "#ff5c93"]
BG, BORDER, FG, MUTED = "#0d1117", "#30363d", "#e6edf3", "#8b949e"


def _levels(counts):
    nz = sorted(v for v in counts.values() if v)
    if not nz:
        return lambda v: 0
    q = [nz[int(len(nz) * p) - 1 if int(len(nz) * p) else 0] for p in (0.25, 0.5, 0.75)]

    def lvl(v):
        if v == 0:
            return 0
        if v <= q[0]:
            return 1
        if v <= q[1]:
            return 2
        if v <= q[2]:
            return 3
        return 4

    return lvl


def _streak(days_with_scrolls, today):
    longest = cur = 0
    prev = None
    for d in sorted(days_with_scrolls):
        cur = cur + 1 if prev and d - prev == timedelta(days=1) else 1
        longest = max(longest, cur)
        prev = d
    current = 0
    d = today
    while d in days_with_scrolls:
        current += 1
        d -= timedelta(days=1)
    return current, longest


def stats(events, today=None):
    today = today or date.today()
    scrolls = [datetime.fromtimestamp(e["ts"]) for e in events if e.get("kind") == "scroll"]
    enters = [e for e in events if e.get("kind") == "enter"]
    per_day = Counter(t.date() for t in scrolls)
    hours = Counter(t.hour for t in scrolls)
    week_ago = today - timedelta(days=6)
    current, longest = _streak(set(per_day), today)
    peak = max(hours, key=hours.get) if hours else None
    return {
        "per_day": per_day,
        "total": len(scrolls),
        "week": sum(v for d, v in per_day.items() if d >= week_ago),
        "enters": len(enters),
        "ratio": (len(scrolls) / len(enters)) if enters else None,
        "streak": current,
        "longest": longest,
        "peak": peak,
    }


def _verdict(s):
    r = s["ratio"]
    if s["total"] == 0:
        return "suspiciously productive"
    if r is None:
        return "scrolling without even prompting"
    if r < 5:
        return "occasionally reads claude's output"
    if r < 20:
        return "senior enter-key engineer"
    if r < 60:
        return "staff doomscroll architect"
    return "claude is the developer now"


def svg(events=None, today=None):
    events = load_events() if events is None else events
    today = today or date.today()
    s = stats(events, today)
    lvl = _levels(s["per_day"])

    # grid ends on the current week, Sunday-first like GitHub
    end = today + timedelta(days=(5 - today.weekday()) % 7)  # Saturday of this week
    start = end - timedelta(days=WEEKS * 7 - 1)

    w = LEFT + WEEKS * (CELL + GAP) + 16
    h = TOP + 7 * (CELL + GAP) + 44
    p = []
    a = p.append
    a(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
      f'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif">')
    a(f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="8" fill="{BG}" stroke="{BORDER}"/>')
    a(f'<text x="16" y="30" fill="{FG}" font-size="16" font-weight="600">📱 {s["total"]:,} scrolls in the last year</text>')
    a(f'<text x="{w-16}" y="30" fill="{MUTED}" font-size="12" text-anchor="end">rank: {escape(_verdict(s))}</text>')

    ratio = f'{s["ratio"]:.1f}' if s["ratio"] is not None else "∞"
    peak = f'{s["peak"]:02d}:00' if s["peak"] is not None else "—"
    items = [("this week", f'{s["week"]:,}'), ("claude enters", f'{s["enters"]:,}'),
             ("scrolls / prompt", ratio), ("streak", f'{s["streak"]}d'),
             ("longest", f'{s["longest"]}d'), ("peak hour", peak)]
    col = (w - 32) / len(items)
    for i, (label, val) in enumerate(items):
        x = 16 + i * col
        a(f'<text x="{x:.0f}" y="56" fill="{FG}" font-size="14" font-weight="600">{escape(val)}</text>')
        a(f'<text x="{x:.0f}" y="72" fill="{MUTED}" font-size="11">{escape(label)}</text>')

    # month labels
    last_month = None
    for wk in range(WEEKS):
        d = start + timedelta(days=wk * 7)
        if d.month != last_month and d.day <= 7:
            a(f'<text x="{LEFT + wk*(CELL+GAP)}" y="{TOP-6}" fill="{MUTED}" font-size="10">{d.strftime("%b")}</text>')
            last_month = d.month
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        a(f'<text x="8" y="{TOP + row*(CELL+GAP) + 9}" fill="{MUTED}" font-size="10">{name}</text>')

    for i in range(WEEKS * 7):
        d = start + timedelta(days=i)
        if d > today:
            continue
        wk, row = divmod(i, 7)
        v = s["per_day"].get(d, 0)
        x, y = LEFT + wk * (CELL + GAP), TOP + row * (CELL + GAP)
        a(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="{COLORS[lvl(v)]}">'
          f'<title>{v} scrolls on {d.isoformat()}</title></rect>')

    ly = TOP + 7 * (CELL + GAP) + 16
    a(f'<text x="16" y="{ly+9}" fill="{MUTED}" font-size="10">tracked by webcam. no thumbs were harmed (they were).</text>')
    lx = w - 16 - 5 * (CELL + GAP) - 104
    a(f'<text x="{lx}" y="{ly+9}" fill="{MUTED}" font-size="10">Touch grass</text>')
    for i, c in enumerate(COLORS):
        a(f'<rect x="{lx + 62 + i*(CELL+GAP)}" y="{ly}" width="{CELL}" height="{CELL}" rx="2" fill="{c}"/>')
    a(f'<text x="{lx + 66 + 5*(CELL+GAP)}" y="{ly+9}" fill="{MUTED}" font-size="10">Cooked</text>')
    a('</svg>')
    return "\n".join(p)


def write_all():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(svg())
    return OUT
