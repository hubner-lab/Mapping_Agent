# shellcheck shell=bash
# common.sh - sourced by every step. Loads the settings, moves into the project folder, and holds the
# helpers that several steps share. Needs MAPA_HOME and MAPA_PROJECT (set by the mapa command).
set -euo pipefail

die()  { echo "ERROR: $*" >&2; exit 1; }
warn() { echo "WARN: $*" >&2; }
log()  { echo "$(date '+%F %T') $*"; }

(( BASH_VERSINFO[0] * 100 + BASH_VERSINFO[1] >= 404 )) || die "bash 4.4 or newer is needed (this is $BASH_VERSION)"
: "${MAPA_HOME:?start steps through the mapa command}"
: "${MAPA_PROJECT:?no project: mapa use DIR}"
PIPE="$MAPA_HOME/pipeline"
cd "$MAPA_PROJECT" || die "project folder $MAPA_PROJECT not found"
PROJECT=$(pwd -P)

# ---------- settings
# shellcheck disable=SC1090,SC1091
load_config() {
    local kv
    [[ -f project.env ]] || die "$PROJECT/project.env not found (mapa init DIR)"
    source "$MAPA_HOME/config/defaults.env"
    local root_default=$MIN_ROOT_FREE_GB
    [[ -f plan.env ]] && source plan.env
    source project.env
    MIN_ROOT_FREE_GB=${MIN_ROOT_FREE_GB:-$root_default}
    for kv in ${MAPA_SET:-}; do
        [[ $kv =~ ^[A-Z_]+=[^[:space:]]*$ ]] || die "--set needs KEY=VALUE, got '$kv'"
        printf -v "${kv%%=*}" '%s' "${kv#*=}"
    done
    local k
    for k in PROJECT_NAME REF SAMPLES PLOIDY INBRED; do
        [[ -n "${!k:-}" ]] || die "$k is empty in $PROJECT/project.env: it has no safe default, set it"
    done
    [[ $INBRED == yes || $INBRED == no ]] || die "INBRED must be yes or no (is '$INBRED')"
    [[ $PLOIDY =~ ^[1-9][0-9]*$ ]] || die "PLOIDY must be a number (is '$PLOIDY')"
}
load_config

# Every temporary file stays in the project, never on the system disk. Set here, so it does not depend
# on what the login shell exported (a new login used to lose it).
mkdir -p TEMP/partial TEMP/home logs state
export TMPDIR="$PROJECT/TEMP" TMP="$PROJECT/TEMP" PYTHONDONTWRITEBYTECODE=1
# Tools that keep caches or settings in the home folder (GNU parallel, matplotlib, sra-tools, fontconfig): also here.
export PARALLEL_HOME="$TMPDIR/home/parallel" MPLCONFIGDIR="$TMPDIR/home/matplotlib" XDG_CACHE_HOME="$TMPDIR/home/cache"
export XDG_CONFIG_HOME="$TMPDIR/home/config" NCBI_HOME="$TMPDIR/home/ncbi"
mkdir -p "$PARALLEL_HOME" "$MPLCONFIGDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$NCBI_HOME"

# Host tools come from one pinned conda env, not from whatever the server has.
TOOLS_ENV=${TOOLS_ENV:-$MAPA_HOME/envs/tools}
if [[ -d "$TOOLS_ENV/bin" ]]; then
    export PATH="$TOOLS_ENV/bin:$PATH"
    [[ -d "$TOOLS_ENV/libexec/bcftools" ]] && export BCFTOOLS_PLUGINS="$TOOLS_ENV/libexec/bcftools"
fi

# ---------- storage type (decides the GenomicsDB option; Lustre without it was ~5x slower)
storage_type() {
    local t
    if [[ ${STORAGE:-auto} != auto ]]; then echo "$STORAGE"; return; fi
    t=$(stat -f -c %T "$PROJECT" 2>/dev/null || echo unknown)
    [[ $t == UNKNOWN* || $t == unknown ]] && t=$(findmnt -n -o FSTYPE -T "$PROJECT" 2>/dev/null || echo unknown)
    case "$t" in
        lustre) echo lustre ;;
        ext*|xfs|btrfs|zfs|tmpfs|overlay*) echo local ;;
        *) echo shared ;;       # nfs, cifs, beegfs, gpfs, ceph, fuse ... and anything not recognised
    esac
}
posixfs_flag() { if [[ $(storage_type) == local ]]; then echo false; else echo true; fi; }

