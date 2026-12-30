#!/usr/bin/env bash
# Step index: samtools faidx, GATK sequence dictionary, bwa-mem2 index. Existing files are kept.
# Add organelle genomes to the FASTA before this step, if wanted (alignment only).
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"; source "$PIPE/lib/docker.sh"; source "$PIPE/lib/driver.sh"
STEP=index; NJOBS=1
DICT="${REF%.*}.dict"
BWA_FILES=(0123 amb ann pac bwt.2bit.64)

gate() {
    [[ -s $REF ]] || die "reference $REF not found inside $PROJECT"
    [[ $REF != *.gz ]] || die "$REF is compressed: GATK needs a plain (or bgzipped + .gzi) FASTA; decompress it"
}
bwa_done() { local x; for x in "${BWA_FILES[@]}"; do [[ -s "$REF.$x" ]] || return 1; done; }
todo() {
    [[ -s "$REF.fai" ]] || echo faidx
    [[ -s "$DICT" ]]    || echo dict
    bwa_done            || echo bwa
}
job() {
    local c p x
    case "$1" in
        faidx) c_name c faidx; run_wait dock "$c" "$SAMTOOLS_IMAGE" samtools faidx "/data/$REF" ;;
        dict)  p="TEMP/partial/$(basename "$DICT")"; rm -f "$p"; c_name c dict
               run_wait dock "$c" "$GATK_IMAGE" gatk CreateSequenceDictionary -R "/data/$REF" -O "/data/$p"
               mv -f "$p" "$DICT" ;;
        bwa)   # memory: about 28 bytes per reference base (bwa-mem2 README)
               p="TEMP/partial/bwa_index"; rm -f "$p".*; c_name c bwaindex
               run_wait dock "$c" "$BWAMEM2_IMAGE" bwa-mem2 index -p "/data/$p" "/data/$REF"
               for x in "${BWA_FILES[@]}"; do [[ -s "$p.$x" ]] || die "bwa-mem2 did not write $p.$x"; done
               for x in "${BWA_FILES[@]}"; do mv -f "$p.$x" "$REF.$x"; done ;;
    esac
}
check() {
    local bad=0 n_fai n_dict
    [[ -s "$REF.fai" ]] || { echo "missing $REF.fai"; bad=1; }
    [[ -s "$DICT" ]]    || { echo "missing $DICT"; bad=1; }
    bwa_done            || { echo "bwa-mem2 index incomplete"; bad=1; }
    (( bad == 0 )) || return 1
    n_fai=$(grep -c . "$REF.fai"); n_dict=$(grep -c '^@SQ' "$DICT")
    [[ $n_fai == "$n_dict" ]] || { echo "$REF.fai has $n_fai sequences, $DICT has $n_dict: made from different FASTAs?"; return 1; }
    if genome_huge; then
        log "HUGE GENOME: a chromosome is longer than 536,870,911 bp. BAMs and VCFs get .csi indexes (skill Huge_Genomes)."
    fi
    mark_ok index "$n_fai sequences, longest $(sort -k2,2nr -T "$TMPDIR" "$REF.fai" | awk 'NR == 1 { printf "%s %.1f Mb", $1, $2 / 1e6 }')"
}
step_main "$@"
