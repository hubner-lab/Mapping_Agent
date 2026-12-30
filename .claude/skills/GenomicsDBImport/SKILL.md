---
name: GenomicsDBImport
description: Define a call set (which samples are joint-called) and load their GVCFs into GenomicsDB (step "import"). Use for call sets, sample maps, adding samples, slow imports, Lustre or shared-filesystem settings, and import errors.
argument-hint: "CALLSET"
---

# GenomicsDBImport (steps: callset, import)

```bash
./mapa callset all samples.txt            # a name and a sample list
./mapa run import --callset all
./mapa check import --callset all
```

- **A call set is one joint call.** A subset for another question gets its own name (`lup50`, `all102`); its annotations, depth
  window and thresholds are then its own. GVCFs are shared, so nothing is called twice. Cutting a subset out of a
  finished VCF would keep statistics of samples that are no longer in it.
- The step refuses to build a database from an incomplete sample set or from swapped names.
- One database per range, 50 samples per batch, 4 CPUs and 16 GB per job.
- An interrupted import cannot resume; its range starts from zero. Do not stop it to "tune" it: test on one small range in a
  separate call set.
- New samples: extend the list under a **new** call set name and import again. Appending to a workspace is not used here.

Storage decides the speed: [lustre.md](lustre.md). Chromosomes over 512 Mb: Huge_Genomes skill.
