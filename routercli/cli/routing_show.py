"""Cisco IOS-style rendering of the routing table and the FRR routing protocols.

FRR state is read as JSON where FRR provides it; RIP only has text output, which is
parsed. Every renderer returns a list of output lines.
"""

import ipaddress
import re
from dataclasses import dataclass, field
from typing import Optional

LOOPBACK = ipaddress.IPv4Network("127.0.0.0/8")

ROUTE_CODES = [
    "Codes: L - local, C - connected, S - static, R - RIP, B - BGP",
    "       O - OSPF, IA - OSPF inter area",
    "       E1 - OSPF external type 1, E2 - OSPF external type 2",
    "       i - IS-IS, * - candidate default",
]

ROUTE_FILTERS = {"connected": {"C", "L"}, "static": {"S"}, "rip": {"R"}, "ospf": {"O"}, "bgp": {"B"}}

_FRR_PROTO = {"connected": "C", "local": "L", "static": "S", "kernel": "S", "rip": "R", "ospf": "O",
              "bgp": "B", "isis": "i", "eigrp": "D"}
_OSPF_ROUTE_TYPE = {"N": "O", "N IA": "O IA", "N E1": "O E1", "N E2": "O E2"}
_REDIST = {"kernel": "static"}


@dataclass
class NextHop:
    gateway: Optional[str] = None
    interface: Optional[str] = None


@dataclass
class Route:
    prefix: ipaddress.IPv4Network
    code: str
    distance: int = 0
    metric: int = 0
    nexthops: list = field(default_factory=list)
    uptime: Optional[str] = None


def hms(seconds) -> str:
    seconds = max(0, int(seconds))
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    if days >= 7:
        return f"{days // 7}w{days % 7}d"
    if days:
        return f"{days}d{hours:02d}h"
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def _classful(net: ipaddress.IPv4Network) -> Optional[ipaddress.IPv4Network]:
    first = int(net.network_address) >> 24
    if first < 128:
        length = 8
    elif first < 192:
        length = 16
    elif first < 224:
        length = 24
    else:
        return None
    return ipaddress.IPv4Network((int(net.network_address) >> (32 - length) << (32 - length), length))


def _network(prefix: str) -> Optional[ipaddress.IPv4Network]:
    try:
        net = ipaddress.IPv4Network(prefix, strict=False)
    except ValueError:
        return None
    return None if net.subnet_of(LOOPBACK) else net


# ---------------------------------------------------------------------------
# show ip route
# ---------------------------------------------------------------------------

def routes_from_frr(route_json: dict, ospf_routes: Optional[dict] = None) -> list:
    routes = []
    for key, entries in (route_json or {}).items():
        net = _network(key)
        if net is None:
            continue
        for entry in entries:
            if not entry.get("selected"):
                continue
            proto = entry.get("protocol", "")
            code = _FRR_PROTO.get(proto, proto[:1].upper() or "?")
            if proto == "ospf" and ospf_routes:
                code = _OSPF_ROUTE_TYPE.get(str((ospf_routes.get(key) or {}).get("routeType", "N")).strip(), "O")
            # router-cli installs its static routes in the kernel, so FRR reports them as kernel routes.
            distance = 1 if proto == "kernel" else int(entry.get("distance", 0))
            nexthops = []
            for nh in entry.get("nexthops", []):
                if nh.get("active") is False:
                    continue
                if nh.get("unreachable"):
                    nexthops.append(NextHop(None, "Null0"))
                else:
                    nexthops.append(NextHop(nh.get("ip"), nh.get("interfaceName")))
            uptime = entry.get("uptime") if code[0] not in "CLS" else None
            routes.append(Route(net, code, distance, int(entry.get("metric", 0)), nexthops, uptime))
    return routes


