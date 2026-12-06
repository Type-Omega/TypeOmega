#!/usr/bin/env python3
"""Plan for the staged playthrough: what must really work in game for the book's early chapters.

    staged_plan.py [--chapters type0_0_first_fire,type0_1_steam_steel,type0_2_electricity] [--out plan.jsonl]

The reachability check (reach.py) proves on paper that each task item can be made from what came before. This walks
the same model and writes, for every item a quest of those chapters asks for, the route reach.py found: each
crafting recipe, each machine recipe with the machine that runs it, and each multiblock controller on the way. The
Omega-QA command `/omegaqa staged run` then does every step on a dedicated server of the full pack: it crafts with
the real recipe, places the machine, feeds the real inputs and power, waits for the output, and builds and forms
each multiblock. A step that fails there is something the paper check cannot see (a recipe that does not match its
own ingredients, a machine that never starts, a structure that does not form).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reach  # noqa: E402
import snbt  # noqa: E402
import questgen  # noqa: E402

DEFAULT_CHAPTERS = ["type0_0_first_fire", "type0_1_steam_steel", "type0_2_electricity"]
MACHINE_RULES = ("steam machine", "electric machine", "primitive machine")


def load_quests():
    book = questgen.Book()
    book.index()
    quests, chapter_of = {}, {}
    for path in sorted((questgen.OUT / "chapters").glob("*.snbt")):
        if path.stem == "periodic":
            continue
        for q in snbt.loads(path.read_text(encoding="utf-8"))["quests"]:
            quests[q["id"]] = q
            chapter_of[q["id"]] = path.stem
    return quests, chapter_of


def route(state: reach.State, name: str, steps: dict, seen: set, depth: int = 0) -> None:
    """Adds to `steps` every recipe, machine and multiblock on the way state first reached `name`."""
    m = state.m
    token = m.tok.get(name)
    if token is None or name in seen or depth > 40:
        return
    seen.add(name)
    r = state.why.get(token)
    if r is None:
        return
    slots, _outputs, label = m.rules[r]
    used = []
    for slot in slots:
        options = [t for t in slot if state.have[t]]
        if options:
            used.append(min(options, key=lambda t: list(state.why).index(t) if t in state.why else -1))
    names = [m.names[t] for t in used]
    if label in MACHINE_RULES:
        machine = next((n[2:] for n in names if n.startswith(("q:", "i:"))), None)
        if machine:
            steps.setdefault(("machine_for", name), machine)
    elif label not in ("boiler", "generator", "transformer", "fill bucket", "empty bucket") and \
            not label.startswith("dimension "):
        machine_token = next((n for n in names if n.startswith("c:")), None)
        steps.setdefault(("recipe", label), {"recipe": label, "for": name, "machine_token": machine_token})
    for n in names:
        route(state, n, steps, seen, depth + 1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chapters", default=",".join(DEFAULT_CHAPTERS))
    ap.add_argument("--out", default=str(Path.home() / "MineProjects/GTIA-arquivo/staged/plan.jsonl"))
    args = ap.parse_args()
    chapters = args.chapters.split(",")
    quests, chapter_of = load_quests()
    names = {qid: f"{chapter_of[qid]}: {q.get('title')}" for qid, q in quests.items()}
    model_machines = {m["item"]: m for m in map(json.loads, (reach.EXPORT / "machines.jsonl").open())} \
        if hasattr(reach, "EXPORT") else {}

    wanted = [qid for qid in quests if chapter_of[qid] in chapters]
    # The state right after the last chosen chapter: every route below exists by then.
    last = [qid for qid in quests if chapter_of[qid] == chapters[-1]]
    later = [qid for qid in quests if qid not in wanted and any(d in last for d in quests[qid].get("dependencies", []))]
    stop = later[0] if later else None
    if stop is None and last:
        # EN: nothing comes after the book's last chapter: stop at its quest with the longest prerequisite chain.
        def chain(qid, memo={}):
            if qid not in memo:
                memo[qid] = 0
                memo[qid] = 1 + max((chain(d) for d in quests[qid].get("dependencies", []) if d in quests), default=0)
            return memo[qid]
        stop = max(last, key=chain)
    state = None
    if stop:
        for _qid, s in reach.check(quests, names, stop_at=stop):
            if isinstance(s, reach.State):
                state = s
    if state is None:
        print("could not build the state after the chapters", file=sys.stderr)
        return 1

    steps: dict = {}
    multiblocks: dict[str, str] = {}
    unreachable = []
    for qid in wanted:
        tasks, _rewards = reach.quest_content(quests[qid])
        for token in tasks:
            if not token.startswith("i:"):
                continue
            if not state.has(token):
                unreachable.append((names[qid], token))
                continue
            route(state, token, steps, set())
    out = []
    machine_for = {k[1]: v for k, v in steps.items() if k[0] == "machine_for"}
    for key, step in steps.items():
        if key[0] != "recipe":
            continue
        machine = machine_for.get(step["machine_token"]) if step["machine_token"] else None
        out.append({"kind": "gt" if machine else "craft", "recipe": step["recipe"], "machine": machine,
                    "for": step["for"]})
    for machine in sorted(set(machine_for.values())):
        info = model_machines.get(machine)
        if info and info.get("multiblock"):
            multiblocks[machine] = machine
    for machine in sorted(multiblocks):
        out.append({"kind": "multiblock", "machine": machine})
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(s) + "\n" for s in out), encoding="utf-8")
    kinds = {k: sum(1 for s in out if s["kind"] == k) for k in ("craft", "gt", "multiblock")}
    print(f"{len(out)} steps {kinds} -> {path}")
    for name, token in unreachable:
        print(f"out of reach on paper: {name}: {token}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
