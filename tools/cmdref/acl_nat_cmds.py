"""Detailed documentation: access lists and NAT - routercli/cli/commands/acl_nat_cmds.py."""

_STD = "{action:permit|deny} ( any | host <shost:ipv4> | <snet:ipv4> [<swild:wildcard>] ) [log]"
_EXT = ("{action:permit|deny} {proto:ip|tcp|udp|icmp|gre|esp|ah|ospf} "
        "( any | host <shost:ipv4> | <snet:ipv4> <swild:wildcard> ) "
        "[ ( {sop:eq|neq|lt|gt} <sport:port> | range <slo:port> <shi:port> ) ] "
        "( any | host <dhost:ipv4> | <dnet:ipv4> <dwild:wildcard> ) "
        "[ ( {dop:eq|neq|lt|gt} <dport:port> | range <dlo:port> <dhi:port> ) ] [established] [log]")

# LAN on re0 (NAT inside), internet via DHCP on re1 (NAT outside).
_LAN_WAN = [
    "configure terminal",
    "interface re0", " ip address 192.168.1.1 255.255.255.0", " ip nat inside", " exit",
    "interface re1", " ip address dhcp", " ip nat outside", " exit",
]
_BASE = _LAN_WAN + ["commit", "end"]
# Same, plus the usual PAT rule for the LAN.
_PAT = _LAN_WAN + [
    "access-list 1 permit 192.168.1.0 0.0.0.255",
    "ip nat inside source list 1 interface re1 overload",
    "commit", "end",
]
# A named extended ACL with three lines (10, 20, 30), applied to re0.
_NAMED = _LAN_WAN + [
    "ip access-list extended LAN-IN",
    " permit tcp host 192.168.1.10 host 192.168.1.1 eq ssh",
    " deny tcp any host 192.168.1.1 eq ssh",
    " permit ip any any",
    " exit",
    "interface re0", " ip access-group LAN-IN in", " exit",
    "commit", "end",
]
# The ISP gave us the public block 203.0.113.8/29; the router is 203.0.113.10.
_PUBLIC = [
    "configure terminal",
    "interface re0", " ip address 192.168.1.1 255.255.255.0", " ip nat inside", " exit",
    "interface re1", " ip address 203.0.113.10 255.255.255.248", " ip nat outside", " exit",
    "ip route 0.0.0.0 0.0.0.0 203.0.113.9",
    "commit", "end",
]

_WILDCARD = (
    "**Wildcard masks.** ACLs describe a network with a *wildcard mask*, which is the opposite "
    "of a subnet mask: a `0` bit means \"must match\", a `1` bit means \"don't care\". So "
    "`192.168.1.0 0.0.0.255` is the whole 192.168.1.0/24 network (subnet mask 255.255.255.0), "
    "`192.168.1.128 0.0.0.127` is 192.168.1.128 - 192.168.1.255, and `0.0.0.0` matches one "
    "address. Quick rule: wildcard = 255.255.255.255 minus the subnet mask. Only \"normal\" "
    "wildcards (a block of 0s followed by a block of 1s) are accepted.")

_ORDER = (
    "**How an ACL is read.** The lines are checked from top to bottom and the **first line "
    "that matches decides** (permit or deny); later lines are not looked at. If no line "
    "matches, the packet hits the invisible **`deny ip any any`** at the end. That is why "
    "an ACL that only contains `deny` lines blocks everything: always finish it with a "
    "`permit` line for the traffic you still want.")

_STD_PARAMS = [
    ("action", "`permit` = the address matches (allow it / translate it); `deny` = it does not "
               "(block it / don't translate it)."),
    ("any", "Matches every source address."),
    ("shost", "After `host`: exactly one source address, e.g. `host 192.168.1.77`."),
    ("snet", "A source network address, e.g. `192.168.1.0`. Without a wildcard it means just "
             "this one address."),
    ("swild", "Optional wildcard mask for `snet`, e.g. `0.0.0.255` for a /24."),
    ("log", "Optional: log every packet that matches this line to the firewall log (`pflog0`)."),
]

