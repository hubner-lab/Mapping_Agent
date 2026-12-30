---
name: HaplotypeCaller
description: Call variants per sample and range with GATK HaplotypeCaller in GVCF mode (step "hc"). Use to pilot, run, speed up, check or debug HaplotypeCaller, and for ploidy and GVCF questions.
argument-hint: "[--pilot]"
---

# HaplotypeCaller (step: hc)

Needs: index, ranges and align checked. Settle chunk size, ploidy and GATK version now; they are pinned at the first run.

```bash
./mapa run hc --dry-run     # how many jobs
./mapa run hc --pilot       # one sample, longest range: time and memory
./mapa run hc
./mapa check hc             # every GVCF present, indexed, complete (end-of-file block)
```

- Jobs = samples x ranges; output `GVCF/SAMPLE.CHR.START-END.g.vcf.gz`.
- Per job 4 CPUs and 16 GB; the planner fills the machine with jobs, not with threads.
- Lupinus: 0.8 min per Mb at about 10x; 1,000 jobs, 24 side by side, 17 hours, no failure.
- No filter here, also no `--drop-low-quals` later. Everything is filtered once, in the final VCF.
- Ploidy goes to the caller (`--sample-ploidy`). For autotetraploids the runtime and memory rise: pilot a deep sample.

If a job fails: `./mapa log hc`. "OUT OF MEMORY" means `--set HC_MEM=32`. A single sample failing everywhere points to its
BAM: `./mapa check align`. Run the step again for the missing ones only.

Adding samples later: extend `samples.txt` and run again; existing GVCFs are kept. Next: ReblockGVCF.
