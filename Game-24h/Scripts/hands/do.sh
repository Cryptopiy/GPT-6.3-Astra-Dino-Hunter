#!/bin/bash
# do.sh name step [step ...]: give steps to the light worker (started when needed) and wait for the log (max 9 minutes per call)
n=$1; shift; mkdir -p Work/hands/q; rm -f Work/hands/q/$n.log; printf '%s\n' "$@" > Work/hands/q/$n.tmp; mv Work/hands/q/$n.tmp Work/hands/q/$n.job
if ! kill -0 $(cat Work/hands/q/pid 2>/dev/null || echo 999999) 2>/dev/null; then nohup python -u Scripts/hands/worker.py > Work/hands/q/worker.out 2>&1 & echo $! > Work/hands/q/pid; fi
for i in $(seq 1 ${WAIT:-105}); do grep -q FINISHED Work/hands/q/$n.log 2>/dev/null && break; sleep 5; done; cat Work/hands/q/$n.log
