#!/bin/bash
# client of daemon.py, see there
cd "." 2>/dev/null; J=Work/anim/queue; id="$SECONDS$RANDOM$RANDOM"; echo "$@" > "$J/$id.job"
n=0
while [ ! -f "$J/$id.out" ]; do sleep 0.4; n=$((n+1)); if [ $n -gt 1200 ]; then echo "no answer from daemon.py"; exit 1; fi; done
while IFS= read -r l; do echo "$l"; done < "$J/$id.out"; : > "$J/$id.old"
