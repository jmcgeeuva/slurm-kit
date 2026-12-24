# Install 2: the agent runs on your laptop and reaches the cluster over SSH

Use this when your coding agent runs on your own Mac or Linux machine and the cluster is a remote login node. Each tool call runs one short command on the cluster with `ssh -o BatchMode=yes`, so it never prompts for anything. Your code lives in git: you edit and push locally, and `slurm_submit` pulls on the cluster before it runs `sbatch`.

```
 laptop: claude ──▶ slurm-mcp ──ssh (shared connection)──▶ login node: squeue / sbatch / sacct
    │                                                            ▲
    └────────────── git push ──▶ GitHub ◀── git pull ─────────────┘
```

## How slurm-kit reaches your cluster

Nothing in slurm-kit is tied to a cluster name. The `host` setting in its config file holds the alias you choose in `~/.ssh/config`, and every tool call runs one command through it:

```
ssh -o BatchMode=yes -o ConnectTimeout=15 <host> '<slurm command>'
```

```
~/.ssh/config                       ~/.config/slurm-kit/config.json
Host mycluster          ◀────────   {"host": "mycluster", ...}
    HostName login.cluster.example.edu
    User your_cluster_username
```

- **First use:** nothing is set yet, so the agent asks for your alias, checks the connection, then asks for your account, output folder and conda line, with the choices it found (step 4 below).
- **Later:** say "set the Slurm host to othercluster", or edit the file.
- **No alias:** a full `user@hostname` address also works as `host`, since ssh accepts it, but an alias keeps the user name and key in one place.
- **Several clusters:** keep one config file per cluster and choose it with `SLURM_KIT_CONFIG` ([CONFIG.md](CONFIG.md#several-clusters)).

## 1. Make `ssh mycluster` work

Two things are needed: the **VPN**, if your site requires it off campus, and **key-based ssh**. Connect the VPN first, then add a host block to `~/.ssh/config` on the laptop. Pick any alias; `mycluster` is used below.

```
Host mycluster
    HostName login.cluster.example.edu
    User your_cluster_username
    ServerAliveInterval 60
```

- **Key.** If you have no key yet: `ssh-keygen -t ed25519`, then `ssh-copy-id mycluster` (or paste the public key it made, the `.pub` file, into your site's key page). ssh finds the key on its own.
- **Two-factor push (Duo and similar).** If your site sends a push when you connect, approve it on your phone; that is all it takes. The agent never types passwords or one-time codes.
- **Optional: fewer connections.** Adding `ControlMaster auto`, `ControlPath ~/.ssh/cm-%r@%h:%p` and `ControlPersist 8h` to the host block reuses one connection for every tool call, which makes calls faster and means one approval covers a working session.

Now this should print the Slurm version:

```bash
ssh -o BatchMode=yes mycluster 'sinfo --version'
```

If it says `sinfo: command not found`, Slurm comes from a module on your site: add `module load slurm` (your site's name for it) to `~/.bashrc` **on the cluster**, because a non-interactive `ssh` command reads `~/.bashrc`, not your login profile. Put the line near the top, before any "if not interactive, return" check.

## 2. Put your code on the cluster with git

Clone each project you will run under one folder on the cluster, the `workdir` (default `~/workdir`):

```bash
ssh mycluster 'mkdir -p ~/workdir && cd ~/workdir && git clone <your repo URL>'
```

When you ask the agent to submit, it runs `git pull --ff-only` in that clone first, so the job runs the code you pushed. If the pull fails (local edits on the cluster, diverged history) it stops and tells you instead of running old code.

## 3. Install Claude Code and the plugin on the laptop

Install [Claude Code](https://code.claude.com/docs/en/setup), then:

```bash
claude plugin marketplace add jmcgeeuva/slurm-kit
```

```bash
claude plugin install slurm-kit@slurm-kit
```

The laptop needs Python 3.9+ as `python3` (macOS ships one with the Xcode command-line tools).

## 4. Point it at your cluster

Start `claude` and ask anything about your jobs, or "set up slurm-kit": it asks for what it needs. You can also give it all at once:

> set the Slurm host to mycluster, my account is my_alloc, outputs go to /scratch/$USER/out, and check the connection

Or write the config file yourself ([where it goes](CONFIG.md)):

```json
{
  "host": "mycluster",
  "account": "my_alloc",
  "out_root": "/scratch/$USER/out",
  "workdir": "~/workdir"
}
```

`host` is the alias from `~/.ssh/config`. Paths in `out_root` and `workdir` are paths **on the cluster**. `$USER` in `out_root` is expanded there; write `out_root` with `$USER` or `$HOME`, not `~`. All settings are explained in [CONFIG.md](CONFIG.md).

If you use conda, also give the line that makes `conda activate` work in a batch job at your site, for example:

> set env_setup to "module load miniforge"

That is the only environment setup. On your first launch, slurm-kit works out which of your environments supports which GPU, and asks before pairing any ([details](CONFIG.md#per-gpu-environments)).

## 5. First things to ask

- "What's in my queue?"
- "How are my runs doing?"
- "Anything wrong with my jobs?"
- "Push my changes and submit `scripts/train.sbatch` in `workdir/myproject`"

## Troubleshooting

| Symptom | Fix |
|---|---|
| `ssh could not connect` | Run `ssh -o BatchMode=yes mycluster true` yourself. Check the VPN first, then approve any pending two-factor push; if it still fails, fix step 1. |
| `Slurm commands are not on PATH there` | Add your site's `module load slurm` to `~/.bashrc` on the cluster (step 1). |
| Calls are slow (several seconds each) | Each call opens a new connection: add the optional `ControlMaster` lines from step 1. |
| Submit says the pull failed | Log in, `cd` to the clone and run `git status`: commit or stash the cluster-side edits, then ask again. |
