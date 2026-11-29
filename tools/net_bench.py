#!/usr/bin/env python3
"""Server -> client traffic with one player near N working machines (LDLib sync cost).

    TYPEOMEGA_BENCH_PRISM_DIR=... net_bench.py --machines 0 500 [--seconds 60]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _server_harness as harness  # noqa: E402
import client_bench as client  # noqa: E402

OUT = Path.home() / "MineProjects/GTIA-arquivo/perf/net.jsonl"
WORLDS_DIR = Path.home() / "MineProjects/GTIA-arquivo/perf/worlds"


def socket_bytes() -> tuple[int, int]:
    text = subprocess.run(["ss", "-tinH", "sport", "= :25565"], capture_output=True, text=True).stdout
    tx = sum(int(v) for v in re.findall(r"bytes_sent:(\d+)", text))
    rx = sum(int(v) for v in re.findall(r"bytes_received:(\d+)", text))
    return tx, rx


def one(lock: dict, machines: int, seconds: int, factory: str | None = None,
        replace: dict[str, Path] | None = None, tp: str = "64 156 64",
        view_distance: int = 10, xvfb: bool = False, server_jvm: list[str] | None = None) -> dict:
    harness.prepare_server_dir(
        lock,
        harness.client_only(),
        work=harness.WORK,
        replace=replace,
        server_properties=(
            f"online-mode=false\nlevel-seed=12345\nview-distance={view_distance}\n"
            "spawn-protection=0\nmax-tick-time=-1\n"
        ),
    )
    if (harness.WORK / "world").exists():
        shutil.rmtree(harness.WORK / "world")
    if factory:
        prof, seed_str = factory.split(":", 1)
        src_world = WORLDS_DIR / f"{prof}_{seed_str}"
        if not src_world.exists():
            raise SystemExit(f"saved factory world missing: {src_world} (run perf_bench.py --factory {factory} first)")
        shutil.copytree(src_world, harness.WORK / "world")

    log = harness.WORK / "net.log"
    result = {"machines": machines, "seconds": seconds, "time": time.strftime("%Y-%m-%d %H:%M")}
    if factory:
        result["factory"] = factory
        result["tp"] = tp
    with open(log, "w") as handle:
        server = harness.start_server(lock, handle, work=harness.WORK, java_run=harness.JAVA_RUN,
                                      jvm_args=server_jvm or ["-Xms4G", "-Xmx8G", "-XX:+UseG1GC"])
        try:
            if not harness.wait_for_log(log, r"Done \([\d.]+s\)", max(harness.TIMEOUT, 600), server=server):
                return {**result, "error": "server did not start"}
            if machines and not factory:
                harness.send_command(server, f"typeomegalib bench grid gtceu:lv_electric_furnace {machines} minecraft:sand")
            client.close_all()
            client.set_cfg(8192 if factory else 4096, "-XX:+UseG1GC -Dtypeomegalib.frameBench=false")
            cmd = ["prismlauncher", "-d", client.PRISM_DIR, "--launch", client.INSTANCE.name,
                   "--server", "localhost:25565"]
            env = dict(os.environ)
            if xvfb:
                env.pop("WAYLAND_DISPLAY", None)
                env["QT_QPA_PLATFORM"] = "xcb"
                cmd = ["xvfb-run", "-a", "-s", "-screen 0 1280x720x24"] + cmd
            subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            if not harness.wait_for_log(log, r"joined the game", 600, server=server):
                return {**result, "error": "client did not join"}
            player = re.search(r"(\w+) joined the game", log.read_text(errors="replace")).group(1)
            target_tp = tp if factory else "20 206 20"
            harness.send_command(server, f"tp {player} {target_tp}")
            time.sleep(30)
            tx0, rx0 = socket_bytes()
            time.sleep(seconds)
            tx1, rx1 = socket_bytes()
            tx = tx1 - tx0
            rx = rx1 - rx0
            result.update(kb_per_s=round(tx / 1024 / seconds, 1), kb_total=round(tx / 1024),
                          kb_rx_per_s=round(rx / 1024 / seconds, 1))
        finally:
            client.close_all()
            harness.stop_server(server, timeout=90)
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--machines", type=int, nargs="+", default=[0, 500])
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--factory", help="saved factory profile:seed, e.g. reference:4242")
    ap.add_argument("--tp", default="64 156 64", help="player coordinates for --factory (x y z [yaw pitch])")
    ap.add_argument("--view-distance", type=int, default=10)
    ap.add_argument("--replace", action="append", default=[])
    ap.add_argument("--xvfb", action="store_true", help="launch Prism client under Xvfb")
    ap.add_argument("--jvm", default="-Xms4G -Xmx8G -XX:+UseG1GC")
    args = ap.parse_args()
    if not client.PRISM_DIR:
        raise SystemExit("set TYPEOMEGA_BENCH_PRISM_DIR (a separate Prism) so the author's Prism is never touched")
    lock = harness.load_lock()
    harness.install_server(lock["forge"])
    replace_map = {k: Path(v) for k, v in (r.split("=", 1) for r in args.replace)}
    backup = client.CFG.with_suffix(".cfg.bench-backup")
    shutil.copy2(client.CFG, backup)
    try:
        targets = [0] if args.factory else args.machines
        for n in targets:
            r = one(lock, n, args.seconds, factory=args.factory, replace=replace_map,
                    tp=args.tp, view_distance=args.view_distance, xvfb=args.xvfb,
                    server_jvm=args.jvm.split())
            print(json.dumps(r), flush=True)
            OUT.parent.mkdir(parents=True, exist_ok=True)
            with open(OUT, "a") as f:
                f.write(json.dumps(r) + "\n")
    finally:
        shutil.copy2(backup, client.CFG)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
