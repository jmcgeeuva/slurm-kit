#!/usr/bin/env python3
"""Environment choice: the compatibility rule, the audit, pairing, the plan, and pick-env.sh.

Runs against the fake Slurm in tests/fakeslurm and fake conda environments; needs bash and nothing else.
"""
import json, os, re, shutil, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
PICK = ROOT / "skills" / "slurm-gpu-envs" / "assets" / "pick-env.sh"
_lib = tempfile.TemporaryDirectory()  # the server has no .py ending, so import a copy that does
shutil.copy(ROOT / "mcp" / "slurm-mcp", Path(_lib.name) / "slurm_mcp.py")
sys.path.insert(0, _lib.name)
import slurm_mcp as mcp  # noqa: E402

OLD = "sm_50 sm_60 sm_70 sm_75 sm_80 sm_86 sm_90"
NEW = "sm_75 sm_80 sm_86 sm_90 sm_100 sm_120"
CONDA = r'''#!/bin/bash
if [ "$1" = create ]; then
  [ -f "$FAKE_CONDA/create_fails" ] && { echo "CondaHTTPError"; exit 1; }
  cp -R "$FAKE_CONDA/template" "$FAKE_CONDA/envs/${4##*/}"; echo "$*" >> "$FAKE_CONDA/calls"
  sed -i.bak "s#\"envs\": \[#&\"$FAKE_CONDA/envs/${4##*/}\", #" "$FAKE_CONDA/info.json"
elif [ "$1" = info ]; then cat "$FAKE_CONDA/info.json"
elif [ "$1" = shell.bash ]; then echo 'conda() { local x=$UNSET_BY_CONDA; [ "$1" = activate ] || { command conda "$@"; return; }; [ -d "$FAKE_CONDA/envs/$2" ] || return 1; export CONDA_DEFAULT_ENV=$2 PATH="$FAKE_CONDA/envs/$2/bin:$PATH"; }'
fi
'''
# a fake environment's Python: answers the audit from audit.json, and pick-env.sh's live check from its architectures
PYTHON = '''#!/bin/bash
D="$(cd "$(dirname "$0")/.." && pwd)"
[ "$1 $2" = "-m pip" ] && { echo "$*" >> "$FAKE_CONDA/calls"; [ -f "$FAKE_CONDA/pip_fails" ] && { echo "ERROR: no matching distribution"; exit 1; }; exit 0; }
case "$2" in
  *RKAUDIT*) [ -f "$D/audit.json" ] && echo "RKAUDIT $(cat "$D/audit.json")" ;;
  *) cat "$D/arches" ;;
esac
'''


def script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = d = Path(tmp.name).resolve()
        for n in ("sbatch", "squeue", "sinfo", "sacct", "scontrol", "sstat", "scancel", "sshare", "sacctmgr"):
            script(d / "bin" / n, f'#!/bin/bash\nexec -a {n} "{sys.executable}" "{d}/bin/fake/{n}" "$@"\n')
            (d / "bin" / "fake").mkdir(exist_ok=True)
            (d / "bin" / "fake" / n).symlink_to(ROOT / "tests" / "fakeslurm" / "fakeslurm.py")
        script(d / "bin" / "conda", CONDA)
        (d / "home").mkdir()
        self.env("main", OLD, {"numpy": "1.26", "timm": "1.0", "torch": "2.5"})
        self.env("main-new", NEW, {"numpy": "2.1", "timm": "1.0", "torch": "2.11"})
        self.proj = d / "vision"
        script(self.proj / "train.sbatch", "#!/bin/bash\nsource activate main\npython train.py\n")
        patch = mock.patch.dict(os.environ, HOME=str(d / "home"), USER="demo", FAKE_CONDA=str(d / "conda"),
                                SLURM_KIT_CONFIG=str(d / "cfg" / "config.json"), PATH=f"{d / 'bin'}:{os.environ['PATH']}")
        patch.start()
        self.addCleanup(patch.stop)
        for k in ("SLURM_JOB_ID", "SLURM_KIT_ENV_FACTS", "CONDA_PREFIX"):
            os.environ.pop(k, None)
        self.call("config", host="local", out_root=str(d / "out"), env_setup=f"export PATH={d / 'bin'}:$PATH",
                  launch_partitions=["gpu"])

    def env(self, name, arches, pkgs, python="3.11.9", **extra):
        p = self.d / "conda" / "envs" / name
        script(p / "bin" / "python", PYTHON)
        (p / "lib" / "python3.11" / "site-packages").mkdir(parents=True, exist_ok=True)
        (p / "conda-meta").mkdir(exist_ok=True)
        with open(p / "conda-meta" / "history", "a") as f:
            f.write("changed\n")
        (p / "arches").write_text(arches + "\n")
        (p / "audit.json").write_text(json.dumps({"python": python, "torch": pkgs.get("torch"), "cuda": "12.x", "time": 1000,
                                                  "ext": [], "pkgs": pkgs, "arches": arches.split(), **extra}))
        envs = sorted(str(x) for x in (self.d / "conda" / "envs").iterdir())
        (self.d / "conda" / "info.json").write_text(json.dumps({"root_prefix": str(self.d / "conda"), "envs": envs}))

    def call(self, tool, **args):
        return mcp.TOOLS["slurm_" + tool][0](args, mcp.load_config())

    def plan(self, **args):
        return self.call("plan", **{"gpus": 1, "gpu_mem": 40, "script": "train.sbatch", "remote_dir": str(self.proj), **args})

    def pair(self):
        self.call("config", env_groups={"main": ["main", "main-new"]}, project_envs={"vision": "main"})

    def tsv(self):
        return (self.d / "home" / ".config" / "slurm-kit" / "env-facts.tsv").read_text()


