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

## Second run: slurm-kit 0.10

Same sweep and prompt, about a day later, with three planner changes:
- 1 CPU for single-threaded code (90th-percentile busy cores ≤ 1.35 for GPU jobs);
- a × 1.1 memory margin for jobs measured 10+ times whose largest peak is within 10% of the 90th percentile;
- per-task sizing, which split the array into two groups: four tasks at 12G and eight at 23G.

| | slurm-kit 0.10, first try (10 tasks) | Relaunch of 2 tasks | Whole sweep |
|---|---|---|---|
| Tasks completed | 10/12 | 2/2 | 12/12 |
| Request per task | 1 CPU; 12G or 23G | 2 CPUs, 64G | |
| GPU types | A6000 | A100-80GB | |
| Memory efficiency, median | 72% | 27% | 70% |
| Memory used / requested, GB-hours | 55% of 58 | 27% of 43 | 43% of 101 |
| CPU efficiency, median | 93% | 50% | 92% |
| Core-hours requested | 2.9 | 1.4 | 4.3 |
| Largest peak RAM / GPU memory | 18.4G / 39.8G | 18.0G / 38.8G | 18.4G / 39.8G |
| Median task runtime | 14.5 min | 20.3 min | 15.3 min |
| Service units | 463 | 368 | 831 |

**What happened to the two failed tasks.** Both started on the same node at the same moment. Both died after 36 seconds with `Cannot allocate memory` while using 1.7G and 3.9G of their 23G. Slurm had allocated 229 of the node's 257 GB, and only 20 GB was free. The memory requests weren't too small; the node was overcommitted. The batch script's own comment warns that data-loader workers reserve far more memory than they use, which measured peaks can't see.

**What changed in response (0.12–0.13):**
- `slurm_doctor` names this failure.
- `slurm_plan` raises the affected tasks' memory to 1.4× the request that failed.
- `slurm-watch` relaunches them once.
- The launcher reads failure sizes stated in script comments.
- The launcher uses the plan's numbers exactly. The relaunch here asked for 64G and 2 CPUs (the script's own values) against a plan of 33G and 1 CPU; that rule is now fixed.

The relaunch ran on A100s, which bill about 3× an A6000, so the whole sweep billed slightly more than the run without slurm-kit. The ten tasks that ran first time cost 463 SU, against 814 without slurm-kit.

## Token use (synthetic tasks)

Twelve runs per arm on a fake cluster (both arms saw the same nodes, queue and history). There were four tasks:

- launch a 6-hour run on a GPU with at least 40 GB;
- fix and relaunch a job that failed with "no kernel image";
- relaunch a job that ran out of host memory;
- launch on a cluster where most GPUs are taken.

Both arms submitted a correct job in 12 of 12 runs. With slurm-kit, the main session used fewer turns on three of the four tasks, and about 60% fewer tokens on the crowded-cluster task. The background launcher ran on a smaller model, so total tokens were higher (1–3×) at about the same price. Every launch the launcher handled went out with a smoke test that gates the real run.
