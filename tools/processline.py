#!/usr/bin/env python3
"""Processing-line flowcharts in the style of the GregTech community charts (Voyager "Plat-Line"), built from the
recipes the pack really has (manifest/registry/pack/recipes.jsonl.gz).

    processline.py                 render every line in docs/processlines/*.toml into docs/processlines/png/
    processline.py <name> [...]    render only these lines

A line file names its recipes by id (or by a shell pattern on the id) and groups them into boxed sub-lines:

    title = "Aluminium-Line"
    about = "Bauxite to aluminium: the Bayer process and the Hall-Héroult cell."
    products = ["gtceu:aluminium_ingot"]          # drawn green; anything else left over is a byproduct
    recycled = ["gtceu:sodium_hydroxide_dust"]    # drawn yellow even when the line also takes it from outside
    [[group]]
    name = "Bayer"
    recipes = ["typeomega:*bayer*"]

Colours follow the Voyager legend: red input, yellow recycled, purple byproduct, green output, teal intermediate,
navy machine (tier from the recipe's EU/t). Needs Graphviz (`dot`) and rsvg-convert.
"""
from __future__ import annotations

import fnmatch
import gzip
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
RECIPES = PACK / "manifest" / "registry" / "pack" / "recipes.jsonl.gz"
SRC = PACK / "docs" / "processlines"
OUT = SRC / "png"
CORE_LANG = PACK.parent / "core" / "src" / "generated" / "resources" / "assets" / "typeomega" / "lang" / "en_us.json"

TIERS = ["ULV", "LV", "MV", "HV", "EV", "IV", "LuV", "ZPM", "UV", "UHV", "UEV", "UIV", "UXV", "OpV", "MAX"]
STYLE = {  # fill, border, text
    "input": ("#4a2426", "#a0545a", "#f2e6e6"),
    "recycled": ("#5c4a08", "#9c8420", "#fff6d8"),
    "byproduct": ("#3a3142", "#7d6a8e", "#ece4f2"),
    "output": ("#1f3320", "#4f7a4f", "#e8f5e8"),
    "intermediate": ("#173f4c", "#3f8aa0", "#e6f6fa"),
    "machine": ("#1c2436", "#4e6290", "#e8ecf8"),
}
SHORT = {"large_chemical_reactor": "LCR", "chemical_reactor": "Chemical Reactor", "electric_blast_furnace": "EBF",
         "distillation_tower": "Distillation Tower", "thermal_centrifuge": "Thermal Centrifuge"}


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
    path = path.replace("_bucket", "")
    return " ".join(w.upper() if w in ("lv", "mv", "hv", "ev", "iv") else w.capitalize() for w in path.split("_"))


def machine(r: dict) -> str:
    t = r["type"].split(":", 1)[1]
    label = SHORT.get(t, " ".join(w.capitalize() for w in t.split("_")))
    eu = max([x.get("eu", 0) for x in r.get("tick_in", [])] or [0])
    return f"{label} ({tier(eu)})" if eu else label


def load_recipes() -> dict:
    with gzip.open(RECIPES, "rt", encoding="utf-8") as f:
        return {r["id"]: r for r in map(json.loads, f)}


def stacks(side: list) -> list:
    out = []
    for s in side:
        if s.get("item") or s.get("tag"):
            ident = s["item"][0] if s.get("item") else "#" + (s["tag"][0] if isinstance(s["tag"], list) else s["tag"])
            out.append((ident, f'{s.get("n", 1)}x' if s.get("n", 1) != 1 else ""))
        elif "fluid" in s:
            out.append((s["fluid"][0], f'{s.get("mb", 0)} mB'))
    return out