class Rule(unittest.TestCase):
    def state(self, arches, cap, ev=None):
        return mcp.env_support("e", cap, {"envs": {"e": {"torch": "2", "arches": arches.split()}}, "caps": {},
                                          "evidence": {"e": ev or {}}})[0]

    CASES = [(OLD, "12.0", "no"), (OLD, "10.0", "no"), (OLD, "9.0", "inferred"), (NEW, "12.0", "inferred"), (NEW, "10.0", "inferred"),
             ("sm_80", "8.6", "inferred"), ("sm_86", "8.0", "no"), ("sm_100", "12.0", "no"), (NEW, "7.0", "no"),
             ("sm_90 compute_90", "12.0", "unknown"), ("sm_37 compute_37", "8.0", "unknown"), ("sm_90a", "9.0", "inferred"),
             ("sm_80a", "8.6", "no"), ("", "8.0", "unknown"), ("gfx90a", "8.0", "unknown")]

    def test_rule(self):
        for arches, cap, want in self.CASES:
            self.assertEqual(self.state(arches, cap), want, (arches, cap))
        self.assertEqual(self.state(OLD, None), "unknown")
        self.assertEqual(self.state(OLD, "12.0", {"12.0": {"ok": True, "job": "1"}}), "verified")
        self.assertEqual(self.state(NEW, "12.0", {"12.0": {"ok": False, "job": "1"}}), "no")

    def test_pick_env_uses_the_same_rule(self):
        lib = PICK.read_text().split("_rk_live()")[0]
        for arches, cap, want in self.CASES:
            out = subprocess.run(["bash", "-c", lib + '\n_rk_state "$1" "$2" ""', "x", cap, arches], capture_output=True, text=True)
            self.assertEqual(out.stdout.strip(), want, (arches, cap, out.stderr))

    def test_gpu_names(self):
        for name, cap in [("a100", "8.0"), ("a100_80gb", "8.0"), ("a10080", "8.0"), ("nvidia_h100_nvl", "9.0"), ("a10", "8.6"),
                          ("rtx_pro_6000", "12.0"), ("rtx6000_ada", "8.9"), ("tesla_v100", "7.0"), ("v100_32gb", "7.0"),
                          ("mi300x", None), ("1g.24gb", None), ("a1000", None)]:
            self.assertEqual(mcp.gpu_cap(name, {}), cap, name)
        self.assertEqual(mcp.gpu_cap("1g.24gb", {}, feats=["rtxpro6000", "mig"]), "12.0")
        self.assertEqual(mcp.gpu_cap("mygpu", {"gpu_cap": {"mygpu": "9.0"}}), "9.0")

    def test_script_lines(self):
        for text, want in [("source activate main", ("plain", ["main"])), ("  conda activate 'a-b'", ("plain", ["a-b"])),
                           ("module load x && conda activate base\nconda activate main", ("plain", ["main"])),
                           ("# conda activate old\npython x.py", (None, [])), ("conda activate $E", (None, [])),
                           ('source "$D/scripts/pick-env.sh" a b  # note', ("pick", ["a", "b"])),
                           ('source pick-env.sh "10.0:new" "main"', ("pick", ["new", "main"]))]:
            self.assertEqual(mcp.script_envs(text), want, text)


