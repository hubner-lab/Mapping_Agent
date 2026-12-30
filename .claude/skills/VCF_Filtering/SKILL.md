---
name: VCF_Filtering
description: Plot the filter metrics (QD, MQ, FS, SOR, QUAL, MQRankSum, depth) of every 10th or of all raw SNPs, choose hard-filter thresholds from the distributions, and filter and merge the final VCF (steps "sitestats", "thresholds", "filter"). Use for histograms of filtering metrics, thresholds, depth windows and filtered VCFs.
argument-hint: "CALLSET [plot | plot all | QD_MIN=20 ...]"
---

# VCF_Filtering (steps: sitestats, plot, thresholds, filter)

```bash
./mapa run sitestats --callset all                      # metrics, depth window, plot
./mapa plot --callset all --set QD_MIN=20 --set MQ_MIN=50     # try cuts, saves nothing but the picture
./mapa thresholds --callset all QD_MIN=20 MQ_MIN=50 FS_MAX=60 SOR_MAX=2 QUAL_MIN=140 MQRS_MIN=-2.5
./mapa run filter --callset all                         # joint/all/final/PROJECT.all.vcf.gz + .csi
./mapa check filter --callset all
```

Sub-skills: [plot-metrics.md](plot-metrics.md) (every 10th or all SNPs, how to read each panel),
[depth-window.md](depth-window.md) (the DP limits).

**The user chooses the thresholds.** Open the plot, propose a cut for each metric with the reason (valley, shoulder, start of a
tail) and the share it removes, and wait. The numbers above are the lupin choice, not a default.

## What the filter does, in this order
1. biallelic SNPs only
2. sites failing any threshold or the depth window are removed; a missing annotation never removes a site
3. `INBRED=yes`: heterozygous calls become missing
4. genotypes with fewer than `MIN_GT_DP` (3) reads become missing
5. samples in the order of the call set list; AC, AN, AF, F_MISSING recalculated
6. ranges joined in genome order; `.csi` index

The check compares record and sample counts with the parts and looks for duplicated variants. Settings are written next to the VCF
(`.settings.txt`). An earlier final VCF is moved to `final/previous/`, never overwritten.

Minor allele frequency, missingness and LD filters are left out on purpose: they depend on the analysis. Next: Final_QC.
