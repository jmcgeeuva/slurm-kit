# Install 1: the agent runs on the cluster

Use this when you run your coding agent in a terminal on a machine that already has the Slurm commands: usually a cluster login node, or a workstation that is a Slurm submit host. slurm-kit then runs `squeue`, `sbatch` and `sacct` directly, with no `ssh`.

```
 your terminal (ssh session) ──▶ login node: claude ──▶ slurm-mcp ──▶ squeue / sbatch / sacct
```

## 1. Check the basics on the cluster

```bash
sinfo --version
```

```bash
python3 --version
```

You need Slurm commands on `PATH` and **Python 3.9 or newer**. Many clusters ship an old system Python (3.6 is common). If yours does, load a newer one and make it stick for new shells, for example:

```bash
module spider python
```

```bash
module load miniforge
```

Use whatever module your site provides, and load it in the shell before you start `claude`: the agent starts the server with that shell's `python3`. If you'd rather not load it each time, add the same line to your shell's startup file yourself.

## 2. Install Claude Code on the cluster

Follow [Claude Code's install guide](https://code.claude.com/docs/en/setup) for Linux, in your home folder (no admin rights needed). Check your site's policy on running tools on login nodes: slurm-kit itself only runs light Slurm queries there and sends real work to `sbatch`, and its `slurm-workflow` skill tells the agent to do the same.

## 3. Install the plugin

```bash
claude plugin marketplace add jmcgeeuva/slurm-kit
```

```bash
claude plugin install slurm-kit@slurm-kit
```

If the cluster cannot reach GitHub, clone the repo somewhere you can, copy it over, and start the agent with `claude --plugin-dir /path/to/slurm-kit` instead.

## 4. Point it at the local Slurm

Start `claude` and ask anything about your jobs, or "set up slurm-kit": it asks for what it needs. You can also give it all at once:

> set the Slurm host to local, my account is my_alloc, outputs go to /scratch/$USER/out, and check the connection

That writes `~/.config/slurm-kit/config.json` with `"host": "local"`. You can also write it yourself:

```json
{
  "host": "local",
  "account": "my_alloc",
  "out_root": "/scratch/$USER/out",
  "workdir": "~/workdir"
}
```

`slurm_check` should answer with your user, the host name and the Slurm version. All settings are explained in [CONFIG.md](CONFIG.md).

If you use conda, also give the line that makes `conda activate` work in a batch job at your site, for example:

> set env_setup to "module load miniforge"

That is the only environment setup. On your first launch, slurm-kit works out which of your environments supports which GPU, and asks before pairing any ([details](CONFIG.md#per-gpu-environments)).

## 5. First things to ask

- "What's in my queue?"
- "How are my runs doing?"
- "Anything wrong with my jobs?"
- "Submit `scripts/train.sbatch` in `~/workdir/myproject`"

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Slurm commands are not on PATH there` | Slurm is loaded by a module on your site: add `module load slurm` (or your site's name) to `~/.bashrc`. With `host: local`, commands run through `bash -lc`, so your login profile is read. |
| The server does not start, or a `SyntaxError` mentions `:=` | `python3` on `PATH` is older than 3.9: see step 1. |
| Tools keep asking the setup questions | The config file was not found, or an answer is missing (say "none" for a setting you don't need): check `SLURM_KIT_CONFIG` and `~/.config/slurm-kit/config.json`, or ask the agent to "show the Slurm config". |
