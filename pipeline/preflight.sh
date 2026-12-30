#!/usr/bin/env bash
# preflight.sh - look at everything that has gone wrong before, before it can go wrong again. Changes nothing
# except one small test file that a container writes into TEMP/ and that is removed again.
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"; source "$PIPE/lib/docker.sh"
set +e
BAD=0; WARNED=0
ok()   { printf '  ok    %s\n' "$*"; }
bad()  { printf '  FAIL  %s\n' "$*"; BAD=$((BAD + 1)); }
note() { printf '  WARN  %s\n' "$*"; WARNED=$((WARNED + 1)); }

echo "Machine"
ok "$(nproc) CPUs, $(awk '/MemTotal/ { printf "%.0f", $2 / 1048576 }' /proc/meminfo) GB RAM, load $(cut -d' ' -f1 /proc/loadavg)"
root=$(root_free_gb); data=$(free_gb)
if (( root >= MIN_ROOT_FREE_GB )); then ok "$root GB free on / (limit $MIN_ROOT_FREE_GB)"; else bad "$root GB free on /, limit $MIN_ROOT_FREE_GB: containers will not start. See what fills it: df -h / ; docker system df"; fi
if (( data >= MIN_FREE_GB )); then ok "$data GB free on the project disk"; else bad "$data GB free on the project disk, limit $MIN_FREE_GB"; fi
[[ $(df -P / | awk 'NR==2 { print $1 }') != $(df -P "$PROJECT" | awk 'NR==2 { print $1 }') ]] || note "the project is on the same disk as /: outputs can fill the system disk"
fs=$(storage_type)
ok "project storage: $fs ($(stat -f -c %T "$PROJECT")) -> GenomicsDB shared-posixfs option $(posixfs_flag)"
[[ $fs == lustre ]] && command -v lfs > /dev/null && lfs quota -h "$PROJECT" 2>/dev/null | sed -n '1,4s/^/        /p'
t="$TMPDIR/exec_test.$$"; printf '#!/bin/sh\nexit 0\n' > "$t"; chmod +x "$t"
if "$t" 2>/dev/null; then ok "programs can run from TEMP/ (GATK unpacks its native libraries there)"; else bad "TEMP/ is mounted noexec: GATK cannot load its native libraries there"; fi
rm -f "$t"

echo "Docker"
if docker info > /dev/null 2>&1; then
    dr=$(docker info -f '{{.DockerRootDir}}' 2>/dev/null)
    ok "docker works; images are stored in $dr ($(df -Pk "$dr" 2>/dev/null | awk 'NR==2 { printf "%d GB free", $4 / 1048576 }'))"
    miss=0
    for i in "$GATK_IMAGE" "$FASTP_IMAGE" "$BWAMEM2_IMAGE" "$SAMTOOLS_IMAGE"; do
        docker image inspect "$i" > /dev/null 2>&1 || { bad "image not on this server: $i"; miss=1; }
    done
    if (( miss )); then echo "        show the pull commands: mapa images"
    else
        ok "all four pinned images are here"
        c=""; c_name c preflight
        if dock "$c" "$SAMTOOLS_IMAGE" sh -c 'echo x > /data/TEMP/preflight.txt && tabix --version | head -n 1' > TEMP/preflight.out 2>&1 && [[ -O TEMP/preflight.txt ]]; then
            ok "a container writes to the project as you ($(id -un)); $(head -n 1 TEMP/preflight.out)"
        else bad "test container failed: $(tail -n 2 TEMP/preflight.out | tr '\n' ' ')"; fi
        rm -f TEMP/preflight.txt TEMP/preflight.out
    fi
else bad "docker does not answer for user $(id -un) (service down, or not in the docker group)"; fi

echo "Tools ($TOOLS_ENV)"
for t in parallel bcftools setGT fill-tags plots; do
    if (host_tools "$t") 2> /dev/null; then ok "$t"; else bad "$t does not run: mapa setup-env"; fi
done

echo "Project ($PROJECT)"
if [[ -s $REF ]]; then ok "reference $REF ($(du -hL "$REF" | cut -f1))"; else bad "reference '$REF' not found inside the project"; fi
case "$(readlink -f "$REF" 2>/dev/null)" in "$PROJECT"/*) ;; *) bad "$REF is a link to a place outside the project: containers cannot see it. Copy it in." ;; esac
if [[ -s $REF.fai ]]; then
    ok "$(awk -v m="$MIN_CHR_LEN" '{ if ($2 >= m) { n++; s += $2 } else k++ } END { printf "%d sequences >= %d bp will be called (%.0f Mb), %d shorter ones will not", n, m, s / 1e6, k }' "$REF.fai")"
    genome_huge && note "chromosome longer than 536,870,911 bp: .csi mode is on. Pilot one sample end to end first (skill Huge_Genomes)"
fi
if [[ -s $SAMPLES ]]; then
    ok "$(samples | wc -l) samples in $SAMPLES"
    d=$(samples | sort | uniq -d | tr '\n' ' '); [[ -z $d ]] || bad "names twice in $SAMPLES: $d"
    w=$(samples | grep -Ev '^[A-Za-z0-9][A-Za-z0-9_-]*$' | head -n 5 | tr '\n' ' '); [[ -z $w ]] || bad "sample names with other characters than letters, digits, _ and -: $w"
else bad "sample list $SAMPLES missing (mapa reads --propose)"; fi
if [[ -s $READS_TSV ]]; then
    gone=$(awk -F'\t' '!/^#/ { print $3; print $4 }' "$READS_TSV" | while read -r f; do [[ -r $f ]] || echo "$f"; done | wc -l)
    if (( gone == 0 )); then ok "$(grep -vc '^#' "$READS_TSV") read pairs in $READS_TSV, all readable"; else bad "$gone read file(s) in $READS_TSV cannot be read"; fi
elif [[ -z ${MANIFEST:-} ]]; then note "$READS_TSV not written yet: mapa reads"; fi
echo "        inbred: $INBRED (heterozygous calls $( [[ $INBRED == yes ]] && echo "become missing" || echo "are kept")), ploidy: $PLOIDY"

echo
if (( BAD )); then echo "NOT READY: $BAD problem(s), $WARNED warning(s)"; exit 1; fi
date '+%F %T' > state/preflight.ok
echo "READY ($WARNED warning(s))"