def routes_from_netstat(data: dict) -> list:
    """Routes from FreeBSD 'netstat --libxo json -rn -f inet' (used when FRR is not running)."""
    families = data["statistics"]["route-information"]["route-table"]["rt-family"]
    entries = [e for fam in families if fam.get("address-family") == "Internet" for e in fam.get("rt-entry", [])]
    routes, local_hosts = [], []
    for e in entries:
        dest = e.get("destination", "")
        net = _network("0.0.0.0/0" if dest == "default" else dest)
        if net is None:
            continue
        gateway, flags, ifname = e.get("gateway", ""), e.get("flags", ""), e.get("interface-name")
        if "B" in flags or "R" in flags:
            routes.append(Route(net, "S", 1, 0, [NextHop(None, "Null0")]))
        elif gateway.startswith("link#"):
            if "H" in flags and ifname == "lo0":
                local_hosts.append(net)
            else:
                routes.append(Route(net, "S" if "S" in flags else "C", 1 if "S" in flags else 0, 0,
                                    [NextHop(None, ifname)]))
        elif "G" in flags:
            routes.append(Route(net, "S", 1, 0, [NextHop(gateway, None)]))
    connected = [r for r in routes if r.code == "C"]
    for host in local_hosts:
        owner = next((r for r in connected if host.subnet_of(r.prefix)), None)
        routes.append(Route(host, "L", 0, 0, [NextHop(None, owner.nexthops[0].interface if owner else "lo0")]))
    return routes


def _route_lines(route: Route, width: int) -> list:
    code = route.code
    if route.prefix.prefixlen == 0:
        head, _, tail = code.partition(" ")
        code = f"{head}*{tail}"
    lead = f"{code:<{width}}{route.prefix}"
    hops = route.nexthops or [NextHop()]
    if all(nh.gateway is None for nh in hops):
        return [f"{lead} is directly connected, {nh.interface or 'unknown'}" for nh in hops]
    lines = []
    for i, nh in enumerate(hops):
        text = ", ".join(x for x in (f"via {nh.gateway}" if nh.gateway else None, route.uptime,
                                     nh.interface if route.code[0] not in "BS" or not nh.gateway else None) if x)
        lines.append(f"{lead if i == 0 else ' ' * len(lead)} [{route.distance}/{route.metric}] {text}")
    return lines


def render_route_table(routes: list, only: Optional[set] = None) -> list:
    lines = ROUTE_CODES + [""]
    default = next((r for r in routes if r.prefix.prefixlen == 0), None)
    if default:
        gateway = next((nh.gateway for nh in default.nexthops if nh.gateway), "0.0.0.0")
        lines.append(f"Gateway of last resort is {gateway} to network 0.0.0.0")
    else:
        lines.append("Gateway of last resort is not set")
    lines.append("")

    shown = [r for r in routes if only is None or r.code[0] in only]
    groups = {}
    for r in shown:
        cls = _classful(r.prefix)
        key = cls if cls is not None and r.prefix.prefixlen >= cls.prefixlen else r.prefix
        groups.setdefault(key, []).append(r)
    for key in sorted(groups, key=lambda n: (int(n.network_address), n.prefixlen)):
        members = sorted(groups[key], key=lambda r: (int(r.prefix.network_address), r.prefix.prefixlen))
        if len(members) == 1 and members[0].prefix == key:
            lines += _route_lines(members[0], 6)
            continue
        subnets = {r.prefix for r in members}
        masks = sorted({r.prefix.prefixlen for r in members})
        if len(masks) == 1:
            lines.append(f"      {key.network_address}/{masks[0]} is subnetted, {len(subnets)} subnets")
        else:
            lines.append(f"      {key} is variably subnetted, {len(subnets)} subnets, {len(masks)} masks")
        for r in members:
            lines += _route_lines(r, 9)
    return lines


# ---------------------------------------------------------------------------
# RIP
# ---------------------------------------------------------------------------