class Audit(Case):
    def test_audit_and_facts_file(self):
        out = self.call("env_audit")
        self.assertIn("main: no kernels for b200", out)
        self.assertIn(f"main\t{OLD}\t-", self.tsv())
        self.assertNotIn("Not finished", out)

    def test_same_env_under_two_paths_is_audited_once(self):
        (self.d / "link").symlink_to(self.d / "conda")
        info = json.loads((self.d / "conda" / "info.json").read_text())
        info["envs"] += [e.replace("/conda/", "/link/") for e in info["envs"]]
        (self.d / "conda" / "info.json").write_text(json.dumps(info))
        self.assertEqual(sorted(mcp.conda_envs(mcp.load_config())), ["main", "main-new"])

    def test_broken_env_is_unknown(self):
        self.env("broken", "", {})
        (self.d / "conda" / "envs" / "broken" / "audit.json").unlink()
        self.assertIn("broken: its Python crashed", self.call("env_audit"))
        self.assertEqual(mcp.env_support("broken", "8.0", mcp.load_facts(mcp.load_config()))[0], "unknown")

    def test_no_conda(self):
        self.call("config", env_setup="conda() { return 1; }")
        with self.assertRaisesRegex(mcp.ClusterError, "env_setup"):
            self.call("env_audit")

    def test_change_is_reaudited_and_drops_evidence(self):
        self.call("env_audit")
        cfg = mcp.load_config()
        facts = mcp.load_facts(cfg)
        mcp.add_evidence(facts, "main", "8.0", True, "1")
        mcp.save_facts(cfg, facts)
        self.env("main", NEW, {"numpy": "1.26", "timm": "1.0", "torch": "2.11"})
        out = self.plan()
        self.assertNotIn("Left out: b200", out)
        self.assertNotIn("main", mcp.load_facts(cfg)["evidence"])
        self.assertIn(f"main\t{OLD}", self.tsv())  # a plan doesn't write to the cluster; the next submit does
        self.call("submit", script="train.sbatch", remote_dir=str(self.proj), gres="gpu:1", partition="gpu", constraint="a100|a6000")
        self.assertIn(f"main\t{NEW}", self.tsv())

    def test_facts_are_per_cluster(self):
        self.call("env_audit")
        self.assertEqual(mcp.load_facts({"host": "other"})["envs"], {})