free_gb()      { df -Pk "$PROJECT" | awk 'NR==2 { print int($4 / 1048576) }'; }
root_free_gb() { df -Pk / | awk 'NR==2 { print int($4 / 1048576) }'; }
space_ok()     {   # WHAT: both disks, checked before every single job, because long steps fill disks slowly
    local r f; r=$(root_free_gb); f=$(free_gb)
    (( r >= MIN_ROOT_FREE_GB )) || { echo "ERROR: only $r GB free on / (limit MIN_ROOT_FREE_GB=$MIN_ROOT_FREE_GB): $1 not started" >&2; return 3; }
    (( f >= MIN_FREE_GB ))      || { echo "ERROR: only $f GB free on the project disk (limit MIN_FREE_GB=$MIN_FREE_GB): $1 not started" >&2; return 3; }
}
require_free() {   # NEEDED_GB WHAT
    local f; f=$(free_gb)
    (( f >= $1 )) || { echo "STOP before $2: $f GB free on the project disk, needs $1 GB. Free space, then run again (nothing is lost)." >&2; exit 3; }
}

# ---------- ranges. A RANGE is "chr:start-end" or a scaffold bin (intervals/<RANGE>.list)
TBI_MAX=${MAPA_TEST_TBI_MAX:-536870911}   # (the variable is for tests only) .bai and .tbi store positions in 29 bits; longer chromosomes need .csi or .idx
label_of()    { if [[ -f "intervals/$1.list" ]]; then echo "$1"; else echo "${1/:/.}"; fi; }
interval_of() { if [[ -f "intervals/$1.list" ]]; then echo "/data/intervals/$1.list"; else echo "$1"; fi; }
range_end()   { if [[ -f "intervals/$1.list" ]]; then echo 0; else echo "${1##*-}"; fi; }
range_len()   {
    local se
    if [[ -f "intervals/$1.list" ]]; then
        awk 'NR==FNR { w[$1]; next } $1 in w { s += $2 } END { print s + 0 }' "intervals/$1.list" "$REF.fai"
    else se=${1##*:}; echo $(( ${se#*-} - ${se%-*} + 1 )); fi
}
past_tbi()    { (( $(range_end "$1") > TBI_MAX )); }
genome_huge() { awk -v m="$TBI_MAX" '$2 > m { f = 1 } END { exit !f }' "$REF.fai"; }

# GVCF names. Past the 512 Mb limit GATK cannot write a .tbi, so the file gets a .csi (or stays plain text).
gvcf_ext()  { if past_tbi "$1" && [[ $HUGE_GVCF_MODE == plain ]]; then echo g.vcf; else echo g.vcf.gz; fi; }
gvcf_idx()  { if past_tbi "$1"; then if [[ $HUGE_GVCF_MODE == plain ]]; then echo idx; else echo csi; fi; else echo tbi; fi; }
gvcf_file() { echo "GVCF/$1.$(label_of "$2").$(gvcf_ext "$2")"; }                   # SAMPLE RANGE
rb_file()   { echo "GVCF_reblock/$1.$(label_of "$2").reblock.$(gvcf_ext "$2")"; }   # SAMPLE RANGE
has_pair()  { [[ -s "$1" && -s "$1.$2" ]]; }                                         # FILE INDEX_EXT
bam_ok()    { [[ -s "BAM/$1.bam" ]] && { [[ -s "BAM/$1.bam.bai" ]] || [[ -s "BAM/$1.bam.csi" ]]; }; }

# ---------- lists
list_of()  { grep -v '^[[:space:]]*\(#\|$\)' "$1" | awk '{ print $1 }'; }
samples()  { [[ -s "$SAMPLES" ]] || die "sample list $SAMPLES missing or empty"; list_of "$SAMPLES"; }
ranges()   { [[ -s RANGES ]] || die "RANGES missing (mapa run ranges)"; grep . RANGES; }
ranges_big_first() { local r; while read -r r; do echo "$(range_len "$r") $r"; done < <(ranges) | sort -k1,1nr -T "$TMPDIR" | cut -d' ' -f2; }

# ---------- call sets: each joint call has its own folder, so one can never overwrite another
callset_vars() {
    CALLSET=${CALLSET:-}
    [[ -n $CALLSET ]] || die "this step needs a call set: add --callset NAME (create it: mapa callset NAME SAMPLE_LIST)"
    [[ $CALLSET =~ ^[A-Za-z0-9]+$ ]] || die "call set '$CALLSET': letters and digits only"
    CS="joint/$CALLSET"
    CS_SAMPLES="$CS/samples.txt"
    [[ -s $CS_SAMPLES ]] || die "$CS_SAMPLES not found (mapa callset $CALLSET SAMPLE_LIST)"
    CS_N=$(list_of "$CS_SAMPLES" | wc -l | tr -d ' ')
}

# ---------- fingerprints: a finished step records the inputs it was made from; the next step compares
fp() { cat "$@" 2>/dev/null | md5sum | cut -c1-12; }
fp_of_step() {
    case "$1" in
        index)   fp "$REF.fai" ;;
        trim)    { list_of "$SAMPLES" | sort; } | fp - ;;
        align)   { cat "$REF.fai"; list_of "$SAMPLES" | sort; } | fp - ;;
        ranges)  fp RANGES ;;
        hc|reblock) { cat "$REF.fai" RANGES; list_of "$SAMPLES" | sort; echo "$PLOIDY $GATK_IMAGE"; } | fp - ;;
        import|genotype|sampleqc|sitestats)
                 { cat RANGES; list_of "$CS_SAMPLES" | sort; echo "$PLOIDY $GATK_IMAGE"; } | fp - ;;
        filter|finalqc)
                 { cat RANGES; grep -h '^[A-Z]' "$CS/filter_params.env" "$CS/site_dp.env" 2>/dev/null || true; list_of "$CS_SAMPLES"; echo "$PLOIDY $INBRED $MIN_GT_DP"; } | fp - ;;
        *) echo none ;;
    esac
}
state_id()  { case "$1" in import|genotype|sampleqc|sitestats|filter|finalqc) echo "$1@$CALLSET" ;; *) echo "$1" ;; esac; }
mark_ok()   {   # STEP SUMMARY
    local id; id=$(state_id "$1"); rm -f "state/$id.failed"
    printf 'date=%s\nfingerprint=%s\nsummary=%s\n' "$(date '+%F %T')" "$(fp_of_step "$1")" "$2" > "state/$id.ok"
    log "OK $id: $2"
}
need_step() {   # STEP: refuse to go on unless it was checked complete, for these same inputs
    local id was now; id=$(state_id "$1")
    [[ -s "state/$id.ok" ]] || die "step '$id' has not been checked complete. Run: mapa check $1${CALLSET:+ --callset $CALLSET}"
    was=$(sed -n 's/^fingerprint=//p' "state/$id.ok"); now=$(fp_of_step "$1")
    [[ $was == "$now" ]] || die "step '$id' was completed for different inputs (samples, ranges, reference, ploidy, GATK or thresholds changed). Run: mapa check $1${CALLSET:+ --callset $CALLSET}"
}

