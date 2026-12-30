#!/usr/bin/env bash
# Step finalqc: is the final VCF biologically sensible? SNPs per chromosome, Ts/Tv, missingness, singletons,
# near-identical samples, and a PCA checked against depth and missingness (batch effects look like structure).
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"; source "$PIPE/lib/driver.sh"
STEP=finalqc; NJOBS=1; callset_vars
FINAL="$CS/final/$PROJECT_NAME.$CALLSET.vcf.gz"

gate() { need_step filter; host_tools bcftools plots; }
todo() { echo qc; }
job() {
    mkdir -p "$CS/qc"
    bcftools stats --threads 4 -s - "$FINAL" > "$CS/qc/final.stats.txt"
    bcftools index -s "$FINAL" > "$CS/qc/final.per_chromosome.tsv"
    # One SNP per THIN_BP, at most 20% missing: enough for PCA and duplicates, independent enough of LD.
    bcftools query -i 'F_MISSING<0.2' -f '%CHROM\t%POS[\t%GT]\n' "$FINAL" \
        | awk -v d="$THIN_BP" '$1 != c || $2 - p >= d { print; c = $1; p = $2 }' \
        | python3 "$PIPE/tools/final_qc.py" --samples <(bcftools query -l "$FINAL") --stats "$CS/qc/final.stats.txt" \
            --per-chrom "$CS/qc/final.per_chromosome.tsv" --fai "$REF.fai" --batches "$CS/batches.tsv" \
            --ploidy "$PLOIDY" --out "$CS/qc/final_qc"
}
check() {
    [[ -s "$CS/qc/final_qc.txt" ]] || { echo "$CS/qc/final_qc.txt missing"; return 1; }
    mark_ok finalqc "$(sed -n 's/^SUMMARY: //p' "$CS/qc/final_qc.txt")"
}
step_main "$@"
