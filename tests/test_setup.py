#!/usr/bin/env python3
"""First run: nothing is preset, the tools return setup questions, and a Python job without an environment is refused."""
import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_envs import Case, mcp, script  # noqa: E402


def call(name, **args):
    """Through the server's own entry point, so the setup gate applies. Returns (text, is error)."""
    r = mcp.handle({"id": 1, "method": "tools/call", "params": {"name": "slurm_" + name, "arguments": args}})
    return r["content"][0]["text"], r["isError"]


class FirstRun(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.cfg = self.d / "config.json"
        patch = mock.patch.dict(os.environ, HOME=str(self.d), SLURM_KIT_CONFIG=str(self.cfg), PATH="/usr/bin:/bin")
        patch.start()
        self.addCleanup(patch.stop)

    def test_every_cluster_tool_asks_before_the_host_is_set(self):
        for name in mcp.TOOLS:
            if name in mcp.NEEDS_NOTHING:
                continue
            text, err = call(name[6:])
            self.assertTrue(err, name)
            self.assertIn("SETUP NEEDED", text, name)
        for key in mcp.SETUP:
            self.assertIn(f". {key}: ", text)

    def test_config_shows_empty_values_and_the_questions(self):
        text, err = call("config")
        self.assertFalse(err)
        for part in ('"host": ""', '"account": ""', '"out_root": ""', '"env_setup": ""', "SETUP NEEDED"):
            self.assertIn(part, text)

    def test_the_server_tells_the_agent_at_start(self):
        init = lambda: mcp.handle({"id": 1, "method": "initialize", "params": {}})
        self.assertIn("ask the user", init()["instructions"])
        call("config", host="demo")
        self.assertNotIn("instructions", init())

    def test_demo_only_when_chosen(self):
        self.cfg.write_text(json.dumps({"host": "demo", "account": "x"}))  # what 0.18 saved without being asked
        self.assertIn("SETUP NEEDED", call("queue")[0])
        self.assertNotIn("SETUP NEEDED", call("config", host="demo")[0])
        self.assertIn("vit-pretrain", call("queue")[0])
        self.assertFalse(call("plan", gpus=1, gpu_mem=40)[1])
        self.assertIn("SETUP NEEDED", call("config", host="mycluster")[0])
        self.assertNotIn('"demo"', self.cfg.read_text())

    def test_none_is_an_answer(self):
        self.assertNotIn("SETUP NEEDED", call("config", host="mycluster", account="none", out_root="/s/out", env_setup="none")[0])
        cfg = mcp.usable(mcp.load_config())
        self.assertEqual((cfg["account"], cfg["env_setup"]), ("", ""))
        self.assertTrue(call("config", out_root="~/out")[1])


class PartlySetUp(Case):
    def setUp(self):
        super().setUp()
        p = self.d / "cfg" / "config.json"
        p.write_text(json.dumps({"host": "local"}))
        self.scratch = self.d / "scratch"
        self.scratch.mkdir()
        os.environ["SCRATCH"] = str(self.scratch)

    def test_reading_works_but_launching_asks(self):
        self.assertFalse(call("queue")[1])
        for name in ("plan", "submit", "env_audit"):
            text, err = call(name, script="train.sbatch", remote_dir=str(self.proj))
            self.assertTrue(err)
            self.assertIn(". account: ", text)
            self.assertNotIn(". host: ", text)

    def test_check_offers_what_it_found(self):
        text, err = call("check")
        self.assertFalse(err, text)
        self.assertIn(f"Found: {self.scratch}/out", text)
        self.assertRegex(text, r"account: .*Found: .*demo_alloc")


class NoEnvironment(Case):
    def test_lacks_env(self):
        for text, want in [
                ("#SBATCH -J x\npython train.py", True), ("module load miniforge\npython train.py", True),
                ("CUDA_VISIBLE_DEVICES=0 python -m x", True), ("srun torchrun --nproc 2 t.py", True),
                ("# conda activate old\npython x.py", True), ("nvidia-smi\n./run_binary", False), ("echo python x.py", False),
                ("conda activate a\npython x.py", False), ("source scripts/pick-env.sh a\npython x.py", False),
                ("conda run -n a python x.py", False), ("source setup.sh\npython x.py", False), (". .venv/bin/activate\npython x.py", False),
                ("module load python/3.11\npython x.py", False), ("apptainer exec i.sif python x.py", False),
                ("/envs/a/bin/python x.py", False), ("export PATH=/envs/a/bin:$PATH\npython x.py", False), ("uv run python x.py", False)]:
            self.assertEqual(mcp.lacks_env(text), want, text)

    def test_submit_refuses(self):
        args = dict(script="t.sbatch", remote_dir=str(self.proj), gres="gpu:1", partition="gpu")
        script(self.proj / "t.sbatch", "#!/bin/bash\npython train.py\n")
        with self.assertRaisesRegex(mcp.ClusterError, "never activates an environment"):
            self.call("submit", **args)
        self.assertIn("Submitted", self.call("submit", **args, no_env=True))
        self.assertIn("QUESTION FOR THE USER: which conda environments", self.plan(script="t.sbatch"))


class PerProject(Case):
    """Per-project config: host/account/out_root/env_setup can be set for one project, laid over the
    global ones, and an unseen project is confirmed once before it runs."""

    def setUp(self):
        super().setUp()
        call("config", account="demo_alloc")  # finish global setup, so only the project gate is left to test

    def plan_vision(self):
        return call("plan", remote_dir=str(self.proj), gpus=1, gpu_mem=40, script="train.sbatch")

    def test_off_until_a_project_is_configured(self):
        # No `projects` map yet: an unseen project just runs, no question.
        text, err = self.plan_vision()
        self.assertFalse(err, text)
        self.assertNotIn("NEW PROJECT", text)

    def test_new_project_asks_once_then_is_remembered(self):
        call("config", project="other", host="clusterB")  # turns the feature on
        text, err = self.plan_vision()                     # vision is new -> ask
        self.assertTrue(err)
        self.assertIn("NEW PROJECT", text)
        self.assertIn("vision", text)
        self.assertNotIn("SETUP NEEDED", text)
        call("config", project="vision")                   # accept the globals
        text, err = self.plan_vision()
        self.assertFalse(err, text)
        self.assertNotIn("NEW PROJECT", text)

    def test_overrides_are_laid_over_globals(self):
        call("config", project="vision", account="acctX", out_root="/scratch/vis/out")
        cfg = mcp.load_config()
        self.assertEqual(cfg["projects"]["vision"], {"account": "acctX", "out_root": "/scratch/vis/out"})
        eff = mcp.usable(mcp.project_overlay(cfg, "vision"))
        self.assertEqual((eff["account"], eff["out_root"]), ("acctX", "/scratch/vis/out"))
        self.assertEqual(eff["host"], "local")                      # not overridden -> global
        self.assertIs(mcp.project_overlay(cfg, "elsewhere"), cfg)   # unknown project -> global unchanged

    def test_empty_entry_inherits_and_stops_asking(self):
        call("config", project="vision")
        cfg = mcp.load_config()
        self.assertEqual(cfg["projects"]["vision"], {})
        self.assertTrue(mcp.project_known(cfg, "vision"))
        self.assertIs(mcp.project_overlay(cfg, "vision"), cfg)

    def test_a_project_with_a_saved_env_is_not_regated(self):
        call("config", project="other", host="clusterB")            # feature on
        call("config", env_groups={"main": ["main"]}, project_envs={"vision": "main"})
        text, err = self.plan_vision()
        self.assertFalse(err, text)
        self.assertNotIn("NEW PROJECT", text)

    def test_other_settings_stay_global_even_with_project(self):
        call("config", project="vision", launcher_model="opus", host="clusterB")
        cfg = mcp.load_config()
        self.assertEqual(cfg["launcher_model"], "opus")             # global
        self.assertEqual(cfg["projects"]["vision"], {"host": "clusterB"})
        self.assertEqual(cfg["host"], "local")                      # global host untouched

    def test_demo_is_never_gated(self):
        mcp.project_gate("slurm_plan", "vision", {"host": "demo", "projects": {"a": {}}})  # no raise


if __name__ == "__main__":
    unittest.main()
