#!/usr/bin/env python3
"""A small fake Slurm for the tests, with the same nodes as slurm-kit's demo mode.
Invoked through links named sbatch, squeue, sinfo, sacct, scontrol, sstat, scancel,
sshare. State and an sbatch log live in state/ next to those links."""
import json, os, re, shlex, sys
from datetime import datetime, timedelta

D = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "state")
os.makedirs(D, exist_ok=True)
STATE = os.path.join(D, "state.json")
NOW = datetime(2026, 12, 21, 10, 0, 0)

# name, partition, gpu type, gpus total, gpus used, cpus alloc, cpus total, mem MB, mem alloc, features, state
NODES = [
    ("gpu-node017", "gpu", "a100", 8, 8, 64, 64, 1000000, 900000, "a100,a100_80gb", "alloc"),
    ("gpu-node018", "gpu", "a100", 8, 5, 40, 64, 1000000, 600000, "a100,a100_80gb", "mix"),
    ("gpu-node020", "gpu", "a100", 8, 2, 16, 64, 500000, 100000, "a100,a100_40gb", "mix"),
    ("gpu-node030", "gpu", "a6000", 8, 2, 12, 48, 256000, 60000, "a6000", "mix"),
    ("gpu-node031", "gpu", "a6000", 8, 0, 0, 48, 256000, 0, "a6000", "idle"),
    ("gpu-node035", "gpu", "v100", 4, 0, 0, 36, 384000, 0, "v100", "idle"),
    ("gpu-node040", "gpu", "b200", 8, 8, 120, 120, 2000000, 1900000, "b200", "alloc"),
    ("gpu-node050", "interactive", "rtx_3090", 4, 1, 8, 32, 128000, 20000, "rtx_3090", "mix"),
    ("gpu-node060", "lab-private", "h100", 8, 0, 0, 96, 1000000, 0, "h100", "idle"),
    ("cpu-node001", "standard", None, 0, 0, 20, 40, 384000, 100000, "", "mix"),
]
if os.environ.get("FAKE_BUSY"):  # every A6000 taken, lots of A6000/B200 demand
    NODES = [(n[0], n[1], n[2], n[3], n[3], n[6], n[6], n[7], n[7], n[9], "alloc") if n[2] == "a6000" else n for n in NODES]

