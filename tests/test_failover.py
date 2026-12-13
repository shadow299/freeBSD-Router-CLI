"""PPPoE multi-WAN failover: floating dialer routes and 'set interface' policy routing.

    python3 -m unittest tests.test_failover -v
"""
import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from routercli.backend import apply, failover, render_pf, render_ppp   # noqa: E402
from routercli.backend.system import CommandError, Result                # noqa: E402
from routercli.config.model import (Acl, ConfigError, Interface, NatRule, RouteMap,   # noqa: E402
                                    RouteMapEntry, RouterConfig, StaticRoute)

DIALERS = ("dialer1", "dialer2", "dialer3")


def _acl(name, *nets):
    return Acl.from_dict({"name": name, "kind": "extended", "entries": [
        {"seq": 10 * (n + 1), "action": "permit", "src": net} for n, net in enumerate(nets)]})


def multiwan(dialers=DIALERS):
    """VLAN 10/20 prefer dialer1, VLAN 30/40 prefer dialer2; every other dialer is a further backup."""
    c = RouterConfig()
    for vid in (10, 20, 30, 40):
        c.interfaces[f"re0.{vid}"] = Interface(f"re0.{vid}", ipv4=[f"192.168.{vid}.1/24"], nat="inside")
    for n, name in enumerate(dialers, 1):
        c.interfaces[f"re1.{n}"] = Interface(f"re1.{n}", pppoe_pool=n)
        c.interfaces[name] = Interface(name, negotiated=True, dialer_pool=n, ppp_username=f"user{n}@isp",
                                       ppp_password="s3cret", nat="outside")
        c.routes.append(StaticRoute("0.0.0.0/0", interface=name, distance=n))
    c.name_servers = ["1.1.1.1"]
    c.acls["LAN"] = _acl("LAN", "192.168.0.0/16")
    c.nat_rules = [NatRule(kind="dynamic", acl="LAN", interface=d, overload=True) for d in dialers]
    c.acls["V1020"] = _acl("V1020", "192.168.10.0/24", "192.168.20.0/24")
    c.acls["V3040"] = _acl("V3040", "192.168.30.0/24", "192.168.40.0/24")
    rest = [d for d in dialers if d not in ("dialer1", "dialer2")]
    c.route_maps["ISP1"] = RouteMap("ISP1", [RouteMapEntry(10, match_acl="V1020",
                                                           set_interfaces=["dialer1", "dialer2", *rest])])
    c.route_maps["ISP2"] = RouteMap("ISP2", [RouteMapEntry(10, match_acl="V3040",
                                                           set_interfaces=["dialer2", "dialer1", *rest])])
    for vid in (10, 20):
        c.interfaces[f"re0.{vid}"].policy = "ISP1"
    for vid in (30, 40):
        c.interfaces[f"re0.{vid}"].policy = "ISP2"
    return c


class TestModel(unittest.TestCase):
    def assertInvalid(self, cfg, text):
        with self.assertRaises(ConfigError) as cm:
            cfg.validate()
        self.assertIn(text, str(cm.exception))

    def test_valid_with_three_dialers(self):
        c = multiwan()
        self.assertEqual(c.validate(), [])
        self.assertEqual(c.floating_route_groups(), {"0.0.0.0/0": list(DIALERS)})
        self.assertEqual(c.policy_tables(), {("dialer1", "dialer2", "dialer3"): 1,
                                             ("dialer2", "dialer1", "dialer3"): 2})
        self.assertEqual(len([r for r in c.nat_rules if r.acl == "LAN"]), 3)

    def test_floating_route_rules(self):
        c = multiwan()
        c.routes[1].distance = 1
        self.assertInvalid(c, "need different distances")
        c = multiwan()
        c.routes.append(StaticRoute("0.0.0.0/0", nexthop="192.168.10.254"))
        self.assertInvalid(c, "only supported via dialer interfaces")
        c = multiwan()
        c.routes.append(StaticRoute("10.0.0.0/8", nexthop="192.168.10.254", distance=5))
        self.assertInvalid(c, "distance is only supported for routes via dialer")

    def test_policy_rules(self):
        c = multiwan()
        c.route_maps["ISP1"].entries[0].set_interfaces = ["re0.10"]
        self.assertInvalid(c, "only configured dialer interfaces")
        c = multiwan()
        c.interfaces["re0.10"].policy = "MISSING"
        self.assertInvalid(c, "route-map MISSING is not defined")


