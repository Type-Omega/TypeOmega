# Type Omega dedicated server

1. Install Java 17 or newer; **Java 25 is recommended** (about 7-15 % faster ticks than 17 and 21 in the reference factory benchmark).
2. Run `./install.sh` (Linux/macOS) or `install.bat` (Windows) in this folder. It:
   - downloads the Forge installer and installs the server (the hash is checked),
   - downloads packwiz-installer and fetches every server-side mod of this release from CurseForge.
3. Set `eula=true` in `eula.txt`, then start with `./run.sh` / `run.bat`. Memory goes in `user_jvm_args.txt`: if it has no settings yet, the installer adds `-Xms4G -Xmx8G -XX:+UseG1GC`. Keep G1 on the server on every Java version (ZGC was slower there).

TypeOmega Core and GTNA are already in `mods/`. Client-only mods (Oculus, FastQuit, Nolijium) are not installed.
To update, replace this folder's `config/`, `defaultconfigs/`, `mods/typeomega-*.jar`, `mods/typeomega-lib-*.jar`, `mods/gtna-*.jar` and `typeomega-installer/` with the new release, then run the installer again. Back up `world/` first.