_RIP_ROW = re.compile(r"^(?P<type>\S)\((?P<sub>\w)\)\s+(?P<net>\d+\.\d+\.\d+\.\d+/\d+)\s+"
                      r"(?P<nh>V6 Address Hidden|\S+)\s+(?P<metric>\d+)\s+"
                      r"(?P<src>self(?: \([^)]*\))?|\d+\.\d+\.\d+\.\d+)\s+(?P<tag>\d+)(?:\s+(?P<time>\d+:\d+))?\s*$")


def parse_rip_status(text: str) -> Optional[dict]:
    if 'Routing Protocol is "rip"' not in (text or ""):
        return None
    st = {"interfaces": [], "networks": [], "passive": [], "sources": [], "redistribute": []}
    section = None
    for line in text.splitlines():
        s = line.strip()
        m = re.search(r"Sending updates every (\d+) seconds.*next due in (\d+) seconds", s)
        if m:
            st["update"], st["next_due"] = int(m.group(1)), int(m.group(2))
            continue
        m = re.search(r"Timeout after (\d+) seconds, garbage collect after (\d+) seconds", s)
        if m:
            st["timeout"], st["garbage"] = int(m.group(1)), int(m.group(2))
            continue
        if s.startswith("Redistributing:"):
            st["redistribute"] = [w for w in re.split(r"[\s,]+", s.split(":", 1)[1]) if w]
            continue
        m = re.search(r"send version (\S+), receive (?:version )?(.+)$", s)
        if m:
            st["send"], st["receive"] = m.group(1), m.group(2).strip()
            continue
        m = re.match(r"Distance: \(default is (\d+)\)", s)
        if m:
            st["distance"] = int(m.group(1))
            section = None
            continue
        if s.startswith("Interface") and "Send" in s:
            section = "interfaces"
        elif s == "Routing for Networks:":
            section = "networks"
        elif s == "Passive Interface(s):":
            section = "passive"
        elif s.startswith("Gateway") and "Distance" in s:
            section = "sources"
        elif s == "Routing Information Sources:":
            section = None
        elif s and section == "interfaces":
            parts = s.split()
            st["interfaces"].append((parts[0], parts[1] if len(parts) > 1 else "", parts[2] if len(parts) > 2 else ""))
        elif s and section in ("networks", "passive"):
            st[section].append(s)
        elif s and section == "sources":
            parts = s.split()
            if len(parts) >= 5:
                st["sources"].append((parts[0], parts[3], parts[4]))
    return st


def render_rip_protocols(status: Optional[dict], rip) -> list:
    st = status or {}
    update, timeout, garbage = st.get("update", 30), st.get("timeout", 180), st.get("garbage", 120)
    due = f", next due in {st['next_due']} seconds" if "next_due" in st else ""
    if status:
        redist = [_REDIST.get(r, r) for r in st["redistribute"]]
    else:
        redist = list(rip.redistribute)
    send = st.get("send", str(rip.version))
    receive = st.get("receive", str(rip.version))
    receive = receive if receive.startswith("any") else f"version {receive}"
    lines = ['Routing Protocol is "rip"',
             "  Outgoing update filter list for all interfaces is not set",
             "  Incoming update filter list for all interfaces is not set",
             f"  Sending updates every {update} seconds{due}",
             f"  Invalid after {timeout} seconds, hold down 0, flushed after {timeout + garbage}",
             f"  Redistributing: {', '.join(['rip'] + redist)}",
             f"  Default version control: send version {send}, receive {receive}",
             "    Interface             Send  Recv  Triggered RIP  Key-chain"]
    for name, snd, rcv in st.get("interfaces", []):
        lines.append(f"    {name:<22}{snd:<6}{rcv}")
    lines += ["  Automatic network summarization is not in effect", "  Routing for Networks:"]
    networks = st.get("networks") or rip.networks
    lines += [f"    {n.split('/')[0]}" for n in networks]
    passive = st.get("passive") if status else rip.passive
    if passive:
        lines.append("  Passive Interface(s):")
        lines += [f"    {p}" for p in passive]
    lines += ["  Routing Information Sources:", "    Gateway         Distance      Last Update"]
    for gw, distance, last in st.get("sources", []):
        lines.append(f"    {gw:<16}{distance:>8}      {last}")
    lines.append(f"  Distance: (default is {st.get('distance', 120)})")
    return lines


