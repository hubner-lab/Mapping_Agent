#!/usr/bin/env bash
# Step hc: HaplotypeCaller -ERC GVCF, one job per sample and range. No filtering at this stage.
# Ranges that end beyond 536,870,911 bp: GATK cannot write a .tbi there, so the index is made afterwards as
# .csi (HUGE_GVCF_MODE=csi), or the file is plain text with a GATK .idx (HUGE_GVCF_MODE=plain).
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"; source "$PIPE/lib/docker.sh"; source "$PIPE/lib/driver.sh"
source "$PIPE/lib/gvcf.sh"
STEP=hc; NJOBS=$HC_JOBS

gate() { need_step index; need_step ranges; need_step align; check_pins; require_free "$MIN_FREE_GB" HaplotypeCaller; }
todo() {   # longest range first, so the pilot (first job) is the hardest one
    local s r idx rr; mapfile -t rr < <(ranges_big_first)
    for r in "${rr[@]}"; do
        idx=$(gvcf_idx "$r")
        for s in $(samples); do has_pair "$(gvcf_file "$s" "$r")" "$idx" || printf '%s\t%s\n' "$s" "$r"; done
    done
}
job() {
    local s=$1 r=$2 out part idx c st=0 extra=()
    out=$(gvcf_file "$s" "$r"); idx=$(gvcf_idx "$r"); part="TEMP/partial/$(basename "$out")"
    bam_ok "$s" || die "$s: BAM/$s.bam missing or not indexed"
    mkdir -p GVCF; rm -f "$part" "$part".{tbi,csi,idx}
    [[ $idx == csi ]] && extra=(--create-output-variant-index false)
    log "HaplotypeCaller $s $r -> $out"
    c_name c "hc_${s}_$(label_of "$r")"
    run_wait dock "$c" --cpus="$HC_CPU" --memory="${HC_MEM}g" "$GATK_IMAGE" gatk HaplotypeCaller \
        -R "/data/$REF" -I "/data/BAM/$s.bam" -L "$(interval_of "$r")" -O "/data/$part" \
        -ERC GVCF --sample-ploidy "$PLOIDY" --native-pair-hmm-threads "$HC_CPU" --tmp-dir /tmp "${extra[@]}" || st=$?
    gatk_status "$st" /dev/null "HaplotypeCaller $s $r" || exit $?
    index_vcf "$part" "$idx"
    mv -f "$part.$idx" "$out.$idx"; mv -f "$part" "$out"
    log "done $s $r"
}
check() { check_gvcfs hc gvcf_file; }
step_main "$@"