PARTS = {
    "gpu": dict(MaxTime="3-00:00:00", AllowAccounts="ALL", DefMemPerCPU=4000,
                TRESBillingWeights="CPU=3.5,Mem=0.25G,GRES/gpu=180,GRES/gpu:a100=480,GRES/gpu:b200=1270,GRES/gpu:v100=21"),
    "interactive": dict(MaxTime="12:00:00", AllowAccounts="ALL", DefMemPerCPU=4000, TRESBillingWeights=""),
    "lab-private": dict(MaxTime="7-00:00:00", AllowAccounts="otherlab", DefMemPerCPU=4000, TRESBillingWeights=""),
    "standard": dict(MaxTime="7-00:00:00", AllowAccounts="ALL", DefMemPerCPU=9000, TRESBillingWeights="CPU=1"),
}
GPU_MEM = {"a100": "80GB (node020: 40GB)", "a6000": "48GB", "v100": "32GB", "b200": "180GB", "rtx_3090": "24GB", "h100": "80GB"}
QUEUE = ([dict(id=40500 + i, name=f"other-{i}", state="PENDING", time="0:00", limit="1-00:00:00", part="gpu", reason="(Resources)",
               gres=f"gpu:{t}:2", cpus=8, mem="64G", user="other") for i, t in enumerate(["a6000"] * 6 + ["b200"] * 4)] if os.environ.get("FAKE_BUSY") else []) + [
    dict(id=41001, name="vit-pretrain", state="RUNNING", time="5:12:44", limit="1-00:00:00", part="gpu", reason="gpu-node017", gres="gpu:a100:4", cpus=16, mem="128G"),
    dict(id=41002, name="vit-finetune", state="PENDING", time="0:00", limit="1-00:00:00", part="gpu", reason="(Priority)", gres="gpu:a100:4", cpus=16, mem="128G"),
    dict(id=41003, name="ablation-noaug", state="PENDING", time="0:00", limit="1-00:00:00", part="gpu", reason="(Dependency)", gres="gpu:a100:2", cpus=8, mem="64G"),
    dict(id=41010, name="llm-eval", state="RUNNING", time="47:03", limit="12:00:00", part="gpu", reason="gpu-node042", gres="gpu:b200:1", cpus=8, mem="64G"),
]
HIST = [  # id, name, state, exit, elapsed, limit, partition, alloc tres, maxrss, reqmem, start
    (40990, "vit-pretrain-s0", "TIMEOUT", "0:0", "3-00:00:12", "3-00:00:00", "gpu", "cpu=16,gres/gpu:a100=4,mem=128G", "101000000K", "128G", "2026-12-17T08:00:00"),
    (40991, "clip-b200", "FAILED", "1:0", "00:00:41", "1-00:00:00", "gpu", "cpu=8,gres/gpu:b200=1,mem=64G", "2100000K", "64G", "2026-12-20T09:00:00"),
    (40992, "bigbatch", "FAILED", "1:0", "00:12:03", "1-00:00:00", "gpu", "cpu=8,gres/gpu:a6000=1,mem=64G", "30000000K", "64G", "2026-12-20T10:00:00"),
    (42000, "eval-suite", "COMPLETED", "0:0", "00:11:31", "03:00:00", "gpu", "cpu=4,gres/gpu:a6000=1,mem=32G", "9700000K", "32G", "2026-12-14T09:03:00"),
    (42001, "eval-suite", "COMPLETED", "0:0", "00:12:10", "03:00:00", "gpu", "cpu=4,gres/gpu:a6000=1,mem=32G", "10600000K", "32G", "2026-12-15T09:01:00"),
    (42003, "vit-finetune", "COMPLETED", "0:0", "20:10:00", "1-00:00:00", "gpu", "cpu=16,gres/gpu:a100=4,mem=128G", "70000000K", "128G", "2026-12-14T10:52:00"),
    (41301, "pretrain", "OUT_OF_MEMORY", "0:125", "00:40:00", "1-00:00:00", "gpu", "cpu=16,gres/gpu:a100=4,mem=96G", "100663296K", "96G", "2026-12-20T12:00:00"),
    (41000, "vit-warmup", "COMPLETED", "0:0", "02:11:09", "04:00:00", "gpu", "cpu=8,gres/gpu:a100=1,mem=64G", "20000000K", "64G", "2026-12-20T22:01:10"),
]


def load():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {"next": 42100, "jobs": []}


def save(s):
    json.dump(s, open(STATE, "w"), indent=1)


def to_sec(t):
    d, _, r = t.partition("-") if "-" in t else ("0", "", t)
    p = [int(x) for x in r.split(":")]
    while len(p) < 3:
        p.insert(0, 0)
    return int(d) * 86400 + p[0] * 3600 + p[1] * 60 + p[2]


def fmt(fmtstr, row):
    def rep(m):
        width, code = m.group(1), m.group(2)
        v = str(row.get(code, ""))
        return v.ljust(int(width.strip("."))) if width and width.strip(".").isdigit() else v
    return re.sub(r"%(\.?\d*)([A-Za-z])", rep, fmtstr)


def opt(argv, *names):
    for i, a in enumerate(argv):
        for n in names:
            if a == n and i + 1 < len(argv):
                return argv[i + 1]
            if n.startswith("--") and a.startswith(n + "="):
                return a.split("=", 1)[1]
            if not n.startswith("--") and a.startswith(n) and len(a) > len(n):
                return a[len(n):]
    return None


