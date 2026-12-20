# Steam–HV Dev acceptance

The release target is a complete survival route from First Fire through the first Moon trip and safe return. Fusion, Mars, EV machines and later megastructures are not requirements. Do not run this checklist in an existing save.

## Before playing

- Import the exact client archive into a **new** instance. Record ZIP and Core SHA-256, Minecraft/Forge version, seed, memory allocation, and game mode. Do not copy configs or saves from another installation.
- If testing multiplayer, use the matching server archive, verify that the client joins and saves reload, then test with two players on the same team. Check individual vs shared quest progress, rewards, and reconnect.
- Record menu/world load and noticeable stutters at a reproducible point. Do not use a heavier shader pack as the performance baseline.
- Check the Slate book in EN, PT-BR and Simplified Chinese: a key existing does not prove a good translation.

## Survival checkpoints

| Checkpoint | Evidence to keep |
| --- | --- |
| First Fire / Steam | Start fresh, make the crafting station and low-pressure boiler, build Steam machines and make steel. Form the Steam Manufacturer, obtain a vacuum tube and the LV mechanical hull. Try the optional Basic OmniPack only once its ingredients are available. |
| LV and the first EBF | Generate LV from steam and run an Assembler. Follow the quest path to Cupronickel EBF coils and the intended power setup; get an Aluminium Ingot, an MV circuit and the MV hull without using a later-tier dependency. |
| MV | Run an MV machine; make silicon/chips, stainless steel and Kanthal. Cool Kanthal with the MV bath instead of an HV/EV dependency. Check the first AE2 storage and autocraft and make the advanced circuit plus HV hull. |
| HV | Build a powered HV line, run a recipe at the intended voltage, verify the Cleanroom and the National Dispatch Center. Check that the rocket path, oxygen and fuel have a visible route in the book. |
| Moon and return | Form and use the Cosmodrome, produce the actual Lunar Survey Data, complete the rocket assembly, fly and land on the Moon in survival, then return without commands or seeded items. Verify Slate tracks the landing and survives a reload. |

For each blocker record the exact quest ID or recipe, inputs, output or error, timing, screenshot, and whether it gates progression. Re-run the affected segment after any fix. Artificial input/power in automated machine tests does not count as a completed survival checkpoint.

## Release gate

- Both ZIPs have passed side, hash, and Slate checks; the dedicated server starts from a clean world.
- No mandatory Steam–HV quest or recipe is blocked; the route above has been played in a clean world before calling it fully playable.
- Any optional recipe, translation, UI or performance issue left for this Dev is in the known-issues list. No publication until the candidate and that list are approved.