_EXT_PARAMS = [
    ("action", "`permit` = allow (or translate / policy route) matching packets; `deny` = block them."),
    ("proto", "Which protocol: `ip` (everything), `tcp`, `udp`, `icmp` (ping), `gre`, `esp`, `ah` "
              "(VPN protocols) or `ospf`. Port matching needs `tcp` or `udp`."),
    ("any", "Matches every address (source or destination, depending on the position)."),
    ("shost", "After `host`: one source address."),
    ("snet", "Source network address; must be followed by its wildcard mask."),
    ("swild", "Wildcard mask of the source network, e.g. `0.0.0.255`."),
    ("sop", "Optional source port test: `eq` (equal), `neq` (not equal), `lt` (lower than), `gt` "
            "(greater than). Rarely needed: the source port of a client is usually random."),
    ("sport", "The source port: a number or a name such as `www`, `https`, `ssh`, `domain`."),
    ("range", "`range LOW HIGH`: a port between LOW and HIGH (both included). After the source "
              "it tests the source port, after the destination the destination port."),
    ("slo", "Lowest source port of a `range`."),
    ("shi", "Highest source port of a `range`."),
    ("dhost", "After `host`: one destination address."),
    ("dnet", "Destination network address; must be followed by its wildcard mask."),
    ("dwild", "Wildcard mask of the destination network."),
    ("dop", "Optional destination port test: `eq`, `neq`, `lt` or `gt`. This is the usual one: "
            "`eq 443` = \"to a web server\"."),
    ("dport", "The destination port: a number or a name (`www`, `https`, `ssh`, `domain`, ...)."),
    ("dlo", "Lowest destination port of a `range`."),
    ("dhi", "Highest destination port of a `range`."),
    ("established", "Only TCP packets of connections that already exist (packets with the ACK "
                    "flag), i.e. replies. Needs `tcp`."),
    ("log", "Log every packet that matches this line to the firewall log (`pflog0`)."),
]

