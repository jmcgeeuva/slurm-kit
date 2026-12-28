# Changelog

## [Unreleased]
### Added
- Per-project config: `slurm_config` takes a `project` argument to set `host`, `account`, `out_root` or `env_setup` for one project, stored under `projects` and laid over the global values. Once any project is set, the first time slurm-kit meets a project it has no entry for it shows the global settings and asks whether they are right for it before running, so a new project can't silently inherit the wrong cluster. A project it already picks an environment for counts as known. Without any project set, nothing changes: one global config, no questions. See [CONFIG.md](docs/CONFIG.md#per-project-settings).
### Changed
- `--mem` is never less than the measured peak + 4G (was + 2G), in `slurm_plan`, `slurm_efficiency` and `slurm-rightsize`. A small job saves almost nothing from a tighter limit, while running out costs a retry and a second wait. In a real run, a 2-minute smoke test measured at 7.5G was sized to 9G and peaked at exactly 9G, while the same code had peaked at 9.9G minutes earlier with more memory allowed.
- `slurm_plan` prints `STALE MEASUREMENTS` and sizes `--mem` at peak × 1.5 (instead of × 1.1–1.2) when the measured runs may not describe this one: they were submitted outside slurm-kit (no commit stamp, so the code they ran is unknown), they used a different environment variable (`CONDA_ENV` and the like) than this run exports, the code changed, or the newest is more than 30 days old. The code-change check alone could not see runs submitted by hand, and nothing noticed a switch from PyTorch 2.5 to 2.11 (`bound` → `bound-blackwell`), which raised the same smoke test's memory by a third.
- With `script` and `export`, `slurm_plan` falls back to runs that differ only in that environment variable when no run matches exactly, instead of reporting no measurements; the change is named in `STALE MEASUREMENTS`.

## [0.19.0] - 2026-12-24
### Changed
- Nothing is preset on install. `host`, `account`, `out_root` and `env_setup` start empty, and the tools return the setup questions for the agent to ask instead of running. `slurm_check` offers the accounts, scratch folder and conda modules it finds. `"none"` is a valid answer for the account and `env_setup`.
- The demo cluster is used only when you choose it. A config that says `demo` from an older version counts as not set up, because demo used to be saved as the default.
- `slurm_plan` asks which environment a project uses even before the first audit.
### Added
- `slurm_submit` refuses a script that runs Python without activating an environment (`no_env: true` when the job needs none). In a real run, such a job failed after 5 seconds with `python: command not found`. It now pulls first and then checks the script the job will run.
- `slurm_submit` refuses a job that could land on a GPU type its environment is known not to support, and names the constraint that avoids it. Before, it only warned, after submitting, and looked only at the arguments, not at the script's own `#SBATCH` lines. `any_gpu: true` submits anyway. It still only warns when the script uses `pick-env.sh` and no node feature separates the GPU types, or when the script names or excludes nodes.

## [0.18.0] - 2026-12-23
### Added
- `slurm_env_build`: builds a conda environment for GPU types the project's environment can't run on. `plan` shows the packages and exact commands and changes nothing. `create` runs them only with your approval, under a new name. `collect` audits the result and pairs it if it supports the GPUs. It creates the environment next to the one it is based on, because conda's default can be a scratch folder that gets purged. It takes only the packages your project imports, with the versions Python really loads (conda and pip can leave conflicting records), prefers a PyTorch build already seen to support those GPUs in one of your environments, and names what it leaves out (packages compiled against PyTorch, or installed from git or a URL). Existing environments are never changed.
- GitHub Actions runs the tests on Python 3.9 to 3.15 on Linux, and on macOS.
- `env_build: "job"` builds in a CPU job, for sites that don't allow installs on login nodes.

### Changed
- `slurm_plan` warns, with the package versions that differ, when tasks of an array could run in different environments, and the launcher keeps an array in one environment unless you say mixing is fine. The same evaluation scored two points differently in two real environments.
### Fixed
- The server crashed at start on Python 3.9 to 3.11, although 3.9 is the stated minimum.
- `max_su_per_hour` let a GPU type through when it also sat in a partition that lists no price.

