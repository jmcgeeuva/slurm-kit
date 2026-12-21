---
name: slurm-chain
description: Run training longer than the cluster's time limit as a chain of jobs that each resume from the latest checkpoint - submit the chain, confirm checkpoints are being written and the next link resumed, and clean up links left over once training finishes. Use when a run needs more time than the partition allows, a job hit its time limit, or the user mentions resuming, chaining or dependency jobs.
license: MIT
compatibility: Needs the slurm MCP server from this plugin. The training script must be able to resume from a checkpoint.
---

# Resumable job chains

## 1. Check the script can resume (before submitting)

The same batch script is reused for every link, so it must:
- write a checkpoint regularly (at least every ~30-60 min of wall time, and on SIGTERM/`--signal=B:USR1@300` if supported) to shared storage (`$SLURM_KIT_OUT`, scratch), never `/tmp`;
- on start, load the latest checkpoint if one exists;
- exit 0 immediately if training already finished (a `DONE` marker file), so leftover links cost seconds.

If it doesn't, propose the change first. [assets/resume-template.sbatch](assets/resume-template.sbatch) shows the pattern.

## 2. Submit

`slurm_submit` with `chain: N`, where N = ceil(total hours / per-job hours) + 1 for slack. Links are joined with `afterany`, so a link starts whether the previous one finished or hit the time limit. `afterok` would block the chain on the first timeout (`DependencyNeverSatisfied`).

## 3. Check after the first link ends

- `slurm_history`: link 1 should be TIMEOUT or COMPLETED, link 2 RUNNING.
- `slurm_tail` on link 2: it should log that it resumed from a checkpoint (step/epoch > 0). If it started from scratch, cancel the remaining links (`slurm_cancel` with their ids) and fix the resume logic before continuing.

## 4. Clean up

When training is done (DONE marker or final eval in the log), cancel the remaining pending links by id. The user's go-ahead for the chain covers this cleanup; say which ids were cancelled. `slurm_doctor` flags chains that broke (a link with a blocked dependency, or a TIMEOUT with no link queued behind it).
