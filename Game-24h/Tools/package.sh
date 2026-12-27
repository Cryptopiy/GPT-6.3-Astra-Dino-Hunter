#!/bin/bash
# Cook and package the game into Build/Windows. Tools/package.sh [Development|Shipping] [--sb name] [--nobuild]
# Compiling holds the shared `build` slot only while it compiles; cooking runs in its own slot.
cd "$(dirname "$0")/.." ; ROOT="$(cygpath -m "$PWD")"; CFG=${1:-Development}; P="$ROOT"; OUT="$ROOT/Build"; SB=""
[ "$2" = "--sb" ] && SB="$3" && P="$ROOT/Work/sb/$3" && OUT="$ROOT/Work/pkg_$3"
export MSYS_NO_PATHCONV=1 uebp_LogFolder="$ROOT/Work/uat_logs"; mkdir -p "$uebp_LogFolder"
if [[ " $* " != *" --nobuild "* ]]; then
  bash Tools/build.sh --direct || exit 1
  python Tools/slot.py build -- "C:/Program Files/Epic Games/UE_5.8/Engine/Binaries/DotNET/UnrealBuildTool/UnrealBuildTool.exe" DinoHunter Win64 $CFG "-Project=$P/DinoHunter.uproject" -WaitMutex > "$ROOT/Work/build_game_$CFG.log" 2>&1 || { grep -E "error" "$ROOT/Work/build_game_$CFG.log" | head -20; echo "game target failed"; exit 1; }
fi
"C:/Program Files/Epic Games/UE_5.8/Engine/Binaries/DotNET/AutomationTool/AutomationTool.exe" -noCompile -WaitForUATMutex BuildCookRun "-project=$P/DinoHunter.uproject" -noP4 -platform=Win64 -clientconfig=$CFG \
  -skipbuild -cook -stage -pak -iostore -compressed -nodebuginfo -archive "-archivedirectory=$OUT" -unattended -utf8output -NoSubmit \
  "-AdditionalCookerOptions=-DDC=InstalledNoZenLocalFallback -LocalDataCachePath=\"$ROOT/DDC\"" > "$ROOT/Work/package.log" 2>&1
RC=$?
grep -E "Error:|ERROR|error C|Fatal|BUILD SUCCESSFUL|BUILD FAILED|AutomationTool exiting|Cook completed|packages cooked" "$ROOT/Work/package.log" | sort | uniq -c | sort -rn | head -30
echo "exit $RC"; ls -la "$OUT/Windows" 2>/dev/null; du -sh "$OUT/Windows" 2>/dev/null
exit $RC
