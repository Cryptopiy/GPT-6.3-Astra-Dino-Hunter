#!/bin/sh
# sh Assets/rifle/view.sh set name...   clay view of the finished meshes in Blender, waits for memory on the shared machine
cd "$(dirname "$0")/../.." || exit 1
python Assets/rifle/shots.py "$1" >/dev/null || exit 1
set_=$1; shift
for i in 1 2 3 4 5 6 7 8; do
  python Tools/guard.py 1.6 -- blender.exe -b --factory-startup --python Assets/rifle/bl_view.py -- _scratch/rifle_model/$set_.json _scratch/rifle_model/bl_ "$@" > _scratch/rifle_model/bl.log 2>&1
  grep -q "Saved" _scratch/rifle_model/bl.log && break
  sleep 12
done
grep -c "Saved" _scratch/rifle_model/bl.log
