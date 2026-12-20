#!/usr/bin/env python3
"""Generate and check the Type Omega quest book from short specifications.

    questgen.py build    write config/ftbquests/quests/ from quests-src/ (book.toml, one TOML per chapter)
    questgen.py check    structural checks on the generated files
    questgen.py why "<quest title>" i:<item>    why the reachability check says the item is out of reach there
    questgen.py audit "<quest title>" [i:<item> ...]   shortcut audit: what unbooked machines open at that point

A chapter is described in `quests-src/<file>.toml` with the lanes and rows a quest sits on, not with coordinates:

    spine      x = 0       the main path, in hexagons; a quest that gates a recipe is bigger
    materials  x = -3, -4.5 ...   ores, ingots, dusts
    machines   x = 3, 4.5 ...     machines and multiblocks
    outer      x = 7.5 ...        optional extras and hints

Rows are 1.5 apart. Ids are derived from names, so rebuilding never changes an id a player's progress depends on. The old Start chapter was retired
by D-426; its sources are in `quests-src/legacy/` (start.original.snbt, start.toml). The Welcome chapter is still built from
them: it keeps the author's reading quests and links to the 0.0 chapter.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import snbt  # noqa: E402
from snbt import Raw, double, long  # noqa: E402

PACK = Path(__file__).resolve().parents[1]
ROOT = PACK.parent
SRC = PACK / "quests-src"
LEGACY = SRC / "legacy"
OUT = PACK / "config" / "ftbquests" / "quests"
PHOENIX_OUT = PACK / "config" / "phoenix_chronicles"
REGISTRY = PACK / "manifest" / "registry"

ROW = 1.5
LANES = {"spine": (0.0, 0.0), "materials": (-3.0, -1.5), "machines": (3.0, 1.5), "outer": (7.5, 1.5)}

# role -> FTB Quests presentation
ROLES = {
    "entry": {"shape": "gear", "size": 2.0},
    "exit": {"shape": "gear", "size": 1.5},
    "milestone": {"shape": "gear", "size": 2.25},     # the stops that matter: Steel, the first circuit
    "gate": {"shape": "hexagon", "size": 1.75},       # the key metal of a tier (Aluminium, Kanthal, Titanium...)
    "spine": {"shape": "hexagon", "size": 1.25},      # the main road
    "side": {"shape": "square", "size": 1.0},        # items and materials are squares, as in the GTO book
    "detail": {"shape": "square", "size": 0.75},      # micro goals: small steps inside a cluster
    "optional": {"shape": "diamond", "size": 1.0, "optional": True},
    "hint": {"shape": "pentagon", "size": 1.25, "optional": True},
    "header": {"shape": "square", "size": 1.25},
    "cell": {"shape": "square", "size": 1.0},
    "gallery": {"shape": "hexagon", "size": 1.5, "optional": True},   # a showcase of machines, GTO style
    "fuel": {"shape": "pentagon", "size": 1.0, "optional": True},
}

# Sizes the chapters not rewritten yet were laid out for (rows 1.5 apart).
LEGACY_SIZES = {"entry": 2.0, "exit": 1.5, "gate": 2.0, "spine": 1.0, "milestone": 2.0, "hint": 1.0, "side": 1.0,
                "optional": 1.0}

# Text colours, following the convention GTO's books use (and that players of those packs already read):
# gold for things you hold, yellow for numbers and key terms, red for warnings, green for good advice,
# light purple for mechanics, grey italics for side notes. Written as [tag]text[/] in the specs.
COLOURS = {"item": "&6", "num": "&e", "warn": "&c", "tip": "&a", "mech": "&d", "note": "&o&7"}


def colour(text: str) -> str:
    out = re.sub(r"\[(\w+)\](.*?)\[/\]", lambda m: COLOURS[m.group(1)] + m.group(2) + "&r", text, flags=re.S)
    if re.search(r"\[/?\w*\]", out):
        raise SystemExit(f"unbalanced or unknown colour tag in: {text[:80]!r}")
    return out


def ident(seed: str) -> str:
    """A stable FTB Quests id. FTB Quests reads ids as signed 64-bit longs, so the top bit must stay zero."""
    value = int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16], 16) & 0x7FFFFFFFFFFFFFFF
    return f"{value or 1:016X}"


def pretty(item_id: str) -> str:
    return " ".join(word.capitalize() for word in item_id.split(":", 1)[-1].replace("/", " ").split("_"))


def fuel_table(recipe_type: str, limit: int = 12) -> str:
    """What a generator type burns and how much EU one bucket gives, read from the full-pack recipe export."""
    import gzip
    rows = []
    with gzip.open(REGISTRY / "pack" / "recipes.jsonl.gz", "rt", encoding="utf-8") as lines:
        for line in lines:
            recipe = json.loads(line)
            if recipe["type"] != recipe_type:
                continue
            eu = sum(p.get("eu", 0) for p in recipe.get("tick_out", []) if "eu" in p)
            fluids = [(p["fluid"][0], p["mb"]) for p in recipe.get("in", []) + recipe.get("tick_in", [])
                      if p.get("fluid") and p.get("mb")]
            if eu and len(fluids) == 1:
                fluid, mb = fluids[0]
                rows.append((eu * recipe["duration"] * 1000 // mb, fluid))
    if not rows:
        raise SystemExit(f"fuel_table: no fuel recipes of type {recipe_type} in the export")
    rows.sort(reverse=True)
    best = {}
    for value, fluid in rows:
        best.setdefault(fluid, value)
    lines = ["EU per bucket, from the recipes in this pack:"]
    for fluid, value in list(best.items())[:limit]:
        lines.append(f"&6{pretty(fluid)}&r: {value:,} EU")
    if len(best) > limit:
        lines.append(f"...and {len(best) - limit} more; the recipe viewer lists them all.")
    return "\n".join(lines)


# ------------------------------------------------------------------ chapter spec -> SNBT

def paragraphs(text: str) -> list[str]:
    out: list[str] = []
    text = colour(text)
    for block in re.split(r"\n\s*\n", text.strip()):
        if out:
            out.append("")
        if block.lstrip().startswith(("EU per bucket", "- ")):
            out.extend(line.strip() for line in block.strip().splitlines())  # tables and lists keep their lines
        else:
            out.append(" ".join(block.split()))
    return out


def lane_x(lane: str, col: int) -> float:
    base, step = LANES[lane]
    return base + step * col


def periodic_cell(z: int) -> tuple[float, int]:
    """(group column, row) for an element laid out like the table; the f-block sits on two rows below it."""
    if z == 1:
        return 1, 1
    if z == 2:
        return 18, 1
    for first, last, period, left in ((3, 4, 2, 1), (11, 12, 3, 1), (37, 38, 5, 1), (55, 56, 6, 1), (87, 88, 7, 1)):
        if first <= z <= last:
            return left + (z - first), period
    for first, last, period in ((5, 10, 2), (13, 18, 3)):
        if first <= z <= last:
            return 13 + (z - first), period
    for first, last, period in ((19, 36, 4), (37 + 2, 54, 5), (72, 86, 6), (104, 118, 7)):
        if first <= z <= last:
            start = {4: 1, 5: 3, 6: 4, 7: 4}[period]
            return start + (z - first), period
    if 57 <= z <= 71:
        return 3 + (z - 57), 9
    if 89 <= z <= 103:
        return 3 + (z - 89), 10
    raise ValueError(f"no cell for element {z}")


# EN: D-436: Type Omega has one mode, the former Normal. Kits keep the "_normal" suffix in their key, so the
#     ids that players claimed under D-427 stay the same.
# PT: D-436: o Type Omega tem um modo só, o antigo Normal. Os kits mantêm o sufixo "_normal" na chave, para os
#     ids já resgatados na D-427 continuarem os mesmos.
# ZH: D-436：Type Omega 只有一种模式，即原普通模式。套装的键保留 "_normal" 后缀，使 D-427 中玩家已领取的
#     id 保持不变。
KIT_SUFFIX = "_normal"


BANNERS = PACK / "config" / "openloader" / "resources" / "typeomega_quests" / "assets" / "typeomega_quests" / "textures" / "quests" / "banners"
BANNER_WIDTH = 7.0


QUEST_IMAGES = BANNERS.parent
HIGHLIGHT_HEIGHT = 3.0


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def chapter_image(path: str, x: float, y: float, w: float, h: float) -> dict:
    return {"alpha": Raw("255"), "click": "", "color": Raw("16777215"), "corner": Raw("false"), "dev": Raw("false"),
            "height": double(h), "hover": [], "image": path, "order": Raw("0"), "rotation": double(0.0),
            "width": double(w), "x": double(x), "y": double(y)}


def free_spot(boxes: list, w: float, h: float, tx: float, ty: float, reach: float = 14.0):
    """The free place for a w x h image nearest to (tx, ty), on a half-unit grid, clear of every box."""
    best = None
    steps = int(reach * 2)
    for i in range(-steps, steps + 1):
        for j in range(-steps, steps + 1):
            x, y = tx + i * 0.5, ty + j * 0.5
            d = (x - tx) ** 2 + (y - ty) ** 2
            if best and d >= best[0]:
                continue
            if all(abs(x - bx) >= (w + bw) / 2 + 0.25 or abs(y - by) >= (h + bh) / 2 + 0.25 for bx, by, bw, bh in boxes):
                best = (d, x, y)
    return (best[1], best[2]) if best else (tx, ty)


def place_images(chapter: dict, banner: str | None, entry_id: str | None, background: str | None = None,
                 texture: str | None = None) -> None:
    """The era banner in the free space nearest to the top left of the chapter's entry (D-292), and the era's colour
    as a tinted grid behind the whole chapter (D-293)."""
    quests = chapter["quests"]
    boxes = [(snbt.number(q["x"]), snbt.number(q["y"]), snbt.number(q.get("size", "1.0d")),
              snbt.number(q.get("size", "1.0d"))) for q in quests]
    images = []
    if banner:
        w_px, h_px = png_size(BANNERS / f"{banner}.png")
        h = round(BANNER_WIDTH * h_px / w_px * 4) / 4
        entry = next((q for q in quests if q["id"] == entry_id), quests[0])
        ex, ey = snbt.number(entry["x"]), snbt.number(entry["y"])
        x, y = free_spot(boxes, BANNER_WIDTH, h, ex - 1.0, ey - h / 2 - 2.0)
        images.append(chapter_image(f"typeomega_quests:textures/quests/banners/{banner}.png", x, y, BANNER_WIDTH, h))
        boxes.append((x, y, BANNER_WIDTH, h))
    if background:
        xs = [b[0] - b[2] / 2 for b in boxes] + [b[0] + b[2] / 2 for b in boxes]
        ys = [b[1] - b[3] / 2 for b in boxes] + [b[1] + b[3] / 2 for b in boxes]
        side = max(max(xs) - min(xs), max(ys) - min(ys)) + 60.0
        image = f"backgrounds/{texture}.png" if texture else "backgrounds/era_grid.png"
        grid = chapter_image(f"typeomega_quests:textures/quests/{image}", (min(xs) + max(xs)) / 2,
                             (min(ys) + max(ys)) / 2, side, side)
        if not texture:
            grid["color"] = Raw(str(int(background.lstrip("#"), 16)))
        grid["order"] = Raw("-100")
        images.insert(0, grid)
    if images:
        chapter["images"] = images


class Book:
    def __init__(self):
        spec = tomllib.loads((SRC / "book.toml").read_text(encoding="utf-8"))
        self.groups = spec["group"]
        self.chapters = spec["chapter"]
        self.quest_ids: dict[str, str] = {}      # "chapter:key" -> id
        self.specs: dict[str, dict] = {}
        self.reward_tables: dict[str, dict] = {}
        self.allowed_machine_rewards: dict[str, set[str]] = {}
        self.pending: dict[str, str] = {}        # quest id -> why its reachability findings are notes for now
        for chapter in self.chapters:
            if chapter["kind"] == "generated":
                self.specs[chapter["file"]] = tomllib.loads((SRC / f"{chapter['file']}.toml").read_text(encoding="utf-8"))

    def group_id(self, key: str) -> str:
        return ident("group:" + key)

    def chapter_id(self, file: str) -> str:
        if file == "start":
            return snbt.loads((LEGACY / "start.original.snbt").read_text(encoding="utf-8"))["id"]
        return ident("chapter:" + file)

    def qid(self, file: str, key: str) -> str:
        return ident(f"quest:{file}:{key}")

    def start_quest(self, title: str) -> str:
        start = snbt.loads((LEGACY / "start.original.snbt").read_text(encoding="utf-8"))
        for quest in start["quests"]:
            if quest.get("title") == title:
                return quest["id"]
        raise KeyError(f"no Start quest titled {title!r}")

    # -- ids for every quest, so dependencies can point across chapters
    def index(self):
        for file, spec in self.specs.items():
            self.quest_ids[f"{file}:entry"] = self.qid(file, "entry")
            if "exit" in spec:
                self.quest_ids[f"{file}:exit"] = self.qid(file, "exit")
            for quest in spec.get("quest", []):
                self.quest_ids[f"{file}:{quest['key']}"] = self.qid(file, quest["key"])

    def resolve(self, file: str, ref: str) -> str:
        if ref.startswith("start/"):
            return self.start_quest(ref.split("/", 1)[1])
        if ":" in ref and ref.split(":", 1)[0] in self.specs:
            return self.quest_ids[ref]
        return self.quest_ids[f"{file}:{ref}"]

    def build_chapter(self, chapter: dict) -> dict:
        file = chapter["file"]
        spec = self.specs[file]
        meta = spec["chapter"]
        quests = []
        positions = []

        def rewards_of(key, reward_specs):
            out = []
            for i, reward in enumerate(reward_specs or []):
                entry = {}
                rid = ident(f"reward:{file}:{key}:{i}")
                if "choice" in reward:
                    table = ident(f"table:{file}:{key}:{i}")
                    self.reward_tables[table] = {
                        "id": table, "loot_size": Raw("1"), "order_index": Raw(str(len(self.reward_tables))),
                        "rewards": [{**({"count": Raw(str(c["count"]))} if c.get("count", 1) > 1 else {}),
                                     "item": c["item"]} for c in reward["choice"]],
                        "title": reward.get("title", "Pick one")}
                    out.append({"id": rid, "table_id": Raw(f"{int(table, 16)}L"), "type": "choice"})
                    continue
                if "command" in reward:
                    # Run as the player with raised permission, quietly: the core's /typeomega commands do the work.
                    # {quest:<key>} becomes that quest's id in this chapter (for /ftbquests change_progress), and an
                    # icon replaces the command block FTB Quests shows by default.
                    command = re.sub(r"\{quest:([a-z0-9_]+)\}", lambda m: self.qid(file, m.group(1)), reward["command"])
                    entry = {"command": command, "elevate_perms": snbt.boolean(True), "id": rid,
                             "silent": snbt.boolean(True), "title": reward.get("title", ""), "type": "command"}
                    if reward.get("icon"):
                        entry["icon"] = reward["icon"]
                    out.append(entry)
                    continue
                if "xp_levels" in reward:
                    out.append({"id": rid, "type": "xp_levels", "xp_levels": Raw(str(reward["xp_levels"]))})
                    continue
                if reward.get("count", 1) > 1:
                    entry["count"] = Raw(str(reward["count"]))
                entry["id"] = rid
                entry["item"] = (reward["item"] if "nbt" not in reward else
                                 {"Count": Raw("1b"), "id": reward["item"], "tag": Raw(reward["nbt"])})
                entry["type"] = "item"
                out.append(entry)
            return out

        def tasks_of(key, task_specs):
            out = []
            for i, task in enumerate(task_specs or []):
                tid = ident(f"task:{file}:{key}:{i}")
                if "tag" in task:
                    # EN: Any item of a tag (Item Filters, as in GTO): "raw copper" means every copper ore, not one.
                    # PT: Qualquer item de uma tag (Item Filters, como no GTO): "minério de cobre" vale qualquer um.
                    # ZH: 标签内任意物品（Item Filters，与 GTO 相同）："铜矿"接受任何铜矿而非单一物品。
                    item = {"Count": Raw("1b"), "id": "itemfilters:tag", "tag": Raw(f'{{value:"{task["tag"]}"}}')}
                    out.append({"id": tid, "type": "item", "item": item, "count": long(task.get("count", 1)),
                                "consume_items": snbt.boolean(task.get("consume", False)),
                                "match_nbt": snbt.boolean(False)})
                elif "item" in task:
                    out.append({"id": tid, "type": "item", "item": task["item"], "count": long(task.get("count", 1)),
                                "consume_items": snbt.boolean(task.get("consume", False)),
                                "match_nbt": snbt.boolean(False)})
                elif "fluid" in task:
                    # EN: Playtest 01: the FTB fluid task did not see a filled bucket in the inventory, so a fluid
                    #     goal asks for its bucket (every fluid of the book has one).
                    # PT: Partida 01: a tarefa de fluido do FTB não via o balde cheio no inventário, então a meta de
                    #     fluido pede o balde dele (todo fluido do livro tem um).
                    # ZH: 试玩 01：FTB 的流体任务识别不到背包里的满桶，因此流体目标改为要求对应的桶（本书所有流体都有桶）。
                    out.append({"id": tid, "type": "item", "item": task["fluid"] + "_bucket",
                                "count": long(max(1, task.get("amount", 1000) // 1000)),
                                "consume_items": snbt.boolean(False), "match_nbt": snbt.boolean(False)})
                elif "advancement" in task:
                    # EN: A core advancement as proof (D-541: the first D-T ignition is granted by the Tokamak).
                    # PT: Um avanço do core como prova (D-541: a primeira ignição D-T é dada pelo Tokamak).
                    # ZH: 以核心模组的进度作为证明（D-541：首次 D-T 点火由托卡马克授予）。
                    entry = {"advancement": task["advancement"], "criterion": "", "id": tid, "type": "advancement"}
                    if task.get("icon"):
                        entry["icon"] = task["icon"]
                    out.append(entry)
                elif "observe" in task:
                    entry = {"icon": task.get("icon", task["observe"]), "id": tid, "observe_type": Raw("0"),
                             "timer": long(task.get("timer", 0)), "to_observe": task["observe"], "type": "observation"}
                    if task.get("title"):
                        entry["title"] = task["title"]
                    out.append(entry)
                elif "dimension" in task:
                    out.append({"dimension": task["dimension"], "id": tid, "type": "dimension"})
                elif "checkmark" in task:
                    out.append({"id": tid, "type": "checkmark", "title": task["checkmark"]})
                else:
                    raise SystemExit(f"{file}:{key}: unknown task {task}")
            return out

        def extra_of(quest):
            extra = {k: quest[k] for k in ("shape", "size", "optional", "dep_mode", "min_deps", "hide_lines",
                                            "hidden", "hide_dependents", "allow_machine_reward", "pending") if k in quest}
            if "column" in quest or "x" in quest:
                extra["x"] = quest["x"] if "x" in quest else spec["columns"][quest["column"]]
                extra["y"] = quest["y"] if "y" in quest else spec["rows"][quest["grid_row"]]
            return extra

        def add(key, role, lane, col, row, title, subtitle, text, tasks, deps, icon=None, rewards=None, task_title=None,
                extra=None):
            extra = extra or {}
            style = dict(ROLES[role])
            if chapter.get("legacy") and role in LEGACY_SIZES:
                style["size"] = LEGACY_SIZES[role]
            for field in ("shape", "size", "optional"):
                if field in extra:
                    style[field] = extra[field]
            if chapter.get("layout") == "layered" and style["shape"] == "circle":
                style["shape"] = "square"  # D-292: items are squares, as in the GTO book
            q = {}
            if deps:
                q["dependencies"] = deps
            if extra.get("dep_mode") == "one":
                q["dependency_requirement"] = "one_completed"
            if extra.get("min_deps"):
                q["min_required_dependencies"] = Raw(str(extra["min_deps"]))
            q["description"] = paragraphs(text)
            if icon:
                q["icon"] = icon
            q["id"] = self.qid(file, key)
            if extra.get("hide_lines"):
                q["hide_dependency_lines"] = Raw("true")
            if extra.get("hide_dependents"):
                q["hide_dependent_lines"] = Raw("true")
            if extra.get("hidden"):
                q["hide_until_deps_visible"] = Raw("true")
            if style.get("optional"):
                q["optional"] = Raw("true")
            q["rewards"] = rewards_of(key, rewards)
            q["shape"] = style["shape"]
            q["size"] = double(style["size"])
            q["subtitle"] = colour(subtitle)
            q["tasks"] = tasks
            q["title"] = title
            if "x" in extra:
                x, y = extra["x"], extra["y"]
            else:
                x, y = lane_x(lane, col), row * ROW
            q["x"] = double(x)
            q["y"] = double(y)
            quests.append(q)
            positions.append((key, x, y, style["size"]))
            if extra.get("pending"):
                self.pending[q["id"]] = extra["pending"]
            if extra.get("allow_machine_reward"):
                self.allowed_machine_rewards[q["id"]] = set(extra["allow_machine_reward"])

        def check_task(key, label):
            return [{"id": ident(f"task:{file}:{key}:0"), "type": "checkmark", "title": label}]

        # entry
        entry = spec["entry"]
        add("entry", "entry", "spine", 0, 0, entry.get("title", meta["title"]), entry["subtitle"], entry["text"],
            tasks_of("entry", entry["task"]) if isinstance(entry.get("task"), list)
            else check_task("entry", entry.get("task", "Begin")), [self.resolve(file, r) for r in entry.get("requires", [])],
            icon=meta["icon"], rewards=entry.get("reward"), extra=extra_of(entry))

        for quest in spec.get("quest", []):
            tasks = tasks_of(quest["key"], quest.get("task", []))
            if not tasks:
                tasks = check_task(quest["key"], quest.get("checkmark", "Read and continue"))
            text = quest["text"]
            if quest.get("fuel_table"):
                text = text.rstrip() + "\n\n" + fuel_table(quest["fuel_table"])
            add(quest["key"], quest.get("role", "side"), quest.get("lane", "spine"), quest.get("col", 0),
                quest.get("row", 0), quest["title"], quest["subtitle"], text, tasks,
                [self.resolve(file, d) for d in quest.get("deps", [])], icon=quest.get("icon"),
                rewards=quest.get("reward"), extra=extra_of(quest))

        exit_spec = spec.get("exit")
        links = []
        nxt = chapter.get("next")
        if exit_spec:
            add("exit", "exit", "spine", 0, exit_spec.get("row", 0), exit_spec["title"], exit_spec["subtitle"], exit_spec["text"],
                tasks_of("exit", exit_spec["task"]) if isinstance(exit_spec.get("task"), list)
                else check_task("exit", exit_spec.get("task", "Ascend")), [self.resolve(file, d) for d in exit_spec["deps"]],
                icon=exit_spec.get("icon", meta["icon"]), rewards=exit_spec.get("reward"), extra=extra_of(exit_spec))
            if nxt:
                if "x" in exit_spec:  # free layout: the link sits next to the exit, along the road
                    lx, ly = exit_spec["x"] + 2.0, exit_spec["y"]
                else:
                    lx, ly = 0.0, (exit_spec["row"] + 2) * ROW
                links.append({"id": ident(f"link:{file}:{nxt}"), "linked_quest": self.qid(nxt, "entry"),
                              "shape": "gear", "size": double(1.5), "x": double(lx), "y": double(ly)})
        # EN: D-427/D-436: the starting kits of the retired Start chapter, one per quest. `after` is the quest
        #     whose completion unlocks the kit; the kit sits beside it with no drawn line.
        # PT: D-427/D-436: os kits iniciais do capítulo Start desativado, um por quest. `after` é a quest cuja
        #     conclusão libera o kit; o kit fica ao lado dela, sem linha.
        # ZH: D-427/D-436：已停用 Start 章节的初始套装，每个任务一个。`after` 是解锁套装的任务；套装紧邻其任务，
        #     不画连线。
        for kit in spec.get("kit", []):
            gate = [self.resolve(file, d) for d in [kit["after"], *kit.get("also", [])]]
            key = kit["key"] + KIT_SUFFIX
            add(key, "side", "spine", 0, 0, kit["title"], kit["subtitle"], kit["text"], check_task(key, "Claim"), gate,
                rewards=kit["reward"], extra={"x": kit["x"], "y": kit["y"], "shape": "diamond", "size": 1.0,
                                              "hide_lines": True})
            first = kit.get("icon") or quests[-1]["rewards"][0].get("item")
            if first:
                quests[-1]["icon"] = first if isinstance(first, str) else first["id"]
        return {
            "default_hide_dependency_lines": Raw("false"),
            "default_quest_shape": "circle",
            "filename": file,
            "group": self.group_id(chapter["group"]),
            "icon": meta["icon"],
            "id": self.chapter_id(file),
            "order_index": Raw(str(chapter["order"])),
            "quest_links": links,
            "quests": quests,
            "title": meta["title"],
        }, positions

    # -- Start: the author's approved chapter, plus presentation and a link onward
    def build_start(self, chapter: dict) -> dict:
        start = snbt.loads((LEGACY / "start.original.snbt").read_text(encoding="utf-8"))
        meta = tomllib.loads((LEGACY / "start.toml").read_text(encoding="utf-8"))
        roles = meta["roles"]
        # D-276: the approved Start keeps its text, tasks and rewards; only its layout comes from start.toml.
        positions = meta.get("positions", {})
        for quest in start["quests"]:
            if quest.get("title") in positions:
                quest["x"], quest["y"] = (double(v) for v in positions[quest["title"]])
            role = roles.get(quest["title"])
            if role is None:
                raise SystemExit(f"start.toml has no role for the Start quest {quest['title']!r}")
            if role == "keep":
                continue
            style = ROLES[role]
            quest["shape"] = style["shape"]
            quest["size"] = double(LEGACY_SIZES.get(role, style["size"]))  # the approved Start keeps its sizes
            if style.get("optional"):
                quest["optional"] = Raw("true")
            else:
                quest.pop("optional", None)
        # D-291: the Start splits into Welcome and a step-by-step Start, the way GTO opens its book. New quests carry
        # their own tasks; the author's quests keep id, text, tasks and rewards (dependencies follow the new road).
        by_title = {q.get("title"): q for q in start["quests"]}

        def ref(name: str) -> str:
            if name.startswith("new:"):
                return ident("quest:start:" + name[4:])
            if name.split(":", 1)[0] in self.specs:  # D-426: "<chapter>:<key>", a quest of a generated chapter
                return self.quest_ids[name]
            return by_title[name]["id"]

        for new in meta.get("new_quest", []):
            style = ROLES[new["role"]]
            tasks = []
            for i, task in enumerate(new.get("task", [])):
                tid = ident(f"task:start:{new['key']}:{i}")
                if "item" in task:
                    tasks.append({"consume_items": snbt.boolean(False), "count": long(task.get("count", 1)), "id": tid,
                                  "item": task["item"], "match_nbt": snbt.boolean(False), "title": task["title"],
                                  "type": "item"})
                else:
                    tasks.append({"id": tid, "title": task["checkmark"], "type": "checkmark"})
            quest = {"dependencies": [], "description": paragraphs(new["text"]), "icon": new["icon"],
                     "id": ident("quest:start:" + new["key"])}
            if style.get("optional"):
                quest["optional"] = Raw("true")
            quest["shape"] = style["shape"]
            quest["size"] = double(LEGACY_SIZES.get(new["role"], style["size"]))
            quest["subtitle"] = new["subtitle"]
            quest["tasks"] = tasks or [{"id": ident("task:start:" + new["key"]), "title": "Got it",
                                        "type": "checkmark"}]
            quest["title"] = new["title"]
            quest["x"] = double(new["x"])
            quest["y"] = double(new["y"])
            quest["_deps"] = new.get("deps", [])
            quest["_chapter"] = new.get("chapter", "start")
            start["quests"].append(quest)
        for quest in start["quests"]:
            if "_deps" in quest:
                quest["dependencies"] = [ref(d) for d in quest.pop("_deps")]
        for title, deps in meta.get("deps", {}).items():
            by_title[title]["dependencies"] = [ref(d) for d in deps]
        # An author reward the author later moved elsewhere ([[reward_removal]], each with its decision).
        for removal in meta.get("reward_removal", []):
            quest = by_title[removal["title"]]
            before = len(quest.get("rewards", []))
            quest["rewards"] = [r for r in quest.get("rewards", []) if not (
                r.get("item") == removal["item"] or (isinstance(r.get("item"), dict) and
                                                     r["item"].get("id") == removal["item"]))]
            if len(quest["rewards"]) == before:
                raise SystemExit(f"start.toml reward_removal: {removal['item']} not in {removal['title']!r}")
        for fix in meta.get("text_fix", []):
            quest = by_title[fix["title"]]
            lines = quest["description"]
            hits = [i for i, line in enumerate(lines) if fix["old"] in line]
            if len(hits) != 1:
                raise SystemExit(f"start.toml text_fix: {fix['old']!r} found {len(hits)} times in {fix['title']!r}")
            replaced = lines[hits[0]].replace(fix["old"], fix["new"])
            if replaced == "" and not fix["new"]:
                del lines[hits[0]]
                if hits[0] < len(lines) and lines[hits[0]] == "":
                    del lines[hits[0]]
                elif hits[0] > 0 and lines[hits[0] - 1] == "":
                    del lines[hits[0] - 1]
            else:
                lines[hits[0]] = replaced
            if fix.get("new_title"):
                quest["title"] = fix["new_title"]
        # D-279/D-436: some author rewards of the Start give way to a starting kit of tier tools, a quest of its own.
        # D-348: `both` is a second kit (an item may carry `nbt`, e.g. enchantments) next to it.
        def kit_reward(key, i, r):
            item = r["item"] if "nbt" not in r else {"Count": Raw("1b"), "id": r["item"], "tag": Raw(r["nbt"])}
            return {**({"count": Raw(str(r["count"]))} if r.get("count", 1) > 1 else {}),
                    "id": ident(f"reward:start:{key}:{i}"), "item": item, "type": "item"}

        for spec in meta.get("kit_reward", []):
            base = by_title[spec["title"]]
            base["rewards"] = []
            key = spec["key"] + KIT_SUFFIX
            rewards = [kit_reward(key, i, r) for i, r in enumerate(spec["reward"])]
            # Visible from the start; it completes with the same task as its Start step, so the kit is claimed when
            # that step is done (a dependency on the step would hide it until then).
            tasks = [{**task, "id": ident(f"task:start:{key}:{i}")} for i, task in enumerate(base.get("tasks", []))]
            quest = {"dependencies": [], "description": paragraphs(spec["text"]),
                     "id": ident("quest:start:" + key), "rewards": rewards, "shape": "diamond",
                     "size": double(1.0), "subtitle": spec["subtitle"],
                     "tasks": tasks or [{"id": ident(f"task:start:{key}"), "type": "checkmark", "title": "Claim"}],
                     "title": spec["reward_title"], "x": double(spec["x"]), "y": double(spec["y"])}
            first = rewards[0].get("item") if rewards else None
            quest["icon"] = first if isinstance(first, str) else (first or {}).get("id") or base.get("icon", "minecraft:chest")
            quest["_chapter"] = spec.get("chapter", "start")
            start["quests"].append(quest)
            if spec.get("both"):
                key = spec["key"] + "_both"
                tasks = [{**task, "id": ident(f"task:start:{key}:{i}")} for i, task in enumerate(base.get("tasks", []))]
                quest = {"dependencies": [], "description": paragraphs(spec["both_text"]),
                         "id": ident("quest:start:" + key),
                         "rewards": [kit_reward(key, i, r) for i, r in enumerate(spec["both"])], "shape": "diamond",
                         "size": double(1.0), "subtitle": spec["both_subtitle"],
                         "tasks": tasks or [{"id": ident(f"task:start:{key}"), "type": "checkmark", "title": "Claim"}],
                         "title": spec["both_title"], "icon": spec["both"][0]["item"],
                         "x": double(spec["x"] + spec.get("both_dx", 1.25)), "y": double(spec["y"])}
                quest["_chapter"] = spec.get("chapter", "start")
                start["quests"].append(quest)
        # D-291: the quests of the Welcome chapter move out of Start with their ids, so progress stays.
        moved = set(meta.get("welcome", {}).get("titles", []))
        here, there = [], []
        for quest in start["quests"]:
            chapter_of = quest.pop("_chapter", "welcome" if quest.get("title") in moved else "start")
            (there if chapter_of == "welcome" else here).append(quest)
        start["quests"] = here
        if there:
            w = meta["welcome"]
            self.welcome_out = {
                "default_hide_dependency_lines": Raw("false"), "default_quest_shape": "circle", "filename": "welcome",
                "group": self.group_id(chapter["group"]), "icon": w["icon"], "id": ident("chapter:welcome"),
                "order_index": Raw(str(w["order"])),
                "quest_links": [{"id": ident("link:welcome:start"), "linked_quest": ref(w["link_to"]),
                                 "shape": "gear", "size": double(1.5), "x": double(w["link_x"]),
                                 "y": double(w["link_y"])}],
                "quests": there, "title": w["title"]}
        start["group"] = self.group_id(chapter["group"])
        start["order_index"] = Raw(str(chapter["order"]))
        nxt = chapter.get("next")
        if nxt:
            start["quest_links"] = [{"id": ident(f"link:start:{nxt}"), "linked_quest": self.qid(nxt, "entry"),
                                     "shape": "gear", "size": double(1.5), "x": double(meta.get("link_x", 0.0)),
                                     "y": double(meta["link_y"])}]
        return start

    # -- Multiblock Goals (D-291, after GTNH's): every multiblock of the pack, columns by family, rows by tier
    def build_multiblocks(self, chapter: dict) -> dict:
        spec = tomllib.loads((SRC / "multiblocks.toml").read_text(encoding="utf-8"))["multiblock"]
        rows = ["steam", "lv", "mv", "hv", "ev", "iv", "luv", "zpm", "uv", "uhv"]
        families = ["steam", "metal", "chemistry", "ore", "processing", "power", "bio", "data", "space", "other"]
        names = {"steam": "Steam and Bricks", "metal": "Furnaces and Metals", "chemistry": "Chemistry",
                 "ore": "Ores and Mining", "processing": "Processing and Assembly", "power": "Power",
                 "bio": "Farming and Life", "data": "Storage and Data", "space": "Space",
                 "other": "Wonders and Oddities"}
        tiers = {"steam": ("Steam Age Goals", "gtceu:lp_steam_solid_boiler", "type0_1_steam_steel:entry",
                           [{"item": "gtceu:bronze_ingot"}]),
                 "lv": ("LV Goals", "gtceu:lv_machine_hull", "type0_2_electricity:entry", None),
                 "mv": ("MV Goals", "gtceu:mv_machine_hull", "type0_4_medium_voltage:entry", None),
                 "hv": ("HV Goals", "gtceu:hv_machine_hull", "type0_6_power_grid:entry", None)}
        for row in rows[4:]:
            label = "UHV and Beyond Goals" if row == "uhv" else f"{row.upper() if row != 'luv' else 'LuV'} Goals"
            tiers[row] = (label, f"gtceu:{row}_machine_hull", "type0_8_fusion:casco_ev", None)
        # D-295: each goal gives a small pack of its row's metal, as GTNH's goals do; the reachability check makes sure
        # the metal can be made by the time the row opens.
        pack = {"steam": ("gtceu:bronze_ingot", 4), "lv": ("gtceu:steel_ingot", 4), "mv": ("gtceu:aluminium_ingot", 4),
                "hv": ("gtceu:stainless_steel_ingot", 4), "ev": ("gtceu:titanium_ingot", 4),
                "iv": ("gtceu:tungsten_steel_ingot", 4), "luv": ("gtceu:rhodium_plated_palladium_ingot", 2),
                "zpm": ("gtceu:naquadah_alloy_ingot", 2), "uv": ("gtceu:darmstadtium_ingot", 2),
                "uhv": ("gtceu:neutronium_ingot", 1)}
        cells: dict[tuple[str, str], list[dict]] = {}
        for m in spec:
            cells.setdefault((m["tier"], m["family"]), []).append(m)
        width = {f: min(4, max([len(cells.get((r, f), [])) for r in rows] + [1])) for f in families}
        step, x0, quests = 1.25, 0.0, []
        col_x = {}
        for f in families:
            col_x[f] = x0
            x0 += width[f] * step + 1.25
        y = 0.0
        prev_header = None
        for row in rows:
            height = max([-(-len(cells.get((row, f), [])) // width[f]) for f in families] + [1])
            title, icon, after, header_task = tiers[row]
            header = {"dependencies": [self.resolve("start", after)] + ([prev_header] if prev_header else []),
                      "description": paragraphs(
                          f"The multiblocks whose controllers you can build from {title.removesuffix(' Goals')} on. "
                          "Each goal is done when you hold the controller; press R on it to see the structure in EMI."),
                      "hide_dependent_lines": Raw("true"), "icon": icon, "id": ident(f"quest:multiblocks:row:{row}"),
                      "shape": "square", "size": double(1.5), "subtitle": "A row of goals.",
                      "tasks": [{"consume_items": snbt.boolean(False), "count": long(1), "id": ident(f"task:multiblocks:row:{row}"),
                                 "item": (header_task or [{"item": icon}])[0]["item"], "match_nbt": snbt.boolean(False),
                                 "type": "item"}],
                      "title": title, "x": double(-2.5), "y": double(y + (height - 1) * step / 2)}
            quests.append(header)
            prev_header = header["id"]
            for f in families:
                for k, m in enumerate(cells.get((row, f), [])):
                    ns, path = m["item"].split(":", 1)
                    text = [f"{{{key}}}" for key in m["text"]]
                    text += ["", "Press R on the controller to see the structure in EMI."]
                    reward_item, reward_count = pack[row]
                    reward = {"id": ident("reward:multiblocks:" + m["item"]), "item": reward_item, "type": "item"}
                    if reward_count > 1:
                        reward = {"count": Raw(str(reward_count)), **reward}
                    quests.append({
                        "dependencies": [header["id"]], "description": text, "icon": m["item"],
                        "id": ident("quest:multiblocks:" + m["item"]), "optional": Raw("true"),
                        "rewards": [reward],
                        "shape": "gear" if ns == "typeomega" else "hexagon", "size": double(1.0),
                        "subtitle": names[f],
                        "tasks": [{"consume_items": snbt.boolean(False), "count": long(1),
                                   "id": ident("task:multiblocks:" + m["item"]), "item": m["item"],
                                   "match_nbt": snbt.boolean(False), "type": "item"}],
                        "title": f"{{block.{ns}.{path}}}",
                        "x": double(col_x[f] + (k % width[f]) * step), "y": double(y + (k // width[f]) * step)})
            y += height * step + 1.75
        quests.insert(0, {
            "description": paragraphs(
                "A tracker of every multiblock in the pack, the way the GTNH book keeps its Multiblock Goals. Many "
                "of them can be built earlier than their row says if you find the parts; check back often.\n\n"
                "Rows go down by tier and open with the machine hull of that tier. Columns, left to right: "
                + ", ".join(names[f] for f in families) + "."),
            "icon": "gtceu:terminal", "id": ident("quest:multiblocks:intro"), "shape": "gear", "size": double(2.0),
            "subtitle": "Every multiblock of the pack.",
            "tasks": [{"id": ident("task:multiblocks:intro"), "title": "Got it", "type": "checkmark"}],
            "title": "Multiblock Goals", "x": double(-2.5), "y": double(-3.0)})
        return {"default_hide_dependency_lines": Raw("true"), "default_quest_shape": "hexagon",
                "filename": chapter["file"], "group": self.group_id(chapter["group"]), "icon": "gtceu:terminal",
                "id": self.chapter_id(chapter["file"]), "order_index": Raw(str(chapter["order"])), "quest_links": [],
                "quests": quests, "title": "Multiblock Goals"}

    # -- Periodic Table: one quest per element, laid out like the table, built from the registry export
    def build_periodic(self, chapter: dict) -> dict:
        rows = [line.split("\t") for line in (REGISTRY / "elements.tsv").read_text(encoding="utf-8").splitlines()[1:]]
        by_z: dict[int, list[str]] = {}
        for row in rows:
            z = int(row[0])
            if 1 <= z <= 118 and not re.search(r"_\d+$", row[3]) and row[3].split(":")[1] not in ("deuterium", "tritium"):
                by_z.setdefault(z, row)
        quests = []
        for z in sorted(by_z):
            _, symbol, name, material, ingot, dust, gem, bucket = by_z[z]
            item = ingot or gem or dust or bucket
            # Many heavy elements exist only as a material with no item; those cells are checked off by hand.
            group, period = periodic_cell(z)
            symbol = re.sub(r"-\d+$", "", symbol)
            quests.append({
                "description": paragraphs(f"Produce {pretty(item)}. {name} has atomic number {z}." if item
                                          else f"{name} has atomic number {z}. It has no item in the pack yet, so check it off yourself."),
                "icon": item or "minecraft:paper",
                "id": ident(f"quest:periodic:{z}"),
                "optional": Raw("true"),
                "rewards": [],
                "shape": "circle",
                "size": double(1.0),
                "subtitle": f"{symbol} - {z}",
                "tasks": [({"id": ident(f"task:periodic:{z}"), "type": "item", "item": item, "count": long(1),
                            "consume_items": snbt.boolean(False), "match_nbt": snbt.boolean(False)} if item else
                           {"id": ident(f"task:periodic:{z}"), "type": "checkmark"})],
                "title": name,
                "x": double((group - 9.5) * ROW),
                "y": double(period * ROW),
            })
        meta = tomllib.loads((SRC / "periodic.toml").read_text(encoding="utf-8"))["chapter"]
        return {
            "default_hide_dependency_lines": Raw("false"),
            "default_quest_shape": "circle",
            "filename": chapter["file"],
            "group": self.group_id(chapter["group"]),
            "icon": meta["icon"],
            "id": self.chapter_id(chapter["file"]),
            "order_index": Raw(str(chapter["order"])),
            "quest_links": [],
            "quests": quests,
            "title": meta["title"],
        }

    def build(self):
        self.index()
        chapters_out = {}
        for chapter in self.chapters:
            if chapter["kind"] == "welcome":
                # D-426: the Start chapter is retired (sources in quests-src/legacy/); the Welcome is still cut out
                # of it, so the author's reading quests keep their ids, and its chapter is not written.
                # PT: o capítulo Start foi desativado; o Welcome ainda sai dele, o Start em si não é escrito.
                # ZH: Start 章节已停用；Welcome 仍由它生成，Start 本身不再输出。
                self.build_start(chapter)
            elif chapter["kind"] == "migrated":
                chapters_out[chapter["file"]] = self.build_start(chapter)
            elif chapter["kind"] == "multiblocks":
                chapters_out[chapter["file"]] = self.build_multiblocks(chapter)
            elif chapter["kind"] == "periodic":
                chapters_out[chapter["file"]] = self.build_periodic(chapter)
            else:
                chapters_out[chapter["file"]] = self.build_chapter(chapter)[0]
        if getattr(self, "welcome_out", None):
            chapters_out["welcome"] = self.welcome_out
        self.reduce_dependencies(chapters_out)
        self.thin_dependencies(chapters_out)
        self.arrange(chapters_out)
        return chapters_out

    def arrange(self, chapters_out) -> None:
        """Layered chapters get their positions and hidden lines from quest_layout (GTNH-style columns); then every
        chapter gets its era banner and multiblock pictures in free space (place_images)."""
        import quest_layout
        for chapter in self.chapters:
            file = chapter["file"]
            out = chapters_out[file]
            if chapter.get("layout") == "gtnh":
                self.gtnh_positions(file, out)
            if chapter.get("layout") == "fixed":
                self.fixed_positions(file, out)
            if chapter.get("layout") == "layered":
                exit_id = self.qid(file, "exit") if "exit" in self.specs[file] else None
                quest_layout.layout(out, self.qid(file, "entry"), exit_id)
                for q in out["quests"]:
                    q["x"], q["y"] = double(q["x"]), double(q["y"])
                    for flag in ("hide_dependency_lines", "hide_dependent_lines"):
                        if q.get(flag) is True:
                            q[flag] = Raw("true")
                if exit_id and out["quest_links"]:
                    end = next(q for q in out["quests"] if q["id"] == exit_id)
                    out["quest_links"][0]["x"] = double(snbt.number(end["x"]) + 2.5)
                    out["quest_links"][0]["y"] = end["y"]
            entry_id = (self.qid(file, "entry") if file in self.specs else
                        (self.start_quest("Welcome to Type Omega") if file == "welcome" else
                         ident("quest:start:wood") if file == "start" else None))
            # D-pending: author dropped era banners and custom backgrounds; only the tab emblem stays.
            # place_images(out, chapter.get("banner"), entry_id, chapter.get("background"), chapter.get("texture"))
            if chapter.get("emblem"):
                # EN: the era emblem (16x16 under textures/quests/icons/) as the chapter icon, through FTB Quests' custom icon item.
                # PT: o emblema da era (16x16 em textures/quests/icons/) como ícone do capítulo, pelo item de ícone próprio do FTB Quests.
                # ZH: 时代徽章（textures/quests/icons/ 下的 16x16）通过 FTB Quests 的自定义图标物品作为章节图标。
                out["icon"] = {"Count": Raw("1b"), "id": "ftbquests:custom_icon",
                               "tag": Raw(f'{{Icon:"typeomega_quests:textures/quests/icons/{chapter["emblem"]}.png"}}')}

    def fixed_positions(self, file: str, out: dict) -> None:
        """The x/y written in quests-src/<file>.toml (the v7 layout, back while the GTNH layout is redone). Quests
        without them (tips) move to a free spot by their dependencies; a line still running over a quest is hidden."""
        import quest_layout
        placed = {self.qid(file, q["key"]) for q in self.specs[file].get("quest", []) if "x" in q}
        placed |= {self.qid(file, k) for k in ("entry", "exit") if "x" in self.specs[file].get(k, {})}
        quests = {q["id"]: q for q in out["quests"]}
        for q in quests.values():
            q["x"], q["y"] = snbt.number(q["x"]), snbt.number(q["y"])
        quest_layout._resolve_overlaps(quests, [i for i in quests if i not in placed])
        moved = [i for i in quests if i not in placed]
        quest_layout._relocate_blocked(quests, placed | {i for i in moved if not quest_layout._blocked(quests, i)})
        for dep, kid in quest_layout._visible_edges(quests):
            if quest_layout._runs_over(quests, dep, kid, margin=-0.05, scale=0.45):
                quests[kid]["hide_dependency_lines"] = True
        for q in quests.values():
            q["x"], q["y"] = double(q["x"]), double(q["y"])
            if q.get("hide_dependency_lines") is True:
                q["hide_dependency_lines"] = Raw("true")

    def gtnh_positions(self, file: str, out: dict) -> None:
        """D-293: positions from quests-src/layout/<file>.toml, the GTNH 2.9 structure of that tier
        (design/quests/atlas/tools/gtnh_layout.py). Quests next to their GTNH twin may move to keep their lines off
        other quests; the ones on a GTNH spot stay."""
        import quest_layout
        spec = tomllib.loads((SRC / "layout" / f"{file}.toml").read_text(encoding="utf-8"))
        fixed = set()
        by_id = {q["id"]: q for q in out["quests"]}
        for table in ("gtnh", "near"):
            for key, place in spec.get(table, {}).items():
                qid = self.qid(file, key)
                if qid in by_id:
                    by_id[qid]["x"], by_id[qid]["y"] = double(place[0]), double(place[1])
                    if table == "gtnh":
                        fixed.add(qid)
                        by_id[qid]["size"] = double(place[2])  # the GTNH quest's own size
        quests = {q["id"]: q for q in out["quests"]}
        for q in quests.values():
            q["x"], q["y"] = snbt.number(q["x"]), snbt.number(q["y"])
            q.pop("hide_dependency_lines", None)
            q.pop("hide_dependent_lines", None)
        quest_layout._resolve_overlaps(quests, [i for i in quests if i not in fixed])
        quest_layout._repair_lines_over_quests(quests, fixed=fixed)
        quest_layout._relocate_blocked(quests, fixed)
        quest_layout._hide_lines_over_quests(quests)
        for q in quests.values():
            q["x"], q["y"] = double(q["x"]), double(q["y"])
            if q.get("hide_dependency_lines") is True:
                q["hide_dependency_lines"] = Raw("true")
        exit_id = self.qid(file, "exit")
        if exit_id in quests and out["quest_links"]:
            end = quests[exit_id]
            out["quest_links"][0]["x"] = double(snbt.number(end["x"]) + 2.5)
            out["quest_links"][0]["y"] = end["y"]

    def thin_dependencies(self, chapters_out) -> None:
        """D-292: in the layered chapters each quest keeps only the dependencies the reachability check needs, the
        closest first, so the chapter reads as progression lines the way the GTNH book does."""
        import reach
        if not reach.available():
            return
        quests = {q["id"]: q for c in chapters_out.values() for q in c["quests"]}
        depth: dict[str, int] = {}

        def level(qid, trail=()):
            if qid not in depth:
                deps = [d for d in quests.get(qid, {}).get("dependencies", []) if d in quests and d not in trail]
                depth[qid] = 1 + max((level(d, trail + (qid,)) for d in deps), default=0)
            return depth[qid]

        layered = {c["file"] for c in self.chapters if c.get("layout") in ("layered", "gtnh")}
        thinnable = {q["id"] for f in layered for q in chapters_out[f]["quests"]}
        chapter_of = {q["id"]: f for f, c in chapters_out.items() for q in c["quests"]}
        rank = {}
        for qid in quests:
            rank[qid] = level(qid)
        original = {qid: list(q.get("dependencies", [])) for qid, q in quests.items()}
        thinned = reach.thin(quests, thinnable, {
            d: rank[d] + (10000 if chapter_of.get(d) in layered else 0) for d in quests})
        for qid, deps in thinned.items():
            quests[qid]["dependencies"] = deps
        # Two lines together can open what neither opens alone, so the whole book is checked again: a quest that
        # lost reachability gets back the dependencies of itself or of its nearest thinned ancestors.
        checked = {qid: q for qid, q in quests.items() if chapter_of[qid] not in ("periodic", "multiblocks")}
        for _ in range(12):
            broken = {qid for qid, _msg in reach.check(checked, {}) if qid and chapter_of.get(qid) in layered
                      | {"energy", "wireless"}}
            if not broken:
                return
            for qid in broken:
                frontier, seen = [qid], set()
                while frontier:
                    cur = frontier.pop()
                    if cur in seen or cur not in quests:
                        continue
                    seen.add(cur)
                    if cur in thinned and quests[cur]["dependencies"] != original[cur]:
                        quests[cur]["dependencies"] = original[cur]
                        continue
                    frontier += original.get(cur, [])

    def reduce_dependencies(self, chapters_out) -> None:
        """Drop a dependency another dependency already implies (A needs B and C, C needs B: A keeps only C).
        FTB Quests unlocks the same quests either way, and the chapter loses the lines that cross it end to end,
        such as a prerequisite from the top of the tier. Only all-of dependencies in rewritten
        chapters are reduced; "any one of" lists keep every entry."""
        quests = {q["id"]: q for c in chapters_out.values() for q in c["quests"]}
        memo: dict[str, set[str]] = {}

        def ancestors(qid):
            if qid not in memo:
                memo[qid] = set()
                for dep in quests.get(qid, {}).get("dependencies", []):
                    memo[qid] |= {dep} | ancestors(dep)
            return memo[qid]

        reducible = {c["file"] for c in self.chapters if c["kind"] == "generated" and not c.get("legacy")}
        for file in reducible:
            for q in chapters_out[file]["quests"]:
                deps = q.get("dependencies", [])
                if len(deps) < 2 or q.get("dependency_requirement"):
                    continue
                keep = [d for d in deps if not any(d in ancestors(o) for o in deps if o != d)]
                q["dependencies"] = keep

    def groups_snbt(self):
        return {"chapter_groups": [{"id": self.group_id(g["key"]), "title": g["title"]} for g in self.groups]}


# ------------------------------------------------------------------ commands

def load_registry():
    """(item ids, namespaces) from manifest/registry, or (None, None) when there is no export."""
    # The full-pack export (server_smoke.py --export-recipes) is newer and covers every mod; the core copy is the fallback.
    path = REGISTRY / "pack" / "items.txt"
    if not path.exists():
        path = REGISTRY / "items.txt"
    if not path.exists():
        return None, None
    items = set(path.read_text(encoding="utf-8").split())
    return items, {item.split(":", 1)[0] for item in items}


def check_reward_rules(book, quests_by_id, chapter_of, all_ids, errors) -> None:
    """Rewards in the generated chapters never give more than a stack. (What a reward may give at that point of the
    book is the reachability check's job.)"""
    generated = {c["file"] for c in book.chapters if c["kind"] == "generated"}
    for qid, q in quests_by_id.items():
        if chapter_of[qid] not in generated:
            continue
        for reward in q.get("rewards", []):
            item = reward.get("item")
            if isinstance(item, str) and snbt.number(reward.get("count", "1")) > 64:
                errors.append(f"{all_ids[qid]}: rewards more than a stack of {item}")


MAX_LINE = 5.0  # longer dependency lines read as noise; hide them or move the quests closer


def check_layout(book, quests_by_id, chapter_of, errors, notes) -> None:
    """The drawn dependency lines of a rewritten chapter must not cross, run over another quest or run across the
    whole chapter. (The approved Start, the Periodic Table and the chapters not rewritten yet are left out.)
    D-275/D-276: like GTO's books, crossings and long lines are allowed (reported as notes); a line over a quest is not."""
    import math
    checked = {c["file"] for c in book.chapters if c["kind"] == "generated" and not c.get("legacy")}
    beta = {c["file"] for c in book.chapters if c.get("beta")}
    for file in sorted(checked):
        quests = {qid: q for qid, q in quests_by_id.items() if chapter_of[qid] == file}
        pos = {qid: (snbt.number(q["x"]), snbt.number(q["y"]), snbt.number(q.get("size", "1.0d"))) for qid, q in quests.items()}
        lines = []
        for qid, q in quests.items():
            if q.get("hide_dependency_lines") == "true":
                continue
            for dep in q.get("dependencies", []):
                if dep in quests and quests[dep].get("hide_dependent_lines") != "true":
                    lines.append((dep, qid))
        title = lambda qid: quests[qid].get("title", qid)
        for a, b in lines:
            (ax, ay, _), (bx, by, _) = pos[a][:3], pos[b][:3]
            length = math.hypot(bx - ax, by - ay)
            if length > MAX_LINE:
                notes.append(f"{file}: line {title(a)!r} -> {title(b)!r} is {length:.1f} long")
            for c, (cx, cy, size) in pos.items():
                if c in (a, b) or length == 0:
                    continue
                u = max(0.0, min(1.0, ((cx - ax) * (bx - ax) + (cy - ay) * (by - ay)) / length ** 2))
                if math.hypot(ax + u * (bx - ax) - cx, ay + u * (by - ay) - cy) < size * 0.45:
                    (notes if file in beta else errors).append(f"{file}: line {title(a)!r} -> {title(b)!r} runs over {title(c)!r}")

        def cross(p1, p2, p3, p4):
            d = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            return (d(p3, p4, p1) * d(p3, p4, p2) < 0) and (d(p1, p2, p3) * d(p1, p2, p4) < 0)
        for i, (a, b) in enumerate(lines):
            for c, d_ in lines[i + 1:]:
                if {a, b} & {c, d_}:
                    continue
                if cross(pos[a][:2], pos[b][:2], pos[c][:2], pos[d_][:2]):
                    notes.append(f"{file}: lines {title(a)!r} -> {title(b)!r} and {title(c)!r} -> {title(d_)!r} cross")


def check_reachability(book, quests_by_id, chapter_of, all_ids, errors, notes) -> None:
    """Can the player do each task, and get each reward, at that point of the book? (tools/reach.py)

    Findings in the generated chapters are errors. The Start chapter belongs to the author: its findings are notes.
    The Periodic Table is a reference with no order, so it is left out.
    """
    import reach
    if not reach.available():
        notes.append("reachability not checked: run `tools/server_smoke.py --export-recipes` first")
        return
    book.build()  # fills allowed_machine_rewards
    legacy = {c["file"] for c in book.chapters if c.get("legacy")}
    beta = {c["file"] for c in book.chapters if c.get("beta")}
    quests = {qid: q for qid, q in quests_by_id.items() if chapter_of[qid] not in ("periodic", "multiblocks")}
    for qid, q in quests.items():
        q["_allow_machine_reward"] = sorted(book.allowed_machine_rewards.get(qid, ()))
    for qid, message in reach.check(quests, all_ids):
        if not qid:
            notes.append(message.removeprefix("note: "))
        elif chapter_of[qid] in ("start", "welcome"):
            notes.append(f"{all_ids[qid]} (author's chapter, not changed): {message}")
        elif qid in book.pending:
            notes.append(f"{all_ids[qid]} (pending: {book.pending[qid]}): {message}")
        elif chapter_of[qid] in legacy:
            notes.append(f"{all_ids[qid]} (chapter not rewritten yet): {message}")
        elif chapter_of[qid] in beta:
            # EN: D-421: the Type 0 book is a development beta drawn ahead of the recipe changes it needs.
            # PT: D-421: o livro do Tipo 0 é um beta de desenvolvimento desenhado antes das receitas que pede.
            # ZH: D-421：0 型任务书是开发测试版，先于其所需的配方改动绘制。
            notes.append(f"{all_ids[qid]} (beta chapter): {message}")
        else:
            errors.append(f"{all_ids[qid]}: {message}")


LANG_SRC = SRC / "lang"
LANG_PACK = PACK / "config" / "openloader" / "resources" / "typeomega_quests"
LANGUAGES = ("pt_br", "zh_cn")


def translatable(line: str) -> bool:
    """Plain text lines get a key; empty lines and FTB tags such as {image:...} or {@pagebreak} stay as they are."""
    stripped = line.strip()
    return bool(stripped) and not (stripped.startswith("{") and stripped.endswith("}"))


def localize(chapters: dict[str, dict], groups: dict) -> dict[str, str]:
    """Replaces every player-facing text with a {key} that FTB Quests translates, and returns the English text."""
    english: dict[str, str] = {}

    def key(name: str, text: str) -> str:
        english[name] = text
        return "{" + name + "}"

    for data in chapters.values():
        chapter_id = data["id"]
        if data.get("title"):
            data["title"] = key(f"typeomega.quest.chapter.{chapter_id}", data["title"])
        if data.get("subtitle"):
            data["subtitle"] = [key(f"typeomega.quest.chapter.{chapter_id}.subtitle.{i}", line) if translatable(line)
                                else line for i, line in enumerate(data["subtitle"])] \
                if isinstance(data["subtitle"], list) else key(f"typeomega.quest.chapter.{chapter_id}.subtitle",
                                                               data["subtitle"])
        for quest in data["quests"]:
            base = f"typeomega.quest.{quest['id']}"
            for field in ("title", "subtitle"):
                if quest.get(field) and translatable(quest[field]):  # a "{mod key}" title stays the mod's own
                    quest[field] = key(f"{base}.{field}", quest[field])
            if quest.get("description"):
                quest["description"] = [key(f"{base}.desc.{i}", line) if translatable(line) else line
                                        for i, line in enumerate(quest["description"])]
            for task in quest.get("tasks", []):
                if task.get("title"):
                    task["title"] = key(f"{base}.task.{task['id']}", task["title"])
            for reward in quest.get("rewards", []):
                if reward.get("title"):
                    reward["title"] = key(f"{base}.reward.{reward['id']}", reward["title"])
    for group in groups["chapter_groups"]:
        group["title"] = key(f"typeomega.quest.group.{group['id']}", group["title"])
    return english


def write_languages(english: dict[str, str]) -> None:
    """en_us from the source text; other languages from quests-src/lang/<lang>.json ({English text: translation})."""
    lang_dir = LANG_PACK / "assets" / "typeomega_quests" / "lang"
    lang_dir.mkdir(parents=True, exist_ok=True)
    (LANG_PACK / "pack.mcmeta").write_text(json.dumps(
        {"pack": {"description": "Type Omega quest book text", "pack_format": 15}}, indent=2) + "\n", encoding="utf-8")
    (lang_dir / "en_us.json").write_text(json.dumps(english, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for lang in LANGUAGES:
        source = LANG_SRC / f"{lang}.json"
        table = json.loads(source.read_text(encoding="utf-8")) if source.exists() else {}
        missing = sorted({text for text in english.values() if text not in table})
        translated = {name: table.get(text, text) for name, text in english.items()}
        (lang_dir / f"{lang}.json").write_text(json.dumps(translated, ensure_ascii=False, indent=1) + "\n",
                                               encoding="utf-8")
        print(f"wrote lang/{lang}.json ({len(english) - sum(1 for t in english.values() if t not in table)}"
              f"/{len(english)} translated)")
        (LANG_SRC / f"{lang}.missing.json").write_text(
            json.dumps({text: "" for text in missing}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8") \
            if missing else (LANG_SRC / f"{lang}.missing.json").unlink(missing_ok=True)


def write_phoenix_chronicles(chapters: dict, groups: dict, english: dict[str, str]) -> None:
    """Emit Phoenix Chronicles categories/*.yml, quests/<chapter>/<id>.snbt, and lang pack."""
    if PHOENIX_OUT.exists():
        shutil.rmtree(PHOENIX_OUT)

    def resolve_text(text: str, lang_map: dict[str, str]) -> str:
        return re.sub(
            r"\{([A-Za-z0-9_.-]+)\}",
            lambda m: lang_map.get(m.group(1), english.get(m.group(1), m.group(0))),
            text,
        )

    cat_dir = PHOENIX_OUT / "categories"
    cat_dir.mkdir(parents=True, exist_ok=True)
    group_chapters: dict[str, list[tuple[int, str]]] = {g["id"]: [] for g in groups["chapter_groups"]}
    for file, data in chapters.items():
        gid = data.get("group", "")
        if gid in group_chapters:
            order_val = data.get("order_index", 0)
            order_num = int(str(order_val))
            group_chapters[gid].append((order_num, file.upper()))
    for gid in group_chapters:
        group_chapters[gid].sort(key=lambda pair: pair[0])
    group_styles = {
        "148BC844BA1B4853": ("gtceu:lv_machine_hull", "0x2E86AB", "0xFFFFFF"),
        "390D444A6AEBE3D2": ("gtceu:chemical_reactor", "0x3A9D23", "0xFFFFFF"),
        "3FDC799CF6961510": ("gtna:flux_matrix", "0x9B59B6", "0xFFFFFF"),
        "5CDBA930BF6993C3": ("productivebees:honeycomb", "0xE67E22", "0xFFFFFF"),
        "64DEEAE00F8CCCAE": ("gtceu:electric_blast_furnace", "0xD35400", "0xFFFFFF"),
    }
    for g in groups["chapter_groups"]:
        gid = g["id"]
        gid_lower = gid.lower()
        display_name = resolve_text(g["title"], english).replace('"', '\\"')
        icon, color, name_color = group_styles.get(gid, ("minecraft:book", "0x4A90E2", "0xFFFFFF"))
        lines = [
            f"id: {gid_lower}",
            f"display_name: \"{display_name}\"",
            f"icon: \"{icon}\"",
            f"color: \"{color}\"",
            f"name_color: \"{name_color}\"",
            "chapters:",
        ]
        for _, ch in group_chapters.get(gid, []):
            lines.append(f"  - {ch}")
        (cat_dir / f"{gid_lower}.yml").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Copy/generate Phoenix Chronicles lang pack structure (QuestLangRegistry)
    (PHOENIX_OUT / "pack.mcmeta").write_text(
        '{\n  "pack": {\n    "pack_format": 15,\n    "description": "Phoenix Chronicles quest translations"\n  }\n}\n',
        encoding="utf-8",
    )
    pc_lang_dir = PHOENIX_OUT / "assets" / "phoenix_chronicles" / "lang"
    pc_lang_dir.mkdir(parents=True, exist_ok=True)
    src_lang_dir = PACK / "resourcepacks" / "typeomega-quests-lang" / "assets" / "typeomega" / "lang"
    if src_lang_dir.exists():
        for lang_file in src_lang_dir.glob("*.json"):
            loc_map = json.loads(lang_file.read_text(encoding="utf-8"))
            pc_lang = dict(loc_map)
            for file, data in chapters.items():
                pc_lang[f"phoenix_chronicles.chapter.{file.lower()}"] = resolve_text(data.get("title", file), loc_map)
                for q in data.get("quests", []):
                    ql = q["id"].lower()
                    pc_lang[f"phoenix_chronicles.quest.{ql}.title"] = resolve_text(q.get("title", ql), loc_map)
                    if q.get("subtitle"):
                        pc_lang[f"phoenix_chronicles.quest.{ql}.subtitle"] = resolve_text(q["subtitle"], loc_map)
                    desc_raw = "\n".join(q.get("description", [])) if isinstance(q.get("description"), list) else str(q.get("description", ""))
                    if desc_raw:
                        pc_lang[f"phoenix_chronicles.quest.{ql}.description"] = resolve_text(desc_raw, loc_map)
            (pc_lang_dir / lang_file.name).write_text(json.dumps(pc_lang, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    quests_root = PHOENIX_OUT / "quests"
    total_quests = 0
    for file, data in chapters.items():
        ch_dir = quests_root / file.lower()
        ch_dir.mkdir(parents=True, exist_ok=True)
        for q in data.get("quests", []):
            qid = q["id"]
            qid_lower = qid.lower()
            deps_lower = [d.lower() for d in q.get("dependencies", [])]
            parent = deps_lower[0] if deps_lower else "none"
            desc_raw = "\n".join(q.get("description", [])) if isinstance(q.get("description"), list) else str(q.get("description", ""))
            size_val = float(str(q.get("size", "1.0d")).rstrip("dDfF"))
            pc_quest: dict = {
                "id": qid_lower,
                "title": resolve_text(q.get("title", qid), english),
                "description": resolve_text(desc_raw, english),
                "chapter": file.upper(),
                "shape": str(q.get("shape", "SQUARE")).upper(),
                "parent": parent,
                "positionX": snbt.Raw(str(int(round(float(str(q.get("x", 0)).rstrip("dDfF")) * 80)))),
                "positionY": snbt.Raw(str(int(round(float(str(q.get("y", 0)).rstrip("dDfF")) * 80)))),
                "position_is_center": True,
                "visibility": "NORMAL",
                "repeat_mode": "NONE",
                "repeat_cooldown_hours": snbt.Raw("0"),
            }
            if size_val >= 1.5:
                pc_quest["node_size"] = "LARGE"
            if q.get("subtitle"):
                pc_quest["subtitle"] = resolve_text(q["subtitle"], english)
            if q.get("optional"):
                pc_quest["optional"] = True
            icon = q.get("icon")
            if isinstance(icon, str):
                pc_quest["icon_item"] = icon
            elif isinstance(icon, dict) and icon.get("id"):
                pc_quest["icon_item"] = icon["id"]
            if deps_lower:
                pc_quest["prerequisites"] = [{"id": d, "required": True} for d in deps_lower]
            tasks_out = []
            for t in q.get("tasks", []):
                ttype = t.get("type", "item")
                t_out: dict = {"task_id": f"typeomega:{str(t.get('id', qid)).lower()}", "optional": bool(t.get("optional", False))}
                if ttype == "item":
                    item_val = t.get("item", "")
                    tag_filter = None
                    if isinstance(item_val, dict):
                        if item_val.get("id") == "itemfilters:tag":
                            m = re.search(r'value\s*:\s*"([^"]+)"', str(item_val.get("tag", "")))
                            tag_filter = m.group(1) if m else ""
                        else:
                            item_val = item_val.get("id", "")
                    if tag_filter:
                        t_out["type"] = "tag_item"
                        t_out["tag"] = tag_filter
                        t_out["required"] = snbt.Raw(str(int(str(t.get("count", 1)).rstrip("lL"))))
                    else:
                        t_out["type"] = "item_check"
                        t_out["item_id"] = item_val
                        t_out["count"] = snbt.Raw(str(int(str(t.get("count", 1)).rstrip("lL"))))
                        t_out["consume"] = bool(t.get("consume_items", False))
                        t_out["check_ae2_storage"] = True
                elif ttype == "fluid":
                    t_out["type"] = "fluid_check"
                    t_out["fluid_id"] = t.get("fluid", "")
                    t_out["amount"] = snbt.Raw(str(int(str(t.get("amount", 1000)).rstrip("lL"))))
                    t_out["consume"] = bool(t.get("consume_items", False))
                    t_out["check_ae2_storage"] = True
                elif ttype == "checkmark":
                    t_out["type"] = "checkmark"
                elif ttype == "advancement":
                    t_out["type"] = "advancement"
                    t_out["advancement_id"] = t.get("advancement", "")
                elif ttype == "dimension":
                    t_out["type"] = "dimension"
                    t_out["dimension_id"] = t.get("dimension", "minecraft:overworld")
                else:
                    t_out["type"] = ttype
                tasks_out.append(t_out)
            if tasks_out:
                pc_quest["tasks"] = tasks_out
            rewards_out = []
            for r in q.get("rewards", []):
                rtype = r.get("type", "item")
                r_out: dict = {"type": rtype}
                if rtype == "item":
                    item_val = r.get("item", "")
                    if isinstance(item_val, dict):
                        r_out["item_id"] = item_val.get("id", "")
                        if item_val.get("tag"):
                            r_out["nbt"] = item_val["tag"]
                    else:
                        r_out["item_id"] = item_val
                    r_out["count"] = snbt.Raw(str(int(str(r.get("count", 1)).rstrip("lL"))))
                    r_out["push_to_ae2"] = True
                elif rtype == "command":
                    r_out["command"] = r.get("command", "")
                elif rtype in ("xp", "xp_levels"):
                    r_out["type"] = "xp"
                    r_out["amount"] = snbt.Raw(str(int(str(r.get("xp", r.get("xp_levels", 1))).rstrip("lL"))))
                rewards_out.append(r_out)
            if rewards_out:
                pc_quest["rewards"] = rewards_out
            (ch_dir / f"{qid_lower}.snbt").write_text(snbt.dumps(pc_quest, commas=True), encoding="utf-8")
            total_quests += 1
    print(f"wrote phoenix_chronicles: {len(chapters)} chapters, {total_quests} quests -> {PHOENIX_OUT.relative_to(PACK)}")


def cmd_build() -> int:
    book = Book()
    chapters = book.build()
    groups = book.groups_snbt()
    english = localize(chapters, groups)
    write_languages(english)
    chapters_dir = OUT / "chapters"
    chapters_dir.mkdir(parents=True, exist_ok=True)
    for file, data in chapters.items():
        (chapters_dir / f"{file}.snbt").write_text(snbt.dumps(data), encoding="utf-8")
        print(f"wrote chapters/{file}.snbt ({len(data['quests'])} quests)")
    tables_dir = OUT / "reward_tables"
    if tables_dir.exists():
        for old in tables_dir.glob("*.snbt"):
            old.unlink()
    if book.reward_tables:
        tables_dir.mkdir(parents=True, exist_ok=True)
        for table_id, table in book.reward_tables.items():
            (tables_dir / f"{table_id.lower()}.snbt").write_text(snbt.dumps(table), encoding="utf-8")
        print(f"wrote {len(book.reward_tables)} reward table(s)")
    text = "{\n\tchapter_groups: [\n" + "\n".join(
        f'\t\t{{ id: "{g["id"]}", title: "{g["title"]}" }}' for g in groups["chapter_groups"]) + "\n\t]\n}\n"
    (OUT / "chapter_groups.snbt").write_text(text, encoding="utf-8")
    print(f"wrote chapter_groups.snbt ({len(groups['chapter_groups'])} groups)")
    write_phoenix_chronicles(chapters, groups, english)
    return cmd_check()


def cmd_check() -> int:
    errors: list[str] = []
    book = Book()
    book.index()
    all_ids: dict[str, str] = {}
    quests_by_id: dict[str, dict] = {}
    chapter_of: dict[str, str] = {}
    registry_items, registry_namespaces = load_registry()
    unchecked_items: set[str] = set()

    def check_item(item_id: str, where: str) -> None:
        if registry_items is None or not isinstance(item_id, str) or ":" not in item_id:
            return
        namespace = item_id.split(":", 1)[0]
        if namespace not in registry_namespaces:
            unchecked_items.add(item_id)
        elif item_id not in registry_items:
            errors.append(f"{where}: item {item_id} does not exist in the registry export")

    def check_id(value: str, where: str) -> None:
        # FTB Quests parses ids with Long.parseLong(hex, 16): anything above 7FFF... throws and the book fails to load.
        if not re.fullmatch(r"[0-9A-F]{16}", value) or int(value, 16) > 0x7FFFFFFFFFFFFFFF or int(value, 16) == 0:
            errors.append(f"{where}: id {value} is not a positive 64-bit hex id FTB Quests can read")

    chapter_files = sorted((OUT / "chapters").glob("*.snbt"))
    if not chapter_files:
        print("ERROR: no generated FTB chapters; use tools/qa_slate_dev.py for the shipped Slate book")
        return 1
    for path in chapter_files:
        chapter = snbt.loads(path.read_text(encoding="utf-8"))
        positions = []
        for q in chapter["quests"]:
            where = f"{path.stem}: {q.get('title', q['id'])}"
            check_id(q["id"], where)
            chapter_of[q["id"]] = path.stem
            if q["id"] in all_ids:
                errors.append(f"{where}: duplicate id {q['id']} (also {all_ids[q['id']]})")
            all_ids[q["id"]] = where
            quests_by_id[q["id"]] = q
            if not q.get("title") or not q.get("description"):
                errors.append(f"{where}: missing title or description")
            if any("TODO" in line for line in q.get("description", [])):
                errors.append(f"{where}: unfinished text")
            for reward in q.get("rewards", []):
                check_id(reward["id"], where)
                check_item(reward.get("item"), where)
            for task in q["tasks"]:
                check_id(task["id"], where)
                if task["id"] in all_ids and all_ids[task["id"]] != where:
                    errors.append(f"{where}: duplicate task id {task['id']}")
                all_ids[task["id"]] = where
                item = task.get("item")
                check_item(item, where)
                if isinstance(item, str) and not re.fullmatch(r"[a-z0-9_.-]+:[a-z0-9_./-]+", item):
                    errors.append(f"{where}: malformed item id {item!r}")
            positions.append((q.get("title"), snbt.number(q["x"]), snbt.number(q["y"]), snbt.number(q.get("size", "1.0d"))))
        for i, (a, ax, ay, asize) in enumerate(positions):
            for b, bx, by, bsize in positions[i + 1:]:
                reach = (asize + bsize) / 2
                if abs(ax - bx) < reach and abs(ay - by) < reach:
                    errors.append(f"{path.stem}: {a!r} and {b!r} overlap")
    for qid, q in quests_by_id.items():
        for dep in q.get("dependencies", []):
            if dep not in quests_by_id:
                errors.append(f"{all_ids[qid]}: depends on an unknown quest {dep}")
    # cycles
    state: dict[str, int] = {}

    def visit(qid, trail):
        if state.get(qid) == 2:
            return
        if state.get(qid) == 1:
            errors.append("dependency cycle through " + " -> ".join(all_ids[t] for t in trail + [qid]))
            return
        state[qid] = 1
        for dep in quests_by_id[qid].get("dependencies", []):
            if dep in quests_by_id:
                visit(dep, trail + [qid])
        state[qid] = 2

    for qid in quests_by_id:
        visit(qid, [])
    # links point at real quests
    for path in chapter_files:
        chapter_data = snbt.loads(path.read_text(encoding="utf-8"))
        check_id(chapter_data["id"], f"{path.stem} (chapter)")
        for link in chapter_data.get("quest_links", []):
            check_id(link["id"], f"{path.stem} (link)")
            if link["linked_quest"] not in quests_by_id:
                errors.append(f"{path.stem}: link to an unknown quest {link['linked_quest']}")
    check_reward_rules(book, quests_by_id, chapter_of, all_ids, errors)
    notes: list[str] = []
    check_reachability(book, quests_by_id, chapter_of, all_ids, errors, notes)
    check_layout(book, quests_by_id, chapter_of, errors, notes)
    for line in errors:
        print("ERROR:", line)
    for line in notes:
        print("note:", line)
    if unchecked_items:
        pack_items = set((REGISTRY / "pack" / "items.txt").read_text(encoding="utf-8").split()) \
            if (REGISTRY / "pack" / "items.txt").exists() else set()
        missing = sorted(i for i in unchecked_items if i not in pack_items)
        print(f"note: {len(unchecked_items)} item id(s) from mods outside the core registry: "
              + ", ".join(sorted(unchecked_items)))
        for item in missing:
            errors.append(f"item {item} does not exist in the full-pack export either")
            print("ERROR:", errors[-1])
    total = len(quests_by_id)
    if not errors:
        print(f"OK: {len(chapter_files)} chapters, {total} quests")
    return 1 if errors else 0


def cmd_why(title: str, token: str) -> int:
    """Explain why `token` (i:<item> or f:<fluid>) is out of reach right before the quest titled `title`."""
    import reach
    book = Book()
    book.index()
    quests, names = {}, {}
    for path in sorted((OUT / "chapters").glob("*.snbt")):
        if path.stem == "periodic":
            continue
        for q in snbt.loads(path.read_text(encoding="utf-8"))["quests"]:
            quests[q["id"]] = q
            names[q["id"]] = f"{path.stem}: {q.get('title')}"
    target = [qid for qid, name in names.items() if name.endswith(": " + title) or name == title]
    if len(target) != 1:
        print(f"{len(target)} quests match {title!r}")
        return 1
    for _qid, state in reach.check(quests, names, stop_at=target[0]):
        if isinstance(state, reach.State):
            print("\n".join(reach.explain(state, token, depth=4)))
    return 0


def cmd_audit(title: str, items: list[str]) -> int:
    """Shortcut audit right before the quest titled `title`: machines the book does not ask for yet but the player can
    build, how much each opens, and (for each given i:/f: token) the route they open to it."""
    import reach
    book = Book()
    book.index()
    quests, names = {}, {}
    for path in sorted((OUT / "chapters").glob("*.snbt")):
        if path.stem == "periodic":
            continue
        for q in snbt.loads(path.read_text(encoding="utf-8"))["quests"]:
            quests[q["id"]] = q
            names[q["id"]] = f"{path.stem}: {q.get('title')}"
    target = [qid for qid, name in names.items() if name.endswith(": " + title) or name == title]
    if len(target) != 1:
        print(f"{len(target)} quests match {title!r}")
        return 1
    state = next(s for _q, s in reach.check(quests, names, stop_at=target[0])
                 if isinstance(s, reach.State))
    full, opened = reach.unbooked_surface(state)
    book_items = {t.get("item") for q in quests.values() for t in q["tasks"]}
    print("Machines the player can build here that open new things (not in the book marked *):")
    for machine, count in sorted(opened.items(), key=lambda kv: -kv[1]):
        print(f"  {'*' if machine not in book_items else ' '} {machine:48s} +{count}")
    gained = [full.m.names[t] for t, v in enumerate(full.have) if v and not state.have[t]
              and full.m.names[t].startswith(("i:", "f:", "p:"))]
    print(f"{len(gained)} items, fluids or power tiers become reachable that the book has not led to yet.")
    for token in items:
        print("\n".join(reach.derivation(full, token, stop=state, limit=7)) or f"{token}: not reachable even so")
    return 0


def main() -> int:
    if len(sys.argv) >= 3 and sys.argv[1] == "audit":
        return cmd_audit(sys.argv[2], sys.argv[3:])
    if len(sys.argv) == 4 and sys.argv[1] == "why":
        return cmd_why(sys.argv[2], sys.argv[3])
    if len(sys.argv) != 2 or sys.argv[1] not in ("build", "check"):
        print(__doc__)
        return 2
    return cmd_build() if sys.argv[1] == "build" else cmd_check()


if __name__ == "__main__":
    sys.exit(main())