class TestRender(unittest.TestCase):
    def test_ppp_floating_routes_are_not_added_by_ppp(self):
        c = multiwan()
        c.routes.append(StaticRoute("100.64.0.0/10", interface="dialer3"))
        text = render_ppp.render(c)
        self.assertNotIn("add! default", text)
        self.assertIn(" add! 100.64.0.0/10 HISADDR", text)

    def test_hooks_plan_and_sysctl(self):
        c = multiwan()
        up, down = failover.render_hook(c, "up"), failover.render_hook(c, "down")
        for d in DIALERS:
            self.assertIn(f"{d}:\n !bg /usr/local/libexec/router-apply ppp-route {d} up\n", up)
            self.assertIn(f"{d}:\n !bg /usr/local/libexec/router-apply ppp-route {d} down PROCESSID\n", down)
        single = multiwan(("dialer1",))
        single.route_maps.clear()
        for itf in single.interfaces.values():
            itf.policy = None
        self.assertFalse(failover.needed(single))
        self.assertTrue(failover.hooks_needed(single))     # PPPoE recovery even without failover
        self.assertIn("ppp-route dialer1 down PROCESSID", failover.render_hook(single, "down"))
        self.assertEqual(failover.plan(c)["groups"], [
            {"fib": 0, "prefix": "0.0.0.0/0", "order": list(DIALERS), "sources": []},
            {"fib": 1, "prefix": "0.0.0.0/0", "order": ["dialer1", "dialer2", "dialer3"],
             "sources": ["192.168.10.0/24", "192.168.20.0/24"]},
            {"fib": 2, "prefix": "0.0.0.0/0", "order": ["dialer2", "dialer1", "dialer3"],
             "sources": ["192.168.30.0/24", "192.168.40.0/24"]},
        ])
        sysctl = failover.render_sysctl(c, 'kern.ipc.somaxconn=1024\n')
        self.assertTrue(sysctl.startswith("kern.ipc.somaxconn=1024\n"))
        self.assertIn("net.fibs=3\n", sysctl)
        c.route_maps.clear()
        for itf in c.interfaces.values():
            itf.policy = None
        self.assertEqual(failover.render_sysctl(c, sysctl), "kern.ipc.somaxconn=1024\n")

    def test_pf_policy_rules_precede_access_groups(self):
        c = multiwan()
        c.interfaces["re0.10"].acl_in = "V1020"
        pf = render_pf.render(c)
        self.assertIn("table <rcli_local> const { 192.168.10.0/24 192.168.20.0/24 192.168.30.0/24 "
                      "192.168.40.0/24 }", pf)
        self.assertIn("match in on re0.10 inet from 192.168.10.0/24 to any rtable 1", pf)
        self.assertIn("match in on re0.30 inet from 192.168.30.0/24 to any rtable 2", pf)
        self.assertIn("match in on re0.30 inet from any to <rcli_local> rtable 0", pf)
        self.assertLess(pf.index("match in on re0.10"), pf.index("pass in quick on re0.10"))
        self.assertLess(pf.index("rtable 2\nmatch in on re0.30 inet from any to <rcli_local>"), len(pf))
        for d in DIALERS:
            self.assertIn(f"nat on {d} inet from 192.168.0.0/16 to any -> ({d})", pf)


