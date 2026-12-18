"""Configuration command handlers (routing, DHCP) and the FRR / running-config text they produce.

    python3 -m unittest tests.test_config_commands -v
"""
import os
import sys
import unittest
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from routercli.backend import render_frr                                    # noqa: E402
from routercli.cli import modes as M                                        # noqa: E402
from routercli.cli.commands import dhcp_cmds, routing_cmds                  # noqa: E402
from routercli.config import showrun                                        # noqa: E402
from routercli.config.model import DhcpPool, Ospf, Rip, RouterConfig        # noqa: E402


class Refused(Exception):
    pass


def session(cfg, mode, context=None):
    def error(msg):
        raise Refused(msg)
    return SimpleNamespace(cfg=cfg, mode=mode, context=context, error=error)


def frr_block(text, head):
    lines = text.splitlines()
    start = lines.index(head)
    return lines[start:lines.index("!", start)]


class TestStaticBind(unittest.TestCase):
    def setUp(self):
        self.cfg = RouterConfig()
        self.cfg.dhcp_pools["LAN"] = DhcpPool("LAN", bindings=[
            {"mac": "00:11:22:33:44:55", "ip": "192.168.1.20", "hostname": "nas"},
            {"mac": "00:11:22:33:44:66", "ip": "192.168.1.21"}])
        self.s = session(self.cfg, M.DHCP, "LAN")

    def test_rejected_change_keeps_existing_reservation(self):
        before = [dict(b) for b in self.cfg.dhcp_pools["LAN"].bindings]
        with self.assertRaises(Refused):
            dhcp_cmds.static_bind(self.s, {"mac": "00:11:22:33:44:55", "addr": "192.168.1.21"}, False)
        with self.assertRaises(Refused):
            dhcp_cmds.static_bind(self.s, {"mac": "00:11:22:33:44:55", "addr": "192.168.1.30",
                                           "hostname": "-bad-"}, False)
        self.assertEqual(self.cfg.dhcp_pools["LAN"].bindings, before)

    def test_rebind_same_mac_replaces(self):
        dhcp_cmds.static_bind(self.s, {"mac": "00:11:22:33:44:55", "addr": "192.168.1.30"}, False)
        self.assertEqual([b["ip"] for b in self.cfg.dhcp_pools["LAN"].bindings], ["192.168.1.21", "192.168.1.30"])


class TestOspf(unittest.TestCase):
    def setUp(self):
        self.cfg = RouterConfig(ospf=Ospf())
        self.s = session(self.cfg, M.OSPF)

    def net(self, area, neg=False):
        routing_cmds.ospf_network(self.s, {"net": "10.0.12.0", "wild": 30, "area": area}, neg)

    def test_area_formats_are_the_same_area(self):
        self.net("0")
        self.net("0.0.0.0")                     # same area: accepted, not duplicated
        self.assertEqual(self.cfg.ospf.networks, [{"prefix": "10.0.12.0/30", "area": "0"}])
        with self.assertRaises(Refused):
            self.net("1")
        self.net("0.0.0.0", neg=True)
        self.assertEqual(self.cfg.ospf.networks, [])

    def test_passive_default_with_exception(self):
        routing_cmds.passive(self.s, {"ifname": "re1"}, False)
        routing_cmds.passive(self.s, {"default": True}, False)
        routing_cmds.passive(self.s, {"ifname": "re0"}, True)       # no passive-interface re0
        o = self.cfg.ospf
        self.assertEqual((o.passive_default, o.passive, o.non_passive), (True, [], ["re0"]))
        frr = render_frr.render(self.cfg)
        self.assertEqual(frr_block(frr, "interface re0"), ["interface re0", " no ip ospf passive"])
        self.assertIn(" passive-interface default", frr_block(frr, "router ospf"))
        self.assertNotIn("passive-interface re", frr)
        self.assertIn(" passive-interface default\n no passive-interface re0\n", showrun.render(self.cfg))
        routing_cmds.passive(self.s, {"ifname": "re0"}, False)      # passive again
        self.assertEqual(o.non_passive, [])

    def test_passive_interface_uses_interface_command(self):
        routing_cmds.passive(self.s, {"ifname": "re1"}, False)
        frr = render_frr.render(self.cfg)
        self.assertEqual(frr_block(frr, "interface re1"), ["interface re1", " ip ospf passive"])
        self.assertLess(frr.index("interface re1"), frr.index("router ospf"))


class TestRip(unittest.TestCase):
    def setUp(self):
        self.cfg = RouterConfig(rip=Rip(networks=["10.0.0.0/8"]))
        self.s = session(self.cfg, M.RIP)

    def test_passive_default_with_exception(self):
        routing_cmds.passive(self.s, {"default": True}, False)
        routing_cmds.passive(self.s, {"ifname": "re0"}, True)
        self.cfg.validate()
        self.assertEqual(frr_block(render_frr.render(self.cfg), "router rip")[-2:],
                         [" passive-interface default", " no passive-interface re0"])
        routing_cmds.passive(self.s, {"default": True}, True)
        self.assertEqual((self.cfg.rip.passive_default, self.cfg.rip.non_passive), (False, []))

    def test_redistribute_metric(self):
        routing_cmds.rip_redist(self.s, {"src": "static", "m": 2}, False)
        self.cfg.validate()
        self.assertIn(" redistribute kernel metric 2", frr_block(render_frr.render(self.cfg), "router rip"))
        self.assertIn(" redistribute static metric 2\n", showrun.render(self.cfg))
        self.assertEqual(RouterConfig.from_dict(self.cfg.to_dict()).rip.redistribute_metric, {"static": 2})
        routing_cmds.rip_redist(self.s, {"src": "static"}, False)
        self.assertIn(" redistribute static\n", showrun.render(self.cfg))
        routing_cmds.rip_redist(self.s, {"src": "static", "m": 5}, False)
        routing_cmds.rip_redist(self.s, {"src": "static", "m": 5}, True)
        self.assertEqual((self.cfg.rip.redistribute, self.cfg.rip.redistribute_metric), ([], {}))


if __name__ == "__main__":
    unittest.main()
