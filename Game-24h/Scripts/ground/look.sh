#!/bin/bash
# bash Scripts/ground/look.sh <views.json> <n> <out prefix> [season=Summer] [hour=8] [res=1280x720] [extra...]   one game run, n still views (Scripts/ground/campath.py)
cd "$(dirname "$0")/../.."; export MSYS_NO_PATHCONV=1
V=$1; N=$2; O=$3; S=${4:-Summer}; H=${5:-8}; R=${6:-1280x720}; shift 6
python Scripts/ground/game.py --sb gnd -- -Scene=World -Place=OldForest -Hour=$H -Season=$S -Weather=Clear -Seed=7 -HUD=0 -Res=$R -Warmup=${WARM:-4} -Camera=Free -CamPath=$V -ShotEvery=2.5 -Seconds=$(python -c "print($N*2.5-1.5)") -Shot=$O.png "$@" 2>&1 | tail -${TAIL:-6}
