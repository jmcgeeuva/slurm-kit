---
name: slurm-launch
description: Launch training or evaluation on a Slurm cluster without the user choosing a GPU - write the batch script if there is none, smoke-test it on the cluster (which also measures memory, CPU and GPU use), then size the run and submit it to every GPU type large enough, ranked by what is free right now. Use whenever the user says "launch", "run", "start", "kick off" or "submit" training, a sweep, an eval or any job on the cluster, with or without a batch script, even if they name no GPU, memory, CPUs or time.
license: MIT
compatibility: Needs the slurm MCP server from this plugin (slurm_plan, slurm_scaling, slurm_submit, slurm_tail, slurm_progress, slurm_efficiency). Works on any Slurm cluster.
---

# Launch a job

The user should never have to pick a GPU. Pick resources from measurements, and let the job land on any GPU large enough, wherever it can start first. Every number you request should trace back to a measurement or a stated estimate.

## 0. Hand the launch to the background launcher (main agent)

Launching fills the context with plan tables, log tails and retries that the rest of the project doesn't need. If you can spawn subagents and you are not the `slurm-launcher` agent yourself:

1. Read `launcher_model` with `slurm_config` (no arguments); default `haiku`.
2. Spawn the `slurm-kit:slurm-launcher` agent in the background, with `model` set to that value (leave `model` out when it is `inherit`). Brief it with: what to launch and the user's exact words, the project folder and `remote_dir`, anything the user fixed (GPU count, budget as `max_su_per_hour`, deadline), and whether the code changed since the last run.
3. Carry on with other work. When it returns:
   - `LAUNCHED`: pass its summary to the user as is.
   - `NEEDS_DECISION`: ask the user its question, then resume the same agent with their answer.
   - `CODE_ERROR`: you fix the training code (the launcher never edits it), commit and push, then resume the agent to smoke-test again.
   - `FAILED`: report it, and offer `slurm-doctor`.
4. Details live in `.slurm-kit/launches.md` in the project; read that file instead of asking the launcher again.

If the user finds the launcher making mistakes, they can switch its model: `slurm_config launcher_model: sonnet` (or `opus`, `haiku`, `inherit`). Without subagent support, do steps 1–6 yourself.

## 1. Find or write the batch script

