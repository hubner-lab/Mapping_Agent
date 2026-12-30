#!/usr/bin/env bash
# Step trim: fastp adapter trimming and read QC, one job per sample (all its lanes, kept separate so that
# each lane gets its own read group). Reads come from reads.tsv (mapa reads) or from RAW_PUB/SAMPLE (fetch).
# fastp: adapter detection for pairs, poly-G tails, default quality filter, pairs shorter than MIN_READ_LEN dropped.
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"; source "$PIPE/lib/docker.sh"; source "$PIPE/lib/driver.sh"
STEP=trim; NJOBS=$TRIM_JOBS

lanes_of() {   # SAMPLE: lane <TAB> r1 <TAB> r2
    local r1 r2 s=$1
    [[ -s $READS_TSV ]] && awk -F'\t' -v s="$s" '$1 == s { print $2 "\t" $3 "\t" $4 }' "$READS_TSV"
    for r1 in "RAW_PUB/$s/${s}"_*_1.fq; do
        [[ -s $r1 ]] || continue
        r2=${r1%_1.fq}_2.fq
        printf '%s\t%s\t%s\n' "$(basename "${r1%_1.fq}")" "$PROJECT/$r1" "$PROJECT/$r2"
    done
}
trimmed()  { [[ -f "TRIMMED/$1/.complete" ]]; }
gate() {
    require_free "$MIN_FREE_GB" trimming
    samples > /dev/null
}
todo() { local s; for s in $(samples); do trimmed "$s" || bam_ok "$s" || echo "$s"; done; }
job() {
    local s=$1 lane r1 r2 d c n=0 cpu=$TRIM_CPU
    (( cpu <= 16 )) || cpu=16            # more fastp threads make it crawl
    mkdir -p "TRIMMED/$s"
    while IFS=$'\t' read -r lane r1 r2; do
        [[ -s $r1 && -s $r2 ]] || die "$s: read files missing: $r1 $r2"
        d=$(dirname "$r1")
        [[ $(dirname "$r2") == "$d" ]] || die "$s: R1 and R2 are in different folders"
        log "fastp $s / $lane"
        rm -f "TEMP/partial/$lane"_[12].fq.gz
        c_name c "fastp_$lane"
        run_wait dock "$c" --cpus="$cpu" -v "$d:/raw:ro" "$FASTP_IMAGE" fastp \
            -i "/raw/$(basename "$r1")" -I "/raw/$(basename "$r2")" \
            -o "/data/TEMP/partial/${lane}_1.fq.gz" -O "/data/TEMP/partial/${lane}_2.fq.gz" \
            --detect_adapter_for_pe --trim_poly_g --length_required "$MIN_READ_LEN" --thread "$cpu" \
            --html "/data/TRIMMED/$s/$lane.fastp.html" --json "/data/TRIMMED/$s/$lane.fastp.json"
        mv -f "TEMP/partial/${lane}_2.fq.gz" "TRIMMED/$s/"
        mv -f "TEMP/partial/${lane}_1.fq.gz" "TRIMMED/$s/"
        n=$((n + 1))
    done < <(lanes_of "$s")
    (( n > 0 )) || die "$s: no reads listed in $READS_TSV. Run: mapa reads"
    touch "TRIMMED/$s/.complete"
    log "done $s, $n lane(s)"
}
check() {
    local s bad=0 n=0
    for s in $(samples); do
        n=$((n + 1))
        trimmed "$s" || bam_ok "$s" || { echo "not trimmed: $s"; bad=$((bad + 1)); }
    done
    (( bad == 0 )) || { echo "$bad of $n samples missing"; return 1; }
    python3 "$PIPE/tools/reads_qc.py" --out reports/reads_qc.tsv || true
    mark_ok trim "$n samples trimmed; table reports/reads_qc.tsv"
}
step_main "$@"