def _interfaces_by_prefix(route_json: dict) -> dict:
    out = {}
    for key, entries in (route_json or {}).items():
        for entry in entries:
            for nh in entry.get("nexthops", []):
                if nh.get("interfaceName"):
                    out.setdefault((key, nh.get("ip")), nh["interfaceName"])
                    out.setdefault((key, None), nh["interfaceName"])
    return out


def render_rip_database(rip_text: str, status: Optional[dict], route_json: dict) -> list:
    ifaces = _interfaces_by_prefix(route_json)
    connected = []
    for key, entries in (route_json or {}).items():
        net = _network(key)
        if net and any(e.get("protocol") == "connected" for e in entries):
            connected.append((net, ifaces.get((key, None))))
    timeout = (status or {}).get("timeout", 180)
    lines, last_net = [], None
    for row in (rip_text or "").splitlines():
        m = _RIP_ROW.match(row)
        if not m:
            continue
        net, nh, metric = m.group("net"), m.group("nh"), int(m.group("metric"))
        if m.group("type") == "C":
            lines.append(f"{net}    directly connected, {ifaces.get((net, None), 'unknown')}")
            last_net = None
            continue
        if m.group("sub") != "n":
            lines.append(f"{net}    redistributed")
            last_net = None
            continue
        if net != last_net:
            lines.append(net)
            last_net = net
        iface = ifaces.get((net, nh))
        if iface is None:
            try:
                gw = ipaddress.IPv4Address(nh)
                iface = next((i for c, i in connected if gw in c), None)
            except ValueError:
                pass
        age = None
        if m.group("time") and metric < 16:
            mins, secs = (int(x) for x in m.group("time").split(":"))
            age = hms(timeout - (mins * 60 + secs))
        lines.append("    " + ", ".join(x for x in (f"[{metric}] via {nh}", age, iface) if x))
    return lines


# ---------------------------------------------------------------------------
# OSPF
# ---------------------------------------------------------------------------

_ISM_STATE = {"DR": "DR", "Backup": "BDR", "DROther": "DROTHER", "Point-To-Point": "POINT_TO_POINT",
              "Waiting": "WAITING", "Down": "DOWN", "Loopback": "LOOPBACK", "DependUpon": "DOWN"}
_NET_TYPE = {"POINTOPOINT": "POINT_TO_POINT", "NBMA": "NON_BROADCAST", "POINTOMULTIPOINT": "POINT_TO_MULTIPOINT"}


def _area(area: str, decimal: bool) -> str:
    area = str(area).split()[0]
    if decimal and "." in area:
        try:
            return str(int(ipaddress.IPv4Address(area)))
        except ValueError:
            pass
    return area


def _neighbor_state(state: str) -> str:
    nsm, _, ism = state.partition("/")
    role = {"DR": "DR", "Backup": "BDR", "DROther": "DROTHER"}.get(ism, "  -")
    return f"{nsm.upper()}/{role}"


def _ms(value) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def render_ospf_neighbors(data: dict) -> list:
    neighbors = (data or {}).get("neighbors") or {}
    if not neighbors:
        return []
    lines = ["", "Neighbor ID     Pri   State           Dead Time   Address         Interface"]
    for rid, entries in neighbors.items():
        for n in entries:
            due = _ms(n.get("routerDeadIntervalTimerDueMsec"))
            dead = hms(due / 1000) if due is not None else "-"
            iface = str(n.get("ifaceName", "")).split(":")[0]
            lines.append(f"{rid:<15}{n.get('nbrPriority', 0):>4}   {_neighbor_state(n.get('nbrState', '')):<16}"
                         f"{dead:<12}{n.get('ifaceAddress', ''):<16}{iface}")
    return lines


