---
name: slurm-gpu-envs
description: Make jobs run on every GPU type a cluster may give them by matching a conda environment to each GPU (e.g. a CUDA 12.8 PyTorch env for Blackwell B200/RTX PRO 6000, the usual env elsewhere), instead of excluding nodes. Use when a job fails with "no kernel image is available", "not compatible with the current PyTorch installation" or "sm_100/sm_120 is not supported", when setting up a new cluster or GPU type, or when choosing which environment a launcher should activate.
license: MIT
compatibility: Needs the slurm MCP server from this plugin and conda environments on the cluster.
---

# One environment per GPU type, never node exclusion

Newer GPUs need a newer PyTorch/CUDA build: Blackwell (compute capability 10.x, 12.x) needs CUDA 12.8+ wheels. The fix is the right environment on that GPU, chosen when the job starts. **Don't add `--exclude` or narrow the GPU types to dodge a GPU**, and never overwrite a script's existing `--exclude` list.

## 1. Know what works where

1. Set once: `slurm_config env_setup` (the line that makes `conda activate` work inside a job, e.g. `source /path/to/miniforge/etc/profile.d/conda.sh`) and `envs` (the environment names).
2. `slurm_env_probe action: submit` with the GPU types the user's jobs can land on (from `slurm_availability`, or `sinfo -o %G`). One tiny job per type checks each environment: torch version, CUDA build, whether the GPU's `sm_XY` is in `torch.cuda.get_arch_list()`, and a real CUDA op.
3. A few minutes later, `slurm_env_probe action: collect`. The matrix is saved; `slurm_submit` and `slurm_availability` use it from then on. Re-probe after changing an environment.

## 2. Pick the environment at job start

Use [assets/pick-env.sh](assets/pick-env.sh) in the batch script (copy it into the project):

```bash
source pick-env.sh "10.0:main-cu128" "main"   # compute capability >= 10.0 gets main-cu128, else main
python train.py
```

It reads the GPU's compute capability with `nvidia-smi` and activates the first environment whose threshold it meets. Fill the rules from the probe matrix.

## 3. When no environment works on a GPU type

1. Say which GPU type and the error from the matrix.
2. Propose building one: same packages as the main env, PyTorch from the CUDA 12.8+ index. List the package differences (`conda list` / `pip freeze` of both) and propose the install commands. Run them only after the user says yes (on a compute node or the login node per site rules; installs are light).
3. Probe again, then add the rule to the launcher.
4. Until it exists, choose GPU types with `--gres=gpu:<type>:N` for that job, and tell the user it's temporary.

Record the matrix in the project's `AGENTS.md`/`CLAUDE.md` site facts (env, torch, CUDA, GPU types verified).
