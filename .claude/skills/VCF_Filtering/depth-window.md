# Site depth window

Sites with far too few reads are unreliable; sites with far too many are collapsed repeats. The window comes from this cohort:

    median INFO/DP x DP_LOW (0.5)  ...  median x DP_HIGH (2)

`sitestats` writes it to `joint/CALLSET/site_dp.env` with the number of samples it was made for, and the filter refuses a window made
for another number. INFO/DP is a sum over samples, so a window from another cohort is meaningless: the scripts once
carried 900 to 1800 from a barley project.

Look at the DP panel: one peak with the window around it is fine. A shoulder at half the depth means part of the samples lack those
regions, or a second batch is shallower. Then discuss `DP_LOW` with the user:
```bash
./mapa run sitestats --callset all --set DP_LOW=0.4
```
Put a chosen value into `project.env`, otherwise the next run computes the default again. Lupinus: median 1142 for 102 samples
(571 to 2284), 468 for the 50 own samples (234 to 936).
