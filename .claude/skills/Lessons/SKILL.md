---
name: Lessons
description: Look up or record what earlier runs taught us (LESSONS.md). Use when something fails in a new way, when a surprising result is explained, when the user says "remember" or "lesson", and before changing a script.
---

# Lessons

`LESSONS.md` in this folder: rule, reason, date, and where it is enforced.

**Look up:** `grep -n -i "WORD" LESSONS.md`.

**Record** when a failure or a surprise has a known cause:
1. What happened, with numbers; why; the rule; the date. Say if the cause is a guess.
2. Enforce it where it cannot be forgotten: a check in the step script or `common.sh` first, a hook second, a sentence in a skill last.
3. Write in the entry where it is enforced. A rule that is only written down gets forgotten.
4. After changing a script: `./mapa selftest`.

Facts about one species (thresholds, odd samples) go into your project memory, not here.
