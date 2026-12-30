---
name: Align
description: Index the reference and align trimmed reads with bwa-mem2, mark duplicates, index the BAM (.bai or .csi), measure depth and cap deep samples, then judge the BAMs. Use for steps "index", "align" and "persample", for mapping rate, properly paired, duplicates or depth questions, and for spotting Hi-C, contaminated or mislabelled samples.
argument-hint: "[sample]"
---

# Align (steps: index, align)

```bash
./mapa run index        # .fai, .dict, bwa-mem2 index (RAM about 28 bytes per reference base)
./mapa run align        # or: ./mapa run persample
./mapa check align      # table: reports/bam_qc.tsv
```

Per sample: one read group per lane with the same `SM`, `bwa-mem2 | samtools sort` through a pipe, MarkDuplicates over
all lanes, index, flagstat, measured depth on the chromosomes (duplicates excluded), then the coverage cap.
`BAM/SAMPLE.bam` appears only when all of that worked.

Decide before indexing: should chloroplast and mitochondrion genomes be added to the FASTA? They absorb organelle reads
that otherwise pile up on nuclear copies. For alignment only; they are not called.

## Reading reports/bam_qc.tsv

| Flag | Meaning |
|---|---|
| properly paired < 70% | Hi-C or mate-pair library, or wrong species. In 103 lupins: Hi-C 49%, all others 80% or more |
| mapped 10 points below the cohort | contamination, another species, or a diverged wild line. Look at the group before judging |
| duplicates > 40% | low-complexity library; real depth is what the `depth` column says |
| depth < 5x | many missing genotypes later; the person decides whether to keep the sample |

`./mapa auto` stops here when something is flagged. Recommend, with the numbers, whether to drop the sample; the user decides.

## Traps
- BAMs must be aligned to exactly this FASTA. The same assembly with other contig names does not work.
- Depth estimated from flagstat ran 30% too high for us; use the measured value.
- Chromosomes over 536,870,911 bp: `.bai` fails, the step makes `.csi` by itself. See the Huge_Genomes skill.
- Images and Docker logs live on `/`: the SAM stream must never go through Docker's log. `mapa` takes care of it.
