#!/usr/bin/env python3
"""Boot a dedicated Forge server with exactly the locked mods and report whether it loads.

    server_smoke.py            install the server once, copy the locked mods and config, start, wait for "Done", stop
    TYPEOMEGA_PROFILE=first-slice server_smoke.py   the same with the small subset (default profile: full)
    server_smoke.py --export-recipes   also have TypeOmega Core write every loaded recipe, item and fluid of the full pack
                                       to manifest/registry/pack/ (used by questgen's reachability check)
"""

from __future__ import annotations

import gzip
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _server_harness as harness  # noqa: E402

PACK = harness.PACK
PROFILE = harness.PROFILE
LOCK = harness.LOCK
CACHE = harness.CACHE
WORK = harness.WORK
JAVA_INSTALL = harness.JAVA_INSTALL
JAVA_RUN = harness.JAVA_RUN
TIMEOUT = harness.TIMEOUT
EXPORT = WORK / "export"
EXPORT_TARGET = PACK / "manifest" / "registry" / "pack"
EXPORT_FILES = ("recipes.jsonl", "machines.jsonl", "worldgen.jsonl", "items.txt", "fluids.txt")

install_server = harness.install_server


def run_server(lock: dict, skip: set[str], export: bool = False) -> tuple[str, float, str]:
    """One boot with the locked mods minus `skip` (client-only mods). Returns (outcome, seconds, log text)."""
    harness.prepare_server_dir(
        lock,
        skip,
        work=WORK,
        cache=CACHE,
        pack=PACK,
        profile=PROFILE,
        copy_prism_config=True,
        clean_dirs=("mods", "config", "world", "logs", "crash-reports", "kubejs", "export"),
    )
    log = WORK / "smoke.log"
    jvm = [f"-Dtypeomega.exportRecipes={EXPORT}"] if export else []
    with open(log, "w") as out:
        server = harness.start_server(lock, out, work=WORK, java_run=JAVA_RUN, jvm_args=jvm, use_user_jvm_args=True)
        started = time.time()
        outcome = "timeout"
        while time.time() - started < TIMEOUT:
            if server.poll() is not None:
                outcome = "exited early"
                break
            text = log.read_text(errors="replace")
            if re.search(r"Done \(", text) and (not export or "Recipe export wrote" in text
                                                  or "Recipe export to" in text):
                outcome = "done"
                break
            time.sleep(2)
        harness.stop_server(server, timeout=60)
    return outcome, time.time() - started, log.read_text(errors="replace")


def main() -> int:
    export = "--export-recipes" in sys.argv[1:]
    lock = harness.load_lock(LOCK)
    install_server(lock["forge"], WORK, JAVA_INSTALL)
    known = {entry["mod_id"] for entry in lock["mods"]}
    skipped: list[str] = []
    for _ in range(8):
        outcome, seconds, text = run_server(lock, set(skipped), export)
        failed = [m for m in re.findall(r"Failed to create mod instance\. ModID: (\w+)", text)
                  if m in known and m not in skipped]
        if outcome == "done" or not failed:
            break
        skipped.extend(failed)
    errors = [line for line in text.splitlines() if "/ERROR]" in line or "/FATAL]" in line]
    print(f"server: {outcome} in {seconds:.0f}s; mods: {len(lock['mods']) - len(skipped)} of {len(lock['mods'])}; "
          f"log: {WORK / 'smoke.log'}")
    if skipped:
        print("left out because they are client-only (cannot be constructed on a dedicated server):", ", ".join(skipped))
    if export:
        missing = [name for name in EXPORT_FILES if not (EXPORT / name).exists()]
        if outcome != "done" or missing:
            print("recipe export FAILED; missing:", ", ".join(missing) or "(server did not finish)")
            return 1
        # An ingredient that resolved to no item comes out as minecraft:barrier: a mod read Ingredient#getItems()
        # before tags were bound and poisoned the cache (GTNA 0.6.7-0.6.8). Refuse such an export.
        empty = sum(1 for line in open(EXPORT / "recipes.jsonl", encoding="utf-8") if '"minecraft:barrier"' in line)
        if empty:
            print(f"recipe export FAILED: {empty} recipes have empty (barrier) inputs; the export was not copied")
            return 1
        EXPORT_TARGET.mkdir(parents=True, exist_ok=True)
        for name in EXPORT_FILES:
            if name == "recipes.jsonl":
                with open(EXPORT / name, "rb") as raw, gzip.GzipFile(EXPORT_TARGET / (name + ".gz"), "wb", mtime=0) as out:
                    shutil.copyfileobj(raw, out)
            else:
                shutil.copy2(EXPORT / name, EXPORT_TARGET / name)
        recipes = sum(1 for _ in open(EXPORT / "recipes.jsonl", encoding="utf-8"))
        print(f"exported {recipes} recipes to {EXPORT_TARGET.relative_to(PACK)}")
    print(f"{len(errors)} ERROR/FATAL line(s)")
    for line in errors[:25]:
        print("  ", line[:200])
    return 0 if outcome == "done" and not any("/FATAL]" in line for line in errors) else 1


if __name__ == "__main__":
    sys.exit(main())
