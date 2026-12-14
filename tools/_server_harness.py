"""Shared dedicated-server bootstrap, mod/config staging, and lifecycle helpers for modpack tools."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import IO

PACK = Path(__file__).resolve().parents[1]
PROFILE = os.environ.get("TYPEOMEGA_PROFILE", "full")
LOCK = PACK / "manifest" / f"{PROFILE}.lock.json"
CACHE = Path(os.environ.get("TYPEOMEGA_MOD_CACHE", Path.home() / "MineProjects/GTIA-arquivo/mod-cache"))
WORK = Path(os.environ.get("TYPEOMEGA_SMOKE_DIR", Path.home() / "MineProjects/GTIA-arquivo/server-smoke"))
JAVA_INSTALL = os.environ.get("JAVA_INSTALL", "/usr/lib/jvm/java-21-openjdk/bin/java")
JAVA_RUN = os.environ.get("JAVA_RUN", str(Path.home() / ".local/share/PrismLauncher/java/java-runtime-gamma/bin/java"))
TIMEOUT = int(os.environ.get("TYPEOMEGA_SMOKE_TIMEOUT", "420"))


def load_lock(lock_path: Path | None = None) -> dict:
    return json.loads((lock_path or LOCK).read_text(encoding="utf-8"))


def client_only(pack: Path = PACK) -> set[str]:
    path = pack / "manifest" / "client-only.txt"
    if not path.exists():
        return set()
    return {line.split("#")[0].strip() for line in path.read_text(encoding="utf-8").splitlines() if line.split("#")[0].strip()}


def install_server(forge: str, work: Path = WORK, java_install: str = JAVA_INSTALL) -> None:
    work.mkdir(parents=True, exist_ok=True)
    args = work / "libraries/net/minecraftforge/forge" / f"1.20.1-{forge}" / "unix_args.txt"
    if args.exists():
        return
    installer = work / "forge-installer.jar"
    if not installer.exists():
        url = f"https://maven.minecraftforge.net/net/minecraftforge/forge/1.20.1-{forge}/forge-1.20.1-{forge}-installer.jar"
        request = urllib.request.Request(url, headers={"User-Agent": "typeomega-pack-tool"})
        with urllib.request.urlopen(request, timeout=120) as response, open(installer, "wb") as out:
            shutil.copyfileobj(response, out)
    result = subprocess.run([java_install, "-jar", str(installer), "--installServer"], cwd=work,
                            capture_output=True, text=True, timeout=600)
    if not args.exists():
        raise SystemExit("Forge server install failed:\n" + result.stdout[-1500:])


def prepare_server_dir(
    lock: dict,
    skip: set[str],
    *,
    work: Path = WORK,
    cache: Path = CACHE,
    pack: Path = PACK,
    profile: str = PROFILE,
    copy_prism_config: bool = False,
    extra: Path | None = None,
    replace: dict[str, Path] | None = None,
    off: list[str] | None = None,
    clean_dirs: tuple[str, ...] = ("mods", "world", "logs", "crash-reports"),
    server_properties: str = "online-mode=false\nlevel-seed=12345\nmax-tick-time=-1\nview-distance=4\nspawn-protection=0\n",
) -> None:
    for folder in clean_dirs:
        shutil.rmtree(work / folder, ignore_errors=True)
    (work / "mods").mkdir(parents=True, exist_ok=True)
    replace = replace or {}
    for entry in lock["mods"]:
        if entry["mod_id"] in skip:
            continue
        if entry["mod_id"] in replace:
            shutil.copy2(replace[entry["mod_id"]], work / "mods" / replace[entry["mod_id"]].name)
        else:
            source = cache / entry["filename"]
            if not source.exists():
                raise SystemExit(f"{source} is missing; run `pack.py fetch` first")
            shutil.copy2(source, work / "mods" / entry["filename"])
    if extra:
        for jar in extra.glob("*.jar"):
            shutil.copy2(jar, work / "mods" / jar.name)

    shutil.rmtree(work / "config", ignore_errors=True)
    test_config = Path.home() / ".local/share/PrismLauncher/instances/GregTech Infinity Ascension/minecraft/config"
    if copy_prism_config and profile == "full" and test_config.exists():
        shutil.copytree(test_config, work / "config", dirs_exist_ok=True)
    shutil.copytree(pack / "config", work / "config", dirs_exist_ok=True)
    if off:
        (work / "config" / "ascopt-mixins.properties").write_text("".join(f"{f}=false\n" for f in off), encoding="utf-8")
    (work / "eula.txt").write_text("eula=true\n", encoding="utf-8")
    (work / "server.properties").write_text(server_properties, encoding="utf-8")


def start_server(
    lock: dict,
    log_handle: IO[str],
    *,
    work: Path = WORK,
    java_run: str = JAVA_RUN,
    jvm_args: list[str] | None = None,
    use_user_jvm_args: bool = False,
) -> subprocess.Popen[str]:
    forge_args = f"libraries/net/minecraftforge/forge/1.20.1-{lock['forge']}/unix_args.txt"
    cmd = [java_run, *(jvm_args or [])]
    if use_user_jvm_args:
        cmd.append("@user_jvm_args.txt")
    cmd.extend([f"@{forge_args}", "nogui"])
    return subprocess.Popen(cmd, cwd=work, stdin=subprocess.PIPE, stdout=log_handle,
                            stderr=subprocess.STDOUT, text=True)


def send_command(server: subprocess.Popen[str], command: str) -> None:
    if server.stdin is not None:
        server.stdin.write(command + "\n")
        server.stdin.flush()


def stop_server(server: subprocess.Popen[str], timeout: int = 90) -> None:
    if server.poll() is None:
        send_command(server, "stop")
        try:
            server.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            server.kill()


def wait_for_log(log_path: Path, pattern: str, timeout: float = TIMEOUT,
                 server: subprocess.Popen[str] | None = None, poll_interval: float = 2.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if server is not None and server.poll() is not None:
            return False
        if re.search(pattern, log_path.read_text(errors="replace")):
            return True
        time.sleep(poll_interval)
    return False
