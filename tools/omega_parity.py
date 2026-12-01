#!/usr/bin/env python3
"""Static <-> Runtime parity orchestrator for Type Omega (`questgen check`, `reach.detect_duplication_loops`,
`qa_start_quests`, and banned gate recipe verification against a runtime or packed snapshot).

Usage:
    omega_parity.py [--snapshot DIR] [--out PATH] [--strict-loops]
"""

from __future__ import annotations

import argparse
import contextlib
import gzip
import io
import json
import re
import sys
import time
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
PACK = TOOLS_DIR.parents[0]
ROOT = PACK.parent
CORE = ROOT / "core"
DEFAULT_RUNTIME_SNAPSHOT = CORE / "build" / "reports" / "omegaqa" / "runtime_snapshot"
DEFAULT_PACK_SNAPSHOT = PACK / "manifest" / "registry" / "pack"

sys.path.insert(0, str(TOOLS_DIR))
import qa_start_quests  # noqa: E402
import questgen  # noqa: E402
import reach  # noqa: E402

REQUIRED_SNAPSHOT_FILES = ("recipes.jsonl.gz", "machines.jsonl", "worldgen.jsonl", "items.txt", "fluids.txt")

FALLBACK_BANNED_CORE = [
    "minecraft:ender_eye",
    "gtceu:chemical_bath/eye_of_ender",
    "modernspace:personal_space_portal",
    "gtceu:assembler/nexus_flux_matrix",
    "gtceu:shaped/basic_terminal",
    "industrial_platform:platform_builder",
    "gtceu:centrifuge/helium_separation",
    "gtceu:circuit_assembler/nano_processor_hv",
    "gtceu:circuit_assembler/nano_processor_hv_soldering_alloy",
    "gtceu:circuit_assembler/nano_processor_assembly_ev",
    "gtceu:circuit_assembler/nano_processor_assembly_ev_soldering_alloy",
    "gtceu:circuit_assembler/nano_computer_iv",
    "gtceu:circuit_assembler/nano_computer_iv_soldering_alloy",
    "gtceu:circuit_assembler/nano_mainframe_luv",
    "gtceu:circuit_assembler/nano_mainframe_luv_soldering_alloy",
    "gtceu:circuit_assembler/data_orb",
    "gtceu:circuit_assembler/data_orb_soldering_alloy",
]


def _resolve_snapshot(explicit: Path | None) -> Path:
    if explicit is not None:
        return explicit.resolve()
    if all((DEFAULT_RUNTIME_SNAPSHOT / f).exists() for f in REQUIRED_SNAPSHOT_FILES):
        return DEFAULT_RUNTIME_SNAPSHOT
    return DEFAULT_PACK_SNAPSHOT


def _extract_java_string_list(java_file: Path, field_name: str = "REMOVED") -> list[str]:
    if not java_file.exists():
        return []
    text = java_file.read_text(encoding="utf-8")
    m = re.search(rf"{field_name}\s*=\s*List\.of\((.*?)\);", text, re.S)
    if not m:
        return []
    return re.findall(r'"([^"]+)"', m.group(1))


def _banned_recipe_ids(snapshot_items: set[str]) -> list[str]:
    core_route = CORE / "src/main/java/com/typeomega/core/route"
    banned = _extract_java_string_list(core_route / "ProgressionGates.java")
    nano = _extract_java_string_list(core_route / "NanoCircuits.java")
    if nano:
        for entry in nano:
            banned.append(f"gtceu:circuit_assembler/{entry}")
            banned.append(f"gtceu:circuit_assembler/{entry}_soldering_alloy")
    if not banned:
        banned = list(FALLBACK_BANNED_CORE)

    has_ae2 = any(item.startswith("ae2:") for item in snapshot_items)
    if has_ae2:
        banned.extend(_extract_java_string_list(core_route / "AE2Gates.java"))
    return sorted(set(banned))


