<p align="center">
  <img src="docs/assets/logo.png" width="400" alt="Type Omega logo" />
</p>

# Type Omega

[English](README.md) · [Português](README.pt-BR.md) · **中文**

基于 **GTCEu Modern**、**[GregTech Nexus Addon (GTNA)](https://github.com/Type-Omega/GregTech-Nexus-Addon)** 和 **[TypeOmega Core](https://github.com/Type-Omega/TypeOmegaCore)** 构建的 Minecraft 1.20.1 格雷科技整合包。

Type Omega 是一款以工厂为核心的引导向格雷科技整合包：幸福工厂（Satisfactory）式的巨型工厂、真实的工业化学以及漫长的生产线。你从蒸汽时代起步，迈入电力时代，飞向太空并持续扩张。大型机器、无线能源和 AE2 都是主线流程的一部分，而非支线内容。任务书是主要引导，风格带有幽默感。

> **状态：早期开发中。** 构建版本面向测试人员。Start → Steam → LV → MV → HV 已可通过任务书从第一根原木游玩至月球；参见[路线图](ROADMAP.md)与 [Start → HV 计划](docs/START_STEAM_LV_PLAN.md)。

社区：[Discord](https://discord.gg/TW5vugknk5) · 提问、反馈 Bug 与参与测试。

## 设计支柱

- **用更大的工厂解决肝度**，绝不靠更多点击。
- **产线随电压等级加长：** Steam 2–3 步，LV/MV 4–6 步，HV/EV 6–10 步，IV+ 10+ 步。
- **无需博士学位的真实化学：** 木材干馏、石灰窑、氯碱、拜耳法 + 霍尔-埃鲁法、接触法、哈伯法、索尔维法、奥斯特瓦尔德法、克劳斯法、克罗尔法、西门子法……格雷科技原本一步直达同类产物的捷径已被移除，因此每种基础化学品都必须来自其真实工厂（或作为其他产线的副产物）。
- **没有 ULV 时代，也没有科研树。** 战役流程为 Start → Steam → LV → MV → HV → ...
- **分阶段验证任务进度。** 静态检查覆盖实际发布的 Slate 任务书，并可利用新导出的注册表校验物品 ID。配方与实际进度仍需在生存模式中验证。
- **单一模式：** 所有存档使用相同的完整平衡：LV 起开启维护、蒸汽走管道，所有玩家的配方、任务与奖励一致。
- **HV 进入太空：** 在 Rocket Assembler 中建造火箭，并制作一套器官（移植自 GregTech Odyssey）以在月球生存。

## 如何游玩

从 [Releases](https://github.com/Type-Omega/TypeOmega/releases) 下载最新构建：

| 文件 | 用途 |
| --- | --- |
| `GregTech-Infinity-Ascension-<version>.zip` | **客户端。** 在 Prism Launcher（*Add Instance → Import*）、CurseForge 客户端或 ATLauncher 中导入。 |
| `GregTech-Infinity-Ascension-server-<version>.zip` | **专用服务器。** 解压后运行 `install.sh` / `install.bat`，参见 `README-SERVER.md`。 |
| `GregTech-Infinity-Ascension-<version>.mrpack` | **Android**（Amethyst 启动器）。参见[移动端指南](docs/MOBILE.md)。 |

**一个整合包适配所有 Java 版本。** 最低要求 Java 17（CurseForge 客户端默认即可）；**推荐使用 Java 25**，任何 Java 21 及以上版本均可运行。各版本的模组完全相同，仅需调整 Java 启动参数（参见 [Java 与内存](#java-与内存)）。在 Prism Launcher 中：*Edit Instance → Settings → Java*，选择 Java 安装并在该处设置内存。Java 26 与 27 非长期支持版本，请优先使用 25。

整合包默认启用 **CozyUI+** 资源包并附带 **Complementary Reimagined** 光影（在 *Video Settings → Shader Packs* 中选择；Euphoria Patches 会自动叠加生效）。

### 发布渠道

| 渠道 | 标签 | 说明 |
| --- | --- | --- |
| dev | `X.Y.Z-dev-N` | 供开发团队与测试人员使用的快照。 |
| pre | `X.Y.Z-pre-N` | 该版本功能已完成，正在测试中。 |
| alpha | `X.Y.Z-alpha[-N]` | 该版本的首次公开测试。 |
| beta | `X.Y.Z-beta[-N]` | 该版本的**稳定**版本。 |

版本按 dev → pre → alpha → beta 推进。同一时间仅保留两个发布版本：最新的 beta 与最新的 dev/pre/alpha（新版本会替换同组旧版本）。每次推送到 `main` 也会由 CI 构建为可下载的工作流产物。反馈 Bug 时请务必附上确切版本号。

### 其他安装方式

- **packwiz-installer：** 将 [packwiz-installer](https://packwiz.infra.link/tutorials/installing/packwiz-installer/) 指向本仓库的 `pack.toml`（raw URL 或本地克隆），即可安装并自动更新实例。
- **自行导出：** 安装 [packwiz](https://github.com/packwiz/packwiz)，克隆本仓库并运行 `packwiz curseforge export`。
- **Nix (flake)：** 参见[使用 Nix 构建](#使用-nix-构建)。

### 使用 Nix 构建

本仓库是一个 Nix flake（需开启 flakes：`experimental-features = nix-command flakes`）。构建时除了 flake 输入外不会下载其他内容，因为压缩包仅引用模组而非直接打包。

```sh
git clone https://github.com/Type-Omega/TypeOmega.git
cd GregTech-Infinity-Ascension

nix build .#curseforge          # client zip  -> result/GregTech-Infinity-Ascension-<version>.zip
nix build .#server -o server    # server zip  -> server/GregTech-Infinity-Ascension-server-<version>.zip
nix develop                     # shell with packwiz, Python 3, JDK 17 and yq for working on the pack
```

`nix build .` 等同于 `.#curseforge`。每次构建都会在当前目录留下指向 Nix store 的 `result`（或 `-o` 指定的名称）符号链接；在继续修改前请先将压缩包复制出来，因为下次构建会覆盖该链接。

- **客户端：** 在 Prism Launcher 中选择 *Add Instance → Import* 并选取压缩包（或直接拖入窗口）。CurseForge 客户端和 ATLauncher 均可导入同一压缩包。模组会在首次导入时下载。
- **服务端：** 解压到空文件夹，运行 `install.sh`（Linux/macOS）或 `install.bat`（Windows），然后按 `README-SERVER.md` 操作。

版本号来自 `pack.toml`。你也可以不使用 Nix 直接运行相同步骤：`python3 tools/release.py curseforge OUT` 或 `python3 tools/release.py server OUT`（需将 packwiz 加入 `PATH`）。

### 恢复备份

FTB Backups 2 每 30 分钟将世界保存为压缩包到实例或服务端目录的 `backups/` 文件夹中（保留最近 5 个）。如需回档，请关闭游戏（或停止服务端），并在同一目录下运行：

- **Windows：** 双击 `restore-backup.bat`。
- **Linux/macOS：** `./restore-backup.sh`（若无执行权限，请先运行一次 `chmod +x restore-backup.sh`）。

脚本会按最新到最旧列出备份，校验所选压缩包与 FTB Backups 记录的校验和，然后恢复世界。当前世界不会被删除，而是重命名为 `<world>.before-restore-<date>`，因此你随时可以通过换回文件夹来撤销恢复。也可以直接传入压缩包路径：`./restore-backup.sh backups/2026-10-11_2-0-0.zip`。

### Java 与内存

在基准工厂测试中实测（约 3,650 台运行中的机器，每组 5 次运行，`tools/perf_bench.py`）：在 G1、8 GB 内存下，服务端每 tick 耗时在 Java 25 为 45 ms、Java 21 为 49 ms、Java 17 为 53 ms。客户端上，ZGC 消除了垃圾回收卡顿（G1 最长停顿 173 ms，ZGC 仅 0.1 ms），但需要足够内存：在 4 GB 下表现不如 G1。Shenandoah 适合 4 GB：在 4 GB 服务端工厂基准测试中（Java 21，3 次 10 分钟测试），它保持了 G1 的 tick 耗时（57 ms vs 56.5 ms），并将最长垃圾回收停顿从 83 ms 降至 1.1 ms，而 ZGC 每 tick 慢了 6 ms 且多占用 270 MB 堆内存。客户端尚未在 Shenandoah 下测量。

| 配置 | Java 参数 |
| --- | --- |
| 客户端，Java 17 | `-XX:+UseG1GC`，分配 6 GB 或以上（配合下方默认建议参数即可） |
| 客户端，Java 21 及以上，分配 8 GB 或以上 | `-XX:+UseZGC -XX:+ZGenerational`（Java 21-22；Java 23+ 仅需 `-XX:+UseZGC`） |
| 客户端，Java 17 及以上，不足 8 GB | `-XX:+UseShenandoahGC`（Temurin、Zulu、Microsoft 与 Linux OpenJDK 构建；Oracle JDK 不含此 GC，请保持 G1） |
| 服务端，任意 Java | `-Xms4G -Xmx8G -XX:+UseShenandoahGC`，若所用 Java 不支持 Shenandoah 则改用 G1（服务端安装脚本会自动选择） |

性能分析提示：spark 的性能分析器在 Java 25 上会导致游戏崩溃，请改用 Java Flight Recorder（`jcmd <pid> JFR.start`）。

#### 客户端推荐内存设置（G1）

在完整整合包世界内实测（4 GB 堆内存，各 2 次运行，`tools/client_bench.py`）：进程内存从约 6.0 GB 降至 4.4 GB，存活堆内存相同且未发生 OutOfMemory。

- Java 参数：`-XX:G1PeriodicGCInterval=10000 -XX:MaxHeapFreeRatio=30 -XX:MinHeapFreeRatio=10`（使堆内存归还未使用空间而非一直占用）。
- 环境变量（Prism：*Settings → Environment variables*）：`MALLOC_ARENA_MAX=2`（减少约 250 MB 原生内存占用）。
- 4 GB 堆内存已足够；整合包也可在 1.5 GB 下运行。

## 开发

### 仓库结构

| 路径 | 说明 |
| --- | --- |
| `pack.toml`、`index.toml`、`mods/` | packwiz 整合包配置。每个 CurseForge 模组对应一个 `.pw.toml`，另含 TypeOmega Core 与 GTNA 的 jar |
| `config/`、`defaultconfigs/`、`resourcepacks/` | 随整合包分发（任务书生成至 `config/ftbquests`） |
| `quests-src/` | 任务书源文件（TOML）与产线流程图数据 |
| `manifest/` | `full.lock.json`（含 CurseForge ID 与 SHA-256 的模组清单）、`client-only.txt`、供任务校验器使用的配方/物品导出 |
| `tools/` | 构建与 QA 脚本 |
| （无 `kubejs/`） | 所有内容均在 Java 中（TypeOmega Core、GTNA）。整合包不附带 KubeJS，但不做任何限制：可自行安装以修改整合包 |
| `docs/` | 公开文档：电压等级规划与流程图 |
| `.github/` | CI（打包 + 检查）、服务端安装器、Issue 模板 |

### 模组管理

`manifest/full.lock.json` 为唯一权威源，`mods/` 由其生成：

```sh
python3 tools/pack.py lock          # resolve mods + required dependencies into the lock
python3 tools/pack.py fetch         # download them into the cache and check SHA-256
python3 tools/packwiz_sync.py       # write mods/*.pw.toml, copy the local jars, packwiz refresh
python3 tools/packwiz_sync.py --check
```

无法在专用服务端加载的模组放入 `manifest/client-only.txt`（`tools/server_smoke.py` 会列出它们）。TypeOmega Core 与 GTNA 为本地构建；若 jar 位于其他路径，请设置 `TYPEOMEGA_JAR` / `GTNA_JAR`。

### 配置与任务

- 修改 `config/` 或 `defaultconfigs/` 下的文件后，运行 `packwiz refresh`。
- 任务：同步维护 Slate JSON、`quests-src/` 与翻译。运行 `packwiz refresh` 和 `python3 tools/qa_slate_dev.py`。旧导出工具不会重新生成 Slate。

### 其他工具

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

- `check.yml` 在每次 push 和 PR 时运行。它检查 Packwiz 索引、实际发布的 Slate 任务关系、语言键和起始章节，但不能替代生存模式实测。
- `package.yml` 构建客户端与服务端压缩包：
  - 每次推送到 `main` 会更新 `nightly` 发布；
  - 手动触发并传入标签（例如 `0.1.0-dev-1`）会创建对应版本发布。

## 贡献

目前最有帮助的是游玩测试反馈。参见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 许可证

- 整合包结构、配置、脚本、原创纹理与翻译：**CC BY-NC-SA 4.0**（[LICENSE.txt](LICENSE.txt)）。
- 任务文本：除另有说明外保留所有权利。
- TypeOmega Core 代码：LGPL-3.0，见其独立仓库。
- 第三方模组保留各自许可证；参见 [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)。
