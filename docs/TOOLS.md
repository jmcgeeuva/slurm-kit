# MCP tools

The `slurm` MCP server (`mcp/slurm-mcp`) exposes these tools. You rarely call them by name: ask in plain words and the agent picks them. Arguments in parentheses are optional unless noted.

## Setup

| Tool | Arguments | What it does |
|---|---|---|
| `slurm_config` | `host`, `account`, `out_root`, `workdir`, `project` (set `host`/`account`/`out_root`/`env_setup` for one project only), `gpu_scout`, `scout_min_pending`, `env_setup`, `envs`, `env_groups`, `project_envs`, `projects`, `env_declined`, `env_build`, `gpu_mem`, `gpu_cap`, `launch_partitions`, `gpu_idle_hours`, `launcher_model`, `triage_model` | Shows the config, or saves the given settings. See [CONFIG.md](CONFIG.md). |
| `slurm_check` | | Checks the cluster is reachable and Slurm is on `PATH`; prints user, host and Slurm version. |

## Watching jobs

| Tool | Arguments | What it does |
|---|---|---|
| `slurm_queue` | `project` | Your running and pending jobs, with project, partition, nice value and node or pending reason. |
| `slurm_progress` | `project` | One row per job: epoch/iteration, loss, status, current GPU use per GPU (`sstat`) and latest validation, parsed from each running job's log (plain text, JSON lines, Hugging Face Trainer dicts, timm). Three cluster calls however many jobs run. Ends with a `WATCH:` line for repeated updates: `continue`, `pause <minutes>` (only queued jobs left; check again around the predicted start) or `stop` (nothing left). |
| `slurm_tail` | `job_id` or `path`, `lines` | Last lines of a job's log, or of any log file. |
| `slurm_history` | `days` (default 2) | Your finished jobs with state, exit code, elapsed time and end time. |
| `slurm_doctor` | `days`, `max_failed` | Jobs that will never start or are capped, jobs that ended badly with the likely cause from the log, job names queued twice, and running GPU jobs (20+ min) that never touched their GPU, are idle now or under 15% per GPU, with the time left before the site's idle limit when `gpu_idle_hours` is set. |

## Launching

| Tool | Arguments | What it does |
|---|---|---|
| `slurm_plan` | `name` or `job_ids`, `days`, `gpus`, `gpu_mem`, `cpus_per_task`, `mem`, `time`, `headroom`, `script`, `script_args`, `export`, `by_task`, `remote_dir`, `envs`, `same_env`, `light`, `max_su_per_hour` | Sizes a run from measurements (past runs of a job name, or a smoke-test job): GPU memory per GPU (peak + 5%), `--mem` (peak × 1.2, at least peak + 4G; peak × 1.5 and a `STALE MEASUREMENTS` line when the runs were submitted outside slurm-kit, used another environment, ran older code or are over 30 days old), `--cpus-per-task` (busy cores × 1.5) and `--time`. With `script` plus `script_args`/`export`, only past runs of that exact submission are measured; `by_task` sizes each array task from its own past runs and groups them into at most 3 requests. Lists every GPU type you can use that holds it (GPUs, CPUs and RAM per node, partition time limit, working environment), ranked by what fits on a node right now and your own queue waits, near-ties going to the cheaper GPU. Shows SU per hour per GPU type from the partitions' `TRESBillingWeights` (Slurm's sum of CPU, memory and GPU weights) and the cost if the job uses its whole time limit; `max_su_per_hour` leaves out pricier types. GPU slices (MIG) are offered as an alternative when a 1-GPU run fits one, and included in the request with `light: true` (inference, evaluation, small models). Returns `slurm_submit` arguments that submit to all of them at once, with `--constraint` where a partition mixes GPU sizes. With `script`, adds a `sbatch --test-only` start estimate. An Environment section gives the `pick-env.sh` line for the script, GPU types left out because none of the project's environments supports them, and a question when another environment could be paired; `same_env` keeps every task in one environment. |

## Changing jobs

