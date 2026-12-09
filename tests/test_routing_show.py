"""Cisco IOS-style rendering of routing tables and FRR protocol state."""

import subprocess
import unittest
from unittest.mock import patch

from routercli.backend import helper
from routercli.backend.system import Runner
from routercli.cli import routing_show as RS
from routercli.config.model import Bgp, Ospf, Rip


def _route(protocol, prefix, **kw):
    nexthop = kw.pop("nexthops", None) or [{"directlyConnected": True, "interfaceName": kw.pop("ifname", "hn1"),
                                            "active": True}]
    return {prefix: [dict({"protocol": protocol, "selected": True, "distance": 0, "metric": 0,
                           "uptime": "00:04:26", "nexthops": nexthop}, **kw)]}


FRR_ROUTES = {
    **_route("connected", "192.168.10.0/24", ifname="hn0.10"),
    **_route("local", "192.168.10.1/32", ifname="hn0.10"),
    **_route("rip", "192.168.20.0/24", distance=120, metric=2,
             nexthops=[{"ip": "192.168.100.100", "interfaceName": "hn1", "active": True}]),
    **_route("connected", "192.168.100.0/24"),
    **_route("local", "192.168.100.101/32"),
    **_route("local", "127.0.0.1/32", ifname="lo0"),
}

RIP_TEXT = """\
     Network            Next Hop         Metric From            Tag Time
C(i) 192.168.10.0/24    0.0.0.0               1 self              0
R(n) 192.168.20.0/24    192.168.100.100       2 192.168.100.100   0 02:48
C(i) 192.168.100.0/24   0.0.0.0               1 self              0
"""

RIP_STATUS = """\
Routing Protocol is "rip"
  Sending updates every 30 seconds with +/-50%, next due in 19 seconds
  Timeout after 180 seconds, garbage collect after 120 seconds
  Outgoing update filter list for all interface is not set
  Incoming update filter list for all interface is not set
  Default redistribution metric is 1
  Redistributing: kernel
  Default version control: send version 2, receive version 2 
    Interface        Send  Recv   Key-chain
    hn0.10           2     2      
    hn1              2     2      
  Routing for Networks:
    192.168.10.0/24
    192.168.100.0/24
  Passive Interface(s):
    hn0.10
  Routing Information Sources:
    Gateway          BadPackets BadRoutes  Distance Last Update
    192.168.100.100           0         0       120    00:00:12
  Distance: (default is 120)
"""


