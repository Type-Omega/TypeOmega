"""Regression checks for the read-only Slate validator; no filesystem fixtures."""
from pathlib import Path
import tomllib
import unittest

from qa_slate_dev import (
    ROUTE,
    SLATE,
    SOURCE,
    audit,
    check_book,
    check_dag,
    check_locales,
    check_packwiz,
    check_registry,
    json_object,
)


ROOT = Path(__file__).resolve().parents[1]


class TestSlateStaticQa(unittest.TestCase):
    def test_candidate_book(self):
        result = audit(ROOT)
        self.assertEqual(result["steam_to_hv_route"], list(ROUTE))
        self.assertTrue(all(result["chapters"][name] > 0 for name in ROUTE))
        self.assertEqual(len(set(result["locale_keys"].values())), 1)

    def test_duplicate_json_key(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            json_object(b'{"id": "first", "id": "second"}', "broken.json")

    def test_missing_prerequisite(self):
        with self.assertRaisesRegex(ValueError, "unknown prerequisite"):
            check_dag({"chapter/a": {"chapter/b"}})

    def test_prerequisite_cycle(self):
        with self.assertRaisesRegex(ValueError, "prerequisite cycle"):
            check_dag({"chapter/a": {"chapter/b"}, "chapter/b": {"chapter/a"}})

    def test_missing_locale_key(self):
        with self.assertRaisesRegex(ValueError, r"zh_cn: 1 missing quest keys"):
            check_locales({"title"}, {"en_us": {"title": "Welcome"}, "zh_cn": {}})

    def test_stale_index_hash(self):
        with self.assertRaisesRegex(ValueError, "missing or stale hash"):
            check_packwiz({"hash-format": "sha256", "files": [{"file": "book", "hash": "before"}]}, {"book": "after"})

    def test_legacy_artifact_indexed(self):
        index = {"hash-format": "sha256", "files": [{"file": "config/ftbquests/old.snbt", "hash": "irrelevant"}]}
        with self.assertRaisesRegex(ValueError, "legacy quest artifact indexed"):
            check_packwiz(index, {})

    def test_missing_route_gate(self):
        chapter_root = ROOT / SLATE / "chapters"
        chapters = {p.stem: json_object(p.read_bytes(), p.name) for p in chapter_root.glob("*.json")}
        book = json_object((ROOT / SLATE / "book.json").read_bytes(), "book.json")
        source = tomllib.loads((ROOT / SOURCE).read_text(encoding="utf-8"))
        chapters["type0_1_steam_steel"]["quests"][0]["deps"] = []
        with self.assertRaisesRegex(ValueError, "missing gate from the previous chapter type0_0_first_fire"):
            check_book(book, chapters, source)


class TestSlateRegistryQa(unittest.TestCase):
    def test_only_explicit_item_ids(self):
        chapters = {"steam": {"quests": [{
            "id": "entry",
            "tasks": [
                {"type": "item", "item": "minecraft:stick"},
                {"type": "item", "item": "#forge:ingots"},
                {"type": "item", "item": "minecraft:stick|minecraft:feather"},
                {"type": "item", "item": "stick"},
                {"type": "item", "item": "minecraft:stone*"},
                {"type": "checkmark", "item": "unused:default", "icon": "icon:is_not_a_task"},
            ],
            "rewards": [
                {"type": "item", "item": "gtceu:iron_hammer{Unbreakable:1b}"},
                {"type": "item", "item": "example:sallet[example:variant=2]"},
                {"type": "choice", "choices": [{"type": "item", "item": "minecraft:feather"}]},
                {"type": "command", "item": "not_relevant:unused_field"},
            ],
        }]}}
        read = {"items.txt": b"minecraft:stick\nminecraft:feather\n"}.__getitem__
        result = check_registry(chapters, read)
        self.assertEqual(result["checked"], {"item": 2, "fluid": 0})
        self.assertEqual(result["skipped_non_simple"], {"item": 6, "fluid": 0})
        self.assertEqual(list(result["export_sha256"]), ["items.txt"])

    def test_unknown_tasks_rewards_and_fluid_are_reported_with_context(self):
        chapters = {"steam": {"quests": [{
            "id": "entry",
            "tasks": [{"type": "item", "item": "mod:removed"}, {"type": "fluid", "fluid": "mod:coolant"}],
            "rewards": [{"type": "choice", "choices": [{"type": "item", "item": "mod:retired"}]}],
        }]}}
        read = {"items.txt": b"minecraft:stick\nmod:coolant\n", "fluids.txt": b"minecraft:water\n"}.__getitem__
        with self.assertRaises(ValueError) as error:
            check_registry(chapters, read)
        message = str(error.exception)
        self.assertIn("steam/entry tasks[0]: mod:removed not found in items.txt", message)
        self.assertIn("steam/entry tasks[1]: mod:coolant not found in fluids.txt", message)
        self.assertIn("steam/entry rewards[0].choices[0]: mod:retired not found in items.txt", message)

    def test_fluid_registry_is_used_only_for_plain_fluid_ids(self):
        chapters = {"steam": {"quests": [{
            "id": "entry",
            "tasks": [
                {"type": "fluid", "fluid": "#minecraft:water"},
                {"type": "fluid", "fluid": "minecraft:water"},
            ],
        }]}}
        result = check_registry(chapters, {"fluids.txt": b"minecraft:water\n"}.__getitem__)
        self.assertEqual(result["checked"], {"item": 0, "fluid": 1})
        self.assertEqual(result["skipped_non_simple"], {"item": 0, "fluid": 1})

    def test_empty_or_non_registry_file_is_rejected(self):
        chapters = {"steam": {"quests": [{"id": "entry", "tasks": [{"type": "item", "item": "minecraft:stick"}]}]}}
        for data in (b"", b"minecraft:stick\nnot-a-registry-line\n"):
            with self.subTest(data=data):
                with self.assertRaisesRegex(ValueError, "items.txt: expected a nonempty registry export"):
                    check_registry(chapters, lambda _: data)


if __name__ == "__main__":
    unittest.main()
