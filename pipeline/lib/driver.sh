# shellcheck shell=bash
# driver.sh - what every step has in common. A step script sets STEP and NJOBS (jobs side by side),
# defines four functions, and ends with: step_main "$@"
#   gate     refuse to start when its inputs are not complete (runs in the terminal, before anything starts)
#   todo     print one line per job whose output is still missing (tab-separated arguments)
#   job      do one job; write to TEMP/partial first, move into place only on success
#   check    verify every output; mark_ok when complete, else list what is wrong and return 1
#   finish   optional: combine the job outputs (runs after all jobs succeeded, before check)
# Every step can be re-run at any time: finished outputs are skipped.

_DRIVE_ID=""; _DRIVE_MEM=""; _DRIVE_PAR=""
_drive_cleanup() {
    local rc=$?
    trap '' INT TERM
    if [[ -n $_DRIVE_ID ]]; then
        rm -f "state/$_DRIVE_ID.running"
        (( rc == 0 )) || echo "$(date '+%F %T') exit $rc" > "state/$_DRIVE_ID.failed"
    fi
    [[ -z $_DRIVE_MEM ]] || kill "$_DRIVE_MEM" 2>/dev/null || true
    if [[ -n $_DRIVE_PAR ]] && kill -TERM "$_DRIVE_PAR" 2>/dev/null; then      # parallel: start no new jobs
        local p i
        for p in $(ps -eo pid=,ppid= | awk -v r="$_DRIVE_PAR" '$2 == r { print $1 }'); do
            kill -TERM "$p" 2>/dev/null || true                                 # the running jobs: each kills its container
        done
        for i in $(seq 60); do kill -0 "$_DRIVE_PAR" 2>/dev/null || break; sleep 0.5; done
        kill -KILL "$_DRIVE_PAR" 2>/dev/null || true
    fi
    if declare -F _mapa_cleanup >/dev/null; then _mapa_cleanup; fi
}

finish() { :; }
pilot_filter() { if [[ ${MAPA_PILOT:-no} == yes ]]; then sed -n '1p'; else cat; fi; }

drive() {
    local id logdir jobs n nj halt stamp i rc=0
    id=$(state_id "$STEP"); stamp=$(date +%Y%m%d-%H%M%S)
    logdir="logs/$id"; mkdir -p "$logdir"
    if [[ -s "state/$id.running" ]]; then
        i=$(cut -d' ' -f1 "state/$id.running")      # after a server restart the number may belong to another program
        if kill -0 "$i" 2>/dev/null && grep -qa pipeline/ "/proc/$i/cmdline" 2>/dev/null; then
            die "$id is already running (pid $i). Look: mapa status"
        fi
    fi
    trap _drive_cleanup EXIT; trap 'exit 130' INT; trap 'exit 143' TERM
    _DRIVE_ID=$id
    echo "$$ $(date +%s) $stamp" > "state/$id.running"
    rm -f "state/$id.failed"

    jobs="$logdir/jobs.$stamp.tsv"
    todo | pilot_filter > "$jobs"
    n=$(grep -c . "$jobs" || true)
    if (( n == 0 )); then log "$id: nothing left to do"; finish; check; return; fi
    nj=$(( NJOBS < n ? NJOBS : n ))
    echo "$nj" > "$logdir/parallel_jobs"
    # Stop early when jobs keep failing, but only if many are still waiting: stopping saves nothing
    # when all of them are already running (Lupinus run4).
    halt=never; (( n > 2 * nj )) && halt=soon,fail=5
    log "$id: $n job(s), $nj at a time. To change that while it runs: echo N > $logdir/parallel_jobs"
    host_tools parallel
    bash "$PIPE/tools/memwatch.sh" "$logdir/memory.$stamp.tsv" "${MAPA_TAG:-mapa_none}" & _DRIVE_MEM=$!

    export MAPA_JOBS="$jobs" MAPA_LOGDIR="$logdir"
    parallel --tmpdir "$TMPDIR" -j "$logdir/parallel_jobs" --halt "$halt" \
        --joblog "$logdir/joblog.$stamp.tsv" -a "$jobs" "bash '$MAPA_STEP_FILE' jobline {#}" & _DRIVE_PAR=$!
    wait "$_DRIVE_PAR" || rc=$?
    _DRIVE_PAR=""
    kill "$_DRIVE_MEM" 2>/dev/null || true; _DRIVE_MEM=""
    python3 "$PIPE/tools/peak_memory.py" "$logdir/memory.$stamp.tsv" > "$logdir/peak_memory.$stamp.txt" 2>/dev/null || true

    awk -F'\t' 'NR > 1 && ($7 != 0 || $8 != 0) { print $1 }' "$logdir/joblog.$stamp.tsv" | while read -r i; do
        echo "--- failed: $(sed -n "${i}p" "$jobs" | tr '\t' ' ')"
        tail -n 3 "$(job_log "$i")" 2>/dev/null || true
    done > "$logdir/failed.$stamp.txt"
    if [[ -s "$logdir/failed.$stamp.txt" ]]; then
        cat "$logdir/failed.$stamp.txt"
        if grep -q 'OUT OF MEMORY' "$logdir/failed.$stamp.txt"; then
            log "$id: out of memory. Fewer jobs with a bigger container, e.g. genotype: --set GT_MEM=$(( GT_MEM * 3 / 2 )) --set GT_JOBS=$(( GT_JOBS * 2 / 3 > 0 ? GT_JOBS * 2 / 3 : 1 ))"
        fi
        log "$id: some jobs FAILED (list: $logdir/failed.$stamp.txt). Finished outputs are kept; run the step again for the rest."
        exit 1
    fi
    (( rc == 0 )) || { log "$id: stopped, parallel ended with exit $rc"; exit 1; }
    if [[ ${MAPA_PILOT:-no} == yes ]]; then
        log "$id: pilot finished in $(awk -F'\t' 'NR == 2 { printf "%.1f min", $4 / 60 }' "$logdir/joblog.$stamp.tsv"). Peak memory:"
        cat "$logdir/peak_memory.$stamp.txt"
        return 0
    fi
    finish
    check
}

job_args() { sed -n "$1p" "$MAPA_JOBS"; }                                       # JOB_NUMBER
job_log()  { echo "$MAPA_LOGDIR/$(job_args "$1" | tr -c 'A-Za-z0-9._\n-' '.').log"; }

step_main() {
    MAPA_STEP_FILE="$(cd "$(dirname "$0")" && pwd -P)/$(basename "$0")"
    local what=${1:-run} args; shift || true
    case "$what" in
        gate)    gate ;;
        todo)    todo ;;
        job)     job "$@" ;;
        jobline) args=(); IFS=$'\t' read -r -a args < <(job_args "$1")
                 exec > "$(job_log "$1")" 2>&1
                 space_ok "$STEP" || exit 3
                 job "${args[@]}" ;;
        check)   check ;;
        run)     gate; drive ;;
        *) die "unknown action $what" ;;
    esac
}

# bgzf_ok FILES...: every file must end with the empty BGZF block that marks a complete .gz or .bam
bgzf_ok() { python3 "$PIPE/tools/bgzf_check.py" "$@"; }
