---
name: slurm-creator
description: Writes a ready-to-submit Slurm batch script (.sbatch) for whatever the user wants to run on the cluster - training, fine-tuning, evaluation or testing, benchmarks, hyperparameter sweeps and job arrays, ablations, data preprocessing, any experiment - with --mem, --cpus-per-task, GPUs, --time, partition and account sized from the code and from measurements of past runs, not guessed. Asks once for the Slurm account (allocation) if the config has none and saves it. Use whenever the user asks to create, write, make, generate or set up a Slurm or sbatch script, a batch or job script, a "slurm file" or a job array, or asks how to run something on the cluster as a batch job, even if they don't say "script". To also submit it, hand off to slurm-launch.
license: MIT
---

# Slurm script creator

Turn a request ("train this model for 50 epochs", "benchmark inference at batch sizes 1-64", "tokenize the corpus") into one batch script that runs correctly the first time and asks for what the job actually uses. Most cluster waste comes from guessed requests: jobs typically use a fraction of the memory and cores they reserve, and an idle reservation still blocks other people and still bills. So every number in the script should come from something you can point to: a past run, the code, or the plan tool.

This skill writes the script and stops. If the user also wants it run, pass it to `slurm-launch` (it smoke-tests, plans and submits); don't call `slurm_submit` from here.

## 1. Setup first

Call `slurm_config` with no arguments. If the reply contains `SETUP NEEDED`, ask the user those questions before anything else (a question card if the client has one; offer the choices it found). Save the answers with `slurm_config`; `slurm_check` finds likely ones once the host is set. Do this before reading code or writing anything: without a host the plan can't see the real partitions, accounts or environments, and a guessed account fails at submit time.

Also note `out_root`, `env_setup` and `workdir`: the script uses them.

## 2. Understand the job from the code

Read the entry point and its config before sizing anything. You are looking for:

| What | Where it shows | Why it matters |
|---|---|---|
| Kind of job | the request, the script name | sets the shape (table below) |
| GPUs: none, one, several | `.cuda()`, `device`, `torchrun`/`accelerate`/DDP, `--gpus` | CPU-only work must not hold a GPU |
| CPU threads | DataLoader `num_workers`, `n_jobs`, `multiprocessing.Pool(n)`, `OMP_NUM_THREADS` | `--cpus-per-task` = workers + 1 (main process); single-threaded = 1 |
| Memory drivers | dataset loaded into RAM, model size, batch size, caching | `--mem` estimate when nothing is measured |
| Run length | epochs × steps, a max-steps flag, a past log | `--time` |
| Outputs | where it writes checkpoints and results | must go to `$SLURM_KIT_OUT` (scratch), not home |
| Resume | `--resume`, checkpoint loading | long runs can chain (`slurm-chain`) |

If the project already has a batch script for a similar run, read it: reuse its environment activation and conventions (if it activates nothing, that is a gap to fix, not a convention to copy), and keep any comment about a size that failed ("at 32G, packed nodes ran out") because it records something measurements can't see.

Job shapes:

- **Training / fine-tuning**: GPUs from the code; checkpoints under `$SLURM_KIT_OUT`; print step speed (samples/s or tokens/s) so later sizing and `slurm_scaling` can read it. Longer than the partition limit: note `slurm-chain`.
- **Evaluation / testing / inference**: usually one GPU or a slice; pass `light: true` to `slurm_plan` (MIG slices may run it sooner and cheaper).
- **Benchmark** (timing, throughput): results are only comparable on the same hardware, so pin one GPU type with `--constraint` (or a single partition) rather than "any GPU that fits", and say so in a comment. Log the GPU model and driver at the start.
- **Sweep / ablation / many configs**: a job array (`--array=0-N%K`, with `%K` capping how many run at once if the user wants to leave room for others). Map `SLURM_ARRAY_TASK_ID` to the config inside the script (a bash array or a line of a configs file), and print which config the task runs.
- **Preprocessing / CPU work** (download, tokenize, feature extraction, building an index): no `--gres`. If it feeds a GPU job, keep it a separate CPU script; the GPU job should start after it (`--dependency=afterok:<id>`) instead of idling a GPU while it runs.

