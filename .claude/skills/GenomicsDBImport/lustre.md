# Lustre and other shared filesystems

GenomicsDB writes many small files and uses file locks. On a network filesystem that is what costs the time, not the CPU.

- `--genomicsdb-shared-posixfs-optimizations true` for the import **and** for GenotypeGVCFs. Lupinus, 102 samples, 20 ranges on
  FSx for Lustre: without it 2.5 h for the first batch of the smallest chromosome; with it everything in 2.6 h.
- `mapa` looks at the filesystem of the project (`stat -f`) and sets the option on Lustre, NFS, BeeGFS, GPFS and anything it does
  not recognise; off on ext4 and xfs. `./mapa preflight` prints what it found. Override: `STORAGE=lustre`.
- Keep the number of files moderate: samples x ranges x 4. Above about 300,000 the planner warns.
- Watch the quota as well as the free space: `lfs quota -h DIR`.
- Local scratch (NVMe) for the databases would be faster still, but it is lost with the instance. Not used so far.
