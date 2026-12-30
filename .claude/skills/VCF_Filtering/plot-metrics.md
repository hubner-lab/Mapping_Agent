# Plot the filter metrics

```bash
./mapa plot --callset all                          # every 10th SNP (EVERY_NTH=10)
./mapa plot --callset all --set EVERY_NTH=1        # all SNPs: exact counts, slower extraction
./mapa plot --callset all --set QD_MIN=25          # what would this cut remove?
```
Output: `joint/all/stats/try.png` and `.txt` (the step itself writes `filter_metrics.*`). Read the picture and the table.

Every 10th SNP is enough for whole genomes: 2.7 million lupin SNPs gave curves without noise. Use all SNPs when there are fewer
than about a million, or for exact final numbers. Each setting has its own extraction, kept in `stats/every10`, `stats/every1`.

| Panel | What it measures | Where to cut |
|---|---|---|
| QD | quality per read that carries the variant | two humps in inbred cohorts: cut in the valley (lupin 19.5, barley about 20). The generic value 2 keeps the whole bad hump |
| MQ | mapping quality of the reads | below the peak at 60, where the tail of repeats starts (50) |
| FS, SOR | strand bias | start of the right tail (60; 2 to 3) |
| QUAL | evidence for a variant at all | the low hump (140); overlaps with QD |
| MQRankSum | alternative reads map worse than reference reads | left tail (-2.5). Absent where nobody is heterozygous |
| DP | reads over all samples | see depth-window.md |

Read the table too: "removes" is each test in total, "only this" is what no other test catches. A test with "only this" near zero
does nothing by itself and can stay mild. Lupin, 102 samples: all tests together removed 47%, MQ was the most independent (6.4%).

Do not aim at a number of SNPs. Do not copy thresholds between species or cohorts without looking: repeats, depth and sample number
move every curve.
