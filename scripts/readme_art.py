"""Draw the animated pictures in README.md from saved results.

Needs fonttools and brotli, plus the Anek Latin font files (npm: @fontsource/anek-latin).
Usage: python scripts/readme_art.py <folder that holds @fontsource>
Text becomes outlines, so the pictures look the same everywhere and load nothing from outside.
"""
import json
import sys
from pathlib import Path

import pandas as pd
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/readme"
NAVY, SIGN, ORANGE, BLUE, TEAL, RED, WHITE, SOFT = (
    "#0b3f3e", "#ffc46b", "#f0a63c", "#6fa4f5", "#e8719f", "#ff8f8a", "#ffffff", "#a5c9c3")
DEPT = {"ENG": ORANGE, "TRD": BLUE, "SNT": TEAL}
CALM = "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"


class Pen:
    def __init__(self, folder: Path) -> None:
        self.f = {k: TTFont(folder / f"{n}/files/{n}-latin-{w}-normal.woff2")
                  for k, n, w in (("b", "anek-latin", 700), ("m", "anek-latin", 600), ("t", "anek-latin", 500))}

    def text(self, s: str, x: float, y: float, size: float, fill: str, face: str = "t", anchor: str = "start") -> str:
        font = self.f[face]
        glyphs, cmap, k = font.getGlyphSet(), font.getBestCmap(), size / font["head"].unitsPerEm
        names = [cmap[ord(c)] for c in s]
        width = sum(glyphs[n].width for n in names) * k
        x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
        pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
        for n in names:
            glyphs[n].draw(TransformPen(pen, (k, 0, 0, -k, x, y)))
            x += glyphs[n].width * k
        return f'<path fill="{fill}" d="{pen.getCommands()}"/>'