def sinfo(argv):
    O = opt(argv, "-O", "--Format")
    if O:
        out = []
        for n in NODES:
            name, p, g, gt, gu, ca, ct, mem, ma, feat, st = n
            v = {"nodehost": name, "nodelist": name, "partition": p, "gres": f"gpu:{g}:{gt}(S:0-1)" if g else "(null)",
                 "gresused": f"gpu:{g}:{gu}(IDX:{'0-%d' % (gu - 1) if gu else 'N/A'})" if g else "gpu:0",
                 "statecompact": st, "cpusstate": f"{ca}/{ct - ca}/0/{ct}", "memory": mem, "allocmem": ma,
                 "features": feat or "(null)", "cpus": ct, "freemem": mem - ma}
            out.append("".join(str(v.get(fld.split(":")[0].lower(), "")) + (fld.split(":", 1)[1].lstrip("0123456789") if ":" in fld else " ")
                               for fld in O.split(",")))
        return "\n".join(out)
    f = opt(argv, "-o", "--format")
    parts = opt(argv, "-p", "--partition")
    hdr = "-h" not in argv and "--noheader" not in argv
    nodes = [n for n in NODES if not parts or n[1] in parts.split(",")]
    rows = []
    for n in nodes:
        name, p, g, gt, gu, ca, ct, mem, ma, feat, st = n
        rows.append({"N": name, "n": name, "P": p + ("*" if p == "gpu" else ""), "R": p, "a": "up",
                     "l": PARTS[p]["MaxTime"], "D": 1, "t": st, "T": {"alloc": "allocated", "mix": "mixed", "idle": "idle"}[st],
                     "G": f"gpu:{g}:{gt}(S:0-1)" if g else "(null)", "c": ct, "m": mem,
                     "C": f"{ca}/{ct - ca}/0/{ct}", "e": mem - ma, "f": feat or "(null)", "b": feat or "(null)",
                     "O": "0.00", "z": "2:16:1"})
    if not f:
        if "-N" in argv or "--Node" in argv:
            f = "%N %.6D %P %t"
        else:  # default: one line per partition/state
            out = ["PARTITION AVAIL  TIMELIMIT  NODES  STATE NODELIST"] if hdr else []
            seen = {}
            for r in rows:
                seen.setdefault((r["P"], r["t"]), []).append(r["N"])
            for (p, st), ns in seen.items():
                out.append(f"{p:<9} up   {PARTS[p.strip('*')]['MaxTime']:>10} {len(ns):>6} {st:>6} {','.join(ns)}")
            return "\n".join(out)
    out = [fmt(f, {k: k.upper() for k in "NnPRalDtTGcmCefbOz"}).replace("N", "NODELIST", 1)] if hdr else []
    lines = []
    for r in rows:
        line = fmt(f, r)
        if line not in lines or "-N" in argv:
            lines.append(line)
    return "\n".join(out + lines)


def squeue(argv):
    s = load()
    jobs = QUEUE + s["jobs"]
    if "-j" in argv or any(a.startswith("--jobs") for a in argv):
        ids = (opt(argv, "-j", "--jobs") or "").split(",")
        jobs = [j for j in jobs if str(j["id"]) in ids]
    if "-a" not in argv and "--all" not in argv:  # like a site whose GPU partitions are hidden
        jobs = [j for j in jobs if j["part"] != "gpu"]
    if opt(argv, "-u", "--user"):
        jobs = [j for j in jobs if j.get("user") != "other"]
    nm = opt(argv, "-n", "--name")
    if nm:
        jobs = [j for j in jobs if j["name"] in nm.split(",")]
    st = opt(argv, "-t", "--states")
    if st:
        want = {"PD": "PENDING", "R": "RUNNING", "CF": "CONFIGURING", "S": "SUSPENDED"}
        jobs = [j for j in jobs if j["state"] in {want.get(x, x) for x in st.split(",")}]
    f = opt(argv, "-o", "--format") or "%.18i %.9P %.30j %.8u %.2t %.10M %.6D %R"
    hdr = "-h" not in argv and "--noheader" not in argv
    def row(j):
        return {"i": j["id"], "A": j["id"], "j": j["name"], "u": j.get("user", "demo"), "t": "R" if j["state"] == "RUNNING" else "PD",
                "T": j["state"], "M": j["time"], "l": j["limit"], "D": 1, "R": j["reason"], "P": j["part"],
                "b": "gres/" + j["gres"] if j["gres"] else "N/A", "C": j["cpus"], "m": j["mem"], "V": "2026-12-21T08:00:00",
                "S": j.get("start", "N/A"), "r": j["reason"].strip("()") if j["state"] == "PENDING" else "None",
                "Z": j.get("workdir", "/home/demo/workdir/vision"), "k": j.get("comment", "(null)"), "y": 0, "F": j["id"], "E": "afterok:40990(failed)" if j["id"] == 41003 else "(null)"}
    out = [fmt(f, {k: {"i": "JOBID", "j": "NAME", "T": "STATE", "P": "PARTITION", "R": "NODELIST(REASON)"}.get(k, k.upper()) for k in "iAjutTMlDRPbCmVSrZyFEk"})] if hdr else []
    return "\n".join(out + [fmt(f, row(j)) for j in jobs])