## [0.17.0] - 2026-12-23
### Added
- `slurm_env_audit`: which conda environment supports which GPU type, from the GPU architectures its PyTorch was compiled for. It runs on the login node, submits no job and changes no environment. Results are "inferred" until a job completes on that GPU, then "verified". The only setup is `env_setup`.
- Environment groups (`env_groups`, `project_envs`, `env_declined`). When a project's environment doesn't support a GPU type and another one with the same Python does, `slurm_plan` compares the packages the project's code imports and asks once whether to pair them, naming anything the other one lacks. Groups are shared by all projects; facts are kept per cluster.
- `slurm_plan` prints the environment line for the batch script, and takes `envs` and `same_env` (keep every task in one environment, for runs that are compared with each other). `gpu_cap` names the compute capability of GPU types the built-in table lacks.
- `tests/test_envs.py` and a fake Slurm in `tests/fakeslurm`.
### Changed
- `pick-env.sh` takes a list of environments (`source scripts/pick-env.sh main main-cu128`) and activates the first one that supports the GPU the job got. If none does, it stops the job with a clear message before any code runs. Scripts with `"10.0:env"` rules keep working.
- The launcher replaces the script's `conda activate` line with `pick-env.sh` and commits it as a launch change.
- If the user can't be asked, the launcher uses only what was already approved and reports the open question.
### Fixed
- The duplicate check, the retry after a busy scheduler, `slurm_cancel`, `slurm_doctor` and the planner's view of your own jobs missed jobs in hidden partitions, which some sites use for each GPU type. They now read all partitions.
- `slurm_plan`, `slurm_submit` and `slurm_availability` accepted a GPU type when any probed environment worked there, even one the job doesn't use. They now check the project's own environments. In a real sweep, a task landed on a GPU its environment didn't support and failed after 21 seconds.
- `pick-env.sh` ended the job under `set -o pipefail` when `nvidia-smi` was missing, and needed `conda init` even when `conda` was on `PATH`.

## [0.16.3] - 2026-12-23
### Changed
- `raw_sbatch` and `raw_scancel` take `redirect` (default) or `passthrough`; the old value `allow` is renamed. `slurm_config` still accepts `allow` and saves it as `passthrough`. A config file edited by hand that still says `allow` is treated as `redirect`, the safer setting, until you change it.
### Added
- `.skillspector-baseline.yaml`: the remaining SkillSpector findings (the server and tests running subprocesses, the bundled hook), each with the reason it was accepted. Scanners apply it only when asked (`--use-shipped-baseline`).

## [0.16.2] - 2026-12-23
### Changed
- The `slurm-launcher` and `slurm-triage` agents list their tools. Triage gets read-only tools only, and neither agent has Bash.
- The Agent Plugins manifests (`plugin.json`, `mcp.json`, `hooks.json`) follow the 1.0.0 schema, which more clients load; `displayName` is gone.
- The environment probe writes its script to a unique temp file (`mktemp`) and removes it on exit, instead of a fixed name in `/tmp`.
- The local install no longer appends to your shell startup file: load the Python module before starting the agent.
- Docs, the hook's docstring and the guard tests are worded so security scanners don't mistake the guard's own block-list for dangerous commands. The guard and its tests are unchanged in what they check.

## [0.16.1] - 2026-12-23
### Fixed
- The GPU-memory margin for variable runs (× 1.25) applied when different array tasks needed different GPU memory, which is not variability. On a 12-task sweep peaking at 41G, that asked for 51G and left out every 48G GPU, sending the sweep to GPUs that bill about 3× as much. The margin now applies only when runs of the same task vary, and the plan's label says when it is used. On the 90-day replay, GPU-memory failures go from 4.7% to 4.9%.

