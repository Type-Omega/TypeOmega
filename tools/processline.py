#!/usr/bin/env python3
"""Processing-line charts in the style of C0bra5's GTNH charts, for the lines Type Omega creates or changes, built from
the pack's real recipes (manifest/registry/pack/recipes.jsonl.gz).

    processline.py                 render every line in docs/processlines/*.toml into docs/processlines/png/
    processline.py <name> [...]    render only these lines

Each recipe is drawn as its machine's screen: inputs, arrow, outputs (icons from the website's renders), then total
EU, EU/t with the tier and time. Arrows: green = normal chain, purple = recycling loop, red = has to be primed,
blue = inputs, orange = outputs. A yellow box lists what the line needs supplied all the time.

A line file:

    title = "Aluminium Line"
    about = "One sentence on what the line makes and where it sits."
    products = ["gtceu:aluminium_ingot"]
    recycled = ["gtceu:sodium_hydroxide_dust"]       # loops back; drawn red ("prime it") where the line eats it first
    [passives]                                        # optional notes for the supply checklist
    "gtceu:bauxite_dust" = "Bauxite veins; the Ore Processing Plant gives the most."
    [[group]]
    name = "Bayer process"
    colour = "#e9c46a"                                # optional header colour
    recipes = ["typeomega:chemical_reactor/bayer_digestion", "..."]

Needs Graphviz (`dot`, built with cairo for the icons) and Pillow.
"""
from __future__ import annotations

import fnmatch
import gzip
import json
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PACK = Path(__file__).resolve().parents[1]
RECIPES = PACK / "manifest" / "registry" / "pack" / "recipes.jsonl.gz"
SRC = PACK / "docs" / "processlines"
OUT = SRC / "png"
SITE = Path.home() / "MineProjects" / "type-omega.github.io"
CORE_LANG = PACK.parent / "core" / "src" / "generated" / "resources" / "assets" / "typeomega" / "lang" / "en_us.json"
FONT = "/usr/share/fonts/liberation/LiberationSans-Regular.ttf"
FONT_B = "/usr/share/fonts/liberation/LiberationSans-Bold.ttf"

TIERS = ["ULV", "LV", "MV", "HV", "EV", "IV", "LuV", "ZPM", "UV", "UHV", "UEV", "UIV", "UXV", "OpV", "MAX"]
GREEN, PURPLE, RED, BLUE, ORANGE = "#8fe08f", "#c792ea", "#f07878", "#9cc8f5", "#f8b45c"
HEADER = {"electric_blast_furnace": "#a8e6a3", "primitive_blast_furnace": "#a8e6a3", "chemical_reactor": "#e6e6e6",
          "large_chemical_reactor": "#e6e6e6", "electrolyzer": "#f4b6c2", "distillation_tower": "#b8d8f0",
          "distillery": "#b8d8f0", "mixer": "#f6e2a0", "centrifuge": "#f9c89b", "coke_oven": "#d9b38c",
          "vacuum_freezer": "#8fb8e8", "arc_furnace": "#f0a868", "fermenter": "#c8e6a0", "extractor": "#d8d0f0"}
SHORT = {"large_chemical_reactor": "LCR", "chemical_reactor": "Chemical Reactor"}


def tier(eu: int) -> str:
    v = 8
    for t in TIERS:
        if eu <= v:
            return t
        v *= 4
    return "MAX"


_lang: dict | None = None


def name(ident: str) -> str:
    global _lang
    if _lang is None:
        _lang = json.loads(CORE_LANG.read_text(encoding="utf-8")) if CORE_LANG.exists() else {}
    ident = ident.lstrip("#")
    ns, path = ident.split(":", 1)
    for k in (f"item.{ns}.{path}", f"block.{ns}.{path}", f"material.{ns}.{path}"):
        if k in _lang:
            return _lang[k]
    return " ".join(w.upper() if w in ("lv", "mv", "hv", "ev", "iv") else w.capitalize()
                    for w in path.split("/")[-1].replace("_bucket", "").split("_"))


def icon(ident: str, fluid: bool) -> str | None:
    ident = ident.lstrip("#")
    if ":" not in ident:
        return None
    ns, path = ident.split(":", 1)
    cands = ([SITE / "img" / "fluids" / ns / f"{path}.png", SITE / "img" / "icons" / ns / f"{path}_bucket.png"] if fluid else
             [SITE / "img" / "icons" / ns / f"{path}.png", SITE / "textures" / ns / "item" / f"{path}.png",
              SITE / "textures" / ns / "block" / f"{path}.png"])
    return next((str(c) for c in cands if c.exists()), None)