class TestRouteTable(unittest.TestCase):
    def test_frr_routes_are_grouped_like_ios(self):
        lines = RS.render_route_table(RS.routes_from_frr(FRR_ROUTES))
        self.assertEqual(lines[len(RS.ROUTE_CODES):], [
            "",
            "Gateway of last resort is not set",
            "",
            "      192.168.10.0/24 is variably subnetted, 2 subnets, 2 masks",
            "C        192.168.10.0/24 is directly connected, hn0.10",
            "L        192.168.10.1/32 is directly connected, hn0.10",
            "R     192.168.20.0/24 [120/2] via 192.168.100.100, 00:04:26, hn1",
            "      192.168.100.0/24 is variably subnetted, 2 subnets, 2 masks",
            "C        192.168.100.0/24 is directly connected, hn1",
            "L        192.168.100.101/32 is directly connected, hn1",
        ])

    def test_default_ospf_external_and_ecmp_routes(self):
        routes = {
            **_route("kernel", "0.0.0.0/0", nexthops=[{"ip": "10.0.0.1", "interfaceName": "em0", "active": True}]),
            **_route("ospf", "10.1.1.0/24", distance=110, metric=20,
                     nexthops=[{"ip": "10.0.12.2", "interfaceName": "em1", "active": True},
                               {"ip": "10.0.13.3", "interfaceName": "em2", "active": True}]),
            **_route("bgp", "172.16.0.0/16", distance=20,
                     nexthops=[{"ip": "10.0.12.2", "interfaceName": "em1", "active": True}]),
        }
        lines = RS.render_route_table(RS.routes_from_frr(routes, {"10.1.1.0/24": {"routeType": "N E2"}}))
        self.assertIn("Gateway of last resort is 10.0.0.1 to network 0.0.0.0", lines)
        self.assertIn("S*    0.0.0.0/0 [1/0] via 10.0.0.1", lines)
        self.assertIn("      10.0.0.0/24 is subnetted, 1 subnets", lines)
        self.assertIn("O E2     10.1.1.0/24 [110/20] via 10.0.12.2, 00:04:26, em1", lines)
        self.assertIn("                     [110/20] via 10.0.13.3, 00:04:26, em2", lines)
        self.assertIn("B     172.16.0.0/16 [20/0] via 10.0.12.2, 00:04:26", lines)

    def test_protocol_filter_keeps_gateway_of_last_resort(self):
        routes = RS.routes_from_frr({
            **_route("kernel", "0.0.0.0/0", nexthops=[{"ip": "10.0.0.1", "active": True}]), **FRR_ROUTES})
        lines = RS.render_route_table(routes, RS.ROUTE_FILTERS["rip"])
        self.assertIn("Gateway of last resort is 10.0.0.1 to network 0.0.0.0", lines)
        self.assertEqual([l for l in lines if l and l[0] in "CLSR" and not l.startswith("Codes")],
                         ["R     192.168.20.0/24 [120/2] via 192.168.100.100, 00:04:26, hn1"])

    def test_kernel_table_without_frr(self):
        entries = [
            {"destination": "default", "gateway": "10.0.0.1", "flags": "UGS", "interface-name": "em0"},
            {"destination": "127.0.0.1", "gateway": "link#1", "flags": "UH", "interface-name": "lo0"},
            {"destination": "192.168.10.0/24", "gateway": "link#5", "flags": "U", "interface-name": "hn0.10"},
            {"destination": "192.168.10.1", "gateway": "link#1", "flags": "UHS", "interface-name": "lo0"},
            {"destination": "10.9.0.0/16", "gateway": "127.0.0.1", "flags": "UGSB", "interface-name": "lo0"},
        ]
        data = {"statistics": {"route-information": {"route-table": {"rt-family": [
            {"address-family": "Internet", "rt-entry": entries}]}}}}
        lines = RS.render_route_table(RS.routes_from_netstat(data))
        self.assertIn("S*    0.0.0.0/0 [1/0] via 10.0.0.1", lines)
        self.assertIn("      10.0.0.0/16 is subnetted, 1 subnets", lines)
        self.assertIn("S        10.9.0.0/16 is directly connected, Null0", lines)
        self.assertIn("L        192.168.10.1/32 is directly connected, hn0.10", lines)
        self.assertFalse(any("127.0.0.1" in l for l in lines))


class TestRip(unittest.TestCase):
    def test_status_and_database(self):
        status = RS.parse_rip_status(RIP_STATUS)
        self.assertEqual(RS.render_rip_protocols(status, Rip()), [
            'Routing Protocol is "rip"',
            "  Outgoing update filter list for all interfaces is not set",
            "  Incoming update filter list for all interfaces is not set",
            "  Sending updates every 30 seconds, next due in 19 seconds",
            "  Invalid after 180 seconds, hold down 0, flushed after 300",
            "  Redistributing: rip, static",
            "  Default version control: send version 2, receive version 2",
            "    Interface             Send  Recv  Triggered RIP  Key-chain",
            "    hn0.10                2     2",
            "    hn1                   2     2",
            "  Automatic network summarization is not in effect",
            "  Routing for Networks:",
            "    192.168.10.0",
            "    192.168.100.0",
            "  Passive Interface(s):",
            "    hn0.10",
            "  Routing Information Sources:",
            "    Gateway         Distance      Last Update",
            "    192.168.100.100      120      00:00:12",
            "  Distance: (default is 120)",
        ])
        self.assertEqual(RS.render_rip_database(RIP_TEXT, status, FRR_ROUTES), [
            "192.168.10.0/24    directly connected, hn0.10",
            "192.168.20.0/24",
            "    [2] via 192.168.100.100, 00:00:12, hn1",
            "192.168.100.0/24    directly connected, hn1",
        ])


