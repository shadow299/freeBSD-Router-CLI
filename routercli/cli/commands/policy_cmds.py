"""Policy-based routing: route-map (match ip address / set interface) and ip policy route-map.

'set interface dialer1 dialer2' sends matching traffic out of the first listed dialer that is up,
which gives per-network PPPoE failover (rendered to pf 'rtable' + one FreeBSD FIB per order).
"""

from routercli.cli import modes as M
from routercli.cli.commands import registry as R
from routercli.cli.types import IfaceList
from routercli.config.model import RouteMap

CF, RM, IF = [M.CONFIG], [M.RMAP], [M.IF]
EX = list(M.EXEC_MODES)


@R.command("route-map <name:word> [{action:permit|deny}] [<seq:int(0-65535)>]", CF,
           help="Create route-map or enter route-map command mode", no=True)
def route_map(s, a, neg):
    name = a["name"]
    rmap = s.cfg.route_maps.get(name)
    if neg:
        if rmap is None:
            s.error(f"% Route-map {name} not found")
        if "seq" in a:
            before = len(rmap.entries)
            rmap.entries = [e for e in rmap.entries if e.seq != a["seq"]]
            if len(rmap.entries) == before:
                s.error(f"% Route-map {name} sequence {a['seq']} not found")
            if rmap.entries:
                return
        del s.cfg.route_maps[name]
        return
    if rmap is None:
        rmap = s.cfg.route_maps[name] = RouteMap(name=name)
    seq = a.get("seq", 10)
    rmap.entry(seq, a.get("action", "permit"))
    s.push(M.RMAP, (name, seq))


def _entry(s):
    name, seq = s.context
    return next(e for e in s.cfg.route_maps[name].entries if e.seq == seq)


@R.command("match ip address <acl:acl>", RM, help="Match packets permitted by an access list", no=True)
def match_ip_address(s, a, neg):
    e = _entry(s)
    if neg:
        e.match_acl = None
        return
    if a["acl"] not in s.cfg.acls:
        s.print(f"% Warning: access-list {a['acl']} is not defined yet")
    e.match_acl = a["acl"]


@R.command("match ip address", RM, no_only=True)
def no_match_ip_address(s, a, neg):
    _entry(s).match_acl = None


@R.command("set interface <ifs:ifaces>", RM,
           help="Output interfaces in order of preference (the first dialer that is up is used)", no=True)
def set_interface(s, a, neg):
    e = _entry(s)
    if neg:
        e.set_interfaces = []
        return
    try:
        names = IfaceList().names(a["ifs"], s)
    except ValueError:
        s.error("% Invalid interface name")
    if len(set(names)) != len(names):
        s.error("% Interface listed twice")
    for n in names:
        if not (n in s.cfg.interfaces and s.cfg.interfaces[n].is_dialer):
            s.print(f"% Warning: {n} is not a configured dialer interface (only dialers are supported)")
    e.set_interfaces = names


@R.command("set interface", RM, no_only=True)
def no_set_interface(s, a, neg):
    _entry(s).set_interfaces = []


@R.command("ip policy route-map <name:word>", IF, help="Policy route incoming packets with a route-map", no=True)
def ip_policy(s, a, neg):
    itf = s.cfg.interface(s.context)
    if neg:
        itf.policy = None
        return
    if itf.is_dialer:
        s.error("% Apply the policy on the inside (LAN) interface")
    if a["name"] not in s.cfg.route_maps:
        s.print(f"% Warning: route-map {a['name']} is not defined yet")
    itf.policy = a["name"]


@R.command("ip policy route-map", IF, no_only=True)
def no_ip_policy(s, a, neg):
    s.cfg.interface(s.context).policy = None


@R.command("show route-map [<name:word>]", EX, help="route-map information")
def show_route_map(s, a, neg):
    maps = s.running.route_maps
    names = [a["name"]] if "name" in a else sorted(maps)
    for name in names:
        rmap = maps.get(name)
        if rmap is None:
            s.error(f"% route-map {name} not found")
        for e in rmap.entries:
            s.print(f"route-map {name}, {e.action}, sequence {e.seq}", "  Match clauses:")
            if e.match_acl:
                s.print(f"    ip address (access-lists): {e.match_acl} ")
            s.print("  Set clauses:")
            if e.set_interfaces:
                s.print(f"    interface {' '.join(e.set_interfaces)}")


@R.command("show ip policy", EX, help="Policy routing")
def show_ip_policy(s, a, neg):
    s.print("Interface      Route map")
    for itf in s.running.sorted_interfaces():
        if itf.policy:
            s.print(f"{itf.name:<15}{itf.policy}")
