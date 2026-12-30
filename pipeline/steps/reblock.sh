#!/usr/bin/env bash
# Step reblock: ReblockGVCF, one job per GVCF. Merges reference blocks; no quality filtering here
# (--drop-low-quals stays off: every filter is applied to the final population VCF).
# Past 536,870,911 bp: ReblockGVCF cannot open a .g.vcf.gz that only has a .csi ("An index is required"), but it reads
# plain text without any index. So the input is unpacked into TEMP/ for the length of the job. (Tested, GATK 4.7.0.0.)
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"; source "$PIPE/lib/docker.sh"; source "$PIPE/lib/driver.sh"
source "$PIPE/lib/gvcf.sh"
STEP=reblock; NJOBS=$REBLOCK_JOBS

gate() { need_step hc; check_pins; require_free "$MIN_FREE_GB" ReblockGVCF; }
todo() {
    local s r idx rr; mapfile -t rr < <(ranges_big_first)
    for r in "${rr[@]}"; do
        idx=$(gvcf_idx "$r")
        for s in $(samples); do has_pair "$(rb_file "$s" "$r")" "$idx" || printf '%s\t%s\n' "$s" "$r"; done
    done
}
job() {
    local s=$1 r=$2 in out part idx c plain="" st=0 extra=()
    in=$(gvcf_file "$s" "$r"); out=$(rb_file "$s" "$r"); idx=$(gvcf_idx "$r"); part="TEMP/partial/$(basename "$out")"
    mkdir -p GVCF_reblock; rm -f "$part" "$part".{tbi,csi,idx}
    c_name c "unpack_${s}_$(label_of "$r")"
    if [[ $idx == csi ]]; then
        extra=(--create-output-variant-index false)
        plain="TEMP/partial/$s.$(label_of "$r").unpacked.g.vcf"
        run_wait dock "$c" "$SAMTOOLS_IMAGE" bgzip -dc "/data/$in" > "$plain"
        in=$plain
    fi
    c_name c "reblock_${s}_$(label_of "$r")"
    run_wait dock "$c" --cpus="$REBLOCK_CPU" --memory="${REBLOCK_MEM}g" "$GATK_IMAGE" gatk ReblockGVCF \
        -R "/data/$REF" -V "/data/$in" -O "/data/$part" --tmp-dir /tmp "${extra[@]}" || st=$?
    [[ -z $plain ]] || rm -f "$plain"
    gatk_status "$st" /dev/null "ReblockGVCF $s $r" || exit $?
    index_vcf "$part" "$idx"
    mv -f "$part.$idx" "$out.$idx"; mv -f "$part" "$out"
    log "done $s $r"
}
check() { check_gvcfs reblock rb_file; }
step_main "$@"