## 3. Size it with `slurm_plan`

Always go through `slurm_plan`: it reads the cluster's partitions, limits, billing and live load, which you can't see from the code.

- **Measured before?** If a past job ran the same script (same job name, or the same command), call `slurm_plan name: "<job name>"` with `script`, `script_args` and `export` as this run will use, plus `by_task: true` for an array. Its `--mem`, `--cpus-per-task`, GPU memory and `--time` come from those runs.
- **New job:** estimate from the code and pass the estimates: `gpus` (0 for CPU-only), `gpu_mem` (GB per GPU; unsure → 40), `mem` (your estimate of peak RAM × 1.2), `cpus_per_task` (from the thread count above), `time` (expected run × 1.3). Keep estimates honest rather than padded: the plan can only be as good as what you pass.
- Add `light: true` for evaluation/inference and `max_su_per_hour` if the user mentioned a budget.
- Add `safe: true` when the user says the run must not fail and they can wait (a deadline run, an expensive one-shot, "safe mode"): it requests more memory, CPUs, GPU memory and time than measured, trading a longer queue wait and more allocation for fewer failures. Say so in the sizing comment.

Use the plan's numbers in the script. If you change one (a script comment names a size that failed and nothing is measured: request 1.1 × that size; a benchmark pins one GPU type), write the reason in the sizing comment.

## 4. Write the script

Start from `assets/template.sbatch` (in this skill's folder), and save it where the project keeps batch scripts (an existing `slurm/`, `scripts/slurm/` or `jobs/` folder; otherwise `scripts/slurm/<job-name>.sbatch`). Name the job after what it does (`resnet50-train`, `llm-eval-gsm8k`), not after the folder.

The script should:

- carry every resource line from the plan: `--job-name`, `--account`, `--partition` (all fitting partitions, comma-separated), `--gres`, `--constraint` (when the plan gives one), `--cpus-per-task`, `--mem`, `--time`, `--array` when needed, and `--output`/`--error` under `<out_root>/<project>/logs/%x_%j.out` (`%x_%A_%a.out` for arrays);
- open with a short **sizing comment**: each number and where it came from ("--mem 23G: peak 18.6G over 48 runs × 1.2"; "--cpus-per-task 5: num_workers=4 + main"). The next person (or the next launch) can then trust or update it;
- `set -euo pipefail`; run `env_setup` and activate the project's environment (for a GPU job, copy `pick-env.sh` from `slurm-gpu-envs` into the project's `scripts/` and use the plan's `Activate line`, so the job starts in an environment that supports the GPU it gets). Never hand over a Python script without an environment line: if the plan has no `Activate line`, ask the user which environment the project uses, save it, and plan again;
- set `OMP_NUM_THREADS`/`MKL_NUM_THREADS` to `$SLURM_CPUS_PER_TASK`, so libraries don't start more threads than the job was given;
- print host, GPU model and memory, job id and array task at the start;
- write outputs under `OUT="${SLURM_KIT_OUT:-<out_root>/<project>}"`, never home;
- for several GPUs on one node, launch with `torchrun --standalone --nproc_per_node=$SLURM_GPUS_ON_NODE` (or the project's own launcher);
- run a plain command (`python train.py ...`) so it also works without Slurm.

Then check it: `bash -n <script>`. Don't run the job on the login node.

## 5. Report

Keep it short:

```
wrote:  scripts/slurm/resnet50-train.sbatch
needs:  1 GPU ≥ 22G, 5 CPUs, 24G RAM, 6:30:00  (estimated from the code: num_workers=4, batch 256)
lands:  a6000, a40, a100-80gb  (any that fits; Slurm picks the first free)
cost:   ≈160–520 SU/h depending on the GPU
account: my_alloc (from the config)
next:   "launch it" runs it through slurm-launch, with a short smoke test first since nothing was measured
```

List anything you assumed (a data path, an environment name) so the user can correct it before submitting.
