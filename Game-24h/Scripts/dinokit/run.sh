#!/bin/bash
# run a stage, wait and repeat when the shared machine is out of memory:  run.sh <log> <slot|cpu|-> <script> args...
#   slot = gpu/blender through Tools/slot.py; cpu = torch on the processor (DINO_CPU=1), also through slot.py; - = nothing
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 PYTHONWARNINGS=ignore PYTHONUNBUFFERED=1
cd "$(dirname "$0")/../.."; log="$1"; slot="$2"; shift 2; : > "$log"
for t in 1 2 3 4 5 6; do
  case "$slot" in
    -) python "$@" >> "$log" 2>&1; r=$?;;
    cpu) DINO_CPU=1 python Tools/slot.py cpu -- python "$@" >> "$log" 2>&1; r=$?;;
    *) python Tools/slot.py "$slot" -- python "$@" >> "$log" 2>&1; r=$?;;
  esac
  [ $r = 0 ] && exit 0
  tail -30 "$log" | grep -qi "MemoryError\|out of memory\|alloc\|paging file\|1455" || exit $r
  echo "[run] memory, again ($t)" >> "$log"; sleep $((15 * t))
done
exit 1
