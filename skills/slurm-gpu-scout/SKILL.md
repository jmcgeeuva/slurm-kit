---
name: slurm-gpu-scout
description: GPU scout - reads cluster-wide GPU load (totals only, never other users' names or jobs) to see which GPU types and partitions are free. slurm_plan uses it on every launch; this skill covers asking directly ("where are GPUs free?", "why is my job not starting?", /gpu-scout) and the on/off switch. Turning it off is the user's decision.
license: MIT
compatibility: Needs the slurm MCP server from this plugin. Works on any Slurm cluster; results show totals only.
---

# GPU scout

Reads everyone's GPU load in aggregate (totals per partition and GPU type, never names or jobs). It is **on by default**, because `slurm_plan` uses this live read to choose where every launch goes.

## Switch

`slurm_config gpu_scout`:
- `on` (default): `slurm_plan` reads live GPU load on every launch, and `slurm_availability` answers when asked ("/gpu-scout", "where can this start soonest?").
- `auto`: as `on`, and a `slurm_submit` result also points out when the user's jobs are stuck pending. Still only suggest moving jobs; don't move them without a yes.
- `off`: no cluster-wide reads at all. `slurm_plan` then ranks GPU types by the user's own wait history, and `slurm_availability` refuses. Respect it; don't turn it back on yourself.

"/gpu-scout on|off|auto" means set the switch. "/gpu-scout" alone means run a scan.

## Scan

1. `slurm_availability`. Pass `script` (and `remote_dir`, `gres`, `time`) when there is a specific job, to get a start estimate per partition. The tool runs `sbatch --test-only` once per partition, because given a list it only reports the first.
2. Read it in this order:
   - **Your caps first.** If your pending reason is `QOSMaxGRESPerUser`/`AssocGrp*`, the limit is you, not the GPU type: say so, and don't move jobs around.
   - **Free GPUs on types with a working environment** ("Env works" yes or ?; never NO).
   - **Pending demand per partition.** Umbrella partitions (e.g. `gpu`) often have far less queued than per-type ones (`gpu-a100-80`) for the same GPUs; the Signals section points these out.
   - **Max time and reservations.**
3. Recommend one submission: partition, `--gres=gpu:<type>:N`, `--time`, and why, in 3-5 lines.

## Levers, in order of preference

1. **Umbrella partition with a GPU type** instead of the per-type partition, when it has less queued for the same GPUs.
2. **Shorter `--time`.** The backfill scheduler fits short jobs into gaps. Use a realistic limit, not the maximum. You can lower it on a pending job; raising it usually needs an admin.
3. **Interactive/short partitions** for jobs that fit their max time (smoke tests, evals).
4. **Another GPU type** with free GPUs, only if an environment works there (see `slurm-gpu-envs`). Never add `--exclude`.
5. **Moving already-pending jobs** with `scontrol update JobId=<id> Partition=<p>`: list the exact jobs and get a yes first.
6. **Racing two copies** on two partitions and cancelling the one that starts second: off unless the user says yes for this job. It doubles your footprint in the queue, so it's unfair to others when used routinely. Cancel the loser by id with `slurm_cancel` as soon as one starts.

## Etiquette

Report totals only. Never name other users, their jobs or their groups, even if a command shows them. Don't scan on a timer.
