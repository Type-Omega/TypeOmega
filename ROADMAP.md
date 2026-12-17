# Roadmap — Type Omega

Last updated: **2026-12-14**. No release dates; items are in priority order.

**Scope:** finish Steam → LV → MV → HV as a complete, polished and playable pack. Everything after HV (space beyond
the Moon, EV, IV and up) is out of scope until HV is done and played. We keep notes on it, but we do not build it.

What the boxes mean:

- **[x] done** = in the game and checked in-game
- **built, untested** = implemented and passes the automated checks (GameTests, quest reachability, server boot), but nobody has played it yet
- **[ ] planned** = decided, not built yet

We only polish a tier after the previous one has been played.

## Foundation

- [x] TypeOmega Core as its own mod, with GTNA required on client and server, checked by GameTests.
- [x] Steam route to Pulsating and Conductive Alloy, approved in-game (Phase Matrix ore removed in D-537).
- [x] Reproducible pack: mods locked with SHA-256 (`manifest/full.lock.json`). `tools/pack.py` builds a clean instance and `tools/server_smoke.py` boots a server with it.
- [x] Mod management on packwiz (`tools/packwiz_sync.py`).
- [x] Quest tooling: `questgen.py` generates the book and `check` fails if a quest or reward isn't reachable at that point.
- [x] Start chapter (29 quests), tested in-game.
- [x] One mode for every world (the world rules and the Journey/Normal presets were removed).

## Stage 1 — Steam → LV

**Goal:** a fresh world can reach Aluminium in the EBF with no given items, impossible recipes or later-tier dependencies.

- [x] **TO-01 · Reproducible base.** The lockfile and clean instance are done. Still to do: a client test of the full instance.
- [ ] **TO-02 · Steam chapter:** built, untested (42 quests). The two exit tracks are the first circuit and the LV hull. The GTNA Large Steam panel is in it, plus wood and lime chemistry in the Coke Oven.
- [ ] **TO-03 · First circuit:** built, untested. Resin boards, Vacuum Tube and Resistor, made by hand. The Large Steam Circuit Assembler is an upgrade and never blocks LV.
- [ ] **TO-04 · LV chapter:** built, untested (61 quests). It goes turbine → motors → build lines → chlor-alkali (Electrolyzer) → wood line (Distillery) → plastic → EBF → Aluminium, and exits at Good Electronic Circuit + MV hull.
- [ ] **TO-22 · Easy start:** a Fortune pickaxe in the starting kit that works on GregTech ores, FTB Ultimine from the start, the personal dimension in Steam, steam through pipes.
- [x] **TO-06 · No custom chemistry multiblocks up to HV.** The real chemistry runs as recipes in GTCEu and GTNA machines.

## Stage 2 — MV → HV

- [ ] **TO-08 · MV chapter:** built, untested (75 quests). Covers gems and laser engraving, silicon and chips, stainless steel and Kanthal (cooled in the Chemical Bath). Exits at Advanced Integrated Circuit + HV hull.
- [ ] **TO-09 · MV chemistry:** built, untested. Bayer, Hall-Héroult (EBF), Contact, Haber-Bosch and Solvay as recipes in the Chemical Reactor and the EBF.
- [ ] **TO-10 · GTNA infrastructure by tier.** The Component Assembler at the end of LV, the Universal Factory in mid MV, Flux Matrix wireless energy in HV with losses.
- [ ] **TO-11 · AE2:** storage and first automation in MV, refinement (ExtendedAE Assembler Matrix) in HV. HV Assembler gates for AE2 refinement blocks are merged in `core/`; in-game playthrough pending.
- [ ] **TO-12 · HV chapter:** built, untested (109 quests): distillation, cracking, plastics, the Cleanroom, the circuit ladder up to the EV circuit, and the Moon as the HV capstone.
- [ ] **TO-20 · MV/HV chemistry 2:** built, untested. Ostwald (MV), Claus, Kroll and Siemens (HV) as Chemical Reactor recipes.
- [ ] **TO-21 · Organs:** built, untested. Organ Modifier, four organ tiers, three wings; an optional bonus, never a gate.

## Stage 3 — finish Steam → HV

- [ ] **TO-05 · Survival playthrough:** play Steam → HV on a clean instance, write down the bottlenecks and fix them.
- [ ] **TO-07 · Quest polish:** the reward economy (pack currency + shop), tier title art and tone pass.
- [ ] **TO-18 · Performance and multiplayer:** big HV factories, reloads, dedicated servers.
- [ ] **PT-BR and ZH translations** of the quests and pack texts (English first).
- [ ] **TO-19 · Public test build:** playable Steam → HV, with install instructions, credits, a changelog and known issues. Free on CurseForge and Modrinth.

## After HV (not planned)

Ideas we keep for later, with no commitment: Mars and other planets, an EV Void Miner, discovered fluids, zero-gravity
production, EV power, IV+ progression and Mega chemistry plants. Raw ideas live in
[TypeOmega-Ideas](https://github.com/Type-Omega/TypeOmega-Ideas).

## Reporting problems

Tell us the pack version, where you are in the progression, what you did, and what you expected vs. what happened. Screenshots of recipes and GUIs help a lot.
