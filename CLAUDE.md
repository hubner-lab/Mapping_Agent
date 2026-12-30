# Mapping_Agent

Raw reads + reference -> filtered population VCF, with GATK in Docker. A Claude agent sits on top; `mapa` works without it.

## Find it
| What | Where |
|---|---|
| Only entry point | `mapa` (`./mapa help`; where a project stands: `./mapa status`) |
| One step | `pipeline/steps/STEP.sh`: only `gate`, `todo`, `job`, `check` |
| Parallel jobs, logs, failures, state | `pipeline/lib/driver.sh` |
| Containers (the only place) | `pipeline/lib/docker.sh` |
| Settings, paths, index types, call sets, fingerprints | `pipeline/lib/common.sh` |
| Planner, QC, plots, status board | `pipeline/tools/*.py` |
| Agent, skills, hooks | `.claude/` |
| For people | `README.md` (start), `docs/GUIDE.md` (beginners), `docs/AGENT.md` (Claude) |

Settings, later wins: `config/defaults.env` -> `PROJECT/plan.env` (planner) -> `PROJECT/project.env` (one species) -> `--set`.

## Rules
- Projects live outside this folder, on the data disk. Species-specific values never go into scripts.
- Never commit reads, BAMs, VCFs, real sample lists, server paths or unpublished results.
- Nothing is written to `/`: temporary files, caches and logs go to `PROJECT/TEMP` and `PROJECT/logs`.
- A job writes to `TEMP/partial/` and moves its output into place only on success, index first.
- Do not edit a step script while it runs: bash reads the file as it goes.
- New failure mode: a check in the script, an entry in `LESSONS.md`, and only then a sentence in a skill.
- Server commands for the user to paste: under 70 characters per line, no backslash continuations.

## After a change
| Changed | Run |
|---|---|
| a script | `./mapa selftest DIR` and `./mapa selftest DIR2 --huge` (Linux, Docker) |
| a hook | `python3 tests/test_guard.py DIR` |
| a step's name, order or tool | `docs/make_metro.py`, run it, commit the SVGs; then README and GUIDE |
