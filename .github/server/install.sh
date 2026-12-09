#!/usr/bin/env bash
# Type Omega server installer: installs Forge and downloads the CurseForge mods of this release.
# Needs Java 17+ and curl. Run it once from this folder; run it again after replacing typeomega-installer/ to update mods.
set -euo pipefail
cd "$(dirname "$0")"
source <(sed 's/^/TYPEOMEGA_/' typeomega-installer/versions.txt)

FORGE="${TYPEOMEGA_minecraft}-${TYPEOMEGA_forge}"
FORGE_JAR="typeomega-installer/forge-${FORGE}-installer.jar"
FORGE_SHA256="75cfcb11f60cc641dc83757c1357c08c9bdba255ec529feb115c5e89a59cf75a"
BOOT_JAR="typeomega-installer/packwiz-installer-bootstrap.jar"
BOOT_SHA256="a8fbb24dc604278e97f4688e82d3d91a318b98efc08d5dbfcbcbcab6443d116c"

fetch() { # url file sha256
    if [ ! -f "$2" ] || ! echo "$3  $2" | sha256sum -c --status -; then
        curl -fL --retry 3 -o "$2" "$1"
        echo "$3  $2" | sha256sum -c -
    fi
}

fetch "https://maven.minecraftforge.net/net/minecraftforge/forge/${FORGE}/forge-${FORGE}-installer.jar" "$FORGE_JAR" "$FORGE_SHA256"
fetch "https://github.com/packwiz/packwiz-installer-bootstrap/releases/download/v0.0.3/packwiz-installer-bootstrap.jar" "$BOOT_JAR" "$BOOT_SHA256"

if [ ! -f run.sh ]; then
    java -jar "$FORGE_JAR" --installServer
fi
java -jar "$BOOT_JAR" -g -s server "typeomega-installer/pack/pack.toml"

# Java version: 17 is the minimum, 25 is recommended (D-459: 45 ms/t on Java 25 vs 49 on 21 and 53 on 17 in the
# reference factory benchmark).
# EN: Shenandoah (D-531): same MSPT as G1 at 4 GB, longest GC pause 1 ms instead of 83 ms. Oracle's JDK lacks it, so fall back to G1.
# PT: Shenandoah (D-531): mesmo MSPT do G1 com 4 GB, pior pausa de 1 ms em vez de 83 ms. O JDK da Oracle não tem, então cai para o G1.
# ZH: Shenandoah (D-531)：4 GB 下 MSPT 与 G1 相同，最长 GC 停顿 1 ms（G1 为 83 ms）。Oracle JDK 不含它，故回退到 G1。
JAVA_MAJOR="$(java -XshowSettings:properties -version 2>&1 | sed -n 's/^ *java.specification.version = //p')"
if [ "${JAVA_MAJOR:-0}" -lt 25 ]; then
    echo "Note: Java ${JAVA_MAJOR:-?} found. It works; Java 25 runs this pack's server about 7-15% faster."
fi
# Default memory flags, only when user_jvm_args.txt has no active line yet (never overwrites your settings).
if ! grep -qv '^[[:space:]]*\(#\|$\)' user_jvm_args.txt 2>/dev/null; then
    GC_FLAG="-XX:+UseG1GC"
    java -XX:+UseShenandoahGC -version >/dev/null 2>&1 && GC_FLAG="-XX:+UseShenandoahGC"
    printf '%s\n' "-Xms4G" "-Xmx8G" "$GC_FLAG" >> user_jvm_args.txt
fi
echo "Done. Accept the EULA (eula.txt) and start the server with ./run.sh"
