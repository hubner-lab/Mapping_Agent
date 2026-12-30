---
name: ReblockGVCF
description: Shrink GVCFs with GATK ReblockGVCF before joint calling (step "reblock"). Use to run, check or debug reblocking.
---

# ReblockGVCF (step: reblock)

```bash
./mapa run reblock
./mapa check reblock
```

Merges reference blocks into fewer, wider ones, so GenomicsDB imports less. One small job per GVCF (2 CPUs, 8 GB), at most
50 side by side: with 60 the load on our server was too heavy.

- `--drop-low-quals` stays off. No filtering before the final VCF.
- The check covers **every** sample and range. In the first project this step had never run for half of the samples, and nobody
  noticed until the import.
- Past 536,870,911 bp GATK cannot open a compressed GVCF with only a `.csi`; the step unpacks the input into `TEMP/` for the
  length of the job.

Keep `GVCF/` until the final VCF is accepted; then ask the user whether it may go. Next: define a call set and import.
