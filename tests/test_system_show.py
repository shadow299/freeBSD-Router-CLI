"""Cisco-style rendering of FreeBSD system state (routercli/cli/system_show.py).

    python3 -m unittest tests.test_system_show -v
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from routercli.backend import render_ppp                                    # noqa: E402
from routercli.cli import system_show as SS                                 # noqa: E402
from routercli.config.model import Interface                                # noqa: E402

IFCONFIG = """\
re0: flags=1008843<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST,LOWER_UP> metric 0 mtu 1500
\tdescription: LAN
\toptions=8209b<RXCSUM,TXCSUM,VLAN_MTU,VLAN_HWTAGGING,VLAN_HWCSUM,WOL_MAGIC,LINKSTATE>
\tether 00:15:5d:01:02:03
\tinet 192.168.1.1 netmask 0xffffff00 broadcast 192.168.1.255
\tinet 192.168.2.1 netmask 0xffffff00 broadcast 192.168.2.255
\tinet6 fe80::215:5dff:fe01:203%re0 prefixlen 64 scopeid 0x1
\tinet6 2001:db8:1::1 prefixlen 64
\tmedia: Ethernet autoselect (1000baseT <full-duplex>)
\tstatus: active
re1: flags=8802<BROADCAST,SIMPLEX,MULTICAST> metric 0 mtu 1500
\tether 00:15:5d:01:02:04
\tmedia: Ethernet autoselect
\tstatus: no carrier
re0.10: flags=1008843<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST,LOWER_UP> metric 0 mtu 1500
\tether 00:15:5d:01:02:03
\tinet 192.168.10.1 netmask 0xffffff00 broadcast 192.168.10.255
\tgroups: vlan
\tvlan: 10 vlanproto: 802.1q vlanpcp: 0 parent interface: re0
\tmedia: Ethernet autoselect (1000baseT <full-duplex>)
\tstatus: active
dialer1: flags=1008051<UP,POINTOPOINT,RUNNING,MULTICAST,LOWER_UP> metric 0 mtu 1492
\tinet 100.64.1.2 --> 100.64.0.1 netmask 0xffffffff
"""


class TestInterfaces(unittest.TestCase):
    def render(self, text=IFCONFIG, counters=None, ifaces=None):
        ifaces = ifaces or {"dialer1": Interface("dialer1", negotiated=True, dialer_pool=1)}
        return SS.render_interfaces(SS.parse_ifconfig(text), counters or {}, ifaces)

    def test_ethernet(self):
        counters = SS.if_counters({"statistics": {"interface": [
            {"name": "re0", "network": "<Link#1>", "received-packets": 120, "received-errors": 0,
             "received-bytes": 9000, "sent-packets": 80, "send-errors": 1, "sent-bytes": 7000, "collisions": 0},
            {"name": "re0", "network": "192.168.1.0/24", "received-packets": 5}]}})
        out = self.render(counters=counters)
        self.assertEqual(out[:11], [
            "re0 is up, line protocol is up",
            "  Hardware is Ethernet, address is 0015.5d01.0203 (bia 0015.5d01.0203)",
            "  Description: LAN",
            "  Internet address is 192.168.1.1/24",
            "  Secondary address 192.168.2.1/24",
            "  IPv6 address(es):",
            "    2001:DB8:1::1/64",
            "  MTU 1500 bytes, BW 1000000 Kbit/sec",
            "  Encapsulation ARPA, loopback not set",
            "  Full-duplex, 1000Mb/s, media type is 1000baseT",
            "     120 packets input, 9000 bytes",
        ])
        self.assertIn("     1 output errors, 0 collisions", out)
        self.assertIn("re1 is administratively down, line protocol is down", out)

    def test_vlan_and_dialer(self):
        out = self.render()
        self.assertIn("  Encapsulation 802.1Q Virtual LAN, Vlan ID 10, parent re0", out)
        i = out.index("dialer1 is up, line protocol is up")
        self.assertEqual(out[i + 1:i + 3], ["  Hardware is Unknown", "  Internet address is 100.64.1.2/32"])
        self.assertIn("  Peer address is 100.64.0.1", out)

    def test_dialing_dialer_is_down(self):
        text = ("dialer1: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST> metric 0 mtu 1492\n"
                f"\tinet {render_ppp.PLACEHOLDER_LOCAL} --> 10.0.0.2 netmask 0xffffffff\n")
        out = self.render(text)
        self.assertEqual(out[0], "dialer1 is up, line protocol is down")
        self.assertFalse(any("Internet address" in line for line in out))


class TestArp(unittest.TestCase):
    def test_render(self):
        data = {"arp": {"arp-cache": [
            {"hostname": "?", "ip-address": "192.168.1.20", "mac-address": "aa:bb:cc:dd:ee:ff",
             "interface": "re0", "expires": 1020, "type": "ethernet"},
            {"hostname": "?", "ip-address": "192.168.1.1", "mac-address": "00:15:5d:01:02:03",
             "interface": "re0", "permanent": True, "type": "ethernet"},
            {"hostname": "?", "ip-address": "192.168.1.99", "incomplete": True, "interface": "re0"}]}}
        self.assertEqual(SS.render_arp(data), [
            "Protocol  Address          Age (min)  Hardware Addr   Type   Interface",
            "Internet  192.168.1.1             -   0015.5d01.0203  ARPA   re0",
            "Internet  192.168.1.20            3   aabb.ccdd.eeff  ARPA   re0",
            "Internet  192.168.1.99            0   Incomplete      ARPA   re0",
        ])


class TestNtp(unittest.TestCase):
    def test_render(self):
        text = """\
     remote           refid      st t when poll reach   delay   offset  jitter
