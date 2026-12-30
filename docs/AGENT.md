# The Claude agent

`mapa` is the machinery; the agent adds judgement. It runs steps, reads tables and plots, explains them, and leaves the decisions to you.

```bash
cd Mapping_Agent
claude --add-dir ../MyProject
```

From another folder: `claude --add-dir /path/Mapping_Agent`, then `@agent-Mapping_Agent`. The hooks work only in sessions started here.

## Skills

Claude loads them by itself; you can also type them.

| Skill | For |
|---|---|
| `/Preflight` | new project, server check, disk, images |
| `/Reads_QC` | sample list, lanes, fastp, read quality |
| `/Align` | index, BAM, duplicates, depth, flags |
| `/Ranges` | chunk size from RAM and CPUs |
| `/HaplotypeCaller`, `/ReblockGVCF` | GVCFs |
| `/GenomicsDBImport` | call sets, import, Lustre |
| `/GenotypeGVCFs` | raw VCF, out of memory |
| `/Sample_QC` | heterozygosity, contamination |
| `/VCF_Filtering` | plots, thresholds, depth window, final VCF |
| `/Final_QC` | PCA, duplicates, Ts/Tv |
| `/Huge_Genomes` | `.csi`, chromosomes over 512 Mb |
| `/Pipeline_Status`, `/Lessons` | the board; what we learned |

## What the hooks do

- **At the start** Claude gets the live status, so it never works from memory.
- **Before each command** a guard refuses raw `docker run`, writing to `/`, `conda` without `-p`, and `.bai`/`.tbi` on huge genomes.
- **It asks you** before pulling images, deleting results, stopping steps or setting thresholds.

It is a safety net against accidents, not a security boundary.

**Fewer questions:** allow the harmless commands in `.claude/settings.local.json` (stays on your machine):
```json
{ "permissions": { "allow": ["Bash(./mapa status *)", "Bash(./mapa plan *)", "Bash(./mapa log *)", "Bash(./mapa check *)"] } }
```

## No Claude on the server?

Run it in a copy of this repo on your computer. It writes short commands for you to paste on the server and reads the output you send back.

## Servers with a small system disk

The normal installer writes to your home folder. To install on the data disk instead (Node 18+):
```bash
D=/path/on/the/data/disk/claude
mkdir -p $D/config $D/tmp $D/npm
npm i --prefix $D --cache $D/npm @anthropic-ai/claude-code
export CLAUDE_CONFIG_DIR=$D/config
export CLAUDE_CODE_TMPDIR=$D/tmp
export DISABLE_UPDATES=1
$D/node_modules/.bin/claude
```
**Your login is stored in `$CLAUDE_CONFIG_DIR/.credentials.json`.** On a shared disk, run `chmod 700 $D/config` and keep it out of
backups and archives.
