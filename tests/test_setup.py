#!/usr/bin/env python3
"""First run: nothing is preset, the tools return setup questions, and a Python job without an environment is refused."""
import json, os, sys, tempfile, unittest
from datetime import datetime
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


class CpuSizing(Case):
    """--cpus-per-task is sized from each run's own busy cores, not the newest run's efficiency times the
    largest CPU request any run ever made. Reproduces the GES qwen7b runs: three job names, each run twice
    with a different --cpus-per-task, where the old code multiplied by a stale count and over-recommended."""

    # name: (cpus, eff, elapsed_sec) per run -- cpu_used is eff * cpus * elapsed, so busy cores = eff * cpus
    RUNS = {
        "edit_zsre":        [(8, 0.18, 2057), (3, 0.40, 2180)],   # busy 1.44, 1.20 -> p90 1.44 -> 3 (bug gave 5)
        "prior_keys":       [(8, 0.12, 387),  (2, 0.35, 247)],    # busy 0.96, 0.70 -> ~1 core       -> 1 (bug gave 5)
        "easyedit_baseline":[(8, 0.12, 2034), (5, 0.20, 2011)],   # busy 0.96, 1.00 -> ~1 core       -> 1 (bug gave 3)
    }

    def fake_usage(self):
        jobs, jid = {}, 24669548
        for name, runs in self.RUNS.items():
            for cpus, eff, el in runs:
                jobs[str(jid)] = dict(id=str(jid), name=name, state="COMPLETED", elapsed=el, limit=7200,
                                      cpus=cpus, cpu_used=eff * cpus * el, req_mem=16.0, rss=4.0,
                                      gpus=0, gpuutil=None, gpumem=0.0, partition="standard")
                jid += 1
        return jobs

    def cells(self, text, name):
        for line in text.splitlines():
            if line.startswith("| " + name + " "):
                return [c.strip() for c in line.strip().strip("|").split("|")]
        self.fail(name + " not in the table:\n" + text)

    def test_sized_from_each_runs_own_busy_cores(self):
        with mock.patch.object(mcp, "read_usage", lambda cfg, ids, days: self.fake_usage()):
            text = self.call("efficiency", days=90)
        # recommended --cpus-per-task (column 9): per-run busy cores, not stale-max x newest-eff
        self.assertEqual(self.cells(text, "edit_zsre")[9], "3")          # was 5
        self.assertEqual(self.cells(text, "prior_keys")[9], "1")         # was 5
        self.assertEqual(self.cells(text, "easyedit_baseline")[9], "1")  # was 3
        # CPUs column (7) shows the range of requests, not one stale count as if it covered every run
        self.assertEqual(self.cells(text, "edit_zsre")[7], "3–8")
        self.assertEqual(self.cells(text, "prior_keys")[7], "2–8")
        self.assertEqual(self.cells(text, "easyedit_baseline")[7], "5–8")

    def test_uniform_cpu_requests_show_a_single_count(self):
        self.RUNS = {"steady": [(4, 0.2, 1800), (4, 0.25, 1800)]}
        with mock.patch.object(mcp, "read_usage", lambda cfg, ids, days: self.fake_usage()):
            text = self.call("efficiency", days=90)
        self.assertEqual(self.cells(text, "steady")[7], "4")  # no range when every run asked the same

    def test_an_efficient_small_run_does_not_keep_the_big_request(self):
        # A later run on 1 CPU is >=60% efficient. Efficiency measured against that run's own 1 CPU is high,
        # but the job still uses about one core. It must be sized from busy cores (-> 1), not left at the
        # largest request any run ever made (8) just because one run's efficiency cleared 60%.
        self.RUNS = {
            "prior_keys":        [(8, 0.118, 2000), (2, 0.354, 2000), (1, 0.748, 2000)],  # busy .94 .71 .75 -> 1
            "easyedit_baseline": [(8, 0.124, 2000), (5, 0.199, 2000), (1, 0.983, 2000)],  # busy .99 1.0 .98 -> 1
        }
        with mock.patch.object(mcp, "read_usage", lambda cfg, ids, days: self.fake_usage()):
            text = self.call("efficiency", days=90)
        self.assertEqual(self.cells(text, "prior_keys")[9], "1")         # was 8
        self.assertEqual(self.cells(text, "easyedit_baseline")[9], "1")  # was 8
        self.assertEqual(self.cells(text, "prior_keys")[7], "1–8")

    def test_a_cpu_bound_job_keeps_its_cores(self):
        # Every run uses most of its 8 cores: busy ~7.6, so the recommendation stays at the request, not lowered.
        self.RUNS = {"loader": [(8, 0.95, 2000), (8, 0.90, 2000), (8, 0.92, 2000)]}
        with mock.patch.object(mcp, "read_usage", lambda cfg, ids, days: self.fake_usage()):
            text = self.call("efficiency", days=90)
        self.assertEqual(self.cells(text, "loader")[9], "8")



