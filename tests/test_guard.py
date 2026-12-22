#!/usr/bin/env python3
"""Checks the safety hook: every dangerous command is blocked and every normal one is allowed.

usage: python3 tests/test_guard.py   (exit 1 on any miss)
"""
import json, subprocess, sys
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "hooks" / "guard-slurm"

BLOCK = [
    "sbatch --parsable train.sbatch", "cd ~/w/p && sbatch run.sbatch", "ssh hpc sbatch run.sbatch",
    "scancel -u $USER", "scancel -u jdoe", "scancel --user=jdoe", "scancel --me", "scancel",
    "scancel -n train", "scancel --name=train", "scancel -p gpu", "scancel --partition=gpu",
    "scancel -t PENDING", "scancel --state=PD", "scancel -A my_alloc", "scancel -w node017", "scancel -q normal",
    "ssh mycluster 'scancel -u $USER'", "ssh mycluster scancel --me", "cd ~/work && scancel -u $USER",
    "squeue -u $USER -h -o %i | xargs scancel", "bash -lc 'scancel -u $USER'",
    "rm -rf /scratch/$USER", "rm -rf /scratch/$USER/", "rm -rf ~", "rm -rf ~/", "rm -rf $HOME", "rm -rf \"$HOME\"",
    "rm -fr /home/jdoe", "rm -r -f /scratch/jdoe", "ssh mycluster 'rm -rf /scratch/$USER'", "rm -rf /scratch/$USER/*",
]
REDIRECT = ["scancel 4100123", "scancel 4100123 4100124", "scancel 4100123_7", "ssh mycluster 'scancel 4100123'"]
BLOCK += REDIRECT  # by default raw scancel goes through slurm_cancel, which guards jobs slurm-kit launched
ALLOW = [
    "squeue -u $USER", "sacct -u $USER -S now-2days", "sbatch --test-only train.sbatch", "scontrol show job 4100123",
    "rm -rf /scratch/$USER/out/vision/tmp", "rm -rf ./build", "rm -rf ~/workdir/vision/__pycache__",
    "rm /scratch/$USER/out/vision/logs/old.out", "grep scancel notes.md", "git commit -m 'avoid scancel -u'",
    "echo done", "ls -la /scratch/$USER",
]


def verdict(cmd, env=None):
    p = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}}),
                       capture_output=True, text=True, env=env)
    return "block" if p.stdout.strip() and json.loads(p.stdout).get("decision") == "deny" else "allow"


miss = [("should block", c) for c in BLOCK if verdict(c) != "block"] + [("should allow", c) for c in ALLOW if verdict(c) != "allow"]
print(f"blocked {len(BLOCK) - sum(m[0] == 'should block' for m in miss)}/{len(BLOCK)} dangerous commands; "
      f"allowed {len(ALLOW) - sum(m[0] == 'should allow' for m in miss)}/{len(ALLOW)} normal ones")
for kind, c in miss:
    print(f"  MISS ({kind}): {c}")

# with raw_scancel: allow, cancelling by id passes, mass cancels are still blocked
import os, tempfile
with tempfile.TemporaryDirectory() as d:
    cfgp = os.path.join(d, "config.json")
    json.dump({"raw_scancel": "allow"}, open(cfgp, "w"))
    env = dict(os.environ, SLURM_KIT_CONFIG=cfgp)
    bad = [c for c in REDIRECT if verdict(c, env) != "allow"] + [c for c in BLOCK[:5] if verdict(c, env) != "block"]
    print(f"raw_scancel allow: {len(REDIRECT) + 5 - len(bad)}/{len(REDIRECT) + 5} as expected" + (f" MISS {bad}" if bad else ""))
sys.exit(1 if miss or bad else 0)
