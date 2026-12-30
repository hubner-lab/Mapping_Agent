# Out of memory

**Recognise it:** exit 137 (the container was killed) or 247 (= 256 - 9: Java was killed inside it and the `gatk` wrapper passed
it on). GATK's log shows no error, it just stops. Several jobs dying at the same distance into their chromosome is the
typical picture. `./mapa log genotype` says OUT OF MEMORY and shows the peak per container.

**Fix it:** raise the container, not the heap; the memory is GenomicsDB's, outside Java. Fewer jobs with more memory each:
```bash
./mapa run genotype --callset all --set GT_MEM=120 --set GT_JOBS=6
```
Put the values into `project.env` once they work. Finished ranges are kept.

Raising `-Xmx` makes it worse: Java then takes a bigger share of the same container.

**If the largest useful container is still too small,** the chunks are too long for this cohort. New chunks mean new GVCFs, so
first try: one job at a time with most of the RAM (`GT_JOBS=1`).

Data: 102 samples x 45.7 Mb: 80 GB enough. 50 samples x 45.7 Mb: 64 GB enough. 102 samples, 32 GB: dead at 23 Mb.