class Plan(Case):
    def test_left_out_then_back_after_pairing(self):
        self.call("env_audit")
        out = self.plan()
        self.assertIn("Left out: b200 (sm_100): main supports up to sm_90", out)
        self.assertIn("QUESTION FOR THE USER: main can't run on b200, but main-new can", out)
        self.assertNotIn("b200", out.split("slurm_submit arguments:")[1].splitlines()[0])
        self.pair()
        out = self.plan()
        self.assertIn("source scripts/pick-env.sh main main-new", out)
        self.assertNotIn("QUESTION", out)
        self.assertIn("b200", out.split("slurm_submit arguments:")[1].splitlines()[0])

    def test_declined_pair_is_not_asked_again(self):
        self.call("env_audit")
        self.call("config", env_declined=["main+main-new"], project_envs={"vision": "main"})
        out = self.plan()
        self.assertNotIn("QUESTION", out)
        self.assertIn("Building one needs the user's approval", out)

    def test_missing_package_is_not_suggested(self):
        self.env("main-new", NEW, {"numpy": "2.1", "torch": "2.11"})
        self.call("env_audit")
        out = self.plan()
        self.assertIn("Closest environment: main-new, but it lacks timm", out)
        self.assertNotIn("Pair them", out)

    def test_only_imported_packages_matter(self):
        mods = {"numpy": "numpy", "timm": "timm", "torch": "torch", "argparse": "argparse", "PIL": "pillow"}
        self.env("main", OLD, dict.fromkeys(mods.values(), "1"), mods=mods)
        self.env("main-new", NEW, {"numpy": "1", "torch": "2"}, mods={"numpy": "numpy", "torch": "torch"})
        self.call("env_audit")
        (self.proj / "train.py").write_text("import argparse, os\nimport numpy as np\nfrom torch import nn\n")
        for a in (["init", "-q"], ["add", "-A"]):
            subprocess.run(["git", "-C", str(self.proj), *a], check=True)
        self.assertIn("It has every package of main that the project imports", self.plan())
        (self.proj / "train.py").write_text("import numpy\ntry:\n    import timm\nexcept ImportError:\n    timm = None\n")
        self.assertIn("It lacks 1 package(s) that project files import: timm (in train.py)", self.plan())

    def test_nothing_left_out_without_facts(self):
        out = self.plan()
        self.assertIn("Not audited yet", out)
        self.assertIn("b200", out.split("slurm_submit arguments:")[1].splitlines()[0])

    def test_unknown_support_is_kept(self):
        self.env("main", "", {"numpy": "1.26"})
        self.call("env_audit")
        out = self.plan()
        self.assertIn("Kept, support unknown: b200", out)

    def test_allow_does_not_override_the_environment(self):
        self.call("env_audit")
        self.call("config", gpu_choices={"j": {"b200": "allow"}})
        for extra in ({}, {"envs": ["main"]}):
            self.assertNotIn("b200", self.plan(name="j", **extra).split("slurm_submit arguments:")[1].splitlines()[0])
        self.assertNotIn("QUESTION", self.plan(envs=["main"]))  # chosen for this run, so no pairing question

    def test_user_can_unblock_or_block(self):
        self.call("env_audit")
        self.pair()
        self.call("config", gpu_choices={"j": {"b200": "allow", "a100": "block"}})
        args = self.plan(name="j").split("slurm_submit arguments:")[1].splitlines()[0]
        self.assertIn("b200", args)
        self.assertNotIn("a100", args)

    def test_old_failures_are_explained_by_the_environment(self):
        self.call("env_audit")
        self.assertIn("b200 keeps failing", self.plan(name="clip-b200", envs=["main-new"]))
        self.assertNotIn("QUESTION FOR THE USER: main-new", self.plan(envs=["main-new"]))  # the v100 is too small anyway
        self.assertNotIn("keeps failing", self.plan(name="clip-b200", envs=["main", "main-new"]))

    def test_array_across_environments_is_noted(self):
        self.call("env_audit")
        self.pair()
        self.assertIn("same_env: true", self.plan(array="0-3"))
        self.assertNotIn("different environments", self.plan(array="0-3", same_env=True))
        self.assertIn("torch 2.5 / 2.11; numpy 1.26 / 2.1", self.plan(array="0-3"))

    def test_budget_applies_in_partitions_without_a_price(self):
        self.pair()
        self.call("config", launch_partitions=["gpu", "gpu-shared"])
        fake = self.d / "bin" / "fake"
        src = (fake / "sinfo").resolve().read_text()
        for f in fake.iterdir():
            if f.is_symlink():
                f.unlink()
                f.write_text(src.replace('    ("cpu-node001"', '    ("gpu-node041", "gpu-shared", "b200", 8, 0, 0, 120, 2000000, 0, "b200", "idle"),\n    ("cpu-node001"', 1)
                             .replace('    "standard": dict(', '    "gpu-shared": dict(MaxTime="3-00:00:00", AllowAccounts="ALL", DefMemPerCPU=4000, TRESBillingWeights=""),\n    "standard": dict(', 1))
        req = lambda **a: self.plan(**a).split("slurm_submit arguments:")[1].splitlines()[0]
        self.assertIn("gpu-shared", req())
        self.assertNotIn("b200", req(max_su_per_hour=600))
        self.assertNotIn("gpu-shared", req(max_su_per_hour=600))

    def test_same_env(self):
        self.call("env_audit")
        self.call("config", env_groups={"main": ["main", "main-new"]}, project_envs={"vision": "main"})
        self.assertIn("source scripts/pick-env.sh main-new\n", self.plan(same_env=True) + "\n")

    def submit(self, text=None, **args):
        if text:
            script(self.proj / "train.sbatch", "#!/bin/bash\n" + text + "\npython train.py\n")
        return self.call("submit", script="train.sbatch", remote_dir=str(self.proj), allow_duplicate=True, **args)

    def refused(self, *a, **k):
        with self.assertRaisesRegex(mcp.ClusterError, "nothing was submitted: this job can land on b200, ") as e:
            self.submit(*a, **k)
        return str(e.exception)

    def test_submit_refuses_a_gpu_the_environment_cant_run_on(self):
        gpu = dict(gres="gpu:1", partition="gpu")
        self.assertNotIn("Warning", self.submit(**gpu))  # nothing audited: support is unknown, so it runs
        self.call("env_audit")
        self.pair()  # approved, but the script still activates only main
        msg = self.refused(**gpu)
        fix = re.search(r'constraint: "([^"]+)"', msg).group(1)
        self.assertNotIn("b200", fix)
        self.assertNotIn("Warning", self.submit(**gpu, constraint=fix))
        self.assertNotIn("Warning", self.submit(**gpu, constraint="a100|a6000"))
        self.assertNotIn("Warning", self.submit(gres="gpu:a100:1", partition="gpu"))
        self.assertNotIn("Warning", self.submit(gres="gpu:1", partition="interactive"))
        self.refused(gres="gpu:b200:1", partition="gpu")
        self.assertIn("Warning", self.submit(**gpu, any_gpu=True))
        self.assertNotIn("Warning", self.submit("source scripts/pick-env.sh main main-new", **gpu))

    def test_submit_reads_the_scripts_own_sbatch_lines(self):
        self.call("env_audit")
        for head in ("#SBATCH --partition=gpu --gres=gpu:1", "#SBATCH -p gpu\n#SBATCH --gpus-per-node=1", "#SBATCH --gres gpu:b200:1",
                     "#SBATCH -G b200:1  # one GPU", "#SBATCH --gres=lscratch:9,gpu:2", "#SBATCH -pgpu\n#SBATCH --gres=gpu"):
            self.refused(head + "\nsource activate main")
        for head in ("#SBATCH --partition=gpu", "#SBATCH --gres=gpu:1 -C a6000", "#SBATCH --gres=gpu:1 -p interactive",
                     "#SBATCH --gres=gpu:0", "##SBATCH --gres=gpu:1", "echo\n#SBATCH --gres=gpu:1", "#SBATCH --gres=gpu:1 -C 'a100&a100_80gb'"):
            self.assertEqual(mcp.env_gate({}, mcp.load_config(), "#!/bin/bash\n" + head + "\nsource activate main\n"), "", head)
        self.assertIn("Warning", self.submit("#SBATCH --gres=gpu:1 --exclude=gpu-node040\nsource activate main"))
        self.assertNotIn("Warning", self.submit("#SBATCH --gres=gpu:b200:1\nsource activate main", gres="gpu:a100:1"))

    def test_submit_accepts_what_the_plan_asks_for(self):
        self.call("env_audit")
        args = json.loads(self.plan().split("slurm_submit arguments:")[1].splitlines()[0])
        self.assertNotIn("Warning", self.submit(**args))

    def test_submit_sees_a_rebuilt_environment(self):
        self.call("env_audit")
        self.env("main", NEW, {"numpy": "1.26", "timm": "1.0", "torch": "2.11"})
        self.assertNotIn("Warning", self.submit(gres="gpu:1", partition="gpu", constraint="b200"))

    def test_submit_only_warns_when_no_feature_separates_the_gpus(self):
        self.call("env_audit")
        real = mcp.run
        blind = lambda cmd, cfg, **k: re.sub(r"\|[^|\n]*$", "|(null)", real(cmd, cfg, **k), flags=re.M) if "%f" in cmd else real(cmd, cfg, **k)
        with mock.patch.object(mcp, "run", blind):
            self.assertIn("ask for one GPU type that works (a100", self.refused(gres="gpu:1", partition="gpu"))
            self.assertIn("pick-env.sh will stop it", self.submit("source scripts/pick-env.sh main", gres="gpu:1", partition="gpu"))

    def test_duplicate_in_a_hidden_partition_is_refused(self):
        args = dict(script="train.sbatch", remote_dir=str(self.proj), gres="gpu:1", partition="gpu", job_name="x")
        self.call("submit", **args)
        with self.assertRaisesRegex(mcp.ClusterError, "already queued"):
            self.call("submit", **args)

    def test_settings_merge_and_reject_shell(self):
        self.call("config", project_envs={"a": "x"})
        self.call("config", project_envs={"b": "y"})
        self.assertEqual(mcp.load_config()["project_envs"], {"a": "x", "b": "y"})
        for bad in ("x;rm", "$(id)", "-n"):
            with self.assertRaises(mcp.ClusterError):
                self.call("config", env_groups={"g": [bad]})


