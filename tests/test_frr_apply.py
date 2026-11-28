"""FRR daemon selection, service transitions and timeout diagnostics."""

import subprocess
import sys
import unittest
from contextlib import nullcontext
from unittest.mock import Mock, call, patch

from routercli.backend import apply, helper, paths, render_frr, render_rcconf
from routercli.backend.system import CommandError, Runner
from routercli.config.model import Ospf, RouterConfig, Rip


class TestFRRApply(unittest.TestCase):
    def test_rip_first_start_uses_required_management_daemon(self):
        old = RouterConfig()
        new = RouterConfig(rip=Rip())
        self.assertEqual(render_rcconf.frr_daemons(new), ["mgmtd", "zebra", "staticd", "ripd"])
        commands = [s.argv for s in apply.live_steps(old, new, {paths.FRR_CONF})]
        self.assertIn(["service", "frr", "start"], commands)
        self.assertNotIn(["service", "frr", "restart"], commands)
        self.assertIn('frr_daemons="mgmtd zebra staticd ripd"', render_rcconf.render(new, ""))

    def test_existing_frr_uses_restart(self):
        old = RouterConfig(rip=Rip())
        new = RouterConfig(rip=Rip())
        commands = [s.argv for s in apply.live_steps(old, new, {paths.FRR_CONF})]
        self.assertIn(["service", "frr", "restart"], commands)

    def test_removing_last_protocol_stops_watchfrr_and_all_old_daemons(self):
        steps = apply.live_steps(RouterConfig(rip=Rip()), RouterConfig(), set())
        commands = [s.argv for s in steps if s.argv[:2] == ["service", "frr"]]
        self.assertEqual(commands, [
            ["service", "frr", "onestop", daemon]
            for daemon in ("watchfrr", "ripd", "staticd", "zebra", "mgmtd")
        ])

    def test_removing_rip_stops_ripd_after_restart_when_ospf_remains(self):
        old = RouterConfig(rip=Rip(), ospf=Ospf())
        new = RouterConfig(ospf=Ospf())
        commands = [s.argv for s in apply.live_steps(old, new, {paths.FRR_CONF})
                    if s.argv[:2] == ["service", "frr"]]
        self.assertEqual(commands, [
            ["service", "frr", "restart"],
            ["service", "frr", "onestop", "ripd"],
        ])

    def test_stopping_already_stopped_daemon_is_idempotent(self):
        runner = Mock()
        runner.run.side_effect = CommandError(
            ["service", "frr", "onestop", "ripd"], 1, "ripd not running? (check /var/run/frr/ripd.pid).")
        apply.run_steps(runner, [apply.Step("stop FRR ripd", ["service", "frr", "onestop", "ripd"])])

    def test_stop_failure_is_reported(self):
        runner = Mock()
        runner.run.side_effect = CommandError(
            ["service", "frr", "onestop", "ripd"], 1, "permission denied")
        with self.assertRaisesRegex(apply.ApplyError, "permission denied"):
            apply.run_steps(runner, [apply.Step("stop FRR ripd", ["service", "frr", "onestop", "ripd"])])

    def test_unchanged_commit_reconciles_stale_managed_rip(self):
        cfg = RouterConfig()
        stale = render_rcconf.render(RouterConfig(rip=Rip()), "")
        desired = render_rcconf.render(cfg, stale)
        runner = Mock()
        runner.log = []
        with patch.object(apply, "load_config", return_value=cfg), \
             patch.object(apply, "read_file", return_value=stale), \
             patch.object(apply, "render_all", return_value={paths.RC_CONF: desired}), \
             patch.object(apply, "validate_files"), patch.object(apply, "backup", return_value="backup"), \
             patch.object(apply, "write_rendered") as write, patch.object(apply, "save_config"), \
             patch.object(apply, "archive", return_value=1):
            report = apply.commit(cfg, "router", runner=runner)
        write.assert_called_once_with(paths.RC_CONF, desired)
        self.assertEqual(report.changed_files, [paths.RC_CONF])
        self.assertEqual(runner.run.call_args_list, [
            call(["service", "frr", "onestop", d])
            for d in ("watchfrr", "ripd", "staticd", "zebra", "mgmtd")
        ])

    def test_helper_does_not_skip_commit_when_managed_frr_has_drifted(self):
        cfg = RouterConfig()
        report = apply.Report(archive_id=4)
        with patch.object(apply, "state_lock", return_value=nullcontext()), \
             patch.object(apply, "load_json", return_value=None), \
             patch.object(apply, "load_config", return_value=cfg), \
             patch.object(apply, "managed_frr_daemons", return_value=["mgmtd", "zebra", "staticd", "ripd"]), \
             patch.object(apply, "commit", return_value=report) as commit, \
             patch.object(helper, "_user", return_value="router"), patch.object(helper, "_syslog"):
            result = helper.cmd_commit({"config": cfg.to_dict()})
        self.assertTrue(result["ok"])
        commit.assert_called_once()

    def test_unchanged_managed_frr_still_skips_commit(self):
        cfg = RouterConfig(rip=Rip())
        with patch.object(apply, "state_lock", return_value=nullcontext()), \
             patch.object(apply, "load_json", return_value=None), \
             patch.object(apply, "load_config", return_value=cfg), \
             patch.object(apply, "managed_frr_daemons", return_value=render_rcconf.frr_daemons(cfg)), \
             patch.object(apply, "read_file", return_value=render_frr.render(cfg)), \
             patch.object(apply, "commit") as commit:
            result = helper.cmd_commit({"config": cfg.to_dict()})
        self.assertEqual(result["message"], "No configuration changes to commit.")
        commit.assert_not_called()

    def test_unknown_managed_daemon_is_not_stopped(self):
        text = render_rcconf.render(RouterConfig(rip=Rip()), "").replace("staticd ripd", "staticd isisd ripd")
        with patch.object(apply, "read_file", return_value=text):
            with self.assertRaisesRegex(apply.ApplyError, "unsupported managed FRR daemon"):
                apply.managed_frr_daemons()

    def test_first_start_restarts_an_already_running_watchfrr(self):
        runner = Mock()
        runner.run.side_effect = [
            CommandError(["service", "frr", "start"], 1, "watchfrr already running?  (pid=1882)."),
            None,
        ]
        apply.run_steps(runner, apply.live_steps(RouterConfig(), RouterConfig(rip=Rip()), {paths.FRR_CONF}))
        self.assertEqual(runner.run.call_args_list, [
            call(["service", "frr", "start"]),
            call(["service", "frr", "restart"]),
        ])

    def test_first_start_does_not_hide_other_failures(self):
        runner = Mock()
        runner.run.side_effect = CommandError(["service", "frr", "start"], 1, "configuration failed")
        with self.assertRaisesRegex(apply.ApplyError, "configuration failed"):
            apply.run_steps(runner, [apply.Step("start FRR", ["service", "frr", "start"])])
        runner.run.assert_called_once_with(["service", "frr", "start"])

    def test_timed_out_start_is_not_retried(self):
        runner = Mock()
        runner.run.side_effect = CommandError(
            ["service", "frr", "start"], -1, "timed out: watchfrr already running?")
        with self.assertRaisesRegex(apply.ApplyError, "timed out"):
            apply.run_steps(runner, [apply.Step("start FRR", ["service", "frr", "start"])])
        runner.run.assert_called_once_with(["service", "frr", "start"])

    def test_restart_failure_reports_both_errors(self):
        runner = Mock()
        runner.run.side_effect = [
            CommandError(["service", "frr", "start"], 1, "watchfrr already running?"),
            CommandError(["service", "frr", "restart"], 1, "restart failed"),
        ]
        with self.assertRaises(apply.ApplyError) as raised:
            apply.run_steps(runner, [apply.Step("start FRR", ["service", "frr", "start"])])
        self.assertIn("watchfrr already running?", str(raised.exception))
        self.assertIn("restart failed", str(raised.exception))

    def test_timeout_keeps_stdout_and_stderr(self):
        with patch("routercli.backend.system.subprocess.run",
                   side_effect=subprocess.TimeoutExpired(["service", "frr", "start"], 120,
                                                         output=b"Starting watchfrr\n",
                                                         stderr=b"failed to connect\n")):
            with self.assertRaises(CommandError) as raised:
                Runner(sandbox=False).run(["service", "frr", "start"])
        text = str(raised.exception)
        self.assertIn("timed out after 120s", text)
        self.assertIn("Starting watchfrr", text)
        self.assertIn("failed to connect", text)

    def test_timeout_keeps_file_captured_output(self):
        def timeout_with_output(argv, **kwargs):
            kwargs["stdout"].write("Starting watchfrr\n")
            kwargs["stderr"].write("failed to connect\n")
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])

        with patch("routercli.backend.system.subprocess.run", side_effect=timeout_with_output):
            with self.assertRaises(CommandError) as raised:
                Runner(sandbox=False).run(["service", "frr", "start"])
        self.assertIn("Starting watchfrr", str(raised.exception))
        self.assertIn("failed to connect", str(raised.exception))

    def test_service_returns_when_descendant_keeps_output_open(self):
        run = subprocess.run
        script = ("import subprocess, sys; "
                  "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(2)']); "
                  "print('service complete', flush=True)")

        def run_service(argv, **kwargs):
            return run([sys.executable, "-c", script], **kwargs)

        with patch("routercli.backend.system.subprocess.run", side_effect=run_service):
            result = Runner(sandbox=False).run(["service", "frr", "start"], timeout=1)
        self.assertEqual(result.rc, 0)
        self.assertIn("service complete", result.output)

    def test_real_timeout_reports_output(self):
        with self.assertRaises(CommandError) as raised:
            Runner(sandbox=False).run(
                [sys.executable, "-c", "import time; print('starting', flush=True); time.sleep(3)"],
                timeout=0.1,
            )
        self.assertIn("starting", str(raised.exception))