def _check_banned_recipes(snapshot_dir: Path) -> list[str]:
    items = set((snapshot_dir / "items.txt").read_text(encoding="utf-8").split())
    banned = set(_banned_recipe_ids(items))
    present: list[str] = []
    with gzip.open(snapshot_dir / "recipes.jsonl.gz", "rt", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            rid = json.loads(line).get("id")
            if rid in banned:
                present.append(rid)
    return sorted(set(present))


def _run_questgen_check(snapshot_dir: Path) -> tuple[bool, str]:
    prev_export = reach.EXPORT
    buf = io.StringIO()
    try:
        reach.EXPORT = snapshot_dir
        with contextlib.redirect_stdout(buf):
            rc = questgen.cmd_check()
        return rc == 0, buf.getvalue().strip()
    except SystemExit as exc:
        return exc.code == 0, buf.getvalue().strip()
    finally:
        reach.EXPORT = prev_export


def _run_core_runtime_reach(snapshot_dir: Path) -> tuple[bool, list[str]]:
    """Verify non-Agronomica generated chapters against a core-only dev runtime snapshot."""
    book = questgen.Book()
    book.index()
    book.build()
    quests_by_id: dict[str, dict] = {}
    chapter_of: dict[str, str] = {}
    all_ids: dict[str, str] = {}
    for path in sorted((questgen.OUT / "chapters").glob("*.snbt")):
        data = questgen.snbt.loads(path.read_text(encoding="utf-8"))
        for q in data["quests"]:
            quests_by_id[q["id"]] = q
            chapter_of[q["id"]] = path.stem
            all_ids[q["id"]] = f"{path.stem}: {q.get('title', q['id'])}"
    legacy = {c["file"] for c in book.chapters if c.get("legacy")}
    beta = {c["file"] for c in book.chapters if c.get("beta")}
    quests = {qid: q for qid, q in quests_by_id.items() if chapter_of[qid] not in ("periodic", "multiblocks")}
    for qid, q in quests.items():
        q["_allow_machine_reward"] = sorted(book.allowed_machine_rewards.get(qid, ()))

    errors: list[str] = []
    for qid, message in reach.check(quests, all_ids, export_dir=snapshot_dir):
        if not qid:
            continue
        chap = chapter_of[qid]
        if chap in ("start", "welcome") or qid in book.pending or chap in legacy or chap in beta:
            continue
        if chap == "agriculture" or (chap == "bees" and "gtceu:biomass" in message):
            continue
        errors.append(f"{all_ids[qid]}: {message}")
    return not errors, errors


def _run_start_quests() -> tuple[bool, str]:
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            qa_start_quests.audit([])
        return True, buf.getvalue().strip()
    except (AssertionError, SystemExit, Exception) as exc:
        return False, f"{buf.getvalue().strip()}\nERROR: {exc}".strip()


def run_parity(snapshot_dir: Path, out_path: Path, strict_loops: bool = False) -> dict:
    missing = [name for name in REQUIRED_SNAPSHOT_FILES if not (snapshot_dir / name).exists()]
    if missing:
        raise FileNotFoundError(f"Snapshot {snapshot_dir} missing files: {missing}")

    items = set((snapshot_dir / "items.txt").read_text(encoding="utf-8").split())
    has_agronomica = any(item.startswith("agronomica:") for item in items)
    if has_agronomica or not all((DEFAULT_PACK_SNAPSHOT / f).exists() for f in REQUIRED_SNAPSHOT_FILES):
        qg_target = snapshot_dir
        scope = "full_pack" if has_agronomica else "snapshot_only"
        qg_ok, qg_out = _run_questgen_check(qg_target)
        core_reach_ok, core_reach_errors = qg_ok, []
    else:
        qg_target = DEFAULT_PACK_SNAPSHOT
        scope = "core_without_agronomica"
        qg_ok, qg_out = _run_questgen_check(qg_target)
        core_reach_ok, core_reach_errors = _run_core_runtime_reach(snapshot_dir)

    sq_ok, sq_out = _run_start_quests()
    loops = reach.detect_duplication_loops(snapshot_dir)
    free_dup_loops = [lp for lp in loops if lp["kind"] == "positive_sum" and lp["net_eu"] == 0]
    banned_hits = _check_banned_recipes(snapshot_dir)

    loop_fail = bool(loops) if strict_loops else bool(free_dup_loops)
    passed = qg_ok and core_reach_ok and sq_ok and not banned_hits and not loop_fail

    result = {
        "schemaVersion": 1,
        "timestampMs": int(time.time() * 1000),
        "status": "PASSED" if passed else "FAILED",
        "exitCode": 0 if passed else 1,
        "snapshotDir": str(snapshot_dir),
        "snapshotScope": scope,
        "checks": {
            "questgenCheck": {"passed": qg_ok, "snapshot": str(qg_target), "output": qg_out.splitlines()[-10:]},
            "runtimeReachability": {"passed": core_reach_ok, "errors": core_reach_errors},
            "startQuests": {"passed": sq_ok, "output": sq_out.splitlines()[-5:]},
            "bannedRecipes": {"passed": not banned_hits, "violations": banned_hits},
            "duplicationLoops": {
                "passed": not loop_fail,
                "strict": strict_loops,
                "freeDuplicationCount": len(free_dup_loops),
                "totalDetected": len(loops),
            },
        },
        "duplicationLoops": loops,
        "bannedRecipeViolations": banned_hits,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    tmp.replace(out_path)
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--snapshot", type=Path, help="Snapshot directory (runtime_snapshot or manifest/registry/pack)")
    ap.add_argument("--out", type=Path, default=PACK / "manifest" / "registry" / "parity-result.json",
                    help="Output JSON report path")
    ap.add_argument("--strict-loops", action="store_true",
                    help="Fail on any positive-sum or zero-energy loop (not only zero-EU duplication)")
    args = ap.parse_args(argv)

    snapshot_dir = _resolve_snapshot(args.snapshot)
    result = run_parity(snapshot_dir, args.out, strict_loops=args.strict_loops)
    c = result["checks"]
    print(
        f"Omega-Parity [{result['status']}] scope={result['snapshotScope']} snapshot={snapshot_dir} "
        f"questgen={c['questgenCheck']['passed']} runtimeReach={c['runtimeReachability']['passed']} "
        f"startQuests={c['startQuests']['passed']} banned={len(result['bannedRecipeViolations'])} "
        f"loops={c['duplicationLoops']['totalDetected']} (free={c['duplicationLoops']['freeDuplicationCount']})"
    )
    print(f"wrote {args.out}")
    return result["exitCode"]


if __name__ == "__main__":
    raise SystemExit(main())
