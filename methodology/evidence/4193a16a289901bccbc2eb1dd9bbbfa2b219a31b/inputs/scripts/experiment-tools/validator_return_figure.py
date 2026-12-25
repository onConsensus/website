"""Draw the validator-return threshold figure from the committed result (#130, C10a).

Reads reported.hypotheses.H2_shared_member_threshold_per_delay from
methodology/experiment-validator-return/result.json and writes two static SVGs of the same chart: r*(d), the
latest return tick of E at which the exit was still applied by the last logical tick, at each message delay d,
for maintenance on a voter shared by both rosters. One bar per delay: a return at or below the bar was applied in
time. The wide file is for tablet and desktop columns, the narrow one for phones (the article picks one with
<picture>), so the labels stay readable at 320 px.

The figure is bound in claims.json (figures.thresholds -> table thresholds); the article shows the bound table next
to it, so the numbers a reader can check stay in that table.

    python3 -I scripts/experiment-tools/validator_return_figure.py            # write both SVGs
    python3 -I scripts/experiment-tools/validator_return_figure.py --check    # exit 1 if either is stale or missing

Standard library only. The output is deterministic, byte for byte. The SVGs are drawn as a light "plate" (their
own paper background, ink and accent from the site's light tokens), because an <img> cannot follow the page's
theme switch.
"""

import argparse
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "methodology/experiment-validator-return"
RESULT = STUDY / "result.json"
IMAGES = ROOT / "images/experiments"
SHARED = "ABC"


def _cases():
    spec = importlib.util.spec_from_file_location("validator_return_cases", STUDY / "cases.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HORIZON = _cases().TICKS  # the registered observation limit, logical ticks

# Light tokens of _sass/_tokens.scss.
PAPER, INK, MUTED, ACCENT, GRID = "#ece8de", "#1a1a1a", "#6b6258", "#b8412e", "#c9c2b1"
FONT = "'IBM Plex Mono', SFMono-Regular, Menlo, Consolas, monospace"

# name -> (file, width, height, font size, left margin, bottom margin), in viewBox units.
VARIANTS = {
    "wide": ("validator-return-thresholds.svg", 560, 330, 13, 64, 58),
    "narrow": ("validator-return-thresholds-narrow.svg", 320, 300, 13, 60, 58),
}
TOP, RIGHT = 30, 16
TITLE = ("Latest return tick of E at which the exit was still applied in time, at each message delay, "
         "with a shared voter in maintenance")


def thresholds(result):
    """{delay: r*} for the shared voters, after checking that H2 held and the values can be drawn."""
    h2 = result["reported"]["hypotheses"]["H2_shared_member_threshold_per_delay"]
    if h2.get("holds") is not True or h2.get("counter_examples"):
        raise ValueError("H2 does not hold in this result (holds is not true, or there are counter-examples); "
                         "a single threshold per delay would misstate it")
    out = {}
    for delay, members in h2["thresholds_by_delay"].items():
        values = {members.get(m) for m in SHARED}
        if len(values) != 1:
            raise ValueError(f"delay {delay}: shared voters disagree ({members}); the figure would misstate them")
        value = values.pop()
        if type(value) is not int or not 0 <= value <= HORIZON:
            raise ValueError(f"delay {delay}: threshold {value!r} is not an integer tick in [0, {HORIZON}]")
        out[int(delay)] = value
    if len(out) < 2:
        raise ValueError(f"need at least two delays to draw, got {sorted(out)}")
    return dict(sorted(out.items()))


def svg(points, variant):
    _, width, height, font, left, bottom = VARIANTS[variant]
    delays = list(points)
    x0, x1, y0, y1 = left, width - RIGHT, height - bottom, TOP
    band = (x1 - x0) / len(delays)
    bar = min(36.0, band * 0.42)
    ys = lambda r: y0 - (y0 - y1) * r / HORIZON
    fmt = lambda v: f"{v:.1f}".rstrip("0").rstrip(".")
    step = 6 if HORIZON % 6 == 0 else max(1, HORIZON // 4)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'role="img" aria-labelledby="t" font-family="{FONT}" font-size="{font}">',
        f'<title id="t">{TITLE}</title>',
        f'<rect width="{width}" height="{height}" fill="{PAPER}"/>',
    ]
    for tick in range(0, HORIZON + 1, step):  # recessive grid
        y = fmt(ys(tick))
        out.append(f'<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<text x="{x0 - 8}" y="{y}" dy="4" text-anchor="end" fill="{MUTED}">{tick}</text>')
    for i, d in enumerate(delays):
        cx = x0 + band * (i + 0.5)
        top, r = ys(points[d]), 3.0
        # A bar with a 3-unit rounded top, anchored to the baseline.
        out.append(f'<path d="M{fmt(cx - bar / 2)},{fmt(y0)} V{fmt(top + r)} '
                   f'Q{fmt(cx - bar / 2)},{fmt(top)} {fmt(cx - bar / 2 + r)},{fmt(top)} '
                   f'H{fmt(cx + bar / 2 - r)} Q{fmt(cx + bar / 2)},{fmt(top)} {fmt(cx + bar / 2)},{fmt(top + r)} '
                   f'V{fmt(y0)} Z" fill="{ACCENT}"/>')
        out.append(f'<text x="{fmt(cx)}" y="{fmt(top - 6)}" text-anchor="middle" fill="{INK}">{points[d]}</text>')
        out.append(f'<text x="{fmt(cx)}" y="{fmt(y0 + 18)}" text-anchor="middle" fill="{MUTED}">{d}</text>')
    out += [
        f'<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y0}" stroke="{INK}" stroke-width="1"/>',
        f'<text x="{fmt((x0 + x1) / 2)}" y="{height - 12}" text-anchor="middle" fill="{INK}">'
        'message delay d (logical ticks)</text>',
        f'<text transform="translate(16 {fmt((y0 + y1) / 2)}) rotate(-90)" text-anchor="middle" fill="{INK}">'
        'r*(d), logical tick</text>',
        "</svg>",
    ]
    return ("\n".join(out) + "\n").encode("utf-8")


def outputs(result):
    points = thresholds(result)
    return {IMAGES / VARIANTS[name][0]: svg(points, name) for name in VARIANTS}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if a committed SVG differs or is missing")
    args = parser.parse_args(argv)
    try:
        wanted = outputs(json.loads(RESULT.read_text(encoding="utf-8")))
    except (ValueError, KeyError) as error:
        print(f"validator_return_figure: {error}", file=sys.stderr)
        return 1
    tool = Path(__file__).resolve().relative_to(ROOT)
    status = 0
    for path, data in wanted.items():
        name = path.relative_to(ROOT)
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                print(f"{name} is stale or missing; run python3 -I {tool}", file=sys.stderr)
                status = 1
            else:
                print(f"{name}: up to date")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            print(f"wrote {name}")
    return status


if __name__ == "__main__":
    sys.exit(main())
