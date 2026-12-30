---
name: Reads_QC
description: Find the raw FASTQ files, trim adapters with fastp and judge read quality (Q30, GC, duplication, adapters). Use for step "trim", for sample lists and reads.tsv, and for read-quality questions.
argument-hint: "[sample]"
---

# Reads_QC (steps: reads, trim)

```bash
./mapa reads --propose > samples.txt   # names suggested by the files: check them with the user
./mapa reads                           # writes reads.tsv, one line per lane
./mapa run trim
./mapa check trim                      # table: reports/reads_qc.tsv
```

The normal start is a folder of paired FASTQs (`RAWDIR`) and a reference. Nothing is downloaded.

If the disk cannot hold all trimmed reads (about the size of the raw reads), use `./mapa run persample` instead of trim and
align: one sample at a time, reads deleted after each BAM.

## What fastp does here

Adapter detection for pairs, poly-G trimming (NovaSeq/NextSeq), default quality filter, pairs shorter than 50 bp dropped.
Lanes stay separate so each gets its own read group.

## Reading reports/reads_qc.tsv

| Column | Usual | If not |
|---|---|---|
| kept_pct | > 90 | below 80: bad run or heavy adapters; open the fastp HTML |
| q30_pct | > 85 | low at the read ends only is harmless after trimming |
| gc_pct | close to the cohort | more than 4 points away: contamination, or another species |
| dup_pct | < 30 | high duplication costs depth; MarkDuplicates handles it |
| "constant base quality" | never | the qualities were thrown away (e.g. an NCBI "SRA Lite" file). Ask for the original |

Compare samples within the cohort and the same instrument, not with textbook values.

## Traps
- `Lup_4` and `Lup_43`: names are matched to a boundary, and a file claimed by two samples stops the step.
- MultiQC reads fastp's `.json`, not the `.html`. Both are kept in `TRIMMED/SAMPLE/`.

Only if the user asks to add published samples from SRA: [public-data.md](public-data.md).