class FakeRunner:
    """ifconfig / route / pfctl as seen by failover.sync."""
    sandbox = False

    def __init__(self, up, routes):
        self.up, self.routes, self.calls = up, dict(routes), []

    def run(self, argv, mutating=True, check=True, **kw):
        self.calls.append(" ".join(argv))
        if argv[0] == "ifconfig":
            name = argv[1]
            addr = "100.64.0.9 --> 10.0.0.1" if self.up.get(name) else "192.0.2.1 --> 192.0.2.2"
            flags = "UP,POINTOPOINT,RUNNING" if self.up.get(name) else "POINTOPOINT,MULTICAST"
            return Result(0, f"{name}: flags=8051<{flags}> mtu 1492\n\tinet {addr} netmask 0xffffffff\n")
        if argv[:3] == ["route", "-n", "get"]:
            iface = self.routes.get(int(argv[4]))
            if not iface:
                return Result(1, "route: route has not been found\n")
            return Result(0, f"   route to: 0.0.0.0\ndestination: 0.0.0.0\n       mask: 0.0.0.0\n"
                             f"        fib: {argv[4]}\n  interface: {iface}\n      flags: <UP,DONE,STATIC>\n")
        if argv[:3] == ["route", "-n", "change"]:
            if int(argv[4]) not in self.routes:
                return Result(1, "route: writing to routing socket: No such process\n")
            self.routes[int(argv[4])] = argv[-1]
        elif argv[:3] == ["route", "-n", "add"]:
            self.routes[int(argv[4])] = argv[-1]
        elif argv[:3] == ["route", "-n", "delete"]:
            self.routes.pop(int(argv[4]), None)
        return Result(0, "")


class TestSync(unittest.TestCase):
    def setUp(self):
        self.plan = failover.plan(multiwan())

    def sync(self, runner, event=None):
        return failover.sync(runner, event, plan_data=self.plan, lock=False, persist=False)

    def test_initial_routes_follow_preferences(self):
        r = FakeRunner({d: True for d in DIALERS}, {})
        self.sync(r)
        self.assertEqual(r.routes, {0: "dialer1", 1: "dialer1", 2: "dialer2"})

    def test_primary_down_and_back(self):
        r = FakeRunner({d: True for d in DIALERS}, {0: "dialer1", 1: "dialer1", 2: "dialer2"})
        msgs = self.sync(r, ("dialer1", "down"))
        self.assertEqual(r.routes, {0: "dialer2", 1: "dialer2", 2: "dialer2"})
        self.assertIn("pfctl -i dialer1 -F states", r.calls)
        self.assertIn("pfctl -k 192.168.10.0/24", r.calls)
        self.assertNotIn("pfctl -k 192.168.30.0/24", r.calls)
        self.assertEqual(len(msgs), 2)
        self.assertTrue(all("was dialer1" in m for m in msgs))
        r.calls.clear()
        r.up["dialer1"] = False
        self.assertEqual(self.sync(r), [])                              # nothing changed: no log, no flush
        self.assertFalse([c for c in r.calls if c.startswith(("pfctl", "route -n change"))])
        r.calls.clear()
        self.sync(r, ("dialer1", "up"))
        self.assertEqual(r.routes, {0: "dialer1", 1: "dialer1", 2: "dialer2"})
        self.assertNotIn("pfctl -i dialer2 -F states", r.calls)       # dialer2 is still up
        self.assertIn("pfctl -k 192.168.20.0/24", r.calls)

    def test_third_dialer_and_all_down(self):
        r = FakeRunner({"dialer3": True}, {0: "dialer1", 1: "dialer1", 2: "dialer2"})
        self.sync(r)
        self.assertEqual(r.routes, {0: "dialer3", 1: "dialer3", 2: "dialer3"})
        self.sync(r, ("dialer3", "down"))
        self.assertEqual(r.routes, {})
        self.assertIn("route -n delete -fib 2 default", r.calls)

    def test_recorded_events_override_stale_interface(self):
        # After LCP echo loss the tun keeps its address and UP flag: only the hook event tells.
        tmp = tempfile.mkdtemp(prefix="rcli-fo-state-")
        try:
            with unittest.mock.patch.object(failover.paths, "DIALER_STATE", os.path.join(tmp, "state.json")):
                r = FakeRunner({d: True for d in DIALERS}, {0: "dialer1", 1: "dialer1", 2: "dialer2"})
                failover.sync(r, ("dialer1", "down"), plan_data=self.plan, lock=False)
                self.assertEqual(failover.recorded_state(), {"dialer1": "down"})
                failover.sync(r, ("dialer3", "up"), plan_data=self.plan, lock=False)
                self.assertEqual(r.routes, {0: "dialer2", 1: "dialer2", 2: "dialer2"})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestRecovery(unittest.TestCase):
    def run_recover(self, pgrep_pids, recorded):
        from routercli.backend import helper

        class R:
            calls = []

            def run(self, argv, mutating=True, check=True, **kw):
                self.calls.append(" ".join(argv))
                return Result(0, pgrep_pids if argv[0] == "pgrep" else "")

        r = R()
        with unittest.mock.patch.object(helper.time, "sleep"), \
             unittest.mock.patch.object(helper.apply, "state_lock", return_value=contextlib.nullcontext()), \
             unittest.mock.patch.object(helper.failover, "recorded_state", return_value=recorded), \
             unittest.mock.patch.object(helper.apply, "run_steps") as run_steps:
            msg = helper._recover_dialer(r, "dialer2", 4242)
        return msg, run_steps, r.calls

    def test_still_running_and_down_is_restarted(self):
        msg, run_steps, calls = self.run_recover("4242\n", {"dialer2": "down"})
        self.assertIn("restarting the PPPoE client", msg)
        steps = [" ".join(s.argv) for s in run_steps.call_args[0][1]]
        self.assertEqual(steps, ["service ppp onestop dialer2", "service ppp faststart dialer2"])

    def test_stopped_or_recovered_is_left_alone(self):
        for pids, rec in (("", {"dialer2": "down"}),            # ppp exited: intentional stop
                          ("4242\n", {"dialer2": "up"})):       # reconnected by itself
            msg, run_steps, _ = self.run_recover(pids, rec)
            self.assertIsNone(msg)
            run_steps.assert_not_called()