def machine_icon(rtype: str, eu: int) -> str | None:
    t = rtype.split(":", 1)[1]
    base = SITE / "img" / "icons"
    for c in (base / "gtceu" / f"{tier(eu).lower()}_{t}.png", base / "gtceu" / f"{t}.png",
              base / "typeomega" / f"{t}.png", base / "gtna" / f"{t}.png"):
        if c.exists():
            return str(c)
    return None


def stacks(side: list) -> list:
    out = []
    for s in side:
        if s.get("item") or s.get("tag"):
            v = s.get("item") or s["tag"]
            v = v if isinstance(v, list) else [v]
            ident = next((x for x in v if x.startswith(("gtceu:", "typeomega:", "gtna:"))), v[0])
            out.append((ident if s.get("item") else "#" + ident, False, s.get("n", 1), s.get("chance")))
        elif s.get("fluid"):
            v = s["fluid"]
            v = v if isinstance(v, list) else [v]
            out.append((next((x for x in v if x.startswith("gtceu:")), v[0]), True, s.get("mb", 0), None))
    return [x for x in out if "circuit" not in x[0]]


def esc(t) -> str:
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def qty(fluid: bool, n) -> str:
    return f"{n:,} mB" if fluid else (f"{n}x" if n != 1 else "")


def slot(ident: str, fluid: bool, n, chance=None) -> str:
    img = icon(ident, fluid)
    bg = "#5d6b7a" if fluid else "#8b8b8b"
    inner = (f'<IMG SRC="{img}" SCALE="TRUE"/>' if img else
             f'<FONT POINT-SIZE="7" COLOR="#ffffff">{esc(name(ident))[:10]}</FONT>')
    q = qty(fluid, n) + (f" {chance // 100}%" if chance and chance < 10000 else "")
    return (f'<TD><TABLE BORDER="0" CELLSPACING="0" CELLPADDING="0"><TR><TD BGCOLOR="{bg}" WIDTH="34" HEIGHT="34" '
            f'FIXEDSIZE="TRUE" BORDER="1" COLOR="#373737">{inner}</TD></TR><TR><TD HEIGHT="12"><FONT POINT-SIZE="8">'
            f'{esc(q) or "&#160;"}</FONT></TD></TR></TABLE></TD>')


def card(r: dict) -> str:
    t = r["type"].split(":", 1)[1]
    eu = max([x.get("eu", 0) for x in r.get("tick_in", [])] or [0])
    dur = r.get("duration", 0)
    mname = SHORT.get(t, " ".join(w.capitalize() for w in t.split("_")))
    ins, outs = stacks(r["in"]), stacks(r["out"])
    micon = machine_icon(r["type"], eu)
    mimg = f'<TD WIDTH="22" HEIGHT="22" FIXEDSIZE="TRUE"><IMG SRC="{micon}" SCALE="TRUE"/></TD>' if micon else ""
    cells = ("".join(slot(*s) for s in ins) + '<TD><FONT POINT-SIZE="20" COLOR="#555555">&#8594;</FONT></TD>'
             + "".join(slot(*s) for s in outs))
    ncol = len(ins) + len(outs) + 1
    stats = (f"Total: {eu * dur:,} EU<BR/>Usage: {eu:,} EU/t ({tier(eu)})<BR/>Time: {dur / 20:g} secs" if eu else
             f"Time: {dur / 20:g} secs" if dur else "Crafting")
    heat = next((c.get("temperature") for c in r.get("conditions", []) if isinstance(c, dict) and c.get("temperature")), None)
    if heat:
        stats += f"<BR/>Heat: {heat:,} K"
    return (f'<<TABLE BORDER="2" COLOR="#2b2b2b" BGCOLOR="#c6c6c6" CELLSPACING="3" CELLPADDING="2">'
            f'<TR><TD COLSPAN="{ncol}" BGCOLOR="{HEADER.get(t, "#dcdcdc")}"><TABLE BORDER="0" CELLSPACING="2" '
            f'CELLPADDING="0"><TR>{mimg}<TD><B><FONT POINT-SIZE="11">{esc(mname)}</FONT></B></TD></TR></TABLE></TD></TR>'
            f'<TR>{cells}</TR><TR><TD COLSPAN="{ncol}" ALIGN="LEFT" BALIGN="LEFT" BGCOLOR="#e8e8e8">'
            f'<FONT POINT-SIZE="10">{stats}</FONT></TD></TR></TABLE>>')


