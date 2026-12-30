#!/usr/bin/env bash
# Step fetch (optional extra, not part of the normal route): public runs (rows with use=yes in MANIFEST) from the SRA bucket on AWS, converted to paired FASTQ.
# Writes RAW_PUB/SAMPLE/SAMPLE_RUN_{1,2}.fq. Checks size and MD5 against NCBI, equal R1/R2 counts, and the
# number of read pairs. The bucket was much faster than ENA from our server. Needs sra-tools in the tools env.
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"; source "$PIPE/lib/driver.sh"
STEP=fetch; NJOBS=1

rows() { awk -F'\t' 'NR == 1 { for (i = 1; i <= NF; i++) c[$i] = i; next }
         $c["use"] == "yes" { print $c["sample"] "\t" $c["run"] "\t" $c["sra_bytes"] "\t" $c["sra_md5"] "\t" $c["read_count"] }' "$MANIFEST"; }
have()  { [[ -s "RAW_PUB/$1/${1}_$2_1.fq" && -s "RAW_PUB/$1/${1}_$2_2.fq" ]]; }
gate()  {
    [[ -s ${MANIFEST:-} ]] || die "MANIFEST is not set or empty: mapa manifest ACCESSION... > public.tsv, then MANIFEST=public.tsv"
    host_tools fasterq-dump md5sum curl
}
todo()  {
    local s run b m r wanted; wanted=" $(samples | tr '\n' ' ') "
    while IFS=$'\t' read -r s run b m r; do
        [[ $wanted == *" $s "* ]] || continue
        have "$s" "$run" || [[ -f "TRIMMED/$s/.complete" ]] || bam_ok "$s" || printf '%s\t%s\t%s\t%s\t%s\n' "$s" "$run" "$b" "$m" "$r"
    done < <(rows)
}
job() {
    local s=$1 run=$2 bytes=$3 md5=$4 reads=$5 sra="TEMP/sra/$2" work="TEMP/partial/sra_$2" i n1 n2
    require_free $(( bytes / 1000000000 * 12 + MIN_FREE_GB )) "download of $s ($run)"      # .sra + plain FASTQ + temp
    mkdir -p TEMP/sra "RAW_PUB/$s"
    for i in 1 2 3; do
        [[ -f $sra && $(stat -c %s "$sra") == "$bytes" ]] || curl -fsS -L -C - --retry 5 -o "$sra" \
            "https://sra-pub-run-odp.s3.amazonaws.com/sra/$run/$run" || true
        [[ -f $sra && $(md5sum "$sra" | cut -d' ' -f1) == "$md5" ]] && break
        echo "size or MD5 mismatch (attempt $i)"; rm -f "$sra"
        (( i < 3 )) || die "$run: no valid copy after 3 attempts"
    done
    log "convert $run"
    rm -rf "$work"; mkdir -p "$work/out" "$work/tmp"
    fasterq-dump --split-3 --threads 16 -t "$PROJECT/$work/tmp" -O "$PROJECT/$work/out" "$PROJECT/$sra"
    [[ -s "$work/out/${run}_1.fastq" && -s "$work/out/${run}_2.fastq" ]] || die "$run is not paired"
    n1=$(( $(wc -l < "$work/out/${run}_1.fastq") / 4 )); n2=$(( $(wc -l < "$work/out/${run}_2.fastq") / 4 ))
    (( n1 == n2 )) || die "$run: $n1 R1 reads but $n2 R2 reads"
    (( n1 * 1000 >= reads * 999 )) || die "$run: $n1 pairs, expected $reads"
    mv -f "$work/out/${run}_2.fastq" "RAW_PUB/$s/${s}_${run}_2.fq"
    mv -f "$work/out/${run}_1.fastq" "RAW_PUB/$s/${s}_${run}_1.fq"
    rm -rf "$work" "$sra"
    log "done $s $run, $n1 pairs, $(free_gb) GB free"
}
check() {
    local left; left=$(todo | wc -l | tr -d ' ')
    (( left == 0 )) || { echo "$left run(s) not downloaded:"; todo | cut -f1,2; return 1; }
    mark_ok fetch "all public runs present or already processed"
}
step_main "$@"