class TestCommitSteps(unittest.TestCase):
    def test_sync_and_cleanup_steps(self):
        steps = [" ".join(s.argv) for s in apply.live_steps(RouterConfig(), multiwan(), set())]
        self.assertIn("/usr/local/libexec/router-apply ppp-route sync", steps)
        self.assertGreater(steps.index("/usr/local/libexec/router-apply ppp-route sync"),
                           steps.index("service ppp faststart dialer3"))
        new = multiwan()
        new.route_maps.clear()
        for itf in new.interfaces.values():
            itf.policy = None
        steps = [" ".join(s.argv) for s in apply.live_steps(multiwan(), new, set())]
        self.assertIn("route -n delete -fib 1 default", steps)
        self.assertIn("route -n delete -fib 2 default", steps)
        self.assertNotIn("route -n delete -fib 0 default", steps)

    def test_ensure_fibs(self):
        class R:
            sandbox = False

            def __init__(self, current, fail=False):
                self.current, self.fail, self.calls = current, fail, []

            def run(self, argv, mutating=True, check=True, **kw):
                self.calls.append(" ".join(argv))
                if argv[1] == "-n":
                    return Result(0, f"{self.current}\n")
                if self.fail:
                    raise CommandError(argv, 1, "sysctl: net.fibs: Operation not permitted")
                return Result(0, "")

        r = R(1)
        apply.ensure_fibs(r, 3)
        self.assertIn("sysctl net.fibs=3", r.calls)
        r = R(4)
        apply.ensure_fibs(r, 3)
        self.assertEqual(r.calls, ["sysctl -n net.fibs"])
        with self.assertRaisesRegex(apply.ApplyError, "loader.conf"):
            apply.ensure_fibs(R(1, fail=True), 3)


