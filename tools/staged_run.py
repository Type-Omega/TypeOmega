#!/usr/bin/env python3
"""Staged playthrough on a dedicated server of the locked pack (plan from staged_plan.py).

    staged_run.py [--plan plan.jsonl] [--omegaqa omega-qa.jar] [--out result.jsonl]

Boots the pack with the Omega-QA jar added, runs `/omegaqa staged run`, waits for it to finish and prints every step
that failed. Each step really happens in the world: a hand or furnace recipe is filled with its own ingredients, a
machine is placed, fed its recipe's inputs and power and must give the output, a multiblock is built from its own
preview and must form.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _server_harness as harness  # noqa: E402

STAGED = Path.home() / "MineProjects/GTIA-arquivo/staged"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default=str(STAGED / "plan.jsonl"))
    ap.add_argument("--omegaqa", default=str(Path.home() / "MineProjects/Omega-QA/build/libs/omega-qa-0.1.0.jar"))
    ap.add_argument("--out", default=str(STAGED / "result.jsonl"))
    ap.add_argument("--timeout", type=int, default=3 * 3600)
    args = ap.parse_args()
    plan, out = Path(args.plan).resolve(), Path(args.out).resolve()
    out.unlink(missing_ok=True)

    lock = harness.load_lock()
    harness.install_server(lock["forge"])
    work = harness.WORK
    extra = Path(tempfile.mkdtemp(prefix="staged-extra-"))
    shutil.copy2(args.omegaqa, extra)
    harness.prepare_server_dir(lock, harness.client_only(), work=work, extra=extra,
                               server_properties="online-mode=false\nlevel-seed=4242\nview-distance=4\n")
    log = work / "staged.log"
    with open(log, "w") as handle:
        server = harness.start_server(lock, handle, work=work, jvm_args=["-Xmx6G"])
        if harness.wait_for_log(log, r"Done \([\d.]+s\)", harness.TIMEOUT, server=server, poll_interval=1.0):
            harness.send_command(server, f'omegaqa staged run "{plan}" "{out}"')
            harness.wait_for_log(log, r"\[omegaqa staged\] done", args.timeout, server=server, poll_interval=5.0)
        harness.stop_server(server, timeout=120)
    shutil.rmtree(extra, ignore_errors=True)
    if not out.exists():
        print("no result; see", log)
        return 1
    steps = [json.loads(line) for line in out.read_text().splitlines() if line.strip()]
    counts = {k: sum(1 for s in steps if s["result"] == k) for k in ("pass", "fail", "skip")}
    print(f"{len(steps)} steps: {counts}")
    for s in steps:
        if s["result"] != "pass":
            what = s.get("recipe") or s.get("machine")
            print(f"{s['result']}: {s['kind']} {what} (for {s['for']}): {s['detail']}")
    return 0 if counts["fail"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
