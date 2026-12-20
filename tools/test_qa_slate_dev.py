"""Regression checks for the read-only Slate validator; no filesystem fixtures."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tomllib
import unittest
from zipfile import ZipFile

from qa_slate_dev import (
    LOCK,
    ROUTE,
    SLATE,
    SOURCE,
    audit,
    check_book,
    check_dag,
    check_locales,
    check_packwiz,
    check_project_item_tags,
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
        self.assertNotIn("registry", result)
        self.assertIn("project_item_tag_definitions", result)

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
    def test_simple_items_and_snbt_base_ids_are_counted_separately(self):
        chapters = {"steam": {"quests": [{
            "id": "entry",
            "tasks": [
                {"type": "item", "item": "minecraft:stick"},
                {"type": "item", "item": "#forge:ingots"},
                {"type": "item", "item": "minecraft:stick|minecraft:feather"},
                {"type": "item", "item": "stick"},
                {"type": "item", "item": "minecraft:stone*"},
                {"type": "item", "item": "minecraft:stick{}|minecraft:feather{}"},
                {"type": "item", "item": "minecraft:stick{unclosed"},
                {"type": "checkmark", "item": "unused:default", "icon": "icon:is_not_a_task"},
            ],
            "rewards": [
                {"type": "item", "item": 'gtceu:iron_hammer{Parts:[{Label:" } and { "}]}'},
                {"type": "item", "item": "example:sallet[example:variant=2]"},
                {"type": "choice", "choices": [{"type": "item", "item": "minecraft:feather"}]},
                {"type": "command", "item": "not_relevant:unused_field"},
            ],
        }]}}
        read = {"items.txt": b"minecraft:stick\nminecraft:feather\ngtceu:iron_hammer\n"}.__getitem__
        result = check_registry(chapters, read)
        self.assertEqual(result["checked"], {"item": 2, "fluid": 0})
        self.assertEqual(result["item_base_ids_checked"], 1)
        self.assertEqual(result["skipped_non_simple"], {"item": 7, "fluid": 0})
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

    def test_unknown_snbt_base_id_in_nested_reward_fails(self):
        chapters = {"steam": {"quests": [{
            "id": "entry",
            "tasks": [],
            "rewards": [{"type": "choice", "choices": [
                {"type": "item", "item": 'mod:retired{Label:"old"}'},
            ]}],
        }]}}
        with self.assertRaisesRegex(
            ValueError, r"steam/entry rewards\[0\]\.choices\[0\]: base item ID mod:retired "
                        r"\(SNBT suffix not checked\) not found in items.txt",
        ):
            check_registry(chapters, {"items.txt": b"minecraft:stick\n"}.__getitem__)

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


class TestSlateProjectItemTags(unittest.TestCase):
    TAGS = "data/typeomega/tags/items"

    def fixture(self, members) -> tuple[dict, dict]:
        buffer = BytesIO()
        with ZipFile(buffer, "w") as jar:
            for name, content in members.items():
                jar.writestr(name, content)
        data = buffer.getvalue()
        digest = sha256(data).hexdigest()
        filename = "typeomega-fixture.jar"
        jar_path = Path("mods") / filename
        return {
            LOCK: json.dumps({"mods": [{
                "mod_id": "typeomega", "filename": filename, "sha256": digest,
                "path": "not-the-shipped-jar",
            }]}).encode(),
            jar_path: data,
        }, {"files": [{"file": jar_path.as_posix(), "hash": digest}]}

    def chapters(self, *items) -> dict:
        return {"steam": {"quests": [{"id": "entry", "tasks": [
            {"type": "item", "item": value} for value in items
        ]}]}}

    def test_pinned_tag_declaration_is_not_a_forge_registry_id(self):
        files, index = self.fixture({
            f"{self.TAGS}/ores/copper.json": b'{"values":[]}',
            f"{self.TAGS}/tin.json": b'{"values":["#forge:raw_materials/tin"]}',
        })
        chapters = self.chapters("#typeomega:ores/copper", "#typeomega:ores/copper",
                                 "#typeomega:tin", "#forge:ingots")
        tags = check_project_item_tags(chapters, files.__getitem__, index)
        self.assertEqual(tags["references_checked"], 3)
        self.assertEqual(tags["definitions_checked"], ["typeomega:ores/copper", "typeomega:tin"])
        self.assertEqual(tags["source"], "mods/typeomega-fixture.jar")
        result = check_registry(chapters, {}.__getitem__, tags["definitions_checked"])
        self.assertEqual(result["checked"], {"item": 0, "fluid": 0})
        self.assertEqual(result["skipped_non_simple"], {"item": 1, "fluid": 0})

    def test_absent_definition_fails_even_if_there_is_a_block_tag_of_same_name(self):
        files, index = self.fixture({"data/typeomega/tags/blocks/ore.json": b'{"values":[]}'})
        with self.assertRaisesRegex(ValueError, r"steam/entry tasks\[0\]: #typeomega:ore.*declaration"):
            check_project_item_tags(self.chapters("#typeomega:ore"), files.__getitem__, index)

    def test_tag_requires_a_declaration_object_with_values_array(self):
        files, index = self.fixture({f"{self.TAGS}/ore.json": b'{"values":"minecraft:stone"}'})
        with self.assertRaisesRegex(ValueError, "must declare a values array"):
            check_project_item_tags(self.chapters("#typeomega:ore"), files.__getitem__, index)

    def test_unpinned_jar_and_stale_index_fail(self):
        files, index = self.fixture({f"{self.TAGS}/ore.json": b'{"values":[]}'})
        chapters = self.chapters("#typeomega:ore")
        with self.assertRaisesRegex(ValueError, "index.toml: missing or stale hash"):
            check_project_item_tags(chapters, files.__getitem__, {"files": []})
        files[Path("mods/typeomega-fixture.jar")] = b"wrong JAR bytes"
        with self.assertRaisesRegex(ValueError, "SHA-256 differs from manifest/full.lock.json"):
            check_project_item_tags(chapters, files.__getitem__, index)

    def test_unrelated_tags_do_not_require_a_core_jar(self):
        result = check_project_item_tags(self.chapters("#forge:ingots"), {}.__getitem__, {})
        self.assertEqual(result, {"references_checked": 0, "definitions_checked": []})


if __name__ == "__main__":
    unittest.main()