class TestCliSandbox(unittest.TestCase):
    def setUp(self):
        self.sb = tempfile.mkdtemp(prefix="rcli-fo-")
        os.makedirs(os.path.join(self.sb, "etc"))
        open(os.path.join(self.sb, "etc/rc.conf"), "w").close()
        self.env = dict(os.environ, ROUTERCLI_SANDBOX=self.sb, ROUTERCLI_IFACES="re0 re1")
        from routercli.auth import hash_secret
        req = json.dumps({"config": {"hostname": "r1", "enable_secret": hash_secret("Secret123")}})
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "bin/router-apply"), "init"],
                             input=req, capture_output=True, text=True, env=self.env)
        self.assertIn('"ok": true', out.stdout)

    def tearDown(self):
        shutil.rmtree(self.sb, ignore_errors=True)

    def cli(self, *cmds):
        argv = [sys.executable, "-I", os.path.join(ROOT, "bin/router-cli"), "--privileged"]
        for c in cmds:
            argv += ["-c", c]
        return subprocess.run(argv, capture_output=True, text=True, env=self.env, timeout=60).stdout

    def read(self, rel):
        with open(os.path.join(self.sb, rel)) as f:
            return f.read()

    def test_configure_commit_and_show(self):
        cmds = ["configure terminal", "ip name-server 1.1.1.1"]
        for n in (1, 2, 3):
            cmds += [f"interface re1.{n}", "pppoe enable group global", f"pppoe-client dial-pool-number {n}",
                     f"interface Dialer{n}", "ip address negotiated", "ip nat outside", f"dialer pool {n}",
                     f"ppp chap hostname user{n}@isp", "ppp chap password 0 s3cret"]
        for vid in (10, 30):
            cmds += [f"interface re0.{vid}", f"ip address 192.168.{vid}.1 255.255.255.0", "ip nat inside"]
        cmds += ["exit", "access-list 1 permit 192.168.0.0 0.0.255.255",
                 "ip nat inside source list 1 interface dialer1 overload",
                 "ip nat inside source list 1 interface dialer2 overload",
                 "ip nat inside source list 1 interface dialer3 overload",
                 "ip route 0.0.0.0 0.0.0.0 dialer1", "ip route 0.0.0.0 0.0.0.0 dialer2 250",
                 "ip route 0.0.0.0 0.0.0.0 dialer3 251",
                 "ip access-list extended V10", "permit ip 192.168.10.0 0.0.0.255 any", "exit",
                 "ip access-list extended V30", "permit ip 192.168.30.0 0.0.0.255 any", "exit",
                 "route-map ISP1-FIRST permit 10", "match ip address V10", "set interface Dialer1 dialer2 dialer3",
                 "route-map ISP2-FIRST permit 10", "match ip address V30", "set interface dialer2 dialer1 dialer3",
                 "interface re0.10", "ip policy route-map ISP1-FIRST",
                 "interface re0.30", "ip policy route-map ISP2-FIRST", "commit", "end"]
        out = self.cli(*cmds)
        self.assertNotIn("%", out)
        run = self.cli("show running-config")
        for line in ("ip route 0.0.0.0 0.0.0.0 dialer1\n", "ip route 0.0.0.0 0.0.0.0 dialer2 250\n",
                     "ip route 0.0.0.0 0.0.0.0 dialer3 251\n", " ip policy route-map ISP1-FIRST\n",
                     "route-map ISP1-FIRST permit 10\n match ip address V10\n set interface dialer1 dialer2 dialer3\n",
                     "ip nat inside source list 1 interface dialer3 overload\n"):
            self.assertIn(line, run)
        self.assertIn("re0.30         ISP2-FIRST", self.cli("show ip policy"))
        self.assertIn("    interface dialer2 dialer1 dialer3", self.cli("show route-map ISP2-FIRST"))
        self.assertIn("match in on re0.10 inet from 192.168.10.0/24 to any rtable 1", self.read("etc/pf.conf"))
        self.assertIn("dialer3:\n !bg /usr/local/libexec/router-apply ppp-route dialer3 down",
                      self.read("etc/ppp/ppp.linkdown"))
        self.assertIn("net.fibs=3", self.read("etc/sysctl.conf"))
        self.assertIn("ppp-route sync", self.read("var/db/router-cli/sandbox-commands.log"))
        out = self.cli("configure terminal", "ip route 10.0.0.0 255.0.0.0 192.168.10.254 5", "end")
        self.assertIn("distance is only supported for routes via dialer", out)


if __name__ == "__main__":
    unittest.main()
