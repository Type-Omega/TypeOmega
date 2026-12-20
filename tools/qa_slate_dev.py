#!/usr/bin/env python3
"""Read-only QA for the Slate quest book actually indexed by Packwiz.

This is not a Slate exporter or a Forge/playthrough test. The Type Omega
authoring TOML identifies the chapters; the shipped JSON defines gameplay.
Project item tags are checked in the locked Core JAR. An optional Forge
export checks registry IDs, not SNBT payloads or the runtime contents of tags.
"""
from __future__ import annotations

import argparse
from collections import Counter, deque
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import re
import sys
import tomllib
from zipfile import BadZipFile, ZipFile


SLATE = Path("config/slate/quests")
SOURCE = Path("quests-src/book.toml")
LOCK = Path("manifest/full.lock.json")
LANG = Path("config/openloader/resources/typeomega_quests/assets/typeomega_quests/lang")
LOCALES = ("en_us", "pt_br", "zh_cn")
# ROADMAP: First Fire precedes Steam, the Moon closes HV. Later chapters are
# validated for integrity too, but this suite does not require their progression.
ROUTE = (
    "type0_0_first_fire",
    "type0_1_steam_steel",
    "type0_2_electricity",
    "type0_3_blast_furnace",
    "type0_4_medium_voltage",
    "type0_5_end_of_mv",
    "type0_6_power_grid",
    "type0_7_moon",
)
TRANSLATION = re.compile(r"\{(typeomega\.quest\.[\w.]+)\}")
ID = re.compile(r"[a-z0-9_.-]+")
RESOURCE_ID = re.compile(r"[a-z0-9_.-]+:[a-z0-9_./-]+")


def require(condition, message: str) -> None:
    if not condition:
        raise ValueError(message)


def json_object(data: bytes, name: str) -> dict:
    def pairs(entries):
        obj = {}
        for key, value in entries:
            require(key not in obj, f"{name}: duplicate JSON key {key!r}")
            obj[key] = value
        return obj

    def reject_constant(value):
        raise ValueError(f"{name}: invalid JSON constant {value}")

    value = json.loads(data, object_pairs_hook=pairs, parse_constant=reject_constant)
    require(isinstance(value, dict), f"{name}: expected JSON object")
    return value


def stable_entry(chapter: str) -> str:
    # Same ID rule as questgen.ident + Slate's FTB importer, without loading
    # or running the generator (which writes the legacy book, not Slate).
    value = int(sha256(f"quest:{chapter}:entry".encode()).hexdigest()[:16], 16) & ((1 << 63) - 1)
    return f"{chapter}/typeomega_quest_{value or 1:016x}"


def valid_id(value) -> bool:
    return isinstance(value, str) and ID.fullmatch(value) is not None


def resolve(chapter: str, link: str) -> str:
    require(isinstance(link, str), f"{chapter}: expected quest reference, got {link!r}")
    resolved = link if "/" in link else f"{chapter}/{link}"
    fields = resolved.split("/")
    require(len(fields) == 2 and all(valid_id(field) for field in fields), f"{chapter}: malformed quest reference {link!r}")
    return resolved


def check_dag(edges: dict[str, set[str]]) -> None:
    incoming = {node: len(needs) for node, needs in edges.items()}
    followers: dict[str, list[str]] = {node: [] for node in edges}
    for node, needs in edges.items():
        for need in needs:
            require(need in followers, f"{node}: unknown prerequisite {need}")
            followers[need].append(node)
    ready = deque(node for node, count in incoming.items() if count == 0)
    while ready:
        for follower in followers[ready.popleft()]:
            incoming[follower] -= 1
            if incoming[follower] == 0:
                ready.append(follower)
    blocked = sorted(node for node, count in incoming.items() if count)
    require(not blocked, f"prerequisite cycle (cycle or downstream): {', '.join(blocked[:8])}")


