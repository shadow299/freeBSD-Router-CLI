"""IP forwarding: the kernel switch follows 'ip routing' even without a reboot.

    python3 -m unittest tests.test_forwarding -v
"""
import os
import sys
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from routercli.backend import apply, helper                                 # noqa: E402
from routercli.backend.system import Result, Runner                         # noqa: E402
from routercli.config.model import RouterConfig                             # noqa: E402


class FakeKernel(Runner):
    def __init__(self, **values):
        super().__init__(sandbox=False)
        self.values = values           # oid -> current value
        self.set = []

    def run(self, argv, **kw):
        if argv[:2] == ["sysctl", "-n"]:
            return Result(0, f"{self.values[argv[2]]}\n")
        if argv[0] == "sysctl":
            self.set.append(argv[1])
            return Result(0, "")
        raise AssertionError(f"unexpected command {argv}")


KERNEL_OFF = {"net.inet.ip.forwarding": 0, "net.inet6.ip6.forwarding": 0}


class TestForwarding(unittest.TestCase):
    def test_enables_forwarding_that_the_kernel_lacks(self):
        steps = apply.forwarding_steps(FakeKernel(**KERNEL_OFF), RouterConfig())
        self.assertEqual([s.argv for s in steps], [["sysctl", "net.inet.ip.forwarding=1"]])

    def test_follows_config_both_ways(self):
        kernel = {"net.inet.ip.forwarding": 1, "net.inet6.ip6.forwarding": 0}
        self.assertEqual(apply.forwarding_steps(FakeKernel(**kernel), RouterConfig(ipv6_routing=True))[0].argv,
                         ["sysctl", "net.inet6.ip6.forwarding=1"])
        self.assertEqual(apply.forwarding_steps(FakeKernel(**kernel), RouterConfig(ip_routing=False))[0].argv,
                         ["sysctl", "net.inet.ip.forwarding=0"])
        self.assertEqual(apply.forwarding_steps(FakeKernel(**kernel), RouterConfig()), [])

    def test_sandbox_never_touches_host_kernel(self):
        self.assertEqual(apply.forwarding_steps(Runner(sandbox=True), RouterConfig()), [])

    def test_boot_hook_enables_forwarding(self):
        kernel = FakeKernel(**KERNEL_OFF)
        with patch.object(helper, "Runner", return_value=kernel), \
                patch.object(apply, "state_lock", return_value=nullcontext()), \
                patch.object(apply, "load_json", return_value=None), \
                patch.object(apply, "load_config", return_value=RouterConfig()):
            out = helper.cmd_boot()
        self.assertEqual(kernel.set, ["net.inet.ip.forwarding=1"])
        self.assertEqual(out, {"ok": True, "message": "set net.inet.ip.forwarding=1"})


from contextlib import nullcontext                                          # noqa: E402

if __name__ == "__main__":
    unittest.main()
