#!/usr/bin/env bash
# Step genotype: GenotypeGVCFs, one raw VCF per range, for one call set.
# Memory: GenomicsDB uses native memory ON TOP of the Java heap, and it grows with range length x samples.
# At 102 samples a 32g container with a 24g heap died ~23 Mb into every chromosome. So GT_MEM (container) must be
# well above GT_HEAP, and the pilot must be the LONGEST range (mapa run genotype --pilot does that).
# --variant-output-filtering STARTS_IN: a variant belongs to the range it starts in, so none is written twice.
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"; source "$PIPE/lib/docker.sh"; source "$PIPE/lib/driver.sh"
STEP=genotype; NJOBS=$GT_JOBS; callset_vars

vcf_of() { echo "$CS/VCF/$(label_of "$1").vcf.gz"; }
gate() {
    need_step import; check_pins; host_tools bcftools
    (( GT_MEM > GT_HEAP )) || die "GT_MEM ($GT_MEM) must be larger than GT_HEAP ($GT_HEAP)"
}
todo() { local r; while read -r r; do has_pair "$(vcf_of "$r")" csi || echo "$r"; done < <(ranges_big_first); }
job() {
    local r=$1 label out part c st=0 t0=$SECONDS
    label=$(label_of "$r"); out=$(vcf_of "$r"); part="TEMP/partial/$CALLSET.$label.vcf.gz"
    mkdir -p "$CS/VCF"; rm -f "$part" "$part".*
    log "genotype $r, container ${GT_MEM}g, heap ${GT_HEAP}g"
    c_name c "genotype_${CALLSET}_$label"
    run_wait dock "$c" --cpus="$GT_CPU" --memory="${GT_MEM}g" "$GATK_IMAGE" gatk \
        --java-options "-Xms${GT_HEAP}g -Xmx${GT_HEAP}g" GenotypeGVCFs \
        -R "/data/$REF" -V "gendb:///data/$CS/DBI/$label" -L "$(interval_of "$r")" -O "/data/$part" \
        --max-alternate-alleles 2 --variant-output-filtering STARTS_IN \
        --genomicsdb-shared-posixfs-optimizations "$(posixfs_flag)" \
        --create-output-variant-index false --tmp-dir /tmp || st=$?
    gatk_status "$st" /dev/null "GenotypeGVCFs $r" || exit $?
    bcftools index --csi "$part"          # .csi always: it has no length limit; fails if the file is unsorted
    mv -f "$part.csi" "$out.csi"; mv -f "$part" "$out"
    log "done $r in $(( (SECONDS - t0) / 60 )) min"
}
check() {
    local r v n=0 bad=0 k files=()
    while read -r r; do
        n=$((n + 1)); v=$(vcf_of "$r")
        has_pair "$v" csi || { echo "missing: $v"; bad=1; continue; }
        files+=("$v"); k=$(bcftools query -l "$v" | wc -l | tr -d ' ')
        [[ $k == "$CS_N" ]] || { echo "$v has $k samples, expected $CS_N"; bad=1; }
    done < <(ranges)
    (( bad == 0 )) || return 1
    bgzf_ok "${files[@]}" || return 1
    mark_ok genotype "$n raw VCFs, $CS_N samples, $(for v in "${files[@]}"; do bcftools index -n "$v"; done | awk '{ s += $1 } END { printf "%d sites", s }')"
}
step_main "$@"