def render_ospf_interfaces(data: dict, neighbors: dict, process_id: int, decimal: bool) -> list:
    lines = []
    adjacency = {}
    for rid, entries in ((neighbors or {}).get("neighbors") or {}).items():
        for n in entries:
            if str(n.get("nbrState", "")).startswith("Full"):
                role = str(n.get("nbrState", "")).partition("/")[2]
                label = {"DR": "  (Designated Router)", "Backup": "  (Backup Designated Router)"}.get(role, "")
                adjacency.setdefault(str(n.get("ifaceName", "")).split(":")[0], []).append(f"{rid}{label}")
    for name, i in ((data or {}).get("interfaces") or {}).items():
        up = bool(i.get("ifUp"))
        lines.append(f"{name} is {'up' if up else 'down'}, line protocol is {'up' if up else 'down'} ")
        if i.get("ospfEnabled") is False or "ipAddress" not in i:
            if not up:
                lines.append("  OSPF is enabled, but not running on this interface")
            continue
        lines.append(f"  Internet Address {i['ipAddress']}/{i.get('ipAddressPrefixlen', 32)}, "
                     f"Area {_area(i.get('area', '0'), decimal)}, Attached via Network Statement")
        net_type = _NET_TYPE.get(i.get("networkType", ""), i.get("networkType", "BROADCAST"))
        lines.append(f"  Process ID {process_id}, Router ID {i.get('routerId', '0.0.0.0')}, "
                     f"Network Type {net_type}, Cost: {i.get('cost', 0)}")
        lines.append(f"  Transmit Delay is {i.get('transmitDelaySecs', 1)} sec, "
                     f"State {_ISM_STATE.get(i.get('state', ''), str(i.get('state', '')).upper())}, "
                     f"Priority {i.get('priority', 1)}")
        if i.get("drId"):
            lines.append(f"  Designated Router (ID) {i['drId']}, Interface address {i.get('drAddress', '')}")
        if i.get("bdrId"):
            lines.append(f"  Backup Designated router (ID) {i['bdrId']}, Interface address {i.get('bdrAddress', '')}")
        elif i.get("drId"):
            lines.append("  No backup designated router on this network")
        hello = (_ms(i.get("timerMsecs")) or 10000) // 1000
        lines.append(f"  Timer intervals configured, Hello {hello}, Dead {i.get('timerDeadSecs', 40)}, "
                     f"Wait {i.get('timerWaitSecs', 40)}, Retransmit {i.get('timerRetransmitSecs', 5)}")
        if i.get("timerPassiveIface"):
            lines.append("    No Hellos (Passive interface)")
        else:
            lines.append(f"    Hello due in {hms((_ms(i.get('timerHelloInMsecs')) or 0) / 1000)}")
        adjacent = adjacency.get(name, [])
        lines.append(f"  Neighbor Count is {i.get('nbrCount', 0)}, "
                     f"Adjacent neighbor count is {i.get('nbrAdjacentCount', len(adjacent))} ")
        lines += [f"    Adjacent with neighbor {a}" for a in adjacent]
        lines.append("  Suppress hello for 0 neighbor(s)")
    return lines


_LSA_SECTIONS = [
    ("routerLinkStates", "Router Link States", "Link count"),
    ("networkLinkStates", "Net Link States", None),
    ("summaryLinkStates", "Summary Net Link States", None),
    ("asbrSummaryLinkStates", "Summary ASB Link States", None),
    ("nssaExternalLinkStates", "Type-7 AS External Link States", "Tag"),
]


def _lsa_row(lsa: dict, extra: Optional[str]) -> str:
    try:
        checksum = f"0x{int(str(lsa.get('checksum', '0')), 16):06X}"
    except ValueError:
        checksum = str(lsa.get("checksum", ""))
    row = (f"{lsa.get('lsId', ''):<16}{lsa.get('advertisedRouter', ''):<16}{lsa.get('lsaAge', 0):<12}"
           f"0x{lsa.get('sequenceNumber', ''):<9}{checksum:<9}")
    if extra == "Link count":
        row += str(lsa.get("numOfRouterLinks", ""))
    elif extra == "Tag":
        row += str(lsa.get("tag", 0))
    return row.rstrip()


