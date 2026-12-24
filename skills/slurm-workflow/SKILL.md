---
name: slurm-workflow
description: Safe day-to-day workflow for running research jobs on a Slurm HPC cluster, from a laptop over ssh or on the cluster itself - git-based code sync, submitting with sbatch, routing outputs to scratch, monitoring and retrieving results. Use whenever the work involves a Slurm cluster, sbatch/squeue/scancel, an HPC login node, or launching, checking or cancelling cluster jobs.
license: MIT
compatibility: Needs ssh access to a Slurm cluster (or run on it), or uses the slurm MCP server in this plugin. The demo cluster (host demo) works with no cluster.
---

# Slurm workflow

Use the `slurm` MCP tools from this plugin (`slurm_queue`, `slurm_submit`, `slurm_tail`, ...) rather than hand-written ssh/sbatch. If they are not available, the same rules apply to plain shell commands.

## First run

Nothing is set on install. Call `slurm_config` with no arguments. If the reply contains `SETUP NEEDED`, ask the user those questions before anything else (a question card if the client has one; offer the choices it found). Ask for the host first, save it with `slurm_config`, and run `slurm_check`: it tests the connection and finds likely answers for the account, the output folder and `env_setup`. Ask those next, in one go, and save them; `"none"` is a valid answer for the account and `env_setup`. Never guess an answer, choose `demo` for the user, or reach the cluster some other way because setup isn't finished.

If `slurm_check` fails to connect: ssh must work without a password prompt (a key, plus `ControlMaster auto` / `ControlPersist` if the site uses two-factor login). If the site requires a VPN, it must be up. Never type a password or a one-time code for the user; ask them to open the connection themselves.

## The contract

1. **Git is the sync mechanism.** Each project is a repo cloned both locally and on the cluster. Edit locally, commit, push. `slurm_submit` runs `git pull --ff-only` in the project folder before `sbatch`, so the job runs the pushed code. Before submitting, make sure the local changes the job needs are committed and pushed. Commit only the intended files, never `git add -A` over unrelated edits.
2. **Outputs go to scratch, never home.** Home quotas are small. `slurm_submit` sends logs to `<out_root>/<project>/logs/%x_%j.out` and exports `SLURM_KIT_OUT=<out_root>/<project>` to the job; scripts should write results under `$SLURM_KIT_OUT`.
3. **Scratch is purged.** Copy results worth keeping off scratch (`rsync`/`scp`) once a run finishes.
4. **Size every launch from measurements.** Call `slurm_plan` before `slurm_submit`; don't guess `--mem`, `--cpus-per-task`, `--time` or a GPU type. With nothing measured, smoke-test first (`slurm-launch`).
5. **No heavy compute on the login node.** Anything beyond light commands (git, ls, squeue, tail, du) goes through `sbatch`. Smoke tests too: submit them with a short time limit, or use `srun`/`salloc` on a compute node.
6. **Cancel by job id only, and only when the user asks.** `slurm_cancel` takes explicit ids, never `scancel -u $USER`. Jobs slurm-kit submitted are tagged, and `slurm_cancel` refuses them unless you pass `user_request` with the user's own words asking for the cancel. If a launch looks wrong, tell the user; don't cancel and resubmit it yourself. Raw `scancel` in the shell is redirected to `slurm_cancel` (`raw_scancel: passthrough` turns that off).

## Typical loop

| Intent | Tool |
|---|---|
| Is the cluster reachable? | `slurm_check` |
| "Launch / run / start <training>" (with or without a script) | `slurm-launch`: hands the launch to the background `slurm-launcher` agent (smoke test, `slurm_plan`, `slurm_submit`) and relays its summary |
| "Write / make a Slurm script for <task>" (no submit) | `slurm-creator`: sizes it with `slurm_plan`, writes the script with a sizing comment, asks for the account once if none is set |
| "My job failed, fix it and rerun" | `slurm-launch` with the failed job id: the launcher reads why, fixes launch files, relaunches; code errors come back to you |
| Submit `scripts/train.sbatch` for project `vision` | `slurm_plan` first, then `slurm_submit` with `script: "scripts/train.sbatch"`, `remote_dir: "~/workdir/vision"` and the plan's arguments |
| What's running? | `slurm_queue` (add `project` to filter) |
| How is training going? | `slurm_progress` (see the `slurm-watch` skill) |
| Read a log | `slurm_tail` with `job_id`, or `path` for finished jobs |
| Why did it fail, or why isn't it starting? | `slurm_doctor` (see the `slurm-doctor` skill) |
| Which environment works on which GPU? | `slurm_env_audit` (see `slurm-gpu-envs`) |
| Run longer than the time limit | `slurm_submit` with `chain` (see `slurm-chain`) |
| Requests too big / efficiency email | `slurm_efficiency` (see `slurm-rightsize`) |
| "Is it worth using 4 GPUs?" | short tests at 1 and 4 GPUs, then `slurm_scaling` |
| "Is my job actually using the GPU?" | `slurm_progress` (GPU use now) or `slurm_doctor` |
| Busy cluster, where will it start soonest? | `slurm_availability` (see `slurm-gpu-scout`) |
| Cancel | `slurm_cancel` with the job ids |
| Reorder pending jobs | see the `slurm-priority` skill |

When a job fails, read the end of its log before suggesting fixes. Out-of-memory (`oom-kill`, `CUDA out of memory`), time limit (`DUE TO TIME LIMIT`) and missing modules/environments are the usual causes.

## Rules learned the hard way

From many real sessions on a busy university cluster; most Slurm sites behave the same.

- **Logs and scripts on shared storage, never `/tmp`.** A compute node can't see the login node's `/tmp`; jobs fail within seconds with a missing-file error.
- **No compute on the login node, including "quick" tests.** They get OOM-killed or slow everyone down. Smoke-test with a short `sbatch` or the interactive partition.
- **`scontrol top` and negative nice are usually denied** for regular users. Reorder your own jobs with nice values (`slurm-priority` skill).
- **`--time` can be changed only on pending jobs**, and only downward without admin rights at most sites. A realistic, shorter limit also helps backfill start the job sooner.
- **Hidden partitions** (often per-GPU-type ones) don't appear in `squeue`/`sinfo` without `--all`/`-a`. The tools here already pass it.
- **`sbatch --test-only -p a,b` estimates only the first partition.** Estimate one partition at a time (`slurm_availability` does).
- **Resume chains use `afterany`.** A TIMEOUT doesn't satisfy `afterok`, so the next link would wait forever (`slurm-chain` skill).
- **Wrong GPU for the environment** ("no kernel image"): use an environment built for that GPU (`slurm-gpu-envs` skill), never `--exclude`, and never overwrite a script's own `--exclude` list.
- **Caps you set yourself** ("at most 2 GPUs at a time") aren't enforced by Slurm; keep track of them in the project notes.
- **Multi-GPU jobs on one node**: derive `MASTER_PORT` from the job id so two jobs on the same node don't collide.

## Site facts

Partition names, GPU types, account names and module/conda setup differ per cluster. Keep them in the project's `AGENTS.md` (or `CLAUDE.md`) rather than guessing. See [references/site-facts.md](references/site-facts.md) for a template.
