---
name: slurm-launch
description: Launch or relaunch training, a sweep or an eval on a Slurm cluster without the user choosing a GPU. A background agent writes the batch script if needed, smoke-tests it, sizes the run and submits it to every GPU type large enough, and you get a short summary. Use whenever the user says "launch", "run", "start", "kick off", "submit" or "relaunch" a job on the cluster, or asks to fix and rerun a job that failed, with or without a batch script, even if they name no GPU, memory, CPUs or time.
license: MIT
compatibility: Needs the slurm MCP server and the slurm-launcher agent from this plugin. Works on any Slurm cluster.
---

# Launch a job

Launching fills the context with plan tables, log tails and retries that the rest of the project doesn't need, so a background agent does it and you get a summary of at most 13 lines.

1. Read `launcher_model` with `slurm_config` (no arguments); default `haiku`. If the reply contains `SETUP NEEDED`, ask the user those questions before anything else (a question card if the client has one; offer the choices it found). Save the answers before you start the launcher: it can't ask. Launch through it even if the project or the user's notes have another submit command, which would skip the environment and sizing checks, unless the user asks for that command.
2. Spawn the `slurm-kit:slurm-launcher` agent, with `model` set to that value (leave `model` out when it is `inherit`). Brief it with: the user's exact words; the project folder (absolute path) and `remote_dir` on the cluster; the script or command to run if you know it; anything the user fixed (GPU count, budget as `max_su_per_hour`, deadline, array, environment variables); for a relaunch, the failed job id; whether the code changed since the last run; and whether the user can be asked (they said "don't ask", or nobody is there to answer). Don't read the cluster or write the batch script yourself first: the launcher does that. Run it in the background (`run_in_background: true`) only if you have other work to do in this turn; otherwise wait for it, so the launch is done when you answer. Its details stay out of your context either way.
3. When it returns:
   - `LAUNCHED`: pass its summary to the user as is. Don't resize, cancel or resubmit its jobs yourself: its numbers come from measurements you haven't seen, and a second guess from a script comment or a hunch undoes them (in a real run this cost a failed sweep). If something in the summary looks wrong, tell the user and resume the launcher with the concern; it will check the measurements and relaunch if needed.
   - `NEEDS_DECISION`: ask the user its question (a question card if the client has one), then resume the same agent with their answer. For a GPU type that keeps failing, save the answer first: `slurm_config gpu_choices: {"<job name>": {"<type>": "block"}}` (or `"allow"`), so the user isn't asked again. For a question about environments, save it with the `slurm_config` arguments in the question. These answers are the user's: if they said "don't ask", never pick one for them. Resume the launcher with "the user can't be asked"; it launches with what is already approved and puts the open question in its summary.
   - `CODE_ERROR`: you fix the training code (the launcher never edits it), commit and push, then resume the agent.
   - `FAILED`: report it, and offer `slurm-doctor`.
4. Details live in `.slurm-kit/launches.md` in the project; read that file instead of asking the launcher again.

If the launcher makes mistakes, switch its model: `slurm_config launcher_model: sonnet` (or `opus`, `haiku`, `inherit`). Without subagent support, read `${CLAUDE_PLUGIN_ROOT}/agents/slurm-launcher.md` and follow its launch steps yourself.
