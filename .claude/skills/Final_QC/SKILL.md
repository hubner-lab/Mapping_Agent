---
name: Final_QC
description: Judge the finished VCF - SNP density per chromosome, Ts/Tv, missingness, near-identical samples, PCA against depth and batch (step "finalqc"). Use after filtering, before the VCF is handed over, and for PCA, duplicates or batch-effect questions.
argument-hint: "CALLSET"
---

# Final_QC (step: finalqc)

```bash
./mapa run finalqc --callset all
```
Writes `joint/all/qc/final_qc.txt` (read this first), `.png`, `.pairs.tsv` (similarity of all pairs), `.pca.tsv`.

With several sources of samples, first write `joint/all/batches.tsv` (sample, batch). A batch looks exactly like population structure.

| Check | Healthy | Otherwise |
|---|---|---|
| SNPs per kb, per chromosome | even (lupin 25 to 29) | one low chromosome: a lost range, or a real sweep or introgression |
| Ts/Tv | well above 1 | near 0.5: random errors, filters too loose |
| missing per sample | follows depth | one sample far off: back to its BAM |
| pairs > 98% identical | known sister lines | swap or duplicate: check the names with the user |
| PC against depth or missingness | |r| < 0.5 | a technical axis. Do not interpret it as structure |

Uses one SNP per 20 kb with at most 20% missing. The PCA is a check, not the published figure.

When all is well, hand over: the VCF and its `.csi`, `.settings.txt`, the threshold plot, `sample_qc.tsv`, `final_qc.txt`. Then ask what may be
deleted (`GVCF/`, `joint/*/DBI`): BAMs, reblocked GVCFs and raw VCFs are what a later joint call needs.
