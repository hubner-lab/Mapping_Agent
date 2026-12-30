#!/usr/bin/env bash
# selftest.sh DIR [--huge] - send a tiny artificial species (6 inbred lines, one contaminated on purpose) through every
# step with the real images and compare the final VCF with the known truth. DIR: a new folder on the data disk.
# --huge: treat every position beyond 50 kb as "past the 512 Mb limit", to test the .csi route.
set -euo pipefail
MAPA_HOME=$(cd "$(dirname "$0")/.." && pwd -P); M="$MAPA_HOME/mapa"
[[ $# -ge 1 ]] || { echo "usage: mapa selftest DIR [--huge]   (DIR: a new folder on the data disk)"; exit 1; }
[[ ! -e $1 ]] || { echo "ERROR: $1 exists already; give a new folder"; exit 1; }
[[ ${2:-} == --huge ]] && export MAPA_TEST_TBI_MAX=50000
mkdir -p "$1"/{reference,state,logs,TEMP}; D=$(cd "$1" && pwd -P); export MAPA_PROJECT=$D TMPDIR=$D/TEMP
[[ -d ${TOOLS_ENV:-$MAPA_HOME/envs/tools}/bin ]] && PATH="${TOOLS_ENV:-$MAPA_HOME/envs/tools}/bin:$PATH"
python3 "$MAPA_HOME/tests/make_data.py" "$D" "${SELFTEST_BP:-120000}"
cat > "$D/project.env" <<X
PROJECT_NAME=selftest
REF=reference/toy.fa
SAMPLES=samples.txt
RAWDIR=$D/raw
PLOIDY=2
INBRED=yes
MIN_ROOT_FREE_GB=${MIN_ROOT_FREE_GB:-3}
MIN_FREE_GB=5
MIN_CHR_LEN=50000
CHUNK_SIZE=$(( ${SELFTEST_BP:-120000} * 6 / 10 ))
EVERY_NTH=1
THIN_BP=300
TRIM_CPU=2
ALIGN_CPU=4
SORT_THREADS=2
SORT_MEM=200M
MARKDUP_MEM=2
ALIGN_JOBS=3
HC_CPU=2
HC_JOBS=${SELFTEST_JOBS:-6}
REBLOCK_JOBS=${SELFTEST_JOBS:-6}
IMPORT_JOBS=4
GT_HEAP=2
GT_MEM=6
GT_JOBS=4
X
cd "$D"; "$M" reads --propose > samples.txt 2> /dev/null; "$M" reads; "$M" preflight; "$M" callset all samples.txt
"$M" auto --callset all --fg
"$M" thresholds --callset all QD_MIN=10 MQ_MIN=40 FS_MAX=60 SOR_MAX=4 QUAL_MIN=30 MQRS_MIN=-12.5
"$M" auto --callset all --fg
"$M" status
bcftools query -H -f '%CHROM\t%POS\t%REF\t%ALT[\t%GT]\n' joint/all/final/selftest.all.vcf.gz | python3 "$MAPA_HOME/tests/compare.py" truth.tsv joint/all/qc/sample_qc.tsv
echo "The test project can be deleted: $D"
