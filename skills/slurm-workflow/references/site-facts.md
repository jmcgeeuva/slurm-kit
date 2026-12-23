# Site facts template

Copy into your project's `AGENTS.md` and fill in.

```markdown
## Cluster
- ssh alias: mycluster
- Slurm account: my_alloc
- Partitions: standard (CPU), gpu (a100, h100) - request with --gres=gpu:N
- Environment setup: `source <miniforge>/etc/profile.d/conda.sh`
- Environments per GPU (from `slurm_env_audit`):

  | Env | torch | CUDA | Supports |
  |---|---|---|---|
  | main | 2.5.1 | 12.1 | a100, a6000, a40 |
  | main-cu128 | 2.11 | 12.8 | b200, rtx_pro_6000 (and the above) |

  Batch scripts pick with `source scripts/pick-env.sh main main-cu128`.
- Project repo on cluster: ~/workdir/<project>
- Outputs: /scratch/$USER/out/<project>/ (purged after 90 days)
```
