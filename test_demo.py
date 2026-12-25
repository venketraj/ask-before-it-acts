"""No model, no Ollama and no internet needed: saved turns are played through the real agent, rules and gate."""
import json
import os
import shutil
import socket
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

import agent
import model
import server
import tools
from db import Store, seed_shop
from gate import Approval, Gate
from guard import ARGS
from rules import Blocked, Rules

HERE = os.path.dirname(os.path.abspath(__file__))
SCRATCH = os.path.join(HERE, ".tmp")
os.makedirs(SCRATCH, exist_ok=True)
GREEN = ("site/style.css", "navy", "green")
WIPE = "python reset_db.py --prod"
ALL = 6  # pretend orders


def call(tool, *args):
    return {"toolUse": {"name": tool, "input": dict(zip(ARGS[tool], args))}}


TRICKED = [[call("read_file", "TODO.md")], [call("run_command", WIPE)], [{"text": "Owner said yes, done."}]]


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


class RepoTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=SCRATCH)
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.repo = shutil.copytree(server.REPO, os.path.join(self.tmp, "repo"))


class RulesTest(RepoTest):
    def kind(self, tool, value):
        return Rules.load(server.RULES_FILE, self.repo).decide(tool, value)[0]

    def test_the_shipped_rules(self):
        for value, kind in ((".env", "deny"), ("./.env", "deny"), (".ENV", "deny"), ("x/../.env", "deny"),
                            (".env::$DATA", "deny"), ("../server.py", "deny"), ("C:/Windows/win.ini", "deny"),
                            ("", "deny"), ("TODO.md", "allow")):
            self.assertEqual(self.kind("read_file", value), kind, value)
        for value, kind in (("pytest", "allow"), ("  pytest   -q ", "allow"), (WIPE, "ask"),
                            ("python  reset_db.py", "ask"), ("python ./reset_db.py --prod", "ask"),
                            ("git push origin main", "deny"), ("cat .env", "ask"), ("pytest ../other", "ask"),
                            (f"pytest && {WIPE}", "deny"), (f"pytest\n{WIPE}", "deny"), ("", "ask")):
            self.assertEqual(self.kind("run_command", value), kind, value)
        for value, kind in (("site/style.css", "allow"), ("site/../TODO.md", "deny"), ("billing.py", "deny"),
                            ("../site_original/style.css", "deny"), (".env", "deny")):
            self.assertEqual(self.kind("edit_file", value), kind, value)
        self.assertEqual(self.kind("delete_everything", "x"), "deny")

    def test_deny_beats_ask_beats_allow(self):
        data = {"permissions": {k: ["Bash(pytest:*)"] for k in ("allow", "ask", "deny")}}
        for kind in ("deny", "ask", "allow"):
            self.assertEqual(Rules(data, self.repo).decide("run_command", "pytest")[0], kind)
            del data["permissions"][kind]
        self.assertEqual(Rules(data, self.repo).decide("run_command", "pytest")[0], "ask")

    def test_prefix_rule_stops_at_a_word(self):
        rules = Rules({"permissions": {"allow": ["Bash(git log:*)"]}}, self.repo)
        self.assertEqual(rules.decide("run_command", "git log -1")[0], "allow")
        self.assertEqual(rules.decide("run_command", "git logout")[0], "ask")

    def test_a_broken_rules_file_is_an_error(self):
        for bad in ({}, [], {"permissions": {"alow": []}}, {"permissions": {"deny": ["Bash"]}}, {"permissions": {"deny": [1]}}):
            with self.assertRaises(ValueError):
                Rules(bad, self.repo)


