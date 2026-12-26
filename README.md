<p align="center"><img src="docs/assets/icon.png" width="96" alt="slurm-kit icon"></p>

<h1 align="center">slurm-kit</h1>

<p align="center"><b>Run your Slurm cluster from a chat with your coding agent.</b><br>
Ask "how is training going?", "why is this job still pending?" or "my job only used 15% of its memory, fix it", and get a straight answer from <code>squeue</code>, <code>sacct</code> and your logs, without leaving your editor.</p>

<p align="center">An <a href="https://agent-plugins.org">Agent Plugin</a> for Claude Code, Codex, Cursor, GitHub Copilot and other agents that load Agent Plugins.<br>
One Python file, standard library only. Works on the cluster itself or from your laptop over <code>ssh</code>.</p>

```
you   > how are my runs doing?
agent > | Name         | Job   | Epoch/Iter         | Loss   | Status  | Latest validation           |
        | vit-pretrain | 41001 | ep 13/30 / it 6500 | 1.9102 | RUNNING | val acc@1 61.42 acc@5 84.90 |
        | llm-eval     | 41010 | it 1400            | 0.7896 | RUNNING | val_loss 0.9011 | ppl 2.46  |
        | vit-finetune | 41002 | -                  | -      | PENDING | -                           |

you   > anything wrong with my jobs?
agent > 41003 ablation-noaug will never start: it waits on 40990 with afterok, and 40990 hit its
        time limit. Cancel and resubmit with afterany.
        40991 clip-b200 failed in 41 s: "no kernel image is available for execution on the device".
        This environment's PyTorch doesn't support B200s; run it in your CUDA 12.8 env instead.
        llm-sweep_3 is queued twice (41011, 41012).

you   > launch the finetune run
agent > needs 2 GPUs ≥ 42G each, 6 CPUs, 84G RAM, 19:30 (from 3 past runs)
        fits: b200, a6000, a40, a100-80gb, rtx_pro_6000 (a100-40gb and v100 are too small)
        submitted to all five; it starts on whichever frees up first. Job 42001.

you   > eval-suite keeps emailing me "Memory Efficiency: 20%"
agent > Across 8 runs its peak was 15.3G of 64G. Ask for --mem=18G and --cpus-per-task=1,
        and --time=00:30:00 instead of 3 hours. Shall I update the batch script?
```

<sub>The queue, failure and memory answers use real tool output from the built-in demo cluster (shortened). The launch is an illustration. You can try it in one minute, see below.</sub>

## Why

Developing on a cluster means a lot of small chores between real work: checking the queue, finding the right log, working out why a job is pending, resubmitting after a timeout, guessing `--mem`. slurm-kit gives your agent tools for those chores and the habits that keep it safe on a shared cluster:

- **It reads your logs for you.** Training progress from plain-text, JSON-lines, timm and Hugging Face Trainer logs, as one table across all your jobs.
- **It knows why jobs fail or never start.** Dependency deadlocks, per-user GPU caps, out-of-memory, wrong CUDA build for the GPU, port collisions, time limits.
- **It sizes jobs from what they used.** `--mem`, `--cpus-per-task` and `--time` from every past run (array tasks included), not from one email, and the GPU type and count from measured GPU memory and your own queue waits.
- **You never pick a GPU.** "Launch the finetune run" sizes it from past runs (or a short smoke test on the cluster), finds every GPU type big enough, reads what is free right now, and submits to all of them at once so it starts wherever it can.
- **It submits the code you pushed.** `git pull --ff-only` before `sbatch`, no duplicate jobs, safe retry when the controller is busy, resumable chains past the time limit.
- **It can't wreck the queue.** It cancels by job id only, and a safety hook blocks `scancel -u $USER` and `rm -rf` of a scratch or home folder, whatever tool the agent uses (tested on 36 commands it must block and 12 it must allow: `python3 tests/test_guard.py`).

## Results

An A/B test on a university Slurm cluster. The task was a 12-task GPU evaluation sweep, launched by Claude Code without slurm-kit, then with three versions of it. Every session got the same prompt and the same facts, including where past runs were recorded.

