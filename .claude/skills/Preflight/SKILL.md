---
name: Preflight
description: Set up a new mapping project and check the server before anything runs - disk space on / and on the data disk, Docker, pinned images, tools, storage type (Lustre or not), inputs. Use when starting a project or a new species, after a server change, or when containers refuse to start.
---

# Preflight

```bash
./mapa init /data/.../MyProject      # creates the folder and project.env
./mapa setup-env                     # once per server: host tools in envs/tools
./mapa images                        # what is missing; prints the pull commands, pulls nothing
./mapa preflight                     # READY or a list of problems
```

Fill in `project.env` with the user. Five settings have no default, because a wrong guess ruins the result silently:

| Setting | Ask |
|---|---|
| `REF` | FASTA inside the project folder (a link that points outside is invisible to containers) |
| `RAWDIR` | absolute path of the raw reads; mounted read-only |
| `PLOIDY` | 2 for diploids and for allopolyploids with separate subgenomes (bread wheat); 4 only for autopolyploids (potato) |
| `INBRED` | `yes` turns heterozygous calls into missing. Right for selfing lines, wrong for outcrossers |
| `SAMPLES` | one name per line; letters, digits, `_`, `-` |

## Reading the result

- **`/` below the limit:** containers will not start, by design. Find the cause (`docker system df`, `df -h /`) with the user;
  images may belong to others. Lower `MIN_ROOT_FREE_GB` in `project.env` only if the user knows the disk is small and stable
  (Lupinus server: 3).
- **Storage type:** `lustre` or `shared` switches on GenomicsDB's shared-filesystem option. If the type is recognised
  wrongly, set `STORAGE=lustre|shared|local`.
- **"does not run":** a tool can be on PATH and still be broken (missing libcrypto, December 2026). `./mapa setup-env` fixes it.
- **TEMP is noexec:** GATK cannot unpack its native libraries; the project must move or the mount option change.

Before trusting a new server, run `./mapa selftest`: a tiny artificial species goes through all steps with the real
images and the result is compared with the known truth.
