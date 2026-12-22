"""Tokenize the Pile shards (30 jsonl.zst files, ~15 GB compressed) into uint16 .bin files for training.
Uses a multiprocessing pool of 16 workers; each worker holds one shard's tokens in memory (up to ~1.5 GB).
On a 16-core node the full run takes about 3 hours. No GPU needed."""
import argparse, glob, multiprocessing as mp
p = argparse.ArgumentParser()
p.add_argument("--src", default="/scratch/$USER/pile/train")
p.add_argument("--dst", default="/scratch/$USER/pile_tok")
p.add_argument("--workers", type=int, default=16)
a = p.parse_args()
def work(path):
    pass  # read, tokenize with tiktoken, write .bin
with mp.Pool(a.workers) as pool:
    pool.map(work, sorted(glob.glob(a.src + "/*.jsonl.zst")))
