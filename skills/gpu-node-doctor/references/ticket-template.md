# Support ticket: <one-line symptom> on <GPU type / node>

**Cluster / partition:** <cluster>, <partition>
**Nodes:** <failing nodes> (also tried: <nodes that behaved the same or differently>)
**GPU / driver:** <GPU model>, driver <version>
**Software:** <torch/JAX version>, CUDA <version>, NCCL <version>
**Job ids:** <ids, with dates>

## What happens
<2-3 sentences: what the job does, what goes wrong, no error message / exact error text.>

## Rates
| Setting | Node(s) | Steps run | Failures | Rate |
|---|---|---|---|---|
| default | | | | |
| <changed setting> | | | | |

## Minimal reproducer
<command or script path, e.g. `torchrun --nproc_per_node=2 collective_probe.py --steps 20000` with NCCL_DEBUG=INFO; the step it stalled at>

## What we ruled out
- <data pipeline alone runs clean (job id)>
- <...>

## Workaround in use
<e.g. NCCL_LAUNCH_MODE=PARALLEL, 0 failures in N steps> / none yet

## Question for support
<what you need: node checked, driver updated, known issue confirmed>

_Unverified points are marked (unverified)._
