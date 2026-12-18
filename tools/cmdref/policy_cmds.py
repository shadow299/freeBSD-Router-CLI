"""Detailed documentation: policy routing (route-map, ip policy) - routercli/cli/commands/policy_cmds.py."""

_DIALERS = [
    "configure terminal",
    "ip name-server 1.1.1.1",
    "interface re1", " pppoe enable group global", " pppoe-client dial-pool-number 1", " exit",
    "interface dialer1", " ip address negotiated", " ip nat outside", " dialer pool 1",
    " ppp chap hostname user1@isp1.example", " ppp chap password Isp1Password", " exit",
    "interface re2", " pppoe enable group global", " pppoe-client dial-pool-number 2", " exit",
    "interface dialer2", " ip address negotiated", " ip nat outside", " dialer pool 2",
    " ppp chap hostname user2@isp2.example", " ppp chap password Isp2Password", " exit",
    "interface re0.10", " ip address 192.168.10.1 255.255.255.0", " ip nat inside", " exit",
    "ip access-list extended VLAN10", " permit ip 192.168.10.0 0.0.0.255 any", " exit",
]
# Two PPPoE ISPs, VLAN 10 policy routed (ISP2 first), committed.
_POLICY = _DIALERS + [
    "route-map ISP2-FIRST permit 10", " match ip address VLAN10", " set interface dialer2 dialer1", " exit",
    "interface re0.10", " ip policy route-map ISP2-FIRST", " exit",
    "commit", "end",
]