def check_book(book: dict, chapters: dict[str, dict], source: dict) -> dict:
    groups = [group["id"] for group in book["groups"]]
    require(bool(groups) and all(valid_id(group) for group in groups), "book.json: invalid chapter groups")
    require(len(set(groups)) == len(groups), "book.json: duplicate chapter group")
    declared = [chapter["file"] for chapter in source["chapter"]]
    require(len(set(declared)) == len(declared), f"{SOURCE}: duplicate chapter declaration")
    require(
        set(declared) == chapters.keys(),
        f"{SOURCE}: only in TOML {sorted(set(declared) - chapters.keys())}; only in Slate {sorted(chapters.keys() - set(declared))}",
    )
    require({"welcome", *ROUTE} <= chapters.keys(), "missing Welcome or a First Fire–HV chapter")
    require(not {"modes", "start"} & chapters.keys(), "retired chapter present")
    require([chapters[name].get("order") for name in ROUTE] == list(range(len(ROUTE))), "First Fire–HV chapter order changed")

    ids: dict[str, str] = {}
    counts: dict[str, int] = {}
    edges: dict[str, set[str]] = {}
    links: dict[str, set[str]] = {name: set() for name in chapters}
    task_counts: Counter[str] = Counter()
    for name, chapter in chapters.items():
        require(valid_id(name) and chapter.get("id", name) == name, f"{name}: chapter ID does not match filename")
        require(chapter.get("group") in groups, f"{name}: unknown chapter group {chapter.get('group')!r}")
        quests = chapter["quests"]
        require(isinstance(quests, list) and bool(quests), f"{name}: no quests")
        counts[name] = len(quests)
        for quest in quests:
            ident = quest["id"]
            require(valid_id(ident), f"{name}: invalid quest ID {ident!r}")
            key = f"{name}/{ident}"
            require(ident not in ids, f"{key}: duplicate quest ID (first appears in {ids.get(ident)})")
            ids[ident] = key
            require(isinstance(quest.get("title"), str) and quest["title"].strip(), f"{key}: missing title")
            for field in ("x", "y"):
                point = quest.get(field)
                require(type(point) in (int, float) and math.isfinite(point), f"{key}: invalid {field} coordinate")

            deps = quest.get("deps", [])
            require(isinstance(deps, list), f"{key}: deps should be a list")
            edges[key] = {resolve(name, link) for link in deps}
            require(len(edges[key]) == len(deps), f"{key}: duplicate prerequisite")
            tasks = quest["tasks"]
            require(isinstance(tasks, list) and bool(tasks), f"{key}: no tasks")
            for task in tasks:
                kind = task["type"]
                require(valid_id(kind), f"{key}: invalid task type {kind!r}")
                task_counts[kind] += 1
                if kind in ("item", "advancement", "quest"):
                    value = task.get(kind)
                    require(isinstance(value, str) and value.strip(), f"{key}: empty {kind} task payload")
                if kind == "quest":
                    links[name].add(resolve(name, task["quest"]))

    check_dag(edges)
    for name, targets in links.items():
        require(targets <= edges.keys(), f"{name}: dangling quest task targets {sorted(targets - edges.keys())}")

    first_entry = stable_entry(ROUTE[0])
    require(first_entry in edges and not edges[first_entry], f"{first_entry}: missing or gated First Fire entry")
    require(first_entry in links["welcome"], "Welcome no longer links to First Fire")
    for previous, chapter in zip(ROUTE, ROUTE[1:]):
        entry = stable_entry(chapter)
        require(entry in edges and any(dep.startswith(f"{previous}/") for dep in edges[entry]),
                f"{entry}: missing gate from the previous chapter {previous}")
        require(entry in links[previous], f"{previous}: no quest task links to {entry}")
    return {
        "chapters": counts,
        "quests": len(edges),
        "prerequisite_edges": sum(map(len, edges.values())),
        "quest_task_links": sum(map(len, links.values())),
        "tasks": dict(sorted(task_counts.items())),
        "steam_to_hv_route": list(ROUTE),
    }


def check_locales(references: set[str], locales: dict[str, dict]) -> dict:
    require(bool(references), "no Type Omega translation references in Slate")
    for language, translations in locales.items():
        missing = sorted(references - translations.keys())
        require(not missing, f"{language}: {len(missing)} missing quest keys, e.g. {', '.join(missing[:5])}")
        invalid = sorted(key for key in references if not isinstance(translations[key], str) or not translations[key].strip())
        require(not invalid, f"{language}: {len(invalid)} blank/non-string quest keys, e.g. {', '.join(invalid[:5])}")
    return {language: len(references) for language in locales}


def check_packwiz(index: dict, digests: dict[str, str]) -> None:
    require(index.get("hash-format") == "sha256", "index.toml: expected SHA-256")
    paths = [entry["file"] for entry in index["files"]]
    require(len(set(paths)) == len(paths), "index.toml: duplicate indexed path")
    indexed = {entry["file"]: entry["hash"] for entry in index["files"]}
    for path, digest in digests.items():
        require(indexed.get(path) == digest, f"index.toml: missing or stale hash for {path}")
    for path in indexed:
        require(not path.startswith(("config/ftbquests/", "config/phoenix_chronicles/")), f"legacy quest artifact indexed: {path}")


