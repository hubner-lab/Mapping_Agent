---
name: Sample_QC
description: Per-sample heterozygosity, allele balance, missingness and depth on the raw joint VCF (step "sampleqc"), to find contaminated, mixed, swapped or outcrossed samples before filtering hides them. Use after GenotypeGVCFs and for any question about heterozygosity or suspicious samples.
argument-hint: "CALLSET"
---

# Sample_QC (step: sampleqc)

```bash
./mapa run sampleqc --callset all      # joint/all/qc/sample_qc.tsv and .png
```

Must come before the filter: with `INBRED=yes` every heterozygous call becomes missing, and a contaminated sample then looks
like a slightly incomplete one.

## Reading it

- **het** in inbred lines: raw calls always show some, mostly from duplicated sequence (lupin: 1 to 7%). Look for samples outside the
  bulk, not for an absolute value.
- **het_minor**, the share of the rarer allele's reads at heterozygous calls, only where there are 25 or more reads:

| het | het_minor | Reading |
|---|---|---|
| high | 0.4 to 0.5 | real heterozygosity, or a 50:50 mix of two lines. The two cannot be told apart here |
| high | below 0.35 | contamination with a minority of foreign reads |
| normal | low | background from duplicated sequence, harmless |

- At shallow depth, chance looks like heterozygosity: one lupin line looked mixed at 10 reads and clean at 25.
- **missing** follows depth. Two batches of different depth differ in missingness and in het; keep that in mind for the PCA.

Example: two lupin samples had 15 to 16% het with a balance of 0.4 to 0.5. They were kept, and the reason was written down.

Report flagged samples with their numbers and a recommendation. Dropping a sample means a new call set and a new import,
because site annotations and genotypes come from all samples together. The user decides.