class StaleSizing(Case):
    """Memory sized from runs that may not describe this one gets a wider margin, and no job gets less than its
    peak + MEM_FLOOR_GB. Reproduces a smoke test measured in September (7.5G peak, submitted by hand, default
    environment) and rerun in December under CONDA_ENV=bound-blackwell, where the same code peaked at 9.9G."""

    def runs(self, peak, end, commit=None, export=()):
        jobs = {}
        for i in range(3):
            jid = str(19405706 + i)
            jobs[jid] = dict(id=jid, name="unimask-smoke", state="COMPLETED", elapsed=60, limit=1800, cpus=8,
                             cpu_used=50, req_mem=64.0, rss=peak, gpus=1, gpuutil=50, gpumem=4.0, partition="gpu",
                             end=end, commit=commit, retry=False, task=None, gtype="a40", stdout="",
                             variant=("smoke.sbatch", (), tuple(export)))
        return jobs

    def mem_row(self, text):
        for line in text.splitlines():
            if line.startswith("| --mem "):
                return [c.strip() for c in line.strip().strip("|").split("|")][1]
        self.fail("no --mem row:\n" + text)

    def plan(self, jobs, **args):
        with mock.patch.object(mcp, "read_usage", lambda cfg, ids, days: jobs), \
             mock.patch.object(mcp, "code_changed", lambda *a: None):
            return self.call("plan", name="unimask-smoke", script="smoke.sbatch", **args)

    def test_old_unstamped_runs_in_another_env_get_the_wide_margin(self):
        text = self.plan(self.runs(30.0, "2026-09-10T23:25:23"), remote_dir=str(self.proj),
                         export={"CONDA_ENV": "bound-blackwell"})
        self.assertIn("STALE MEASUREMENTS", text)
        self.assertIn("submitted outside slurm-kit", text)
        self.assertIn("CONDA_ENV=bound-blackwell but the measured runs used <default>", text)
        self.assertIn("days old", text)
        self.assertEqual(self.mem_row(text), "45G")  # peak × 1.5, not × 1.2 (36G)

    def test_recent_stamped_runs_in_the_same_env_keep_the_usual_margin(self):
        now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        env = (("CONDA_ENV", "bound-blackwell"),)
        text = self.plan(self.runs(30.0, now, commit="ac5d696", export=env), remote_dir=str(self.proj),
                         export={"CONDA_ENV": "bound-blackwell"})
        self.assertNotIn("STALE MEASUREMENTS", text)
        self.assertEqual(self.mem_row(text), "36G")  # peak × 1.2
        self.assertNotIn("(the floor;", text)  # 36G came from the margin, not the floor

    def test_unstamped_runs_passed_by_id_get_the_wide_margin(self):
        now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        jobs = self.runs(12.1, now)
        for j in jobs.values():
            j["name"] = "ddp_check"  # submitted by hand under another name than the one planned
        text = self.plan(jobs, job_ids=list(jobs), remote_dir=str(self.proj))
        self.assertIn("STALE MEASUREMENTS", text)
        self.assertIn("submitted outside slurm-kit", text)
        self.assertEqual(self.mem_row(text), "18G")  # 12.1 × 1.5, not peak + 4G (16G)

    def test_small_jobs_get_at_least_peak_plus_the_floor(self):
        now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        text = self.plan(self.runs(7.5, now, commit="ac5d696"))
        self.assertNotIn("STALE MEASUREMENTS", text)
        self.assertEqual(self.mem_row(text), "12G")  # 7.5 + 4; peak × 1.2 alone gave 9G, below the 9.9G seen later
        self.assertIn("peak + 4G (the floor; peak × 1.2 would be 9G)", text)
        with mock.patch.object(mcp, "read_usage", lambda cfg, ids, days: self.runs(7.5, now)):
            eff = self.call("efficiency", days=30)
        self.assertIn("| 12G |", eff)

if __name__ == "__main__":
    unittest.main()