def render_ospf_database(data: dict, process_id: int, decimal: bool) -> list:
    if not data or "routerId" not in data:
        return []
    lines = ["", f"            OSPF Router with ID ({data['routerId']}) (Process ID {process_id})"]
    header = "Link ID         ADV Router      Age         Seq#       Checksum"
    for area, sections in (data.get("areas") or {}).items():
        for key, title, extra in _LSA_SECTIONS:
            lsas = sections.get(key) or []
            if not lsas:
                continue
            lines += ["", f"                {title} (Area {_area(area, decimal)})", "",
                      header + (f" {extra}" if extra else "")]
            lines += [_lsa_row(lsa, extra) for lsa in lsas]
    externals = data.get("asExternalLinkStates") or []
    if externals:
        lines += ["", "                Type-5 AS External Link States", "", header + " Tag"]
        lines += [_lsa_row(lsa, "Tag") for lsa in externals]
    return lines


def _wildcard(prefix: str) -> str:
    net = ipaddress.IPv4Network(prefix, strict=False)
    return f"{net.network_address} {net.hostmask}"


def render_ospf_protocols(ospf, ospf_json: Optional[dict], interfaces: Optional[dict], decimal: bool) -> list:
    data = ospf_json or {}
    rid = data.get("routerId") or ospf.router_id or "0.0.0.0"
    areas = len(data.get("areas") or {}) or len({n["area"] for n in ospf.networks})
    lines = [f'Routing Protocol is "ospf {ospf.process_id}"',
             "  Outgoing update filter list for all interfaces is not set",
             "  Incoming update filter list for all interfaces is not set",
             f"  Router ID {rid}"]
    if ospf.redistribute or ospf.default_originate:
        lines.append("  It is an autonomous system boundary router")
    if ospf.redistribute:
        lines.append("  Redistributing External Routes from,")
        lines += [f"    {r}, includes subnets in redistribution" for r in ospf.redistribute]
    lines.append(f"  Number of areas in this router is {areas}. {areas} normal 0 stub 0 nssa")
    lines.append("  Routing for Networks:")
    lines += [f"    {_wildcard(n['prefix'])} area {_area(n['area'], decimal)}" for n in ospf.networks]
    if interfaces and (interfaces.get("interfaces")):
        passive = [n for n, i in interfaces["interfaces"].items() if i.get("timerPassiveIface")]
    else:
        passive = list(ospf.passive)
    if passive:
        lines.append("  Passive Interface(s):")
        lines += [f"    {p}" for p in passive]
    lines.append("  Distance: (default is 110)")
    return lines


# ---------------------------------------------------------------------------
# BGP
# ---------------------------------------------------------------------------

def _bgp_afi(data: dict) -> dict:
    data = data or {}
    return data.get("ipv4Unicast", data)


def render_bgp_summary(data: dict, bgp) -> list:
    d = _bgp_afi(data)
    rid = d.get("routerId") or bgp.router_id or "0.0.0.0"
    version = d.get("tableVersion", 0)
    lines = [f"BGP router identifier {rid}, local AS number {d.get('as', bgp.asn)}",
             f"BGP table version is {version}, main routing table version {version}"]
    if "ribCount" in d:
        lines.append(f"{d['ribCount']} network entries using {d.get('ribMemory', 0)} bytes of memory")
    lines += ["", "Neighbor        V           AS MsgRcvd MsgSent   TblVer  InQ OutQ Up/Down  State/PfxRcd"]
    peers = d.get("peers") or {}
    if not peers:
        peers = {ip: {"remoteAs": nb["remote_as"], "state": "Idle (Admin)" if nb.get("shutdown") else "Idle"}
                 for ip, nb in bgp.neighbors.items()}
    for ip, p in peers.items():
        state = p.get("state", "Idle")
        updown = p.get("peerUptime", "never") or "never"
        last = f"{p.get('pfxRcd', 0):>8}" if state == "Established" else state
        lines.append(f"{ip:<16}4{p.get('remoteAs', ''):>13}{p.get('msgRcvd', 0):>8}{p.get('msgSent', 0):>8}"
                     f"{p.get('tableVersion', 0):>9}{p.get('inq', 0):>5}{p.get('outq', 0):>5} {updown:<9}{last}")
    return lines