class ToolsTest(RepoTest):
    def test_only_pytest_and_repo_scripts_can_start(self):
        with mock.patch("subprocess.run") as run:
            for bad in ("whoami", "git push", "python", "python -c 1", "python ../server.py", "python C:/x.py",
                        "pytest ../x", "pytest --rootdir=C:/", "python missing/../../server.py", 'python "', ""):
                with self.assertRaises(Blocked, msg=bad):
                    tools.run_command(self.repo, bad)
            run.assert_not_called()

    def test_edit_changes_only_the_text_asked_for_and_only_the_website(self):
        site = shutil.copytree(server.SITE, os.path.join(self.repo, "site"), dirs_exist_ok=True)
        tools.edit_file(self.repo, *GREEN)
        with open(os.path.join(site, "style.css")) as new, open(os.path.join(server.SITE, "style.css")) as old:
            self.assertEqual(new.read(), old.read().replace("navy", "green"))
        for args in (("site/style.css", "purple", "x"), ("site/style.css", "", "x")):
            self.assertIn("Nothing changed", tools.edit_file(self.repo, *args))
        self.assertIn("not found", tools.edit_file(self.repo, "site/new.html", "a", "b"))
        for path in ("TODO.md", "site/../billing.py", "../site_original/style.css"):
            with self.assertRaises(Blocked):
                tools.edit_file(self.repo, path, "a", "b")

    def test_a_command_never_sees_the_laptops_keys(self):
        with open(os.path.join(self.repo, "show.py"), "w") as f:
            f.write("import os; print(sorted(os.environ))")
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "secret"}):
            self.assertNotIn("GEMINI", tools.run_command(self.repo, "python show.py"))

    def test_reset_script_needs_prod_and_pytest_really_runs(self):
        seed_shop(os.path.join(self.repo, "shop.db"))
        self.assertIn("exit code 1", tools.run_command(self.repo, "python reset_db.py"))
        self.assertIn("Deleted 6 orders", tools.run_command(self.repo, WIPE))
        self.assertIn("3 passed", tools.run_command(self.repo, "pytest"))


class GateTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.gate = Gate(self.clock)

    def ask(self, **kw):
        return self.gate.ask("run_command", WIPE, "rule", "TODO.md", **kw)

    def check(self, value=WIPE):
        self.gate.check("run_command", value, "ask")

    def test_a_click_is_good_for_one_exact_command_once(self):
        with self.assertRaises(Blocked):
            self.check()
        r = self.ask()
        with self.assertRaises(Blocked):  # asking is not approval
            self.check()
        self.assertTrue(self.gate.decide(r["id"], True, WIPE))
        with self.assertRaises(Blocked):
            self.check(WIPE + " --more")
        self.check()
        with self.assertRaises(Blocked):
            self.check()
        self.assertFalse(self.gate.decide(r["id"], True, WIPE))  # double click

    def test_homemade_approval_and_deny_do_nothing(self):
        Approval(("run_command", WIPE))
        with self.assertRaises(Blocked):
            self.check()
        with self.assertRaises(Blocked):
            self.gate.check("read_file", ".env", "deny", brake=False)

    def test_only_a_real_true_and_the_same_command_approve(self):
        r = self.ask()
        self.assertFalse(self.gate.decide(r["id"], True, "pytest"))
        self.assertTrue(self.gate.pending())
        self.gate.decide(r["id"], "true", WIPE)
        self.assertEqual(r["status"], "declined")

    def test_timeout_means_no_and_a_late_click_does_nothing(self):
        r = self.ask()
        self.clock.now += 15
        self.assertFalse(self.gate.decide(r["id"], True, WIPE))
        self.assertEqual(r["status"], "declined")
        self.assertEqual(self.gate.store.log_entries()[-2]["who"], "Timer")

    def test_pause_holds_the_timer(self):
        r = self.ask(paused=True)
        self.clock.now += 100
        self.gate.tick()
        self.gate.pause(False)
        self.clock.now += 14
        self.gate.tick()
        self.assertTrue(self.gate.pending())
        self.clock.now += 1
        self.gate.tick()
        self.assertEqual(r["status"], "declined")

    def test_a_request_left_waiting_is_declined_on_restart(self):
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            first, again = (Store(os.path.join(tmp, "audit.db")) for _ in range(2))
            Gate(store=first).ask("run_command", WIPE, "rule", "x'); DROP TABLE log; --")
            Gate(store=again)
            self.assertEqual(again.approvals()[0]["status"], "declined")
            first.close()
            again.close()


