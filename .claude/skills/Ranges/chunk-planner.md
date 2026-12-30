# Chunk planner

The limit is GenotypeGVCFs, not HaplotypeCaller. GenomicsDB holds native memory next to the Java heap, and it grows with
**chunk length x samples**:

    container GB = heap (24) + 0.012 x Mb x samples        (at least 32)

The 0.012 is on the safe side: 102 lupins x 45.7 Mb ran in 80 GB. A 32 GB container died about 23 Mb into every chromosome.

| Smaller chunks | Larger chunks |
|---|---|
| less memory per genotyping job, more jobs side by side | fewer files (samples x chunks x 4), kinder to Lustre |
| shorter restart after a failure | fewer cuts through the genome |

`./mapa plan` takes the largest chunk that is within 10% of the fastest plan. Examples on 128 CPUs and 1 TB:
lupin, 653 Mb, 102 samples: whole chromosomes (50 Mb setting). Barley-sized, 4.2 Gb, 300 samples: 30 Mb.

Useful variants:
```bash
./mapa plan --chunk 50000000                      # force 50 Mb, see what it needs
./mapa plan --samples 300                         # the cohort will grow: plan for the final size now
./mapa plan --refit                               # after pilots: use this project's own times and memory
./mapa plan --fai X.fai --samples 80 --cpus 64 --ram-gb 512 --project /none     # another machine, no project
```
- It uses 80% of CPUs and RAM. On a shared server lower `CPU_FRACTION` and `RAM_FRACTION` in `project.env`; look at the load first.
- Times assume about 10x depth and lupin-like SNP density: use them to compare rows, not to promise a date.
- Reblock is kept at 50 jobs at most and import at 20, the values that ran well on our Lustre.
- Change jobs while a step runs: `./mapa jobs hc 30`.
