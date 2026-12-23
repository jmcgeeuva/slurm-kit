#!/bin/bash
#SBATCH --job-name=CHANGE_ME
# Resources (--partition, --gres, --constraint, --mem, --cpus-per-task, --time) are set at submit time
# by slurm_plan + slurm_submit, so this script can land on any GPU large enough.

set -euo pipefail

# Environment: make `conda activate` work, then pick the first env that supports the GPU this job got.
# (Set env_setup in the slurm-kit config to the same line.)
# source <miniforge>/etc/profile.d/conda.sh
# pick-env.sh is copied into the project's scripts/ folder (from the slurm-gpu-envs skill) and committed.
# Its arguments come from slurm_plan's "Activate line": the project's environments, preferred one first.
source "${SLURM_SUBMIT_DIR:-$PWD}/scripts/pick-env.sh" CHANGE_ME_env

echo "host $(hostname)  gpus: $(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader | paste -sd ';')"
echo "cpus ${SLURM_CPUS_PER_TASK:-?}  job ${SLURM_JOB_ID:-local}"

OUT="${SLURM_KIT_OUT:-$PWD/out}"
mkdir -p "$OUT/checkpoints"

# Multi-GPU: torchrun uses every GPU in the allocation.
NGPU=$(nvidia-smi -L | wc -l)
if [ "$NGPU" -gt 1 ]; then
  torchrun --standalone --nproc_per_node="$NGPU" train.py --out "$OUT" "$@"
else
  python train.py --out "$OUT" "$@"
fi
