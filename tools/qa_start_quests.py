#!/usr/bin/env python3
"""Audit the book entry (D-426): the 0.0 First Fire chapter and the Welcome chapter in Phoenix Chronicles layout."""

import argparse
import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import snbt  # noqa: E402


def _parse_snbt(text: str):
    cleaned = re.sub(r"(?m)^\s*//.*$", "", text)
    return snbt.loads(cleaned)


def _load_chapter(chapter_dir: Path) -> list[dict]:
    return [_parse_snbt(p.read_text(encoding="utf-8")) for p in sorted(chapter_dir.glob("*.snbt"))]


def audit(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--prism",
        type=Path,
        default=Path.home() / ".local/share/PrismLauncher/instances/GTIA (full pack)/minecraft/config/phoenix_chronicles/quests",
    )
    ap.add_argument(
        "--check-prism",
        action="store_true",
        help="also require the installed copy to be byte-identical to the source",
    )
    args = ap.parse_args(argv)
    pack = Path(__file__).resolve().parents[1]
    source = pack / "config/phoenix_chronicles/quests"
    from questgen import ident

    assert not (source / "start").exists(), "The retired Start chapter must not be generated"
    assert not (source / "modes").exists(), "The modes chapter must not be generated"

    first_qs = _load_chapter(source / "type0_0_first_fire")
    welcome_qs = _load_chapter(source / "welcome")
    assert first_qs, "type0_0_first_fire has no quests"
    assert welcome_qs, "welcome has no quests"

    chapter_of = {q["id"]: "type0_0" for q in first_qs} | {q["id"]: "welcome" for q in welcome_qs}
    qs = {q["id"]: q for q in first_qs + welcome_qs}
    assert len(qs) == len(first_qs) + len(welcome_qs), "A quest id is in both chapters"

    ids = []
    for q in qs.values():
        ids.append(q["id"])
        assert q.get("title") and q.get("subtitle"), f"Missing title/subtitle in {q['id']}"
        assert len(q["subtitle"]) <= 70
        assert q.get("description")
        for p in q.get("prerequisites", []):
            dep = p["id"]
            assert dep in qs and dep != q["id"], f"Invalid prereq {dep} in {q['id']}"
            assert chapter_of[dep] == chapter_of[q["id"]], f"Cross-chapter prereq {dep} in {q['id']}"
        assert q.get("tasks"), f"No tasks in {q['id']}"
        for t in q["tasks"]:
            ids.append(t["task_id"])
            assert t["type"] in ("item_check", "tag_item", "checkmark", "fluid_check", "advancement", "dimension")

    assert len(ids) == len(set(ids)), "Duplicate object ID"

    visiting = set()
    visited = set()

    def visit(i):
        assert i not in visiting, "Dependency cycle"
        if i in visited:
            return
        visiting.add(i)
        for p in qs[i].get("prerequisites", []):
            if p["id"] in qs:
                visit(p["id"])
        visiting.remove(i)
        visited.add(i)

    for i in qs:
        visit(i)

    entry = ident("quest:type0_0_first_fire:entry")
    assert entry in qs and chapter_of[entry] == "type0_0" and not qs[entry].get("prerequisites"), "0.0 needs a free entry quest"

    if args.check_prism:
        for rel_dir in ("type0_0_first_fire", "welcome"):
            for src_file in sorted((source / rel_dir).glob("*.snbt")):
                dst_file = args.prism / rel_dir / src_file.name
                assert dst_file.exists() and src_file.read_bytes() == dst_file.read_bytes(), f"Prism mismatch: {rel_dir}/{src_file.name}"

    print(
        f"Entry OK (Phoenix Chronicles): {len(qs)} quests (0.0: {len(first_qs)}, Welcome: {len(welcome_qs)}), "
        f"{len(ids)} unique IDs, no cycles."
    )
    return len(qs)


if __name__ == "__main__":
    audit()
