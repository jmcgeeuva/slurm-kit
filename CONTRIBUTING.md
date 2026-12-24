# Contributing

Issues and pull requests are welcome. Most useful:

- **Log lines the progress parser misses.** Paste a few lines from your training log (remove paths and names) and say which framework wrote them.
- **Errors the doctor should recognise.** The failing job's last log lines and what the fix was.
- **Site differences.** A Slurm version, partition layout or module setup that breaks a tool.

For a bigger change, open an issue first so we can agree on the approach.

## Developing

Everything runs with the Python standard library; there is nothing to install. Try changes against the demo cluster (start Claude Code, then say "use the slurm-kit demo cluster"):

```bash
claude --plugin-dir .
```

Run the tests (they use a fake Slurm and fake conda environments). GitHub runs them on every pull request, on Python 3.9 and newer:

```bash
for t in tests/test_*.py; do python3 "$t" || break; done
```

Check the plugin manifests:

```bash
claude plugin validate . --profile directory
```

Keep the rules the tools are built on: read only the user's own jobs, cancel by explicit id, report cluster-wide data as totals only, never exclude nodes to work around an environment problem, and never handle passwords or one-time codes.
