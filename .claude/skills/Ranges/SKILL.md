---
name: Ranges
description: Split the genome into calling chunks (RANGES) and choose chunk size and parallel jobs from the RAM, CPUs, genome size and number of samples. Use for step "ranges", for "mapa plan", for 50 Mb chunk questions, and before HaplotypeCaller on any new genome or server.
argument-hint: "[chunk size in Mb]"
---

# Ranges (steps: plan, ranges)

```bash
./mapa plan                # table: chunk sizes against memory, jobs, files and time
./mapa plan --write        # saves the recommendation to plan.env
./mapa run ranges          # writes RANGES (+ intervals/ for scaffold bins)
```

How to choose the chunk size: [chunk-planner.md](chunk-planner.md).

What the step does: every sequence of at least `MIN_CHR_LEN` (5 Mb) is called; longer ones are cut into equal pieces, each
cut moved to the nearest run of 100 or more N within 20%, because no read crosses it. Shorter scaffolds stay in the
reference for alignment and are called only with `INCLUDE_SCAFFOLDS=yes`, packed in bins.

## Check with the user
- Is the list of chromosomes right? Look at the first column of the `.fai`. An assembly with smaller chromosomes needs a
  lower `MIN_CHR_LEN`; organelles must not be called with a nuclear ploidy.
- `WARN: cuts not in an N gap` is normal in gap-free (T2T) assemblies. Calls can differ slightly right at those cuts;
  duplicates are excluded by `STARTS_IN` and checked in the final VCF.

## The rule that cannot be undone
File names contain the range. Once GVCFs exist, other ranges mean calling everything again, so the step refuses. Settle
the chunk size before HaplotypeCaller.
