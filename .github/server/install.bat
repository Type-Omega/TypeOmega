@echo off
rem Type Omega server installer: installs Forge and downloads the CurseForge mods of this release.
rem Needs Java 17+. Run it once from this folder.
setlocal
cd /d "%~dp0"
for /f "tokens=1,2 delims==" %%a in (typeomega-installer\versions.txt) do set "TYPEOMEGA_%%a=%%b"
set "FORGE=%TYPEOMEGA_minecraft%-%TYPEOMEGA_forge%"
set "FORGE_JAR=typeomega-installer\forge-%FORGE%-installer.jar"
set "BOOT_JAR=typeomega-installer\packwiz-installer-bootstrap.jar"

if not exist "%FORGE_JAR%" powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://maven.minecraftforge.net/net/minecraftforge/forge/%FORGE%/forge-%FORGE%-installer.jar' -OutFile '%FORGE_JAR%'"
if not exist "%BOOT_JAR%" powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://github.com/packwiz/packwiz-installer-bootstrap/releases/download/v0.0.3/packwiz-installer-bootstrap.jar' -OutFile '%BOOT_JAR%'"
powershell -NoProfile -Command "if ((Get-FileHash '%FORGE_JAR%').Hash -ne '75CFCB11F60CC641DC83757C1357C08C9BDBA255EC529FEB115C5E89A59CF75A') { Write-Error 'Forge installer hash mismatch'; exit 1 }" || exit /b 1
powershell -NoProfile -Command "if ((Get-FileHash '%BOOT_JAR%').Hash -ne 'A8FBB24DC604278E97F4688E82D3D91A318B98EFC08D5DBFCBCBCAB6443D116C') { Write-Error 'packwiz-installer-bootstrap hash mismatch'; exit 1 }" || exit /b 1

if not exist run.bat java -jar "%FORGE_JAR%" --installServer
java -jar "%BOOT_JAR%" -g -s server "typeomega-installer\pack\pack.toml"

rem Java 17 is the minimum, 25 is recommended (D-459). G1 is the server collector on every version.
set "JAVA_MAJOR=0"
for /f "tokens=2 delims==" %%v in ('java -XshowSettings:properties -version 2^>^&1 ^| findstr /c:"java.specification.version"') do set "JAVA_MAJOR=%%v"
set "JAVA_MAJOR=%JAVA_MAJOR: =%"
if %JAVA_MAJOR% LSS 25 echo Note: Java %JAVA_MAJOR% found. It works; Java 25 runs this pack's server about 7-15%% faster.
rem Default memory flags, only when user_jvm_args.txt has no active line yet (never overwrites your settings).
rem Shenandoah (D-531): same MSPT as G1 at 4 GB, 1 ms GC pauses instead of 83 ms; Oracle's JDK lacks it, so fall back to G1.
set "GC_FLAG=-XX:+UseG1GC"
java -XX:+UseShenandoahGC -version >nul 2>&1 && set "GC_FLAG=-XX:+UseShenandoahGC"
findstr /r /v /c:"^#" /c:"^$" user_jvm_args.txt >nul 2>&1 || (
    echo -Xms4G
    echo -Xmx8G
    echo %GC_FLAG%
) >> user_jvm_args.txt
echo Done. Accept the EULA (eula.txt) and start the server with run.bat