## [0.16.0] - 2026-12-22
### Added
- Code-change check. `slurm_submit` stamps each job with the commit it ran (`--comment=slurm-kit@<commit>`; Slurm keeps it in the submit line in its accounting). `slurm_plan` compares the last measured run's commit with the code about to run. If anything besides launch files and docs changed, it prints `CODE CHANGED`, and the launcher smoke-tests before the real run instead of trusting the old measurements. A replay of 880 real jobs traced most memory and GPU failures to the same command suddenly needing much more, up to 21×. That is a code or data change, and no margin absorbs it.
- One automatic retry (`auto_retry`, default true). A job that runs out of memory is relaunched once with twice the memory that ran out. One that runs out of GPU memory gets the next GPU size up (1.5× the GPU it failed on, found from CUDA out-of-memory in its log). One that hits its time limit gets more time. `slurm_submit retry_of` refuses to retry a job that was itself a retry, unless the user asks. On the replay, one retry cut final failures from 5.3% to 2.6% (memory) and from 4.7% to 1.7% (GPU).
### Changed
- The memory floor after an out-of-memory run is 2× the request that ran out (was 1.5×).

## [0.15.1] - 2026-12-22
### Changed
- `--time` is now the longest run × 1.5 with at least 1 hour of slack, or × 3 when run times vary (longest > 1.25 × median). Tuned with `slurm_replay` on 880 real jobs: the margins were picked on half the job names and checked on the other half. Time-limit failures fell from 3.4% to 1.0%. The limit doesn't change what a job is billed; a longer one can wait longer for backfill.

## [0.15.0] - 2026-12-22
### Added
- `slurm_replay`: replays your finished jobs, sizing each only from the earlier runs of the same submission, and compares the result with what you requested. It reports memory and CPU efficiency, GB-hours and core-hours, and how many jobs the replayed request would have failed (out of memory, time limit, GPU memory). It can also replay safe mode. Reruns of a job name with new arguments count as unmeasured: slurm-kit smoke-tests those instead of sizing them from other runs. Totals only.
### Changed
- Job names whose runs vary a lot get wider margins. If peak memory varies more than 1.5× across runs, the margin is × 1.5. If GPU memory varies more than 1.3×, GPU memory is + 25%. If run time varies more than 1.5×, the time limit is twice the longest run.
- `slurm_plan array: "10,11"` sizes just those tasks from their own past runs, so relaunching part of an array no longer gets the whole sweep's sizes. The launcher passes `array` for arrays and relaunches.

## [0.14.1] - 2026-12-22
### Fixed
- One CPU is no longer forced on tasks that are faster with more. When a task's runs at N CPUs took ≥ 1.2× as long as its runs with more CPUs, `slurm_plan` requests the smallest CPU count that was faster. CPU usage alone couldn't show this: in a real sweep, tasks at 1 CPU used only 0.4–0.9 of it, yet took 1.6–3× as long as with 2–4 CPUs, and two of them hit their time limit.
- `--time` comes from runs with the CPU count being requested (when there are at least two). It is the longest × 1.5, with at least 15 minutes of slack, so one slow run doesn't hit the limit.

## [0.14.0] - 2026-12-22
### Added
- Fast-failure limit. `slurm_submit` refuses a job after `max_fast_failures` submissions in a row (default 2; `0` turns it off) failed within 10 minutes without a task completing. It refuses until the user asks for it in their own words (`user_request`). Submissions that were only cancelled don't count. This stops a session from resubmitting the same failing job over and over.
- `gpu_choices` config: GPU types the user chose to block or allow, per job name.
### Changed
- GPU types are no longer left out automatically. When a GPU type keeps failing for a job, `slurm_plan` asks the user "GPU type X keeps failing for <job>. Do you want to block it?", and the launcher stops and passes the question on. The 0.13.1 rule that kept established jobs on GPU types they had completed on is removed, along with its `allow_new_gpus` option.

