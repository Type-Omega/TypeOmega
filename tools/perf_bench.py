#!/usr/bin/env python3
"""Measure a dedicated server boot and steady-state tick workload of the locked pack.

    perf_bench.py LABEL [--runs N] [--extra DIR] [--jvm "-Xmx4G ..."]
                        [--tick ns:machine:count[:ns:item] | --factory profile:seed]
                        [--warmup 60] [--ticks 1200] [--jfr-tick OUT.jfr] [--jfr-boot OUT.jfr]
                        [--replace mod=jar] [--remove mod] [--off feature]

`--factory` needs the Omega QA jar (dev only, never in the pack): pass it in an `--extra` folder.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _server_harness as harness  # noqa: E402

OUT = Path.home() / "MineProjects/GTIA-arquivo/perf"
WORLDS_DIR = OUT / "worlds"
JCMD = Path(harness.JAVA_RUN).with_name("jcmd")
if not JCMD.exists():
    which_jcmd = shutil.which("jcmd")
    if which_jcmd:
        JCMD = Path(which_jcmd)
client_only = harness.client_only
send = harness.send_command


def rss_mb(pid: int) -> float:
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024
    return 0.0


def heap_stats_mb(pid: int, histogram: Path | None) -> tuple[float, float]:
    """Return (live_histogram_mb, gen_or_zheap_mb). Live histogram sums all surviving objects
    in `GC.class_histogram` (comparable between G1 and ZGC); gen_or_zheap_mb parses ZHeap for ZGC
    and total heap used for G1 instead of matching only ZGC's young generation."""
    hist = subprocess.run([str(JCMD), str(pid), "GC.class_histogram"], capture_output=True, text=True,
                          timeout=300).stdout
    if histogram:
        histogram.write_text("\n".join(hist.splitlines()[:80]))
    live_mb = 0.0
    m_total = re.search(r"^\s*Total\s+\d+\s+(\d+)\s*$", hist, re.MULTILINE)
    if m_total:
        live_mb = int(m_total.group(1)) / (1024 * 1024)

    info = subprocess.run([str(JCMD), str(pid), "GC.heap_info"], capture_output=True, text=True, timeout=60).stdout
    zheap = re.search(r"ZHeap\s+used\s+(\d+)([KMG])", info)
    if zheap:
        val, unit = int(zheap.group(1)), zheap.group(2)
        scale = {"K": 1 / 1024, "M": 1.0, "G": 1024.0}[unit]
        return live_mb, val * scale
    g1 = re.search(r"garbage-first heap.*?used\s+(\d+)([KMG])", info)
    if g1:
        val, unit = int(g1.group(1)), g1.group(2)
        scale = {"K": 1 / 1024, "M": 1.0, "G": 1024.0}[unit]
        return live_mb, val * scale
    used = re.search(r"used\s+(\d+)K", info)
    return live_mb, (int(used.group(1)) / 1024 if used else 0.0)


def parse_mspt_line(text: str, since_pos: int = 0) -> dict | None:
    pattern = re.compile(
        r"BENCH mspt=([\d.]+)(?: median=([\d.]+))?(?: p95=([\d.]+) p99=([\d.]+))?"
        r" worst=([\d.]+)(?: heap_delta_mb=([-\d.]+))?(?: ticks=(\d+))?"
    )
    matches = list(pattern.finditer(text, since_pos))
    if not matches:
        return None
    found = matches[-1]
    out = {"mspt": float(found.group(1)), "worst_ms": float(found.group(5))}
    if found.group(2) is not None:
        out["median_mspt"] = float(found.group(2))
    if found.group(3) is not None:
        out["p95_ms"] = float(found.group(3))
        out["p99_ms"] = float(found.group(4))
    if found.group(6) is not None:
        out["heap_delta_mb"] = float(found.group(6))
    return out


def tick_measure(server: subprocess.Popen, log: Path, spec: str, ticks: int = 1200) -> dict:
    """spec = 'ns:machine:count[:ns:input_item]'. With an input item the machines are kept running."""
    parts = spec.split(":")
    machine, count, item = ":".join(parts[:2]), parts[2], ":".join(parts[3:])
    send(server, f"typeomegalib bench grid {machine} {count} {item}".strip())
    time.sleep(20)
    pos = log.stat().st_size
    send(server, f"typeomegalib bench mspt {ticks}")
    deadline = time.time() + 300
    while time.time() < deadline:
        parsed = parse_mspt_line(log.read_text(errors="replace"), pos)
        if parsed:
            parsed["tick_bench"] = spec
            return parsed
        time.sleep(2)
    return {"tick_bench": spec, "mspt": None}


