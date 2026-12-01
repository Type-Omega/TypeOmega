#!/usr/bin/env python3
"""Boot the locked pack on a dedicated server, run `/typeomega audit recipes` and copy the report.

    recipe_audit.py [OUT]
"""

from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _server_harness as harness  # noqa: E402


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else (
        Path.home() / f"MineProjects/GTIA-arquivo/audits/recipe-audit-{time.strftime('%Y-%m-%d')}.txt")
    lock = harness.load_lock()
    harness.install_server(lock["forge"])
    work = harness.WORK
    harness.prepare_server_dir(
        lock,
        harness.client_only(),
        work=work,
        server_properties="online-mode=false\nlevel-seed=12345\nview-distance=4\n",
    )
    report = work / "typeomega-recipe-audit.txt"
    report.unlink(missing_ok=True)
    log = work / "audit.log"
    with open(log, "w") as handle:
        server = harness.start_server(lock, handle, work=work, jvm_args=["-Xmx4G"])
        if harness.wait_for_log(log, r"Done \([\d.]+s\)", harness.TIMEOUT, server=server, poll_interval=1.0):
            harness.send_command(server, "typeomega audit recipes")
            harness.wait_for_log(log, r"Type Omega recipe audit", harness.TIMEOUT, server=server, poll_interval=1.0)
        harness.stop_server(server, timeout=90)
    if not report.exists():
        print("no report; see", log)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(report, out)
    print(out)
    print("".join(line for line in report.read_text().splitlines(keepends=True) if line.startswith("#")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