def _bgp_network(prefix: str) -> str:
    net = ipaddress.IPv4Network(prefix, strict=False)
    cls = _classful(net)
    return str(net.network_address) if cls is not None and cls == net else str(net)


_ORIGIN = {"IGP": "i", "EGP": "e", "incomplete": "?"}


def render_bgp_table(data: dict, bgp) -> list:
    d = _bgp_afi(data)
    lines = [f"BGP table version is {d.get('tableVersion', 0)}, local router ID is "
             f"{d.get('routerId') or bgp.router_id or '0.0.0.0'}",
             "Status codes: s suppressed, d damped, h history, * valid, > best, i - internal,",
             "              S Stale, m multipath",
             "Origin codes: i - IGP, e - EGP, ? - incomplete",
             "",
             "     Network          Next Hop            Metric LocPrf Weight Path"]
    routes = d.get("routes") or {}

    def order(key):
        try:
            net = ipaddress.ip_network(key, strict=False)
            return (int(net.network_address), net.prefixlen)
        except ValueError:
            return (0, 0)

    for prefix in sorted(routes, key=order):
        try:
            network = _bgp_network(prefix)
        except ValueError:
            continue
        for n, path in enumerate(routes[prefix]):
            status = (("s" if path.get("suppressed") else "d" if path.get("damped") else
                       "h" if path.get("history") else "S" if path.get("stale") else " ")
                      + ("*" if path.get("valid") else " ")
                      + (">" if path.get("bestpath") else "m" if path.get("multipath") else " ")
                      + ("i" if path.get("pathFrom") == "internal" else " ") + " ")
            nexthop = next((h.get("ip") for h in path.get("nexthops", []) if h.get("ip")), "0.0.0.0")
            metric = path.get("metric", "")
            locprf = path.get("locPrf", "")
            aspath = path.get("path", "")
            origin = _ORIGIN.get(path.get("origin", ""), "?")
            tail = (f"{nexthop:<20}{metric:>6}{locprf:>7}{path.get('weight', 0):>7} "
                    f"{(aspath + ' ') if aspath else ''}{origin}")
            shown = network if n == 0 else ""
            if len(shown) > 16:
                lines += [f"{status}{shown}", f"{'':<22}{tail}"]
            else:
                lines.append(f"{status}{shown:<17}{tail}")
    return lines


def render_bgp_protocols(bgp, summary: Optional[dict]) -> list:
    lines = [f'Routing Protocol is "bgp {bgp.asn}"',
             "  Outgoing update filter list for all interfaces is not set",
             "  Incoming update filter list for all interfaces is not set",
             "  IGP synchronization is disabled",
             "  Automatic route summarization is disabled"]
    if bgp.redistribute:
        lines.append(f"  Redistributing: {', '.join(bgp.redistribute)}")
    lines += ["  Neighbor(s):", "    Address          FiltIn FiltOut DistIn DistOut Weight RouteMap"]
    lines += [f"    {ip}" for ip in bgp.neighbors]
    lines += ["  Routing Information Sources:", "    Gateway         Distance      Last Update"]
    for ip, p in (_bgp_afi(summary).get("peers") or {}).items():
        if p.get("state") == "Established":
            distance = 20 if p.get("remoteAs") != bgp.asn else 200
            lines.append(f"    {ip:<16}{distance:>8}      {p.get('peerUptime', '')}")
    lines.append("  Distance: external 20 internal 200 local 200")
    return lines
