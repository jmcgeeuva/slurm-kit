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

## Third run: slurm-kit 0.13

Same sweep and prompt, with per-task sizing and the node-memory fixes from 0.12.

| | slurm-kit 0.13, first try (10 tasks) + relaunch of 2 tasks |
|---|---|
| Tasks completed | 12/12 |
| Request per task | 1 CPU; 12G, 23G or 33G |
| GPU types | A40, A6000 |
| Memory efficiency, median | 61% |
| Memory used / requested, GB-hours | 53% of 118 |
| CPU efficiency, median | 91% |
| Core-hours requested | 4.4 |
| Largest peak RAM / GPU memory | 17.9G / 41.1G |
| Median task runtime / queue wait | 16.1 min / 4.0 min |
| Service units | 738 |

**What went wrong, and the cost outside the 738 SU:**
- **The main session overrode the launcher (about 290 SU).** The launcher submitted the planned per-task jobs. The main session then cancelled them, resubmitted the sweep at 40G and 5 CPUs, and let it run on B200s, where the environment fails with `named symbol not found`. Six tasks failed before the runs were stopped.
- **Two tasks timed out (about 150 SU).** They ran on 1 CPU and hit the 30-minute limit. Past runs at 1 CPU took 2.2× as long as runs with more CPUs, even though the CPU wasn't fully busy.
- **The relaunch of those two tasks used one size for both (33G).** That lowered memory efficiency from about 70% to 61%. One of them also lost 28 minutes to a node failure; Slurm requeued it automatically.

**What changed in response:**
- 0.13.1: the environment check recognizes the B200 failure, and the slurm-launch skill passes the launcher's result on without resizing, cancelling or resubmitting.
- 0.13.2: `slurm_cancel` refuses to cancel jobs slurm-kit submitted unless the user asked for it, and a hook blocks a raw `scancel` of them.
- 0.14: `slurm_submit` refuses after repeated fast failures of the same job (`max_fast_failures`, default 2, 0 turns it off). GPU types are never excluded automatically; the plan asks "GPU type X keeps failing. Do you want to block it?"
- 0.14.1: tasks that ran much slower at a lower CPU count get more CPUs, and time limits come from runs at the same CPU count.
- 0.15: a relaunch of some tasks of an array is sized per task.

## Replay: 90 days of real jobs

One sweep is one example, so `slurm_replay` re-sizes every finished job in your accounting history as slurm-kit would have, using only earlier runs of the same command (same script, arguments and environment variables). A job "would fail" if its measured peak memory, GPU memory or run time is above what slurm-kit would have requested.

On 90 days of one user's history: 907 finished jobs with at least 3 earlier runs of the same command, across 59 job names. Another 1,081 jobs had no earlier run of their command; slurm-kit smoke-tests those, so they aren't counted. Of all jobs in the period, 2.8% actually failed.

| | As submitted | slurm-kit sizing |
|---|---|---|
| Memory efficiency | 13% | 49% |
| Memory requested (GB-hours) | 29,554 | 17,120 (−42%) |
| CPU efficiency | 22% | 53% |
| Core-hours requested | 4,775 | 1,661 (−65%) |
| Would run out of memory | | 5.2% |
| Would run out of time | | 1.0% |
| Would run out of GPU memory | | 4.7% |

CPU efficiency is lower here than in the sweep (53% against 91%) because it is a different measure: one single-threaded sweep there, and 907 jobs of every kind here.

**Why memory and GPU failures don't reach 1%.** The failures are concentrated: 16 submissions account for the memory failures and 8 for the GPU ones. Most are array tasks that needed far more than any earlier run of the same command, even the largest task of the whole array; at the 99th percentile the jump was 21×. That is a code or data change, and a larger margin only wastes memory: tripling every request still left 2.4% failing, at 30% memory efficiency.

**What 0.16 does about it:**
- Each job is stamped with the git commit it ran. When the code changed since the last measured run, the launcher smoke-tests first.
- A job that runs out of memory, GPU memory or time is retried once, with twice the memory, the next GPU size up or more time.

On the replay, one retry brings final failures to 2.6% (memory) and 1.7% (GPU memory), at about 6% extra compute for the failed first tries. The commit check can't be scored on past jobs, which carry no commit stamp.

## Token use (synthetic tasks)

Twelve runs per arm on a fake cluster (both arms saw the same nodes, queue and history). There were four tasks:

- launch a 6-hour run on a GPU with at least 40 GB;
- fix and relaunch a job that failed with "no kernel image";
- relaunch a job that ran out of host memory;
- launch on a cluster where most GPUs are taken.

Both arms submitted a correct job in 12 of 12 runs. With slurm-kit, the main session used fewer turns on three of the four tasks, and about 60% fewer tokens on the crowded-cluster task. The background launcher ran on a smaller model, so total tokens were higher (1–3×) at about the same price. Every launch the launcher handled went out with a smoke test that gates the real run.
