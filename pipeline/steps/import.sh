#!/usr/bin/env bash
# Step import: GenomicsDBImport, one database per range, for one call set.
# Lustre or any shared filesystem: --genomicsdb-shared-posixfs-optimizations true (about 5x faster for us).
# Ranges past 536,870,911 bp with .csi GVCFs: GATK's Java VCF reader only knows .tbi (GATK issues 6110, 9554),
# so these are read by GenomicsDB's own htslib reader, which does read .csi: --bypass-feature-reader --avoid-nio
# --header. ONE header file serves all samples and all ranges of the call set (joint/CALLSET/header.vcf). That path
# skips many of GATK's own checks, so sample names, headers and files are checked here first.
# Tested with GATK 4.7.0.0 on a 560 Mb chromosome: genotypes identical to the plain-text .g.vcf + .idx route.
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"; source "$PIPE/lib/docker.sh"; source "$PIPE/lib/driver.sh"
STEP=import; NJOBS=$IMPORT_JOBS; callset_vars

gate() {
    local s r f bad=0 name first
    need_step ranges; check_pins; require_free "$MIN_FREE_GB" GenomicsDBImport
    host_tools bcftools
    mkdir -p "$CS/maps"
    # The database must never be built from an incomplete sample set.
    while read -r r; do
        : > "$CS/maps/$(label_of "$r").map"
        for s in $(list_of "$CS_SAMPLES"); do
            f=$(rb_file "$s" "$r")
            if has_pair "$f" "$(gvcf_idx "$r")"; then
                printf '%s\t/data/%s\n' "$s" "$f" >> "$CS/maps/$(label_of "$r").map"
            else bad=$((bad + 1)); (( bad <= 20 )) && echo "missing: $f" >&2; fi
        done
    done < <(ranges)
    (( bad == 0 )) || die "$bad reblocked GVCF(s) missing for call set $CALLSET: run hc and reblock for them first"
    first=$(ranges | head -n 1)
    for s in $(list_of "$CS_SAMPLES"); do
        name=$(bcftools query -l "$(rb_file "$s" "$first")")
        [[ $name == "$s" ]] || die "$(rb_file "$s" "$first") holds sample '$name', the list says '$s'"
    done
    [[ $(list_of "$CS_SAMPLES" | sort | uniq -d | wc -l) -eq 0 ]] || die "duplicate names in $CS_SAMPLES"
    if genome_huge; then one_header "$first"; fi
}
one_header() {   # RANGE: the shared header, after checking that every GVCF describes the same contigs and fields
    local s f want got
    f=$(rb_file "$(list_of "$CS_SAMPLES" | head -n 1)" "$1")
    bcftools view -h "$f" > "TEMP/partial/$CALLSET.header.vcf"
    want=$(grep -E '^##(contig|INFO|FORMAT)' "TEMP/partial/$CALLSET.header.vcf" | sort | fp -)
    for s in $(list_of "$CS_SAMPLES"); do
        got=$(bcftools view -h "$(rb_file "$s" "$1")" | grep -E '^##(contig|INFO|FORMAT)' | sort | fp -)
        [[ $got == "$want" ]] || die "$(rb_file "$s" "$1") has other contigs or fields than $f: made with another reference or GATK version?"
    done
    mv -f "TEMP/partial/$CALLSET.header.vcf" "$CS/header.vcf"
}
done_flag() { echo "$CS/DBI/$(label_of "$1").complete"; }
todo() { local r; while read -r r; do [[ -f $(done_flag "$r") ]] || echo "$r"; done < <(ranges_big_first); }
job() {
    local r=$1 label ws map c st=0 extra=()
    label=$(label_of "$r"); ws="$CS/DBI/$label"; map="$CS/maps/$label.map"
    mkdir -p "$CS/DBI"; rm -rf "$ws" "$ws.complete"      # a stopped import cannot resume, it starts again
    [[ -f "intervals/$r.list" ]] && extra+=(--merge-contigs-into-num-partitions 1)
    if [[ $(gvcf_idx "$r") == csi ]]; then
        [[ -s "$CS/header.vcf" ]] || die "$CS/header.vcf missing: start this step with mapa run import"
        extra+=(--bypass-feature-reader true --avoid-nio true --header "/data/$CS/header.vcf")
    fi
    log "import $r, $(grep -c . "$map") samples, storage $(storage_type), shared-posixfs $(posixfs_flag)"
    c_name c "import_${CALLSET}_$label"
    run_wait dock "$c" --cpus="$IMPORT_CPU" --memory="${IMPORT_MEM}g" "$GATK_IMAGE" gatk GenomicsDBImport \
        --genomicsdb-workspace-path "/data/$ws" --sample-name-map "/data/$map" -L "$(interval_of "$r")" \
        --batch-size "$IMPORT_BATCH" --consolidate true \
        --genomicsdb-shared-posixfs-optimizations "$(posixfs_flag)" --tmp-dir /tmp "${extra[@]}" || st=$?
    gatk_status "$st" /dev/null "GenomicsDBImport $r" || exit $?
    grep -c . "$map" > "$ws.complete"
    log "done $r"
}
check() {
    local r bad=0 n=0 f
    while read -r r; do
        n=$((n + 1)); f=$(done_flag "$r")
        if [[ ! -f $f ]]; then echo "no database: $r"; bad=1
        elif [[ $(cat "$f") != "$CS_N" ]]; then echo "$r was imported with $(cat "$f") samples, the call set has $CS_N: delete $f and run again"; bad=1; fi
    done < <(ranges)
    (( bad == 0 )) || return 1
    mark_ok import "$n databases x $CS_N samples"
}
step_main "$@"
