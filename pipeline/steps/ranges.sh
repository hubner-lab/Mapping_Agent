#!/usr/bin/env bash
# Step ranges: split the genome into calling chunks (RANGES + intervals/). Chunk size from the planner.
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"; source "$PIPE/lib/driver.sh"
STEP=ranges; NJOBS=1

make() {   # OUT_RANGES OUT_INTERVALS
    local gaps=(); [[ $CUT_AT_GAPS == yes ]] && gaps=(--fasta "$REF")
    python3 "$PIPE/tools/make_ranges.py" --fai "$REF.fai" --chunk "$CHUNK_SIZE" --min-chr "$MIN_CHR_LEN" \
        --scaffolds "$INCLUDE_SCAFFOLDS" "${gaps[@]}" --out "$1" --intervals "$2"
}
gate() {
    [[ -s "$REF.fai" ]] || die "$REF.fai missing (mapa run index)"
    if [[ -s RANGES ]] && compgen -G 'GVCF/*.g.vcf*' > /dev/null; then
        rm -rf TEMP/ranges_new; mkdir -p TEMP/ranges_new
        make TEMP/ranges_new/RANGES TEMP/ranges_new/intervals > /dev/null
        cmp -s RANGES TEMP/ranges_new/RANGES || die "GVCFs already exist for the current RANGES, and these settings would cut differently.
File names contain the range, so the old GVCFs would no longer fit. Keep CHUNK_SIZE, or move GVCF/, GVCF_reblock/ and RANGES away first."
    fi
}
todo() { echo make; }
job()  { make RANGES intervals; }
check() {
    [[ -s RANGES ]] || { echo "RANGES missing"; return 1; }
    python3 "$PIPE/tools/make_ranges.py" --verify --fai "$REF.fai" --min-chr "$MIN_CHR_LEN" --out RANGES || return 1
    mark_ok ranges "$(grep -c . RANGES) ranges"
}
step_main "$@"
