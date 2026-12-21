# Source for the embedded nightly builds

The three JARs below contain pack-specific fixes. Their exact checksums are in [the pack lock](../../manifest/full.lock.json). GTNA is still the unchanged upstream 0.6.18 release.

| Mod | Upstream source revision | Local changes |
| --- | --- | --- |
| TypeOmega Core (LGPL-3.0) | [7db5111](https://github.com/Type-Omega/TypeOmegaCore/tree/7db5111f54b76108c5768a1299807ad47ca97d1b) | [Core patch](core.patch) |
| TypeOmega Lib (LGPL-3.0) | [076ef2d](https://github.com/Type-Omega/TypeOmega-Lib/tree/076ef2d2a26c372be31b9ed2d901c1123a684a6c) | [Lib patch](lib.patch) |
| PlanOmega (MIT) | [bc53c50](https://github.com/Type-Omega/PlanOmega/tree/bc53c5046bffbfee098018264ca5e22fa1adc0d3) | [PlanOmega patch](planomega.patch) |

For each mod, check out the listed revision, apply the corresponding patch with `git apply /path/to/patch`, then run `./gradlew test assemble` using the mod's documented Java version. The normal distribution JAR is under `build/libs/`; the named development JAR is not shipped. The upstream revisions also contain each license and Gradle build instructions.

For the Core JAR, retain the generated megastructure resource payload from the [upstream v0.1.0-cryo-chronos release](https://github.com/Type-Omega/TypeOmegaCore/releases/tag/v0.1.0-cryo-chronos), whose JAR has SHA-256 `4157522a7e05b40c0edeec913e1e6ae7f9a2f3fd2ad02bd60c059a0efe302f2d`. Copy any missing files under `typeomega_mega/` and `assets/typeomega/textures/mega/nidavellir_pulsar.png` into `src/main/resources/` before assembly, without overwriting tracked resources. The nightly carries those published assets byte-for-byte; it does not include the upstream packaging cache.
