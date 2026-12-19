#!/usr/bin/env python3
"""Validate the shipped Slate quest book, including the Welcome and First Fire entries."""

import argparse
import json
import re
from pathlib import Path

from questgen import ident


def audit(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prism", type=Path, default=Path.home() /
                        ".local/share/PrismLauncher/instances/GTIA (full pack)/minecraft/config/slate/quests")
    parser.add_argument("--check-prism", action="store_true")
    args = parser.parse_args(argv)
    pack = Path(__file__).resolve().parents[1]
    source = pack / "config/slate/quests"
    chapters = sorted((source / "chapters").glob("*.json"))
    files = [source / "book.json", *chapters]
    language = pack / "config/openloader/resources/typeomega_quests/assets/typeomega_quests/lang/en_us.json"
    keys = json.loads(language.read_text(encoding="utf-8"))
    quests = {}
    for path in files:
        text = path.read_text(encoding="utf-8")
        for key in re.findall(r"\{(typeomega\.quest\.[\w.]+)\}", text):
            assert key in keys, f"{path.name}: missing translation {key}"
        if args.check_prism:
            assert (args.prism / path.relative_to(source)).read_bytes() == path.read_bytes(), path.name
        if path == files[0]:
            continue
        assert path.stem not in {"start", "modes"}, f"Retired chapter {path.stem}"
        for quest in json.loads(text)["quests"]:
            name = f"{path.stem}/{quest['id']}"
            assert name not in quests, f"Duplicate quest {name}"
            quests[name] = quest

    finished = set()
    visiting = set()

    def visit(name):
        assert name in quests, f"Missing prerequisite {name}"
        assert name not in visiting, f"Dependency cycle at {name}"
        if name in finished:
            return
        visiting.add(name)
        chapter = name.split("/")[0]
        for dep in quests[name].get("deps", []):
            visit(dep if "/" in dep else f"{chapter}/{dep}")
        visiting.remove(name)
        finished.add(name)

    for name in quests:
        visit(name)
    entry = ident("quest:type0_0_first_fire:entry").lower()
    assert not quests[f"type0_0_first_fire/typeomega_quest_{entry}"].get("deps")
    assert any(name.startswith("welcome/") for name in quests)
    print(f"Slate book OK: {len(chapters)} chapters, {len(quests)} quests.")


if __name__ == "__main__":
    audit()
