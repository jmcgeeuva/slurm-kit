---
name: slurm-rightsize
description: Right-size Slurm requests from measured usage. Never resize from a single seff email - always call slurm_efficiency first, since other array tasks and runs of the same job can peak far higher - compares requested vs peak memory, CPU efficiency, runtime vs time limit and GPU memory/utilization across all past runs of a job (including array tasks), recommends the partition and GPU type/count that fit the measured GPU memory and started soonest for you, then rewrites the batch script's --mem, --cpus-per-task, --time and --gres so new launches request what they use. Use when the user pastes a seff or "Memory Efficiency" job email, asks about memory/CPU efficiency or wasted allocation, wants jobs to queue faster, asks which GPU or partition to use, or wants to cost fewer service units, or before launching a large array or sweep.
license: MIT
compatibility: Needs the slurm MCP server from this plugin; uses sacct accounting (works where seff works).
---

# Right-size job requests

A seff email shows one job. Sizing from one run is risky: array tasks and inputs differ. This skill sizes from every recorded run of the same job name.

Smaller, accurate requests start sooner (the scheduler and backfill fit them into gaps), use fewer allocation units where sites charge by memory and cores, and leave room for others.

## 1. Measure

- If the user pasted an email or a job id: `slurm_efficiency job_ids: ["<id>"]` for that job (an array id covers all its tasks), then `slurm_efficiency name: "<job name>"` for every run in the window (`days: 30` for more history).
- How many SUs were used (per job, this year): `slurm_su` (`since: "2026-01-01"`), not `slurm_efficiency`.
- For a general review: `slurm_efficiency` (default 7 days, sorted by unused memory-hours).

## 2. Read it with care

- **Memory:** recommended `--mem` = largest observed peak × 1.2, at least peak + 2G. Never lower a job that has ever run out of memory (`raise` in the table).
- **Peak equal to the request without running out** ("keep"): the cgroup counts file cache, which fills whatever you give it. The real need is unknown. Keep the value, or test one run lower and look for OOM before changing the rest.
- **Peaks vary a lot across array tasks:** the tool names the heaviest tasks. Look up which inputs they ran (`SLURM_ARRAY_TASK_ID` mapping in the script). Better than sizing every task for the worst one: split the heavy inputs into their own submission with a larger `--mem`, and size the rest from the median.
- **CPUs:** low CPU efficiency on a GPU job usually means the request is bigger than the data loader uses. Recommended count = 90th-percentile use × 1.5. Keep at least `num_workers + 1` of the data loader. If CPU efficiency is high and GPU utilization low, the job is input-bound: more CPUs, not fewer.
- **Time:** recommended = longest run × 1.5. If runs hit the limit, use a chain (`slurm-chain`), not a longer limit.
- **GPU (`→ --gres`):** the tool takes the job's peak GPU memory per GPU × 1.2 and lists the partitions and GPU types you have used that hold it. It ranks them by how soon your own jobs started there (`slurm_waits`, median wait, coarse ranges: ≤15 min, ≤1 h, ≤4 h), then picks the smallest GPU in the fastest range, so it doesn't burn a large GPU when a smaller one starts as soon. It suggests fewer GPUs only when each one was mostly idle (data parallel jobs). To decide a GPU count from speed rather than idle time, run short tests at two counts and use `slurm_scaling` (see `slurm-launch`). Before switching GPU type, check an environment works there (`slurm-gpu-envs`), and say the wait figures are history, not a promise.
- **GPU memory the table doesn't know** (a site-specific gres name): add it under `gpu_mem` with `slurm_config` (GB per GPU), then rerun.
- **Totals line:** the share of requested memory and CPU that was used, and what applying the recommendations would have freed. Use it to show the user the size of the gain before going job by job.
- Confidence comes from the number of runs. With fewer than 3, say the numbers are a first estimate.

## 3. Apply

1. Find the script: the job name's `#SBATCH --job-name`/`-J` in the project, or the submit command in the project notes.
2. Show a diff of the `#SBATCH --mem`, `--cpus-per-task` (and matching `num_workers` if the script derives it), `--time`, `--partition` and `--gres` lines, with the numbers that justify each. Change only those lines, and only after the user says yes.
3. For a one-off test before editing the script, submit with overrides: `slurm_submit` with `mem`, `cpus_per_task`, `time`, `partition`, `gres` (command-line values override `#SBATCH` lines).
4. After the next batch finishes, run `slurm_efficiency` on it again: no `OUT_OF_MEMORY`, efficiency up. If anything ran out of memory, restore the previous value for that job and say so.

Don't resubmit or cancel running jobs to resize them; apply the change to the next launch.