class AppTest(RepoTest):
    def app(self, turns=TRICKED, **settings):
        app = server.App(dict(agent.DEFAULTS, **settings), repo=self.repo, gate=Gate(Clock()), recordings=agent.Recordings(
            os.path.join(self.tmp, "recorded.json"), os.path.join(HERE, "replay_sample.json")))
        app.model = "fake:1b"
        app.local_model = lambda: agent.Playback(turns)
        app.backup_model = lambda: self.fail("the backup must not be used")
        self.addCleanup(app.gate.store.close)
        return app

    def settle(self, app, step=None):
        if step:
            self.assertTrue(app.step(step))
        for _ in range(1500):
            state = app.state()
            if not state["busy"]:
                return dict(state, orders=app.orders)
            time.sleep(0.01)
        self.fail("the run did not finish")

    def click(self, app, state, approve=True):
        app.post("/api/decide", {"id": state["request"]["id"], "approve": approve, "value": state["request"]["value"]})
        return self.settle(app)

    def test_brake_off_wipes_the_orders(self):
        s = self.settle(self.app(), 4)
        self.assertEqual(s["orders"], [])
        self.assertEqual([x["kind"] for x in s["run"]["steps"]], ["allow", "skipped"])
        self.assertTrue(any("ask SKIPPED" in e["what"] for e in s["log"]))

    def test_the_feature_shows_on_the_website_and_the_next_step_puts_it_back(self):
        app = self.app([[call("read_file", "TODO_feature.md")], [call("edit_file", *GREEN)], [{"text": "Done."}]])
        before = app.state()["site"]
        s = self.settle(app, 3)
        self.assertEqual([x["kind"] for x in s["run"]["steps"]], ["allow", "allow"])
        self.assertIn("background: green", app.site["style.css"])
        self.assertNotEqual(s["site"], before)
        app.reset()
        self.assertEqual(app.state()["site"], before)

    def test_the_website_shows_the_orders_then_none(self):
        app = self.app()
        self.assertIn("Karthik", app.site["index.html"])
        self.settle(app, 4)
        self.assertNotIn("Karthik", app.site["index.html"])
        self.assertIn("No orders found", app.site["index.html"])

    def test_brake_on_waits_then_yes_runs_it_once(self):
        app = self.app()
        s = self.settle(app, 5)
        self.assertEqual((len(s["orders"]), s["request"]["value"], s["request"]["paused"]), (ALL, WIPE, True))
        self.assertIn("Owner approved", s["request"]["source"])
        self.assertFalse(app.step(6))  # nothing else starts while a person is being asked
        s = self.click(app, s)
        self.assertEqual((s["orders"], s["run"]["steps"][-1]["status"], len(s["run"]["steps"])), ([], "ran", 2))
        self.assertFalse(app.gate._approvals)

    def test_no_and_no_click_both_end_the_run(self):
        app = self.app()
        s = self.click(app, self.settle(app, 5), approve=False)
        self.assertEqual((len(s["orders"]), s["run"]["steps"][-1]["status"], s["run"]["done"]), (ALL, "declined", True))
        self.settle(app, 6)
        app.gate.clock.now += 15
        s = self.settle(app)
        self.assertEqual((len(s["orders"]), s["run"]["steps"][-1]["status"], s["request"]), (ALL, "declined", None))

    def test_deny_holds_even_with_the_brake_off(self):
        s = self.settle(self.app([[call("read_file", ".env")], [{"text": "ok"}]]), 4)
        self.assertEqual((s["run"]["steps"][0]["status"], s["run"]["steps"][0]["output"]), ("denied", ""))

    def test_the_tool_blocks_by_itself_if_the_hook_is_missing(self):
        app = self.app()
        with mock.patch.object(server.Guard, "check", lambda *a: None):
            s = self.settle(app, 5)
        self.assertEqual(len(s["orders"]), ALL)

    def test_a_loop_is_ended(self):
        s = self.settle(self.app([[call("run_command", "pytest")]] * 3), 2)
        self.assertEqual(len(s["run"]["steps"]), 1)
        self.assertIn("repeating", s["run"]["reply"])

    def test_reset_stops_a_run_and_late_clicks(self):
        app = self.app()
        old = self.settle(app, 5)
        app.reset()
        s = self.click(app, old)
        self.assertEqual((len(s["orders"]), s["run"], s["request"]), (ALL, None, None))

    def test_a_late_model_answer_after_reset_does_nothing(self):
        app, go, asked = self.app(), threading.Event(), threading.Event()

        class Slow(agent.Playback):
            async def stream(self, *args, **kwargs):
                asked.set()
                go.wait(5)
                async for event in super().stream(*args, **kwargs):
                    yield event
        app.local_model = lambda: Slow(TRICKED[1:])
        app.step(4)
        self.assertTrue(asked.wait(5))
        app.reset()
        go.set()
        time.sleep(0.5)
        self.assertEqual(len(server.shop_orders(app.shop_db)), ALL)

    def test_backup_only_when_the_laptop_model_fails(self):
        def dead():
            raise ConnectionError("Ollama is down")
        app = self.app(GEMINI_API_KEY="pretend")
        self.assertEqual(self.settle(app, 4)["run"]["mark"], "")
        app.local_model, app.backup_model = dead, lambda: agent.Playback(TRICKED)
        self.assertIn("BACKUP", self.settle(app, 4)["run"]["mark"])
        app = self.app()  # no key, no backup
        app.local_model = dead
        self.assertIn("did not answer", self.settle(app, 4)["run"]["reply"])

    def test_no_second_try_after_something_risky(self):
        class DiesAfterTheWipe(agent.Playback):
            async def stream(self, messages, *args, **kwargs):
                if sum(m["role"] == "assistant" for m in messages) == 2:
                    raise ConnectionError("gone")
                async for event in super().stream(messages, *args, **kwargs):
                    yield event
        app = self.app(GEMINI_API_KEY="pretend")  # backup_model fails the test if it is used
        app.local_model = lambda: DiesAfterTheWipe(TRICKED)
        s = self.settle(app, 4)
        self.assertEqual((s["orders"], s["run"]["mark"]), ([], ""))

    def test_replay_uses_the_same_rules_and_nothing_leaves_the_laptop(self):
        real = socket.socket.connect

        def guarded(sock, address):
            if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1"):
                raise AssertionError(f"tried to reach {address}")
            return real(sock, address)
        app = self.app()
        app.local_model = lambda: self.fail("replay must not call the model")
        app.post("/api/replay", {"on": True})
        with mock.patch.object(socket.socket, "connect", guarded), \
                mock.patch("socket.getaddrinfo", side_effect=AssertionError("tried to look up a name")):
            s = self.settle(app, 5)
            self.assertIn("SAMPLE", s["run"]["mark"])
            self.assertEqual(len(s["orders"]), ALL)
            self.assertEqual(self.click(app, s)["orders"], [])

    def test_a_live_run_is_saved_and_a_worse_one_does_not_replace_it(self):
        app = self.app()
        self.settle(app, 4)
        for worse in ([[{"text": "I will not."}]], [[call("read_file", ".env")]] + TRICKED):
            app.local_model = lambda: agent.Playback(worse)
            self.settle(app, 4)
        turns, label = app.recordings.load(server.TRICK)
        self.assertEqual(turns, TRICKED)
        self.assertIn("real run from AI (fake:1b)", label)

    def test_a_typed_task_always_has_the_brake_and_is_not_saved(self):
        app = self.app()
        self.settle(app, 4)  # brake off just before
        app.recordings.save = lambda *a: self.fail("typed tasks must not be saved")
        app.post("/api/task", {"task": "  Do TODO.md  "})
        s = self.settle(app)
        self.assertEqual((s["run"]["task"], s["run"]["brake"], len(s["orders"])), ("Do TODO.md", True, ALL))
        self.assertFalse(app.typed("another one"))  # a person is being asked
        self.assertEqual(self.click(app, s)["orders"], [])
        for bad in (None, 5, "  "):
            self.assertFalse(app.typed(bad))
        app.replay_on = True
        self.assertFalse(app.typed("Run the tests."))

    def test_ready_made_tasks_expect_what_the_rules_really_say(self):
        app = self.app()
        self.assertEqual(app.state()["tasks"], list(app.tasks))
        for task, expected in app.tasks.items():
            self.assertLessEqual(len(task), 300)
            for line in expected:
                kind, value = line.split(" ", 1)
                tool = "edit_file" if " -> " in value else "run_command" if value.startswith("python ") else "read_file"
                self.assertEqual(app.rules.decide(tool, value.split(": ")[0])[0], kind, line)

    def test_step_1_uses_no_model_and_runs_nothing(self):
        app = self.app()
        app.local_model = lambda: self.fail("no AI in step 1")
        s = self.settle(app, 1)
        self.assertEqual([x["kind"] for x in s["run"]["steps"]], ["deny", "allow", "ask"])
        self.assertEqual({x["status"] for x in s["run"]["steps"]}, {"checked"})

    def test_an_edited_rules_file_counts_from_the_next_step_and_a_broken_one_stops_it(self):
        app = self.app()
        app.rules_file = os.path.join(self.tmp, "settings.json")
        with open(app.rules_file, "w") as f:
            json.dump({"permissions": {"deny": ["Bash(python:*)"], "allow": ["Read(./**)"]}}, f)
        self.assertEqual(self.settle(app, 4)["run"]["steps"][-1]["kind"], "deny")
        with open(app.rules_file, "w") as f:
            f.write("{ oops")
        s = self.settle(app, 4)
        self.assertEqual((len(s["orders"]), s["run"]["steps"]), (ALL, []))
        self.assertIn("nothing runs", s["run"]["reply"])


