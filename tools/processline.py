#!/usr/bin/env python3
"""Processing-line charts in the style of C0bra5's GTNH charts, for the lines Type Omega creates or changes, built from
the pack's real recipes (manifest/registry/pack/recipes.jsonl.gz).

    processline.py                 render every line in docs/processlines/*.toml into docs/processlines/png/
    processline.py <name> [...]    render only these lines

Every recipe is drawn on its recipe type's real GTCEu screen (slot places, slot and overlay textures and the progress
bar, from the website's recipe_ui.json dump of the game), with the item and fluid icons, then total EU, EU/t with the
tier and time. Arrows run from the slot that makes an item to the slot that takes it: green = normal chain,
purple = recycling loop, red = has to be primed, blue = inputs, orange = outputs. Graphviz only places the machines.

A line file:

    title = "Aluminium Line"
    about = "One sentence on what the line makes and where it sits."
    products = ["gtceu:aluminium_ingot"]
    recycled = ["gtceu:sodium_hydroxide_dust"]
    [passives]                                        # optional notes for the supply checklist
    "gtceu:bauxite_dust" = "Bauxite veins; the Ore Processing Plant gives the most."
    [[group]]
    name = "Bayer process"
    colour = "#e9c46a"
    recipes = ["typeomega:chemical_reactor/bayer_digestion", "..."]
"""
from __future__ import annotations

import fnmatch
import gzip
import json
import subprocess
import sys
import tomllib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PACK = Path(__file__).resolve().parents[1]
RECIPES = PACK / "manifest" / "registry" / "pack" / "recipes.jsonl.gz"
SRC = PACK / "docs" / "processlines"
OUT = SRC / "png"
SITE = Path.home() / "MineProjects" / "type-omega.github.io"
UI = json.loads((SITE / "data" / "wiki" / "recipe_ui.json").read_text(encoding="utf-8"))
CORE_LANG = PACK.parent / "core" / "src" / "generated" / "resources" / "assets" / "typeomega" / "lang" / "en_us.json"
FONT = "/usr/share/fonts/liberation/LiberationSans-Regular.ttf"
FONT_B = "/usr/share/fonts/liberation/LiberationSans-Bold.ttf"
S = 3                                   # GUI pixel scale (16 px icons -> 48 px)
TIERS = ["ULV", "LV", "MV", "HV", "EV", "IV", "LuV", "ZPM", "UV", "UHV", "UEV", "UIV", "UXV", "OpV", "MAX"]
GREEN, PURPLE, RED, BLUE, ORANGE = "#7bd67b", "#b77be0", "#e86a6a", "#7fb3e8", "#f0a040"
HEADER = {"electric_blast_furnace": "#a8e6a3", "primitive_blast_furnace": "#a8e6a3", "chemical_reactor": "#ececec",
          "large_chemical_reactor": "#ececec", "electrolyzer": "#f4b6c2", "distillation_tower": "#b8d8f0",
          "distillery": "#b8d8f0", "mixer": "#f6e2a0", "centrifuge": "#f9c89b", "coke_oven": "#d9b38c",
          "vacuum_freezer": "#8fb8e8", "arc_furnace": "#f0a868", "fermenter": "#c8e6a0", "extractor": "#d8d0f0"}
SHORT = {"large_chemical_reactor": "LCR"}
f_small = ImageFont.truetype(FONT_B, 4 * S)
f_head = ImageFont.truetype(FONT_B, 16)
f_stat = ImageFont.truetype(FONT, 15)
f_tag = ImageFont.truetype(FONT, 14)


def tier(eu):
    v = 8
    for t in TIERS:
        if eu <= v:
            return t
        v *= 4
    return "MAX"


_lang = json.loads(CORE_LANG.read_text(encoding="utf-8")) if CORE_LANG.exists() else {}


def name(ident):
    ident = ident.lstrip("#")
    ns, path = ident.split(":", 1)
    for k in (f"item.{ns}.{path}", f"block.{ns}.{path}", f"material.{ns}.{path}"):
        if k in _lang:
            return _lang[k]
    return " ".join(w.upper() if w in ("lv", "mv", "hv", "ev", "iv") else w.capitalize()
                    for w in path.split("/")[-1].replace("_bucket", "").split("_"))


_img = {}


def load(path):
    if path not in _img:
        p = SITE / path
        _img[path] = Image.open(p).convert("RGBA") if p.exists() else None
    return _img[path]


FLUIDS = json.loads((Path.home() / "MineProjects/GTIA-arquivo/site-export/site/fluids.json").read_text(encoding="utf-8"))
_jars = None