def svg(w: int, h: int, label: str, css: str, body: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="{label}"><title>{label}</title><style>{css}{CALM}</style>{body}</svg>\n')


def train(scale: float = 1) -> str:
    """A train whose nose is at x = 0 and whose wheels stand on y = 0."""
    cars = "".join(f'<rect x="{-158 - 80 * i}" y="-30" width="76" height="25" rx="3" fill="{c}"/>'
                   + "".join(f'<rect x="{-152 - 80 * i + 17 * j}" y="-24" width="11" height="8" rx="1" fill="{NAVY}"/>'
                             for j in range(4)) for i, c in enumerate((BLUE, BLUE, TEAL, TEAL)))
    wheels = "".join(f'<circle cx="{x}" cy="-3" r="3.6" fill="{SOFT}"/>'
                     for x in (-16, -58, *(-158 - 80 * i + s for i in range(4) for s in (18, 58))))
    loco = (f'<path d="M-76-5V-32H-22Q-4-30 0-10V-5Z" fill="{ORANGE}"/><path d="M-26-27h6q9 2 12 11h-18z" fill="{NAVY}"/>'
            f'<rect x="-70" y="-15" width="60" height="4" fill="{SIGN}"/>')
    return f'<g transform="scale({scale})">{cars}{loco}{wheels}</g>'


def track(w: int, y: int) -> str:
    return (f'<path d="M0 {y + 5}H{w}" stroke="#2f6e6b" stroke-width="7" stroke-dasharray="6 14"/>'
            f'<path d="M0 {y}H{w}" stroke="{SOFT}" stroke-width="3"/>')


def banner(p: Pen) -> str:
    d = json.loads((ROOT / "results/corridors/SEGM-BPQ.json").read_text())
    plan, km, day = d["plans"]["robust"], d["net"]["km"], 4 * 1440
    x0, x1, y0, y1 = 610, 1240, 40, 330

    def tx(t: float) -> float:
        return x0 + (t - day) / 1440 * (x1 - x0)

    def ky(k: float) -> float:
        return y0 + k / km[-1] * (y1 - y0)

    grid = "".join(f'<path d="M{x0} {ky(k):.1f}H{x1}" stroke="#1d5553"/>' for k in km)
    lines = []
    for tr in plan["trains"]:
        pts = tr[5]
        if tr[3] != "DN" or not any(day <= t < day + 1440 for t in pts):
            continue
        xy = [(tx(t), ky(km[(i + 1) // 2])) for i, t in enumerate(pts)]
        lines.append((min(pts), tr[2], "M" + "L".join(f"{x:.0f} {y:.0f}" for x, y in xy)))
    lines.sort()
    paths = "".join(
        f'<path class="t" pathLength="1" style="animation-delay:{.05 * i:.2f}s" d="{path}" '
        f'stroke="{"#5f9a93" if kind == "FREIGHT" else WHITE}" stroke-width="{1.2 if kind == "FREIGHT" else 1.7}"/>'
        for i, (_, kind, path) in enumerate(lines))
    blocks, n = "", 0
    for b in plan["blocks"]:
        if b["line"] != "DN" or b["start"] // 1440 != 4:
            continue
        x, y = tx(b["start"]), ky(km[b["section"]])
        w, h = min(tx(b["end"]), x1) - x, ky(km[b["section"] + 1]) - y
        kinds = sorted({j[:3] for j in b["jobs"]})
        blocks += f'<g class="b" style="animation-delay:{.18 * n:.2f}s">' + "".join(
            f'<rect x="{x:.1f}" y="{y + i * h / len(kinds) + 1:.1f}" width="{w:.1f}" height="{h / len(kinds) - 1:.1f}" '
            f'fill="{DEPT[k]}"/>' for i, k in enumerate(kinds)) + "</g>"
        n += 1
    ty, sx = 432, 760
    signal = (f'<path d="M{sx} {ty}V{ty - 66}" stroke="{SOFT}" stroke-width="4"/>'
              f'<rect x="{sx - 11}" y="{ty - 104}" width="22" height="42" rx="6" fill="#062c2b" stroke="{SOFT}"/>'
              f'<circle class="r" cx="{sx}" cy="{ty - 93}" r="7" fill="{RED}"/>'
              f'<circle class="g" cx="{sx}" cy="{ty - 73}" r="7" fill="#4fd6a8"/>')
    work = (f'<g class="w"><rect x="{sx + 130}" y="{ty - 34}" width="230" height="28" rx="3" fill="{SIGN}"/>'
            + "".join(f'<path d="M{sx + 142 + 32 * i} {ty - 6}l14-28h13l-14 28z" fill="{NAVY}"/>' for i in range(7))
            + p.text("Line closed for repair", sx + 245, ty - 45, 21, SIGN, "t", "middle") + "</g>")
    css = f"""
.t{{fill:none;stroke-dasharray:1;animation:d 14s linear infinite both}}
.b{{transform-box:fill-box;transform-origin:50% 100%;animation:b 14s ease-out infinite both}}
@keyframes d{{0%{{stroke-dashoffset:1}}14%,96%{{stroke-dashoffset:0;opacity:1}}100%{{stroke-dashoffset:0;opacity:0}}}}
@keyframes b{{0%,22%{{transform:scaleY(0);opacity:0}}26%,96%{{transform:none;opacity:1}}100%{{transform:none;opacity:0}}}}
.go{{transform:translate({sx - 22}px,{ty}px);animation:go 14s infinite both}}
@keyframes go{{0%{{transform:translate(-20px,{ty}px);animation-timing-function:cubic-bezier(.2,.5,.3,1)}}
32%,62%{{transform:translate({sx - 22}px,{ty}px);animation-timing-function:cubic-bezier(.6,0,.9,.6)}}
90%,100%{{transform:translate(1800px,{ty}px)}}}}
.r{{animation:r 14s step-end infinite}}.g{{opacity:.15;animation:g 14s step-end infinite}}.w{{animation:w 14s infinite}}
@keyframes r{{0%,100%{{opacity:1}}60%{{opacity:.15}}}}@keyframes g{{0%,100%{{opacity:.15}}60%{{opacity:1}}}}
@keyframes w{{0%,54%{{opacity:1}}58%,97%{{opacity:0}}100%{{opacity:1}}}}"""
    body = (f'<defs><clipPath id="c"><rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}"/></clipPath></defs>'
            f'<rect width="1280" height="460" rx="14" fill="{NAVY}"/>'
            f'<rect x="48" y="52" width="380" height="112" rx="8" fill="{SIGN}"/>'
            f'<rect x="56" y="60" width="364" height="96" rx="4" fill="none" stroke="#111" stroke-width="2.5"/>'
            + p.text("Blockwise", 238, 132, 72, "#111", "b", "middle")
            + p.text("When can the line be", 48, 228, 46, WHITE, "m") + p.text("closed for repair?", 48, 274, 46, WHITE, "m")
            + p.text("Plans track repairs around real trains,", 48, 318, 23, SOFT)
            + p.text("on main lines across India.", 48, 348, 23, SOFT)
            + grid + f'<g clip-path="url(#c)">{paths}{blocks}</g>'
            + p.text("Real timetable, simulated repairs: Sevagram to Balharshah, one day", x1, 24, 17, SOFT, "t", "end")
            + track(1280, ty) + work + signal + f'<g class="go">{train()}</g>')
    return svg(1280, 460, "Blockwise. When can the line be closed for repair? A train waits at a red signal while the line "
               "is closed for repair, below a train graph with repair blocks between the trains.", css, body)


def results(p: Pen) -> str:
    # The two methods without a setting come from the raw runs, the others from the cross-tested comparison.
    runs = pd.read_csv(ROOT / "results/national.csv.gz")
    raw = {m: 100 * runs[runs.method == m].groupby("corridor")["fail: base"].mean().mean() for m in ("requested", "normal")}
    v = {r["rival"]: r for r in json.loads((ROOT / "results/evidence.json").read_text())["rivals"]}
    rows = [("Book what is asked for", raw["requested"], "#6f9d97"), ("Optimised, no buffer", raw["normal"], "#6f9d97"),
            ("Best tuned simple rule", 100 * v["greedy"]["rival_fail"], "#6f9d97"),
            ("Optimised with padding", 100 * v["padded"]["rival_fail"], BLUE), ("Blockwise", 100 * v["padded"]["robust_fail"], SIGN)]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for name, val, _ in rows:
        if f"{val:.1f} %" not in readme:
            raise SystemExit(f"README.md does not say {val:.1f} % for {name}")
    x, full = 360, 8.4
    body = f'<rect width="1100" height="440" rx="14" fill="{NAVY}"/>' + p.text("Weeks that fall apart", 40, 62, 44, WHITE, "m")
    body += p.text("60 unseen simulated weeks, lower is better", 1060, 60, 22, SOFT, "t", "end")
    for i, (name, val, c) in enumerate(rows):
        y, me = 96 + 58 * i, name == "Blockwise"
        body += p.text(name, 340, y + 30, 25, SIGN if me else WHITE, "t", "end")
        body += f'<rect class="a" style="animation-delay:{.15 * i:.2f}s" x="{x}" y="{y}" width="{val * full:.0f}" height="42" rx="4" fill="{c}"/>'
        body += (f'<g class="n" style="animation-delay:{.15 * i:.2f}s">'
                 + p.text(f"{val:.1f} %", x + val * full + 14, y + 33, 34, SIGN if me else WHITE, "b") + "</g>")
    lim = x + 15 * full
    body += f'<path d="M{lim:.0f} 88V326M{lim:.0f} 374V392" stroke="{RED}" stroke-width="3" stroke-dasharray="8 6"/>'
    body += p.text("Blockwise's promise: at most 15 %", lim, 420, 22, "#ff8080", "t", "middle")
    css = """.a{transform-box:fill-box;transform-origin:0 50%;animation:a 10s cubic-bezier(.2,.7,.2,1) infinite both}
.n{animation:n 10s infinite both}@keyframes a{0%{transform:scaleX(0)}14%,97%{transform:none}100%{transform:scaleX(0)}}
@keyframes n{0%,10%{opacity:0}16%,96%{opacity:1}100%{opacity:0}}"""
    return svg(1100, 440, "Share of simulated weeks that fail: requested 69.5 %, optimised without buffer 42.1 %, tuned simple rule "
               "29.8 %, optimised with padding 17.9 %, Blockwise 8.5 %", css, body)


def route(p: Pen) -> str:
    stops = [("Timetable", "real trains", BLUE), ("Predict", "how long jobs take", TEAL), ("Price", "every possible slot", ORANGE),
             ("Optimise", "best set of closures", SIGN), ("Check", "14 rules, own code", RED), ("Decide", "a person says yes", WHITE)]
    y, gap = 92, 188
    body = f'<rect width="1140" height="190" rx="14" fill="{NAVY}"/><path d="M100 {y}H1040" stroke="#2b615f" stroke-width="10" stroke-linecap="round"/>'
    body += f'<path class="l" pathLength="1" d="M100 {y}H1040" stroke="{SIGN}" stroke-width="10" stroke-linecap="round"/>'
    for i, (a, b, c) in enumerate(stops):
        x = 100 + gap * i
        body += (f'<circle class="p" style="animation-delay:{i * 1.28:.2f}s" cx="{x}" cy="{y}" r="17" fill="{NAVY}" stroke="{c}" stroke-width="8"/>'
                 + p.text(a, x, 52, 34, c, "m", "middle") + p.text(b, x, 146, 19, SOFT, "t", "middle"))
    css = """.l{stroke-dasharray:1;animation:l 10s linear infinite both}@keyframes l{0%{stroke-dashoffset:1}64%,94%{stroke-dashoffset:0;opacity:1}100%{stroke-dashoffset:0;opacity:0}}
.p{transform-box:fill-box;transform-origin:center;animation:p 10s infinite both}@keyframes p{0%,100%{transform:none}3%{transform:scale(1.5)}9%{transform:none}}"""
    return svg(1140, 190, "Timetable, predict, price, optimise, check, decide", css, body)


def divider() -> str:
    css = """.m{transform:translate(700px,40px);animation:m 16s linear infinite}
@keyframes m{0%{transform:translate(-10px,40px)}100%{transform:translate(1620px,40px)}}"""
    return svg(1200, 54, "A train passes", css, f'<rect width="1200" height="54" rx="10" fill="{NAVY}"/>' + track(1200, 40) + f'<g class="m">{train()}</g>')


if __name__ == "__main__":
    pen = Pen(Path(sys.argv[1]))
    OUT.mkdir(parents=True, exist_ok=True)
    for name, art in (("banner", banner(pen)), ("results", results(pen)), ("route", route(pen)), ("divider", divider())):
        (OUT / f"{name}.svg").write_text(art, encoding="utf-8")
        print(name, len(art) // 1024, "KB")