## [0.13.2] - 2026-12-22
### Added
- Cancel guard. `slurm_submit` tags every job it submits (`--comment=slurm-kit`). `slurm_cancel` refuses a tagged job unless `user_request` carries the user's own words asking for the cancel. Jobs pending with `DependencyNeverSatisfied` are exempt, since they can never start. The safety hook sends raw `scancel <id>` to `slurm_cancel`; `raw_scancel: allow` turns that off. This happened in a real launch: the main session cancelled the launcher's correctly sized jobs and resubmitted them oversized.

## [0.13.1] - 2026-12-22
### Fixed
- `slurm_plan` leaves out GPU types where this job failed within 2 minutes and never completed. That is usually an environment that doesn't support the GPU. A real sweep lost 6 of 12 tasks on B200 nodes.
- An established job (5 or more completed runs) stays on GPU types it has completed on, unless the environment probe says a new type works or `allow_new_gpus: true` is passed. Runs whose accounting names no GPU type take it from a single-type partition.
- Memory floors from node out-of-memory failures were lost whenever the last log searched had no match (`grep` exited 1).
- `slurm_doctor` reads CUDA "named symbol not found" as an environment that doesn't support the GPU.
- `slurm-launch`: the main session passes the launcher's result on and never resizes, cancels or resubmits its jobs. Concerns go back to the launcher.
- Batch-script comments naming a memory size that failed apply only when nothing is measured.

## [0.13.0] - 2026-12-22
### Added
- `slurm-creator` skill: writes a ready-to-submit batch script for any request (training, evaluation, benchmarks, sweeps as job arrays, preprocessing), with every resource line from `slurm_plan` and a sizing comment saying where each number came from. Asks once for the Slurm account when none is configured, offering the ones the cluster lists, and saves it. Tested on 3 cases against no skill: 22/22 checks passed with the skill and 11/22 without.
- Safe mode: `slurm_plan safe: true`, or `safe_mode: true` in the config, for runs that must not fail and can wait. Memory is set to at least the measured peak × 1.5, CPUs × 1.5 (at least + 1), GPU memory + 15%, and time to twice the longest run. The launcher and `slurm-creator` use it when the user asks.
- CPU-only planning: `slurm_plan gpus: 0` lists the partitions without GPUs that fit, leaving out multi-node, large-memory (unless needed) and ones that cost more than twice the cheapest per hour.
- `slurm_check` lists the accounts you can charge.

## [0.12.0] - 2026-12-22
### Added
- Node out-of-memory failures: a job that dies early with "Cannot allocate memory" while using far less than its request is diagnosed by `slurm_doctor` as the node running out (other jobs, or memory reserved by data-loader workers), not the request being too small. `slurm_plan` then raises that job's (or array task's) `--mem` to 1.4× the request that failed, and `slurm-watch` relaunches those tasks once (`relaunch_on_node_oom`, default true). Found on a real sweep: two tasks at 23G failed in 36 s on a packed node while using 2–4G.
- The launcher reads the batch script's comments for memory sizes that failed (which measurements can't see) and requests 1.1 × that size where the plan is lower. Otherwise it uses the plan's numbers exactly; a real relaunch had requested 90G, then 64G and 2 CPUs (the script's own values) against a plan of 33G and 1 CPU.
### Fixed
- `by_task` tables show the measured peak, not the request divided by the margin.
- `slurm_doctor` finds a node-memory error anywhere in the log, not only in the last 80 lines.

## [0.11.0] - 2026-12-22
### Added
- Repeated progress updates turn themselves off. `slurm_progress` ends with a `WATCH:` line, and `slurm-watch` acts on it:
  - `continue` while a job runs;
  - `stop` once every job has finished (or only jobs that can never start are left);
  - `pause <minutes>` while only queued jobs remain. It replaces the recurring updates with one check around Slurm's predicted start (capped by `watch_max_pause_hours`, default 6), and restarts them when a job is running.
- Config: `watch_auto_stop` (default `true`; `false` keeps updates running until you stop them), `watch_recheck_minutes`, `watch_max_pause_hours`.
### Changed
- `slurm_progress` makes three cluster calls however many jobs run (one `squeue`, one batched log read, one `sstat`), instead of two more per running job.
### Fixed
- GPU use for array tasks in `slurm_progress` and `slurm_doctor`: `sstat` names them by raw job id, so they always showed as unknown.

