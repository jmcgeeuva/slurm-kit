# Results

## A/B: one GPU sweep, launched with and without slurm-kit

**Setup.** A university Slurm cluster (Slurm 25.05) with A40, A6000, A100, RTX PRO 6000 and B200 GPU partitions. The job was an existing 12-task array that evaluates models on one GPU per task, with a batch script that asks for 1 GPU, 4 CPUs and 64G by default. It had run many times before, so the cluster's accounting held measurements of it.

Two Claude Code sessions (same model, same day, fresh context, no user settings) got the same prompt. The prompt said:

- launch the 12-task array from the existing script;
- don't change the repository;
- choose GPU, memory, CPUs and time to use the cluster efficiently;
- past runs are recorded under the job's name;
- the submitting shell needs `module load miniforge`.

- **Without slurm-kit:** the session had `ssh` to the cluster. It read the accounting of the last identical run and submitted with 4 CPUs, 48G and 1:15:00 on A40/A6000 partitions.
- **With slurm-kit:**
  1. The `slurm-launch` skill handed the launch to the `slurm-launcher` agent.
  2. The agent called `slurm_plan` with the script, arguments and environment variables as submitted, so only past runs of this exact submission were measured (36 runs).
  3. It submitted with 2 CPUs, 23G and 1:15:00 on every partition whose GPUs hold the measured GPU-memory peak plus 5%.

The two arrays ran about 45 minutes apart, so queue waits are not comparable and are left out of the comparison.

**Results** (from `sacct` after both arrays finished; efficiency = peak RSS / requested memory and CPU time / (elapsed × CPUs), median over the 12 tasks):

| | Without slurm-kit | With slurm-kit |
|---|---|---|
| Tasks completed | 12/12 | 12/12 |
| Request per task | 4 CPUs, 48G | 2 CPUs, 23G |
| GPU types it ran on | A40 | A40, A6000, A100-80GB |
| Memory efficiency, median | 27% | 44% |
| Memory used / requested, GB-hours | 25% of 187 | 50% of 90 |
| CPU efficiency, median | 26% | 51% |
| Core-hours requested | 15.6 | 7.8 |
| Largest peak RAM / GPU memory | 18.6G / 41.1G | 18.0G / 39.8G |
| Median task runtime | 14.0 min | 14.1 min |
| Service units | 814 | 755 |

**Limits.**
- This is one job, run once per arm.
- The session without slurm-kit was a strong baseline: it was told where past runs were recorded, it read them, and it chose cheaper GPUs by itself.
- Service units depend on which GPU type each task landed on, which depends on the queue at the time.

## Token use (synthetic tasks)

Twelve runs per arm on a fake cluster (both arms saw the same nodes, queue and history). There were four tasks:

- launch a 6-hour run on a GPU with at least 40 GB;
- fix and relaunch a job that failed with "no kernel image";
- relaunch a job that ran out of host memory;
- launch on a cluster where most GPUs are taken.

Both arms submitted a correct job in 12 of 12 runs. With slurm-kit, the main session used fewer turns on three of the four tasks, and about 60% fewer tokens on the crowded-cluster task. The background launcher ran on a smaller model, so total tokens were higher (1–3×) at about the same price. Every launch the launcher handled went out with a smoke test that gates the real run.