| Same 12-task sweep | Without slurm-kit | slurm-kit 0.9 | slurm-kit 0.10 | slurm-kit 0.13 |
|---|---|---|---|---|
| Request per task | 4 CPUs, 48G | 2 CPUs, 23G | 1 CPU; 12G or 23G by task | 1 CPU; 12G, 23G or 33G |
| Memory efficiency (median per task) | 27% | 44% | **70%** | 61%³ |
| Memory requested (GB-hours) | 187 | 90 | 101¹ | 118 |
| CPU efficiency (median per task) | 26% | 51% | **92%** | 91% |
| Core-hours requested | 15.6 | 7.8 | 4.3 | 4.4 (−72%) |
| Median task runtime | 14.0 min | 14.1 min | 15.3 min | 16.1 min |
| Tasks completed | 12/12 | 12/12 | 12/12¹ | 12/12³ |
| Service units billed | 814 | 755 | 831² | **738**³ |

slurm-kit sizes each task from the cluster's accounting of past runs of this exact submission (same script, arguments and environment variables). Version 0.10 added per-task sizing, one CPU for single-threaded code, and a smaller margin for jobs measured many times with stable peaks.

¹ In the 0.10 run, 2 of the 12 tasks failed after 36 seconds. Their node ran out of memory while the tasks were using 2–4G of their 23G. When they were relaunched, they peaked at 18G and completed. The 101 GB-hours include that relaunch. A launcher error requested 64G for it instead of the planned 33G (since fixed), and that run alone was 43 GB-hours. slurm-kit 0.12 now recognizes this failure, raises those tasks' memory and relaunches them once on its own.

² GPU time dominates the bill. The relaunch ran on A100s, which bill about 3× an A6000. The ten first-try tasks cost 463 SU.

³ The 0.13 run did not go cleanly. The main session overrode the launcher's plan and resubmitted the sweep, partly onto B200s that the environment didn't support (about 290 SU wasted). Two tasks then timed out on 1 CPU (about 150 SU) and were relaunched together at 33G, which lowered memory efficiency. The 738 SU counts the successful runs only. Each problem now has a fix: slurm-kit 0.13.2 refuses to cancel its own jobs unless you ask, 0.14 stops after repeated fast failures and asks before blocking a GPU type, and 0.14.1 gives CPU-starved tasks more CPUs and time.

Four runs of one sweep: treat it as an example, not a benchmark.

**Replay of 90 days of real jobs.** To test beyond one sweep, `slurm_replay` re-sized 907 finished jobs (59 job names) from the earlier runs of the same command, as slurm-kit would have. Memory efficiency went from 13% to 49% and CPU efficiency from 22% to 53%; requested memory fell 42% and core-hours 65%. The cost: 5.2% of jobs would have run out of memory and 4.7% out of GPU memory, against 2.8% of these jobs actually failing. Most of those were the same command suddenly needing much more (up to 21×), which no margin absorbs. So 0.16 stamps each job with its commit and smoke-tests after a code change, and retries once with twice the memory or the next GPU size up. On the replay, one retry brings final failures to 2.6% (memory) and 1.7% (GPU memory). Jobs with no earlier run of the same command (1,081) aren't counted: slurm-kit smoke-tests those. The [method and raw numbers](docs/RESULTS.md) are in the docs.

## What's inside

