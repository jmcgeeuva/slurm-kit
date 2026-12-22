---
name: slurm-doctor
description: Triage stuck or failed Slurm jobs - jobs that will never start (blocked dependencies, holds, time over the partition limit), jobs held back by per-user caps, jobs that ended badly (time limit with no resume queued, out of memory, wrong-GPU environment, port collisions, crashes), duplicate submissions, and running GPU jobs that leave their GPUs idle. Use when jobs seem stuck, a run failed, the user asks why something isn't running, or after Slurm refused or timed out on a submission.
license: MIT
compatibility: Needs the slurm MCP server from this plugin.
---

# Slurm doctor

0. **Main agent:** when the check will need logs read or more than a quick look, spawn the `slurm-kit:slurm-triage` agent (in the background only if you have other work meanwhile) with `model` = `triage_model` from `slurm_config` (default `haiku`; leave `model` out for `inherit`), and pass the user its findings. It changes nothing; you propose any cancel or resubmit to the user. Users can switch its model with `slurm_config triage_model: sonnet`. Without subagent support, or as the triage agent yourself, start at step 1.
1. Call `slurm_doctor` (`days` widens the window for finished jobs).
2. Report three groups, only those that have rows:
   - **Will never start.** For each, the one-line fix the tool gives. Cancelling goes through `slurm_cancel` with explicit ids, after the user agrees; resubmitting goes through `slurm_submit`.
   - **Capped.** Explain it's the user's own limit; nothing to fix unless they want fewer GPUs per job.
   - **Ended badly.** Likely cause and fix. For "See the log", read the end of the log with `slurm_tail` and say what it shows.
3. **Duplicates**: same job name queued more than once, not as a chain. Ask which to keep.
4. **Running GPU jobs not using their GPUs** (checked for jobs running 20+ minutes): never touched the GPU, idle right now, or under 15% per GPU. Give the tool's fix. Some sites cancel GPU jobs that stay idle (for example after 3 hours at the start); if the user knows their site's limit, `slurm_config gpu_idle_hours: <hours>` makes the table show the time left. Cancel only on the user's word.

## Rules

- **After "Slurm temporarily unable to accept job" or a socket timeout**, the job may have been accepted anyway. Check with `slurm_queue` (or `squeue -n <name>`) before resubmitting. `slurm_submit` already does this.
- A blocked dependency (`DependencyNeverSatisfied`) never clears by itself. For resume chains the dependency should be `afterany`, because a TIMEOUT doesn't satisfy `afterok`.
- `launch failed requeued held` that repeats on the same node, or jobs that stay RUNNING with no progress: switch to the `gpu-node-doctor` skill.
- "no kernel image" / "not compatible with the current PyTorch": use the `slurm-gpu-envs` skill, not node exclusion.
- Don't change `--time` on a running job (only pending ones), and don't try `scontrol top` or a negative nice; most sites deny them. Use the `slurm-priority` skill to reorder.