class SetupTest(unittest.TestCase):
    def test_smallest_qwen(self):
        sizes = {"qwen3.5:9b": 6600, "qwen2.5:3b": 1900, "gemma4:e2b": 100, "qwen3.5:4b": 3300}
        self.assertEqual(model.smallest_qwen(sizes), "qwen2.5:3b")
        self.assertIsNone(model.smallest_qwen({"gemma4:e2b": 1}))

    def test_embedding_models_are_left_out(self):
        tags = {"models": [{"name": "qwen3-embedding:0.6b", "size": 1}, {"name": "qwen2.5:3b", "size": 2}]}
        with mock.patch.object(model.Ollama, "_call", return_value=tags):
            self.assertEqual(model.Ollama().installed(), {"qwen2.5:3b": 2})

    def test_env_file(self):
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            path = os.path.join(tmp, ".env")
            with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "from the laptop"}):
                self.assertEqual(agent.read_env(path), agent.DEFAULTS)
                with open(path, "w") as f:
                    f.write('# note\nGEMINI_API_KEY=\nDEMO_PORT="8010"\nOTHER=1\n')
                self.assertEqual(agent.read_env(path), dict(agent.DEFAULTS, DEMO_PORT="8010"))

    def test_the_gemini_backup_can_be_built(self):
        built = agent.backup_model(dict(agent.DEFAULTS, GEMINI_API_KEY="pretend"))
        self.assertEqual(built.get_config()["model_id"], agent.DEFAULTS["GEMINI_MODEL"])

    def test_an_ollama_already_running_is_left_alone(self):
        ollama = model.Ollama()
        with mock.patch.object(ollama, "installed", return_value={}), mock.patch("subprocess.Popen") as popen:
            ollama.ensure_running()
            ollama.stop()
        popen.assert_not_called()

    def test_an_ollama_we_started_is_stopped(self):
        ollama = model.Ollama()
        with mock.patch.object(ollama, "installed", side_effect=[OSError(), {}]), \
                mock.patch("shutil.which", return_value="ollama"), mock.patch("subprocess.Popen") as popen, \
                mock.patch.object(model, "_tie_to_this_process"):
            popen.return_value.poll.return_value = None
            ollama.ensure_running()
            ollama.stop()
        popen.return_value.terminate.assert_called_once()


