#!/usr/bin/env bash
# Step filter: the only filtering step. Biallelic SNPs, hard filters, depth window, heterozygous calls to
# missing (INBRED=yes), shallow genotypes to missing; then all ranges joined into the final VCF (.csi index).
# Thresholds: joint/CALLSET/filter_params.env, chosen by a person from the plots (mapa thresholds).
# Chunks go to a folder named after the settings, so chunks of an earlier threshold set are never merged in.
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"; source "$PIPE/lib/driver.sh"
STEP=filter; NJOBS=$FILTER_JOBS; callset_vars
FINAL="$CS/final/$PROJECT_NAME.$CALLSET.vcf.gz"

settings() {
    local k
    [[ -s "$CS/filter_params.env" ]] || die "no thresholds yet. Look at $CS/stats/filter_metrics.png, then: mapa thresholds --callset $CALLSET QD_MIN=.. MQ_MIN=.. ..."
    # shellcheck disable=SC1091
    source "$CS/filter_params.env"; source "$CS/site_dp.env"
    for k in QD_MIN MQ_MIN FS_MAX QUAL_MIN SOR_MAX MQRS_MIN MIN_SITE_DP MAX_SITE_DP; do
        [[ ${!k:-} =~ ^-?[0-9]+([.][0-9]+)?$ ]] || die "$k missing or not a number"
    done
    [[ $SITE_DP_SAMPLES == "$CS_N" ]] || die "the depth window was computed for $SITE_DP_SAMPLES samples, this call set has $CS_N: run sitestats again"
    EXPR="QD<$QD_MIN || MQ<$MQ_MIN || FS>$FS_MAX || QUAL<$QUAL_MIN || SOR>$SOR_MAX || MQRankSum<$MQRS_MIN"
    EXPR+=" || INFO/DP<$MIN_SITE_DP || INFO/DP>$MAX_SITE_DP"
    CHUNKS="$CS/filtered/$(fp_of_step filter)"
}
settings_quiet() { [[ -s "$CS/filter_params.env" && -s "$CS/site_dp.env" ]] && settings; }
chunk_of() { echo "$CHUNKS/$(label_of "$1").vcf.gz"; }
gate() {
    need_step genotype; need_step sampleqc; need_step sitestats
    settings; host_tools bcftools setGT fill-tags
    echo "A site fails if: $EXPR"
    echo "Heterozygous calls to missing: $INBRED. Genotypes below $MIN_GT_DP reads: missing."
}
todo() { local r; settings; while read -r r; do has_pair "$(chunk_of "$r")" csi || echo "$r"; done < <(ranges); }
het_to_missing() { if [[ $INBRED == yes ]]; then bcftools +setGT -Ou -- -t q -n . -i 'GT="het"'; else cat; fi; }
job() {
    local r=$1 in out part; settings
    in="$CS/VCF/$(label_of "$r").vcf.gz"; out=$(chunk_of "$r"); part="TEMP/partial/$CALLSET.$(basename "$out")"
    mkdir -p "$CHUNKS"; rm -f "$part" "$part.csi"
    bcftools view -v snps -m2 -M2 -Ou "$in" \
        | bcftools filter -e "$EXPR" -s FAIL -m+ -Ou \
        | bcftools view -f PASS -Ou \
        | het_to_missing \
        | bcftools +setGT -Ou -- -t q -n . -i "FMT/DP<$MIN_GT_DP" \
        | bcftools view -S <(list_of "$CS_SAMPLES") -Ou \
        | bcftools +fill-tags -Oz -o "$part" -- -t AC,AN,AF,F_MISSING
    bcftools index --csi "$part"
    mv -f "$part.csi" "$out.csi"; mv -f "$part" "$out"
    log "done $r: $(bcftools index -n "$in") raw records, $(bcftools index -n "$out") SNPs kept"
}
finish() {
    local r part="TEMP/partial/final.$CALLSET.vcf.gz"; settings
    mkdir -p "$CS/final/previous"
    while read -r r; do chunk_of "$r"; done < <(ranges) > "$CHUNKS/files.list"    # from RANGES, never from a glob
    log "joining $(grep -c . "$CHUNKS/files.list") chunks"
    rm -f "$part" "$part.csi"
    bcftools concat --threads 4 -f "$CHUNKS/files.list" -Oz -o "$part"
    bcftools index --csi "$part"        # fails if the result is not sorted
    if [[ -s $FINAL ]]; then
        local old; old="$CS/final/previous/$(date -r "$FINAL" +%Y%m%d-%H%M%S)"; mkdir -p "$old"
        mv -f "$FINAL" "$FINAL.csi" "$FINAL.settings.txt" "$old/" 2>/dev/null || true
    fi
    mv -f "$part.csi" "$FINAL.csi"; mv -f "$part" "$FINAL"
    { echo "settings $(fp_of_step filter), $(date '+%F %T')"; echo "site fails if: $EXPR"
      echo "het to missing: $INBRED; genotype minimum depth: $MIN_GT_DP; samples: $CS_N; GATK: $GATK_IMAGE"; } > "$FINAL.settings.txt"
}
check() {
    local n_sum n_final n_s dup; settings
    [[ -s $FINAL && -s $FINAL.csi ]] || { echo "$FINAL missing"; return 1; }
    grep -q "settings $(fp_of_step filter)," "$FINAL.settings.txt" || { echo "$FINAL was made with other settings: run filter again"; return 1; }
    bgzf_ok "$FINAL" || return 1
    n_final=$(bcftools index -n "$FINAL"); n_sum=$(while read -r r; do bcftools index -n "$(chunk_of "$r")"; done < <(ranges) | awk '{ s += $1 } END { print s + 0 }')
    [[ $n_final == "$n_sum" ]] || { echo "final VCF has $n_final records, the chunks have $n_sum"; return 1; }
    n_s=$(bcftools query -l "$FINAL" | wc -l | tr -d ' ')
    [[ $n_s == "$CS_N" ]] || { echo "final VCF has $n_s samples, expected $CS_N"; return 1; }
    dup=$(bcftools query -f '%CHROM:%POS:%REF:%ALT\n' "$FINAL" | uniq -d | wc -l | tr -d ' ')
    [[ $dup == 0 ]] || { echo "$dup variants appear twice (chunk borders)"; return 1; }
    mark_ok filter "$n_final SNPs, $n_s samples, no duplicates: $FINAL"
}
step_main "$@"
