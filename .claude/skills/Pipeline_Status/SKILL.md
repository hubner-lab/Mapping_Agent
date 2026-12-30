---
name: Pipeline_Status
description: Show where the mapping project stands - done, running with time left, failed, waiting for a decision, disk space - and what to do next. Use for "status", "how far", "is it done", "what next", "why did it stop", and for running everything automatically.
---

# Pipeline_Status

```bash
./mapa status                    # the board and the next command
./mapa log STEP                  # end of the log, failed jobs, peak memory
./mapa jobs STEP N               # more or fewer jobs from the next finished job on
./mapa stop STEP                 # stops the step and its containers
./mapa auto --callset all        # all steps; stops for flagged BAMs and for the thresholds
```

| Mark | Meaning | Do |
|---|---|---|
| ✔ | checked complete for the present inputs | nothing |
| ▶ | running; time left is an estimate, high at first because the longest jobs go first | wait |
| ✘ | failed, or the process is gone | `./mapa log STEP`, fix, run again |
| ↻ | samples, ranges, reference or settings changed since the check | run again; only missing parts are made |
| ★ | waiting for a person | show the plot, recommend, ask |

Joint steps carry the call set: `genotype@all`. After a server restart running steps are gone; run them again, finished files stay.
If the board looks wrong, trust `./mapa check STEP`: it looks at the files themselves.
