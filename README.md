Mapping Agent

From raw reads and a reference to a checked population VCF, for any species.  
fastp · bwa-mem2 · GATK 4.7 · bcftools, with an optional Claude agent that runs
it and explains the results

-   **One command,** `mapa`**.** Every white stop on the map is `mapa run STEP`;
    `mapa auto` rides the whole line.

-   **Safe to repeat.** Every output is checked. After a crash, run it again:
    only the missing parts are made.

-   **You decide what matters.** It stops at the red stars: suspicious samples,
    and the filter thresholds.

-   **Fits your machine.** Chunk size and parallel jobs are planned from the
    genome, RAM and CPUs. Chromosomes over 512 Mb work too.

New to variant calling? Read the [beginner's guide](docs/GUIDE.md): every file,
step and plot in plain words.

You need
--------

-   A **Linux** server with **Docker**, **conda** (or mamba, micromamba), Python
    3.8+ and bash 4.4+

-   **Paired FASTQ** files (`_1/_2` or `_R1/_R2`) and a **reference FASTA**

-   A big data disk. Keep this folder and your projects there, not in your home
    folder

1. Install (once per server)
----------------------------

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ bash
cd /path/on/the/data/disk
git clone https://github.com/hubner-lab/Mapping_Agent.git Mapping_Agent
cd Mapping_Agent
./mapa setup-env
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

2. Create a project
-------------------

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ bash
./mapa init ../MyProject
cp /path/to/genome.fa ../MyProject/reference/
nano ../MyProject/project.env
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Fill in the empty settings of `project.env`:

| Setting  | Meaning                                                                                                                  |
|----------|--------------------------------------------------------------------------------------------------------------------------|
| `REF`    | `reference/genome.fa`                                                                                                    |
| `RAWDIR` | full path of the folder with your FASTQs (only read, never changed)                                                      |
| `PLOIDY` | `2` for most species, also bread wheat; `4` only for autopolyploids such as potato                                       |
| `INBRED` | `yes` for selfing lines (barley, lupin): heterozygous calls become missing. `no` for outcrossers (maize, trees, animals) |

`MIN_ROOT_FREE_GB` may stay empty. All other settings are explained in
[config/defaults.env](config/defaults.env).

3. Get the Docker images and test the server
--------------------------------------------

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ bash
./mapa images
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

It prints the `docker pull` commands for what is missing. Run those, then send a
tiny made-up species through every step; the VCF is compared with the known
truth:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ bash
./mapa selftest ../mapa_test
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

4. Run
------

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ bash
./mapa reads --propose > ../MyProject/samples.txt
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Open `samples.txt` and check the names. Then:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ bash
./mapa reads
./mapa preflight
./mapa run index
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

When `./mapa status` shows `index` with a ✔:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ bash
./mapa plan --write
./mapa callset all ../MyProject/samples.txt
./mapa auto --callset all
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

`auto` works in the background, so you can log out. Look at any time with
`./mapa status`; it always names the next command.

5. Choose the thresholds
------------------------

`auto` stops when the plots are ready. Open `joint/all/stats/filter_metrics.png`
in your project ([how to read
it](docs/GUIDE.md#choosing-the-filter-thresholds)), choose your cuts and
continue. Example values, not defaults:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ bash
./mapa thresholds --callset all QD_MIN=20 MQ_MIN=50 FS_MAX=60 SOR_MAX=2 QUAL_MIN=140 MQRS_MIN=-2.5
./mapa auto --callset all
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

**Your result:** `MyProject/joint/all/final/MyProject.all.vcf.gz`, with its
index (`.csi`) and the settings used (`.settings.txt`).

With Claude
-----------

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ bash
claude --add-dir ../MyProject
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Started in this folder, [Claude Code](https://claude.com/claude-code) becomes
the Mapping Agent. It sees the live status and knows every step. Just ask:

>   *"I'm new here, help me set up my project"* · *"Where are we?"* · *"Why did
>   hc fail?"* · *"Which thresholds fit my plots?"*

It asks before it starts steps, sets thresholds or deletes results. Skills,
safety hooks and servers with a small system disk:
[docs/AGENT.md](docs/AGENT.md).

Something went wrong?
---------------------

| `./mapa status`     | what is done, running, failed, and what comes next |
|---------------------|----------------------------------------------------|
| `./mapa log STEP`   | the end of the log and the failed jobs             |
| `./mapa check STEP` | tests every output of a step                       |
| `./mapa help`       | all commands                                       |

Common problems: [docs/GUIDE.md](docs/GUIDE.md#when-something-fails). What
earlier projects taught us: [LESSONS.md](LESSONS.md).

Folder map
----------

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
mapa          the command          docs/      guide, agent, metro map
pipeline/     steps and tools      tests/     selftest with a known truth
config/       settings, examples   .claude/   agent, skills, hooks
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

## License

[MIT](LICENSE). The tools it runs (GATK, fastp, bwa-mem2, samtools, bcftools) have their own licenses.
