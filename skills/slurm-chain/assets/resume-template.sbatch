#!/bin/bash
#SBATCH --job-name=train-chain
#SBATCH --time=2-23:00:00
#SBATCH --signal=B:USR1@600          # warn the script 10 min before the time limit
# Submit as a chain:  slurm_submit script=this.sbatch chain=4
set -euo pipefail
CKPT_DIR="${SLURM_KIT_OUT:-$PWD/out}/checkpoints/${SLURM_JOB_NAME}"
mkdir -p "$CKPT_DIR"
if [ -f "$CKPT_DIR/DONE" ]; then
  echo "Training already finished; nothing to do."; exit 0
fi
# Forward the warning to the training process so it saves a checkpoint and exits cleanly.
trap 'echo "time limit near: asking trainer to checkpoint"; kill -USR1 "$TRAIN_PID" 2>/dev/null' USR1
python train.py --ckpt-dir "$CKPT_DIR" --resume auto &   # trainer: load latest ckpt if present,
TRAIN_PID=$!                                              # save on SIGUSR1, write DONE when finished
wait "$TRAIN_PID" || wait "$TRAIN_PID"
