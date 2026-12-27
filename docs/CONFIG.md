# Configuration

slurm-kit has one small JSON config file. The easiest way to change it is to ask the agent ("set the Slurm account to my_alloc", "turn the GPU scout to auto"), which calls the `slurm_config` tool and prints the result. Ask "show the Slurm config" to see the file's location and current values.

## Where the file lives

The server uses the first of these that is set:

1. `$SLURM_KIT_CONFIG`: a full path to a JSON file, for keeping several clusters apart (see below).
2. `$PLUGIN_DATA/config.json` or `$CLAUDE_PLUGIN_DATA/config.json`: the plugin's data folder, when the agent provides one.
3. `~/.config/slurm-kit/config.json`.

Nothing is set on install. The first time you ask for something, the agent asks for the four settings only you know: `host`, `account`, `out_root` and `env_setup`. Until `host` is set no cluster tool runs, and until all four are answered nothing is planned or submitted. To help you answer, it lists the accounts, scratch folder and conda modules it finds once connected. Files the tools write (`env_facts.json` from the environment audit, `env_matrix.json` from the probe, probe job state) go in the same folder as the config.

## Settings

| Key | Default | What it is | Example |
|---|---|---|---|
| `host` | empty: asked | Where Slurm runs. `"local"`: run commands on this machine through `bash -lc` ([Install 1](INSTALL-LOCAL.md)). Any other value is an alias from `~/.ssh/config`, used as `ssh -o BatchMode=yes <host> <command>` ([Install 2](INSTALL-SSH.md)). `"demo"`: a built-in fake cluster to try things on. | `"mycluster"` |
| `account` | empty: asked | Slurm account added to every submit as `--account`. `"none"` if your site does not need one or your scripts set it. | `"my_alloc"` |
| `out_root` | empty: asked | Folder on the cluster for job output. A job submitted from `.../myproject` writes its log to `out_root/myproject/logs/<job name>_<job id>.out`, and gets `SLURM_KIT_OUT=out_root/myproject` in its environment for your script to use. Use `$USER` or `$HOME`, not `~`. | `"/scratch/$USER/out"` |
| `workdir` | `"~/workdir"` | Folder on the cluster that holds your project clones. Its last path part is used to group jobs by project in tables ("vision", "llm-probe"); `remote_dir` in a submit is usually inside it. | `"~/code"` |
| `gpu_scout` | `"on"` | Live, cluster-wide GPU load (totals only, never other users' names). `"on"`: `slurm_plan` reads it on every launch to pick where the job can start, and `slurm_availability` answers when asked. `"auto"`: also points out when your jobs are stuck pending. `"off"`: no cluster-wide reads; launches are ranked by your own wait history. | `"off"` |
| `launcher_model` | `"haiku"` | Model for the background `slurm-launcher` agent that runs launches (smoke test, plan, submit) and returns a short summary. Switch to `sonnet` or `opus` if it makes mistakes; `inherit` uses the main session's model. | `"sonnet"` |
| `triage_model` | `"haiku"` | Model for the background `slurm-triage` agent behind `slurm-doctor`. | `"sonnet"` |
| `raw_sbatch` | `"redirect"` | The safety hook turns away `sbatch` typed in the shell (except `--test-only`) and points the agent to `slurm-launch` / `slurm_submit`, so launches go through sizing, logs and duplicate checks. Set `"passthrough"` to let raw `sbatch` through. | `"passthrough"` |
| `raw_scancel` | `redirect` | `redirect`: the safety hook sends raw `scancel` to `slurm_cancel`, which refuses jobs slurm-kit launched unless the user asked for the cancel. `passthrough`: let raw `scancel <id>` through (mass cancels stay blocked). | `passthrough` |
| `max_fast_failures` | `2` | `slurm_submit` refuses a job after this many submissions in a row failed within 10 minutes without a task completing, until the user asks for it in their own words. `0` turns the limit off. | `3` |
| `auto_retry` | `true` | Retry a job once when it runs out of memory (twice the memory that ran out), GPU memory (the next GPU size up) or time (more time). A second retry needs you. `false` only reports the failure. | `false` |
| `gpu_choices` | `{}` | Per job name, GPU types you chose to `block` or `allow`. When a GPU type keeps failing for a job, `slurm_plan` asks you whether to block it and never leaves it out by itself. | `{"train": {"b200": "block"}}` |
| `watch_auto_stop` | `true` | Repeated progress updates stop when every job has finished, and pause while only queued jobs remain, checking again around Slurm's predicted start. Set `false` to keep them running until you stop them. | `false` |
| `watch_recheck_minutes` | `60` | While only queued jobs remain and Slurm has no start prediction, check again after this many minutes. | `30` |
| `watch_max_pause_hours` | `6` | Longest pause between checks while jobs are queued, even when the predicted start is later (jobs often start earlier). | `3` |
| `relaunch_on_node_oom` | `true` | When tasks die early because the node ran out of memory while they used far less than they asked for, relaunch them once with 1.4× the memory (`slurm-watch`). `false` only reports it. | `false` |
| `safe_mode` | `false` | Size every launch in safe mode: memory ≥ measured peak × 1.5, CPUs × 1.5 (at least + 1), GPU memory + 15%, time × 2 of the longest run. Jobs wait longer and use more allocation but rarely fail for lack of resources. Per launch: `slurm_plan safe: true`, or ask for "safe mode". | `true` |
| `gpu_idle_hours` | none | Your site's limit for GPU jobs that leave their GPU idle, if it has one. `slurm_doctor` then shows the time left before a job would hit it. | `3` |
| `launch_partitions` | `[]` | Partitions `slurm_plan` may use besides the ones you used in the last 30 days. Open partitions you have never used are left out on purpose, because some are reserved by policy rather than by Slurm settings. | `["gpu-h100"]` |
| `scout_min_pending` | `2` | With `gpu_scout: "auto"`, how many of your jobs must be waiting before the scout is suggested. | `3` |
| `env_setup` | empty: asked | Shell line that makes `conda activate` work inside a batch job on your site. `"none"` if nothing is needed. The only setup the environment audit needs, and run before every `sbatch` so jobs that inherit the submitting shell (`--export=ALL`) can find conda even over a non-interactive SSH connection. | `"module load miniforge && source activate base"` |
| `gpu_mem` | `{}` | GB of memory per GPU for gres type names the built-in table doesn't know (it covers common NVIDIA and AMD datacenter and workstation GPUs, and reads names like `1g.24gb`). Used by `slurm_efficiency` to pick a GPU type. | `{"l40s_custom": 48}` |
| `gpu_cap` | `{}` | NVIDIA compute capability for gres type names the built-in table doesn't know. One reported by a real job is used automatically. | `{"mygpu": "9.0"}` |
| `env_groups` | `{}` | Conda environments you approved as interchangeable, preferred one first. slurm-kit suggests pairs and asks once. | `{"torch25": ["torch25", "torch211-cu128"]}` |
| `project_envs` | `{}` | Which group each project uses, by project folder name. | `{"vision": "torch25"}` |
| `projects` | `{}` | Per-project overrides for `host`, `account`, `out_root` and `env_setup`, by project folder name, laid over the global values. Set one with "use clusterB for the vision project". Once any project is set, slurm-kit asks before it runs a project it hasn't seen. Everything else stays global. | `{"vision": {"host": "clusterB"}}` |
| `env_build` | `"login"` | Where a new environment is built: on the login node in the background, or `"job"` for a CPU job, if your site doesn't allow installs on login nodes. | `"job"` |
| `env_declined` | `[]` | Pairs you said no to, so they aren't suggested again. | `["torch25+old-env"]` |
| `envs` | `[]` | Conda environments the optional probe tests on each GPU type. The audit finds environments by itself. | `["torch25", "torch211-cu128"]` |

## Full example

```json
{
  "host": "mycluster",
  "account": "my_alloc",
  "out_root": "/scratch/$USER/out",
  "workdir": "~/workdir",
  "gpu_scout": "auto",
  "scout_min_pending": 2,
  "env_setup": "module load miniforge",
  "env_groups": {"torch25": ["torch25", "torch211-cu128"]},
  "project_envs": {"vision": "torch25"}
}
```

## Several clusters

Keep one file per cluster and pick it with `SLURM_KIT_CONFIG` when you start the agent:

```bash
SLURM_KIT_CONFIG=~/.config/slurm-kit/clusterA.json claude
```

## Per-project settings

If you run different projects on different clusters from one machine, you don't need a separate file per cluster. Keep one config and give a project its own `host`, `account`, `out_root` or `env_setup`; they are laid over the global values, and anything you don't set is inherited.

Ask "use clusterB and account alloc2 for the vision project", and slurm-kit stores it under `projects`, keyed by the project's folder name:

```json
{
  "host": "clusterA",
  "account": "alloc1",
  "out_root": "/scratch/$USER/out",
  "projects": {
    "vision": {"host": "clusterB", "account": "alloc2"}
  }
}
```

Here jobs for `vision` go to `clusterB` on `alloc2` but still use the global `out_root`; every other project uses `clusterA` and `alloc1`.

Once you have set any project this way, the first time slurm-kit meets a project with no entry it shows the global settings and asks whether they are right for it, before running anything — so a new project can't silently inherit the wrong cluster. Answer once and it remembers the project (a project it already picks an environment for counts as known). An empty entry means "these globals are fine". Until you set your first project, nothing changes: one global config, no questions.

Only `host`, `account`, `out_root` and `env_setup` can differ per project. Environment groups, GPU facts, model choices and the rest stay global on purpose.

## Per-GPU environments

On clusters with mixed GPU generations, one conda environment often fails on the newest GPUs ("no kernel image is available"). Instead of excluding those nodes, slurm-kit works out which environment supports which GPU, and each job activates the right one when it starts. The only setup is `env_setup`.

1. **Audit.** Ask "which of my environments work on which GPUs?". slurm-kit reads each environment's PyTorch on the login node and compares the GPU architectures it was compiled for with the cluster's GPUs. No job is submitted and no environment is changed. Launches do this on their own the first time.
2. **Pair.** If your project's environment doesn't support a GPU type and another one with the packages your code imports does, slurm-kit asks once whether to pair them, and remembers. Pairs are shared by all your projects.
3. **Launch.** The launcher replaces your script's `conda activate` line with [`pick-env.sh`](../skills/slurm-gpu-envs/assets/pick-env.sh), which activates the first environment in the list that supports the GPU the job got:

   ```bash
   source scripts/pick-env.sh torch25 torch211-cu128
   ```

A GPU type that none of the project's environments supports is left out of the request, with the reason, and comes back once an environment supports it. A type whose support can't be determined stays in. Results are "inferred" from the compiled architectures until a job completes there, and then "verified".

If no environment supports a GPU type, ask "build an environment so I can use the B200s". You see the packages and the exact commands first, and nothing is created until you say yes. The new environment is then audited and paired on its own. Existing environments are never changed.

What is stored: `env_facts.json` next to the config (per cluster), and on the cluster `~/.config/slurm-kit/env-facts.tsv` (what each environment supports) and `env-runs/` (one line per environment and GPU, written by `pick-env.sh`).

To verify on the GPUs themselves, ask "probe my environments on every GPU type": one tiny job per type.

## Safety hook

The plugin installs a `PreToolUse` hook (`hooks/guard-slurm`) that runs before the agent's shell commands. It blocks `scancel` without explicit job ids (`-u`, `--me`, `-n`, `-p`, `-t`, `-A`, `-w`, `-q` or bare) and `rm -rf` of a scratch or home root. It needs no configuration and reads nothing but the command.