def sbatch(argv):
    s = load()
    args = argv[1:]
    script, sargs, opts = None, [], {}
    i = 0
    while i < len(args):
        a = args[i]
        if script is None and a.startswith("-"):
            if "=" in a:
                k, v = a.split("=", 1); opts[k] = v
            elif a in ("--parsable", "--test-only", "-H", "--hold"):
                opts[a] = True
            elif i + 1 < len(args):
                opts[a] = args[i + 1]; i += 1
        elif script is None:
            script = a
        else:
            sargs.append(a)
        i += 1
    directives = {}
    wrap = opts.get("--wrap")
    if script:
        if not os.path.exists(script):
            sys.stderr.write(f"sbatch: error: Unable to open file {script}\n"); sys.exit(1)
        for line in open(script, errors="replace"):
            m = re.match(r"#SBATCH\s+(\S+?)(?:[= ](.*))?$", line.strip())
            if m:
                directives[m.group(1)] = (m.group(2) or "").strip()
            elif line.strip() and not line.startswith("#"):
                break
    elif not wrap:
        sys.stderr.write("sbatch: error: Batch job submission failed: No script given\n"); sys.exit(1)
    alias = {"-p": "--partition", "-t": "--time", "-J": "--job-name", "-c": "--cpus-per-task", "-G": "--gpus", "-C": "--constraint", "-A": "--account", "-a": "--array", "-o": "--output", "-d": "--dependency"}
    spec = {alias.get(k, k): v for k, v in directives.items()}
    spec.update({alias.get(k, k): v for k, v in opts.items()})
    part = str(spec.get("--partition", "gpu")).split(",")
    for p in part:
        if p not in PARTS:
            sys.stderr.write(f"sbatch: error: invalid partition specified: {p}\nsbatch: error: Batch job submission failed: Invalid partition name specified\n"); sys.exit(1)
        if PARTS[p]["AllowAccounts"] != "ALL":
            sys.stderr.write("sbatch: error: Batch job submission failed: Invalid account or account/partition combination specified\n"); sys.exit(1)
    t = spec.get("--time")
    if t and all(to_sec(str(t)) > to_sec(PARTS[p]["MaxTime"]) for p in part):
        sys.stderr.write("sbatch: error: Batch job submission failed: Requested time limit is invalid (missing or exceeds some limit)\n"); sys.exit(1)
    gres = spec.get("--gres") or (f"gpu:{spec['--gpus']}" if spec.get("--gpus") else "")
    m = re.match(r"gpu:(?:([A-Za-z0-9_.]+):)?(\d+)", gres or "")
    if gres and not m:
        sys.stderr.write("sbatch: error: Invalid generic resource (gres) specification\n"); sys.exit(1)
    if m and m.group(1) and m.group(1) not in {n[2] for n in NODES if n[1] in part}:
        sys.stderr.write("sbatch: error: Batch job submission failed: Requested node configuration is not available\n"); sys.exit(1)
    if "gpu" in part and not gres:
        sys.stderr.write("sbatch: error: Batch job submission failed: GPU partition requires a GPU (use --gres=gpu:N)\n"); sys.exit(1)
    jid = s["next"]; s["next"] += 1
    if spec.get("--test-only"):
        idle = [n for n in NODES if n[1] in part and (not m or not m.group(1) or n[2] == m.group(1)) and n[3] - n[4] >= int(m.group(2) if m else 0)]
        when = NOW + (timedelta(minutes=3) if idle else timedelta(hours=6))
        return f"sbatch: Job {jid} to start at {when.isoformat()} using {spec.get('--cpus-per-task', 1)} processors on nodes {idle[0][0] if idle else 'gpu-node017'} in partition {part[0]}"
    name = spec.get("--job-name") or (os.path.basename(script) if script else "wrap")
    s["jobs"].append(dict(id=jid, name=name, state="PENDING", time="0:00", limit=spec.get("--time", "1:00:00"), part=part[0],
                          reason="(Priority)", gres=gres, cpus=spec.get("--cpus-per-task", 1), mem=spec.get("--mem", "4000M"), comment=spec.get("--comment", "(null)"),
                          workdir=os.getcwd()))
    save(s)
    with open(os.path.join(D, "sbatch.log"), "a") as f:
        f.write(json.dumps({"id": jid, "script": script, "script_args": sargs, "spec": {k: v for k, v in spec.items() if v is not True}, "cwd": os.getcwd()}) + "\n")
    return f"{jid}" if spec.get("--parsable") else f"Submitted batch job {jid}"


