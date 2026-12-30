#!/usr/bin/env bash
# auto.sh [--until STEP] [--accept-flags]: run the steps one after the other, each only when the one before was
# checked complete. Stops at the first failure, and wherever a person has to decide:
#   after align       when a BAM is flagged (Hi-C, contamination, wrong species ...)
#   after sitestats   the filter thresholds are chosen from the plots, never automatically
# GenotypeGVCFs starts with a pilot of the longest range, because that is where the memory runs out.
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"
UNTIL=finalqc; ACCEPT=no
while (( $# )); do
    case "$1" in --until) UNTIL=$2; shift 2 ;; --accept-flags) ACCEPT=yes; shift ;; *) die "unknown option $1" ;; esac
done
rm -f state/auto.failed
trap 'rc=$?; rm -f state/auto.running; (( rc == 0 )) || echo "$(date "+%F %T") exit $rc" > state/auto.failed' EXIT; trap 'kill "$(jobs -p)" 2>/dev/null; wait; exit 143' TERM INT
echo "$$ $(date +%s) auto" > state/auto.running

stop_for_person() { log "AUTO STOPS HERE: a person decides. $*"; exit 0; }
current() {  # is STEP checked complete for the present inputs?
    local id; id=$(state_id "$1")
    [[ -s "state/$id.ok" && $(sed -n 's/^fingerprint=//p' "state/$id.ok") == $(fp_of_step "$1") ]]
}
[[ -z ${CALLSET:-} ]] || callset_vars
first=(index ranges)
if [[ -s ${MANIFEST:-} ]]; then first+=(persample); else first+=(trim align); fi
joint=(); [[ -z ${CALLSET:-} ]] || joint=(import genotype sampleqc sitestats filter finalqc)
for s in "${first[@]}" hc reblock "${joint[@]}"; do
    if [[ $s == persample ]]; then done_name=align; else done_name=$s; fi
    if [[ $s == filter && ! -s "$CS/filter_params.env" ]]; then
        stop_for_person "Look at $CS/stats/filter_metrics.png and .txt, and at $CS/qc/sample_qc.tsv. Then: mapa thresholds --callset $CALLSET QD_MIN=.. MQ_MIN=.. FS_MAX=.. QUAL_MIN=.. SOR_MAX=.. MQRS_MIN=.. and start auto again"
    fi
    if ! current "$done_name"; then
        log "AUTO $s"
        if [[ $s == genotype ]]; then MAPA_PILOT=yes bash "$PIPE/steps/$s.sh" run & wait $!; fi
        bash "$PIPE/steps/$s.sh" run & wait $! || die "auto stopped at $s (mapa log $s)"
    fi
    if [[ $done_name == align && $ACCEPT == no ]] && grep -q FLAG reports/bam_qc.tsv 2>/dev/null; then
        stop_for_person "flagged BAMs in reports/bam_qc.tsv. Take a sample out of $SAMPLES, or continue with: mapa auto --accept-flags"
    fi
    [[ $done_name != "$UNTIL" ]] || break
done
[[ -n ${CALLSET:-} ]] || log "no call set given: the joint steps need --callset NAME"
log "AUTO finished"
