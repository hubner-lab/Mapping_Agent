---
name: GenotypeGVCFs
description: Joint genotyping with GATK GenotypeGVCFs from GenomicsDB to raw population VCFs (step "genotype"). Use to pilot memory on the longest range, run, check, or debug it, especially exit codes 137 and 247 (out of memory).
argument-hint: "CALLSET [--pilot]"
---

# GenotypeGVCFs (step: genotype)

```bash
./mapa run genotype --callset all --pilot     # the LONGEST range, alone; prints its peak memory
./mapa run genotype --callset all
./mapa check genotype --callset all
```

**Always pilot the longest range.** Memory grows with range length x samples. Our first pilot was the smallest chromosome: it
peaked at 23 of 32 GB, looked fine, and then 17 of 20 jobs died.

After the pilot compare the peak with the limit. Peak below 75%: start the rest. Otherwise raise `GT_MEM`. Then
`./mapa plan --refit` tells how many fit side by side.

- Container memory (`GT_MEM`) must be far above the Java heap (`GT_HEAP`): GenomicsDB lives outside the heap.
- Failure with code 137 or 247, or a log that just ends: [out-of-memory.md](out-of-memory.md).
- `STARTS_IN` writes each variant only in the range it starts in, so borders give no duplicates.
- At most 2 alternative alleles are genotyped, to limit memory. Fine for biallelic SNPs.
- Indexes are `.csi` always.
- GATK's own cut at QUAL 30 stays on; the later filter is stricter.

Next: Sample_QC on these raw VCFs, before any filter.
