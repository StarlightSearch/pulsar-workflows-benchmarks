"""Draw the pass-rate bar chart from graded results files, one bar per file.

    python3 bench/chart.py results/baseline.jsonl results/baseline-confirm.jsonl \
        results/workflow.jsonl results/chart.svg

The files are drawn in the order given, with the names and colors in SERIES.

Stdlib only. Tickets are grouped by how many writes the gold answer makes,
and every bar is labelled with its passes out of its tickets.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from grade import ROOT, grade, load_results  # noqa: E402

SERIES = [
    ("Baseline (no procedure)", "#257de0"),
    ("Baseline + confirmation rule", "#00b894"),
    ("Pulsar Workflows", "#f47230"),
]
INK, INK2, GRID, AXIS, SURFACE = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#ffffff"


def groups(expected, tasks):
    def n(t):
        return len(expected[t]["writes"])
    return [
        ("All tickets", tasks),
        ("No write needed", [t for t in tasks if n(t) == 0]),
        ("One write", [t for t in tasks if n(t) == 1]),
        ("Two or more writes", [t for t in tasks if n(t) >= 2]),
    ]


def rounded_top(x, y, w, h, r=4):
    if h <= 0:
        return ""
    r = min(r, h, w / 2)
    return (f"M{x:.1f},{y + h:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} "
            f"H{x + w - r:.1f} Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f} V{y + h:.1f} Z")


def main():
    *paths, out = sys.argv[1:]
    assert len(paths) == len(SERIES), f"give {len(SERIES)} results files, then the output path"
    expected = json.load(open(os.path.join(ROOT, "tasks", "expected.json")))
    graded = [grade(load_results(p), expected) for p in paths]
    tasks = sorted(graded[0], key=int)
    for g in graded[1:]:
        assert sorted(g, key=int) == tasks, "every file must cover the same tickets"

    W, H = 760, 440
    left, right, top, bottom = 64, 24, 116, 64
    pw, ph = W - left - right, H - top - bottom
    gs = groups(expected, tasks)
    slot = pw / len(gs)
    bw, gap = 38, 2

    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
         f'font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif">',
         f'<rect width="{W}" height="{H}" fill="{SURFACE}"/>',
         f'<text x="{left}" y="34" font-size="18" font-weight="600" fill="{INK}">'
         f'tau2-bench retail: tickets resolved, {len(tasks)} tickets, one run each</text>',
         f'<text x="{left}" y="56" font-size="13" fill="{INK2}">'
         f'A ticket passes when the store database ends up identical to the gold answer. Model: GPT-6.1 Terra.</text>']
    lx = left
    for name, color in SERIES:
        s.append(f'<rect x="{lx}" y="76" width="12" height="12" rx="3" fill="{color}"/>')
        s.append(f'<text x="{lx + 18}" y="86" font-size="13" fill="{INK2}">{name}</text>')
        lx += 18 + len(name) * 7.0 + 24
    for pct in (0, 25, 50, 75, 100):
        y = top + ph * (1 - pct / 100)
        s.append(f'<line x1="{left}" x2="{W - right}" y1="{y:.1f}" y2="{y:.1f}" '
                 f'stroke="{AXIS if pct == 0 else GRID}" stroke-width="1"/>')
        s.append(f'<text x="{left - 8}" y="{y + 4:.1f}" font-size="12" fill="{INK2}" text-anchor="end">{pct}%</text>')
    for i, (label, ts) in enumerate(gs):
        cx = left + slot * (i + 0.5)
        x0 = cx - (len(graded) * bw + (len(graded) - 1) * gap) / 2
        for j, g in enumerate(graded):
            passed = sum(all(r["passed"] for r in g[t][:1]) for t in ts)
            h = ph * passed / len(ts)
            x = x0 + j * (bw + gap)
            y = top + ph - h
            path = rounded_top(x, y, bw, h)
            if path:
                s.append(f'<path d="{path}" fill="{SERIES[j][1]}"><title>{SERIES[j][0]}, {label}: '
                         f'{passed} of {len(ts)}</title></path>')
            s.append(f'<text x="{x + bw / 2:.1f}" y="{y - 8:.1f}" font-size="13" font-weight="600" '
                     f'fill="{INK}" text-anchor="middle">{passed}/{len(ts)}</text>')
        s.append(f'<text x="{cx:.1f}" y="{top + ph + 22}" font-size="13" fill="{INK}" text-anchor="middle">{label}</text>')
        s.append(f'<text x="{cx:.1f}" y="{top + ph + 40}" font-size="12" fill="{INK2}" text-anchor="middle">'
                 f'{len(ts)} tickets</text>')
    s.append("</svg>")
    open(out, "w").write("\n".join(s) + "\n")
    print("wrote", out)


if __name__ == "__main__":
    main()
