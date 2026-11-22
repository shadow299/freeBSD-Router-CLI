"""FRR daemon selection, service transitions and timeout diagnostics."""

import subprocess
import sys
import unittest
from unittest.mock import patch

from routercli.backend import apply, paths, render_rcconf
from routercli.backend.system import CommandError, Runner
from routercli.config.model import RouterConfig, Rip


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

    def test_real_timeout_reports_output(self):
        with self.assertRaises(CommandError) as raised:
            Runner(sandbox=False).run(
                [sys.executable, "-c", "import time; print('starting', flush=True); time.sleep(3)"],
                timeout=0.1,
            )
        self.assertIn("starting", str(raised.exception))