def ensure_factory_world(lock: dict, skip: set[str], extra: Path | None, profile: str, seed: int,
                         replace: dict[str, Path] | None, off: list[str] | None, rebuild: bool = False) -> Path:
    world_dir = WORLDS_DIR / f"{profile}_{seed}"
    if world_dir.exists() and not rebuild:
        return world_dir
    if world_dir.exists():
        shutil.rmtree(world_dir)
    work = harness.WORK
    harness.prepare_server_dir(
        lock, skip, work=work, cache=harness.CACHE, pack=harness.PACK,
        extra=extra, replace=replace, off=off,
    )
    if (work / "world").exists():
        shutil.rmtree(work / "world")
    log = work / "factory-build.log"
    build_jvm = ["-Xms2G", "-Xmx8G", "-XX:+UseG1GC"]
    with open(log, "w") as out:
        server = harness.start_server(lock, out, work=work, java_run=harness.JAVA_RUN, jvm_args=build_jvm)
        started = time.time()
        built = False
        while time.time() - started < 600:
            if server.poll() is not None:
                raise RuntimeError(f"factory builder server exited early; see {log}")
            text = log.read_text(errors="replace")
            if re.search(r"Done \([\d.]+s\)", text) and "BENCH factory " not in text and not built:
                send(server, f"omegaqa bench factory {profile} {seed}")
                built = True
            if "BENCH factory " in text:
                ae2_wait = time.time() + 45
                while time.time() < ae2_wait:
                    cur = log.read_text(errors="replace")
                    if "ae2_types=0" in text or "BENCH ae2 populated_types=" in cur:
                        break
                    time.sleep(1)
                time.sleep(6)
                break
            time.sleep(1)
        harness.stop_server(server, timeout=180)
    if not (work / "world").exists():
        raise RuntimeError(f"factory world was not created; see {log}")
    world_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(work / "world", world_dir)
    return world_dir


def factory_measure(server: subprocess.Popen, log: Path, spec: str, warmup_s: int, ticks: int,
                    jfr_tick: Path | None) -> tuple[dict, bool]:
    """Validate >= 95% working machines, warm up, optionally record tick-only JFR, and run mspt."""
    time.sleep(15)
    pos = log.stat().st_size
    send(server, "omegaqa bench validate")
    val_pat = re.compile(r"BENCH validate profile=(\S+) seed=(-?\d+) total=(\d+) working=(\d+) pct=([\d.]+) units=(\d+)")
    val_match = None
    deadline = time.time() + 120
    while time.time() < deadline:
        matches = list(val_pat.finditer(log.read_text(errors="replace"), pos))
        if matches:
            val_match = matches[-1]
            break
        time.sleep(1)
    if val_match is None:
        return {"factory": spec, "working_pct": 0.0, "mspt": None}, False

    working_pct = float(val_match.group(5))
    info = {
        "factory": spec,
        "working_total": int(val_match.group(3)),
        "working_count": int(val_match.group(4)),
        "working_pct": working_pct,
        "factory_units": int(val_match.group(6)),
    }
    if working_pct < 95.0:
        return info, False

    if warmup_s > 0:
        time.sleep(warmup_s)

    if jfr_tick is not None:
        jfr_tick.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [str(JCMD), str(server.pid), "JFR.start", "name=gtia_tick", "settings=profile",
             f"filename={jfr_tick}", f"duration={max(60, int(ticks / 20) + 15)}s"],
            capture_output=True, text=True, timeout=30,
        )

    pos = log.stat().st_size
    send(server, f"typeomegalib bench mspt {ticks}")
    deadline = time.time() + max(300, ticks)
    parsed = None
    while time.time() < deadline:
        parsed = parse_mspt_line(log.read_text(errors="replace"), pos)
        if parsed:
            break
        time.sleep(2)

    if jfr_tick is not None:
        subprocess.run([str(JCMD), str(server.pid), "JFR.dump", "name=gtia_tick", f"filename={jfr_tick}"],
                       capture_output=True, text=True, timeout=60)
        subprocess.run([str(JCMD), str(server.pid), "JFR.stop", "name=gtia_tick"],
                       capture_output=True, text=True, timeout=30)

    if parsed:
        info.update(parsed)
    else:
        info["mspt"] = None
    return info, True


