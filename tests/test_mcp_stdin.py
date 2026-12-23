#!/usr/bin/env python3
"""A cluster command that reads stdin must not swallow the next JSON-RPC request.

Starts the server with host "local" and a fake `sinfo` that reads stdin while running, sends a second
tool call during it, and checks that every request gets a reply.
"""
import json, os, stat, subprocess, sys, tempfile, threading, time
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent / "mcp" / "slurm-mcp"
d = Path(tempfile.mkdtemp())
(d / "bin").mkdir()
fake = d / "bin" / "sinfo"
fake.write_text("#!/usr/bin/env python3\nimport select, sys\nselect.select([sys.stdin], [], [], 3)\n"
                "sys.stdin.buffer.read1(100000) if select.select([sys.stdin], [], [], 0)[0] else None\nprint('slurm 25.05.6')\n")
fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
(d / "c.json").write_text(json.dumps({"host": "local", "workdir": str(d), "out_root": str(d)}))
# the server (a child process) uses this config and finds the fake sinfo first
os.environ["SLURM_KIT_CONFIG"] = str(d / "c.json")
os.environ["PATH"] = f"{d / 'bin'}{os.pathsep}" + os.environ["PATH"]
p = subprocess.Popen([sys.executable, str(SERVER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
send = lambda i, meth, params: (p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": meth, "params": params}) + "\n"), p.stdin.flush())
got = []
threading.Thread(target=lambda: [got.append(json.loads(l)["id"]) for l in p.stdout], daemon=True).start()
send(0, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}})
send(1, "tools/call", {"name": "slurm_check", "arguments": {}})
time.sleep(1)
send(2, "tools/call", {"name": "slurm_config", "arguments": {}})
time.sleep(6)
p.kill()
print("replies:", got)
sys.exit(0 if got == [0, 1, 2] else 1)