DOCS = {
    "access-list <num:aclnum(std)> " + _STD: {
        "topic": "acl",
        "title": "access-list (standard)",
        "summary": "Adds a line to a numbered standard access list, which matches packets by their "
                   "source address only.",
        "details": (
            "An **access list (ACL)** is a list of permit/deny lines. On its own it does nothing; "
            "other commands use it: `ip access-group` (firewall on an interface), "
            "`ip nat inside source list` (who gets NAT) and `match ip address` (policy routing).\n\n"
            "A **standard** ACL only looks at the *source* address, which is all you need for "
            "NAT and for simple \"this device yes/no\" rules. Standard ACL numbers are **1-99** "
            "and **1300-1999**. Each command adds one line at the end of the list (numbered 10, "
            "20, 30, ...).\n\n" + _ORDER + "\n\n" + _WILDCARD),
        "params": [("num", "The ACL number: 1-99 or 1300-1999.")] + _STD_PARAMS,
        "setup": _BASE,
        "example": [
            "configure terminal",
            "access-list 10 remark no internet for the tablet",
            "access-list 10 deny host 192.168.1.77",
            "access-list 10 permit any",
            "interface re0",
            " ip access-group 10 in",
            " exit",
            "commit",
            "end",
            "show access-lists 10",
        ],
        "expect": ["deny host 192.168.1.77"],
        "output": "Standard IP access list 10\n    10 remark no internet for the tablet\n"
                  "    20 deny host 192.168.1.77\n    30 permit any",
        "undo": "You cannot remove a single line of a numbered ACL: delete the whole list with "
                "`no access-list 10` and type it again (in the same commit). Named ACLs "
                "(`ip access-list standard NAME`) are easier to edit.",
        "notes": [
            "Without the final `permit any` the ACL above would block the whole LAN "
            "(implicit deny at the end).",
            "New lines are always added at the end. A `permit` line placed after a broader "
            "`deny` line that already matched never takes effect.",
            "Used for NAT, a `deny` line means \"do not translate\" (not \"block\").",
        ],
        "see": ["ip access-group <acl:acl> {dir:in|out}",
                "ip access-list {kind:standard|extended} <name:acl>",
                "show access-lists [<acl:acl>]", "no access-list <num:acl>"],
    },
    "access-list <num:aclnum(ext)> " + _EXT: {
        "topic": "acl",
        "title": "access-list (extended)",
        "summary": "Adds a line to a numbered extended access list, which matches protocol, source, "
                   "destination and ports.",
        "details": (
            "An **extended** ACL is what you use for real firewall rules such as \"only the admin "
            "PC may reach the router with SSH\" or \"allow only web and DNS\". Extended ACL "
            "numbers are **100-199** and **2000-2699**. Each command adds one line at the end.\n\n"
            "The order of a line is always: action, protocol, source (+ optional source port), "
            "destination (+ optional destination port), then the optional keywords `established` "
            "and `log`. A port written *after the source* is the source port, after the "
            "destination it is the destination port: `permit tcp any any eq 443` means \"to port "
            "443\".\n\n" + _ORDER + "\n\n" + _WILDCARD),
        "params": [("num", "The ACL number: 100-199 or 2000-2699.")] + _EXT_PARAMS,
        "setup": _BASE,
        "example": [
            "configure terminal",
            "access-list 110 remark only the admin PC may use SSH to the router",
            "access-list 110 permit tcp host 192.168.1.10 host 192.168.1.1 eq ssh",
            "access-list 110 deny tcp any host 192.168.1.1 eq ssh log",
            "access-list 110 permit ip any any",
            "interface re0",
            " ip access-group 110 in",
            " exit",
            "commit",
            "end",
            "show access-lists 110",
        ],
        "expect": ["eq 22 log"],
        "output": "Extended IP access list 110\n"
                  "    10 remark only the admin PC may use SSH to the router\n"
                  "    20 permit tcp host 192.168.1.10 host 192.168.1.1 eq 22\n"
                  "    30 deny tcp any host 192.168.1.1 eq 22 log\n"
                  "    40 permit ip any any",
        "undo": "Delete the whole list with `no access-list 110` (remove `ip access-group 110` from "
                "the interface first) and type it again if you need to change it.",
        "notes": [
            "With a network address you must give the wildcard mask "
            "(`192.168.1.0 0.0.0.255`); for one address use `host`.",
            "Port tests (`eq`, `range`, ...) only work with `tcp` or `udp`; `established` only with `tcp`.",
            "When you filter the interface you are logged in through, use `commit confirmed 5` "
            "so a mistake is rolled back automatically.",
            "ACLs filter IPv4 traffic only.",
        ],
        "see": ["ip access-group <acl:acl> {dir:in|out}",
                "ip access-list {kind:standard|extended} <name:acl>",
                "show access-lists [<acl:acl>]",
                "commit [confirmed [<minutes:int(1-60)>]] [comment <text:line>]"],
    },
    "access-list ( <num:aclnum(std)> | <num:aclnum(ext)> ) remark <text:line>": {
        "topic": "acl",
        "title": "access-list remark",
        "summary": "Adds a comment line to a numbered access list.",
        "details": (
            "Remarks explain *why* a rule exists, for the next person (or you, in a year). They "
            "are stored as lines of the list at the position where you type them, so put the "
            "remark just before the lines it describes. They never match any traffic.\n\n"
            "If the list does not exist yet, the remark creates it; the number decides whether it "
            "is a standard (1-99, 1300-1999) or extended (100-199, 2000-2699) list."),
        "params": [
            ("num", "The ACL number (standard or extended range)."),
            ("text", "The comment, up to 200 characters: letters, digits, spaces and basic "
                     "punctuation (no quotes, `$` or backslash)."),
        ],
        "setup": _BASE,
        "example": [
            "configure terminal",
            "access-list 120 remark allow web to the NAS",
            "access-list 120 permit tcp any host 192.168.1.20 eq 443",
            "access-list 120 deny ip any host 192.168.1.20",
            "access-list 120 permit ip any any",
            "commit",
            "end",
            "show access-lists 120",
        ],
        "expect": ["remark allow web to the NAS"],
        "output": "Extended IP access list 120\n    10 remark allow web to the NAS\n"
                  "    20 permit tcp any host 192.168.1.20 eq 443\n"
                  "    30 deny ip any host 192.168.1.20\n    40 permit ip any any",
        "undo": "Like all lines of a numbered ACL, a remark is removed by deleting the list "
                "(`no access-list 120`) and typing it again.",
        "see": ["access-list <num:aclnum(ext)> " + _EXT, "[<seq:int(1-2147483647)>] remark <text:line>"],
    },
    "no access-list <num:acl>": {
        "topic": "acl",
        "title": "no access-list",
        "summary": "Deletes a whole access list, with all its lines.",
        "details": (
            "This is the way to change a numbered ACL: delete it and type it again with the "
            "lines in the right order, **in the same commit**, so the router never runs without "
            "it. It works for named ACLs too (`no access-list LAN-IN`).\n\n"
            "The example rewrites the NAT list so that 192.168.1.128 - .255 is *not* translated "
            "any more (for example because that range must reach a partner network with its "
            "real addresses)."),
        "params": [("num", "Number or name of the access list to delete.")],
        "setup": _PAT,
        "example": [
            "configure terminal",
            "no access-list 1",
            "access-list 1 deny 192.168.1.128 0.0.0.127",
            "access-list 1 permit 192.168.1.0 0.0.0.255",
            "commit",
            "end",
            "show access-lists 1",
        ],
        "expect": ["deny 192.168.1.128 0.0.0.127"],
        "output": "Standard IP access list 1\n    10 deny 192.168.1.128 0.0.0.127\n"
                  "    20 permit 192.168.1.0 0.0.0.255",
        "notes": [
            "If you delete an ACL and do not re-create it, a NAT rule that uses it makes the "
            "commit fail, and an interface that uses it with `ip access-group` lets everything "
            "through (with a warning). Remove those references first.",
            "`% Access-list N does not exist` means there was nothing to delete.",
        ],
        "see": ["access-list <num:aclnum(std)> " + _STD, "ip access-list {kind:standard|extended} <name:acl>"],
    },
    "ip access-list {kind:standard|extended} <name:acl>": {
        "topic": "acl",
        "title": "ip access-list (named)",
        "summary": "Creates a named access list (or opens an existing one) and enters its "
                   "configuration mode to add, insert or delete lines.",
        "details": (
            "Named ACLs work like numbered ones but are **easier to read and to edit**, so prefer "
            "them. A name such as `LAN-IN` or `GUEST-OUT` says what the list is for.\n\n"
            "The command opens `router(config-std-nacl)#` (standard) or "
            "`router(config-ext-nacl)#` (extended). There you type lines without the "
            "`access-list NAME` prefix. Every line gets a sequence number (10, 20, 30, ...), so "
            "later you can insert a line between two others (`15 permit ...`) or delete one "
            "(`no 20`). Type `exit` to go back.\n\n"
            "Typing the command again for an existing list re-opens it; the existing lines stay."),
        "params": [
            ("kind", "`standard` = match the source address only; `extended` = match protocol, "
                     "source, destination and ports."),
            ("name", "Name of the list: letters, digits, `_`, `.` and `-`, up to 64 characters."),
        ],
        "setup": _BASE,
        "example": [
            "configure terminal",
            "ip access-list standard LAN-IN",
            " remark no internet for the tablet",
            " deny host 192.168.1.77",
            " permit any",
            " exit",
            "interface re0",
            " ip access-group LAN-IN in",
            " exit",
            "commit",
            "end",
        ],
        "output": "ip access-list standard LAN-IN\n 10 remark no internet for the tablet\n"
                  " 20 deny host 192.168.1.77\n 30 permit any",
        "undo": "`no ip access-list standard LAN-IN` deletes the whole list. Remove it from "
                "interfaces (`no ip access-group in`) and NAT rules first.",
        "notes": [
            "A list cannot change its kind: `% Access-list X exists as a standard list` means you "
            "used the other keyword. Delete it first if you really want to change it.",
            "Avoid purely numeric names; use the numbered `access-list` command for numbers.",
        ],
        "see": ["[<seq:int(1-2147483647)>] " + _STD, "[<seq:int(1-2147483647)>] " + _EXT,
                "no <seq:int(1-2147483647)>", "ip access-group <acl:acl> {dir:in|out}"],
    },
    "[<seq:int(1-2147483647)>] " + _STD: {
        "topic": "acl",
        "title": "permit / deny (standard named ACL entry)",
        "summary": "Adds a permit or deny line, matching the source address, to a named standard "
                   "access list.",
        "details": (
            "Type it inside `ip access-list standard NAME`. Without a sequence number the line "
            "is added at the end (next multiple of 10). With a number the line is placed at "
            "that position, which is how you **insert** a line between two others: `15 deny "
            "host 192.168.1.78` goes between lines 10 and 20. Using the number of an existing "
            "line **replaces** that line.\n\n" + _ORDER + "\n\n" + _WILDCARD),
        "params": [("seq", "Optional position (sequence number) of the line. Default: after the last line, "
                           "rounded up to the next 10.")] + _STD_PARAMS,
        "setup": _BASE,
        "example": [
            "configure terminal",
            "ip access-list standard LAN-IN",
            " deny host 192.168.1.77",
            " permit any",
            " 15 deny host 192.168.1.78",
            " exit",
            "interface re0",
            " ip access-group LAN-IN in",
            " exit",
            "commit",
            "end",
            "show access-lists LAN-IN",
        ],
        "expect": ["15 deny host 192.168.1.78"],
        "output": "Standard IP access list LAN-IN\n    10 deny host 192.168.1.77\n"
                  "    15 deny host 192.168.1.78\n    20 permit any",
        "undo": "`no SEQ` (e.g. `no 15`) inside the list mode deletes one line.",
        "notes": ["Leave gaps between numbers (the default 10, 20, 30 does) so you can insert lines later."],
        "see": ["ip access-list {kind:standard|extended} <name:acl>", "no <seq:int(1-2147483647)>",
                "show access-lists [<acl:acl>]"],
    },
    "[<seq:int(1-2147483647)>] " + _EXT: {
        "topic": "acl",
        "title": "permit / deny (extended named ACL entry)",
        "summary": "Adds a permit or deny line, matching protocol, addresses and ports, to a named "
                   "extended access list.",
        "details": (
            "Type it inside `ip access-list extended NAME`. The line is written like a numbered "
            "extended ACL line, just without `access-list NUMBER` in front. Without a sequence "
            "number it is added at the end; with a number it is inserted at that position (or "
            "replaces the line with that number).\n\n"
            "The example lets the LAN use only DHCP, DNS, web and ping, and logs everything else "
            "it blocks.\n\n" + _ORDER),
        "params": [("seq", "Optional position (sequence number) of the line. Default: after the last line, "
                           "rounded up to the next 10.")] + _EXT_PARAMS,
        "setup": _BASE,
        "example": [
            "configure terminal",
            "ip access-list extended WEB-ONLY",
            " remark DHCP and DNS",
            " permit udp any any eq 67",
            " permit udp any any eq domain",
            " permit tcp any any eq domain",
            " remark web and ping",
            " permit tcp any any eq www",
            " permit tcp any any eq 443",
            " permit icmp any any",
            " deny ip any any log",
            " exit",
            "interface re0",
            " ip access-group WEB-ONLY in",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no SEQ` inside the list mode deletes one line; `no ip access-list extended NAME` "
                "deletes the list.",
        "notes": [
            "`deny ip any any log` at the end does the same as the implicit deny, but logs what is "
            "blocked - handy while you test a new ACL.",
            "Other examples: `permit tcp any any range 5000 5100`, `permit udp any any gt 1023`, "
            "`permit tcp any any established`, `permit gre any any`.",
        ],
        "see": ["ip access-list {kind:standard|extended} <name:acl>", "no <seq:int(1-2147483647)>",
                "ip access-group <acl:acl> {dir:in|out}", "show pf {what:rules|nat|info|states}"],
    },
    "[<seq:int(1-2147483647)>] remark <text:line>": {
        "topic": "acl",
        "title": "remark (named ACL)",
        "summary": "Adds a comment line to a named access list.",
        "details": (
            "Works in both standard and extended named lists. Like a permit/deny line, a remark "
            "gets a sequence number: without one it goes to the end, with one (e.g. `5 remark "
            "...`) you can put it in front of the lines it explains. Remarks never match traffic."),
        "params": [
            ("seq", "Optional position of the remark."),
            ("text", "The comment, up to 200 characters: letters, digits, spaces and basic "
                     "punctuation (no quotes, `$` or backslash)."),
        ],
        "setup": _NAMED,
        "example": [
            "configure terminal",
            "ip access-list extended LAN-IN",
            " 5 remark only the admin PC may use SSH",
            " exit",
            "commit",
            "end",
            "show access-lists LAN-IN",
        ],
        "expect": ["5 remark only the admin PC may use SSH"],
        "undo": "`no SEQ` (e.g. `no 5`) deletes the remark.",
        "see": ["ip access-list {kind:standard|extended} <name:acl>",
                "access-list ( <num:aclnum(std)> | <num:aclnum(ext)> ) remark <text:line>"],
    },
    "no <seq:int(1-2147483647)>": {
        "topic": "acl",
        "title": "no <seq> (delete a named ACL line)",
        "summary": "Deletes one line, by its sequence number, from a named access list.",
        "details": (
            "Type it inside `ip access-list standard|extended NAME`. Look up the numbers first "
            "with `show access-lists NAME`. The other lines keep their numbers.\n\n"
            "The example removes the line that blocked SSH for everybody except the admin PC."),
        "params": [("seq", "Sequence number of the line to delete.")],
        "setup": _NAMED,
        "example": [
            "show access-lists LAN-IN",
            "configure terminal",
            "ip access-list extended LAN-IN",
            " no 20",
            " exit",
            "commit",
            "end",
            "show access-lists LAN-IN",
        ],
        "output": "Extended IP access list LAN-IN\n"
                  "    10 permit tcp host 192.168.1.10 host 192.168.1.1 eq 22\n"
                  "    30 permit ip any any",
        "notes": ["`% Sequence N not found` means the list has no line with that number."],
        "see": ["show access-lists [<acl:acl>]", "[<seq:int(1-2147483647)>] " + _EXT],
    },
    "ip nat inside source list <acl:acl> ( interface <ifname:iface> | pool <pool:natpool> ) [overload]": {
        "topic": "nat",
        "title": "ip nat inside source list",
        "summary": "Translates the source address of inside traffic selected by an access list to "
                   "the address of an outside interface (or a pool), so many devices can share one "
                   "public address.",
        "details": (
            "Your LAN uses private addresses (192.168.x.x) that do not work on the internet. "
            "**NAT overload** (also called **PAT**) rewrites the source of every outgoing packet "
            "to the router's public address and remembers the connection, so replies find their "
            "way back. This is what you want on almost every home or office router. You need:\n\n"
            "1. `ip nat inside` on the LAN interface(s) and `ip nat outside` on the WAN interface,\n"
            "2. an ACL that says *who* is translated (`permit` = translate, `deny` = don't),\n"
            "3. this command.\n\n"
            "With `interface` the router always uses the interface's current address, which is "
            "right for DHCP and PPPoE. With `pool` it uses the addresses of an `ip nat pool` "
            "instead, on every `ip nat outside` interface.\n\n"
            "**Several ISPs:** the same ACL can be translated on more than one interface, e.g. "
            "`... interface dialer1 overload` and `... interface dialer2 overload`. Each packet "
            "gets the address of the interface it actually leaves through, which is required for "
            "ISP failover with policy routing."),
        "params": [
            ("acl", "Access list (number or name) that selects the inside addresses to translate."),
            ("ifname", "The outside interface whose address is used, e.g. `re1` or `dialer1`."),
            ("pool", "Instead of an interface: the name of an `ip nat pool`."),
            ("overload", "Share the address(es) between many devices by also translating ports "
                         "(PAT). On this router translation always works this way, but type "
                         "`overload` anyway: it is the standard form."),
        ],
        "setup": _BASE,
        "example": [
            "configure terminal",
            "access-list 1 permit 192.168.1.0 0.0.0.255",
            "ip nat inside source list 1 interface re1 overload",
            "commit",
            "end",
            "show running-config | include nat",
        ],
        "expect": ["ip nat inside source list 1 interface re1 overload"],
        "output": " ip nat inside\n ip nat outside\nip nat inside source list 1 interface re1 overload",
        "undo": "`no ip nat inside source list 1 interface re1` (the `overload` keyword is optional when removing).",
        "notes": [
            "Create the ACL first; otherwise you get `% Warning: access-list N is not defined yet` "
            "and the commit fails until it exists.",
            "Nothing is translated unless at least one interface has `ip nat outside` "
            "(commit shows a warning).",
            "Inside devices excluded with a `deny` line keep their private source address, which "
            "the internet will not answer - use that only for traffic to VPN/partner networks.",
        ],
        "see": ["ip nat {role:inside|outside}", "access-list <num:aclnum(std)> " + _STD,
                "show ip nat translations", "set interface <ifs:ifaces>",
                "ip nat pool <name:natpool> <start:ipv4> <end:ipv4> ( netmask <mask:mask> | "
                "prefix-length <plen:int(1-32)> )"],
    },
    "ip nat inside source static <local:ipv4> <glob:ipv4>": {
        "topic": "nat",
        "title": "ip nat inside source static (1:1 NAT)",
        "summary": "Gives one inside device its own public address, in both directions (static 1:1 NAT).",
        "details": (
            "Use it when your ISP gave you several public addresses and a server inside should "
            "*be* one of them: everything it sends leaves with that public address, and "
            "everything the internet sends to that public address goes to the server.\n\n"
            "The firewall on the `ip nat outside` interfaces is opened for **all** traffic to "
            "that server, so the server must be secured itself (or protected with an ACL). If "
            "you only need a few ports, port forwarding (`ip nat inside source static tcp ...`) "
            "is safer.\n\n"
            "The translation is applied on every `ip nat outside` interface."),
        "params": [
            ("local", "The inside (private) address of the device, e.g. `192.168.1.20`."),
            ("glob", "The public address it gets, e.g. `203.0.113.11`. Your ISP must route it to you."),
        ],
        "setup": _PUBLIC,
        "example": [
            "configure terminal",
            "ip nat inside source static 192.168.1.20 203.0.113.11",
            "commit",
            "end",
        ],
        "undo": "`no ip nat inside source static 192.168.1.20 203.0.113.11`.",
        "notes": ["Give the server a fixed inside address (static DHCP binding or manual "
                  "configuration), otherwise the mapping points to the wrong device after a change."],
        "see": ["ip nat inside source static {proto:tcp|udp} <local:ipv4> <lport:port> "
                "( <glob:ipv4> | interface <ifname:iface> ) <gport:port>",
                "ip nat {role:inside|outside}", "show ip nat translations"],
    },
    "ip nat inside source static {proto:tcp|udp} <local:ipv4> <lport:port> "
    "( <glob:ipv4> | interface <ifname:iface> ) <gport:port>": {
        "topic": "nat",
        "title": "ip nat inside source static tcp|udp (port forwarding)",
        "summary": "Forwards one TCP or UDP port of the router's public address to a device inside "
                   "(port forwarding).",
        "details": (
            "Normally nobody on the internet can start a connection to your LAN. A **port "
            "forward** makes one exception: \"connections to my public address on port X go to "
            "this inside device on port Y\". Typical uses: a web server, a game server, a camera "
            "recorder.\n\n"
            "Use `interface re1` (or `interface dialer1`) when your public address comes from "
            "DHCP or PPPoE; the forward follows the address when it changes. With a fixed public "
            "address you can write the address instead; then the forward is applied on every "
            "`ip nat outside` interface.\n\n"
            "The firewall opening for the forwarded port is created automatically."),
        "params": [
            ("proto", "`tcp` or `udp` (check the manual of the application; some need both - add two forwards)."),
            ("local", "Inside address of the device, e.g. `192.168.1.20`."),
            ("lport", "Port on the inside device. A number or a name like `www`, `https`, `ssh`."),
            ("glob", "A fixed public address to forward from."),
            ("ifname", "After `interface`: forward from the current address of this outside interface."),
            ("gport", "Port the internet connects to. It may differ from `lport` (e.g. outside 8443 -> inside 443)."),
        ],
        "setup": _BASE,
        "example": [
            "configure terminal",
            "ip nat inside source static tcp 192.168.1.20 80 interface re1 80",
            "ip nat inside source static tcp 192.168.1.20 443 interface re1 8443",
            "ip nat inside source static udp 192.168.1.30 27015 interface re1 27015",
            "commit",
            "end",
            "show running-config | include static",
        ],
        "expect": ["ip nat inside source static tcp 192.168.1.20 443 interface re1 8443"],
        "undo": "`no ip nat inside source static tcp 192.168.1.20 443 interface re1 8443`.",
        "notes": [
            "Each outside port can be forwarded only once per protocol; typing a forward for the "
            "same outside port again replaces the old one.",
            "Give the server a fixed address (static DHCP binding), otherwise the forward breaks "
            "when its address changes.",
            "Testing from inside the LAN with the public address usually does not work; test "
            "from outside (e.g. a phone on mobile data).",
        ],
        "see": ["ip nat inside source static <local:ipv4> <glob:ipv4>", "ip nat {role:inside|outside}",
                "show ip nat translations"],
    },
    "ip nat pool <name:natpool> <start:ipv4> <end:ipv4> ( netmask <mask:mask> | prefix-length "
    "<plen:int(1-32)> )": {
        "topic": "nat",
        "title": "ip nat pool",
        "summary": "Defines a range of public addresses that NAT can translate inside addresses to.",
        "details": (
            "Only needed when your ISP gave you a block of public addresses and you want the LAN "
            "to use some of them instead of the interface address. Use the pool with "
            "`ip nat inside source list ACL pool NAME overload`. Connections are spread over "
            "the addresses of the pool; one inside device always keeps the same public address.\n\n"
            "The netmask (or prefix length) describes the public network the addresses belong "
            "to; the router translates to exactly the addresses from start to end. Typing the "
            "command again with the same name replaces the pool."),
        "params": [
            ("name", "Any name you choose, e.g. `PUBLIC`."),
            ("start", "First address of the pool."),
            ("end", "Last address of the pool (at most 256 addresses, start <= end)."),
            ("mask", "After `netmask`: the subnet mask of the public network, e.g. `255.255.255.248`."),
            ("plen", "After `prefix-length`: the same as a number, e.g. `29`."),
        ],
        "setup": _PUBLIC,
        "example": [
            "configure terminal",
            "ip nat pool PUBLIC 203.0.113.12 203.0.113.14 netmask 255.255.255.248",
            "access-list 2 permit 192.168.1.0 0.0.0.255",
            "ip nat inside source list 2 pool PUBLIC overload",
            "commit",
            "end",
        ],
        "output": "ip nat pool PUBLIC 203.0.113.12 203.0.113.14 netmask 255.255.255.248\n"
                  "ip nat inside source list 2 pool PUBLIC overload",
        "undo": "Remove the NAT rule that uses it (`no ip nat inside source list 2 pool PUBLIC`), "
                "then `no ip nat pool PUBLIC`.",
        "notes": ["Do not put the router's own interface address in the pool."],
        "see": ["ip nat inside source list <acl:acl> ( interface <ifname:iface> | pool <pool:natpool> ) [overload]",
                "no ip nat pool <name:natpool>"],
    },
    "no ip nat pool <name:natpool>": {
        "topic": "nat",
        "title": "no ip nat pool",
        "summary": "Deletes a NAT address pool.",
        "details": "A pool that is still used by an `ip nat inside source list ... pool` rule cannot be "
                   "deleted: remove the rule first, as in the example.",
        "params": [("name", "Name of the pool.")],
        "setup": _PUBLIC[:-2] + [
            "ip nat pool PUBLIC 203.0.113.12 203.0.113.14 netmask 255.255.255.248",
            "access-list 2 permit 192.168.1.0 0.0.0.255",
            "ip nat inside source list 2 pool PUBLIC overload",
            "commit", "end",
        ],
        "example": [
            "configure terminal",
            "no ip nat inside source list 2 pool PUBLIC",
            "no ip nat pool PUBLIC",
            "commit",
            "end",
        ],
        "notes": ["`% Pool NAME is in use by a NAT rule` means a NAT rule still refers to it."],
        "see": ["ip nat pool <name:natpool> <start:ipv4> <end:ipv4> ( netmask <mask:mask> | "
                "prefix-length <plen:int(1-32)> )"],
    },
}
