#!/usr/bin/env bash
# Step align: bwa-mem2 | samtools sort per lane, MarkDuplicates over the lanes, index, flagstat, measured
# depth, and the coverage cap. One job per sample. BAM/SAMPLE.bam appears only when all of it succeeded.
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"; source "$PIPE/lib/docker.sh"; source "$PIPE/lib/driver.sh"
STEP=align; NJOBS=$ALIGN_JOBS

gate() { need_step index; require_free "$MIN_FREE_GB" alignment; }
todo() { local s; for s in $(samples); do bam_ok "$s" || echo "$s"; done; }

align_lane() {   # C_BWA C_SORT R1 R2 READGROUP OUT: the SAM stream only ever goes through the pipe
    dock "$1" "$BWAMEM2_IMAGE" bwa-mem2 mem -t "$ALIGN_CPU" -R "$5" "/data/$REF" "/data/$3" "/data/$4" \
        | dock_in "$2" "$SAMTOOLS_IMAGE" samtools sort -@ "$SORT_THREADS" -m "$SORT_MEM" -T /tmp/sort -o "/data/$6" -
}
library_of() {   # SAMPLE LANE: library name. Several runs of one accession must not share a library.
    local lb=""
    [[ -s $READS_TSV ]] && lb=$(awk -F'\t' -v s="$1" -v l="$2" '$1 == s && $2 == l { print $5 }' "$READS_TSV")
    if [[ -n $lb ]]; then echo "$lb"; elif [[ -s ${MANIFEST:-} ]]; then echo "$2"; else echo "$1"; fi
}
index_bam() {    # FILE: .csi when a chromosome is too long for .bai (GATK reads .bam.csi)
    local c flag=(-b); genome_huge && flag=(-c)
    rm -f "$1.bai" "$1.csi"
    c_name c "index_$(basename "$1")"
    run_wait dock "$c" "$SAMTOOLS_IMAGE" samtools index "${flag[@]}" -@ 8 "/data/$1"
}
job() {
    local s=$1 r1 r2 lane rg out part depth frac c c2 kept in=() files=()
    mkdir -p BAM/qc
    for r1 in "TRIMMED/$s"/*_1.fq.gz; do
        [[ -s $r1 ]] || die "$s: no trimmed reads (mapa run trim)"
        r2=${r1%_1.fq.gz}_2.fq.gz; lane=$(basename "${r1%_1.fq.gz}")
        [[ -s $r2 ]] || die "$s: $r2 missing"
        rg="@RG\\tID:$lane\\tSM:$s\\tLB:$(library_of "$s" "$lane")\\tPL:ILLUMINA\\tPU:$lane"
        out="TEMP/partial/$lane.sorted.bam"; rm -f "$out"
        log "align $s / $lane"
        c_name c "bwa_$lane"; c_name c2 "sort_$lane"
        run_wait align_lane "$c" "$c2" "$r1" "$r2" "$rg" "$out"
        in+=(-I "/data/$out"); files+=("$out")
    done
    part="TEMP/partial/$s.bam"; rm -f "$part"
    log "mark duplicates $s (${#files[@]} lane(s))"
    c_name c "markdup_$s"
    run_wait dock "$c" "$GATK_IMAGE" gatk --java-options "-Xmx${MARKDUP_MEM}g" MarkDuplicates "${in[@]}" \
        -O "/data/$part" -M "/data/BAM/qc/$s.dup_metrics.txt" --TMP_DIR /tmp
    rm -f "${files[@]}"
    index_bam "$part"
    c_name c "flagstat_$s"
    run_wait dock "$c" "$SAMTOOLS_IMAGE" samtools flagstat -@ 8 "/data/$part" > "BAM/qc/$s.flagstat.txt"

    # Measured depth on the chromosomes, duplicates excluded. (An estimate from flagstat ran ~30% high.)
    c_name c "coverage_$s"
    run_wait dock "$c" "$SAMTOOLS_IMAGE" samtools coverage "/data/$part" > "BAM/qc/$s.coverage.tsv"
    depth=$(awk -F'\t' -v m="$MIN_CHR_LEN" '!/^#/ && $3 >= m { l += $3; d += $3 * $7 } END { if (!l) exit 1; printf "%.2f", d / l }' \
        "BAM/qc/$s.coverage.tsv") || die "no sequence is longer than MIN_CHR_LEN=$MIN_CHR_LEN"
    kept=$depth
    if [[ $COVERAGE_CAP != none ]] && awk -v d="$depth" -v t="$COVERAGE_CAP" 'BEGIN { exit !(d > t * 1.1) }'; then
        frac=$(awk -v d="$depth" -v t="$COVERAGE_CAP" 'BEGIN { printf "%.4f", t / d }')
        log "$s: ${depth}x is above the cap of ${COVERAGE_CAP}x, keeping fraction $frac (seed 42, pairs stay together)"
        c_name c "cap_$s"
        run_wait dock "$c" "$SAMTOOLS_IMAGE" samtools view -@ 8 -b --subsample "$frac" --subsample-seed 42 \
            -o "/data/TEMP/partial/$s.capped.bam" "/data/$part"
        mv -f "TEMP/partial/$s.capped.bam" "$part"; index_bam "$part"
        kept=$COVERAGE_CAP
    fi
    printf 'sample\tmeasured_depth\tkept_depth\n%s\t%s\t%s\n' "$s" "$depth" "$kept" > "BAM/qc/$s.depth.tsv"

    bgzf_ok "$part"
    local x; for x in bai csi; do [[ -f "$part.$x" ]] && mv -f "$part.$x" "BAM/$s.bam.$x"; done
    mv -f "$part" "BAM/$s.bam"
    [[ $CLEAN_TRIMMED != yes ]] || rm -f "TRIMMED/$s"/*.fq.gz "TRIMMED/$s/.complete"
    log "done $s: ${depth}x measured, $(grep -m1 'mapped (' "BAM/qc/$s.flagstat.txt" | sed 's/.*(\([^:]*\).*/\1/')mapped"
}
check() {
    local s bad=0 n=0 files=()
    for s in $(samples); do
        n=$((n + 1))
        if bam_ok "$s"; then files+=("BAM/$s.bam"); else echo "no BAM: $s"; bad=$((bad + 1)); fi
    done
    (( bad == 0 )) || { echo "$bad of $n samples missing"; return 1; }
    bgzf_ok "${files[@]}" || return 1
    python3 "$PIPE/tools/bam_qc.py" --samples "$SAMPLES" --out reports/bam_qc.tsv
    mark_ok align "$n BAMs; table reports/bam_qc.tsv ($(grep -c 'FLAG' reports/bam_qc.tsv || true) sample(s) flagged)"
}
step_main "$@"
