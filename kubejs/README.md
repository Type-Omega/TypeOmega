# Type Omega KubeJS

**Outside the first slice.** KubeJS is not in `manifest/first-slice.lock.json`, so `tools/pack.py instance` does not
copy this folder. It keeps material that only works with KubeJS installed:

- `data/typeomega/gtceu/fluid_veins/mars_radon.json`: the Martian Radon deposit of the EV fluid profile. It uses the
  `ad_astra:mars` dimension, so it also needs Ad Astra. It does not affect Start → Steam → LV.

When KubeJS joins the mod set (add `kubejs` to `manifest/first-slice.seeds` and run `python3 tools/pack.py lock`), the
tool copies this folder into the instance. Recipe scripts only go here after they are checked in game; KubeJS is for
removing or blocking recipes, while new machines, materials and recipes live in Java (TypeOmega Core, GTNA, TypeOmega Lib).
