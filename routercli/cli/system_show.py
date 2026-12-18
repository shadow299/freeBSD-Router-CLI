"""Cisco IOS-style rendering of system state: show interfaces, show arp, show ntp associations,
show ipv6 route.

Input is FreeBSD tool output (ifconfig text, 'netstat'/'arp' libxo JSON, 'ntpq -pn' text) or FRR
JSON. Every renderer returns a list of output lines.
"""

import ipaddress
import re
from typing import Optional

from routercli.backend import render_ppp
from routercli.cli.routing_show import NextHop, Route

ARP_MAX_AGE = 1200          # net.link.ether.inet.max_age default (seconds)


def cisco_mac(mac: str) -> str:
    """'00:15:5d:01:02:03' -> '0015.5d01.0203'."""
    digits = "".join(f"{int(p, 16):02x}" for p in mac.split(":")) if ":" in mac else mac.replace(".", "")
    return ".".join(digits[i:i + 4] for i in range(0, len(digits), 4))


# ---------------------------------------------------------------------------
# ifconfig
# ---------------------------------------------------------------------------

def parse_ifconfig(text: str) -> list:
    out, cur = [], None
    for line in text.splitlines():
        if line and not line[0].isspace() and ":" in line:
            name = line.split(":", 1)[0]
            flags = re.search(r"<([^>]*)>", line)
            mtu = re.search(r"\bmtu (\d+)", line)
            cur = {"name": name, "flags": (flags.group(1).split(",") if flags else []), "inet": [], "status": "",
                   "peer": "", "mtu": mtu.group(1) if mtu else "", "ether": "", "prefixes": [], "inet6": [],
                   "media": "", "description": "", "vlan": None, "vlan_parent": ""}
            out.append(cur)
        elif cur is not None:
            parts = line.split()
            if not parts:
                continue
            if parts[0] == "inet" and len(parts) > 1:
                cur["inet"].append(parts[1])
                if len(parts) > 3 and parts[2] == "-->" and not cur["peer"]:
                    cur["peer"] = parts[3]
                mask = re.search(r"netmask (0x[0-9a-f]+)", line)
                plen = bin(int(mask.group(1), 16)).count("1") if mask else 32
                cur["prefixes"].append(f"{parts[1]}/{plen}")
            elif parts[0] == "inet6" and len(parts) > 1:
                addr = parts[1].split("%")[0]
                plen = re.search(r"prefixlen (\d+)", line)
                cur["inet6"].append(f"{addr}/{plen.group(1) if plen else 128}")
            elif parts[0] == "ether" and len(parts) > 1:
                cur["ether"] = parts[1]
            elif parts[0] == "status:":
                cur["status"] = " ".join(parts[1:])
            elif parts[0] == "media:":
                cur["media"] = " ".join(parts[1:])
            elif parts[0] == "description:":
                cur["description"] = line.split("description:", 1)[1].strip()
            elif parts[0] == "vlan:" and len(parts) > 1 and parts[1].isdigit():
                cur["vlan"] = int(parts[1])
                parent = re.search(r"parent interface: (\S+)", line)
                cur["vlan_parent"] = parent.group(1) if parent else ""
    return out


def if_counters(data: dict) -> dict:
    """name -> counters from 'netstat --libxo json -ibn' (the link-level row of each interface)."""
    out = {}
    try:
        rows = data["statistics"]["interface"]
    except (KeyError, TypeError):
        return out
    for row in rows:
        name = row.get("name", "").rstrip("*")
        if name and (name not in out or str(row.get("network", "")).startswith("<Link")):
            out[name] = row
    return out


def _line_state(e: dict) -> tuple:
    up = "UP" in e["flags"]
    running = "RUNNING" in e["flags"] and e["status"] in ("", "active", "associated")
    return ("up" if up else "administratively down"), ("up" if up and running else "down")


def _media(media: str) -> Optional[str]:
    """'Ethernet autoselect (1000baseT <full-duplex>)' -> 'Full-duplex, 1000Mb/s, media type is 1000baseT'."""
    m = re.search(r"\((\S+?)(?: <([^>]*)>)?\)", media) or re.search(r"Ethernet (\S+)(?: <([^>]*)>)?", media)
    if not m or m.group(1) in ("autoselect", "none"):
        return None
    kind = m.group(1)
    speed = re.match(r"(\d+)(G?)base", kind)
    duplex = "Full-duplex" if "full-duplex" in (m.group(2) or "") else "Half-duplex"
    rate = (f"{int(speed.group(1)) * (1000 if speed.group(2) else 1)}Mb/s" if speed else "unknown speed")
    return f"{duplex}, {rate}, media type is {kind}"


def _bandwidth(media: str) -> int:
    m = re.search(r"(\d+)(G?)base", media or "")
    return int(m.group(1)) * (1000000 if m.group(2) else 1000) if m else 1000000