def esc(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build(spec: dict, recipes: dict) -> str:
    groups = []
    for g in spec["group"]:
        ids = []
        for pat in g["recipes"]:
            hit = sorted(i for i in recipes if fnmatch.fnmatchcase(i, pat))
            if not hit:
                raise SystemExit(f"{spec['title']}: no recipe matches {pat}")
            ids += [i for i in hit if i not in ids]
        groups.append((g["name"], ids))
    used = [recipes[i] for _, ids in groups for i in ids]
    made = {s for r in used for s, _ in stacks(r["out"])}
    eaten = {s for r in used for s, _ in stacks(r["in"])}
    products = set(spec.get("products", []))
    recycled = set(spec.get("recycled", []))

    def kind(item: str) -> str:
        if item in products: return "output"
        if item in recycled: return "recycled"
        if item in made and item in eaten: return "intermediate"
        if item in made: return "byproduct"
        return "input"

    def node(nid: str, k: str, label: str) -> str:
        fill, border, text = STYLE[k]
        if k == "machine":
            return (f'"{nid}" [shape=plain, label=<<TABLE BORDER="1" COLOR="{border}" CELLBORDER="0" CELLSPACING="0" '
                    f'CELLPADDING="8" BGCOLOR="{fill}"><TR><TD BGCOLOR="{border}" WIDTH="4"></TD>'
                    f'<TD><FONT COLOR="{text}" POINT-SIZE="13">{esc(label)}</FONT></TD>'
                    f'<TD BGCOLOR="{border}" WIDTH="4"></TD></TR></TABLE>>];')
        return (f'"{nid}" [shape=box, style="rounded,filled", fillcolor="{fill}", color="{border}", penwidth=1.6, '
                f'fontcolor="{text}", fontsize=12, margin="0.18,0.10", label=<{esc(label)}>];')

    L = ['digraph G {', 'graph [bgcolor="transparent", rankdir=LR, nodesep=0.28, ranksep=0.55, pad=0.5, '
         'fontname="Helvetica", compound=true, newrank=true];',
         'node [fontname="Helvetica"]; edge [color="#d8d8d8", arrowsize=0.6, penwidth=1.2, fontcolor="#d0d0d0", '
         'fontsize=10, fontname="Helvetica"];']
    shared = set()
    for gi, (gname, ids) in enumerate(groups):
        L.append(f'subgraph cluster_{gi} {{ label=<<B>{esc(gname)}</B>>; labeljust=l; labelloc=t; fontsize=18; '
                 'fontcolor="#ffffff"; style=filled; fillcolor="#121212"; color="#9a9a9a"; penwidth=1.2; margin=18;')
        edges = []
        for ri, rid in enumerate(ids):
            r = recipes[rid]
            m = f"m_{gi}_{ri}"
            L.append("  " + node(m, "machine", machine(r)))
            for item, q in stacks(r["in"]):
                k = kind(item)
                if k in ("input", "recycled"):
                    nid = f"{item}@{m}"
                    L.append("  " + node(nid, k, f"{q} {name(item)}".strip()))
                    edges.append(f'"{nid}" -> "{m}";')
                else:
                    edges.append(f'"{item}" -> "{m}"' + (f' [label="{q}"]' if q else "") + ";")
            for item, q in stacks(r["out"]):
                k = kind(item)
                if k == "recycled":
                    nid = f"{item}<{m}"
                    L.append("  " + node(nid, k, f"{q} {name(item)}".strip()))
                    edges.append(f'"{m}" -> "{nid}";')
                    continue
                if item not in shared:
                    shared.add(item)
                    L.append("  " + node(item, k, name(item)))
                edges.append(f'"{m}" -> "{item}"' + (f' [label="{q}"]' if q else "") + ";")
        L.append("}")
        L += edges
    L.append("}")
    return "\n".join(L)


def legend_and_title(svg: str, spec: dict) -> str:
    w = float(re.search(r'width="([\d.]+)pt"', svg).group(1))
    h = float(re.search(r'height="([\d.]+)pt"', svg).group(1))
    top = 190.0
    W, H = max(w, 760.0), h + top
    grid = ('<defs><pattern id="g" width="16" height="16" patternUnits="userSpaceOnUse"><path d="M16 0H0V16" '
            'fill="none" stroke="#2a2a2a" stroke-width="0.6"/></pattern></defs>'
            f'<rect width="{W}" height="{H}" fill="#161616"/><rect width="{W}" height="{H}" fill="url(#g)"/>')
    words, about, line = spec.get("about", "").split(), [], ""
    for wd in words:
        if len(line) + len(wd) > 70:
            about.append(line); line = ""
        line += (" " if line else "") + wd
    if line: about.append(line)
    t = [f'<text x="24" y="54" font-family="Helvetica" font-weight="bold" font-size="40" fill="#fff">{esc(spec["title"])}</text>']
    t += [f'<text x="24" y="{86 + 22 * i}" font-family="Helvetica" font-size="17" fill="#e0e0e0">{esc(a)}</text>'
          for i, a in enumerate(about[:3])]
    x = 24
    for k, lab in (("input", "Input"), ("recycled", "Recycled"), ("byproduct", "Byproduct"), ("output", "Output"),
                   ("intermediate", "Intermediate"), ("machine", "Machine (Tier)")):
        fill, border, text = STYLE[k]
        rx = 2 if k == "machine" else 7
        t.append(f'<rect x="{x}" y="{top - 46}" width="104" height="30" rx="{rx}" fill="{fill}" stroke="{border}" stroke-width="1.5"/>'
                 f'<text x="{x + 52}" y="{top - 26}" text-anchor="middle" font-family="Helvetica" font-size="12" fill="{text}">{lab}</text>')
        x += 116
    body = re.sub(r'^.*?<svg[^>]*>', "", svg, count=1, flags=re.S).rsplit("</svg>", 1)[0]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}pt" '
            f'height="{H}pt" viewBox="0 0 {W} {H}">{grid}{"".join(t)}<g transform="translate(0,{top})">{body}</g></svg>')


def main(argv: list[str]) -> int:
    recipes = load_recipes()
    OUT.mkdir(parents=True, exist_ok=True)
    files = [SRC / f"{n}.toml" for n in argv] if argv else sorted(SRC.glob("*.toml"))
    for f in files:
        spec = tomllib.loads(f.read_text(encoding="utf-8"))
        dot = build(spec, recipes)
        svg = subprocess.run(["dot", "-Tsvg"], input=dot, capture_output=True, text=True, check=True).stdout
        svg = legend_and_title(svg, spec)
        out_svg = OUT / f"{f.stem}.svg"
        out_svg.write_text(svg, encoding="utf-8")
        subprocess.run(["rsvg-convert", "-z", "1.5", str(out_svg), "-o", str(OUT / f"{f.stem}.png")], check=True)
        out_svg.unlink()
        print(OUT / f"{f.stem}.png")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
