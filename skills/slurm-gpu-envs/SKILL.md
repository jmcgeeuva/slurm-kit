---
name: slurm-gpu-envs
description: Make jobs run on every GPU type a cluster may give them by matching conda environments to GPUs from facts (the GPU architectures each environment's PyTorch was compiled for), instead of excluding nodes. Audits environments without submitting a job, pairs the ones that cover different GPUs (e.g. a CUDA 12.8 build for Blackwell B200/RTX PRO 6000), and picks the right one when the job starts. Use when the user asks which environment works on which GPU, when a job fails with "no kernel image is available", "not compatible with the current PyTorch installation" or "sm_100/sm_120 is not supported", when setting up a new cluster, project or GPU type, or after creating or changing an environment.
license: MIT
compatibility: Needs the slurm MCP server from this plugin and conda environments on the cluster.
---

# The right environment for every GPU

Newer GPUs need a newer PyTorch/CUDA build: Blackwell (sm_100, sm_120) needs a CUDA 12.8+ build. The fix is the right environment on that GPU, chosen when the job starts. **Don't add `--exclude`**, and never overwrite a script's existing `--exclude` list.

## 1. Audit: what works where

`slurm_env_audit` reads every conda environment on the login node (Python, PyTorch, CUDA build, compiled GPU architectures) and compares them with the cluster's GPU types. It submits no job and never changes an environment. The only setup is `env_setup`: the line that makes `conda activate` work in a job. If it says environments are left to audit, call it again with those names.

How to read the result:

| State | Meaning |
|---|---|
| verified | a job or probe completed there |
| inferred | PyTorch has compiled kernels for that GPU (same major version, same or lower minor: sm_80 runs on sm_86, sm_90 doesn't run on sm_120) |
| unknown | can't tell: no PyTorch, an unrecognised GPU, or only forward-compatible (PTX) code |
| no | no kernels for that GPU, or a job failed for that reason |

Always say which results are inferred. Packages with their own compiled code (flash-attn, xformers, ...) can fail on a GPU that PyTorch supports: the audit lists them, and only a smoke test settles it. `slurm_plan` re-audits an environment when it has changed.

`slurm_env_probe` is optional: it submits one tiny job per GPU type to verify on the real GPU. Ask first.

## 2. Pair environments

A group lists environments that are interchangeable for a project, preferred one first. Groups are global, so several projects can share one; each project picks a group once:

```
slurm_config env_groups: {"main": ["main", "main-cu128"]}, project_envs: {"vision": "main"}
```

`slurm_plan` suggests a pair when another environment has the same Python, covers a GPU type the first one doesn't, and has the packages the project's code imports. If it lacks up to three of them, the question names the files that import them: say whether this run needs those files, and smoke-test the pair. Pairing is the user's decision: ask once, save the answer (`env_declined: ["main+main-cu128"]` for a no), and it isn't asked again.

## 3. Pick at job start

Copy [assets/pick-env.sh](assets/pick-env.sh) into the project's `scripts/` and replace the script's activate line with the plan's `Activate line`:

```bash
source scripts/pick-env.sh main main-cu128
```

It reads the GPU, activates the first environment that supports it, and logs its choice. If none does, the job stops there with a clear message. Scripts with the older form (`"10.0:main-cu128" "main"`) keep working.

**Results can change between environments, not only speed.** In a real case the same evaluation scored exactly the same in seven runs on three GPU types, and two points differently in an environment with a newer PyTorch and `transformers`. If runs will be compared with each other, keep them in one environment: `slurm_plan same_env: true`, or `envs: ["<the one the earlier runs used>"]` when comparing with earlier results. Before trusting a new pair, run one finished task in both and compare the scores.

## 4. When no environment supports a GPU type

`slurm_plan` leaves the type out, says why, and brings it back once an environment supports it. Offer to build one; don't block the launch on it:

1. `slurm_env_build action: plan` (with `base`, and `remote_dir` so only packages the project imports are installed). It changes nothing. Show the user the whole plan: PyTorch build, packages, exact commands, what isn't included. If it says one new environment would cover every GPU type, mention that choice too.
2. Only after they say yes: `action: create` with `user_request` (their words). It builds under a new name in the background and never changes an existing environment.
3. After several minutes, `action: collect`. It audits the new environment and pairs it if it supports the GPUs. If the build failed, it shows the end of the log; `action: create` goes on from where it stopped.
4. Install what the plan listed as not included (packages compiled against PyTorch, or installed from git) only with the user's approval, then audit again. Smoke-test on the new GPU type before a long run.

`gpu_choices: "allow"` for a job name undoes a block and stops the "keeps failing" question. It never sends a job to a GPU its environments are known not to support.
