#!/bin/bash
# bash Scripts/ground/ued.sh <script> <json args> : editor job of sandbox gnd, tried again while memory is short or a file is held open by a running game
cd "$(dirname "$0")/../.."; export MSYS_NO_PATHCONV=1
for i in $(seq 1 12); do python Tools/ued.py --sb gnd run $1 --timeout 1700 --args "$2" > Work/ground/ued.log 2>&1; grep -q "Not enough\|could not save" Work/ground/ued.log || break; sleep 20; done
tail -${3:-5} Work/ground/ued.log
