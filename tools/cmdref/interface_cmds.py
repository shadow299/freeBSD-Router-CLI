"""Detailed documentation: interface settings, VLAN tags and PPPoE - routercli/cli/commands/interface_cmds.py."""

# The usual LAN port.
_LAN = ["interface re0", " ip address 192.168.1.1 255.255.255.0", " exit"]

# A complete PPPoE internet connection: port re1 carries it, dialer1 is the connection.
_PPPOE = [
    "interface re1", " pppoe enable group global", " pppoe-client dial-pool-number 1", " exit",
    "interface dialer1", " ip address negotiated", " encapsulation ppp", " dialer pool 1",
    " ppp chap hostname jane@isp.example", " ppp chap password MyIspPassword", " ppp ipcp dns request",
    " exit",
]
_PPPOE_SETUP = ["configure terminal"] + _PPPOE + ["commit", "end"]

_DIALER_IF = "interface <ifname:iface>"
_CHAP_PW = "ppp chap password ( [0] <pw:line> | 7 <enc:word> )"
_PAP = "ppp pap sent-username <user:pppuser> password ( [0] <pw:line> | 7 <enc:word> )"
_PPPOE_CLIENT = "pppoe-client dial-pool-number <pool:int(1-255)> [service-name <svc:pppoesvc>]"
_NAT_LIST = "ip nat inside source list <acl:acl> ( interface <ifname:iface> | pool <pool:natpool> ) [overload]"
_ACL_NAMED = "ip access-list {kind:standard|extended} <name:acl>"
_NAME_SERVER = "ip name-server <a:ip> [<b:ip> [<c:ip>]]"
_IP_ROUTE = "ip route <net:ipv4> <mask:mask> ( <nh:ipv4> | <ifname:iface> | Null0 ) [<dist:int(1-255)>]"
_IP_ADDR = "ip address <addr:ipv4> <mask:mask> [secondary]"

_DIALER_ONLY = ("Only valid inside `interface dialerN`; on any other interface the router answers "
                "`% Only valid on dialer interfaces (PPPoE): 'interface dialer1'`.")