def sacct(argv):
    f = (opt(argv, "-o", "--format") or "JobID,JobName,Partition,Account,AllocCPUS,State,ExitCode").split(",")
    f = [x.split("%")[0] for x in f]
    ids = opt(argv, "-j", "--jobs")
    parsable = "-P" in argv or "--parsable2" in argv or "-p" in argv
    hdr = "-n" not in argv and "--noheader" not in argv
    rows = []
    for (jid, name, st, ex, el, lim, part, tres, rss, req, start) in HIST:
        if ids and str(jid) not in ids.split(","):
            continue
        if opt(argv, "--name") and name not in opt(argv, "--name").split(","):
            continue
        ngpu = (re.search(r"gres/gpu:\w+=(\d+)", tres) or [0, 0])[1]
        base = {"JobID": str(jid), "JobIDRaw": str(jid), "JobName": name, "Partition": part, "Account": "demo_alloc", "AllocCPUS": re.search(r"cpu=(\d+)", tres).group(1),
                "State": st, "ExitCode": ex, "Elapsed": el, "ElapsedRaw": str(to_sec(el)), "Timelimit": lim, "AllocTRES": f"billing=500,{tres},gres/gpu={ngpu},node=1",
                "ReqMem": req, "MaxRSS": "", "Start": start, "End": "", "NodeList": "gpu-node030", "StdOut": f"{os.environ.get('FAKE_LOGS', '/scratch/demo/out/logs')}/{name}_{jid}.out",
                "WorkDir": "/home/demo/workdir", "TotalCPU": el, "ReqTRES": tres, "Submit": start, "Eligible": start,
                "Start": (datetime.fromisoformat(start) + timedelta(minutes={"a100": 47, "a6000": 3, "b200": 220}.get((re.search(r"gpu:(\w+)=", tres) or [0, ""])[1], 0))).isoformat()}
        rows.append(base)
        if "-X" not in argv and "--allocations" not in argv:
            rows.append(dict(base, JobID=f"{jid}.batch", JobName="batch", MaxRSS=rss, AllocTRES=tres))
    out = []
    if hdr:
        out.append(("|" if parsable else " ").join(f))
    for r in rows:
        out.append(("|" if parsable else "  ").join(str(r.get(k, "")) for k in f))
    return "\n".join(out)