# ---------- version pins: written when the first GVCF job starts, enforced for the rest of the project
check_pins() {
    local now; now="GATK_IMAGE=$GATK_IMAGE PLOIDY=$PLOIDY REF_MD5=$(fp "$REF.fai")"
    if [[ ! -s state/pins ]]; then echo "$now" > state/pins; return; fi
    [[ $(cat state/pins) == "$now" ]] || die "GATK image, ploidy or reference differ from the ones this project started with.
  started with: $(cat state/pins)
  now:          $now
One cohort needs one version. Start a new project folder, or restore the old value."
}

host_tools() {     # "on PATH" is not "works": run each tool
    local t
    for t in "$@"; do
        case "$t" in
            bcftools) bcftools --version >/dev/null 2>&1 ;;
            setGT)    bcftools plugin -l 2>/dev/null | grep -q setGT ;;
            fill-tags) bcftools plugin -l 2>/dev/null | grep -q fill-tags ;;
            parallel) parallel --version >/dev/null 2>&1 ;;
            tabix|bgzip) "$t" --version >/dev/null 2>&1 ;;
            plots)    python3 -c 'import numpy, matplotlib' >/dev/null 2>&1 ;;
            *)        command -v "$t" >/dev/null 2>&1 ;;
        esac || die "$t does not run on this machine. Create the tools environment: mapa setup-env"
    done
}