def render_interfaces(entries: list, counters: dict, config_ifaces: dict) -> list:
    """'show interfaces': entries from parse_ifconfig, counters from if_counters, config Interface objects."""
    lines = []
    for e in entries:
        itf = config_ifaces.get(e["name"])
        dialer = bool(itf and itf.is_dialer)
        status, proto = _line_state(e)
        if dialer:
            connected = bool(e["inet"]) and e["inet"][0] != render_ppp.PLACEHOLDER_LOCAL
            if not itf.shutdown and status != "up":
                status = "down"
            proto = "up" if connected else "down"
        lines.append(f"{e['name']} is {status}, line protocol is {proto}")
        if e["name"].startswith("lo"):
            lines.append("  Hardware is Loopback")
        elif dialer:
            lines.append("  Hardware is Unknown")
        elif e["ether"]:
            mac = cisco_mac(e["ether"])
            lines.append(f"  Hardware is Ethernet, address is {mac} (bia {mac})")
        description = e["description"] or (itf.description if itf else "")
        if description:
            lines.append(f"  Description: {description}")
        prefixes = e["prefixes"]
        if dialer and not (e["inet"] and e["inet"][0] != render_ppp.PLACEHOLDER_LOCAL):
            prefixes = []                       # ppp is still dialing: only the placeholder address
        if prefixes:
            lines.append(f"  Internet address is {prefixes[0]}")
            lines += [f"  Secondary address {p}" for p in prefixes[1:]]
        if e.get("peer") and prefixes:
            lines.append(f"  Peer address is {e['peer']}")
        global6 = [a for a in e["inet6"] if not ipaddress.IPv6Interface(a).ip.is_link_local]
        if global6:
            lines.append("  IPv6 address(es):")
            lines += [f"    {a.upper()}" for a in global6]
        mtu = e["mtu"] or "1500"
        lines.append(f"  MTU {mtu} bytes, BW {_bandwidth(e['media'])} Kbit/sec")
        if e["vlan"] is not None:
            lines.append(f"  Encapsulation 802.1Q Virtual LAN, Vlan ID {e['vlan']}"
                         + (f", parent {e['vlan_parent']}" if e["vlan_parent"] else ""))
        elif dialer:
            lines.append("  Encapsulation PPP, PPPoE")
        elif e["ether"]:
            lines.append("  Encapsulation ARPA, loopback not set")
        media = _media(e["media"])
        if media:
            lines.append(f"  {media}")
        c = counters.get(e["name"])
        if c:
            lines += [f"     {c.get('received-packets', 0)} packets input, {c.get('received-bytes', 0)} bytes",
                      f"     {c.get('received-errors', 0)} input errors",
                      f"     {c.get('sent-packets', 0)} packets output, {c.get('sent-bytes', 0)} bytes",
                      f"     {c.get('send-errors', 0)} output errors, {c.get('collisions', 0)} collisions"]
    return lines


# ---------------------------------------------------------------------------
# show arp
# ---------------------------------------------------------------------------

def render_arp(data: dict) -> list:
    """'show arp' from 'arp --libxo json -an'."""
    try:
        entries = data["arp"]["arp-cache"]
    except (KeyError, TypeError):
        entries = []
    lines = ["Protocol  Address          Age (min)  Hardware Addr   Type   Interface"]
    rows = []
    for e in entries:
        ip = e.get("ip-address", "")
        try:
            key = int(ipaddress.IPv4Address(ip))
        except ValueError:
            continue
        if e.get("incomplete"):
            age, mac = "0", "Incomplete"
        else:
            mac = cisco_mac(e.get("mac-address", ""))
            if e.get("permanent"):
                age = "-"
            else:
                age = str(max(0, ARP_MAX_AGE - int(e.get("expires", ARP_MAX_AGE))) // 60)
        rows.append((key, f"Internet  {ip:<17}{age:>8}   {mac:<16}{'ARPA':<7}{e.get('interface', '')}"))
    lines += [r for _, r in sorted(rows)]
    return lines


# ---------------------------------------------------------------------------
# show ntp associations
# ---------------------------------------------------------------------------

_TALLY = {"*": "*", "o": "*", "#": "#", "+": "+", "-": "-", "x": "x"}


def render_ntp(text: str, configured: set) -> Optional[list]:
    """'show ntp associations' from 'ntpq -pn'; None if the text is not an ntpq peer table."""
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.startswith("====")) + 1
    except StopIteration:
        return None
    out = ["  address         ref clock       st   when   poll reach  delay  offset   disp"]
    for line in lines[start:]:
        if not line.strip():
            continue
        fields = line[1:].split()
        if len(fields) < 10 or fields[1] == ".POOL.":
            continue
        addr, refid, st, _t, when, poll, reach, delay, offset, jitter = fields[:10]
        tally = _TALLY.get(line[0], " ") + ("~" if addr in configured else " ")
        out.append(f"{tally}{addr:<16}{refid:<16}{st:>2}{when:>7}{poll:>7}{reach:>6}"
                   f"{delay:>7}{offset:>8}{jitter:>7}")
    out.append(" * sys.peer, # selected, + candidate, - outlyer, x falseticker, ~ configured")
    return out


