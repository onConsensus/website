"""Draw the validator-return threshold figure from the committed result (#130, C10a).

Reads reported.hypotheses.H2_shared_member_threshold_per_delay.thresholds_by_delay from
methodology/experiment-validator-return/result.json and writes a static SVG: r*(d), the latest
return tick of E at which the exit was still applied by logical tick 24, against the message
delay d, for maintenance on a voter shared by both rosters. The figure is bound in claims.json
(figures.thresholds -> table thresholds); the article shows the bound table next to it, so the
numbers a reader can check stay in that table.

    python3 -I scripts/experiment-tools/validator_return_figure.py            # write the SVG
    python3 -I scripts/experiment-tools/validator_return_figure.py --check    # fail if it is stale

Standard library only. The output is deterministic: the same result.json gives the same bytes.
The SVG is drawn as a light "plate" (its own paper background, ink and accent from the site's
light tokens), because an <img> cannot follow the page's theme switch.
"""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
RESULT = ROOT / "methodology/experiment-validator-return/result.json"
OUTPUT = ROOT / "images/experiments/validator-return-thresholds.svg"
SHARED = "ABC"
HORIZON = 24  # the registered observation limit, logical ticks

# Light tokens of _sass/_tokens.scss.
PAPER, INK, MUTED, ACCENT, RULE_SOFT = "#ece8de", "#1a1a1a", "#6b6258", "#b8412e", "#c9c2b1"
FONT = "'IBM Plex Mono', SFMono-Regular, Menlo, Consolas, monospace"

WIDTH, HEIGHT = 400, 290
LEFT, RIGHT, TOP, BOTTOM = 52, 22, 22, 56  # plot margins inside the viewBox


def thresholds(result):
    """{delay: r*} for the shared voters; every shared voter must give the same threshold."""
    by_delay = result["reported"]["hypotheses"]["H2_shared_member_threshold_per_delay"]["thresholds_by_delay"]
    out = {}
    for delay, members in sorted(by_delay.items(), key=lambda item: int(item[0])):
        values = {members[m] for m in SHARED}
        if len(values) != 1 or None in values:
            raise ValueError(f"delay {delay}: shared voters disagree or have no threshold ({members}); "
                             "the one-line figure would misstate them")
        out[int(delay)] = values.pop()
    return out


def svg(points):
    delays = sorted(points)
    x0, x1 = LEFT, WIDTH - RIGHT
    y0, y1 = HEIGHT - BOTTOM, TOP
    xs = lambda d: x0 + (x1 - x0) * (d - delays[0]) / (delays[-1] - delays[0])
    ys = lambda r: y0 - (y0 - y1) * r / HORIZON
    fmt = lambda v: f"{v:.1f}".rstrip("0").rstrip(".")
    line = " ".join(f"{fmt(xs(d))},{fmt(ys(points[d]))}" for d in delays)
    area = f"{fmt(xs(delays[0]))},{fmt(y0)} {line} {fmt(xs(delays[-1]))},{fmt(y0)}"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}" '
        f'role="img" font-family="{FONT}" font-size="13">',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="{PAPER}"/>',
    ]
    for tick in range(0, HORIZON + 1, 6):  # recessive grid at the plotted values
        y = fmt(ys(tick))
        out.append(f'<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" stroke="{RULE_SOFT}" stroke-width="1"/>')
        out.append(f'<text x="{x0 - 8}" y="{y}" dy="4" text-anchor="end" fill="{MUTED}">{tick}</text>')
    for d in delays:
        out.append(f'<text x="{fmt(xs(d))}" y="{y0 + 20}" text-anchor="middle" fill="{MUTED}">{d}</text>')
    out += [
        f'<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y0}" stroke="{INK}" stroke-width="1"/>',
        f'<polygon points="{area}" fill="{ACCENT}" fill-opacity="0.12"/>',
        f'<polyline points="{line}" fill="none" stroke="{ACCENT}" stroke-width="2" stroke-linejoin="round"/>',
    ]
    for d in delays:
        out.append(f'<circle cx="{fmt(xs(d))}" cy="{fmt(ys(points[d]))}" r="4.5" fill="{ACCENT}" '
                   f'stroke="{PAPER}" stroke-width="2"/>')
    mid = delays[len(delays) // 2]
    out += [
        f'<text x="{fmt(xs(mid) - 34)}" y="{fmt(ys(points[mid] / 3))}" text-anchor="middle" fill="{INK}">applied</text>',
        f'<text x="{fmt(xs(mid) - 34)}" y="{fmt(ys(points[mid] / 3) + 16)}" text-anchor="middle" fill="{INK}">in time</text>',
        f'<text x="{fmt(xs(mid) + 40)}" y="{fmt(ys(points[mid]) - 16)}" text-anchor="middle" fill="{MUTED}">not applied</text>',
        f'<text x="{fmt((x0 + x1) / 2)}" y="{HEIGHT - 10}" text-anchor="middle" fill="{INK}">message delay d (logical ticks)</text>',
        f'<text transform="translate(14 {fmt((y0 + y1) / 2)}) rotate(-90)" text-anchor="middle" fill="{INK}">'
        'return tick of E, r*(d)</text>',
        "</svg>",
    ]
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if the committed SVG differs")
    args = parser.parse_args(argv)
    text = svg(thresholds(json.loads(RESULT.read_text(encoding="utf-8"))))
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else None
        if current != text:
            print(f"{OUTPUT.relative_to(ROOT)} is stale; run {Path(__file__).relative_to(ROOT)}", file=sys.stderr)
            return 1
        print(f"{OUTPUT.relative_to(ROOT)}: up to date")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