def registry_refs(chapters: dict[str, dict]):
    """Yield (kind, context, value) only for Slate's item/fluid task and item reward fields."""
    def item_rewards(rewards, context):
        for i, reward in enumerate(rewards):
            where = f"{context}[{i}]"
            kind = reward.get("type")
            if kind == "item":
                yield "item", where, reward.get("item")
            if kind in ("all", "choice", "random"):
                yield from item_rewards(reward.get("choices", []), f"{where}.choices")

    for chapter, document in chapters.items():
        for quest in document["quests"]:
            context = f"{chapter}/{quest['id']}"
            for i, task in enumerate(quest["tasks"]):
                kind = task["type"]
                if kind in ("item", "fluid"):
                    yield kind, f"{context} tasks[{i}]", task.get(kind)
            yield from item_rewards(quest.get("rewards", []), f"{context} rewards")


def item_base_with_snbt(value: str) -> str | None:
    """Recognize one compound suffix without claiming to parse or validate SNBT."""
    base, brace, tail = value.partition("{")
    if not brace or RESOURCE_ID.fullmatch(base) is None:
        return None
    depth = 1
    quote = ""
    escaped = False
    for i, char in enumerate(tail):
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = ""
        elif char in ("'", '"'):
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return base if i == len(tail) - 1 else None
    return None


def check_project_item_tags(chapters: dict[str, dict], get, index: dict) -> dict:
    """Check Type Omega item tag declarations in the locked, indexed Core JAR."""
    tags: dict[str, list[str]] = {}
    for kind, context, value in registry_refs(chapters):
        if (kind == "item" and isinstance(value, str) and value.startswith("#typeomega:")
                and RESOURCE_ID.fullmatch(value[1:])):
            tags.setdefault(value[1:], []).append(context)
    if not tags:
        return {"references_checked": 0, "definitions_checked": []}

    lock = json_object(get(LOCK), LOCK.as_posix())
    core = [entry for entry in lock["mods"] if entry.get("mod_id") == "typeomega"]
    require(len(core) == 1, f"{LOCK}: expected one locked Type Omega Core JAR")
    filename = core[0]["filename"]
    require(isinstance(filename, str) and re.fullmatch(r"[A-Za-z0-9_.+-]+\.jar", filename),
            f"{LOCK}: invalid Type Omega Core JAR filename")
    # The lock may record the author's local build path; check the shipped copy only.
    jar_path = Path("mods") / filename
    data = get(jar_path)
    digest = sha256(data).hexdigest()
    require(core[0].get("sha256") == digest, f"{jar_path}: SHA-256 differs from {LOCK}")
    require(any(entry["file"] == jar_path.as_posix() and entry["hash"] == digest for entry in index["files"]),
            f"index.toml: missing or stale hash for {jar_path}")

    try:
        with ZipFile(BytesIO(data)) as jar:
            members = Counter(jar.namelist())
            for tag, contexts in sorted(tags.items()):
                namespace, path = tag.split(":", 1)
                name = f"data/{namespace}/tags/items/{path}.json"
                context = f"{contexts[0]}: #{tag}"
                require(members[name] == 1, f"{context}: expected one {name} declaration in {jar_path}")
                declaration = json_object(jar.read(name), f"{jar_path}:{name}")
                require(isinstance(declaration.get("values"), list),
                        f"{context}: {jar_path}:{name} must declare a values array")
    except BadZipFile as exc:
        raise ValueError(f"{jar_path}: invalid JAR: {exc}") from exc

    return {
        "references_checked": sum(map(len, tags.values())),
        "definitions_checked": sorted(tags),
        "source": jar_path.as_posix(),
        "source_sha256": digest,
    }


def check_registry(chapters: dict[str, dict], read_export, verified_item_tags=()) -> dict:
    names = {"item": "items.txt", "fluid": "fluids.txt"}
    checked: Counter[str] = Counter()
    skipped: Counter[str] = Counter()
    entries: dict[str, set[str]] = {}
    digests = {}
    missing = []
    item_bases_checked = 0
    for kind, context, value in registry_refs(chapters):
        if kind == "item" and isinstance(value, str) and value.startswith("#") and value[1:] in verified_item_tags:
            continue  # Report separately: a physical declaration is not a registry ID.
        simple = isinstance(value, str) and RESOURCE_ID.fullmatch(value) is not None
        base = value if simple else None
        if not simple and kind == "item" and isinstance(value, str):
            base = item_base_with_snbt(value)
        if base is None:
            skipped[kind] += 1
            continue
        filename = names[kind]
        if kind not in entries:
            payload = read_export(filename)
            lines = {line.strip() for line in payload.decode().splitlines() if line.strip()}
            require(lines and all(RESOURCE_ID.fullmatch(line) for line in lines),
                    f"{filename}: expected a nonempty registry export with one resource ID per line")
            entries[kind] = lines
            digests[filename] = sha256(payload).hexdigest()
        if simple:
            checked[kind] += 1
        else:
            item_bases_checked += 1
        if base not in entries[kind]:
            reference = value if simple else f"base item ID {base} (SNBT suffix not checked)"
            missing.append(f"{context}: {reference} not found in {filename}")
    if missing:
        details = "\n".join(missing[:25])
        suffix = f"\n... and {len(missing) - 25} more" if len(missing) > 25 else ""
        raise ValueError(f"{len(missing)} unknown explicit registry reference(s):\n{details}{suffix}")
    return {
        "checked": {kind: checked[kind] for kind in names},
        "item_base_ids_checked": item_bases_checked,
        "skipped_non_simple": {kind: skipped[kind] for kind in names},
        "export_sha256": digests,
    }


