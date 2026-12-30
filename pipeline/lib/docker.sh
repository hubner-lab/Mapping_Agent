# shellcheck shell=bash
# docker.sh - the only place where the pipeline starts containers. Sourced after common.sh.
#
# Why every option is here (three root-disk incidents on the Lupinus server):
#   --log-driver none   2026-11-01: Docker copied the whole bwa-mem2 SAM stream into a log on "/"
#   --pull never        2026-11-30: a deleted image was re-downloaded onto "/" by every parallel job
#   --read-only, /tmp   the container's own filesystem lives on "/": only the project folder is writable
#   --init, --name      killing a script does not stop its containers; named ones are killed on exit
#   space_ok            no container starts when "/" or the project disk is nearly full
#
# Use:  c_name c "hc_$LABEL"                              unique name in $c, killed when the script ends
#       run_wait dock "$c" --memory=16g IMAGE CMD ...     run and wait; Ctrl-C and kill act at once
#       CMD | dock_in "$c" IMAGE CMD ...                  the same with stdin attached

MAPA_TAG="mapa_${PROJECT_NAME//[^A-Za-z0-9]/}"
_MAPA_CONTAINERS=()
_mapa_cleanup() {
    local c
    trap '' INT TERM          # a second signal must not cut this short, or the container stays behind
    for c in "${_MAPA_CONTAINERS[@]}"; do
        docker kill "$c" >/dev/null 2>&1 || true
        rm -rf "${PROJECT:?}/TEMP/$c"
    done
}
trap _mapa_cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

c_name() {     # VARIABLE LABEL: call it in the script itself, not in a pipe, so the name is remembered
    local n="${MAPA_TAG}_${2//[^A-Za-z0-9_.-]/_}_$$_${RANDOM}"
    _MAPA_CONTAINERS+=("$n")
    printf -v "$1" '%s' "$n"
}

_mapa_dock() { # STDIN(yes|no) NAME [docker run options] IMAGE CMD...
    local stdin=$1 name=$2 rc=0; shift 2
    space_ok "$name" || return 3
    local tmp="$PROJECT/TEMP/$name"; mkdir -p "$tmp"
    local opts=(--rm --init --pull never --log-driver none --read-only
                --name "$name" --user "$(id -u):$(id -g)"
                -v "$PROJECT:/data" -v "$tmp:/tmp" -e TMPDIR=/tmp -e HOME=/tmp -w /data)
    [[ $stdin == yes ]] && opts+=(-i)
    { printf '%s ' "$(date '+%F %T')"; printf '%q ' docker run "${opts[@]}" "$@"; echo; } >> logs/docker_commands.log
    docker run "${opts[@]}" "$@" || rc=$?
    rm -rf "$tmp"
    return $rc
}
dock()     { _mapa_dock no  "$@"; }
dock_in()  { _mapa_dock yes "$@"; }
run_wait() { "$@" & wait $!; }

# gatk_status CODE LOG WHAT: 137 = the container was killed; 247 = 256-9, Java was killed inside it and the
# gatk wrapper passed it on. Both mean out of memory; the first Lupinus run4 missed the second one.
gatk_status() {
    case "$1" in
        0) return 0 ;;
        137|247) echo "OUT OF MEMORY: $3 (exit $1). Raise the container limit, not the Java heap." | tee -a "$2" >&2; return 137 ;;
        *) echo "FAILED: $3 (exit $1), see $2" | tee -a "$2" >&2; return "$1" ;;
    esac
}
