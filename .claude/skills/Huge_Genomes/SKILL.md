---
name: Huge_Genomes
description: Genomes with chromosomes longer than 536,870,911 bp (512 Mb) such as barley, wheat, rye, pine or faba bean - .csi instead of .bai and .tbi, the one-header GenomicsDB import, plain-text fallback. Use when an index error, ArrayIndexOutOfBounds, or a huge genome comes up.
---

# Huge genomes: .csi indexes

`.bai` and `.tbi` store positions in 29 bits and end at 536,870,911 bp. `mapa` compares the `.fai` with this limit and switches by itself.
Results of our tests with GATK 4.7.0.0 on a 560 Mb chromosome:

| File | What works | What fails |
|---|---|---|
| BAM | `samtools index -c`, HaplotypeCaller reads `.bam.csi` | `.bai`: "cannot be indexed" |
| GVCF writing | `--create-output-variant-index false`, then `tabix --csi` | GATK's own `.tbi`: ArrayIndexOutOfBoundsException at the end of the job |
| ReblockGVCF input | plain `.g.vcf` | `.g.vcf.gz` + `.csi`: "An index is required" |
| GenomicsDBImport | `--bypass-feature-reader true --avoid-nio true --header ONE.vcf` | the normal reader, `.csi` in the sample map, or bypass alone |
| final VCF | `bcftools index -c` | `.tbi` |

So **GATK reads `.csi` for BAMs but not for VCFs**; the import works because GenomicsDB brings its own reader (GATK issues 9554, 6110).
One header file serves the whole call set: `joint/CALLSET/header.vcf`. The step first checks that all GVCFs have the same contigs and fields,
because this path skips GATK's own checks.

`HUGE_GVCF_MODE=plain` in `project.env` keeps GVCFs as text with a GATK `.idx`: the old barley way. Genotypes were identical in our test; the
files are about 6 to 7 times larger. Decide before HaplotypeCaller, the file names differ.

## Before the full run
1. Pilot one sample through everything, on the range at the **end** of the longest chromosome; the first ranges are below the limit and prove
   nothing.
2. `./mapa plan --samples N` with the final number of samples. bwa-mem2 needs about 28 bytes of RAM per base to index: 118 GB for barley,
   over 400 GB for bread wheat.
3. Later tools have the same limit. If one cannot read `.csi`, split the chromosome into parts for that tool only.
4. Bread wheat is allohexaploid: `PLOIDY=2` with a reference that has all three subgenomes.
