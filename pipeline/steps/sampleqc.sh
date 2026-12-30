#!/usr/bin/env bash
# Step sampleqc: per-sample heterozygosity, allele balance, missingness and depth on the RAW genotypes.
# Must run before the filter step: the filter hides heterozygous calls of inbred lines, and with them any
# contaminated, mixed or outcrossed sample. Uses the longest range only (enough SNPs, and quick).
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"; source "$PIPE/lib/driver.sh"
STEP=sampleqc; NJOBS=1; callset_vars

gate() { need_step genotype; host_tools bcftools plots; }
todo() { echo qc; }
job() {
    local r v; r=$(ranges_big_first | sed -n 1p); v="$CS/VCF/$(label_of "$r").vcf.gz"
    mkdir -p "$CS/qc"
    log "sample QC on $r, every ${EVERY_NTH}th SNP"
    bcftools view -v snps -m2 -M2 "$v" | awk -v n="$EVERY_NTH" '/^#/ || ++i % n == 0' \
        | bcftools query -f '[%GT:%AD:%DP\t]\n' \
        | python3 "$PIPE/tools/sample_qc.py" --samples <(bcftools query -l "$v") --min-ab-dp "$QC_AB_MIN_DP" \
            --inbred "$INBRED" --out "$CS/qc/sample_qc"
}
check() {
    [[ -s "$CS/qc/sample_qc.tsv" ]] || { echo "$CS/qc/sample_qc.tsv missing"; return 1; }
    [[ $(awk 'NR > 1' "$CS/qc/sample_qc.tsv" | wc -l) -eq $CS_N ]] || { echo "sample_qc.tsv does not have $CS_N samples"; return 1; }
    mark_ok sampleqc "$(awk -F'\t' 'NR > 1 && $NF != "ok"' "$CS/qc/sample_qc.tsv" | wc -l | tr -d ' ') of $CS_N samples flagged ($CS/qc/sample_qc.tsv)"
}
step_main "$@"