| Tool | Arguments | What it does |
|---|---|---|
| `slurm_git_push` | `repo` (required), `paths` (required), `message` | Commits and pushes launch files only (batch scripts, shell scripts, `.gitignore`) in a local repository, so the background launcher needs no Bash permission for git. Refuses training code, configs and data. |
| `slurm_submit` | `script` (required), `remote_dir`, `script_args`, `partition`, `gres`, `time`, `constraint`, `job_name`, `mem`, `cpus_per_task`, `dependency`, `array`, `export`, `keep_script_output`, `chain`, `allow_duplicate`, `no_env`, `any_gpu`, `git_pull` | `git pull --ff-only` in `remote_dir`, then `sbatch` with output under `out_root/<project>/logs` (or the script's own paths with `keep_script_output`). `array` sets `--array` (e.g. `0-11`, `0-99%10`); `export` passes environment variables (`--export=ALL,KEY=value`). Refuses a second job with the same name unless `allow_duplicate`, a script that runs Python without activating an environment (`no_env`), and a job that could land on a GPU type its environment is known not to support (`any_gpu`); support it can't tell doesn't stop a job. Retries safely when the controller is busy (checks the queue first). `chain: N` submits N links joined by `afterany`. |
| `slurm_cancel` | `job_ids` (required) | Cancels the listed job ids only. |
| `slurm_priority` | `raise`, `lower`, `lower_rest`, `dry_run` | Sets nice 0 on pending jobs matching `raise` and 500000 on `lower`; no arguments shows current values. |

## Sizing and GPUs

| Tool | Arguments | What it does |
|---|---|---|
| `slurm_efficiency` | `days`, `job_ids`, `name`, `headroom`, `top` | Groups finished runs by job name (array tasks included) and recommends `--mem` (peak × 1.2, at least peak + 4G), `--cpus-per-task`, `--time`, and a partition plus `--gres` (the GPU type that holds the measured GPU memory and started soonest for you; fewer GPUs when they sat idle). Starts with totals: share of requested memory and CPU used, and what the recommendations would free. Never lowers memory for a job that ran out of it. Long ranges are queried in 30-day windows. |
| `slurm_replay` | `days`, `min_prior`, `safe` | How much slurm-kit would have saved you. It replays your finished jobs from the last N days, sizing each only from the earlier runs of the same submission, and compares memory, CPU and time requests and the failures they would have caused with what you requested. Totals only, no job names. |
| `slurm_scaling` | `job_ids`, `threshold` (0.8), `per_gpu_batch` (true), `total_steps`, `total_samples` | Compares short test runs of one script at different GPU counts: throughput read from each log (samples/tokens per second, `it/s`, or step numbers with timestamps), speedup, scaling efficiency and GPU use. Recommends the largest GPU count still at the threshold efficiency, flags a GPU left idle even at one GPU (fix data loading first), and with `total_steps`/`total_samples` gives a time limit with a 25% buffer. |
| `slurm_su` | `days` (30) or `since` (a date), `top` | Service units used: total, mean, median, 90th percentile and largest per job, GPU-job share, and breakdowns by partition, job name and month. Computed as each job's Slurm billing rate × run time from one light `sacct` read; your site's allocation ledger may charge differently. |
| `slurm_waits` | `days` (default 30) | Your own queue waits (start minus eligible time, so dependencies don't count): median, 90th percentile and longest by partition and GPU type/count, and by requested time limit. |
| `slurm_env_audit` | `action` (`run`/`show`), `envs` | Which conda environment supports which GPU type, read from each environment's PyTorch on the login node: Python, PyTorch, CUDA build, compiled GPU architectures, compatible GPUs (inferred or verified), problems and what isn't known. Submits no job and changes no environment; writes one facts file in your cluster home for `pick-env.sh`. |
| `slurm_env_build` | `action` (`plan`/`create`/`collect`), `base`, `name`, `gpu_types`, `remote_dir`, `script`, `torch`, `cuda`, `packages`, `pins`, `partition`, `user_request` | Builds a new environment for GPU types the project's one can't run on. `plan` shows packages and commands and changes nothing; `create` needs your approval; `collect` audits the result and pairs it if it supports the GPUs. Never changes an existing environment. |
| `slurm_env_probe` | `action` (`submit`/`collect`/`show`), `gpu_types`, `envs`, `partition`, `time` | Optional, submits jobs. Tests each conda environment on each GPU type with a tiny job and saves the result matrix. |
| `slurm_availability` | `partitions`, `script`, `remote_dir`, `gres`, `time`, `envs` | GPU scout (on by default; `gpu_scout: "off"` disables it): free and in-use GPUs per partition and type, pending demand, your caps, fair-share and upcoming reservations, as totals only; with a script, a start estimate per candidate partition via `sbatch --test-only`. |
