#!/bin/bash
#SBATCH --job-name=CHANGE_ME
#SBATCH --account=CHANGE_ME
#SBATCH --partition=CHANGE_ME
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=CHANGE_ME
#SBATCH --mem=CHANGE_ME
#SBATCH --time=CHANGE_ME
#SBATCH --output=CHANGE_ME_OUT_ROOT/CHANGE_ME_PROJECT/logs/%x_%j.out
#
# Sizing (from slurm_plan; say where each number came from):
#   --mem           CHANGE_ME
#   --cpus-per-task CHANGE_ME
#   --gres / GPU    CHANGE_ME
#   --time          CHANGE_ME
# Delete --gres for CPU-only jobs; add --constraint=... when the plan gives one; add --array=... for sweeps.

set -euo pipefail

# Environment (env_setup from the slurm-kit config, then the project's env)
# CHANGE_ME_ENV_SETUP
# conda activate CHANGE_ME_ENV

export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-1}" MKL_NUM_THREADS="${SLURM_CPUS_PER_TASK:-1}"

echo "job ${SLURM_JOB_ID:-local} task ${SLURM_ARRAY_TASK_ID:--} on $(hostname), cpus ${SLURM_CPUS_PER_TASK:-?}"
command -v nvidia-smi >/dev/null && nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader || true

OUT="${SLURM_KIT_OUT:-CHANGE_ME_OUT_ROOT/CHANGE_ME_PROJECT}"
mkdir -p "$OUT"

# For an array: pick this task's config, e.g.
# CONFIGS=(a b c); CFG="${CONFIGS[$SLURM_ARRAY_TASK_ID]}"; echo "config $CFG"

python CHANGE_ME.py --out "$OUT" "$@"
echo "finished $(date) exit $?"
