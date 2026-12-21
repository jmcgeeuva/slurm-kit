---
name: slurm-watch
description: Progress report for running Slurm training jobs - a table of job name, epoch/iteration, loss, status and latest validation, parsed from each job's log. Use when the user asks how training is going, wants a status update on their cluster jobs, or wants periodic progress checks turned on or off.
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