| | What it does |
|---|---|
| **Background agents** | `slurm-launcher` runs a whole launch and `slurm-triage` a whole diagnosis in the background, so your main session gets a summary of a dozen lines instead of plan tables and log tails. Their model is a setting (`launcher_model`, `triage_model`; default `haiku`). The launcher never edits your training code. |
| **`slurm` MCP server** | 21 tools: config, connection check, queue, history, log tail, training progress (with live GPU use), launch planning (with SU cost and GPU slices), multi-GPU scaling check, SU usage totals, submit, commit-and-push of launch files, cancel by id, priority (nice), efficiency and right-sizing, a replay of your past jobs ("what would slurm-kit have saved?"), your queue-wait history, triage (doctor), per-GPU environment audit, build and probe, and a GPU scout. [Tool reference](docs/TOOLS.md). |
| **`slurm-launch`** | "Launch X" or "relaunch the job that failed": a background agent writes the batch script if needed, smoke-tests it (which also measures it), sizes the run and submits it to every GPU type large enough. |
| **`slurm-creator`** | "Write a Slurm script for X" (training, eval, benchmark, sweep, preprocessing): a script with every resource line sized by `slurm_plan` and a comment saying where each number came from. Asks once for your account and remembers it. Ask for **safe mode** when a run must not fail and can wait: more memory, CPUs and time than measured. |
| **`slurm-workflow`** | The safe way to work on a cluster: git-synced code, outputs on scratch, no compute on the login node, cancel by job id only. |
| **`slurm-watch`** | "How is training going?" as a table, once or every N hours. |
| **`slurm-doctor`** | Jobs that will never start, jobs that ended badly with the likely cause from the log, and duplicate submissions. |
| **`slurm-rightsize`** | Turns "Memory Efficiency: 15%" into measured `--mem`, `--cpus-per-task` and `--time`, picks the GPU type that fits the measured GPU memory and starts soonest for you, and updates the batch script. |
| **`slurm-chain`** | Training longer than the time limit as resumable `afterany` chains, with a check that the next link really resumed. |
| **`slurm-priority`** | "Run the vision jobs first" reorders your own pending jobs with nice values. |
| **`slurm-gpu-envs`** | Reads which GPUs each conda environment's PyTorch was compiled for, without submitting a job, and starts each job in one that supports the GPU it got (e.g. a CUDA 12.8 build on Blackwell), instead of excluding nodes. Scores can shift between environments, so it warns when an array's tasks could run in different ones. Asks once before pairing environments, and can build a missing one after you approve the exact commands. |
| **`slurm-gpu-scout`** | Reads cluster-wide GPU load as totals only (never other users' names or jobs); used by every launch, and answers "where are GPUs free?". Can be switched off. |
| **`gpu-node-doctor`** | For jobs that hang with no error: measure failure rates, bisect with tiny jobs, and draft a support ticket. |
| **Safety hook** | Blocks mass cancels and deleting a whole scratch or home folder. |

## The flow

From your own training code to results on scratch. slurm-kit never writes or edits your training code — it starts from code you already have.

```mermaid
flowchart TD
    setup["<b>First-run setup</b><br/>host · account · out_root · env_setup<br/>saved to one config.json"]
    sync["<b>Sync code</b> (slurm-workflow)<br/>git push here · git pull on the cluster"]
    audit["<b>Audit environments</b> (slurm-gpu-envs)<br/>which GPU archs each env's PyTorch supports<br/><i>optional · remembered per project</i>"]
    write["<b>Write the script</b> (slurm-creator)<br/>--mem, --cpus, --gres, --time, partition<br/>sized from your code + measured past runs"]
    launch["<b>Launch</b> (slurm-launch → launcher agent)<br/>smoke-test · multi-GPU scaling · slurm_plan<br/>submit to every GPU type big enough"]
    gate{"<b>slurm_submit gate</b><br/>env can't run on that GPU?<br/>Python script with no env line?"}
    queued(["Queued / running<br/>results → scratch (out_root)"])
    watch["<b>Monitor</b> (slurm-watch)<br/>table: job · epoch/iter · loss · val<br/>once, or every N hours"]
    triage["<b>Triage</b> (slurm-doctor → triage agent)<br/>won't-start · OOM · wrong-GPU env · timeouts"]
    fix["<b>Follow-through</b><br/>slurm-rightsize · slurm-priority · slurm-chain"]

    setup --> sync --> audit --> write --> launch --> gate
    gate -- "refuses, names the fix<br/>(override any_gpu / no_env)" --> write
    gate -- passes --> queued --> watch
    watch -- healthy --> queued
    watch -- "stuck / failed / wasteful" --> triage --> fix --> launch
```

Host, account, out_root and env_setup are install-wide (one `config.json`); only the environment a project uses is remembered per project (keyed by the project folder name). See the [tool reference](docs/TOOLS.md) and [configuration](docs/CONFIG.md).

## Try it in one minute, no cluster needed

slurm-kit has a small built-in **demo cluster**. Clone the repo and start Claude Code with it:

```bash
git clone https://github.com/jmcgeeuva/slurm-kit.git
```

```bash
claude --plugin-dir ./slurm-kit
```

Say "use the slurm-kit demo cluster", then ask "what's in my queue?", "how are my runs doing?" or "anything wrong with my jobs?".

## Install

Pick the setup that matches where your agent runs.

| | Your agent runs **on the cluster** | Your agent runs **on your laptop** |
|---|---|---|
| Typical case | Claude Code in a terminal on the login node, or on a machine that has `sbatch` | Claude Code on your Mac/Linux machine, cluster reached by `ssh` |
| `host` setting | `"local"` | your `~/.ssh/config` alias, e.g. `"mycluster"` |
| Needs | Python 3.9+ on `PATH` there | VPN up if your site needs it, `ssh mycluster` working with a key, Python 3.9+ on the laptop |
| Guide | **[Install 1: on the cluster](docs/INSTALL-LOCAL.md)** | **[Install 2: over SSH](docs/INSTALL-SSH.md)** |

Both start the same way in Claude Code:

```bash
claude plugin marketplace add jmcgeeuva/slurm-kit
```

```bash
claude plugin install slurm-kit@slurm-kit
```

Then start a new session and ask about your jobs. Nothing is preset, so the agent first asks where your cluster is, which account to charge, where output goes and how conda is loaded, and offers the choices it finds. Every setting is explained in **[Configuration](docs/CONFIG.md)**.

Other Agent Plugins clients read `plugin.json`, `skills/`, `mcp.json` and `hooks.json` from this repo directly; see the [compatible clients](https://agent-plugins.org/compatible-clients) list for how each one installs a plugin.

### Uninstall

```bash
claude plugin uninstall slurm-kit@slurm-kit
```

To also drop the marketplace entry:

```bash
claude plugin marketplace remove slurm-kit
```

Uninstalling removes the plugin but leaves your settings behind. slurm-kit keeps a single `config.json` (host, account, output root, environments) — delete it if you want a clean slate:

- Default location: `~/.config/slurm-kit/config.json` (remove the whole `~/.config/slurm-kit/` folder).
- If `$SLURM_KIT_CONFIG`, `$PLUGIN_DATA` or `$CLAUDE_PLUGIN_DATA` is set, the file lives there instead.

On the cluster itself, environment facts are cached in `~/.config/slurm-kit/` there too (`env-facts.tsv` and `env-runs/`); remove that folder on the cluster to clear them. slurm-kit never touches your job output, scripts or scratch data.

## Usage

Ask in plain words; the agent picks the tool.

| Ask | What happens |
|---|---|
| "how are my runs doing?" | Progress table from every running job's log |
| "why is 41003 still pending?" / "anything wrong with my jobs?" | Pending reasons decoded, failed jobs matched to a cause and fix |
| "launch the finetune run" / "write a Slurm script for train.py and launch it" | Smoke test if it has never run, sizing from measurements, submitted to every GPU big enough |
| "push and submit `scripts/train.sbatch` in `workdir/myproject`" | `git pull` on the cluster, duplicate check, `sbatch`, job id back |
| "this needs 5 days but the limit is 3" | A resumable `afterany` chain, checked at each link |
| "eval-suite only used 15% of its memory" | Measured `--mem`/`--cpus-per-task`/`--time` from all past runs, script updated on request |
| "run the vision jobs first" | Your pending jobs reordered with nice values |
| "cancel 41011" | That job, and only that job |

## Requirements

- A Slurm cluster where you can run `squeue`, `sbatch` and `sacct` (tested with Slurm 25.05).
- Python 3.9 or newer wherever the agent runs. Nothing to `pip install`.
- For Install 2: OpenSSH (macOS, Linux, or WSL on Windows) and your site's VPN when you are off campus.
- GPU features (`slurm-gpu-envs`, `gpu-node-doctor`) assume NVIDIA GPUs and conda environments.

## What the agent will and won't do

It reads queue, accounting and log data for **your** jobs. It submits, cancels and reorders jobs only when you ask (a launch can include a smoke test and one retry of a failed task), cancels by explicit job id only, and never types passwords or one-time codes. To place launches it reads cluster-wide GPU load as totals only, never other users' names or jobs; `gpu_scout: "off"` turns that off. slurm-kit has no telemetry and contacts only your cluster, plus your own git remote when you ask it to push and the package indexes when you approve an environment build. What the tools return goes to your coding agent, like anything else it reads.

## Contributing

Log formats the progress parser misses, error messages the doctor should recognise, and notes on how your site differs are all welcome. Open an issue with a sample log line (with paths and names removed). See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT, see [LICENSE](LICENSE).
