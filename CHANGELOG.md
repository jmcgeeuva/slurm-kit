# Changelog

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
- Safety hook now also blocks `ssh host scancel --me`, `xargs scancel`, `rm -rf "$HOME"` and `rm -rf /scratch/$USER/*`.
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
