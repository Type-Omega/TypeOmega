# Type Omega 0.1.0-dev-10 Changelog

Version 0.1.0-dev-10 · Published 12/07/2026

A quest book release. LV and MV are now one chapter each, laid out like the GregTech Odyssey book; chemistry has a group of its own with every chemical the pack makes; Ad Astra is down to rockets and suits; and most Type 0 quests now say how their item is made.

> **How to update:** back up your world, replace the instance (do not copy the new files over the old ones), then open the quest book once. Server: the same files, in the same order. Quests of the old 0.3 Blast Furnace and 0.5 End of MV chapters moved, so their progress resets (see VII).

### I. Quest Book
* **0.2 · Low Voltage**: Electricity and Blast Furnace are one chapter, built on the GregTech Odyssey LV chapter: motor and components on top, fluids and power on the right, electronics and AE2 across the middle, the large steam machines in a block on the left, and the EBF, circuit and aluminium stage below.
* **0.4 · Medium Voltage**: Medium Voltage and End of MV are one chapter the same way, from the MV motor to the HV Machine Hull.
* **0.6 Power Grid, 0.7 Moon, 0.8 Fusion**: laid out as dependency trees, each quest under what it needs.
* **Fewer lines**: dependencies already implied by another path are gone (what you have to do is the same), and the lines out of quests that half the chapter needs are hidden.
* **How it is made**: 222 Type 0 quests open with the machine, tier and ingredients of their item, taken from the pack's real recipes, in English, Portuguese and Chinese.
* **Chapter entries**: the first quest of each chapter is a checkmark instead of asking again for the previous chapter's last item.
* **Bridges**: quests that point to another chapter no longer repeat that chapter's task.

### II. Chemistry
* **Chemistry group**: chemistry leaves the Type 0 book and gets its own group, in the style of GT Leisure.
* **Chemistry · Type 0**: the 128 hand-written chemistry quests, unchanged.
* **Chemistry · Steam and LV, MV, HV, EV and beyond**: 189 new quests built from the pack's recipes, one per chemical, in synthesis trees. Each names its machine, tier and ingredients and opens with the chapter of its tier.

### III. Space
* **Ad Astra**: the quest book only uses Ad Astra for rockets, rocket parts, the launch pad, desh and space suits. The oxygen distributor, sensor, airlock and doors, lunar base, gravity normalizer, rover and lunar ice quests are gone.
* **Space Suit**: the tier 1 suit stays; fill it with oxygen like a bucket from a tank or the ME network. The Oxygen Loader and Oxygen Gear quests are gone.
* **Netherite Space Suit**: now the reward of the **Tier 2 Rocket** quest; the Thermal Suit and Silica Aerogel quests are gone.

### V. Website and Tools
* **Phones**: the website fits a phone screen: logo and language on one row, the menu as a strip you slide sideways.
* **Processing-line charts**: eleven charts drawn from the real recipes (steel, wood, chlor-alkali, aluminium, sulfur, nitrogen, silicon, titanium, Zip-D, fusion fuel, platinum group), in the style of the community GregTech charts.
* **Release notes**: the file names in the notes match the files (`Type-Omega-<version>.zip`).

### VII. Notes on Old Saves
* Quests of the old **0.3 Blast Furnace** and **0.5 End of MV** chapters now live in 0.2 and 0.4 with new ids: they show as not done. Use `/ftbquests change_progress` or complete them again.
* Removed lunar-base quests disappear from the book; their items stay in your world.