class TestOspfAndBgp(unittest.TestCase):
    def test_ospf_neighbors(self):
        data = {"neighbors": {"2.2.2.2": [{"nbrState": "Full/DR", "nbrPriority": 1,
                                           "routerDeadIntervalTimerDueMsec": 35400,
                                           "ifaceAddress": "10.0.12.2", "ifaceName": "em1:10.0.12.1"}],
                              "3.3.3.3": [{"nbrState": "Full/DROther", "nbrPriority": 0,
                                           "routerDeadIntervalTimerDueMsec": "inactive",
                                           "ifaceAddress": "10.0.13.3", "ifaceName": "em2:10.0.13.1"}]}}
        self.assertEqual(RS.render_ospf_neighbors(data), [
            "",
            "Neighbor ID     Pri   State           Dead Time   Address         Interface",
            "2.2.2.2           1   FULL/DR         00:00:35    10.0.12.2       em1",
            "3.3.3.3           0   FULL/DROTHER    -           10.0.13.3       em2",
        ])

    def test_ospf_database_uses_decimal_area(self):
        data = {"routerId": "1.1.1.1", "areas": {"0.0.0.0": {"routerLinkStates": [
            {"lsId": "1.1.1.1", "advertisedRouter": "1.1.1.1", "lsaAge": 54, "sequenceNumber": "80000004",
             "checksum": "2e5e", "numOfRouterLinks": 1}]}}}
        self.assertEqual(RS.render_ospf_database(data, 1, True), [
            "",
            "            OSPF Router with ID (1.1.1.1) (Process ID 1)",
            "",
            "                Router Link States (Area 0)",
            "",
            "Link ID         ADV Router      Age         Seq#       Checksum Link count",
            "1.1.1.1         1.1.1.1         54          0x80000004 0x002E5E 1",
        ])

    def test_ospf_protocols_shows_wildcard_networks(self):
        ospf = Ospf(router_id="1.1.1.1", networks=[{"prefix": "10.0.12.0/24", "area": "0"}], passive=["em0"])
        lines = RS.render_ospf_protocols(ospf, {"routerId": "1.1.1.1", "areas": {"0.0.0.0": {}}}, None, True)
        self.assertIn("    10.0.12.0 0.0.0.255 area 0", lines)
        self.assertIn("  Number of areas in this router is 1. 1 normal 0 stub 0 nssa", lines)
        self.assertIn("    em0", lines)

    def test_bgp_summary_and_table(self):
        bgp = Bgp(asn=65001, neighbors={"10.0.12.2": {"remote_as": 65002}, "10.0.13.3": {"remote_as": 65003}})
        summary = {"ipv4Unicast": {"routerId": "1.1.1.1", "as": 65001, "tableVersion": 3, "ribCount": 2,
                                   "ribMemory": 368, "peers": {
                                       "10.0.12.2": {"remoteAs": 65002, "msgRcvd": 5, "msgSent": 6, "tableVersion": 3,
                                                     "inq": 0, "outq": 0, "peerUptime": "00:02:10",
                                                     "pfxRcd": 1, "state": "Established"},
                                       "10.0.13.3": {"remoteAs": 65003, "peerUptime": "never", "state": "Active"}}}}
        self.assertEqual(RS.render_bgp_summary(summary, bgp)[-3:], [
            "Neighbor        V           AS MsgRcvd MsgSent   TblVer  InQ OutQ Up/Down  State/PfxRcd",
            "10.0.12.2       4        65002       5       6        3    0    0 00:02:10        1",
            "10.0.13.3       4        65003       0       0        0    0    0 never    Active",
        ])
        table = {"tableVersion": 3, "routerId": "1.1.1.1", "routes": {
            "192.168.1.0/24": [{"valid": True, "bestpath": True, "pathFrom": "external", "metric": 0,
                                "weight": 32768, "path": "", "origin": "IGP", "nexthops": [{"ip": "0.0.0.0"}]}],
            "10.100.100.100/32": [{"valid": True, "bestpath": True, "pathFrom": "internal", "locPrf": 100,
                                   "weight": 0, "path": "65002", "origin": "incomplete",
                                   "nexthops": [{"ip": "10.0.12.2"}]}]}}
        self.assertEqual(RS.render_bgp_table(table, bgp)[-3:], [
            " *>i 10.100.100.100/32",
            "                      10.0.12.2                     100      0 65002 ?",
            " *>  192.168.1.0      0.0.0.0                  0         32768 i",
        ])


class TestFrrQueries(unittest.TestCase):
    def test_frr_log_lines_are_not_returned(self):
        noise = ("2026/11/28 15:01:17 [H0DHT-S9KF2][EC 100663299] setsockopt_so_recvbuf: "
                 "fd 3: SO_RCVBUF set to 4194304 (requested 16777216)\n")
        done = subprocess.CompletedProcess(["vtysh"], 0, stdout=noise + "{}\n", stderr=noise)
        with patch("routercli.backend.system.subprocess.run", return_value=done):
            self.assertEqual(Runner(sandbox=False).run(["vtysh", "-c", "show ip route json"],
                                                       include_stderr=False).output, "{}\n")
            self.assertEqual(Runner(sandbox=False).run(["vtysh", "-c", "x"]).output, "{}\n")

    def test_unknown_query_is_rejected(self):
        self.assertFalse(helper.cmd_frr(["route", "show running-config"])["ok"])


if __name__ == "__main__":
    unittest.main()
