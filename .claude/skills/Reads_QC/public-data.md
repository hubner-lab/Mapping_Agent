# Optional extra: public reads from SRA

Not part of the normal route. Use it only when the user wants published samples in the cohort. If they already have the FASTQs, treat
them like any other reads.

```bash
micromamba install -p envs/tools -c conda-forge -c bioconda sra-tools
./mapa manifest PRJNA000000 --prefix Pub_ > public.tsv     # all runs, with a verdict to check
```
Put `public.tsv` into the project folder, set `MANIFEST=public.tsv` in `project.env`, add the names to `samples.txt`, then
`./mapa run persample`: it downloads, trims, aligns and cleans up one sample at a time.

- The archive's label "WGS" can be wrong: a Hi-C library was filed as WGS. The manifest looks at the names, and `reports/bam_qc.tsv`
  shows the rest (properly paired below 70%).
- Public samples often have another depth than your own: compare PCA axes with the batch in the final QC (`batches.tsv`).