def audit(root: Path, registry: Path | None = None) -> dict:
    def get(relative: Path) -> bytes:
        try:
            return (root / relative).read_bytes()
        except OSError as exc:
            raise ValueError(f"{relative.as_posix()}: {exc.strerror}") from exc

    book_path = SLATE / "book.json"
    chapter_paths = sorted(p.relative_to(root) for p in (root / SLATE / "chapters").glob("*.json"))
    chapter_bytes = {p: get(p) for p in chapter_paths}
    book_bytes = get(book_path)
    locale_bytes = {language: get(LANG / f"{language}.json") for language in LOCALES}
    source_bytes = get(SOURCE)
    chapters = {p.stem: json_object(data, p.as_posix()) for p, data in chapter_bytes.items()}
    report = check_book(json_object(book_bytes, book_path.as_posix()), chapters, tomllib.loads(source_bytes.decode()))
    references: set[str] = set()
    for data in (book_bytes, *chapter_bytes.values()):
        references.update(TRANSLATION.findall(data.decode()))
    report["locale_keys"] = check_locales(references, {k: json_object(v, f"{LANG}/{k}.json") for k, v in locale_bytes.items()})
    artifacts = {book_path: book_bytes, **chapter_bytes}
    artifacts.update({LANG / f"{k}.json": v for k, v in locale_bytes.items()})
    digests = {p.as_posix(): sha256(data).hexdigest() for p, data in artifacts.items()}
    index_bytes = get(Path("index.toml"))
    index = tomllib.loads(index_bytes.decode())
    check_packwiz(index, digests)
    manifest = tomllib.loads(get(Path("pack.toml")).decode())["index"]
    index_sha256 = sha256(index_bytes).hexdigest()
    require(manifest.get("file") == "index.toml" and manifest.get("hash-format") == "sha256"
            and manifest.get("hash") == index_sha256, "pack.toml: missing or stale index.toml hash")
    tags = check_project_item_tags(chapters, get, index)
    report["project_item_tag_definitions"] = tags
    if registry is not None:
        def read_export(filename: str) -> bytes:
            try:
                return (registry / filename).read_bytes()
            except OSError as exc:
                raise ValueError(f"registry export {filename}: {exc.strerror}") from exc

        report["registry"] = check_registry(chapters, read_export, tags["definitions_checked"])
    report["runtime_sha256"] = digests
    report["authoring_book_toml_sha256"] = sha256(source_bytes).hexdigest()
    report["packwiz_index_sha256"] = index_sha256
    return report


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1], help="modpack root")
    cli.add_argument("--registry", type=Path, help="Forge export directory for item/fluid registry IDs (SNBT item bases only)")
    cli.add_argument("--json", action="store_true", help="include counts and artifact SHA-256 in JSON")
    args = cli.parse_args()
    try:
        report = audit(args.root.resolve(), args.registry)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        print(f"Slate static QA FAILED: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Slate static QA OK: {len(report['chapters'])} chapters, {report['quests']} quests, "
              f"{report['prerequisite_edges']} prerequisite links, {report['quest_task_links']} quest-task links.")
        print("First Fire–HV: " + " → ".join(f"{ch} ({report['chapters'][ch]})" for ch in report["steam_to_hv_route"]))
        print(f"Locale keys: {report['locale_keys']}. Indexed book + locales: {len(report['runtime_sha256'])} files.")
        print(f"Packwiz index SHA-256: {report['packwiz_index_sha256']}")
        tags = report["project_item_tag_definitions"]
        if tags["references_checked"]:
            print(f"Project item tags: {tags['references_checked']} references found in "
                  f"{len(tags['definitions_checked'])} declarations in {tags['source']} "
                  "(not resolved by Forge).")
        if "registry" in report:
            registry = report["registry"]
            print(f"Registry IDs: {registry['checked']} plain IDs checked; "
                  f"{registry['item_base_ids_checked']} item base IDs checked (SNBT payloads not validated); "
                  f"{registry['skipped_non_simple']} unsupported references skipped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
