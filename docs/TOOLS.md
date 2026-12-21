# MCP tools

The `slurm` MCP server (`mcp/slurm-mcp`) exposes these tools. You rarely call them by name: ask in plain words and the agent picks them. Arguments in parentheses are optional unless noted.

## Setup

| Tool | Arguments | What it does |
|---|---|---|
| `slurm_config` | `host`, `account`, `out_root`, `workdir`, `gpu_scout`, `scout_min_pending`, `env_setup`, `envs` | Shows the config, or saves the given settings. See [CONFIG.md](CONFIG.md). |
| `slurm_check` | | Checks the cluster is reachable and Slurm is on `PATH`; prints user, host and Slurm version. |

## Watching jobs

| Tool | Arguments | What it does |
|---|---|---|
| `slurm_queue` | `project` | Your running and pending jobs, with project, partition, nice value and node or pending reason. |
| `slurm_progress` | `project` | One row per job: epoch/iteration, loss, status and latest validation, parsed from each running job's log (plain text, JSON lines, Hugging Face Trainer dicts, timm). |
| `slurm_tail` | `job_id` or `path`, `lines` | Last lines of a job's log, or of any log file. |
| `slurm_history` | `days` (default 2) | Your finished jobs with state, exit code, elapsed time and end time. |
| `slurm_doctor` | `days`, `max_failed` | Jobs that will never start or are capped, jobs that ended badly with the likely cause from the log, and job names queued twice. |

## Launching

| Tool | Arguments | What it does |
|---|---|---|
| `slurm_plan` | `name` or `job_ids`, `days`, `gpus`, `gpu_mem`, `cpus_per_task`, `mem`, `time`, `headroom`, `script`, `remote_dir` | Sizes a run from measurements (past runs of a job name, or a smoke-test job): GPU memory per GPU, `--mem`, `--cpus-per-task` (peak × 1.2, busy cores × 1.5) and `--time`. Lists every GPU type you can use that holds it (GPUs, CPUs and RAM per node, partition time limit, working environment), ranked by what fits on a node right now and your own queue waits. Returns `slurm_submit` arguments that submit to all of them at once, with `--constraint` where a partition mixes GPU sizes. With `script`, adds a `sbatch --test-only` start estimate. |

## Changing jobs

| Tool | Arguments | What it does |
|---|---|---|
| `slurm_submit` | `script` (required), `remote_dir`, `script_args`, `partition`, `gres`, `time`, `constraint`, `job_name`, `mem`, `cpus_per_task`, `dependency`, `chain`, `allow_duplicate`, `git_pull` | `git pull --ff-only` in `remote_dir`, then `sbatch` with output under `out_root/<project>/logs`. Refuses a second job with the same name unless `allow_duplicate`. Retries safely when the controller is busy (checks the queue first). `chain: N` submits N links joined by `afterany`. |
| `slurm_cancel` | `job_ids` (required) | Cancels the listed job ids only. |
| `slurm_priority` | `raise`, `lower`, `lower_rest`, `dry_run` | Sets nice 0 on pending jobs matching `raise` and 500000 on `lower`; no arguments shows current values. |

## Sizing and GPUs

| Tool | Arguments | What it does |
|---|---|---|
| `slurm_efficiency` | `days`, `job_ids`, `name`, `headroom`, `top` | Groups finished runs by job name (array tasks included) and recommends `--mem` (peak × 1.2), `--cpus-per-task`, `--time`, and a partition plus `--gres` (the GPU type that holds the measured GPU memory and started soonest for you; fewer GPUs when they sat idle). Starts with totals: share of requested memory and CPU used, and what the recommendations would free. Never lowers memory for a job that ran out of it. Long ranges are queried in 30-day windows. |
| `slurm_waits` | `days` (default 30) | Your own queue waits (start minus eligible time, so dependencies don't count): median, 90th percentile and longest by partition and GPU type/count, and by requested time limit. |
| `slurm_env_probe` | `action` (`submit`/`collect`/`show`), `gpu_types`, `envs`, `partition`, `time` | Tests each conda environment on each GPU type with a tiny job and saves the result matrix. |
| `slurm_availability` | `partitions`, `script`, `remote_dir`, `gres`, `time` | GPU scout (on by default; `gpu_scout: "off"` disables it): free and in-use GPUs per partition and type, pending demand, your caps, fair-share and upcoming reservations, as totals only; with a script, a start estimate per candidate partition via `sbatch --test-only`. |