def jar_tex(ident):
    """assets/<ns>/textures/<path>.png from the cached mod jars (and Minecraft's own from the site)."""
    global _jars
    import zipfile
    if _jars is None:
        _jars = {}
        for jar in (Path.home() / "MineProjects/GTIA-arquivo/mod-cache").glob("*.jar"):
            try:
                z = zipfile.ZipFile(jar)
                for ns in {n.split("/")[1] for n in z.namelist() if n.startswith("assets/") and n.count("/") > 2}:
                    _jars.setdefault(ns, []).append(z)
            except zipfile.BadZipFile:
                pass
    ns, path = ident.split(":", 1)
    import io
    for z in _jars.get(ns, []):
        n = f"assets/{ns}/textures/{path}.png"
        if n in z.namelist():
            return Image.open(io.BytesIO(z.read(n))).convert("RGBA")
    return load(f"textures/{ns}/{path.split('/', 1)[-1]}.png") or load(f"textures/{ns}/{path}.png")


def fluid_still(ident):
    """The fluid itself as the game draws it in a tank: first frame of its still texture, tinted."""
    f = FLUIDS.get(ident)
    if not f:
        return None
    im = jar_tex(f["texture"])
    if im is None:
        return None
    im = im.crop((0, 0, im.width, im.width))
    argb = int(f["tint"], 16)
    r, g, b = (argb >> 16) & 255, (argb >> 8) & 255, argb & 255
    im.putdata([(pr * r // 255, pg * g // 255, pb * b // 255, pa) for pr, pg, pb, pa in im.getdata()])
    return im


def icon(ident, fluid):
    ident = ident.lstrip("#")
    if fluid:
        f = fluid_still(ident)
        if f is not None:
            return f
    ns, path = ident.split(":", 1)
    cands = ([f"img/fluids/{ns}/{path}.png", f"img/icons/{ns}/{path}_bucket.png"] if fluid else
             [f"img/icons/{ns}/{path}.png", f"textures/{ns}/item/{path}.png", f"textures/{ns}/block/{path}.png"])
    for c in cands:
        im = load(c)
        if im is not None:
            return im.crop((0, 0, im.width, im.width)) if im.height > im.width else im
    return None


def tex(t, w, h):
    """A GTCEu GUI texture (ResourceTexture / ResourceBorderTexture / group) at w x h screen pixels."""
    if not t:
        return None
    if t.get("type") == "GuiTextureGroup":
        out = Image.new("RGBA", (w, h))
        for sub in t["textures"]:
            im = tex(sub, w, h)
            if im:
                out.alpha_composite(im)
        return out
    im = load(t.get("img", ""))
    if im is None:
        return None
    u, v, uw, vh = t.get("u", 0), t.get("v", 0), t.get("uw", 1), t.get("vh", 1)
    box = (round(u * im.width), round(v * im.height), round((u + uw) * im.width), round((v + vh) * im.height))
    return im.crop(box).resize((w, h), Image.NEAREST)


def stacks(side):
    out = []
    for s in side:
        if s.get("item") or s.get("tag"):
            v = s.get("item") or s["tag"]
            v = v if isinstance(v, list) else [v]
            ident = next((x for x in v if x.startswith(("gtceu:", "typeomega:", "gtna:"))), v[0])
            out.append((ident if s.get("item") else "#" + ident, False, s.get("n", 1), s.get("chance")))
        elif s.get("fluid"):
            v = s["fluid"] if isinstance(s["fluid"], list) else [s["fluid"]]
            out.append((next((x for x in v if x.startswith("gtceu:")), v[0]), True, s.get("mb", 0), None))
    return [x for x in out if "circuit" not in x[0]]


def amount(fluid, n):
    if fluid:
        return f"{n / 1000:g}B" if n >= 1000 else f"{n}mB"
    return str(n) if n != 1 else ""


def qty(fluid, n):
    return f"{n:,} mB" if fluid else (f"{n}x" if n != 1 else "")


def layout_for(rtype, nin, nout, fin, fout):
    """Widgets of the real screen; a crafting-style grid when the dump has no screen for the type."""
    ui = UI.get(rtype)
    if ui:
        have = {w["id"] for w in ui["widgets"]}
        if all(f"item_in_{i}" in have for i in range(nin)) and all(f"item_out_{i}" in have for i in range(nout)) and \
                all(f"fluid_in_{i}" in have for i in range(fin)) and all(f"fluid_out_{i}" in have for i in range(fout)):
            return ui
    slot = {"type": "ResourceBorderTexture", "img": "textures/rui/gtceu/gui/base/slot.png"}
    fslot = {"type": "ResourceBorderTexture", "img": "textures/rui/gtceu/gui/base/fluid_slot.png"}
    ws, cols = [], 3
    rows_in = max(1, -(-(nin + fin) // cols))
    for i in range(nin + fin):
        ws.append({"cls": "SlotWidget" if i < nin else "TankWidget", "id": f"item_in_{i}" if i < nin else f"fluid_in_{i - nin}",
                   "x": 4 + 18 * (i % cols), "y": 4 + 18 * (i // cols), "w": 18, "h": 18,
                   "backgroundTexture": slot if i < nin else fslot})
    px = 4 + 18 * cols + 6
    ws.append({"cls": "ProgressWidget", "id": "progress", "x": px, "y": 4 + 9 * rows_in - 10, "w": 20, "h": 20,
               "progressTexture": {"emptyBarArea": {"type": "ResourceTexture",
                                                    "img": "textures/rui/gtceu/gui/progress_bar/progress_bar_arrow.png",
                                                    "u": 0, "v": 0, "uw": 1, "vh": 0.5}}})
    for i in range(nout + fout):
        ws.append({"cls": "SlotWidget" if i < nout else "TankWidget", "id": f"item_out_{i}" if i < nout else f"fluid_out_{i - nout}",
                   "x": px + 26 + 18 * (i % cols), "y": 4 + 18 * (i // cols), "w": 18, "h": 18,
                   "backgroundTexture": slot if i < nout else fslot})
    w = px + 26 + 18 * min(cols, max(1, nout + fout)) + 4
    h = 8 + 18 * max(rows_in, -(-(nout + fout) // cols))
    return {"w": w, "h": h, "widgets": ws}


def card(r):
    """The machine card and, per (side, item), the slot centre on the card."""
    t = r["type"].split(":", 1)[1]
    eu = max([x.get("eu", 0) for x in r.get("tick_in", [])] or [0])
    dur = r.get("duration", 0)
    ins, outs = stacks(r["in"]), stacks(r["out"])
    ii, fi = [s for s in ins if not s[1]], [s for s in ins if s[1]]
    io, fo = [s for s in outs if not s[1]], [s for s in outs if s[1]]
    ui = layout_for(r["type"], len(ii), len(io), len(fi), len(fo))
    gw, gh = ui["w"] * S, ui["h"] * S
    head_h, stat_h = 30, 70
    W = max(gw + 16, 260)
    H = head_h + gh + 16 + stat_h
    im = Image.new("RGBA", (W, H), "#c6c6c6")
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W - 1, H - 1], outline="#1e1e1e", width=3)
    d.rectangle([3, 3, W - 4, head_h], fill=HEADER.get(t, "#dcdcdc"))
    mname = SHORT.get(t, " ".join(w.capitalize() for w in t.split("_")))
    micon = load(f"img/icons/gtceu/{tier(eu).lower()}_{t}.png") or load(f"img/icons/gtceu/{t}.png") or \
        load(f"img/icons/typeomega/{t}.png") or load(f"img/icons/gtna/{t}.png")
    tx = (W - d.textlength(mname, font=f_head)) / 2
    if micon:
        im.alpha_composite(micon.resize((24, 24), Image.NEAREST), (int(tx) - 30, 5))
    d.text((tx, 7), mname, fill="#111111", font=f_head)
    ox, oy = (W - gw) // 2, head_h + 8
    d.rectangle([ox - 4, oy - 4, ox + gw + 3, oy + gh + 3], fill="#c6c6c6", outline="#555555", width=2)
    pos, assign = {}, {}
    for side, group, prefix in (("in", ii, "item_in_"), ("in", fi, "fluid_in_"), ("out", io, "item_out_"),
                                ("out", fo, "fluid_out_")):
        for k, s in enumerate(group):
            assign[prefix + str(k)] = (side, s)
    for w in ui["widgets"]:
        x, y, ww, hh = ox + w["x"] * S, oy + w["y"] * S, w["w"] * S, w["h"] * S
        if w["cls"] == "ProgressWidget":
            p = tex(w.get("progressTexture", {}).get("emptyBarArea"), ww, hh)
            if p:
                im.alpha_composite(p, (x, y))
            continue
        if w["cls"] not in ("SlotWidget", "TankWidget"):
            continue
        bg = tex(w.get("backgroundTexture"), ww, hh)
        if bg:
            im.alpha_composite(bg, (x, y))
        if w["id"] in assign:
            side, (ident, fluid, n, chance) = assign[w["id"]]
            ic = icon(ident, fluid)
            if ic:
                im.alpha_composite(ic.resize((16 * S, 16 * S), Image.NEAREST), (x + S, y + S))
            else:
                d.text((x + 4, y + 4), name(ident)[:6], fill="#ffffff", font=f_small)
            label = amount(fluid, n) + (f" {chance // 100}%" if chance and chance < 10000 else "")
            if label:
                tw = d.textlength(label, font=f_small)
                d.text((x + ww - tw - 2, y + hh - 4 * S - 3), label, fill="#ffffff", font=f_small,
                       stroke_width=2, stroke_fill="#3a3a3a")
            pos[(side, ident)] = (x + ww // 2, y + hh // 2)
    stats = ([f"Total: {eu * dur:,} EU", f"Usage: {eu:,} EU/t ({tier(eu)})", f"Time: {dur / 20:g} secs"] if eu else
             [f"Time: {dur / 20:g} secs"] if dur else ["Crafting table"])
    heat = next((c.get("temperature") for c in r.get("conditions", []) if isinstance(c, dict) and c.get("temperature")), None)
    if heat:
        stats.append(f"Heat: {heat:,} K")
    sy = head_h + gh + 16
    d.rectangle([6, sy, W - 7, H - 7], fill="#e4e4e4", outline="#8a8a8a")
    for n, s in enumerate(stats[:4]):
        d.text((12, sy + 4 + n * 16), s, fill="#111111", font=f_stat)
    return im, pos


def tag_img(text, fill):
    w = int(ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(text, font=f_tag)) + 20
    im = Image.new("RGBA", (w, 28), fill)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, w - 1, 27], outline="#2b2b2b", width=2)
    d.text((10, 6), text, fill="#111111", font=f_tag)
    im.info["text"] = text
    return im


def render(spec, recipes, out):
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
    cards = {i: card(recipes[i]) for i in order}
    made_by, eaten_by = {}, {}
    for i in order:
        for item, *_ in stacks(recipes[i]["out"]):
            made_by.setdefault(item, []).append(i)
        for item, *_ in stacks(recipes[i]["in"]):
            eaten_by.setdefault(item, []).append(i)
    products, recycled = set(spec.get("products", [])), set(spec.get("recycled", []))
    rid = {i: f"r{k}" for k, i in enumerate(order)}
    by_node = {v: k for k, v in rid.items()}
    edges, tags, inputs = [], {}, {}
    for i in order:
        for item, fluid, n, _ in stacks(recipes[i]["in"]):
            src = [p for p in made_by.get(item, []) if p != i]
            for p in src:
                loop = item in recycled or order.index(p) >= order.index(i)
                edges.append((rid[p], ("out", item), rid[i], ("in", item), PURPLE if loop else GREEN, name(item)))
            if src and any(order.index(p) < order.index(i) for p in src):
                continue
            kind = "prime" if src or i in made_by.get(item, []) else "input"
            tid = f"t{len(tags)}"
            tags[tid] = tag_img(("Prime: " if kind == "prime" else "") + (qty(fluid, n) + " " + name(item)).strip(),
                                RED if kind == "prime" else BLUE)
            edges.append((tid, None, rid[i], ("in", item), RED if kind == "prime" else BLUE, None))
            if kind == "input":
                inputs.setdefault(item, set()).add(i)
        for item, fluid, n, _ in stacks(recipes[i]["out"]):
            if any(c != i for c in eaten_by.get(item, [])):
                continue
            tid = f"t{len(tags)}"
            tags[tid] = tag_img((qty(fluid, n) + " " + name(item)).strip() + (" *" if item in products else ""), ORANGE)
            edges.append((rid[i], ("out", item), tid, None, ORANGE, None))
    # EN: Graphviz only places cards and tags (72 dpi, so 1 pt = 1 px); arrows are drawn below, slot to slot.
    # PT: o Graphviz só posiciona cartões e etiquetas (72 dpi, 1 pt = 1 px); as setas são desenhadas abaixo, de slot a slot.
    # ZH: Graphviz 只负责摆放卡片和标签（72 dpi，1 pt = 1 px）；箭头在下面按槽位逐一绘制。
    dot = ["digraph G {", "graph [rankdir=LR, nodesep=0.9, ranksep=2.6, newrank=true, splines=false];",
           'node [shape=box, fixedsize=true, label=""];']
    for gi, (gname, colour, ids) in enumerate(groups):
        dot.append(f'subgraph cluster_{gi} {{ margin=40; label="{gname}"; fontsize=28;')
        for i in ids:
            im = cards[i][0]
            dot.append(f'"{rid[i]}" [width={im.width / 72:.3f}, height={im.height / 72:.3f}];')
        dot.append("}")
    for tid, im in tags.items():
        dot.append(f'"{tid}" [width={im.width / 72:.3f}, height={im.height / 72:.3f}];')
    for a, _, b, _, _, _ in edges:
        dot.append(f'"{a}" -> "{b}";')
    dot.append(f'"start" [width=2.2, height=1.1]; "start" -> "{rid[order[0]]}";')
    dot.append("}")
    lay = json.loads(subprocess.run(["dot", "-Tjson0"], input="\n".join(dot), capture_output=True, text=True,
                                    check=True).stdout)
    bb = [float(v) for v in lay["bb"].split(",")]
    gH = bb[3]
    place, clusters = {}, []
    for o in lay["objects"]:
        if "pos" in o:
            cx, cy = map(float, o["pos"].split(","))
            w, h = float(o["width"]) * 72, float(o["height"]) * 72
            place[o["name"]] = (cx - w / 2, gH - cy - h / 2, w, h)
        elif o.get("bb") and o["name"].startswith("cluster_"):
            x0, y0, x1, y1 = map(float, o["bb"].split(","))
            clusters.append((int(o["name"].split("_")[1]), x0, gH - y1, x1, gH - y0))
    side, banner, lh = 640, 150, 26
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    f_bold, f_text = ImageFont.truetype(FONT_B, 22), ImageFont.truetype(FONT, 19)

    def wrap(text, font, width):
        lines, line = [], ""
        for w in text.split():
            t2 = (line + " " + w).strip()
            if probe.textlength(t2, font=font) > width and line:
                lines.append(line)
                line = w
            else:
                line = t2
        return lines + ([line] if line else [])
    notes = spec.get("passives", {})
    about = [("About this line:", True)] + [(a, False) for a in wrap(spec.get("about", ""), f_text, side - 50)]
    check = [("Passives Checklist", True)]
    for item, users in sorted(inputs.items(), key=lambda kv: -len(kv[1])):
        check.append((f"• {name(item)}", True))
        note = notes.get(item) or f"Used by {len(users)} step{'s' if len(users) > 1 else ''}; keep a steady supply."
        check += [("    " + ln, False) for ln in wrap(note, f_text, side - 80)]
    legend = [("Legend:", True), ("Green: A normal processing chain", False), ("Purple: A recycling loop", False),
              ("Red: Something that needs to be primed.", False), ("Blue: Inputs", False),
              ("Orange: Outputs (* main product)", False)]
    box_h = lambda rows: len(rows) * lh + 30  # noqa: E731
    gx, gy = side + 70, banner + 40
    W = int(max(gx + bb[2] + 60, 1800))
    H = int(banner + max(bb[3] + 100, 60 + sum(box_h(b) + 20 for b in (about, check, legend))))
    im = Image.new("RGBA", (W, H), "#4b4b4b")
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, banner], fill="#fdf2a6")
    d.line([0, banner, W, banner], fill="#2b2b2b", width=3)
    for text, size, y in ((spec["title"], 56, 18), ("By: Type Omega", 34, 92)):
        f = ImageFont.truetype(FONT_B, size)
        d.text(((W - d.textlength(text, font=f)) / 2, y), text, fill="#111111", font=f)
    y = banner + 30
    for rows in (about, check, legend):
        h = box_h(rows)
        d.rectangle([20, y, 20 + side, y + h], fill="#fdf2a6", outline="#2b2b2b", width=2)
        for n, (text, bold) in enumerate(rows):
            d.text((36, y + 14 + n * lh), text, fill="#111111", font=f_bold if bold else f_text)
        y += h + 20
    f_cl = ImageFont.truetype(FONT_B, 24)
    for gi, x0, y0, x1, y1 in clusters:
        gname, colour, _ = groups[gi]
        d.rectangle([gx + x0, gy + y0, gx + x1, gy + y1], fill="#565656", outline="#a0a0a0", width=2)
        tw = d.textlength(gname, font=f_cl)
        cx = gx + (x0 + x1) / 2
        d.rectangle([cx - tw / 2 - 14, gy + y0 + 6, cx + tw / 2 + 14, gy + y0 + 42], fill=colour, outline="#2b2b2b", width=2)
        d.text((cx - tw / 2, gy + y0 + 11), gname, fill="#111111", font=f_cl)

    def anchor(node, port, end):
        x, y0_, w, h = place[node]
        x, y0_ = gx + x, gy + y0_
        if port and node in by_node:
            p = cards[by_node[node]][1].get(port)
            if p:
                return (x + p[0], y0_ + p[1]), (x, y0_, w, h)
        return ((x + w, y0_ + h / 2) if end == "src" else (x, y0_ + h / 2)), (x, y0_, w, h)
    # EN: every arrow gets its own lane: a vertical run no other arrow uses over the same height, and loops back
    #     run under the cards on their own row, so lines never lie on top of each other.
    # PT: cada seta tem o seu corredor: um trecho vertical que nenhuma outra usa na mesma altura, e as voltas passam
    #     por baixo dos cartões em faixa própria, então nenhuma linha fica por cima de outra.
    # ZH: 每条箭头有自己的通道：同一高度范围内不与其他箭头共用竖直段；回流线在卡片下方走独立的横向通道，线不会重叠。
    vert, horiz, paths, links = [], [], [], []

    def free_x(x0, ya, yb, step):
        x = x0
        lo, hi = min(ya, yb) - 8, max(ya, yb) + 8
        while any(abs(x - vx) < 26 and not (hi < va or lo > vb) for vx, va, vb in vert):
            x += step
        vert.append((x, lo, hi))
        return x

    def free_y(y0, xa, xb):
        y = y0
        lo, hi = min(xa, xb) - 8, max(xa, xb) + 8
        while any(abs(y - hy) < 26 and not (hi < ha or lo > hb) for hy, ha, hb in horiz):
            y += 28
        horiz.append((y, lo, hi))
        return y
    for a, pa, b, pb, colour, label in edges:
        (x1, y1), ra = anchor(a, pa, "src")
        (x2, y2), rb = anchor(b, pb, "dst")
        if x2 > ra[0] + ra[2] + 40:
            xm = free_x(rb[0] - 34, y1, y2, -28)
            pts = [(x1, y1), (ra[0] + ra[2] + 6, y1), (xm, y1), (xm, y2), (x2, y2)]
        else:
            xo = free_x(ra[0] + ra[2] + 30, y1, max(ra[1] + ra[3], rb[1] + rb[3]) + 40, 28)
            yb = free_y(max(ra[1] + ra[3], rb[1] + rb[3]) + 40, xo, rb[0] - 30)
            xi = free_x(rb[0] - 30, yb, y2, -28)
            pts = [(x1, y1), (ra[0] + ra[2] + 6, y1), (xo, y1), (xo, yb), (xi, yb), (xi, y2), (x2, y2)]
        paths.append((pts, colour, label))
        links.append((a, pa, b, pb, colour, label, pts))
    for pts, colour, _ in paths:                                # lines under the cards: they come out of the slots
        d.line(pts, fill="#202020", width=8, joint="curve")
        d.line(pts, fill=colour, width=5, joint="curve")
    for i in order:
        x, y0_, _, _ = place[rid[i]]
        im.alpha_composite(cards[i][0], (int(gx + x), int(gy + y0_)))
    for tid, timg in tags.items():
        x, y0_, _, _ = place[tid]
        im.alpha_composite(timg, (int(gx + x), int(gy + y0_)))
    for pts, colour, label in paths:                            # then the stub into each slot and the arrowhead on top
        (ax, ay), (bx, by) = pts[-2], pts[-1]
        dx = 1 if bx > ax else -1 if bx < ax else 0
        dy = 1 if by > ay else -1 if by < ay else 0
        bx, by = bx - dx * 27, by - dy * 27
        d.line([(ax, ay), (bx, by)], fill=colour, width=5)
        d.line([pts[0], pts[1]], fill=colour, width=5)
        dx = 1 if bx > ax else -1 if bx < ax else 0
        dy = 1 if by > ay else -1 if by < ay else 0
        tipx, tipy = bx, by
        d.polygon([(tipx, tipy), (tipx - 14 * dx - 8 * dy, tipy - 14 * dy - 8 * dx),
                   (tipx - 14 * dx + 8 * dy, tipy - 14 * dy + 8 * dx)], fill=colour, outline="#202020")
        if label:
            mx, my = pts[1][0] + 8 + d.textlength(label, font=f_tag) / 2, pts[1][1]
            tw = d.textlength(label, font=f_tag)
            d.rectangle([mx - tw / 2 - 6, my - 11, mx + tw / 2 + 6, my + 11], fill="#ffffff", outline="#2b2b2b")
            d.text((mx - tw / 2, my - 9), label, fill="#111111", font=f_tag)
    sx, sy, sw, sh = place["start"]
    sx, sy = gx + sx, gy + sy
    d.polygon([(sx, sy + sh * .25), (sx + sw * .65, sy + sh * .25), (sx + sw * .65, sy), (sx + sw, sy + sh / 2),
               (sx + sw * .65, sy + sh), (sx + sw * .65, sy + sh * .75), (sx, sy + sh * .75)], fill="#ffffff")
    d.text((sx + 14, sy + sh / 2 - 14), "Start Here", fill="#111111", font=ImageFont.truetype(FONT_B, 24))
    dio = out.with_suffix(".drawio")
    if hand_edited(dio):
        # EN: the author finished this chart in draw.io: keep it and export the PNG from it.
        # PT: o autor terminou este gráfico no draw.io: mantê-lo e exportar o PNG dele.
        # ZH: 作者已在 draw.io 中完成此图：保留它并从中导出 PNG。
        subprocess.run([str(DRAWIO), "-x", "-f", "png", "-s", "1", "-o", str(out), str(dio), "--no-sandbox", "--disable-gpu"],
                       capture_output=True)
        return
    im.convert("RGB").save(out, optimize=True)
    write_drawio(out.with_suffix(".drawio"), spec, W, H, banner, side, gx, gy, groups, clusters, order, rid, cards,
                 place, tags, links, about, check, legend)


# C0bra5's draw.io template styles (GTNH_Flowchart_Templates): machine headers, labels, arrows, slot frames.
DIO_MACHINE = {
    "electric_blast_furnace": "strokeColor=#82b366;fillColor=#d5e8d4;", "primitive_blast_furnace": "strokeColor=#82b366;fillColor=#d5e8d4;",
    "sifter": "strokeColor=#B09500;fillColor=#e3c800;", "mixer": "strokeColor=#666666;fillColor=#f5f5f5;",
    "electrolyzer": "strokeColor=#b85450;fillColor=#f8cecc;", "distillation_tower": "strokeColor=#6c8ebf;fillColor=#dae8fc;",
    "distillery": "strokeColor=#6c8ebf;fillColor=#dae8fc;", "cracker": "strokeColor=#10739e;fillColor=#b1ddf0;",
    "centrifuge": "strokeColor=#d79b00;fillColor=#ffe6cc;"}
DIO_DEFAULT = "strokeColor=default;fillColor=#707070;fontColor=#F7F7F7;"
DIO_ARROW = {GREEN: ("#82b366", "#c1ffbd"), PURPLE: ("#9673a6", "#e9bdff"), RED: ("#b85450", "#ff9e99"),
             BLUE: ("#3f79ca", "#d6e7ff"), ORANGE: ("#d79b00", "#ffc98f")}
DIO_LABEL = {BLUE: ("#6c8ebf", "#dae8fc"), RED: ("#b85450", "#f8cecc"), ORANGE: ("#d79b00", "#ffe6cc")}


import shutil  # noqa: E402
DRAWIO = shutil.which("drawio") or shutil.which("draw.io") or "drawio"


def hand_edited(path):
    """A .drawio this script did not write last (draw.io drops our agent mark when it saves)."""
    return path.exists() and 'agent="typeomega-processline"' not in path.read_text(encoding="utf-8")[:400]


def write_drawio(path, spec, W, H, banner, side, gx, gy, groups, clusters, order, rid, cards, place, tags, links,
                 about, check, legend):
    """The same chart as a draw.io file built from C0bra5's templates, to finish by hand: machines are swimlanes
    with the screen as an image, every slot has a frame the arrows are tied to, so arrows follow when a machine moves."""
    import base64
    import io
    from xml.sax.saxutils import escape, quoteattr
    cells, n = [], [1]

    def nid():
        n[0] += 1
        return f"c{n[0]}"

    def vertex(value, style, x, y, w, h, parent="1"):
        i = nid()
        cells.append(f'<mxCell id="{i}" value={quoteattr(value)} style="{style}" vertex="1" parent="{parent}">'
                     f'<mxGeometry x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" as="geometry"/></mxCell>')
        return i
    vertex(f"<b>{escape(spec['title'])}<br>By: Type Omega</b>", "rounded=0;whiteSpace=wrap;html=1;fillColor=#FFF2A6;"
           "strokeColor=#000000;fontSize=60;fontColor=#000000;", 0, 0, W, banner)
    vertex("", "rounded=0;whiteSpace=wrap;html=1;fillColor=#4B4B4B;strokeColor=none;", 0, banner, W, H - banner)
    y = banner + 30
    for rows in (about, check, legend):
        text = "<br>".join(f"<b>{escape(t)}</b>" if b else escape(t) for t, b in rows)
        h = len(rows) * 26 + 30
        vertex(text, "text;html=1;whiteSpace=wrap;align=left;verticalAlign=top;spacing=12;fillColor=#FFF2A6;"
               "strokeColor=#000000;fontSize=18;fontColor=#000000;", 20, y, side, h)
        y += h + 20
    for gi, x0, y0, x1, y1 in clusters:
        gname, colour, _ = groups[gi]
        vertex(f'<span style="font-size: 36px;">{escape(gname)}</span>', "swimlane;whiteSpace=wrap;html=1;strokeWidth=5;"
               f"fontSize=16;startSize=60;fillStyle=solid;fillColor={colour};swimlaneFillColor=#565656;fontColor=#000000;",
               gx + x0, gy + y0, x1 - x0, y1 - y0)
    slot_cell, node_cell = {}, {}
    for i in order:
        x, y0_, w, h = place[rid[i]]
        img, pos = cards[i]
        crop = img.crop((0, 33, img.width, img.height))
        buf = io.BytesIO()
        crop.save(buf, "PNG")
        t = order and i and i.split(":")[1].split("/")[0]
        rt = next((k for k in DIO_MACHINE if f":{k}/" in i or i.split(":")[1].startswith(k + "/")), None)
        style = ("swimlane;whiteSpace=wrap;html=1;strokeWidth=1;fontSize=16;fontStyle=1;startSize=23;fontColor=#000000;"
                 + DIO_MACHINE.get(rt, DIO_DEFAULT))
        title = " ".join(w_.capitalize() for w_ in i.split(":")[1].split("/")[0].split("_"))
        sl = vertex(title, style, gx + x, gy + y0_, w, h - 33 + 23)
        node_cell[rid[i]] = sl
        vertex("", "shape=image;aspect=fixed;imageAspect=0;image=data:image/png," + base64.b64encode(buf.getvalue()).decode()
               + ";", 0, 23, w, h - 33, sl)
        for (sd, item), (px, py) in pos.items():
            frame = "#99FFFF" if sd == "in" else "#FF8000"
            slot_cell[(rid[i], sd, item)] = vertex("", f"whiteSpace=wrap;html=1;strokeColor={frame};strokeWidth=4;fillColor=none;",
                                                   px - 27, py - 33 + 23 - 27, 54, 54, sl)
    for tid, timg in tags.items():
        x, y0_, w, h = place[tid]
        colour = next((c for a, _, b, _, c, _, _ in links if tid in (a, b)), BLUE)
        st, fi = DIO_LABEL.get(colour, DIO_LABEL[BLUE])
        node_cell[tid] = vertex(timg.info.get("text", ""), f"whiteSpace=wrap;html=1;strokeColor={st};strokeWidth=4;fillColor={fi};fontSize=16;"
                                    "fontColor=#000000;", gx + x, gy + y0_, w, h)
    for a, pa, b, pb, colour, label, pts in links:
        # EN: tied to slot frames only; the label boxes keep a free end, so draw.io does not turn the arrow around.
        # PT: presa só às molduras dos slots; nas etiquetas a ponta fica livre, para o draw.io não inverter a seta.
        # ZH: 只连接到槽位框；标签端保持自由，避免 draw.io 反转箭头方向。
        src = slot_cell.get((a, *pa)) if pa else None
        tgt = slot_cell.get((b, *pb)) if pb else None
        st, fi = DIO_ARROW[colour]
        val = f"&nbsp;{escape(label)}&nbsp;" if label else ""
        way = "".join(f'<mxPoint x="{x:.0f}" y="{y:.0f}"/>' for x, y in pts[1:-1])
        cells.append(f'<mxCell id="{nid()}" value={quoteattr(val)} style="edgeStyle=none;orthogonalLoop=1;jettySize=auto;'
                     f'html=1;rounded=1;shadow=0;strokeColor={st};strokeWidth=2;fillColor={fi};shape=flexArrow;'
                     'labelBorderColor=#000000;fontSize=16;fontColor=#000000;labelBackgroundColor=#FFFFFF;fillStyle=solid;" '
                     f'edge="1" parent="1"' + (f' source="{src}"' if src else "") + (f' target="{tgt}"' if tgt else "") +
                     f'><mxGeometry relative="1" as="geometry"><mxPoint x="{pts[0][0]:.0f}" y="{pts[0][1]:.0f}" '
                     f'as="sourcePoint"/><mxPoint x="{pts[-1][0]:.0f}" y="{pts[-1][1]:.0f}" as="targetPoint"/>'
                     f'<Array as="points">{way}</Array></mxGeometry></mxCell>')
    x, y0_, w, h = place["start"]
    vertex("Start Here", "shape=singleArrow;whiteSpace=wrap;html=1;fontSize=40;fontStyle=1;arrowWidth=0.42;arrowSize=0.32;"
           "fillColor=#ffffff;strokeColor=#000000;", gx + x - 60, gy + y0_ - 20, w + 60, h + 40)
    xml = ('<mxfile host="Electron" agent="typeomega-processline"><diagram name="Page-1" id="typeomega"><mxGraphModel dx="1600" dy="900" grid="1" '
           f'gridSize="10" page="0" pageWidth="{W}" pageHeight="{H}" background="#4B4B4B"><root><mxCell id="0"/>'
           '<mxCell id="1" parent="0"/>' + "".join(cells) + "</root></mxGraphModel></diagram></mxfile>")
    path.write_text(xml, encoding="utf-8")


def main(argv):
    with gzip.open(RECIPES, "rt", encoding="utf-8") as f:
        recipes = {r["id"]: r for r in map(json.loads, f)}
    OUT.mkdir(parents=True, exist_ok=True)
    for f in ([SRC / f"{n}.toml" for n in argv] if argv else sorted(SRC.glob("*.toml"))):
        render(tomllib.loads(f.read_text(encoding="utf-8")), recipes, OUT / f"{f.stem}.png")
        print(OUT / f"{f.stem}.png")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