def tag(text: str, fill: str) -> str:
    return (f'shape=box, style="filled", fillcolor="{fill}", color="#333333", penwidth=1, fontsize=10, '
            f'margin="0.10,0.04", label="{esc(text)}"')


def build(spec: dict, recipes: dict) -> tuple[str, list]:
    groups = []
    for g in spec["group"]:
        ids = []
        for pat in g["recipes"]:
            hit = sorted(i for i in recipes if fnmatch.fnmatchcase(i, pat))
            if not hit:
                raise SystemExit(f"{spec['title']}: no recipe matches {pat}")
            ids += [i for i in hit if i not in ids]
        groups.append((g["name"], g.get("colour", "#d9d9d9"), ids))
    order = [i for _, _, ids in groups for i in ids]
    made_by, eaten_by = {}, {}
    for i in order:
        for item, *_ in stacks(recipes[i]["out"]):
            made_by.setdefault(item, []).append(i)
        for item, *_ in stacks(recipes[i]["in"]):
            eaten_by.setdefault(item, []).append(i)
    products, recycled = set(spec.get("products", [])), set(spec.get("recycled", []))
    node = {i: f"r{k}" for k, i in enumerate(order)}
    L = ['digraph G {', 'graph [bgcolor="transparent", rankdir=LR, nodesep=0.5, ranksep=0.9, pad=0.4, newrank=true, '
         'fontname="Liberation Sans", splines=ortho, forcelabels=true];', 'node [fontname="Liberation Sans"];',
         'edge [penwidth=3, arrowsize=0.8, fontname="Liberation Sans", fontsize=9, fontcolor="#f0f0f0"];']
    for gi, (gname, colour, ids) in enumerate(groups):
        L.append(f'subgraph cluster_{gi} {{ label=<<TABLE BORDER="0" CELLPADDING="6" BGCOLOR="{colour}"><TR><TD>'
                 f'<B><FONT POINT-SIZE="16">{esc(gname)}</FONT></B></TD></TR></TABLE>>; labeljust=c; labelloc=t; '
                 'style=filled; fillcolor="#565656"; color="#9a9a9a"; penwidth=2; margin=24;')
        for i in ids:
            L.append(f'  "{node[i]}" [shape=plain, label={card(recipes[i])}];')
        L.append("}")
    inputs, k = {}, 0
    for i in order:
        for item, fluid, n, _ in stacks(recipes[i]["in"]):
            src = [p for p in made_by.get(item, []) if p != i]
            if src:
                for p in src:
                    loop = item in recycled or order.index(p) >= order.index(i)
                    L.append(f'"{node[p]}" -> "{node[i]}" [color="{PURPLE if loop else GREEN}", '
                             f'xlabel="{esc(name(item))}"];')
                if not any(order.index(p) < order.index(i) for p in src):
                    k += 1
                    L.append(f'"p{k}" [{tag("Prime: " + (qty(fluid, n) + " " + name(item)).strip(), RED)}]; '
                             f'"p{k}" -> "{node[i]}" [color="{RED}"];')
                continue
            k += 1
            if i in made_by.get(item, []):
                # EN: a seed the recipe gives back (more than it takes): prime it once, no steady supply.
                # PT: semente que a receita devolve (mais do que consome): basta iniciar, sem insumo contínuo.
                # ZH: 配方会返还（多于消耗）的晶种：只需初始投放，无需持续供应。
                L.append(f'"p{k}" [{tag("Prime: " + (qty(fluid, n) + " " + name(item)).strip(), RED)}]; '
                         f'"p{k}" -> "{node[i]}" [color="{RED}"];')
                continue
            inputs.setdefault(item, set()).add(i)
            L.append(f'"in{k}" [{tag((qty(fluid, n) + " " + name(item)).strip(), BLUE)}]; '
                     f'"in{k}" -> "{node[i]}" [color="{BLUE}"];')
        for item, fluid, n, _ in stacks(recipes[i]["out"]):
            if any(c != i for c in eaten_by.get(item, [])):
                continue
            k += 1
            label = (qty(fluid, n) + " " + name(item)).strip() + (" *" if item in products else "")
            L.append(f'"out{k}" [{tag(label, ORANGE)}]; "{node[i]}" -> "out{k}" [color="{ORANGE}"];')
    L.append('"start" [shape=rarrow, style=filled, fillcolor="#ffffff", color="#ffffff", fontsize=18, '
             f'label=<<B>Start Here</B>>, margin="0.25,0.25"]; "start" -> "{node[order[0]]}" [color="#ffffff"];')
    L.append("}")
    return "\n".join(L), sorted(inputs.items(), key=lambda kv: -len(kv[1]))


