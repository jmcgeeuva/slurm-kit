#!/usr/bin/env python3
"""Bare multi-GPU all-reduce loop with a stall detector.

    torchrun --nproc_per_node=2 collective_probe.py --steps 20000 [--stall-seconds 60]

Prints a heartbeat every --every steps. If a step takes longer than --stall-seconds,
rank 0 prints "STALL at step N" with the host and GPU names, then exits non-zero.
Use it to tell a node/GPU fault from a software (NCCL/launcher) hang: run it on the
suspect node and a known-good one, with and without one NCCL setting changed.
"""
import argparse
import os
import socket
import sys
import threading
import time

import torch
import torch.distributed as dist


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=20000)
    ap.add_argument("--every", type=int, default=1000)
    ap.add_argument("--stall-seconds", type=float, default=60)
    ap.add_argument("--numel", type=int, default=1 << 20)
    a = ap.parse_args()
    dist.init_process_group("nccl")
    rank, local = dist.get_rank(), int(os.environ.get("LOCAL_RANK", 0))
    torch.cuda.set_device(local)
    x = torch.ones(a.numel, device="cuda")
    last = [time.time(), 0]

    def watchdog():
        while True:
            time.sleep(5)
            if time.time() - last[0] > a.stall_seconds:
                print(f"STALL at step {last[1]} on {socket.gethostname()} rank {rank} "
                      f"({torch.cuda.get_device_name(local)})", flush=True)
                os._exit(3)

    threading.Thread(target=watchdog, daemon=True).start()
    if rank == 0:
        print(f"host {socket.gethostname()} gpus {dist.get_world_size()} torch {torch.__version__} "
              f"cuda {torch.version.cuda} nccl {'.'.join(map(str, torch.cuda.nccl.version()))} "
              f"NCCL_LAUNCH_MODE={os.environ.get('NCCL_LAUNCH_MODE', 'default')}", flush=True)
    t0 = time.time()
    for step in range(1, a.steps + 1):
        dist.all_reduce(x)
        x.div_(dist.get_world_size())
        torch.cuda.synchronize()
        last[0], last[1] = time.time(), step
        if rank == 0 and step % a.every == 0:
            print(f"step {step} ok ({(time.time() - t0) / step * 1000:.2f} ms/step)", flush=True)
    if rank == 0:
        print(f"DONE {a.steps} steps, 0 stalls", flush=True)
    dist.destroy_process_group()


if __name__ == "__main__":
    sys.exit(main())
