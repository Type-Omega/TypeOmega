"""Verify the actual client/server ZIPs against the full mod lock and Slate book.

Usage: python3 tools/qa_release_sides.py CLIENT.zip SERVER.zip
Reads ZIPs only; does not install, launch or publish the pack.
"""

import argparse
import hashlib
import json
import tomllib
from pathlib import Path
from zipfile import ZipFile

PACK = Path(__file__).resolve().parents[1]
QUEST_LANG = Path("config/openloader/resources/typeomega_quests/assets/typeomega_quests/lang")


def need(ok, message):
    if not ok:
        raise ValueError(message)


def excluded(side):
    opposite = {"client": "server", "server": "client"}[side]
    return {line.partition("#")[0].strip()
            for line in (PACK / "manifest" / f"{opposite}-only.txt").read_text().splitlines()}


def check(path, side, lock):
    wanted = {m["filename"]: m for m in lock["mods"] if m["mod_id"] not in excluded(side)}
    want_cf = {(m["project_id"], m["file_id"]) for m in wanted.values() if m["source"] == "curseforge"}
    prefix = "overrides/" if side == "client" else ""
    with ZipFile(path) as z:
        need(z.testzip() is None, f"{side}: invalid CRC")
        names = set(z.namelist())
        need(len(names) == len(z.namelist()), f"{side}: repeated ZIP path")
        need(not any("/ftbquests/" in f"/{n}" or "/phoenix_chronicles/" in f"/{n}" for n in names),
             f"{side}: legacy quest output")
        slate = {p.relative_to(PACK).as_posix(): p for p in (PACK / "config/slate").rglob("*") if p.is_file()}
        included_slate = {n[len(prefix):] for n in names if n.startswith(prefix + "config/slate/") and not n.endswith("/")}
        need(included_slate == set(slate) and "config/slate/quests/book.json" in slate, f"{side}: Slate paths")
        for name, source in slate.items():
            need(z.read(prefix + name) == source.read_bytes(), f"{side}: changed {name}")

        for locale in ("en_us", "pt_br", "zh_cn"):
            path = QUEST_LANG / f"{locale}.json"
            need(prefix + path.as_posix() in names, f"{side}: missing quest locale {locale}")
            need(z.read(prefix + path.as_posix()) == (PACK / path).read_bytes(),
                 f"{side}: changed quest locale {locale}")

        raw = {n.removeprefix(prefix + "mods/") for n in names if n.startswith(prefix + "mods/") and n.endswith(".jar")}
        for filename in raw:
            mod = wanted.get(filename)
            need(mod is not None, f"{side}: unexpected embedded JAR {filename}")
            need(hashlib.sha256(z.read(prefix + "mods/" + filename)).hexdigest() == mod["sha256"],
                 f"{side}: embedded JAR hash {filename}")
        if side == "client":
            manifest = json.loads(z.read("manifest.json"))
            need(manifest["minecraft"]["version"] == lock["minecraft"] and
                 any(x["id"] == "forge-" + lock["forge"] for x in manifest["minecraft"]["modLoaders"]),
                 "client: wrong Minecraft/Forge")
            actual = [(e["projectID"], e["fileID"]) for e in manifest["files"]]
            extras = set()
            for folder in ("resourcepacks", "shaderpacks"):
                for p in (PACK / folder).glob("*.pw.toml"):
                    meta = tomllib.loads(p.read_text()); cf = meta.get("update", {}).get("curseforge", {})
                    if cf and meta.get("side") != "server":
                        extras.add((cf["project-id"], cf["file-id"]))
            need(len(actual) == len(set(actual)) and set(actual) == want_cf | extras, "client: CurseForge IDs")
            need(raw == {f for f, v in wanted.items() if v["source"] != "curseforge"}, "client: local mod set")
        else:
            metafiles = [n for n in names if n.startswith("typeomega-installer/pack/mods/") and n.endswith(".pw.toml")]
            refs = [tomllib.loads(z.read(n).decode()) for n in metafiles]
            filenames = {m["filename"] for m in refs}
            need(len(filenames) == len(refs) and raw.isdisjoint(filenames) and raw | filenames == set(wanted),
                 "server: wrong mod set")
            for name in metafiles:
                need(z.read(name) == (PACK / "mods" / Path(name).name).read_bytes(), f"server: changed pin {name}")
            need(all(m.get("side") != "client" for m in refs), "server: client metadata")
    return len(wanted), len(slate)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("client", type=Path)
    ap.add_argument("server", type=Path)
    args = ap.parse_args()
    lock = json.loads((PACK / "manifest/full.lock.json").read_text())
    for side in ("client", "server"):
        count, slate = check(getattr(args, side), side, lock)
        print(f"{side}: {count} locked mods, {slate} Slate files; ZIP and pins checked")
