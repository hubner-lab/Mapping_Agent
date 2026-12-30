#!/usr/bin/env bash
# Print the current fingerprint of every step, so the status board can show steps whose inputs changed.
# shellcheck source=/dev/null
source "$MAPA_HOME/pipeline/lib/common.sh"
for s in index ranges trim align hc reblock; do echo "$s $(fp_of_step $s)"; done
for d in joint/*/; do
    [[ -s "${d}samples.txt" ]] || continue
    CALLSET=$(basename "$d"); callset_vars
    for s in import genotype sampleqc sitestats filter finalqc; do echo "$s@$CALLSET $(fp_of_step $s)"; done
done