==============================================================================
 0.freebsd.pool. .POOL.          16 p    -   64    0    0.000   +0.000   0.000
*203.0.113.5     .GPS.            1 u   36   64  377    1.234   -0.123   0.456
+198.51.100.7    203.0.113.5      2 u   12   64  377    2.500   +0.200   0.300
"""
        out = SS.render_ntp(text, {"203.0.113.5"})
        self.assertEqual(out[0], "  address         ref clock       st   when   poll reach  delay  offset   disp")
        self.assertEqual(out[1], "*~203.0.113.5     .GPS.            1     36     64   377  1.234  -0.123  0.456")
        self.assertTrue(out[2].startswith("+ 198.51.100.7    203.0.113.5"))
        self.assertEqual(len(out), 4)
        self.assertIsNone(SS.render_ntp("ntpq: read: Connection refused\n", set()))


class TestIpv6Route(unittest.TestCase):
    def test_netstat(self):
        def e(dest, gw, flags, ifname):
            return {"destination": dest, "gateway": gw, "flags": flags, "interface-name": ifname}
        data = {"statistics": {"route-information": {"route-table": {"rt-family": [
            {"address-family": "Internet", "rt-entry": [e("default", "203.0.113.1", "UGS", "re1")]},
            {"address-family": "Internet6", "rt-entry": [
                e("::/96", "::1", "URS", "lo0"),
                e("default", "2001:db8:ffff::1", "UGS", "re1"),
                e("::1", "link#3", "UHS", "lo0"),
                e("2001:db8:1::/64", "link#1", "U", "re0"),
                e("2001:db8:1::1", "link#1", "UHS", "lo0"),
                e("2001:db8:99::/48", "::1", "UGSB", "lo0"),
                e("fe80::%re0/64", "link#1", "U", "re0"),
                e("ff02::/16", "::1", "URS", "lo0")]}]}}}}
        self.assertEqual(SS.render_ipv6_route_table(SS.routes6_from_netstat(data))[4:], [
            "S   ::/0 [1/0]",
            "     via 2001:DB8:FFFF::1",
            "C   2001:DB8:1::/64 [0/0]",
            "     via re0, directly connected",
            "L   2001:DB8:1::1/128 [0/0]",
            "     via re0, receive",
            "S   2001:DB8:99::/48 [1/0]",
            "     via Null0, directly connected",
        ])

    def test_frr(self):
        data = {"2001:db8:99::/48": [{"protocol": "bgp", "selected": True, "distance": 20, "metric": 0,
                                      "nexthops": [{"ip": "fe80::1", "interfaceName": "re1", "active": True}]}],
                "fe80::/64": [{"protocol": "connected", "selected": True, "nexthops": []}]}
        self.assertEqual(SS.render_ipv6_route_table(SS.routes6_from_frr(data))[0],
                         "IPv6 Routing Table - default - 1 entries")
        self.assertEqual(SS.render_ipv6_route_table(SS.routes6_from_frr(data))[4:],
                         ["B   2001:DB8:99::/48 [20/0]", "     via FE80::1, re1"])


if __name__ == "__main__":
    unittest.main()