# ---------------------------------------------------------------------------
# show ipv6 route
# ---------------------------------------------------------------------------

IPV6_CODES = [
    "Codes: C - Connected, L - Local, S - Static, B - BGP, R - RIP",
    "       O - OSPF Intra, OI - OSPF Inter, OE1 - OSPF ext 1, OE2 - OSPF ext 2",
]

# Reject routes FreeBSD installs at boot (rc.d/network ipv6 setup); not user routes.
_V6_SYSTEM_REJECT = {ipaddress.IPv6Network(n) for n in (
    "::/96", "::ffff:0.0.0.0/96", "2002::/24", "2002:a00::/24", "2002:7f00::/24", "2002:ac10::/28",
    "2002:c0a8::/32", "2002:e000::/20")}
_FRR6_PROTO = {"connected": "C", "local": "L", "static": "S", "kernel": "S", "bgp": "B", "ripng": "R",
               "ospf6": "O"}


def _v6_network(dest: str) -> Optional[ipaddress.IPv6Network]:
    if dest == "default":
        dest = "::/0"
    addr, _, plen = dest.partition("/")
    try:
        net = ipaddress.IPv6Network(f"{addr.split('%')[0]}/{plen or 128}", strict=False)
    except ValueError:
        return None
    if net.is_link_local or net.is_multicast or net.is_loopback or net.subnet_of(
            ipaddress.IPv6Network("fe80::/10")):
        return None
    return net


def routes6_from_netstat(data: dict) -> list:
    """IPv6 routes from FreeBSD 'netstat --libxo json -rn -f inet6'."""
    try:
        families = data["statistics"]["route-information"]["route-table"]["rt-family"]
    except (KeyError, TypeError):
        return []
    entries = [e for fam in families if fam.get("address-family") == "Internet6" for e in fam.get("rt-entry", [])]
    routes, local_hosts = [], []
    for e in entries:
        net = _v6_network(e.get("destination", ""))
        if net is None:
            continue
        gateway, flags, ifname = e.get("gateway", ""), e.get("flags", ""), e.get("interface-name")
        if "B" in flags or "R" in flags:
            if net not in _V6_SYSTEM_REJECT:
                routes.append(Route(net, "S", 1, 0, [NextHop(None, "Null0")]))
        elif gateway.startswith("link#"):
            if "H" in flags and ifname == "lo0":
                local_hosts.append(net)
            else:
                routes.append(Route(net, "S" if "S" in flags else "C", 1 if "S" in flags else 0, 0,
                                    [NextHop(None, ifname)]))
        elif "G" in flags:
            gw, _, scope = gateway.partition("%")
            routes.append(Route(net, "S", 1, 0, [NextHop(gw, scope or None)]))
    connected = [r for r in routes if r.code == "C"]
    for host in local_hosts:
        owner = next((r for r in connected if host.subnet_of(r.prefix)), None)
        routes.append(Route(host, "L", 0, 0, [NextHop(None, owner.nexthops[0].interface if owner else "lo0")]))
    return routes


def routes6_from_frr(route_json: dict) -> list:
    routes = []
    for key, entries in (route_json or {}).items():
        net = _v6_network(key)
        if net is None:
            continue
        for entry in entries:
            if not entry.get("selected"):
                continue
            proto = entry.get("protocol", "")
            code = _FRR6_PROTO.get(proto, proto[:1].upper() or "?")
            distance = 1 if proto == "kernel" else int(entry.get("distance", 0))
            nexthops = []
            for nh in entry.get("nexthops", []):
                if nh.get("active") is False:
                    continue
                if nh.get("unreachable"):
                    nexthops.append(NextHop(None, "Null0"))
                else:
                    nexthops.append(NextHop(nh.get("ip"), nh.get("interfaceName")))
            routes.append(Route(net, code, distance, int(entry.get("metric", 0)), nexthops))
    return routes


def render_ipv6_route_table(routes: list) -> list:
    lines = [f"IPv6 Routing Table - default - {len(routes)} entries"] + IPV6_CODES + [""]
    for r in sorted(routes, key=lambda r: (int(r.prefix.network_address), r.prefix.prefixlen)):
        lines.append(f"{r.code:<4}{str(r.prefix).upper()} [{r.distance}/{r.metric}]")
        for nh in r.nexthops or [NextHop()]:
            if nh.gateway:
                lines.append(f"     via {nh.gateway.upper()}" + (f", {nh.interface}" if nh.interface else ""))
            elif nh.interface == "Null0":
                lines.append("     via Null0, directly connected")
            elif r.code == "L":
                lines.append(f"     via {nh.interface or 'lo0'}, receive")
            else:
                lines.append(f"     via {nh.interface or 'unknown'}, directly connected")
    return lines
