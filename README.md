<p align="center">
  <img src="docs/assets/logo.png" width="400" alt="Type Omega logo" />
</p>

# Type Omega

**English** · [Português](README.pt-BR.md) · [中文](README.zh-CN.md)

A GregTech modpack for Minecraft 1.20.1 built on **GTCEu Modern**, **[GregTech Nexus Addon (GTNA)](https://github.com/Type-Omega/GregTech-Nexus-Addon)** and **[TypeOmega Core](https://github.com/Type-Omega/TypeOmegaCore)**.

Type Omega is guided GregTech where the factory is the star: Satisfactory-style megafactories, real industrial chemistry and long production lines. You start in Steam, go electric, head to space and keep scaling. Large machines, wireless power and AE2 are part of the main path, not side content. The quest book is the main guide, and it's written with a sense of humour.

> **Status: early development.** Builds are for testers. Start → Steam → LV → MV → HV is playable with the quest book from the first log to the Moon; see the [roadmap](ROADMAP.md) and the [Start → HV plan](docs/START_STEAM_LV_PLAN.md).

Community: [Discord](https://discord.gg/TW5vugknk5) · questions, bug reports and playtesting.

## Design pillars

- **Grind is solved with more factory**, never with more clicking.
- **Lines get longer every tier:** Steam 2–3 steps, LV/MV 4–6, HV/EV 6–10, IV+ 10+.
- **Real chemistry, no PhD:** wood distillation, lime kiln, chlor-alkali, Bayer + Hall-Héroult, Contact process, Haber-Bosch, Solvay, Ostwald, Claus, Kroll, Siemens... GregTech's one-step shortcuts to the same products are removed, so each base chemical comes from its real plant (or as a by-product of another line).
- **No ULV era and no research tree.** The campaign goes Start → Steam → LV → MV → HV → ...
- **Quest progression is tested in stages.** Static checks validate the shipped Slate book; a fresh registry export checks item references. Recipe availability and progression still need survival verification.
- **One mode:** every world plays the same, full balance: maintenance from LV, steam through pipes, the same recipes, quests and rewards for everyone.
- **Space in HV:** build a rocket in the Rocket Assembler and an organ set (ported from GregTech Odyssey) to survive the Moon.

## How to play

Download the latest build from [Releases](https://github.com/Type-Omega/TypeOmega/releases):

| File | Use it for |
| --- | --- |
| `GregTech-Infinity-Ascension-<version>.zip` | **Client.** Import it in Prism Launcher (*Add Instance → Import*), the CurseForge app or ATLauncher. |
| `GregTech-Infinity-Ascension-server-<version>.zip` | **Dedicated server.** Unzip, run `install.sh` / `install.bat`, see `README-SERVER.md`. |
| `GregTech-Infinity-Ascension-<version>.mrpack` | **Android** (Amethyst launcher). See the [mobile guide](docs/MOBILE.md). |

**One pack for every Java version.** Java 17 is the minimum (the CurseForge app's default works as is); **Java 25 is recommended**, and any Java 21 or newer works. The mods are the same on every version, only the Java arguments change (see [Java and memory](#java-and-memory)). In Prism Launcher: *Edit Instance → Settings → Java*, pick the Java install and set the memory there. Java 26 and 27 are not long-term releases; prefer 25.

The pack ships the **CozyUI+** resource pack enabled by default and the **Complementary Reimagined** shaders (pick them in *Video Settings → Shader Packs*; Euphoria Patches are applied on top automatically).

### Release channels

| Channel | Tag | What to expect |
| --- | --- | --- |
| dev | `X.Y.Z-dev-N` | Snapshot for the team and testers. |
| pre | `X.Y.Z-pre-N` | Feature-complete for the version and being tested. |
| alpha | `X.Y.Z-alpha[-N]` | First public test of the version. |
| beta | `X.Y.Z-beta[-N]` | **Stable** for the version. |

A version moves dev → pre → alpha → beta. Only two releases are kept at a time: the newest beta and the newest dev/pre/alpha (a new one replaces the previous one of its group). Every change to `main` is also built by CI as a downloadable workflow artifact. Always say the exact version when reporting a bug.

### Other ways to install

- **packwiz-installer:** point [packwiz-installer](https://packwiz.infra.link/tutorials/installing/packwiz-installer/) at `pack.toml` from this repo (raw URL or a local clone) to install and auto-update an instance.
- **Export it yourself:** install [packwiz](https://github.com/packwiz/packwiz), clone the repo and run `packwiz curseforge export`.
- **Nix (flake):** see [Building with Nix](#building-with-nix).

### Building with Nix

The repo is a Nix flake (flakes must be enabled: `experimental-features = nix-command flakes`). Nothing is downloaded at build time besides the flake inputs, because the zips reference the mods instead of bundling them.

```sh
git clone https://github.com/Type-Omega/TypeOmega.git
cd GregTech-Infinity-Ascension

nix build .#curseforge          # client zip  -> result/GregTech-Infinity-Ascension-<version>.zip
nix build .#server -o server    # server zip  -> server/GregTech-Infinity-Ascension-server-<version>.zip
nix develop                     # shell with packwiz, Python 3, JDK 17 and yq for working on the pack
```

`nix build .` is the same as `.#curseforge`. Each build leaves a `result` (or the name given with `-o`) symlink to the Nix store; copy the zip out of it before you change anything, because the next build replaces the link.

- **Client:** in Prism Launcher choose *Add Instance → Import* and pick the zip (or drag it onto the window). The CurseForge app and ATLauncher import the same zip. The mods are downloaded on the first import.
- **Server:** unzip it into an empty folder, run `install.sh` (Linux/macOS) or `install.bat` (Windows), then follow `README-SERVER.md`.

The version comes from `pack.toml`. You can also run the same steps without Nix: `python3 tools/release.py curseforge OUT` or `python3 tools/release.py server OUT`, with packwiz on your `PATH`.

### Restoring a backup

FTB Backups 2 saves the world every 30 minutes (the last 5 are kept) as zips in the `backups/` folder of the instance or server. To go back to one of them, close the game (or stop the server) and run, from that same folder:

- **Windows:** double-click `restore-backup.bat`.
- **Linux/macOS:** `./restore-backup.sh` (run `chmod +x restore-backup.sh` once if it is not executable).

The script lists the backups, newest first, checks the chosen zip against the checksum FTB Backups recorded, and restores the world. The current world is never deleted: it is renamed to `<world>.before-restore-<date>`, so you can undo by swapping the folders back. You can pass a zip directly: `./restore-backup.sh backups/2026-10-11_2-0-0.zip`.

### Java and memory

Measured on the reference factory benchmark (~3,650 working machines, 5 runs each, `tools/perf_bench.py`): server ticks took 45 ms on Java 25, 49 ms on Java 21 and 53 ms on Java 17 (G1, 8 GB). On the client, ZGC removed the garbage-collection stutters (longest pause 173 ms with G1, 0.1 ms with ZGC) but needs room: with 4 GB it was worse than G1. Shenandoah fits 4 GB: on the server factory benchmark at 4 GB (Java 21, 3 runs of 10 minutes) it kept G1's tick time (57 ms vs 56.5 ms) and cut the longest garbage-collection pause from 83 ms to 1.1 ms, while ZGC was 6 ms per tick slower and used 270 MB more heap. The client was not measured with Shenandoah yet.

| Setup | Java arguments |
| --- | --- |
| Client, Java 17 | `-XX:+UseG1GC` with 6 GB or more (the defaults below are fine) |
| Client, Java 21 or newer, 8 GB or more for the game | `-XX:+UseZGC -XX:+ZGenerational` (Java 21-22; on 23+ just `-XX:+UseZGC`) |
| Client, Java 17 or newer, less than 8 GB | `-XX:+UseShenandoahGC` (Temurin, Zulu, Microsoft and Linux OpenJDK builds; Oracle's JDK lacks it, keep G1 there) |
| Server, any Java | `-Xms4G -Xmx8G -XX:+UseShenandoahGC`, or G1 if your Java has no Shenandoah (the server installer picks this) |

Profiling note: spark's profiler crashes the game on Java 25; use Java Flight Recorder (`jcmd <pid> JFR.start`) there.

#### Recommended client memory settings (G1)

Measured on the full pack inside a world (4 GB heap, 2 runs each, `tools/client_bench.py`): process memory went from about 6.0 GB to 4.4 GB with the same live heap and no OutOfMemory.

- Java arguments: `-XX:G1PeriodicGCInterval=10000 -XX:MaxHeapFreeRatio=30 -XX:MinHeapFreeRatio=10` (the heap gives unused memory back instead of keeping it).
- Environment variable (Prism: *Settings → Environment variables*): `MALLOC_ARENA_MAX=2` (about 250 MB less native memory).
- 4 GB of heap is enough; the pack also runs with 1.5 GB.

## Development

### Repository layout

| Path | What it is |
| --- | --- |
| `pack.toml`, `index.toml`, `mods/` | The packwiz pack. One `.pw.toml` per CurseForge mod, plus the TypeOmega Core and GTNA jars |
| `config/`, `defaultconfigs/`, `resourcepacks/` | Shipped with the pack (the quest book is generated from `quests-src/` and shipped as a Slate Quests book in `config/slate/quests`) |
| `quests-src/` | Quest book sources (TOML) and processing-line flowchart data |
| `manifest/` | `full.lock.json` (mods with CurseForge ids and SHA-256), `client-only.txt`, recipe/item dumps for the quest checker |
| `tools/` | Build and QA scripts |
| (no `kubejs/`) | All content lives in Java (TypeOmega Core, GTNA). KubeJS is not shipped, but nothing blocks it: add it yourself to script the pack |
| `docs/` | Public docs: tier plans and flowcharts |
| `.github/` | CI (package + checks), server installer, issue templates |

### Mods

`manifest/full.lock.json` is the source of truth, and `mods/` is generated from it:

```sh
python3 tools/pack.py lock          # resolve mods + required dependencies into the lock
python3 tools/pack.py fetch         # download them into the cache and check SHA-256
python3 tools/packwiz_sync.py       # write mods/*.pw.toml, copy the local jars, packwiz refresh
python3 tools/packwiz_sync.py --check
```

A mod that a dedicated server can't load goes in `manifest/client-only.txt` (`tools/server_smoke.py` lists them). TypeOmega Core and GTNA are local builds; set `TYPEOMEGA_JAR` / `GTNA_JAR` if your jars are elsewhere.

### Configs and quests

- Edit files under `config/` or `defaultconfigs/`, then run `packwiz refresh`.
- Quests: keep Slate JSON, `quests-src/` and translations aligned. Run `packwiz refresh` and `python3 tools/qa_slate_dev.py`; the legacy exporter does not regenerate Slate.

### Other tools

```sh
python3 tools/pack.py instance                     # build a Prism instance straight from the lock (testing)
python3 tools/pack.py sync --instance NAME         # copy config/ over an existing instance
python3 tools/server_smoke.py                      # boot a dedicated server with the locked mods
python3 tools/release.py curseforge|server OUT     # build the release zips (what CI and Nix run)
python3 tools/flowchart.py                         # render processing-line flowcharts (Graphviz)
python3 tools/processline.py                       # charts of our processing lines (PNG + .drawio to finish by hand), C0bra5 style
python3 tools/reach.py                             # recipe reachability / shortcut queries
```

### CI

- `check.yml` runs on every push and PR. It checks Packwiz freshness, the shipped Slate graph, locale keys, and the first chapter. This is not a survival playthrough.
- `package.yml` builds the client and server zips:
  - every push to `main` updates the `nightly` release;
  - running it by hand with a tag (e.g. `0.1.0-dev-1`) creates that release.

## Contributing

Playtesting feedback is the most useful thing right now. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

- Pack structure, configs, scripts, original textures and translations: **CC BY-NC-SA 4.0** ([LICENSE.txt](LICENSE.txt)).
- Quest texts: all rights reserved unless stated otherwise.
- TypeOmega Core code: LGPL-3.0, in its own repository.
- Third-party mods keep their own licenses; see [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
