#!/bin/bash
# Stops the processes started by start.sh.
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
found=0
for f in .run/*.pid; do
    [ -f "$f" ] || continue
    kill "$(cat "$f")" 2>/dev/null && found=1
    rm -f "$f"
done
[ $found = 1 ] && echo "AEGIS stopped." || echo "AEGIS is not running."
