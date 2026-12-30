# shellcheck shell=bash
# gvcf.sh - shared by the hc and reblock steps.
index_vcf() {   # FILE INDEX_TYPE: GATK has written .tbi/.idx itself; .csi is made here with tabix
    local c
    if [[ $2 == csi ]]; then
        c_name c "csi_$(basename "$1")"
        run_wait dock "$c" "$SAMTOOLS_IMAGE" tabix -f --csi -p vcf "/data/$1"
    fi
    [[ -s "$1.$2" ]] || die "$1: index .$2 was not written"
}
check_gvcfs() {  # STEP PATH_FUNCTION
    local s r f bad=0 n=0 list; list=$(mktemp "$TMPDIR/check.XXXXXX")
    while read -r r; do
        for s in $(samples); do
            f=$("$2" "$s" "$r"); n=$((n + 1))
            if has_pair "$f" "$(gvcf_idx "$r")"; then echo "$f" >> "$list"; else bad=$((bad + 1)); (( bad <= 20 )) && echo "missing: $f"; fi
        done
    done < <(ranges)
    (( bad == 0 )) || { echo "$bad of $n GVCFs missing or without index"; rm -f "$list"; return 1; }
    bgzf_ok - < "$list" || { rm -f "$list"; return 1; }
    rm -f "$list"
    mark_ok "$1" "$n GVCFs ($(samples | wc -l | tr -d ' ') samples x $(ranges | wc -l | tr -d ' ') ranges), all complete"
}
