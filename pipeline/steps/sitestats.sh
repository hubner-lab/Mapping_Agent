#!/usr/bin/env bash
# Step sitestats: the annotations used by the hard filters, for every EVERY_NTH-th raw biallelic SNP (1 = all),
# then the depth window of this cohort (site_dp.env) and the distribution plots for choosing thresholds.
# Scaffold bins are skipped: small unplaced scaffolds are repeat-rich and skew the depth.
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"; source "$PIPE/lib/driver.sh"
STEP=sitestats; NJOBS=$FILTER_JOBS; callset_vars
OUT="$CS/stats/every$EVERY_NTH"

gate() { need_step genotype; host_tools bcftools plots; }
chr_ranges() { ranges | grep ':'; }
todo() { local r; while read -r r; do [[ -s "$OUT/$(label_of "$r").tsv.gz" ]] || echo "$r"; done < <(chr_ranges); }
job() {
    local label part; label=$(label_of "$1"); part="TEMP/partial/$CALLSET.$label.stats.$EVERY_NTH.gz"
    mkdir -p "$OUT"
    {   printf 'QUAL\tDP\tMQ\tMQRankSum\tSOR\tFS\tQD\tReadPosRankSum\n'
        bcftools view -G -v snps -m2 -M2 "$CS/VCF/$label.vcf.gz" \
            | bcftools query -f '%QUAL\t%INFO/DP\t%INFO/MQ\t%INFO/MQRankSum\t%INFO/SOR\t%INFO/FS\t%INFO/QD\t%INFO/ReadPosRankSum\n' \
            | awk -v n="$EVERY_NTH" 'NR % n == 0'
    } | gzip -c > "$part"
    mv -f "$part" "$OUT/$label.tsv.gz"
    log "done $1"
}
plot() {   # extra arguments: --set KEY=VALUE ...
    local r files=(); while read -r r; do files+=("$OUT/$(label_of "$r").tsv.gz"); done < <(chr_ranges)
    python3 "$PIPE/tools/site_metrics.py" "${files[@]}" --title "$PROJECT_NAME, call set $CALLSET ($CS_N samples)" \
        --every "$EVERY_NTH" --dp-low "$DP_LOW" --dp-high "$DP_HIGH" "$@"
}
finish() {
    [[ -f "$CS/filter_params.env" ]] && set -- --params "$CS/filter_params.env"
    plot --out "$CS/stats/filter_metrics" --write-dp "$CS/site_dp.env" --n-samples "$CS_N" "$@"
}
check() {
    local left; left=$(todo | wc -l | tr -d ' ')
    (( left == 0 )) || { echo "$left range(s) not extracted"; return 1; }
    [[ -s "$CS/site_dp.env" && -s "$CS/stats/filter_metrics.png" ]] || { echo "plots or depth window missing: mapa run sitestats --callset $CALLSET"; return 1; }
    mark_ok sitestats "$(sed -n 's/^# //p' "$CS/site_dp.env" | sed -n 2p)"
}
if [[ ${1:-} == plot ]]; then shift; gate; plot "$@"; exit; fi
step_main "$@"
