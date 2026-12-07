# Changelog style

Release notes follow the GregTech Odyssey changelog posts (gtodyssey.com/articles/changelog), so a Discord post and
the GitHub release read the same. Write `.github/changelog.md` for every versioned release; the Package workflow adds
it under the standard notes.

## Shape

```markdown
# Type Omega <version> Changelog

Version <version> · Published MM/DD/YYYY

<One to three sentences: what this release is about.>

> **How to update:** back up your world, replace the instance (do not copy the new files over the old ones), then
> open the quest book once so it migrates. Server: same files, same order.

### I. Quest Book
* **<Chapter or feature>**: <one sentence of what changed and why it matters to the player>.

### II. New Production Lines and Materials
* **<Line name>**: <inputs> → <product> in <machine (tier)>; <what it replaces or unlocks>.

### III. Machines and Multiblocks
### IV. Balance and Recipe Changes
**Buffs**:
* ...
**Nerfs and Restrictions**:
* ...
**Other Changes**:
* ...

### V. Website and Tools
### VI. Fixes
* Fixed <problem> so that <result>.

### VII. Notes on Old Saves
* <What breaks or resets in an existing world, and what to do.>
```

## Rules

- Sections are numbered with Roman numerals and appear only when they have content; keep the order above.
- One `*` bullet per change. A bullet opens with the **bold name** of the item, machine, chapter or feature and a
  colon, then one sentence. Fixes start with "Fixed".
- Items, machines and multiblocks are named in **bold** with their in-game English name, never by registry id.
- Keybinds, config keys and commands go in `backticks`.
- Quantities and tiers as the game shows them: `1,000 mB`, `MV`, `480 EU/t`.
- Name decision IDs (D-504) only in the developer docs, not in player notes.
- A processing line we create or change gets its chart from `tools/processline.py` (C0bra5 style) attached to the Discord post.
- English only; the Discord post may add a Portuguese summary line.