DOCS = {
    # ------------------------------------------------------------------ general
    "description <text:line>": {
        "topic": "interfaces",
        "summary": "Gives the interface a free-text label, such as what it is connected to.",
        "details": (
            "A description is a note for humans. It changes nothing about how traffic flows, but it "
            "makes `show running-config` and `show interfaces` much easier to read later: \"WAN to ISP\" "
            "is clearer than \"re1\".\n\n"
            "The text can contain spaces. Typing `description` again replaces the old text."),
        "params": [("text", "The label, e.g. `LAN switch` or `WAN to ISP`. Letters, digits, spaces and "
                            "basic punctuation; quotes, `$`, backquote and backslash are not allowed.")],
        "example": [
            "configure terminal",
            "interface re0",
            " description LAN switch",
            " exit",
            "commit",
            "end",
            "show running-config interface re0",
        ],
        "expect": ["description LAN switch"],
        "output": "interface re0\n description LAN switch\n no ip address\n no shutdown",
        "undo": "`no description` in the same interface.",
        "see": [_DIALER_IF, "show interfaces [<ifname:iface>]"],
    },
    "no description": {
        "topic": "interfaces",
        "title": "no description",
        "summary": "Removes the description from the interface.",
        "details": "Type it in the interface mode. The interface keeps working exactly as before; only the "
                   "label disappears.",
        "setup": ["configure terminal", "interface re0", " description LAN switch", " exit", "commit", "end"],
        "example": [
            "configure terminal",
            "interface re0",
            " no description",
            " exit",
            "commit",
            "end",
        ],
        "see": ["description <text:line>"],
    },
    _IP_ADDR: {
        "topic": "interfaces",
        "summary": "Sets a fixed IPv4 address and subnet mask on the interface.",
        "details": (
            "Use a fixed address on every LAN port: it is the address your PCs use as their gateway "
            "(for example `192.168.1.1`). Use it on the WAN port only if your ISP gave you a fixed "
            "address, mask and gateway; most home connections use `ip address dhcp` or PPPoE instead.\n\n"
            "The first address is the **primary** address. Typing `ip address` again without "
            "`secondary` replaces the primary address. With `secondary` you add extra networks on the "
            "same port, for example while you move from an old address range to a new one.\n\n"
            "Setting a fixed address turns off `ip address dhcp` on that interface. Each interface needs "
            "its own network: the router refuses an address whose network overlaps another interface "
            "(`% 192.168.1.0/24 overlaps with re1`)."),
        "params": [
            ("addr", "The router's own address on this network, e.g. `192.168.1.1`."),
            ("mask", "The subnet mask in dotted form, e.g. `255.255.255.0` (= /24, 254 usable addresses)."),
            ("secondary", "Add this address as an extra network instead of replacing the primary address. "
                          "A primary address must exist first."),
        ],
        "example": [
            "configure terminal",
            "interface re0",
            " ip address 192.168.1.1 255.255.255.0",
            " ip address 192.168.50.1 255.255.255.0 secondary",
            " exit",
            "commit",
            "end",
            "show running-config interface re0",
        ],
        "expect": ["ip address 192.168.50.1 255.255.255.0 secondary"],
        "output": "interface re0\n ip address 192.168.1.1 255.255.255.0\n"
                  " ip address 192.168.50.1 255.255.255.0 secondary\n no shutdown",
        "undo": "`no ip address 192.168.50.1 255.255.255.0 secondary` removes one secondary address. "
                "`no ip address 192.168.1.1 255.255.255.0` removes the primary (delete the secondary "
                "addresses first). `no ip address` removes all of them.",
        "notes": [
            "The network address and the broadcast address cannot be used: `192.168.1.0 255.255.255.0` "
            "is refused with `% Bad mask /24 for address 192.168.1.0`.",
            "Dialer (PPPoE) interfaces get their address from the ISP; there you use "
            "`ip address negotiated` instead.",
            "If you change the LAN address, remember to update the DHCP pool (`default-router`) too.",
        ],
        "see": ["no ip address", "ip address dhcp", "show ip interface brief", _IP_ROUTE],
    },
    "no ip address": {
        "topic": "interfaces",
        "title": "no ip address",
        "summary": "Removes all IPv4 addresses from the interface and turns off its DHCP client.",
        "details": (
            "Use it to clear an interface completely, for example before you turn a port into a "
            "PPPoE port or a pure VLAN trunk. Primary and secondary addresses are removed in one step, "
            "and `ip address dhcp` is switched off as well.\n\n"
            "To remove just one address, give it: `no ip address 192.168.50.1 255.255.255.0 secondary`."),
        "setup": ["configure terminal", "interface re0", " ip address 192.168.1.1 255.255.255.0",
                  " ip address 192.168.50.1 255.255.255.0 secondary", " exit", "commit", "end"],
        "example": [
            "configure terminal",
            "interface re0",
            " no ip address",
            " exit",
            "commit",
            "end",
        ],
        "notes": ["On a dialer interface `no ip address` also removes `ip address negotiated`, so the "
                  "dialer is incomplete until you add it back (or `shutdown` it).",
                  "If a DHCP pool still points to the removed network, commit shows a warning."],
        "see": [_IP_ADDR, "ip address dhcp"],
    },
    "ip address dhcp": {
        "topic": "interfaces",
        "summary": "Makes the interface get its IPv4 address automatically from a DHCP server, "
                   "usually your ISP's modem.",
        "details": (
            "This is the normal setting for the WAN port of a home router when the ISP (or its "
            "modem) hands out addresses: cable, most fibre boxes, or a router upstream. Together with "
            "the address the ISP also sends the default route and DNS servers, so internet access "
            "works without typing an `ip route`.\n\n"
            "Switching to DHCP removes any fixed addresses from the interface. If your ISP gave you a "
            "user name and password instead, you need PPPoE (`interface dialer1`), not DHCP."),
        "example": [
            "configure terminal",
            "interface re1",
            " description WAN to ISP",
            " ip address dhcp",
            " exit",
            "commit",
            "end",
            "show running-config interface re1",
        ],
        "expect": ["ip address dhcp"],
        "output": "interface re1\n description WAN to ISP\n ip address dhcp\n no shutdown",
        "undo": "`no ip address dhcp` (or `no ip address`) turns the DHCP client off; typing a fixed "
                "`ip address` also replaces it.",
        "notes": [
            "Check the address you received with `show ip interface brief`.",
            "Not allowed on dialer interfaces: `% A dialer gets its address from the ISP: use "
            "'ip address negotiated'`.",
            "Do not use DHCP on a LAN port where this router itself is the DHCP server.",
        ],
        "see": [_IP_ADDR, "show ip interface brief", "ip nat {role:inside|outside}"],
    },
    "ipv6 address <addr:ipv6pfx>": {
        "topic": "ipv6",
        "summary": "Adds a fixed IPv6 address with its prefix length to the interface.",
        "details": (
            "Write the address and the prefix length together, e.g. `2001:db8:1::1/64`. A /64 is the "
            "normal size for a LAN. Typing the command again with another address adds a second "
            "address; it does not replace the first one.\n\n"
            "For the router to forward IPv6 between interfaces, also enable `ipv6 unicast-routing` "
            "in global configuration mode."),
        "params": [("addr", "IPv6 address and prefix length, e.g. `2001:db8:1::1/64`.")],
        "example": [
            "configure terminal",
            "ipv6 unicast-routing",
            "interface re0",
            " ipv6 address 2001:db8:1::1/64",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no ipv6 address 2001:db8:1::1/64` removes one address, `no ipv6 address` removes all.",
        "notes": ["IPv6 addresses are not supported on dialer (PPPoE) interfaces.",
                  "`2001:db8::/32` is reserved for documentation; use the prefix your ISP assigned you."],
        "see": ["no ipv6 address", "ipv6 unicast-routing",
                "ipv6 route <pfx:ipv6pfx> ( <nh:ipv6> | <ifname:iface> | Null0 )"],
    },
    "no ipv6 address": {
        "topic": "ipv6",
        "title": "no ipv6 address",
        "summary": "Removes all IPv6 addresses from the interface.",
        "details": "Use `no ipv6 address ADDRESS/LENGTH` instead to remove just one of them.",
        "setup": ["configure terminal", "interface re0", " ipv6 address 2001:db8:1::1/64", " exit",
                  "commit", "end"],
        "example": [
            "configure terminal",
            "interface re0",
            " no ipv6 address",
            " exit",
            "commit",
            "end",
        ],
        "see": ["ipv6 address <addr:ipv6pfx>"],
    },
    "shutdown": {
        "topic": "interfaces",
        "summary": "Turns the interface off administratively; `no shutdown` turns it back on.",
        "details": (
            "A shut down port sends and receives nothing, as if the cable were unplugged. Use it to "
            "disable an unused port or to take a network offline for a while without deleting its "
            "configuration.\n\n"
            "Interfaces are on (`no shutdown`) by default. On a dialer interface `shutdown` hangs up "
            "the PPPoE connection and stops dialing; `no shutdown` dials again."),
        "example": [
            "configure terminal",
            "interface re2",
            " description unused",
            " shutdown",
            " exit",
            "commit",
            "end",
            "show running-config interface re2",
        ],
        "expect": [" shutdown"],
        "output": "interface re2\n description unused\n no ip address\n shutdown",
        "undo": "`no shutdown` in the same interface.",
        "notes": [
            "Be careful not to shut down the port you are connected through: you lose your session.",
            "You cannot shut down the Ethernet port that carries an active PPPoE dialer: commit fails "
            "with `dialer1: PPPoE port re1 is shut down`. Shut down the dialer instead.",
            "A shut down dialer may be incomplete (for example without a password); the router does "
            "not check it until you turn it on again.",
        ],
        "see": ["show ip interface brief", "clear interface <ifname:iface>"],
    },
    "mtu <bytes:int(576-9216)>": {
        "topic": "interfaces",
        "summary": "Sets the largest packet size (Maximum Transmission Unit) the interface sends, in bytes.",
        "details": (
            "You rarely need this. Ethernet uses 1500 bytes by default, and a PPPoE dialer uses "
            "**1492** automatically (PPPoE needs 8 bytes of each 1500-byte frame) and adjusts TCP "
            "connections to fit.\n\n"
            "Change it only when you have a reason: your ISP tells you a smaller PPPoE MTU "
            "(e.g. `mtu 1480` on `interface dialer1`), or you want *jumbo frames* (e.g. `mtu 9000`) "
            "on a LAN where every switch, NIC and server supports them."),
        "params": [("bytes", "Packet size in bytes, 576-9216. On dialer interfaces at most 1492.")],
        "setup": _PPPOE_SETUP,
        "example": [
            "configure terminal",
            "interface dialer1",
            " mtu 1480",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no mtu` returns to the default (1500 on Ethernet, 1492 on a dialer).",
        "notes": [
            "On a dialer a value above 1492 is refused: `% PPPoE MTU is at most 1492 (1500 minus 8 "
            "bytes PPPoE header)`.",
            "Every device on the same network must use the same MTU. A jumbo MTU on only one side "
            "causes strange problems: small pages load, large downloads hang.",
            "Jumbo frames need NIC support; not every card can do 9216.",
        ],
        "see": ["no mtu", "show interfaces [<ifname:iface>]"],
    },
    "no mtu": {
        "topic": "interfaces",
        "title": "no mtu",
        "summary": "Returns the interface to its default MTU (1500 on Ethernet, 1492 on a PPPoE dialer).",
        "details": "Use it to undo an earlier `mtu` command. `no mtu 9000` (with the old value) does "
                   "the same thing.",
        "setup": ["configure terminal", "interface re0", " mtu 9000", " exit", "commit", "end"],
        "example": [
            "configure terminal",
            "interface re0",
            " no mtu",
            " exit",
            "commit",
            "end",
        ],
        "see": ["mtu <bytes:int(576-9216)>"],
    },
    "hardware-offload": {
        "topic": "interfaces",
        "summary": "Lets the network card do checksum and segmentation work itself (the default); "
                   "`no hardware-offload` turns this off for buggy cards.",
        "details": (
            "Most network cards can calculate checksums and split or merge large TCP packets in "
            "hardware (checksum offload, TSO, LRO). This saves CPU time and is **on by default**.\n\n"
            "Some cards or drivers get it wrong, for example Realtek 2.5 Gbit cards (RTL8125). "
            "Typical symptoms: connections through the router stall or drop under load, while "
            "pings work. `no hardware-offload` switches off receive/transmit checksum offload "
            "(IPv4 and IPv6), TSO and LRO on that port, which usually fixes it. Type "
            "`hardware-offload` to switch it back on."),
        "example": [
            "configure terminal",
            "interface re1",
            " no hardware-offload",
            " exit",
            "commit",
            "end",
            "show running-config interface re1",
        ],
        "expect": ["no hardware-offload"],
        "output": "interface re1\n no hardware-offload\n no ip address\n no shutdown",
        "undo": "`hardware-offload` in the same interface.",
        "notes": [
            "Only use `no hardware-offload` when you have problems: it costs some CPU at high speeds.",
            "Not available on dialer interfaces (`% Not supported on dialer interfaces`); set it on the "
            "Ethernet port that carries the PPPoE connection instead.",
        ],
        "see": ["show interfaces [<ifname:iface>]"],
    },
    # ------------------------------------------------------------------ VLAN
    "encapsulation dot1Q <vid:int(1-4094)>": {
        "topic": "vlan",
        "summary": "Confirms the 802.1Q VLAN tag of a VLAN subinterface; the tag must equal the "
                   "number after the dot.",
        "details": (
            "On this router the VLAN tag comes from the interface name: `interface re0.10` **is** "
            "VLAN 10 on port `re0`, and the router creates it at `commit`. So you do not have to "
            "type `encapsulation dot1Q` at all; it is accepted so that configurations written for "
            "Cisco routers can be pasted, and `show running-config` always shows it.\n\n"
            "If the number does not match the name, the router tells you which interface to use, "
            "e.g. `% FreeBSD names VLAN interfaces after their tag: use 'interface re0.20'`. "
            "There is no way to give a subinterface a different tag than its number."),
        "params": [("vid", "The VLAN tag (1-4094). It must be the number after the dot in the interface name.")],
        "example": [
            "configure terminal",
            "interface re0.10",
            " description Guests",
            " encapsulation dot1Q 10",
            " ip address 192.168.10.1 255.255.255.0",
            " exit",
            "commit",
            "end",
            "show vlans",
        ],
        "undo": "Remove the whole VLAN with `no interface re0.10`.",
        "notes": [
            "Only valid on subinterfaces: on `re0` itself you get `% Encapsulation is only supported "
            "on subinterfaces (e.g. interface em0.10)`.",
            "The switch port the router is connected to must be a *trunk* (tagged) port that carries "
            "the same VLAN numbers.",
            "Each VLAN needs its own network (`192.168.10.0/24`, `192.168.20.0/24`, ...).",
        ],
        "see": [_DIALER_IF, "show vlans"],
    },
    # ------------------------------------------------------------------ NAT / ACL
    "ip nat {role:inside|outside}": {
        "topic": "nat",
        "summary": "Marks the interface as the inside (LAN) or outside (internet) side for NAT.",
        "details": (
            "NAT lets all devices on your LAN share the one public address from your ISP. The router "
            "has to know which side is which: mark every LAN and VLAN interface `ip nat inside` and "
            "the internet interface `ip nat outside`. The NAT rule itself is "
            "`ip nat inside source list ... overload`.\n\n"
            "`ip nat outside` also acts as a basic firewall: traffic from the internet that was not "
            "started from inside is blocked (port forwards and static NAT excepted).\n\n"
            "With PPPoE the outside interface is `dialer1` (where the public address is), **not** the "
            "Ethernet port `re1`."),
        "params": [("role", "`inside` for LAN/VLAN interfaces, `outside` for the internet connection.")],
        "example": [
            "configure terminal",
            "interface re1",
            " ip address dhcp",
            " ip nat outside",
            " exit",
            "interface re0",
            " ip address 192.168.1.1 255.255.255.0",
            " ip nat inside",
            " exit",
            "access-list 1 permit 192.168.1.0 0.0.0.255",
            "ip nat inside source list 1 interface re1 overload",
            "commit",
            "end",
        ],
        "undo": "`no ip nat inside` or `no ip nat outside` (the role you configured) in the same interface.",
        "notes": [
            "An interface is either inside or outside; typing the other role replaces the first one.",
            "`no ip nat inside` on an outside interface does nothing; use the role that is configured.",
            "NAT rules without any `ip nat outside` interface give a warning at commit.",
        ],
        "see": [_NAT_LIST, "show ip nat translations"],
    },
    "ip access-group <acl:acl> {dir:in|out}": {
        "topic": "acl",
        "summary": "Applies an access list (firewall rules) to the traffic entering or leaving this interface.",
        "details": (
            "An access list does nothing until you attach it to an interface. `in` checks packets as "
            "they **arrive** at the router on this interface; this is what you want in most cases. "
            "`out` checks packets as they **leave** through this interface.\n\n"
            "Each interface can have one access list per direction. Applying another one for the "
            "same direction replaces the old one. Remember the invisible `deny` at the end of every "
            "access list: anything you do not permit is blocked."),
        "params": [
            ("acl", "Number or name of the access list, e.g. `LAN-IN` or `101`."),
            ("dir", "`in` = packets coming into the router on this interface, `out` = packets leaving it."),
        ],
        "example": [
            "configure terminal",
            "interface re0",
            " ip address 192.168.1.1 255.255.255.0",
            " exit",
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
        "undo": "`no ip access-group in` (or `out`) in the same interface.",
        "notes": [
            "Create the access list first. If it does not exist yet you get "
            "`% Warning: access-list NAME is not defined yet (it permits everything until defined)`.",
            "Test with a rule that permits your own PC before applying an `in` list to the port you "
            "manage the router through, or use `commit confirmed`.",
        ],
        "see": [_ACL_NAMED, "no ip access-group {dir:in|out}", "show access-lists [<acl:acl>]"],
    },
    "no ip access-group {dir:in|out}": {
        "topic": "acl",
        "title": "no ip access-group",
        "summary": "Removes the access list from one direction of the interface.",
        "details": "The access list itself is kept, so you can apply it again later. Traffic in that "
                   "direction is no longer filtered by it.",
        "params": [("dir", "`in` or `out`: which direction to stop filtering.")],
        "setup": ["configure terminal"] + _LAN + [
            "ip access-list standard LAN-IN", " deny host 192.168.1.77", " permit any", " exit",
            "interface re0", " ip access-group LAN-IN in", " exit", "commit", "end"],
        "example": [
            "configure terminal",
            "interface re0",
            " no ip access-group in",
            " exit",
            "commit",
            "end",
        ],
        "see": ["ip access-group <acl:acl> {dir:in|out}"],
    },
    # ------------------------------------------------------------------ PPPoE port side
    "pppoe enable [group global]": {
        "topic": "pppoe",
        "summary": "Marks an Ethernet port (or VLAN) as a PPPoE port, as on Cisco routers; "
                   "`no pppoe enable` removes PPPoE from the port.",
        "details": (
            "PPPoE has two parts: the Ethernet port that carries the connection (e.g. `re1`, the "
            "port cabled to the ISP's modem or fibre box) and the `interface dialer1` that logs in.\n\n"
            "On this router the line that really turns the port into a PPPoE port is "
            "`pppoe-client dial-pool-number N`. `pppoe enable group global` is accepted so Cisco "
            "configurations can be pasted, and `show running-config` shows it on every PPPoE port; "
            "on its own it changes nothing. `no pppoe enable` removes the PPPoE client from the port "
            "(same as `no pppoe-client`)."),
        "params": [("group", "`group global` is the only choice and is optional; it exists for Cisco "
                             "compatibility.")],
        "example": ["configure terminal"] + _PPPOE + ["commit", "end"],
        "undo": "`no pppoe enable` in the port's interface mode, then remove or update the dialer.",
        "notes": ["Type it on the Ethernet port, not on the dialer: `% 'pppoe enable' belongs on the "
                  "Ethernet port (e.g. interface re1)`.",
                  "The PPPoE port needs no IP address."],
        "see": [_PPPOE_CLIENT, "dialer pool <pool:int(1-255)>", "show pppoe session"],
    },
    _PPPOE_CLIENT: {
        "topic": "pppoe",
        "summary": "Runs the PPPoE connection of the dialer with the same pool number over this "
                   "Ethernet port or VLAN.",
        "details": (
            "This connects the port to a dialer: the port with `pppoe-client dial-pool-number 1` is "
            "used by the `interface dialer1` that has `dialer pool 1`. The numbers only have to match "
            "each other; using the dialer's number (dialer1 / pool 1) keeps it simple.\n\n"
            "If your ISP requires a VLAN (common with fibre, e.g. VLAN 7 or 35), put this command on "
            "the VLAN subinterface such as `interface re1.35` instead of on `re1`.\n\n"
            "Very few ISPs need a *service name*; only add `service-name` if your ISP's documentation "
            "gives one."),
        "params": [
            ("pool", "Dial pool number 1-255. Must equal `dialer pool N` on the dialer interface."),
            ("service-name", "Optional: only connect to the PPPoE service with this name."),
            ("svc", "The service name from your ISP (letters, digits and `_ . @ / + -`)."),
        ],
        "example": ["configure terminal"] + _PPPOE + ["commit", "end", "show running-config interface re1"],
        "expect": ["pppoe-client dial-pool-number 1"],
        "output": "interface re1\n no ip address\n pppoe enable group global\n"
                  " pppoe-client dial-pool-number 1\n no shutdown",
        "undo": "`no pppoe-client` (or `no pppoe enable`) in the port's interface mode.",
        "notes": [
            "If no dialer uses the pool, commit warns `re1: no dialer interface has 'dialer pool 1'`.",
            "The port must not be `shutdown` while its dialer is active.",
            "Not valid on dialer interfaces: the dialer uses `dialer pool` instead.",
        ],
        "see": ["dialer pool <pool:int(1-255)>", "pppoe enable [group global]", "show pppoe session"],
    },
    "no pppoe-client": {
        "topic": "pppoe",
        "title": "no pppoe-client",
        "summary": "Stops using this port for PPPoE.",
        "details": (
            "Use it when you move PPPoE to another port or VLAN, or go back to a DHCP connection. "
            "A dialer that loses its last port is incomplete, so in the same commit either give the "
            "pool a new port, `shutdown` the dialer or remove it with `no interface dialer1`.\n\n"
            "The example moves PPPoE from `re1` to VLAN 35 on `re1`, which some fibre ISPs require."),
        "setup": _PPPOE_SETUP,
        "example": [
            "configure terminal",
            "interface re1",
            " no pppoe-client",
            " exit",
            "interface re1.35",
            " description ISP VLAN 35",
            " pppoe enable group global",
            " pppoe-client dial-pool-number 1",
            " exit",
            "commit",
            "end",
        ],
        "see": [_PPPOE_CLIENT, "pppoe enable [group global]"],
    },
    # ------------------------------------------------------------------ dialer side
    "ip address negotiated": {
        "topic": "pppoe",
        "summary": "Makes the dialer interface take the IPv4 address the ISP assigns when you log in.",
        "details": (
            "Every PPPoE dialer needs this line: with PPPoE the ISP hands out your public address as "
            "part of the login. This is also true for \"static IP\" contracts: the ISP sends your "
            "fixed address during the login, so you still use `ip address negotiated`.\n\n"
            "Without it, commit fails with `dialer1 is incomplete, it needs 'ip address negotiated'`."),
        "example": ["configure terminal"] + _PPPOE + ["commit", "end"],
        "undo": "`no ip address negotiated` (the dialer is then incomplete; `shutdown` it or remove it).",
        "notes": [_DIALER_ONLY,
                  "A fixed `ip address` or `ip address dhcp` is not possible on a dialer.",
                  "See the address you received with `show pppoe session`."],
        "see": ["show pppoe session", "dialer pool <pool:int(1-255)>", _DIALER_IF],
    },
    "encapsulation ppp": {
        "topic": "pppoe",
        "summary": "Declares that the dialer interface uses PPP; accepted for Cisco compatibility.",
        "details": (
            "Dialer interfaces on this router always use PPP, so this line changes nothing. It is "
            "accepted so that Cisco PPPoE configurations can be pasted unchanged, and "
            "`show running-config` always shows it on every dialer."),
        "example": ["configure terminal"] + _PPPOE + ["commit", "end"],
        "notes": [_DIALER_ONLY, "There is no `no encapsulation ppp`."],
        "see": ["ip address negotiated", "encapsulation dot1Q <vid:int(1-4094)>"],
    },
    "dialer pool <pool:int(1-255)>": {
        "topic": "pppoe",
        "summary": "Tells the dialer which PPPoE port(s) to use: those with the same "
                   "`pppoe-client dial-pool-number`.",
        "details": (
            "The pool number is the link between the dialer (the login) and the Ethernet port "
            "(the cable). `interface dialer1` with `dialer pool 1` uses the port that has "
            "`pppoe-client dial-pool-number 1`.\n\n"
            "If you have two ISPs, give each one its own dialer and its own pool: "
            "`dialer1` / pool 1 on `re1`, `dialer2` / pool 2 on `re2`."),
        "params": [("pool", "Pool number 1-255, the same as on the port's `pppoe-client dial-pool-number`.")],
        "example": ["configure terminal"] + _PPPOE + ["commit", "end"],
        "undo": "`no dialer pool` (the dialer is then incomplete; `shutdown` it or remove it).",
        "notes": [
            _DIALER_ONLY,
            "Two dialers cannot use the same pool: commit fails with `dialer1 and dialer2 use the same "
            "dialer pool 1`.",
            "If no port has the matching `pppoe-client dial-pool-number`, commit fails: "
            "`dialer1 is incomplete, it needs an Ethernet port with 'pppoe-client dial-pool-number 1'`.",
        ],
        "see": [_PPPOE_CLIENT, "no dialer pool", "show pppoe session"],
    },
    "no dialer pool": {
        "topic": "pppoe",
        "title": "no dialer pool",
        "summary": "Disconnects the dialer from its PPPoE port(s).",
        "details": (
            "An active dialer without a pool is incomplete and cannot be committed, so you use this "
            "together with `shutdown` (to park the dialer) or before giving the port to another "
            "dialer. To remove a PPPoE connection completely, `no interface dialer1` is simpler.\n\n"
            "The example parks `dialer1` and frees port `re1`."),
        "setup": _PPPOE_SETUP,
        "example": [
            "configure terminal",
            "interface dialer1",
            " shutdown",
            " no dialer pool",
            " exit",
            "interface re1",
            " no pppoe-client",
            " exit",
            "commit",
            "end",
        ],
        "notes": [_DIALER_ONLY],
        "see": ["dialer pool <pool:int(1-255)>", "no pppoe-client"],
    },
    "ppp chap hostname <user:pppuser>": {
        "topic": "pppoe",
        "summary": "Sets the PPP user name (login) your ISP gave you.",
        "details": (
            "This is the user name from your ISP's letter, often in the form `name@isp-domain`. "
            "Together with `ppp chap password` it is your internet login.\n\n"
            "Despite the name, it is used for both login methods, CHAP and PAP: the router answers "
            "whichever the ISP asks for. `ppp pap sent-username` sets the very same user name."),
        "params": [("user", "Your ISP login, e.g. `jane@isp.example`. 1-64 characters, no spaces, "
                            "not starting with `!`. Upper/lower case matters.")],
        "example": ["configure terminal"] + _PPPOE + ["commit", "end"],
        "undo": "`no ppp chap hostname` (the dialer is then incomplete; `shutdown` it or set a new one).",
        "notes": [_DIALER_ONLY,
                  "A wrong user name shows up in `show pppoe log` as `Chap Input: FAILURE` or "
                  "`Pap Input: FAILURE`. Some ISPs need the `@domain` part, others do not."],
        "see": [_CHAP_PW, _PAP, "show pppoe log"],
    },
    "no ppp chap hostname": {
        "topic": "pppoe",
        "title": "no ppp chap hostname",
        "summary": "Removes the PPP user name from the dialer.",
        "details": (
            "An active dialer without a user name is incomplete and cannot be committed, so either "
            "type a new `ppp chap hostname` in the same commit or `shutdown` the dialer first. "
            "The example pauses the connection and deletes the ISP login from the router, "
            "e.g. before you hand the router to someone else."),
        "setup": _PPPOE_SETUP,
        "example": [
            "configure terminal",
            "interface dialer1",
            " shutdown",
            " no ppp chap hostname",
            " no ppp chap password",
            " exit",
            "commit",
            "end",
        ],
        "notes": [_DIALER_ONLY, "This also removes the user name shown in the `ppp pap sent-username` line, "
                                "because PAP and CHAP share one account."],
        "see": ["ppp chap hostname <user:pppuser>", _CHAP_PW],
    },
    _CHAP_PW: {
        "topic": "pppoe",
        "summary": "Sets the PPP password your ISP gave you.",
        "details": (
            "Type the password after the command; it is used for both CHAP and PAP logins. "
            "`show running-config` never shows it in clear text but in the Cisco \"type 7\" form, "
            "e.g. `ppp chap password 7 05261F26325C7E080A16001D1908`. You can paste such a line back "
            "(also from a Cisco router) and it works.\n\n"
            "Type 7 only hides the password from someone looking over your shoulder. It is **not** "
            "encryption: anyone with the configuration can decode it. Keep backups of your "
            "configuration private.\n\n"
            "To keep the password off the screen and out of the command history, type "
            "`ppp chap password` alone and enter it at the hidden prompt."),
        "params": [
            ("0", "Optional: the password that follows is in clear text (the default)."),
            ("pw", "The password. 1-64 printable characters; spaces are allowed inside, but it must not "
                   "start with `!` or a space (a FreeBSD `ppp` limitation)."),
            ("7", "The password that follows is in type 7 form, as shown by `show running-config`."),
            ("enc", "The type 7 string, e.g. `05261F26325C7E080A16001D1908`."),
        ],
        "example": ["configure terminal"] + _PPPOE + ["commit", "end", "show running-config interface dialer1"],
        "expect": ["ppp chap password 7 05261F26325C7E080A16001D1908"],
        "output": "interface dialer1\n ip address negotiated\n encapsulation ppp\n dialer pool 1\n"
                  " ppp chap hostname jane@isp.example\n ppp chap password 7 05261F26325C7E080A16001D1908\n"
                  " ppp pap sent-username jane@isp.example password 7 05261F26325C7E080A16001D1908\n"
                  " ppp ipcp dns request\n no shutdown",
        "undo": "`no ppp chap password` (the dialer is then incomplete; `shutdown` it or set a new one).",
        "notes": [
            _DIALER_ONLY,
            "A broken type 7 string is refused with `% Invalid encrypted (type 7) password`.",
            "The `ppp pap sent-username` line that appears in `show running-config` is the same "
            "account, shown for Cisco compatibility.",
        ],
        "see": ["ppp chap password", "ppp chap hostname <user:pppuser>", _PAP, "show pppoe session"],
    },
    "ppp chap password": {
        "topic": "pppoe",
        "title": "ppp chap password (hidden prompt)",
        "summary": "Asks for the PPP password twice without showing it on the screen.",
        "details": (
            "Same result as `ppp chap password PASSWORD`, but the password is not echoed and does "
            "not end up in the command history. If the two entries differ you get "
            "`% Passwords do not match` and nothing changes.\n\n"
            "The prompt only works in an interactive session; in a script (`router-cli -c ...`) "
            "give the password on the command line."),
        "setup": _PPPOE_SETUP,
        "verify": "parse",
        "example": [
            "configure terminal",
            "interface dialer1",
            " ppp chap password",
            " exit",
            "commit",
            "end",
        ],
        "output": "router(config-if)# ppp chap password\nPPP password:\nConfirm PPP password:",
        "undo": "`no ppp chap password` removes the password.",
        "notes": [_DIALER_ONLY],
        "see": [_CHAP_PW],
    },
    _PAP: {
        "topic": "pppoe",
        "summary": "Sets the ISP user name and password in one line, in the Cisco PAP style.",
        "details": (
            "Some ISPs' instructions for Cisco routers use PAP. On this router PAP and CHAP share one "
            "account: this line sets exactly the same user name and password as `ppp chap hostname` "
            "plus `ppp chap password`, and the router answers whichever method the ISP asks for. "
            "Use whichever form you find easier.\n\n"
            "`show running-config` shows both the `ppp chap` lines and the `ppp pap sent-username` "
            "line, with the password in type 7 form."),
        "params": [
            ("user", "Your ISP login, e.g. `jane@isp.example`. No spaces, not starting with `!`."),
            ("password", "Keyword before the password."),
            ("0", "Optional: the password that follows is in clear text (the default)."),
            ("pw", "The password. 1-64 printable characters, not starting with `!` or a space."),
            ("7", "The password that follows is in type 7 form, as shown by `show running-config`."),
            ("enc", "The type 7 string."),
        ],
        "example": [
            "configure terminal",
            "interface re1", " pppoe enable group global", " pppoe-client dial-pool-number 1", " exit",
            "interface dialer1",
            " ip address negotiated",
            " dialer pool 1",
            " ppp pap sent-username jane@isp.example password MyIspPassword",
            " ppp ipcp dns request",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no ppp pap sent-username` removes the user name and the password.",
        "notes": [_DIALER_ONLY,
                  "Typing `ppp chap password` later changes the password of this line too."],
        "see": ["ppp chap hostname <user:pppuser>", _CHAP_PW, "no ppp pap sent-username"],
    },
    "no ppp pap sent-username": {
        "topic": "pppoe",
        "title": "no ppp pap sent-username",
        "summary": "Removes the PPP user name and password from the dialer.",
        "details": (
            "Because PAP and CHAP share one account, this deletes the login completely (the "
            "`ppp chap hostname` and `ppp chap password` lines disappear too). An active dialer "
            "needs a login, so give a new one in the same commit or `shutdown` the dialer.\n\n"
            "The example replaces the old ISP login with a new one."),
        "setup": _PPPOE_SETUP,
        "example": [
            "configure terminal",
            "interface dialer1",
            " no ppp pap sent-username",
            " ppp chap hostname john@isp.example",
            " ppp chap password NewIspPassword",
            " exit",
            "commit",
            "end",
        ],
        "notes": [_DIALER_ONLY],
        "see": [_PAP, "ppp chap hostname <user:pppuser>"],
    },
    "ppp ipcp dns request": {
        "topic": "pppoe",
        "summary": "Uses the DNS servers the ISP offers during the PPPoE login.",
        "details": (
            "DNS turns names like `example.com` into addresses. With this line the router takes the "
            "ISP's DNS servers each time it connects, and the router's own DNS server "
            "(`ip dns server`) forwards your LAN's questions to them.\n\n"
            "If you prefer other DNS servers, configure them globally with `ip name-server 1.1.1.1 "
            "9.9.9.9` and remove this line: when `ip name-server` is set, the ISP's servers are "
            "ignored and commit warns `'ppp ipcp dns request' is ignored because 'ip name-server' is set`."),
        "example": ["configure terminal"] + _PPPOE + ["commit", "end"],
        "undo": "`no ppp ipcp dns request`.",
        "notes": [_DIALER_ONLY,
                  "Use one of the two: `ppp ipcp dns request` or `ip name-server`. With neither and "
                  "`ip dns server` on, the router has no upstream DNS and commit warns about it.",
                  "Test: `ping 1.1.1.1` works but `ping example.com` does not = a DNS problem."],
        "see": [_NAME_SERVER, "ip dns server", "show hosts"],
    },
}
