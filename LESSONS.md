# Lessons

Rule, reason, date, and where it is enforced. New entries: the Lessons skill says how.

## Server and disk
| Rule | Why | Enforced in |
|---|---|---|
| No Docker log, read-only containers, `/tmp` on the project disk | 2026-11-01: Docker copied the whole SAM stream to `/` and filled it | `lib/docker.sh`; hook |
| Never pull images implicitly | 2026-11-30: a deleted GATK image was pulled onto `/` by every parallel job | `--pull never`; `mapa images`; hook |
| All temp files and tool caches in `PROJECT/TEMP` | exported `TMPDIR` is lost at a new login; GNU parallel and matplotlib write to the home folder | `lib/common.sh` |
| Check space on `/` and on the project disk before every job, not only at the start | long steps fill disks slowly | `space_ok` in `lib/common.sh` |
| Killing a script must kill its containers | 2026-11-01: they kept running | named containers, `mapa stop` |
| "On PATH" is not "works" | 2026-12-03: the server's bcftools lacked libcrypto | `host_tools`, preflight |
| Settings in one file, refusals shown in the terminal | 2026-12-21: a forgotten export stopped every container; the message was only in job logs | `project.env`; `gate` runs in the foreground; `mapa run` confirms the start |

## Storage
| Rule | Why | Enforced in |
|---|---|---|
| GenomicsDB shared-posixfs option on Lustre, NFS and the like, for import and genotyping | 2026-11-30: about 5 times faster | `posixfs_flag`, by filesystem type |
| Count files before starting | samples x ranges x 4; Lustre dislikes millions | planner |

## Reads and alignment
| Rule | Why | Enforced in |
|---|---|---|
| Look at the properly-paired rate of every BAM; do not trust the label of a library | 2026-11-30: a Hi-C library labelled WGS had 49%, all others 80% or more | `bam_qc.py` (< 70%) |
| Flat quality curve = no real base qualities | found in "SRA Lite" files | `reads_qc.py` |
| One read group per lane, same sample name | duplicates are marked per library, lanes are joined | `align.sh` |
| Measure depth, do not estimate it from flagstat | 30% too high | `align.sh` |

## Calling
| Rule | Why | Enforced in |
|---|---|---|
| Pilot the longest range | 2026-12-03: the smallest chromosome looked safe, then 17 of 20 jobs died | `--pilot` takes the longest; `auto` does it |
| Exit 247 is out of memory, like 137 | the gatk wrapper passes on 256 - 9 | `gatk_status` |
| More container memory, not more heap | GenomicsDB lives outside Java | planner formula; skill |
| Log peak memory | `dmesg` needs sudo | `memwatch.sh` |
| Completion is recorded per step, for exact inputs | 2026-11: reblock had never run for half of the samples | `mark_ok`, `need_step`, fingerprints |
| One GATK version, ploidy and reference per cohort | results are not comparable otherwise | `state/pins` |
| Every joint call has a name | 2026-12-20: a second call would have overwritten the first | `joint/CALLSET/` |
| Cut chromosomes in N gaps; each variant belongs to the range it starts in | 2026-12-20: variants on a cut can be doubled or lost | `make_ranges.py`, `STARTS_IN`, duplicate check |

## Huge genomes (> 536,870,911 bp)
| Rule | Why | Enforced in |
|---|---|---|
| Use `.csi` | `.bai` and `.tbi` hold 29-bit positions. Known since barley, written down and tested 2026-12-24 | automatic, from the `.fai` |
| GATK reads `.csi` for BAMs but **not** for VCFs and GVCFs | tested with 4.7.0.0; GATK issues 9554 and 6110 | next two rows |
| ReblockGVCF gets plain text | it refuses `.g.vcf.gz` + `.csi`: "An index is required" | `reblock.sh` unpacks into `TEMP/` |
| GenomicsDBImport with `--bypass-feature-reader --avoid-nio` and **one** `--header` file for all samples | GenomicsDB's own reader knows `.csi`; genotypes identical to the plain-text route | `import.sh`, after comparing all headers |

## Filtering and QC
| Rule | Why | Enforced in |
|---|---|---|
| Sample QC before the filter | 2026-12-16: masking heterozygous calls hides contamination | `filter` needs `sampleqc` |
| Read allele balance at 25 or more reads | shallow sites imitate heterozygosity (one lupin line) | `QC_AB_MIN_DP` |
| Thresholds from the plot, chosen by a person | 2026-12-20: generic values kept 1.9 million weak SNPs | `mapa thresholds`; hook |
| The depth window belongs to one cohort | the barley window was still in the script | `SITE_DP_SAMPLES` |
| Merge from the list of ranges, never from a glob | old chunks would be mixed in | `filter.sh` |
| `pipefail` inside every parallel job | found 2026-12-24: GNU parallel starts a new shell, so a function exported from a `set -o pipefail` script runs without it; a broken pipe can leave a short chunk that looks fine | each job runs a script file |
| No filter before the final VCF | what is lost early cannot come back | `reblock.sh` has no `--drop-low-quals` |
| Compare PCA axes with depth and batch | 2026-12-16: the two batches had 8.7x and 13x | `final_qc.py` |