def scontrol(argv):
    a = argv[1:]
    if "res" in a or "reservation" in a:
        return "No reservations in the system"
    if "partition" in a and "-o" in a:
        return "\n".join(f"PartitionName={p} AllowGroups=ALL AllowAccounts={P['AllowAccounts']} DenyAccounts=(null) MaxTime={P['MaxTime']} State=UP "
                         f"Nodes={','.join(n[0] for n in NODES if n[1] == p)} DefMemPerCPU={P['DefMemPerCPU']}"
                         + (f" TRESBillingWeights={P['TRESBillingWeights']}" if P['TRESBillingWeights'] else "") for p, P in PARTS.items())
    if a[:2] == ["show", "partition"] or "partition" in a:
        names = [x for x in a if x in PARTS] or list(PARTS)
        out = []
        for p in names:
            P = PARTS[p]
            nodes = ",".join(n[0] for n in NODES if n[1] == p)
            out.append(f"PartitionName={p}\n   AllowGroups=ALL AllowAccounts={P['AllowAccounts']} Default={'YES' if p == 'gpu' else 'NO'}\n   MaxTime={P['MaxTime']} State=UP Nodes={nodes}\n   DefMemPerCPU={P['DefMemPerCPU']}\n   TRESBillingWeights={P['TRESBillingWeights']}\n")
        return "\n".join(out)
    if "node" in a:
        names = [x for x in a if x.startswith(("gpu-node", "cpu-node"))]
        return "\n".join(f"NodeName={n[0]} State={n[10].upper()} CPUAlloc={n[5]} CPUTot={n[6]} RealMemory={n[7]} AllocMem={n[8]} Gres=gpu:{n[2]}:{n[3]} GresUsed=gpu:{n[2]}:{n[4]} AvailableFeatures={n[9]} Partitions={n[1]}\n"
                         for n in NODES if not names or n[0] in names)
    if "job" in a:
        jid = a[-1]
        for j in QUEUE + load()["jobs"]:
            if str(j["id"]) == jid:
                return f"JobId={jid} JobName={j['name']} JobState={j['state']} Reason={j['reason'].strip('()')} Partition={j['part']} TimeLimit={j['limit']} TresPerNode=gres/{j['gres']} MinMemoryNode={j['mem']} NumCPUs={j['cpus']}"
        for h in HIST:
            if str(h[0]) == jid:
                return f"JobId={jid} JobName={h[1]} JobState={h[2]} ExitCode={h[3]} StdOut={os.environ.get('FAKE_LOGS', '/scratch/demo/out/logs')}/{h[1]}_{jid}.out"
        sys.stderr.write("slurm_load_jobs error: Invalid job id specified\n"); sys.exit(1)
    return ""


def main():
    prog = os.path.basename(sys.argv[0])
    argv = [prog] + sys.argv[1:]
    with open(os.path.join(D, "calls.log"), "a") as f:
        f.write(" ".join(shlex.quote(x) for x in argv) + "\n")
    if prog == "sbatch":
        print(sbatch(argv))
    elif prog == "squeue":
        print(squeue(argv))
    elif prog == "sinfo":
        print(sinfo(argv) if "--version" not in argv else "slurm 25.05.6")
    elif prog == "sacct":
        print(sacct(argv))
    elif prog == "scontrol":
        print(scontrol(argv))
    elif prog == "sstat":
        ids = (opt(argv, "-j", "--jobs") or "").split(",")
        rows = {"41001": "41001.batch|cpu=3-02:11:00,gres/gpuutil=371,mem=90G|cpu=3-02:11:00,gres/gpuutil=396,mem=101G",
                "41010": "41010.batch|cpu=00:40:00,gres/gpuutil=0,mem=20G|cpu=00:40:00,gres/gpuutil=0,mem=21G"}
        print("\n".join(rows[i] for i in ids if i in rows))
    elif prog == "sshare":
        print("demo_alloc|0.42" if "-o" in argv else "Account|User|RawShares|NormShares|RawUsage|EffectvUsage|FairShare\ndemo_alloc|demo|1|0.1|100|0.1|0.42")
    elif prog == "sacctmgr":
        print("demo_alloc\ncs_class")
    elif prog == "scancel":
        print("")


main()
