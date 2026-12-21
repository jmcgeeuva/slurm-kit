---
name: gpu-node-doctor
description: Diagnose GPU jobs that hang, stall or crash in ways that look like a bad node or GPU type - multi-GPU jobs stuck RUNNING with no progress, NCCL hangs or timeouts, repeated launch failures on one node - by measuring failure rates, bisecting with tiny Slurm jobs and live snapshots, and ending with a support-ticket draft saved in the project. Use when the user suspects a broken node or GPU, a hang has no error message, or they want to file a ticket with their cluster's support team.
license: MIT
compatibility: Slurm cluster; srun --overlap for live snapshots. scripts/collective_probe.py needs PyTorch with 2+ GPUs.
---

# GPU node doctor

Goal: find whether the fault follows the **node**, the **GPU type** or the **software**, with numbers, then hand the user a ticket they can send. Don't ban nodes as a first move: the most common "bad node" turns out to be software that hangs everywhere at some rate.

## 1. Measure, don't guess

- Count failures per unit of work (hangs per 1k training steps), not per hour, and per node / GPU type / setting. Write the counts in a small table as you go.
- Note the job ids, nodes (`slurm_history`, `sacct -j <id> -o JobID,NodeList,State`), GPU type, driver, and library versions (torch/JAX, CUDA, NCCL).

## 2. Look inside a stuck job while it is stuck

```bash
srun --jobid=<id> --overlap nvidia-smi                       # GPUs busy, or idle at low power?
srun --jobid=<id> --overlap bash -c 'top -b -n1 -H -u $USER | head -40'   # which threads spin
sstat -j <id>.batch -o JobID,TRESUsageInTot                   # usage over time
```

Idle GPUs plus one spinning communication thread points to a collective deadlock, not a dead GPU. Scripts you run with `--overlap` must be on shared storage. `py-spy`/`gdb` are often blocked on clusters (ptrace restrictions); don't count on them. `sacct` GPU utilization for finished jobs is often a high-water mark, not an average.

## 3. Bisect with tiny jobs

Submit two or three short jobs on the suspect node or GPU type:
- **A**: the data pipeline alone (no GPUs talking to each other).
- **B**: a bare multi-GPU collective loop: [scripts/collective_probe.py](scripts/collective_probe.py) (`torchrun --nproc_per_node=2 collective_probe.py --steps 20000`), with `NCCL_DEBUG=INFO`. It prints a heartbeat and reports the step where it stalls.
- **C**: B with one setting changed: `NCCL_P2P_DISABLE=1`, `NCCL_SHM_DISABLE=1`, or `NCCL_LAUNCH_MODE=PARALLEL` (fixes a known deadlock when one process drives several GPUs with older NCCL, e.g. JAX `pmap`).

If B hangs on a node you thought was good too, it's software, not the node. If a setting makes the hang rate go to zero over many steps (tens of thousands or more), that is the workaround.

## 4. Check the platform only if the above points there

Driver version per node, `nvidia-smi topo -m` (PCIe/NVLink layout), CPU generation, IOMMU. Compare a failing node with a working one of the same GPU type.

## 5. Verify before concluding

Re-check the numbers: are the rates different given the counts (with 2 hangs in 80k steps vs 0 in 146k, say how sure that is)? If a second agent or person is available, have them check the claims. Overstating a hardware difference in a ticket costs credibility; the first draft of a real ticket did exactly that.

## 6. Ticket

Fill [references/ticket-template.md](references/ticket-template.md) and **save it in the project** (e.g. `notes/tickets/YYYY-MM-DD-<node-or-gpu>.md`) so later sessions can find what was reported and what support said. The user sends it; never send it yourself. Keep it short and factual. Mark anything unverified as such.

If a workaround was found (an environment variable), put it in the job scripts and the project's site facts, and remove any temporary node bans (`--exclude`, `SBATCH_EXCLUDE`) once it is confirmed.