def one_run(lock: dict, skip: set[str], extra: Path | None, jvm: list[str], histogram: Path | None = None,
            tick_bench: str | None = None, factory_spec: str | None = None, world_template: Path | None = None,
            warmup_s: int = 60, ticks: int = 1200, jfr_tick: Path | None = None, jfr_boot: Path | None = None,
            replace: dict[str, Path] | None = None, off: list[str] | None = None) -> dict:
    work = harness.WORK
    harness.prepare_server_dir(
        lock, skip, work=work, cache=harness.CACHE, pack=harness.PACK,
        extra=extra, replace=replace, off=off,
    )
    if (work / "world").exists():
        shutil.rmtree(work / "world")
    if world_template is not None:
        shutil.copytree(world_template, work / "world")

    launch_jvm = list(jvm)
    if jfr_boot is not None:
        jfr_boot.parent.mkdir(parents=True, exist_ok=True)
        launch_jvm.append(f"-XX:StartFlightRecording=filename={jfr_boot},settings=profile,dumponexit=true")

    log = work / "bench.log"
    with open(log, "w") as out:
        server = harness.start_server(lock, out, work=work, java_run=harness.JAVA_RUN, jvm_args=launch_jvm)
        started = time.time()
        result = {"outcome": "timeout"}
        boot_deadline = max(harness.TIMEOUT, 600 if factory_spec else harness.TIMEOUT)
        while time.time() - started < boot_deadline:
            if server.poll() is not None:
                result["outcome"] = "exited early"
                break
            text = log.read_text(errors="replace")
            done = re.search(r"Done \(([\d.]+)s\)", text)
            if done:
                done_s = float(done.group(1))
                result_tick = None
                valid = True
                if factory_spec:
                    result_tick, valid = factory_measure(server, log, factory_spec, warmup_s, ticks, jfr_tick)
                elif tick_bench:
                    result_tick = tick_measure(server, log, tick_bench, ticks)
                live_mb, heap_gen_mb = heap_stats_mb(server.pid, histogram)
                result = {
                    "outcome": "done" if valid else "invalid_working_pct",
                    "wall_s": round(time.time() - started, 1),
                    "done_s": done_s,
                    "rss_mb": round(rss_mb(server.pid)),
                    "live_heap_mb": round(live_mb, 1),
                    "heap_after_gc_mb": round(heap_gen_mb, 1),
                    "mods": len(list((work / "mods").glob("*.jar"))),
                }
                if result_tick:
                    result.update(result_tick)
                break
            time.sleep(1)
        harness.stop_server(server, timeout=120)
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--extra", type=Path)
    ap.add_argument("--jvm", default="-Xms1G -Xmx4G")
    ap.add_argument("--replace", action="append", default=[], help="mod_id=path/to.jar instead of the locked jar")
    ap.add_argument("--remove", action="append", default=[], help="locked mod_id to leave out")
    ap.add_argument("--off", action="append", default=[], help="Ascension Optimizer feature to turn off")
    ap.add_argument("--tick", help="machine_id:count, e.g. gtceu:lv_electric_furnace:2000 (needs TypeOmega Lib)")
    ap.add_argument("--factory", help="profile:seed, e.g. reference:4242 (saved & copied each run)")
    ap.add_argument("--rebuild-world", action="store_true", help="rebuild the saved factory world before benchmarking")
    ap.add_argument("--warmup", type=int, default=60, help="seconds to wait after validation before mspt window")
    ap.add_argument("--ticks", type=int, default=1200, help="ticks in measurement window")
    ap.add_argument("--jfr-tick", type=Path, help="capture JFR during the tick window of run 1 (after validation)")
    ap.add_argument("--jfr-boot", type=Path, help="capture boot JFR on run 1 via StartFlightRecording")
    args = ap.parse_args()
    lock = harness.load_lock()
    harness.install_server(lock["forge"])
    OUT.mkdir(parents=True, exist_ok=True)
    replace_map = {k: Path(v) for k, v in (r.split("=", 1) for r in args.replace)}
    skip = client_only() | set(args.remove)

    world_template = None
    if args.factory:
        prof, seed_str = args.factory.split(":", 1)
        world_template = ensure_factory_world(lock, skip, args.extra, prof, int(seed_str),
                                              replace_map, args.off, rebuild=args.rebuild_world)

    results = []
    for i in range(args.runs):
        r = one_run(
            lock, skip, args.extra, args.jvm.split(),
            histogram=OUT / f"{args.label}-histogram.txt",
            tick_bench=args.tick,
            factory_spec=args.factory,
            world_template=world_template,
            warmup_s=args.warmup,
            ticks=args.ticks,
            jfr_tick=args.jfr_tick if i == 0 else None,
            jfr_boot=args.jfr_boot if i == 0 else None,
            replace=replace_map,
            off=args.off,
        )
        r.update(label=args.label, run=i + 1, jvm=args.jvm, time=time.strftime("%Y-%m-%d %H:%M"))
        print(json.dumps(r))
        with open(OUT / f"{args.label}.jsonl", "a") as f:
            f.write(json.dumps(r) + "\n")
        results.append(r)

    ok = [r for r in results if r["outcome"] == "done"]
    if not ok:
        print("no valid run finished; see", harness.WORK / "bench.log")
        return 1
    for key in ("wall_s", "done_s", "working_pct", "rss_mb", "live_heap_mb", "heap_after_gc_mb",
                "heap_delta_mb", "mspt", "median_mspt", "p95_ms", "p99_ms", "worst_ms"):
        values = [r[key] for r in ok if r.get(key) is not None]
        if values:
            print(f"{key}: median={statistics.median(values):.3f} min={min(values):.3f} max={max(values):.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
