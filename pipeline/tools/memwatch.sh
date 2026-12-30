#!/usr/bin/env bash
# memwatch.sh OUT TAG [SECONDS=20]: log the memory of this project's containers while a step runs.
# dmesg needs sudo on our server, so this log is how an out-of-memory kill is recognised afterwards.
out=$1; tag=$2; every=${3:-20}; n=0
while :; do
    t=$(date +%s)
    docker stats --no-stream --format '{{.Name}}\t{{.MemUsage}}' 2>/dev/null \
        | awk -v t="$t" -v g="^${tag}_" '$1 ~ g { print t "\t" $0 }' >> "$out"
    n=$((n + 1)); if (( n < 10 )); then sleep 3; else sleep "$every"; fi      # dense at the start, for short jobs
done