- Look for an existing script for this run (`#SBATCH --job-name`/`-J` matching what the user named, or the project's `scripts/`). If one exists, use it; `slurm_submit` overrides its `#SBATCH` resource lines from the command line, so don't edit them unless the user asks.
- If there is none, write one from [assets/train-template.sbatch](assets/train-template.sbatch), and copy [pick-env.sh](../slurm-gpu-envs/assets/pick-env.sh) into the project's `scripts/` (fill its rules from the environment probe, `slurm-gpu-envs`): it activates the right environment on whatever GPU it lands on (`pick-env.sh`), logs which GPU it got, writes to `$SLURM_KIT_OUT`, and runs a plain command that also works without Slurm. Leave resource lines out of it: step 4 sets them.
- If there is no environment matrix yet (`slurm_env_probe action: show`), use the project's usual environment as the fallback in `pick-env.sh` and say so; offer the probe (it submits one tiny job per GPU type) rather than running it unasked.
- Have the training loop print its speed (samples/s or tokens/s, with the step number) so the smoke test and `slurm_scaling` can read it.
- **Look for CPU-only work at the start** (dataset download, preprocessing, tokenizing, feature caching, building an index). If it could take more than ~30 minutes, split it into a CPU job (no `--gres`) and start the GPU job after it with `dependency: "afterok:<cpu job id>"`. A GPU sitting idle wastes the allocation, and some sites cancel GPU jobs that stay idle for hours.
- Commit and push (the cluster runs the pushed code; `slurm_submit` pulls first). If the repo has no remote, say the cluster copy won't update and stop before submitting.

## 2. Is there anything to measure from?

Call `slurm_plan name: "<job name>"`. If it reports measured runs (the "From" column names them), and the code or config didn't change in a way that changes memory (model size, batch size, sequence/image size, number of GPUs), skip to step 4.

Otherwise run a smoke test (step 3). Similar past runs under another name also count: if the user ran the same script with a different job name, pass that name.

## 3. Smoke test (also the measurement)

A short real run through Slurm, never on the login node. It answers "does it work?" and "what does it need?" at once.

1. Make it short: find the project's own way (`--max-steps`, `--max_steps`, `--limit-train-batches`, a debug config, `--epochs 1` on a data subset). Keep the **real batch size, model and GPU count**: memory depends on them.
2. Plan it generously so it can't fail for lack of resources: `slurm_plan` with `gpu_mem` = your estimate from the code × 2 (if unsure, 40), `mem` = 64G, `cpus_per_task` = DataLoader workers + 2, `time: "00:20:00"`.
3. Submit with those arguments, `job_name: "<name>-smoke"` and the short-run flags in `script_args`.
4. Watch it with `slurm_tail`. Check, in this order:
   - the environment activated and saw the GPU (pick-env line, no "no kernel image");
   - data loads, and several forward/backward steps run at the real batch size (no out-of-memory);
   - a checkpoint saves and, if the run will be chained, loads again;
   - the log shows step, loss and speed in a form `slurm_progress` reads;
   - multi-GPU runs: all ranks start and the first steps finish (no NCCL hang);
   - the GPU is busy: `slurm_progress` shows "GPU use now". Near 0% after the first minutes means the code isn't on the GPU or is stuck loading data; fix that before anything else.
5. Note the time per step from the log. Once it has run a few minutes of steady steps, cancel it if it is still going (`slurm_cancel` with its id).
6. If it failed, fix the cause and repeat. A CUDA out-of-memory means the GPU was too small: raise `gpu_mem` and smoke again.
7. **More than one GPU? Check it pays off first.** Run the same short test on 1 GPU and on the planned count (same per-GPU batch; the two can run at once), then `slurm_scaling job_ids: [<1-GPU id>, <N-GPU id>]`. It returns the largest GPU count that still scales at ≥80% efficiency; use that as `gpus` in step 4. If the 1-GPU run already left the GPU mostly idle, fix data loading (more DataLoader workers, data on local scratch, fewer tiny files) before adding GPUs. Pass `total_steps` and it also computes the time limit. Skip this when the user fixed the GPU count, or the model only fits across several GPUs.

## 4. Plan the real run

`slurm_plan` with `name` (measured runs) or `job_ids: ["<smoke id>"]`, plus:
- `time`: from history the tool computes it; after a smoke test, compute it yourself: seconds per step × total steps × 1.3, plus startup. If it exceeds the partition limit, plan a chain (`slurm-chain`).
- `gpus` if the real run uses a different count than the smoke test (from `slurm_scaling` when you ran it);
- `light: true` for inference, evaluation or a small model: GPU slices (MIG) may run it, which often start sooner and can cost no SUs. Without it, the tool still shows a slice as an alternative when the run fits one;
- `max_su_per_hour` if the user has a budget: GPU types that bill more are left out.

The tool does the rest:
- needs: GPU memory per GPU = peak × 1.2, `--mem` = peak × 1.2, `--cpus-per-task` = 90th-percentile busy cores × 1.5;
- every GPU type you can use with enough memory, enough GPUs, CPUs and RAM per node, a long enough partition limit and a working environment (from the probe matrix);
- ranked by what fits on a node right now (live, totals only), then by how soon your own jobs started on each type, with near-ties going to the cheaper GPU (SU per hour from the partitions' billing weights);
- `slurm_submit` arguments that list all those partitions at once, with `--constraint` when a partition mixes GPU sizes, so Slurm starts it wherever it can run first.

If `gpu_scout` is off, the tool skips the live read and ranks by your wait history only.

## 5. Show, then submit

Before submitting, give the user one short block:

```
needs: 2 GPUs ≥ 42G each, 6 CPUs, 84G RAM, 19:30 (from 3 runs of c10_gain_both_curric)
fits:  b200, a6000, a40, a100-80gb, rtx_pro_6000  (left out: a100-40gb, v100: too small)
now:   nothing free that fits; b200 has started soonest for you (median 23 min)
cost:  ≈360–2,612 SU/h depending on where it lands
→ submitting to all five
```

Then `slurm_submit` with the script, `remote_dir`, and the arguments from `slurm_plan` exactly. Report the job id. The user asked to launch, so don't wait for a yes, unless the plan differs from what they asked (a different GPU count, a chain, more than a day of GPU time on many GPUs).

## 6. After

- `slurm_progress` when asked how it's going. If it says a job hasn't used its GPU yet, run `slurm_doctor` and tell the user; cancel only if they agree.
- When it finishes: `slurm_efficiency name: "<job name>"` to confirm nothing ran out of memory; the next launch of this name is then sized from real runs.
