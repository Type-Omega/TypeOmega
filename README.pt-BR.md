<p align="center">
  <img src="docs/assets/logo.png" width="400" alt="Type Omega logo" />
</p>

# Type Omega

[English](README.md) · **Português** · [中文](README.zh-CN.md)

Um modpack de GregTech para Minecraft 1.20.1 construído sobre **GTCEu Modern**, **[GregTech Nexus Addon (GTNA)](https://github.com/Type-Omega/GregTech-Nexus-Addon)** e **[TypeOmega Core](https://github.com/Type-Omega/TypeOmegaCore)**.

Type Omega é GregTech guiado onde a fábrica é a estrela: megafábricas estilo Satisfactory, química industrial real e longas linhas de produção. Você começa no Steam, vai para o elétrico, segue para o espaço e continua escalando. Máquinas grandes, energia sem fio e AE2 fazem parte do caminho principal, não são conteúdo paralelo. O livro de quests é o guia principal e é escrito com senso de humor.

> **Status: desenvolvimento inicial.** As builds são para testadores. Start → Steam → LV → MV → HV está jogável com o livro de quests do primeiro tronco até a Lua; veja o [roadmap](ROADMAP.md) e o [plano Start → HV](docs/START_STEAM_LV_PLAN.md).

Comunidade: [Discord](https://discord.gg/TW5vugknk5) · dúvidas, relatos de bugs e playtest.

## Pilares de design

- **O grind se resolve com mais fábrica**, nunca com mais cliques.
- **As linhas ficam maiores a cada tier:** Steam 2–3 passos, LV/MV 4–6, HV/EV 6–10, IV+ 10+.
- **Química real, sem precisar de PhD:** destilação de madeira, forno de cal, cloro-álcali, Bayer + Hall-Héroult, processo Contact, Haber-Bosch, Solvay, Ostwald, Claus, Kroll, Siemens... Os atalhos de um passo do GregTech para os mesmos produtos são removidos, então cada químico base vem de sua planta real (ou como subproduto de outra linha).
- **Sem era ULV e sem árvore de pesquisa.** A campanha vai de Start → Steam → LV → MV → HV → ...
- **A progressão é testada por etapas.** Checagens estáticas validam o livro Slate distribuído e um registro recém-exportado confere os IDs dos itens. Receitas e ritmo ainda precisam de validação em sobrevivência.
- **Um modo único:** todo mundo joga com o mesmo balanceamento completo: manutenção a partir do LV, vapor por tubulações, as mesmas receitas, quests e recompensas para todos.
- **Espaço no HV:** construa um foguete no Rocket Assembler e um conjunto de órgãos (portado do GregTech Odyssey) para sobreviver à Lua.

## Como jogar

Baixe a build mais recente em [Releases](https://github.com/Type-Omega/TypeOmega/releases):

| Arquivo | Para que usar |
| --- | --- |
| `GregTech-Infinity-Ascension-<version>.zip` | **Cliente.** Importe no Prism Launcher (*Add Instance → Import*), no app do CurseForge ou no ATLauncher. |
| `GregTech-Infinity-Ascension-server-<version>.zip` | **Servidor dedicado.** Descompacte, execute `install.sh` / `install.bat`, veja `README-SERVER.md`. |
| `GregTech-Infinity-Ascension-<version>.mrpack` | **Android** (launcher Amethyst). Veja o [guia mobile](docs/MOBILE.md). |

**Um pack para toda versão do Java.** Java 17 é o mínimo (o padrão do app do CurseForge funciona como está); **Java 25 é recomendado**, e qualquer Java 21 ou superior funciona. Os mods são os mesmos em todas as versões, apenas os argumentos do Java mudam (veja [Java e memória](#java-e-memória)). No Prism Launcher: *Edit Instance → Settings → Java*, escolha a instalação do Java e defina a memória lá. Java 26 e 27 não são versões de suporte longo; prefira o 25.

O pack já traz o resource pack **CozyUI+** ativado por padrão e os shaders **Complementary Reimagined** (escolha em *Video Settings → Shader Packs*; Euphoria Patches são aplicados automaticamente por cima).

### Canais de release

| Canal | Tag | O que esperar |
| --- | --- | --- |
| dev | `X.Y.Z-dev-N` | Snapshot para a equipe e testadores. |
| pre | `X.Y.Z-pre-N` | Recursos completos para a versão e em fase de testes. |
| alpha | `X.Y.Z-alpha[-N]` | Primeiro teste público da versão. |
| beta | `X.Y.Z-beta[-N]` | **Estável** para a versão. |

Uma versão avança dev → pre → alpha → beta. Apenas duas releases são mantidas por vez: o beta mais recente e o dev/pre/alpha mais recente (uma nova substitui a anterior do seu grupo). Toda alteração na `main` também é compilada pelo CI como um artefato de workflow para download. Sempre informe a versão exata ao relatar um bug.

### Outras formas de instalar

- **packwiz-installer:** aponte o [packwiz-installer](https://packwiz.infra.link/tutorials/installing/packwiz-installer/) para o `pack.toml` deste repo (URL raw ou um clone local) para instalar e atualizar automaticamente uma instância.
- **Exportar por conta própria:** instale o [packwiz](https://github.com/packwiz/packwiz), clone o repo e execute `packwiz curseforge export`.
- **Nix (flake):** veja [Compilando com Nix](#compilando-com-nix).

### Compilando com Nix

O repo é um Nix flake (flakes precisam estar habilitados: `experimental-features = nix-command flakes`). Nada é baixado em tempo de build além das entradas do flake, porque os zips referenciam os mods em vez de empacotá-los.

```sh
git clone https://github.com/Type-Omega/TypeOmega.git
cd GregTech-Infinity-Ascension

nix build .#curseforge          # client zip  -> result/GregTech-Infinity-Ascension-<version>.zip
nix build .#server -o server    # server zip  -> server/GregTech-Infinity-Ascension-server-<version>.zip
nix develop                     # shell with packwiz, Python 3, JDK 17 and yq for working on the pack
```

`nix build .` é o mesmo que `.#curseforge`. Cada build deixa um symlink `result` (ou o nome passado com `-o`) para a Nix store; copie o zip de lá antes de mudar qualquer coisa, pois o próximo build substitui o link.

- **Cliente:** no Prism Launcher escolha *Add Instance → Import* e selecione o zip (ou arraste-o para a janela). O app do CurseForge e o ATLauncher importam o mesmo zip. Os mods são baixados na primeira importação.
- **Servidor:** descompacte em uma pasta vazia, execute `install.sh` (Linux/macOS) ou `install.bat` (Windows), e siga `README-SERVER.md`.

A versão vem de `pack.toml`. Você também pode executar os mesmos passos sem Nix: `python3 tools/release.py curseforge OUT` ou `python3 tools/release.py server OUT`, com o packwiz no seu `PATH`.

### Restaurando um backup

O FTB Backups 2 salva o mundo a cada 30 minutos (os últimos 5 são mantidos) como zips na pasta `backups/` da instância ou servidor. Para voltar a um deles, feche o jogo (ou pare o servidor) e execute, a partir dessa mesma pasta:

- **Windows:** clique duas vezes em `restore-backup.bat`.
- **Linux/macOS:** `./restore-backup.sh` (execute `chmod +x restore-backup.sh` uma vez se não for executável).

O script lista os backups do mais novo para o mais antigo, verifica o zip escolhido contra o checksum registrado pelo FTB Backups e restaura o mundo. O mundo atual nunca é apagado: ele é renomeado para `<world>.before-restore-<date>`, então você pode desfazer trocando as pastas de volta. Você pode passar um zip diretamente: `./restore-backup.sh backups/2026-10-11_2-0-0.zip`.

### Java e memória

Medido no benchmark da fábrica de referência (~3.650 máquinas funcionando, 5 execuções cada, `tools/perf_bench.py`): ticks do servidor levaram 45 ms no Java 25, 49 ms no Java 21 e 53 ms no Java 17 (G1, 8 GB). No cliente, o ZGC removeu os engasgos de garbage collection (pior pausa 173 ms com G1, 0,1 ms com ZGC), mas precisa de folga: com 4 GB foi pior que o G1. O Shenandoah cabe em 4 GB: no benchmark da fábrica no servidor com 4 GB (Java 21, 3 execuções de 10 minutos) ele manteve o tempo de tick do G1 (57 ms vs 56,5 ms) e reduziu a maior pausa de garbage collection de 83 ms para 1,1 ms, enquanto o ZGC foi 6 ms por tick mais lento e usou 270 MB a mais de heap. O cliente ainda não foi medido com Shenandoah.

| Configuração | Argumentos do Java |
| --- | --- |
| Cliente, Java 17 | `-XX:+UseG1GC` com 6 GB ou mais (os padrões abaixo são suficientes) |
| Cliente, Java 21 ou superior, 8 GB ou mais para o jogo | `-XX:+UseZGC -XX:+ZGenerational` (Java 21-22; no 23+ apenas `-XX:+UseZGC`) |
| Cliente, Java 17 ou superior, menos de 8 GB | `-XX:+UseShenandoahGC` (builds Temurin, Zulu, Microsoft e OpenJDK Linux; o JDK da Oracle não possui, mantenha G1 lá) |
| Servidor, qualquer Java | `-Xms4G -Xmx8G -XX:+UseShenandoahGC`, ou G1 se seu Java não tiver Shenandoah (o instalador do servidor escolhe isso) |

Nota de profiling: o profiler do spark trava o jogo no Java 25; use Java Flight Recorder (`jcmd <pid> JFR.start`) lá.

#### Configurações recomendadas de memória no cliente (G1)

Medido no pack completo dentro de um mundo (4 GB de heap, 2 execuções cada, `tools/client_bench.py`): a memória do processo caiu de cerca de 6,0 GB para 4,4 GB com o mesmo live heap e sem OutOfMemory.

- Argumentos do Java: `-XX:G1PeriodicGCInterval=10000 -XX:MaxHeapFreeRatio=30 -XX:MinHeapFreeRatio=10` (o heap devolve memória não utilizada em vez de retê-la).
- Variável de ambiente (Prism: *Settings → Environment variables*): `MALLOC_ARENA_MAX=2` (cerca de 250 MB a menos de memória nativa).
- 4 GB de heap são suficientes; o pack também roda com 1,5 GB.

## Desenvolvimento

### Estrutura do repositório

| Caminho | O que é |
| --- | --- |
| `pack.toml`, `index.toml`, `mods/` | O pack do packwiz. Um `.pw.toml` por mod do CurseForge, mais os jars do TypeOmega Core e GTNA |
| `config/`, `defaultconfigs/`, `resourcepacks/` | Distribuídos com o pack (o livro de quests é gerado em `config/ftbquests`) |
| `quests-src/` | Fontes do livro de quests (TOML) e dados dos fluxogramas de linhas de processamento |
| `manifest/` | `full.lock.json` (mods com IDs do CurseForge e SHA-256), `client-only.txt`, dumps de receitas/itens para o verificador de quests |
| `tools/` | Scripts de build e QA |
| (sem `kubejs/`) | Todo o conteúdo fica em Java (TypeOmega Core, GTNA). O KubeJS não vem no pack, mas nada o bloqueia: instale por conta própria para modificar o pack |
| `docs/` | Documentação pública: planos de tier e fluxogramas |
| `.github/` | CI (pacote + verificações), instalador de servidor, templates de issues |

### Mods

`manifest/full.lock.json` é a fonte da verdade, e `mods/` é gerado a partir dele:

```sh
python3 tools/pack.py lock          # resolve mods + required dependencies into the lock
python3 tools/pack.py fetch         # download them into the cache and check SHA-256
python3 tools/packwiz_sync.py       # write mods/*.pw.toml, copy the local jars, packwiz refresh
python3 tools/packwiz_sync.py --check
```

Um mod que o servidor dedicado não consegue carregar vai em `manifest/client-only.txt` (`tools/server_smoke.py` lista eles). TypeOmega Core e GTNA são builds locais; defina `TYPEOMEGA_JAR` / `GTNA_JAR` se seus jars estiverem em outro lugar.

### Configs e quests

- Edite arquivos em `config/` ou `defaultconfigs/`, depois execute `packwiz refresh`.
- Quests: mantenha os JSONs Slate, `quests-src/` e as traduções alinhados. Rode `packwiz refresh` e `python3 tools/qa_slate_dev.py`; o exportador legado não regenera Slate.

### Outras ferramentas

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

- `check.yml` roda em todo push e PR. Ele verifica o índice Packwiz, o grafo Slate distribuído, as chaves dos idiomas e a entrada do livro; não substitui jogar em sobrevivência.
- `package.yml` compila os zips de cliente e servidor:
  - todo push na `main` atualiza a release `nightly`;
  - executá-lo manualmente com uma tag (ex. `0.1.0-dev-1`) cria aquela release.

## Contribuindo

Feedback de playtest é o mais útil no momento. Veja [CONTRIBUTING.md](CONTRIBUTING.md).

## Licença

- Estrutura do pack, configs, scripts, texturas originais e traduções: **CC BY-NC-SA 4.0** ([LICENSE.txt](LICENSE.txt)).
- Textos das quests: todos os direitos reservados salvo indicação em contrário.
- Código do TypeOmega Core: LGPL-3.0, em seu próprio repositório.
- Mods de terceiros mantêm suas próprias licenças; veja [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
