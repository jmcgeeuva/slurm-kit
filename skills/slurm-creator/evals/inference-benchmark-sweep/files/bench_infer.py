"""Measure generation throughput (tokens/s) of an 8B model in fp16 at one batch size.
Weights are ~16 GB; the KV cache adds about 0.5 GB per sequence at 2k context.
Single process, no DataLoader. Each batch size takes 3-5 minutes including model load."""
import argparse, json, time, torch
from transformers import AutoModelForCausalLM, AutoTokenizer
p = argparse.ArgumentParser()
p.add_argument("--model", default="meta-llama/Llama-3.1-8B")
p.add_argument("--batch-size", type=int, required=True)
p.add_argument("--out", default="results")
a = p.parse_args()
tok = AutoTokenizer.from_pretrained(a.model)
m = AutoModelForCausalLM.from_pretrained(a.model, torch_dtype=torch.float16).cuda()
# ... warm up, time 20 generations of 256 new tokens, write {"batch": b, "tok_s": ..., "gpu": name} to a.out
