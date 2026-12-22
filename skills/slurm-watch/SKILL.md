---
name: slurm-watch
description: Progress report for running Slurm training jobs - a table of job name, epoch/iteration, loss, status and latest validation, parsed from each job's log. Use when the user asks how training is going, wants a status update on their cluster jobs, or wants periodic progress checks turned on or off. Repeated checks stop by themselves when every job has finished and pause until the predicted start while only queued jobs remain.
license: MIT
---

# Slurm progress watch

## One check

Call `slurm_progress`, with `project` set to the current project's folder name unless the user asked about all jobs. The user may run several projects on one account; don't report jobs from other projects unless asked.

Show the table as returned, plus at most one line for each job that stopped abnormally (`FAILED`, `TIMEOUT`, `CANCELLED`, `OUT_OF_MEMORY`) with its job id. For those, and for jobs pending with a reason other than Priority/Resources/Dependency, run `slurm_doctor` and give its one-line fix. Report facts only; no commentary on loss curves unless asked.

"GPU use now" is the latest GPU utilization per GPU. If the tool notes that a job hasn't used its GPU yet, run `slurm_doctor` and pass on its fix; some sites cancel idle GPU jobs.

If the progress columns show `-`, the log format wasn't recognized: read a few lines with `slurm_tail` and report the numbers yourself.

## Repeating

If the user asks for updates every N hours (default 1) and the client supports scheduled or recurring tasks, schedule one with the prompt "run the slurm-watch check for <project>", run the first check now, and tell them how to stop it. "Stop the updates" means delete that scheduled task. If the client has no scheduling, say so and give one check.

Every `slurm_progress` answer ends with a `WATCH:` line. On a scheduled check, act on it so updates don't run for nothing:

- `WATCH: continue`: keep the recurring updates as they are.
- `WATCH: stop`: give the final table, say the updates stopped because nothing is left to watch, and delete the recurring task. Add a push notification if the client has one and the user asked to be told when jobs finish.
- `WATCH: pause <minutes>`: nothing is running and only pending jobs are left. Delete the recurring task and schedule a one-time check in `<minutes>` (around Slurm's predicted start, capped by `watch_max_pause_hours`) with the prompt "run the slurm-watch check for <project>; resume updates every <N> hours if a job is running". Tell the user in one line when the next check is. When it fires:
  - a job runs: recreate the recurring updates with the original interval;
  - still only pending jobs: schedule the next one-time check from the new `WATCH: pause`;
  - nothing left: stop as above.

When a check (or `slurm_doctor`) shows jobs that **ran out of memory** (`OUT_OF_MEMORY`), **ran out of GPU memory** (CUDA out of memory in the log) or **hit the time limit** with no resume job queued, and `auto_retry` is on (default), relaunch them once through `slurm-launch` with `retry_of` set to the failed job id. `slurm_plan` already gives the retry twice the memory that ran out, the next GPU size up, or more time. Tell the user in one line. A job that was itself a retry is refused by `slurm_submit`: stop and ask the user, with the cause from `slurm_doctor`.

When a check (or `slurm_doctor`) shows tasks that died early because **the node ran out of memory while the job used far less than it asked for**, and `relaunch_on_node_oom` is on (default), relaunch just those tasks once through `slurm-launch` (the same submission, `array` set to the failed tasks). `slurm_plan` already raises their `--mem` to 1.4× the request that failed. Tell the user in one line. Never relaunch the same task twice for this; any other failure goes to `slurm-doctor` and the user. If `slurm_submit` refuses because recent submissions failed fast (`max_fast_failures`), stop and ask the user.

Users who want updates to keep running regardless can set `slurm_config watch_auto_stop: false`. The line then always reads `continue`. `watch_recheck_minutes` (default 60) sets the pause when Slurm has no start prediction, and `watch_max_pause_hours` (default 6) caps any pause, since jobs often start before the prediction.