DOCS = {
    "route-map <name:word> [{action:permit|deny}] [<seq:int(0-65535)>]": {
        "topic": "policy",
        "summary": "Creates a route-map (a list of 'if traffic matches X, send it via Y' rules) or "
                   "opens one of its entries for editing.",
        "details": (
            "Normally the router chooses the way out by the destination address only. A **route-map** "
            "applied with `ip policy route-map` lets you choose by the *source* instead: for example "
            "\"everything from the guest VLAN goes out through ISP2\".\n\n"
            "A route-map is a numbered list of entries. Each entry has a `match ip address` (which "
            "packets) and a `set interface` (where they go). Packets are checked against the entries "
            "from the lowest number up; the first entry that matches decides. Traffic that matches "
            "no entry is routed normally.\n\n"
            "The command puts you in `router(config-route-map)#` mode for that entry. Typing the same "
            "name and number again later re-opens the entry so you can change it."),
        "params": [
            ("name", "Any name you choose, e.g. `ISP2-FIRST`. Used later by `ip policy route-map`."),
            ("action", "`permit` (default): matching traffic is policy routed. `deny`: matching "
                       "traffic is routed normally (an exception)."),
            ("seq", "Entry number, default `10`. Leave gaps (10, 20, 30) so you can insert entries later."),
        ],
        "example": _DIALERS + [
            "route-map ISP2-FIRST permit 10",
            " match ip address VLAN10",
            " set interface dialer2 dialer1",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no route-map NAME 10` deletes one entry, `no route-map NAME` deletes the whole "
                "route-map. Remove `ip policy route-map NAME` from interfaces first.",
        "notes": [
            "A route-map does nothing until it is applied to a LAN interface with `ip policy route-map`.",
            "`set interface` only supports dialer (PPPoE) interfaces.",
        ],
        "see": ["match ip address <acl:acl>", "set interface <ifs:ifaces>", "ip policy route-map <name:word>"],
    },
    "match ip address <acl:acl>": {
        "topic": "policy",
        "summary": "Selects the traffic a route-map entry applies to, using an access list.",
        "details": (
            "Every `permit` line of the access list is a \"yes, this packet matches\". Usually you match "
            "the source network of a VLAN, e.g. `permit ip 192.168.10.0 0.0.0.255 any`.\n\n"
            "Without a `match` line the entry matches **all** IPv4 traffic arriving on the interface."),
        "params": [("acl", "The number or name of an existing access list.")],
        "example": _DIALERS + [
            "route-map ISP2-FIRST permit 10",
            " match ip address VLAN10",
            " set interface dialer2 dialer1",
            " exit",
            "show configuration changes",
            "commit",
            "end",
        ],
        "undo": "`no match ip address` (inside the route-map entry).",
        "notes": ["Traffic between your own networks and to the router itself is never sent to an "
                  "ISP, even if the access list matches it."],
        "see": ["route-map <name:word> [{action:permit|deny}] [<seq:int(0-65535)>]",
                "ip access-list {kind:standard|extended} <name:acl>"],
    },
    "no match ip address": {
        "topic": "policy",
        "title": "no match ip address",
        "summary": "Removes the access list from a route-map entry, so the entry matches all traffic.",
        "details": "Use it inside `route-map NAME permit N` mode.",
        "setup": _POLICY,
        "example": [
            "configure terminal",
            "route-map ISP2-FIRST permit 10",
            " no match ip address",
            " exit",
            "commit",
            "end",
        ],
        "see": ["match ip address <acl:acl>"],
    },
    "set interface <ifs:ifaces>": {
        "topic": "policy",
        "summary": "Sends the matching traffic out of the first listed dialer (PPPoE) interface "
                   "that is up, which gives automatic ISP failover.",
        "details": (
            "List your ISP connections in order of preference. While the first one is connected, "
            "matching traffic uses it. When its PPPoE session goes down, traffic moves to the next one "
            "in the list within about a second (the ISP ends the session) or about a minute (the line "
            "dies silently). When the preferred ISP comes back, traffic moves back.\n\n"
            "You can list as many dialers as you have: `set interface dialer1 dialer2 dialer3`.\n\n"
            "For this to work, NAT must be configured on **every** dialer "
            "(`ip nat inside source list ... interface dialerN overload`)."),
        "params": [("ifs", "One or more dialer interfaces, most preferred first, separated by spaces.")],
        "example": _DIALERS + [
            "route-map ISP2-FIRST permit 10",
            " match ip address VLAN10",
            " set interface dialer2 dialer1",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no set interface` (inside the route-map entry).",
        "notes": [
            "Failover is triggered by the PPPoE session going down. If the session stays up but the ISP "
            "stops forwarding traffic, the router does not notice.",
            "Open connections through the failed ISP have to reconnect, because their public address changes.",
            "Every change is logged: `show logging | include FAILOVER`.",
        ],
        "see": ["route-map <name:word> [{action:permit|deny}] [<seq:int(0-65535)>]",
                "ip route <net:ipv4> <mask:mask> ( <nh:ipv4> | <ifname:iface> | Null0 ) [<dist:int(1-255)>]"],
    },
    "no set interface": {
        "topic": "policy",
        "title": "no set interface",
        "summary": "Removes the output interfaces from a route-map entry.",
        "details": "Without `set interface` the entry no longer changes where traffic goes.",
        "setup": _POLICY,
        "example": [
            "configure terminal",
            "route-map ISP2-FIRST permit 10",
            " no set interface",
            " exit",
            "commit",
            "end",
        ],
        "see": ["set interface <ifs:ifaces>"],
    },
    "ip policy route-map <name:word>": {
        "topic": "policy",
        "summary": "Applies a route-map to the traffic that arrives on this (LAN) interface.",
        "details": (
            "Type it in the interface (or VLAN) mode of the network whose traffic you want to steer, "
            "for example `interface re0.10`. One route-map can be used on several interfaces.\n\n"
            "This is how you give each VLAN its own preferred ISP: VLAN 10 and 20 use a route-map "
            "with `set interface dialer1 dialer2`, VLAN 30 and 40 one with `set interface dialer2 dialer1`."),
        "params": [("name", "The route-map to apply.")],
        "example": _DIALERS + [
            "route-map ISP2-FIRST permit 10", " match ip address VLAN10", " set interface dialer2 dialer1", " exit",
            "interface re0.10",
            " ip policy route-map ISP2-FIRST",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no ip policy route-map` in the same interface.",
        "notes": ["The first time you commit policy routing the router creates extra routing tables; "
                  "no reboot is needed."],
        "see": ["route-map <name:word> [{action:permit|deny}] [<seq:int(0-65535)>]", "show ip policy"],
    },
    "no ip policy route-map": {
        "topic": "policy",
        "title": "no ip policy route-map",
        "summary": "Stops policy routing on this interface; its traffic is routed normally again.",
        "details": "Type it in the interface mode where `ip policy route-map` was configured.",
        "setup": _POLICY,
        "example": [
            "configure terminal",
            "interface re0.10",
            " no ip policy route-map",
            " exit",
            "commit",
            "end",
        ],
        "see": ["ip policy route-map <name:word>"],
    },
    "show route-map [<name:word>]": {
        "topic": "policy",
        "summary": "Shows the configured route-maps with their match and set clauses.",
        "details": "Without a name all route-maps are shown. It shows the committed (running) "
                   "configuration, not uncommitted changes.",
        "params": [("name", "Optional: show only this route-map.")],
        "setup": _POLICY,
        "example": ["show route-map", "show route-map ISP2-FIRST"],
        "expect": ["interface dialer2 dialer1"],
        "output": "route-map ISP2-FIRST, permit, sequence 10\n  Match clauses:\n"
                  "    ip address (access-lists): VLAN10\n  Set clauses:\n    interface dialer2 dialer1",
        "see": ["show ip policy"],
    },
    "show ip policy": {
        "topic": "policy",
        "summary": "Lists the interfaces that use policy routing and their route-map.",
        "details": "Quick check that every VLAN uses the route-map you intended.",
        "setup": _POLICY,
        "example": ["show ip policy"],
        "expect": ["ISP2-FIRST"],
        "output": "Interface      Route map\nre0.10         ISP2-FIRST",
        "see": ["show route-map [<name:word>]", "ip policy route-map <name:word>"],
    },
}
