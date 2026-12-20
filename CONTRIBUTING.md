# Contributing to Type Omega

Thanks for helping! The pack is in early development, so the most useful things right now are:

1. **Playtesting Start → Steam → LV.** Play from a fresh world and note where it's slow or confusing, or where a quest doesn't tell you what to do next.
2. **Finding broken progression:** impossible recipes, circular recipes, recipes that skip a tier, rewards that make a later quest pointless.
3. **Quest text:** tone, typos, clearer explanations. English is the source language. Update EN, PT-BR, and Simplified Chinese together when changing player-facing quest text.

## Reporting a problem

Open an issue with:

- the pack version (or the commit you built from)
- where you are in the progression (chapter + quest)
- what you did, what you expected and what happened
- screenshots of the recipe/GUI/quest, and `latest.log` if something crashed

## Working on the pack

- **Quests:** edit the shipped Slate JSON under `config/slate/quests/` and keep the matching authoring source in `quests-src/` and locales aligned. `questgen.py build` writes legacy formats; it does not update the Slate book. Preserve quest IDs.
  ```sh
  packwiz refresh
  python3 tools/qa_slate_dev.py
  ```
  The static check does not replace recipe reachability or a survival playtest. Use `--registry DIR` with a fresh Forge export to check simple item and fluid references.
- **Mods:** don't add jars or `.pw.toml` files by hand. Propose the mod in an issue first. If it's accepted, it goes into the lock with `tools/pack.py lock` and `mods/` is regenerated with `tools/packwiz_sync.py`.
- **Machines and recipes** live in Java (TypeOmega Core and GTNA). The pack does not ship KubeJS. Players may install it for personal customizations.
- **Art:** don't replace existing textures. Propose new ones in an issue.

## Design rules

Before proposing content, please keep these in mind:

- Grind gets solved with more factory, never more clicking.
- Production lines get longer each tier.
- Use real chemistry where possible.
- There's no ULV era and no research tree.
- Every quest must be reachable at the point where it appears.

The [roadmap](ROADMAP.md) and [Start/Steam/LV plan](docs/START_STEAM_LV_PLAN.md) explain where things are going.

## Branches and releases

- `main` is the development branch, and every change to it updates the `nightly` build.
- Releases are tagged `X.Y.Z-dev-N` → `X.Y.Z-pre-N` → `X.Y.Z-alpha` → `X.Y.Z-beta`. Beta is the stable one.
- Open PRs against `main`. CI must be green.