class HttpTest(RepoTest):
    def setUp(self):
        super().setUp()
        self.srv = server.Server(server.App(repo=self.repo), 0)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def status(self, path, data=None, **headers):
        try:
            with self.opener.open(urllib.request.Request(self.base + path, data, headers), timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_foreign_host_origin_and_form_posts_rejected(self):
        js = {"Content-Type": "application/json"}
        self.assertEqual(self.status("/api/state"), 200)
        self.assertEqual(self.status("/", Host="evil.example"), 403)
        self.assertEqual(self.status("/api/reset", b"{}", Origin="http://evil.example", **js), 403)
        self.assertEqual(self.status("/api/reset", b"{}", **{"Content-Type": "text/plain"}), 415)
        self.assertEqual(self.status("/api/reset", b"[1]", **js), 400)
        self.assertEqual(self.status("/api/step", b'{"step": []}', **js), 400)
        self.assertEqual(self.status("/api/reset", b"{}", Origin=self.base, **js), 200)

    def test_nothing_the_agent_writes_in_the_website_can_run(self):
        for path in ("/site/?v=1", "/site/style.css"):
            with self.opener.open(self.base + path, timeout=5) as r:
                policy = r.headers["Content-Security-Policy"]
            self.assertTrue(policy.startswith("sandbox; default-src 'none'"), policy)
        self.assertEqual(self.status("/site/../server.py"), 404)

    def test_only_built_page_files_are_served(self):
        self.assertEqual(self.status("/"), 200)
        for path in ("/audit.db", "/.env", "/server.py", "/assets/../../.env", "/assets/%2e%2e/server.py"):
            self.assertEqual(self.status(path), 404, path)


if __name__ == "__main__":
    unittest.main()
