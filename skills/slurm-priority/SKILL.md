---
name: slurm-priority
description: Reorder your own pending Slurm jobs by project using nice values (raise to 0, lower to 500000). Use whenever the user wants to raise, lower, bump, swap, push ahead or reset the priority of their cluster jobs or projects, mentions nice values, says one project should go first, or asks what priority their queued jobs have.
license: MIT
---

# Slurm job priority

Call `slurm_priority` once, then show its table. The request is the approval: don't ask for confirmation. Only pending jobs change; running jobs and other users' jobs are never affected.

| The user says | Arguments |
|---|---|
| "vision first", "push vision above everything" | `raise: ["vision"], lower_rest: true` |
| "raise vision", "put vision back to normal" | `raise: ["vision"]` |
| "lower ablations" | `lower: ["ablations"]` |
| "vision up, ablations down" | `raise: ["vision"], lower: ["ablations"]` |
| "what are my priorities?" | none |

A name matches part of a project folder or job name, or a whole job id. "This project" means the project of the current working directory.

## Reply

One short line saying what moved, then the table. Explain how nice works only if asked.

If nothing matched, nothing was changed and the table lists the projects: rerun with the one the user clearly meant, or ask which.