class Build(Case):
    def setUp(self):
        super().setUp()
        self.env("template", NEW, {"torch": "2.9.1+cu128"})
        (self.d / "conda" / "envs" / "template").rename(self.d / "conda" / "template")
        shutil.rmtree(self.d / "conda" / "envs" / "main-new")
        self.env("main", OLD, {"numpy": "1.26", "timm": "1.0", "torch": "2.5.1", "torchvision": "0.20", "flash-attn": "2.6", "clip": "1.0"},
                 ext=["flash-attn"], direct={"clip": "git+https://github.com/x/CLIP@abc"})
        self.env("other", NEW, {"torch": "2.9.1+cu128"}, python="3.10.1")
        self.call("env_audit")

    def build(self, action, **args):
        return self.call("env_build", action=action, **args)

    def finish(self, name="main-cu128"):
        for _ in range(100):
            out = self.build("collect", name=name)
            if "still building" not in out:
                return out
            time.sleep(0.1)
        self.fail(out)

    def test_plan_changes_nothing_and_names_the_commands(self):
        out = self.build("plan", script="train.sbatch", remote_dir=str(self.proj))
        self.assertIn("For: b200", out)
        self.assertRegex(out, r"conda create -y -p \S+/envs/main-cu128 python=3.11 pip")
        self.assertIn("next to main", out)
        self.assertIn("pip install torch==2.9.1 torchvision --index-url https://download.pytorch.org/whl/cu128", out)
        self.assertIn("numpy==1.26 timm==1.0", out)
        self.assertIn("Not included: flash-attn", out)
        self.assertIn("clip from git+https://github.com/x/CLIP@abc", out)
        self.assertNotIn("clip==", out)
        self.assertFalse((self.d / "conda" / "calls").exists())

    def test_create_needs_a_plan_and_approval(self):
        with self.assertRaisesRegex(mcp.ClusterError, "plan first"):
            self.build("create", name="main-cu128", user_request="yes")
        self.build("plan", base="main")
        with self.assertRaisesRegex(mcp.ClusterError, "approval"):
            self.build("create", name="main-cu128")
        self.assertFalse((self.d / "conda" / "calls").exists())

    def test_build_audit_pair(self):
        before = (self.d / "conda" / "envs" / "main" / "audit.json").read_text()
        self.build("plan", script="train.sbatch", remote_dir=str(self.proj))
        self.build("create", name="main-cu128", user_request="yes")
        self.assertIn("Paired: main + main-cu128", self.finish())
        self.assertEqual(mcp.load_config()["project_envs"], {"vision": "main"})
        out = self.plan()
        self.assertIn("source scripts/pick-env.sh main main-cu128", out)
        self.assertIn("b200", out.split("slurm_submit arguments:")[1].splitlines()[0])
        self.assertIn("main-cu128\t" + NEW, self.tsv())
        self.assertEqual(before, (self.d / "conda" / "envs" / "main" / "audit.json").read_text())
        with self.assertRaisesRegex(mcp.ClusterError, "already"):
            self.build("create", name="main-cu128", user_request="again")
        with self.assertRaisesRegex(mcp.ClusterError, "already exists"):
            self.build("plan", base="main", name="main-cu128", gpu_types=["b200"])

    def test_failure_is_reported_then_resumed(self):
        (self.d / "conda" / "pip_fails").touch()
        self.build("plan", base="main")
        self.build("create", name="main-cu128", user_request="yes")
        out = self.finish()
        self.assertIn("failed", out)
        self.assertIn("no matching distribution", out)
        self.assertNotIn("env_groups", mcp.load_config())
        (self.d / "conda" / "pip_fails").unlink()
        self.build("create", name="main-cu128", user_request="yes, retry")
        self.assertIn("Paired", self.finish())
        self.assertEqual((self.d / "conda" / "calls").read_text().count("create"), 1)

    def test_not_paired_when_the_audit_disagrees(self):
        t = self.d / "conda" / "template" / "audit.json"
        t.write_text(json.dumps({**json.loads(t.read_text()), "arches": OLD.split()}))
        self.build("plan", base="main")
        self.build("create", name="main-cu128", user_request="yes")
        self.assertIn("not paired", self.finish())
        self.assertNotIn("env_groups", mcp.load_config())

    def test_never_touches_an_environment_it_did_not_create(self):
        self.build("plan", base="main")
        self.env("main-cu128", NEW, {"torch": "2.9.1"})
        with self.assertRaisesRegex(mcp.ClusterError, "never changes"):
            self.build("create", name="main-cu128", user_request="yes")

    def test_rejects_shell_in_names(self):
        for bad in ({"name": "x;id"}, {"packages": ["a$(id)"]}, {"torch": "2;id"}, {"cuda": "cu1 x"}):
            with self.assertRaises(mcp.ClusterError):
                self.build("plan", base="main", **bad)


