#!/usr/bin/env bash
# Step persample: for each sample in turn: (download ->) trim -> align -> delete its trimmed and downloaded reads.
# Use it instead of fetch/trim/align when the disk cannot hold all trimmed reads at once. One sample at a time.
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"; source "$PIPE/lib/driver.sh"
STEP=persample; NJOBS=1

gate() { need_step index; require_free "$MIN_FREE_GB" "the next sample"; }
todo() { local s; for s in $(samples); do bam_ok "$s" || echo "$s"; done; }
job() {
    local s=$1 one="TEMP/one_sample.$1.txt" row
    echo "$s" > "$one"; export MAPA_SET="${MAPA_SET:-} SAMPLES=$one"
    if [[ -s ${MANIFEST:-} ]]; then
        bash "$PIPE/steps/fetch.sh" todo > "TEMP/fetch.$s.tsv"
        while IFS=$'\t' read -r -a row; do bash "$PIPE/steps/fetch.sh" job "${row[@]}" < /dev/null; done < "TEMP/fetch.$s.tsv"
        rm -f "TEMP/fetch.$s.tsv"
    fi
    [[ -f "TRIMMED/$s/.complete" ]] || bash "$PIPE/steps/trim.sh" job "$s"
    rm -rf "RAW_PUB/${s:?}"
    bash "$PIPE/steps/align.sh" job "$s"
    rm -f "$one"
}
check() {
    bash "$PIPE/steps/trim.sh" check && bash "$PIPE/steps/align.sh" check
}
step_main "$@"