## [0.10.0] - 2026-12-22
### Changed
- Single-threaded jobs get 1 CPU: when the 90th-percentile busy cores is at most 1.15 (1.35 for GPU jobs, where the GPU does the work), `slurm_plan` and `slurm_efficiency` request 1 CPU instead of rounding 1.05 × 1.5 up to 2.
- Memory margin × 1.1 instead of × 1.2 for jobs measured 10+ times whose largest peak is within 10% of the 90th percentile.
- `slurm_plan by_task` prints ready `slurm_submit` arguments for each group, and the launcher submits one array per group.
### Fixed
- `by_task` grouping picked the first split that beat the previous one by 5% instead of the best split, which could put a small task in the large group.

## [0.9.0] - 2026-12-22
### Added
- `slurm_plan` measures only past runs of the same submission when given `script` with `script_args`/`export` (read from sacct's SubmitLine), so a sweep is sized from that sweep and not from every job sharing its name.
- `slurm_plan by_task: true` sizes each array task from its own past runs and groups the tasks into at most 3 requests, one array per group.
### Changed
- GPU memory is sized as the measured peak + 5% (at least + 2G) instead of × 1.2: a peak is already a high-water mark, and the wider margin pushed 41G jobs off 48G GPUs onto ones that bill 2–4× more.
### Fixed
- Cluster commands no longer inherit the server's input: `ssh` (and other commands) could read and swallow a tool call that arrived while another was running, which then hung until the client gave up after 30 minutes. `ssh -n` and an empty stdin for every command; regression test in `tests/test_mcp_stdin.py`.
- A login node out of processes or memory gives a clear error at once.
- The launcher and triage agents are no longer forced into the background: run that way, a session with nothing else to do could end before the launcher reported back, and the launch was lost. The main agent backgrounds them only when it has other work.
- `slurm_plan` and `slurm_submit` accept `script_args` as one string and `export` as `K=V,K2=V2`.
- Usage reads skip continuation lines of multi-line submit commands.

## [0.8.0] - 2026-12-22
### Changed
- `slurm-launch` is now a short handoff (360 words, was 1,568): the launch steps live in the `slurm-launcher` agent, so they load only in the background agent and not in your main session. It also covers relaunching a failed job.
- The launcher no longer waits for the smoke test: it queues the smoke test and the real run together, the real run with `afterok` on the smoke test, so a broken script never reaches the full allocation and the launch returns at once. The real run is sized from the code and estimates until the smoke test's measurements exist.
- The launcher commits with the new `slurm_git_push` tool instead of Bash (background agents can't ask for Bash permission, and git was denied in half of the benchmark runs), cancels a smoke test that hasn't started after 10 minutes instead of waiting, only reuses a script that runs the requested command, and is done only once the real run is submitted.
### Added
- The safety hook turns away raw `sbatch` in the shell and points the agent to `slurm-launch` (`raw_sbatch: allow` turns this off). In the benchmark, agents given a shell with Slurm on it skipped the plugin entirely.
- `slurm_git_push`: commit and push launch files only; refuses training code, configs and data.

## [0.7.1] - 2026-12-22
### Added
- `slurm_submit` takes `array` (`--array`), `export` (environment variables) and `keep_script_output`. Found on a real launch: a job array that set its sweep through an environment variable could not be submitted through the tool.
### Fixed
- `slurm_submit` runs `env_setup` before `sbatch`. Over a non-interactive SSH connection the shell lacks the module/conda setup of an interactive login, and jobs that `source activate` an environment failed within seconds (found on a real launch).
- `slurm_availability` no longer shows "No reservations in the system" as a reservation row.

## [0.7.0] - 2026-12-21
### Added
- Background agents: `slurm-launcher` runs a whole launch (script, smoke test, scaling check, plan, submit) and returns a summary of at most 12 lines plus a record in `.slurm-kit/launches.md`; `slurm-triage` reads doctor output and logs and returns findings. The main agent's context gets only the summaries. The launcher never edits training code: it returns `CODE_ERROR` for the main agent to fix, and `NEEDS_DECISION` for questions to the user.
- `launcher_model` and `triage_model` config (default `haiku`): switch either agent to `sonnet`, `opus` or `inherit` with `slurm_config`.

## [0.6.0] - 2026-12-21
### Added
- `slurm_scaling`: compares short test runs at different GPU counts (throughput from the log, speedup, efficiency, GPU use) and recommends the largest count still scaling at ≥80%; optional time limit from `total_steps`/`total_samples`. `slurm-launch` runs it before giving a run more than one GPU.
- Idle-GPU guard: `slurm_doctor` lists running GPU jobs that never touched their GPU, are idle now or run under 15% per GPU, with a likely fix; `slurm_progress` shows current GPU use per job. `gpu_idle_hours` config tracks a site's idle limit. `slurm-launch` splits long CPU-only setup into a CPU job first.
- SU cost in `slurm_plan`: SU per hour per GPU type from `TRESBillingWeights`, the cost for the full time limit, near-ties ranked to the cheaper GPU, and `max_su_per_hour`.
- `slurm_su`: SUs used per job and in total (by partition, job name and month), separate from `slurm_efficiency`.
- GPU slices (MIG) in `slurm_plan`: offered as an alternative when a 1-GPU run fits a slice; included in the request with `light: true`.
### Fixed
- GPU type names that start with a digit (MIG slices such as `1g.24gb`) are parsed correctly.

## [0.5.0] - 2026-12-21
### Added
- `slurm_plan` and the `slurm-launch` skill: "launch X" sizes the run from past runs or a smoke test, finds every GPU type large enough (GPUs, CPUs and RAM per node, time limit, working environment), ranks them by what is free now and your queue waits, and submits to all of them at once (`--constraint` where partitions mix GPU sizes).
- Batch script template that runs on whichever GPU it gets (`pick-env.sh`, GPU logged, `torchrun` for several GPUs).
- `launch_partitions` config: partitions beyond the ones you used in the last 30 days.
### Changed
- `gpu_scout` is on by default: every launch reads live GPU load (totals only). `"off"` still disables all cluster-wide reads.

## [0.4.0] - 2026-12-21
### Added
- `slurm_waits`: your own queue waits by partition, GPU type/count and time limit.
- `slurm_efficiency` recommends a partition and `--gres`: the GPU type that holds the measured GPU memory and started soonest for you, and fewer GPUs when they sat idle; a totals line with the share of memory and CPU used and what the recommendations would free; `gpu_mem` config for unknown GPU names.
- `tests/test_guard.py` for the safety hook.
### Fixed
- Long history ranges are queried in 30-day windows (sites refuse wider `sacct` ranges).
- Interactive sessions (Open OnDemand, Jupyter, VS Code) no longer count as batch jobs in sizing.
- Safety hook now also blocks mass cancels run through `ssh` or `xargs`, and recursive deletes of the whole home folder (written as `$HOME`) or of everything in your scratch folder.
- `slurm_check` works on the demo cluster.

## [0.3.0] - 2026-12-21
### Added
- `slurm_efficiency` tool and `slurm-rightsize` skill: measured `--mem`, `--cpus-per-task` and `--time` from all past runs of a job.

## [0.2.0] - 2026-12-21
### Added
- Opt-in GPU scout (`slurm_availability`, `slurm-gpu-scout`).
- Per-GPU environment probe (`slurm_env_probe`, `slurm-gpu-envs`).
- `slurm_doctor`, resumable chains (`slurm-chain`) and `gpu-node-doctor`.

## [0.1.0] - 2026-12-21
### Added
- `slurm` MCP server with queue, history, tail, progress, submit, cancel and priority; demo cluster.
- `slurm-workflow`, `slurm-watch` and `slurm-priority` skills; safety hook.