class PickEnv(Case):
    def job(self, gpus, args, body="", job="42000"):
        if gpus is None:
            script(self.d / "bin" / "nvidia-smi", "#!/bin/bash\nexit 9\n")
        else:
            script(self.d / "bin" / "nvidia-smi", "#!/bin/bash\nprintf '%s\\n' " + " ".join(f"'{g}'" for g in gpus) + "\n")
        text = f'set -euo pipefail\n{body}\nsource "{PICK}" {args}\necho "RUNNING in $CONDA_DEFAULT_ENV"\n'
        with mock.patch.dict(os.environ, SLURM_JOB_ID=job):
            r = subprocess.run(["bash", "-c", text], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    A6000, B200, PRO = "8.6, NVIDIA RTX A6000", "10.0, NVIDIA B200", "12.0, NVIDIA RTX PRO 6000"

    def test_picks_by_gpu(self):
        for audited in (False, True):  # without the facts file, each environment is checked live
            if audited:
                self.call("env_audit")
            for gpu, want in ((self.A6000, "main"), (self.B200, "main-new"), (self.PRO, "main-new")):
                rc, out = self.job([gpu], "main main-new")
                self.assertEqual((rc, f"RUNNING in {want}\n" in out), (0, True), (audited, gpu, out))
            rc, out = self.job([self.A6000, self.B200], "main main-new")
            self.assertIn("RUNNING in main-new\n", out)

    def test_stops_when_nothing_fits(self):
        self.call("env_audit")
        rc, out = self.job([self.PRO], "main")
        self.assertEqual(rc, 1)
        self.assertIn("no environment supports this GPU: NVIDIA RTX PRO 6000 (sm_120); tried: main=no", out)
        self.assertNotIn("RUNNING", out)

    def test_missing_env_stops(self):
        rc, out = self.job(None, "nope")
        self.assertEqual((rc, "could not activate" in out, "RUNNING" in out), (1, True, False), out)

    def test_unknown_only_as_a_last_resort(self):
        self.env("mystery", "", {})
        self.call("env_audit")
        self.assertIn("RUNNING in main\n", self.job([self.A6000], "mystery main")[1])
        self.assertIn("RUNNING in mystery\n", self.job([self.PRO], "mystery main")[1])

    def test_no_gpu_and_old_rules(self):
        self.assertIn("RUNNING in main\n", self.job(None, "main main-new")[1])
        for gpu, want in ((self.A6000, "main"), (self.B200, "main-new")):
            self.assertIn(f"RUNNING in {want}\n", self.job([gpu], '"10.0:main-new" "main"')[1])

    def test_completed_job_becomes_verified(self):
        self.call("env_audit")
        self.job([self.A6000], "main main-new", job="42000")  # COMPLETED on an a6000 in the fake accounting
        self.job([self.B200], "main main-new", job="40991")  # FAILED there
        self.plan()
        self.pair()
        self.plan()
        ev = mcp.load_facts(mcp.load_config())["evidence"]
        self.assertEqual(ev, {"main": {"8.6": {"ok": True, "job": "42000"}}})
        self.assertIn("a6000 (verified)", self.call("env_audit", action="show"))

    def test_kernel_failure_counts_against_the_env(self):
        self.call("env_audit")
        out = self.job([self.B200], "main main-new", job="7")[1]
        line = next(l for l in out.splitlines() if l.startswith("pick-env: GPU"))
        mcp.note_failure(mcp.load_config(), line, "7")
        self.assertEqual(mcp.env_support("main-new", "10.0", mcp.load_facts(mcp.load_config()))[0], "no")


if __name__ == "__main__":
    unittest.main()
