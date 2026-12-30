# Beginner's guide

What happens at each stop of the [metro map](../README.md), what to look at, and what to do when it stops.

## The idea in one minute

You have short DNA reads from many individuals and one reference genome. The pipeline finds where each read belongs in the genome and
writes down every position where individuals differ.

1. **Every sample, alone:** clean the reads, align them, and note the evidence at every position (a GVCF).
2. **All samples together (joint call):** combine the GVCFs, so each variant is judged with the evidence of the whole cohort.
3. **Filter:** remove sites that look like errors. You choose how strict, from the plots.

GVCFs are made once. For a second analysis with other samples, define a new call set (`./mapa callset NAME LIST`); only part 2 and 3
run again.

## The files

| File | What it is |
|---|---|
| FASTQ (`.fq.gz`) | raw reads with a quality for each base; two files per pair |
| FASTA (`.fa`) | the reference genome |
| BAM (`.bam`) | the reads with their place in the genome |
| GVCF (`.g.vcf.gz`) | one sample: evidence at every position, variant or not |
| VCF (`.vcf.gz`) | all samples: one line per variant, one column per sample |
| `.fai` `.bai` `.tbi` `.csi` | indexes, for jumping to a position. Keep them next to their file |

In a VCF, `0/0` = two reference copies, `0/1` = heterozygous, `1/1` = two alternative copies, `./.` = missing.

## The steps

| Step | Does | Look at |
|---|---|---|
| `index` | prepares the reference | |
| `ranges` | cuts the genome into chunks that run in parallel | |
| `trim` | removes adapters and bad reads (fastp) | `reports/reads_qc.tsv` |
| `align` | places the reads, marks duplicates, measures depth | `reports/bam_qc.tsv` |
| `hc` | HaplotypeCaller: one GVCF per sample and chunk | |
| `reblock` | makes the GVCFs smaller | |
| `import` | loads all GVCFs into a database (GenomicsDB) | |
| `genotype` | the joint call: raw VCFs | |
| `sampleqc` | finds mixed or contaminated samples | `joint/all/qc/sample_qc.png` |
| `sitestats` | plots the filter metrics | `joint/all/stats/filter_metrics.png` |
| `thresholds` | **you** choose the cuts | |
| `filter` | biallelic SNPs, your cuts, one final VCF | `joint/all/final/` |
| `finalqc` | SNP density, Ts/Tv, duplicates, PCA | `joint/all/qc/final_qc.txt` |

Paths are inside your project; `all` is the name of the call set. To go step by step instead of `auto`: `./mapa run STEP`, then
`./mapa check STEP`. Try big steps with `./mapa run STEP --pilot` first: it runs only the largest job.

## When auto stops for a flagged BAM

`reports/bam_qc.tsv` says why:

| Flag | Usually means |
|---|---|
| properly paired < 70% | not a normal library (e.g. Hi-C), or the wrong species |
| mapped far below the others | contamination, another species, or a distant wild relative |
| duplicates > 40% | poor library; trust the `depth` column |
| depth < 5x | many missing genotypes later |

Remove the sample from **both** `samples.txt` and the call set, or keep it:

```bash
./mapa auto --callset all --accept-flags
```

After editing `samples.txt`, repeat `./mapa callset all ../MyProject/samples.txt` before you start `auto` again.

## Choosing the filter thresholds

Each panel of `filter_metrics.png` shows one metric over the raw SNPs. Good and bad sites often form two hills: cut in the valley
between them, or where a long tail begins. `filter_metrics.txt` tells how many SNPs each cut removes.

| Setting | Metric | Removes |
|---|---|---|
| `QD_MIN` | quality per read depth | weak evidence |
| `QUAL_MIN` | confidence that the site varies | weak evidence |
| `MQ_MIN` | mapping quality | reads that fit in several places |
| `FS_MAX`, `SOR_MAX` | strand bias | variants seen on one strand only |
| `MQRS_MIN` | mapping quality, ALT against REF reads | misplaced ALT reads |

GATK's generic starting point is QD 2, MQ 40, FS 60, SOR 3, MQRankSum -12.5. It is loose: compare it with your plot. The depth window is
computed from your cohort. Try cuts without filtering anything:

```bash
./mapa plot --callset all --set QD_MIN=20 --set MQ_MIN=50
```

Minor allele frequency, missingness and LD are not filtered: they depend on your analysis.

## When something fails

Start with `./mapa log STEP`. Running a step again is always safe.

| You see | Do |
|---|---|
| `REF is empty`, `PLOIDY is empty` ... | fill it in in `project.env` |
| `image not on this server` | `./mapa images`, then run the `docker pull` lines it prints |
| `docker does not answer` | ask the admin to add you to the `docker` group |
| `only N GB free on /` | the system disk is almost full: `df -h /`, `docker system df`. Ask before you delete shared images |
| `no read files found` | the name in `samples.txt` must match the FASTQ file or folder name |
| exit code 137 or 247 | out of memory: raise `GT_MEM` (not `GT_HEAP`), or run fewer jobs: `./mapa jobs genotype 4` |
| `has not been checked complete` | run the `mapa check` command it prints |
| `does not fit in memory` from `plan`, or it needs more GB than you have | small machine: set `GT_HEAP=8` in `project.env` |
| ↻ in the status | samples or settings changed: run the step again |
| disk cannot hold all trimmed reads | `./mapa run persample` instead of `trim` and `align` |

## Words

**Depth (10x):** each position is covered by about 10 reads. **Duplicates:** copies of one DNA molecule, counted once.
**Joint call:** genotyping all samples together. **Call set:** the named sample list of one joint call. **Ts/Tv:** ratio of two mutation
types; well above 1 in real data, near 0.5 for random errors. **PCA:** a map of how similar the samples are.
