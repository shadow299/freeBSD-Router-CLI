"""Detailed documentation for routercli/cli/commands/global_cmds.py (see tools/cmdref/__init__.py)."""

_ROUTE = "ip route <net:ipv4> <mask:mask> ( <nh:ipv4> | <ifname:iface> | Null0 ) [<dist:int(1-255)>]"
_ROUTE6 = "ipv6 route <pfx:ipv6pfx> ( <nh:ipv6> | <ifname:iface> | Null0 )"
_COMMIT = "commit [confirmed [<minutes:int(1-60)>]] [comment <text:line>]"
_SHOWRUN = "show running-config [interface <ifname:iface>]"
_NAMESERVER = "ip name-server <a:ip> [<b:ip> [<c:ip>]]"
_IPADDR = "ip address <addr:ipv4> <mask:mask> [secondary]"

# LAN on re0 and a static WAN address on re1, committed.
_LAN_WAN = [
    "configure terminal",
    "interface re0", " ip address 192.168.1.1 255.255.255.0", " exit",
    "interface re1", " ip address 203.0.113.2 255.255.255.252", " exit",
]

DOCS = {
    # ------------------------------------------------------------------ session
    "exit": {
        "topic": "session",
        "title": "exit (configuration modes)",
        "summary": "Goes back one level: from a sub-mode (interface, DHCP pool, router ...) to global "
                   "configuration, and from global configuration to privileged EXEC mode.",
        "details": (
            "Configuration modes are nested. `interface re0` takes you from `router(config)#` to "
            "`router(config-if)#`; `exit` brings you back to `router(config)#` so you can configure "
            "something else. Typing `exit` once more in `router(config)#` leaves configuration mode "
            "and returns to `router#`.\n\n"
            "Leaving a sub-mode never loses anything: your changes stay in the *candidate* "
            "configuration until you `commit` them. Only when you leave configuration mode "
            "completely does the router check for uncommitted changes. It then asks whether to "
            "commit them (`yes`), throw them away (`no`) or stay in configuration mode (`cancel`, the "
            "default)."),
        "example": [
            "configure terminal",
            "interface re0",
            " ip address 192.168.1.1 255.255.255.0",
            " exit",
            "commit",
            "exit",
        ],
        "notes": [
            "You do not always need `exit` between sub-modes: typing a global command such as "
            "`interface re1` inside `router(config-if)#` switches there directly.",
            "In a script (non-interactive use) uncommitted changes are discarded with a warning "
            "when you leave configuration mode, so always `commit` first.",
        ],
        "see": ["end", "configure [terminal]", _COMMIT],
    },
    "end": {
        "topic": "session",
        "summary": "Leaves configuration mode from any sub-mode and returns straight to privileged "
                   "EXEC mode (`router#`).",
        "details": (
            "`end` is a shortcut for typing `exit` several times. Use it when you have finished "
            "configuring and want to run `show` commands or `write memory`.\n\n"
            "If there are uncommitted changes, the router asks whether to commit them first "
            "(`yes`), discard them (`no`) or stay in configuration mode (`cancel`, the default). "
            "The good habit is: make changes, `commit`, then `end`."),
        "example": [
            "configure terminal",
            "interface re0",
            " description LAN switch",
            " commit",
            " end",
        ],
        "notes": ["`end` does not save to the startup configuration. Use `write memory` afterwards "
                  "if the change should survive a reboot."],
        "see": ["exit", _COMMIT, "( write [memory] | copy running-config startup-config )"],
    },
    # ------------------------------------------------------------------ system
    "hostname <name:word>": {
        "topic": "system",
        "summary": "Sets the router's name, which appears in the prompt, in logs and in the system "
                   "host name.",
        "details": (
            "Give each router a name that tells you where you are, for example `edge1` or "
            "`office-gw`. The prompt changes as soon as you type the command; the system host name "
            "is updated when you `commit`.\n\n"
            "If you also set `ip domain-name`, the full system name becomes `name.domain` "
            "(for example `edge1.example.com`)."),
        "params": [("name", "Letters, digits and `-` only, at most 63 characters; it may not start "
                            "or end with `-`. No dots: put the domain into `ip domain-name`.")],
        "example": [
            "configure terminal",
            "hostname edge1",
            "commit",
            "end",
        ],
        "output": "edge1#",
        "undo": "Set another name with `hostname`; the default name is `router`.",
        "see": ["( ip domain-name | ip domain name ) <domain:word>"],
    },
    "( ip domain-name | ip domain name ) <domain:word>": {
        "topic": "system",
        "title": "ip domain-name",
        "summary": "Sets the default DNS domain of your network, e.g. `example.com`.",
        "details": (
            "The domain name is used in several places:\n\n"
            "* the router's full name becomes `hostname.domain`;\n"
            "* the router's built-in DNS server answers for this domain itself, so DHCP clients "
            "can be reached by name (a PC that calls itself `laptop` becomes `laptop.example.com`);\n"
            "* DHCP pools hand it out to clients as their search domain, unless the pool has its "
            "own `domain-name`.\n\n"
            "For a home or small office network a private name such as `home.lan` is fine; you do "
            "not need to own it. Both spellings `ip domain-name` and `ip domain name` work."),
        "params": [("domain", "A DNS name such as `example.com` or `home.lan`: letters, digits, `-` "
                              "and dots.")],
        "example": [
            "configure terminal",
            "ip domain-name example.com",
            "commit",
            "end",
        ],
        "undo": "`no ip domain-name`.",
        "notes": ["Because the router answers all queries for this domain itself, do not use the "
                  "domain of your public web site here, or the router will not find your web "
                  "server's public records."],
        "see": ["hostname <name:word>", "domain-name <domain:word>", "ip dns server"],
    },
    "enable secret ( [0] <password:line> | 9 <hash:line> )": {
        "topic": "system",
        "title": "enable secret",
        "summary": "Sets the password that the `enable` command asks for before it gives you "
                   "privileged (configuration) access.",
        "details": (
            "Choose a strong password of at least 8 characters. The router never stores it in "
            "clear text: it is converted to a one-way scrypt hash, and `show running-config` "
            "shows only that hash (`enable secret 9 scrypt$...`).\n\n"
            "The new password is valid after `commit`. Test it in a second session (`disable`, "
            "then `enable`) before you close the session you are working in.\n\n"
            "The `9` form takes an existing hash, for example one copied from `show "
            "running-config` of another router, so both routers get the same password."),
        "params": [
            ("0", "Optional: says that the following text is a clear-text password (the default)."),
            ("password", "The new password, at least 8 characters. Stick to letters, digits and "
                         "simple punctuation; avoid quotes, `$` and the `|` character, and do not end "
                         "it with `?` (that shows help instead)."),
            ("9", "Says that the following text is an already hashed (scrypt) secret."),
            ("hash", "A hash exactly as shown by `show running-config` after `enable secret 9`."),
        ],
        "example": [
            "configure terminal",
            "enable secret MyStr0ngEnable",
            "commit",
            "end",
        ],
        "output": "enable secret 9 scrypt$16384$8$1$...",
        "undo": "You cannot remove the enable secret (`no enable secret` is refused, because nobody "
                "could reach privileged mode any more). Set a new one instead.",
        "notes": [
            "This only changes the `enable` password. The login passwords of the `router` and "
            "`root` accounts are changed as root with `passwd router` / `passwd root`.",
            "Spaces inside the password are allowed, but several spaces in a row count as one.",
        ],
        "see": ["enable"],
    },
    "banner motd <text:line>": {
        "topic": "system",
        "title": "banner motd",
        "summary": "Sets the \"message of the day\" that is shown to everyone who logs in to the CLI.",
        "details": (
            "Typical use is a legal warning such as `Authorized access only`. The text is shown "
            "when an interactive CLI session starts.\n\n"
            "Like on Cisco you may wrap the text in a delimiter character, e.g. `banner motd "
            "^Authorized access only^` or `#...#`: if the first and last character are the same "
            "and not a letter or digit, they are removed. To get several lines, type `\\n` where a "
            "new line should start."),
        "params": [("text", "The message, up to the end of the line. Use simple characters; "
                            "`\\n` starts a new line.")],
        "example": [
            "configure terminal",
            "banner motd Authorized access only. All activity is logged.",
            "commit",
            "end",
        ],
        "output": "banner motd ^Authorized access only. All activity is logged.^",
        "undo": "`no banner motd`.",
        "notes": ["A ` | ` (space, bar) in the text is taken as an output filter, and a text ending "
                  "in `?` shows help instead, so avoid both."],
        "see": ["no banner motd"],
    },
    "no banner motd": {
        "topic": "system",
        "summary": "Removes the login banner.",
        "details": "After `commit` no message is shown at login any more.",
        "setup": ["configure terminal", "banner motd Authorized access only", "commit", "end"],
        "example": [
            "configure terminal",
            "no banner motd",
            "commit",
            "end",
        ],
        "see": ["banner motd <text:line>"],
    },
    "ip routing": {
        "topic": "system",
        "summary": "Turns IPv4 packet forwarding between interfaces on (the default).",
        "details": (
            "Forwarding is what makes the box a router: packets that arrive on one interface "
            "(for example the LAN) and are meant for another network are sent out of another "
            "interface (for example the WAN). It is on by default, so you normally never type "
            "this command.\n\n"
            "`no ip routing` turns forwarding off. The router then still answers on its own "
            "addresses (you can log in, ping it), but your LAN loses internet access. "
            "`show running-config` shows `no ip routing` when forwarding is off."),
        "setup": ["configure terminal", "no ip routing", "commit", "end"],
        "example": [
            "configure terminal",
            "ip routing",
            "commit",
            "end",
        ],
        "undo": "`no ip routing` (only for special cases, e.g. a lab box that must not route).",
        "notes": ["The setting is applied to the kernel (`net.inet.ip.forwarding`) immediately, on "
                  "every commit and at every boot, so no reboot or manual `sysctl` is needed."],
        "see": ["ipv6 unicast-routing", "show ip route [{proto:connected|static|rip|ospf|bgp}]"],
    },
    "ipv6 unicast-routing": {
        "topic": "ipv6",
        "summary": "Turns IPv6 packet forwarding between interfaces on (it is off by default).",
        "details": (
            "IPv4 forwarding is on by default, IPv6 forwarding is not. If you give your interfaces "
            "IPv6 addresses and want the router to pass IPv6 traffic between them, enable it "
            "with this command.\n\n"
            "Without it the router only uses IPv6 for itself (e.g. you can ping its IPv6 "
            "addresses), but does not route IPv6 for other devices."),
        "example": [
            "configure terminal",
            "ipv6 unicast-routing",
            "interface re0",
            " ipv6 address 2001:db8:1::1/64",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no ipv6 unicast-routing`.",
        "see": ["ipv6 address <addr:ipv6pfx>", _ROUTE6, "show ipv6 route"],
    },
    "ntp server <server:host>": {
        "topic": "system",
        "summary": "Adds a time server, so the router keeps its clock correct over the network.",
        "details": (
            "A correct clock matters for log messages and certificates. Add one or more NTP "
            "servers; as soon as at least one is configured, the NTP service (ntpd) is started and "
            "the clock is set when the router boots. With no NTP server, ntpd is not run.\n\n"
            "Repeat the command to add more servers (two to four is a good number). Public "
            "choices are e.g. `pool.ntp.org` or your ISP's time server. Using a name needs working "
            "DNS (`ip name-server`)."),
        "params": [("server", "Host name (e.g. `pool.ntp.org`) or IP address of the time server.")],
        "example": [
            "configure terminal",
            "ip name-server 1.1.1.1",
            "ntp server pool.ntp.org",
            "ntp server 198.51.100.123",
            "commit",
            "end",
        ],
        "undo": "`no ntp server NAME` removes one server.",
        "see": ["show ntp associations", "show clock", _NAMESERVER],
    },
    # ------------------------------------------------------------------ dns
    _NAMESERVER: {
        "topic": "dns",
        "title": "ip name-server",
        "summary": "Sets the upstream DNS servers that the router uses to look up names.",
        "details": (
            "The router itself needs DNS (for `ping www.example.com`, NTP server names, ...). With "
            "`ip dns server` on (the default) it is also the DNS server of your LAN: clients ask "
            "the router, and the router forwards the question to the servers configured here and "
            "caches the answer.\n\n"
            "Without `ip name-server` the router uses the DNS servers it learns from the ISP "
            "(`ip address dhcp` or `ppp ipcp dns request`). Configure your own servers when you "
            "prefer a specific provider, or when you use PPPoE failover, so DNS keeps working "
            "when one ISP is down.\n\n"
            "You can give up to three servers per command and repeat the command; at most 6 are "
            "kept. New servers are added after the existing ones."),
        "params": [
            ("a", "IPv4 or IPv6 address of a DNS server, e.g. `1.1.1.1`."),
            ("b", "Optional second server."),
            ("c", "Optional third server."),
        ],
        "example": [
            "configure terminal",
            "ip name-server 1.1.1.1 9.9.9.9",
            "commit",
            "end",
        ],
        "output": "ip name-server 1.1.1.1 9.9.9.9",
        "undo": "`no ip name-server 9.9.9.9` removes the listed server(s); `no ip name-server` "
                "removes all.",
        "notes": ["Give IP addresses, not names: the router cannot look up the name of its own DNS "
                  "server."],
        "see": ["no ip name-server", "ip dns server", "show hosts", "ppp ipcp dns request"],
    },
    "no ip name-server": {
        "topic": "dns",
        "summary": "Removes all configured DNS servers.",
        "details": (
            "Afterwards the router uses the DNS servers learned from the ISP again (if any). To "
            "remove only some servers, list them: `no ip name-server 9.9.9.9`."),
        "setup": ["configure terminal", "ip name-server 1.1.1.1 9.9.9.9", "commit", "end"],
        "example": [
            "configure terminal",
            "no ip name-server",
            "commit",
            "end",
        ],
        "notes": ["PPPoE dialers need DNS: if you use `interface dialerN` without `ppp ipcp dns "
                  "request`, keep at least one `ip name-server`."],
        "see": [_NAMESERVER],
    },
    "ip dns server": {
        "topic": "dns",
        "summary": "Makes the router a caching DNS server (forwarder) for your LAN; this is on by "
                   "default.",
        "details": (
            "The DNS service is provided by **dnsmasq**, the same program that runs the DHCP "
            "server. Clients send their DNS questions to the router, the router asks the "
            "upstream servers (`ip name-server`, or the ISP's) and remembers the answers, which "
            "makes browsing a little faster.\n\n"
            "It also answers names you define with `ip host`, and names of DHCP clients in your "
            "`ip domain-name`. DHCP pools without a `dns-server` line automatically tell clients "
            "to use the router as their DNS server.\n\n"
            "DNS is only answered on inside interfaces, never on interfaces with `ip nat outside`, "
            "so the internet cannot use your router as an open resolver."),
        "setup": ["configure terminal", "no ip dns server", "commit", "end"],
        "example": [
            "configure terminal",
            "ip dns server",
            "commit",
            "end",
        ],
        "undo": "`no ip dns server` turns the DNS service off. DHCP keeps working, but clients "
                "then need a `dns-server` in their DHCP pool (e.g. `dns-server 1.1.1.1`).",
        "see": [_NAMESERVER, "ip host <name:word> <addr:ip>", "dns-server <d1:ipv4> [<d2:ipv4> [<d3:ipv4>]]"],
    },
    "ip host <name:word> <addr:ip>": {
        "topic": "dns",
        "title": "ip host",
        "summary": "Adds a fixed name-to-address entry, like a line in a hosts file.",
        "details": (
            "Use it to give your own devices names, e.g. `nas` or `printer.example.com`. The "
            "router's DNS server (`ip dns server`) answers these names to all LAN clients, and "
            "the router can use them itself (`ping nas`).\n\n"
            "Each name has one address. Typing the command again for the same name replaces the "
            "address."),
        "params": [
            ("name", "A host name or full name, e.g. `nas` or `nas.example.com` (letters, digits, "
                     "`-` and dots)."),
            ("addr", "The IPv4 or IPv6 address the name stands for."),
        ],
        "example": [
            "configure terminal",
            "ip host nas.example.com 192.168.1.20",
            "commit",
            "end",
            "show hosts",
        ],
        "undo": "`no ip host NAME`.",
        "notes": ["For devices that get their address by DHCP, a `static-bind` with a host name in "
                  "the DHCP pool is usually easier: it fixes the address and the name in one line."],
        "see": ["no ip host <name:word>", "show hosts", "ip dns server",
                "static-bind <mac:mac> <addr:ipv4> [<hostname:word>]"],
    },
    "no ip host <name:word>": {
        "topic": "dns",
        "title": "no ip host",
        "summary": "Deletes a name entry created with `ip host`.",
        "details": "Only the name is needed; the address can be left out.",
        "params": [("name", "The name exactly as configured.")],
        "setup": ["configure terminal", "ip host nas.example.com 192.168.1.20", "commit", "end"],
        "example": [
            "configure terminal",
            "no ip host nas.example.com",
            "commit",
            "end",
        ],
        "see": ["ip host <name:word> <addr:ip>"],
    },
    # ------------------------------------------------------------------ interfaces
    "interface <ifname:iface>": {
        "topic": "interfaces",
        "title": "interface",
        "summary": "Selects an interface (network port, VLAN, PPPoE dialer or loopback) and enters "
                   "interface configuration mode for it.",
        "details": (
            "Everything about one port (address, description, NAT role, ...) is configured "
            "inside `router(config-if)#`. The kind of interface depends on the name:\n\n"
            "* **A physical port** such as `re0`, `em1`, `igb0`. `show ip interface brief` lists "
            "the ports of your box.\n"
            "* **A VLAN subinterface**: port name, dot, VLAN number, e.g. `re0.10`. It is created "
            "automatically and sends and receives frames tagged with VLAN 10 on `re0`. The number "
            "after the dot *is* the 802.1Q tag (1-4094); the switch port must carry that VLAN "
            "tagged.\n"
            "* **A PPPoE dialer** `dialer0`...`dialer255` (also typed `Dialer1`): the logical "
            "internet connection of a PPPoE line.\n"
            "* **A loopback** `lo1`, `lo2`, ...: a virtual interface that is always up, used e.g. "
            "for a stable router ID. `lo0` is reserved by the system.\n\n"
            "Just entering an interface and leaving it again without changing anything does not "
            "add it to the configuration."),
        "params": [("ifname", "The interface name, e.g. `re0`, `re0.10`, `dialer1`, `lo1`.")],
        "example": [
            "configure terminal",
            "interface re0",
            " description LAN",
            " ip address 192.168.1.1 255.255.255.0",
            " exit",
            "interface re0.10",
            " description Guest VLAN",
            " ip address 192.168.10.1 255.255.255.0",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no interface NAME` deletes the whole configuration of that interface (and of its "
                "VLAN subinterfaces, e.g. `no interface re0` also removes `re0.10`). For a VLAN or "
                "dialer the interface itself disappears; a physical port stays but is unconfigured.",
        "notes": [
            "A typo in a port name (e.g. `re5` on a box that has no `re5`) only gives a warning; the "
            "configuration is accepted but will not work until such a port exists.",
            "Dialers have no subinterfaces. For PPPoE over a VLAN put `pppoe-client` on the VLAN "
            "port, e.g. `interface re1.35`.",
        ],
        "see": [_IPADDR, "encapsulation dot1Q <vid:int(1-4094)>", "show ip interface brief",
                "dialer pool <pool:int(1-255)>", _SHOWRUN],
    },
    # ------------------------------------------------------------------ static routes
    _ROUTE: {
        "topic": "static",
        "title": "ip route",
        "summary": "Adds a static IPv4 route: traffic for a network is sent to a given next-hop "
                   "router, out of an interface, or dropped.",
        "details": (
            "The router already knows the networks on its own interfaces. For everything else it "
            "needs routes. The most important one is the **default route** `0.0.0.0 0.0.0.0`, "
            "which means \"everything else, i.e. the internet\". With a static WAN address you "
            "point it at the ISP's gateway; with `ip address dhcp` or PPPoE you usually get it "
            "automatically or point it at the dialer (`ip route 0.0.0.0 0.0.0.0 dialer1`).\n\n"
            "Other static routes reach networks behind another router in your LAN, e.g. "
            "`10.20.0.0/16` behind `192.168.1.254`. `Null0` silently drops the traffic (a "
            "\"black hole\").\n\n"
            "**PPPoE failover:** you may add a second route to the same network through another "
            "dialer with a higher *distance*, e.g. `ip route 0.0.0.0 0.0.0.0 dialer1` and "
            "`ip route 0.0.0.0 0.0.0.0 dialer2 250`. This *floating* route is only used while "
            "`dialer1` is down; when dialer1 reconnects, traffic moves back."),
        "params": [
            ("net", "Destination network address, e.g. `10.20.0.0` (`0.0.0.0` for the default route)."),
            ("mask", "Destination subnet mask, e.g. `255.255.0.0` (`0.0.0.0` for the default route)."),
            ("nh", "Next-hop: the IP address of the neighbouring router, which must be in one of your "
                   "connected networks."),
            ("ifname", "Send directly out of this interface. Mainly used with dialers (`dialer1`), "
                       "whose next-hop is not known in advance."),
            ("Null0", "Drop the traffic."),
            ("dist", "Administrative distance 1-255 (default 1); lower wins. **Only allowed for "
                     "routes via dialer interfaces** (PPPoE failover)."),
        ],
        "example": _LAN_WAN + [
            "ip route 0.0.0.0 0.0.0.0 203.0.113.1",
            "ip route 10.20.0.0 255.255.0.0 192.168.1.254",
            "commit",
            "end",
            "show ip route static",
        ],
        "undo": "`no ip route NET MASK` removes all routes to that network; add the target "
                "(`no ip route NET MASK NEXTHOP`) to remove only one of them.",
        "notes": [
            "There is only one default route, unless all of them go via dialers: a new "
            "`ip route 0.0.0.0 0.0.0.0 ...` replaces the old one.",
            "A default route needs a next-hop address or a dialer; `ip route 0.0.0.0 0.0.0.0 re1` "
            "is refused because the router would not know which gateway to use.",
            "Two routes to the same network are only allowed via different dialers with different "
            "distances (no load sharing).",
        ],
        "see": ["no ip route <net:ipv4> <mask:mask>", "show ip route [{proto:connected|static|rip|ospf|bgp}]",
                "set interface <ifs:ifaces>", _ROUTE6],
    },
    "no ip route <net:ipv4> <mask:mask>": {
        "topic": "static",
        "title": "no ip route",
        "summary": "Removes every static route to the given network, whatever its target.",
        "details": (
            "This is the quick way to delete a route: you only type the network and mask. If "
            "there are several routes to that network (e.g. two failover default routes via "
            "`dialer1` and `dialer2`), all of them are removed. To remove a single one, type the "
            "full route with `no` in front, e.g. `no ip route 0.0.0.0 0.0.0.0 dialer2 250`."),
        "params": [
            ("net", "Destination network of the route."),
            ("mask", "Its subnet mask."),
        ],
        "setup": _LAN_WAN + ["ip route 10.20.0.0 255.255.0.0 192.168.1.254", "commit", "end"],
        "example": [
            "configure terminal",
            "no ip route 10.20.0.0 255.255.0.0",
            "commit",
            "end",
        ],
        "see": [_ROUTE],
    },
    # ------------------------------------------------------------------ ipv6
    _ROUTE6: {
        "topic": "ipv6",
        "title": "ipv6 route",
        "summary": "Adds a static IPv6 route to a next-hop address, out of an interface, or to "
                   "`Null0` (drop).",
        "details": (
            "Works like `ip route`, but the destination is written as a prefix, e.g. "
            "`2001:db8:100::/48`. The IPv6 default route is `::/0`.\n\n"
            "Remember `ipv6 unicast-routing` if the router should forward IPv6 for your LAN."),
        "params": [
            ("pfx", "Destination prefix, e.g. `::/0` or `2001:db8:100::/48`."),
            ("nh", "IPv6 address of the next-hop router."),
            ("ifname", "Send directly out of this interface (not supported for dialers)."),
            ("Null0", "Drop the traffic."),
        ],
        "example": [
            "configure terminal",
            "ipv6 unicast-routing",
            "interface re1",
            " ipv6 address 2001:db8:1::2/64",
            " exit",
            "ipv6 route ::/0 2001:db8:1::1",
            "commit",
            "end",
        ],
        "undo": "`no ipv6 route PREFIX` removes all routes to that prefix.",
        "notes": ["IPv6 routes cannot use a distance, and IPv6 over PPPoE dialers is not supported."],
        "see": ["no ipv6 route <pfx:ipv6pfx>", "ipv6 unicast-routing", "show ipv6 route", _ROUTE],
    },
    "no ipv6 route <pfx:ipv6pfx>": {
        "topic": "ipv6",
        "title": "no ipv6 route",
        "summary": "Removes every static IPv6 route to the given prefix.",
        "details": "Type the full route with `no` in front to remove only one of several routes.",
        "params": [("pfx", "Destination prefix of the route, e.g. `2001:db8:100::/48`.")],
        "setup": ["configure terminal", "ipv6 route 2001:db8:100::/48 Null0", "commit", "end"],
        "example": [
            "configure terminal",
            "no ipv6 route 2001:db8:100::/48",
            "commit",
            "end",
        ],
        "see": [_ROUTE6],
    },
    # ------------------------------------------------------------------ routing protocols
    "router ospf <pid:int(1-65535)>": {
        "topic": "ospf",
        "title": "router ospf",
        "summary": "Starts OSPF and enters OSPF configuration mode.",
        "details": (
            "OSPF is a dynamic routing protocol: routers in your network tell each other which "
            "networks they can reach, so you do not have to type static routes everywhere. You "
            "only need it when you have several routers of your own; a single home router does "
            "not.\n\n"
            "Inside `router(config-router)#` you say which interfaces take part with `network ... "
            "area ...`. Only one OSPF process is supported; the process number only matters "
            "locally."),
        "params": [("pid", "Process number 1-65535, usually `1`.")],
        "example": [
            "configure terminal",
            "interface re0", " ip address 192.168.1.1 255.255.255.0", " exit",
            "router ospf 1",
            " network 192.168.1.0 0.0.0.255 area 0",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no router ospf 1` removes OSPF completely.",
        "see": ["network <net:ipv4> <wild:wildcard> area <area:area>", "router-id <rid:ipv4>",
                "show ip ospf {what:neighbor|interface|database}"],
    },
    "router rip": {
        "topic": "rip",
        "summary": "Starts RIP and enters RIP configuration mode.",
        "details": (
            "RIP is a simple, old dynamic routing protocol, still found on small networks and some "
            "ISP or lab setups. Routers exchange their routes every 30 seconds. RIP version 2 is "
            "used by default.\n\n"
            "Inside `router(config-router)#` list your networks with `network`."),
        "example": [
            "configure terminal",
            "interface re0", " ip address 192.168.1.1 255.255.255.0", " exit",
            "router rip",
            " network 192.168.1.0",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no router rip`.",
        "see": ["network <net:ipv4>", "version {v:1|2}", "show ip rip [{what:database|status}]"],
    },
    "router bgp <asn:int(1-4294967295)>": {
        "topic": "bgp",
        "title": "router bgp",
        "summary": "Starts BGP with your autonomous system (AS) number and enters BGP configuration "
                   "mode.",
        "details": (
            "BGP is the routing protocol between ISPs and large networks. You only need it if "
            "your provider asked you to run BGP with them; they will tell you which AS numbers "
            "to use. Private AS numbers are 64512-65534.\n\n"
            "Inside `router(config-router)#` you configure neighbors and the networks you "
            "announce. Only one BGP process exists: to change the AS number, remove BGP with "
            "`no router bgp` first."),
        "params": [("asn", "Your AS number, 1-4294967295.")],
        "example": _LAN_WAN + [
            "router bgp 65001",
            " neighbor 203.0.113.1 remote-as 64500",
            " network 192.168.1.0 mask 255.255.255.0",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no router bgp 65001` removes BGP completely.",
        "see": ["neighbor <nb:ip> remote-as <asn:int(1-4294967295)>", "network <net:ipv4> [mask <mask:mask>]",
                "show ip bgp [summary]"],
    },
}