def wrap(draw, text, font, width):
    lines, line = [], ""
    for w in text.split():
        t = (line + " " + w).strip()
        if draw.textlength(t, font=font) > width and line:
            lines.append(line)
            line = w
        else:
            line = t
    return lines + ([line] if line else [])


def compose(graph_png: Path, spec: dict, inputs: list, out: Path) -> None:
    g = Image.open(graph_png).convert("RGBA")
    f_title, f_sub = ImageFont.truetype(FONT_B, 56), ImageFont.truetype(FONT_B, 34)
    f_bold, f_text = ImageFont.truetype(FONT_B, 22), ImageFont.truetype(FONT, 19)
    side, banner, lh = 620, 150, 26
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    notes = spec.get("passives", {})
    about = [("About this line:", True)] + [(a, False) for a in wrap(probe, spec.get("about", ""), f_text, side - 50)]
    check = [("Passive Supply Checklist:", True)]
    for item, users in inputs:
        check.append((f"• {name(item)}:", True))
        note = notes.get(item) or f"Used by {len(users)} step{'s' if len(users) > 1 else ''}; keep a steady supply."
        check += [("    " + ln, False) for ln in wrap(probe, note, f_text, side - 80)]
    legend = [("Legend:", True), ("Green: A normal processing chain", False), ("Purple: A recycling loop", False),
              ("Red: Something that needs to be primed", False), ("Blue: Inputs", False),
              ("Orange: Outputs (* = main product)", False)]
    box_h = lambda rows: len(rows) * lh + 30  # noqa: E731
    W = max(g.width + side + 70, 1600)
    H = banner + max(g.height + 40, 40 + sum(box_h(b) + 20 for b in (about, check, legend)))
    im = Image.new("RGBA", (W, H), "#4a4a4a")
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, banner], fill="#fdf2a6")
    d.line([0, banner, W, banner], fill="#2b2b2b", width=3)
    for text, font, y in ((spec["title"], f_title, 18), ("By: Type Omega", f_sub, 92)):
        d.text(((W - d.textlength(text, font=font)) / 2, y), text, fill="#111111", font=font)
    y = banner + 30
    for rows in (about, check, legend):
        h = box_h(rows)
        d.rectangle([20, y, 20 + side, y + h], fill="#fdf2a6", outline="#2b2b2b", width=2)
        for n, (text, bold) in enumerate(rows):
            d.text((36, y + 14 + n * lh), text, fill="#111111", font=f_bold if bold else f_text)
        y += h + 20
    im.alpha_composite(g, (side + 50, banner + 20))
    im.convert("RGB").save(out, optimize=True)


def main(argv: list[str]) -> int:
    with gzip.open(RECIPES, "rt", encoding="utf-8") as f:
        recipes = {r["id"]: r for r in map(json.loads, f)}
    OUT.mkdir(parents=True, exist_ok=True)
    files = [SRC / f"{n}.toml" for n in argv] if argv else sorted(SRC.glob("*.toml"))
    for f in files:
        spec = tomllib.loads(f.read_text(encoding="utf-8"))
        dot, inputs = build(spec, recipes)
        with tempfile.TemporaryDirectory() as tmp:
            gpng = Path(tmp) / "graph.png"
            r = subprocess.run(["dot", "-Tpng:cairo", "-Gdpi=110", "-o", str(gpng)], input=dot, text=True,
                               capture_output=True)
            if r.returncode:
                raise SystemExit(f"{f.stem}: dot failed: {r.stderr[:400]}")
            compose(gpng, spec, inputs, OUT / f"{f.stem}.png")
        print(OUT / f"{f.stem}.png")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
