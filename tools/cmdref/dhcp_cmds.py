"""Detailed documentation for routercli/cli/commands/dhcp_cmds.py (see tools/cmdref/__init__.py)."""

_POOL_KEY = "ip dhcp pool <name:dhcppool>"
_EXCL = "ip dhcp excluded-address <lo:ipv4> [<hi:ipv4>]"
_NETWORK = "network ( <pfx:ipv4pfx> | <net:ipv4> <mask:mask> )"
_GW = "default-router <r1:ipv4> [<r2:ipv4> [<r3:ipv4>]]"
_DNS = "dns-server <d1:ipv4> [<d2:ipv4> [<d3:ipv4>]]"
_DOMAIN = "domain-name <domain:word>"
_LEASE = "lease ( infinite | <days:int(0-365)> [<hours:int(0-23)> [<minutes:int(0-59)>]] )"
_BIND = "static-bind <mac:mac> <addr:ipv4> [<hostname:word>]"
_SHOW_POOL = "show ip dhcp pool [<pname:dhcppool>]"
_SHOW_BIND = "show ip dhcp binding"

# LAN port re1 = 192.168.1.1/24, committed.
_LAN = [
    "configure terminal",
    "interface re1", " ip address 192.168.1.1 255.255.255.0", " no shutdown", " exit",
    "commit", "end",
]
# ... plus a working pool LAN for 192.168.1.0/24, committed.
_LAN_POOL = _LAN[:-2] + [
    "ip dhcp pool LAN", " network 192.168.1.0 255.255.255.0", " default-router 192.168.1.1", " exit",
    "commit", "end",
]


def _in_pool(*lines):
    """Example: change something inside the existing pool LAN and commit it."""
    return ["configure terminal", "ip dhcp pool LAN", *lines, " exit", "commit", "end"]


DOCS = {
    _POOL_KEY: {
        "topic": "dhcp",
        "title": "ip dhcp pool",
        "summary": "Creates a DHCP pool (or opens an existing one) so the router can hand out IP "
                   "addresses automatically to the devices on a LAN.",
        "details": (
            "**DHCP** is what lets a laptop or phone plug in (or join Wi-Fi) and get working network "
            "settings without any typing: an IP address, the subnet mask, the default gateway (the "
            "router) and the DNS server. A **pool** describes what to hand out on one LAN: you "
            "usually create one pool per LAN or VLAN.\n\n"
            "The command puts you in `router(config-dhcp)#` mode. A useful pool needs at least:\n\n"
            "1. `network` - which subnet the pool serves. It must be the subnet of one of the "
            "router's interfaces (here `re1` = 192.168.1.1/24); that is how the router knows on "
            "which port to answer.\n"
            "2. `default-router` - the gateway clients should use, normally the router's own address "
            "on that LAN. **Without it clients get no gateway and cannot reach the internet.**\n\n"
            "Optional: `dns-server` (if you leave it out, clients use the router itself as DNS server "
            "while `ip dns server` is on, which is the default), `domain-name`, `lease` and "
            "`static-bind` for devices that should always get the same address. Use "
            "`ip dhcp excluded-address` (in global config mode) to keep addresses out of the pool, "
            "e.g. the part of the subnet you use for printers or servers with fixed addresses.\n\n"
            "Addresses handed out = every host address of `network`, minus excluded addresses, minus "
            "the router's own interface addresses, the `default-router` addresses and the "
            "`static-bind` addresses (these are skipped automatically). After `commit` the router "
            "writes the configuration for its DHCP/DNS program (dnsmasq) and restarts it. Check the "
            "result with `show ip dhcp pool`, and see which devices got an address with "
            "`show ip dhcp binding`."),
        "params": [("name", "A name you choose for the pool, e.g. `LAN` or `GUESTS` (letters, digits, "
                            "`_`, `.`, `-`; up to 64 characters).")],
        "setup": _LAN,
        "example": [
            "configure terminal",
            "ip dhcp excluded-address 192.168.1.1 192.168.1.49",
            "ip dhcp pool LAN",
            " network 192.168.1.0 255.255.255.0",
            " default-router 192.168.1.1",
            " domain-name lan.example.com",
            " lease 7",
            " exit",
            "commit",
            "end",
            "show ip dhcp pool LAN",
        ],
        "output": ("Pool LAN :\n"
                   " Network               : 192.168.1.0/24\n"
                   " Default router        : 192.168.1.1\n"
                   " DNS servers           : this router\n"
                   " Lease                 : 604800s\n"
                   " Assignable addresses  : 205\n"
                   "   192.168.1.50 - 192.168.1.254"),
        "undo": "`no ip dhcp pool LAN` (in global config mode) deletes the whole pool. Devices keep "
                "their current address until the lease runs out.",
        "notes": [
            "If no interface has an address in the pool's network, `commit` warns "
            "`DHCP pool NAME: no interface has an address in ...` and the pool hands out nothing. "
            "Configure the interface's `ip address` first.",
            "DHCP is never served on interfaces with `ip nat outside` (your internet side), so a pool "
            "cannot accidentally answer requests from your ISP's network.",
            "Make sure no other DHCP server (e.g. an old Wi-Fi router) is active on the same LAN; "
            "clients would get random answers from either one.",
            "A pool without a `network` line is kept in the configuration but is inactive.",
        ],
        "see": [_NETWORK, _GW, _EXCL, _BIND, _SHOW_POOL, _SHOW_BIND],
    },
    _EXCL: {
        "topic": "dhcp",
        "title": "ip dhcp excluded-address",
        "summary": "Stops the DHCP server from handing out one address or a range of addresses.",
        "details": (
            "Use it for addresses you assign by hand: servers, printers, access points, or a block "
            "you want to keep free for later. A common layout is to exclude the low part of the "
            "subnet (e.g. .1-.49) for fixed devices and let DHCP use the rest.\n\n"
            "This is a global command (`router(config)#`), not part of a pool, so it applies to all "
            "pools. You can enter it several times to exclude several ranges.\n\n"
            "You do **not** need to exclude the router's own interface addresses, the pool's "
            "`default-router` or `static-bind` addresses: they are never handed out anyway."),
        "params": [
            ("lo", "The first (or only) address to exclude."),
            ("hi", "Optional last address of the range. Must not be lower than `lo`. Leave it out to "
                   "exclude a single address."),
        ],
        "setup": _LAN_POOL,
        "example": [
            "configure terminal",
            "ip dhcp excluded-address 192.168.1.2 192.168.1.49",
            "ip dhcp excluded-address 192.168.1.200",
            "commit",
            "end",
            "show ip dhcp pool LAN",
        ],
        "output": ("Pool LAN :\n"
                   " Network               : 192.168.1.0/24\n"
                   " Default router        : 192.168.1.1\n"
                   " DNS servers           : this router\n"
                   " Lease                 : 86400s\n"
                   " Assignable addresses  : 204\n"
                   "   192.168.1.50 - 192.168.1.199\n"
                   "   192.168.1.201 - 192.168.1.254"),
        "undo": "`no ip dhcp excluded-address LO [HI]` with exactly the same addresses you entered "
                "(see `show running-config`). Otherwise you get `% Range not configured`.",
        "notes": ["Excluding an address does not take it away from a device that already has it; it "
                  "is simply not handed out again after that lease ends."],
        "see": [_POOL_KEY, _BIND, _SHOW_POOL],
    },
    _NETWORK: {
        "topic": "dhcp",
        "title": "network (DHCP pool)",
        "summary": "Sets the subnet a DHCP pool hands out addresses from.",
        "details": (
            "Every pool needs exactly one `network`. It must be the same subnet as an address on one "
            "of the router's interfaces; the router serves the pool on that interface. Typing "
            "`network` again replaces the previous value.\n\n"
            "The subnet mask is also sent to clients, so they know which addresses are local."),
        "params": [
            ("pfx", "The subnet in prefix form, e.g. `192.168.1.0/24`."),
            ("net", "The subnet address, e.g. `192.168.1.0` (must be the network address, not a host "
                    "address like `192.168.1.1`)."),
            ("mask", "The subnet mask, e.g. `255.255.255.0`."),
        ],
        "setup": _LAN,
        "example": [
            "configure terminal",
            "ip dhcp pool LAN",
            " network 192.168.1.0 255.255.255.0",
            " default-router 192.168.1.1",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no network` (inside the pool) removes it; the pool then stops handing out addresses.",
        "notes": [
            "`network 192.168.1.1 255.255.255.0` is rejected with `% Network address has host bits "
            "set`: use the network address (`192.168.1.0`).",
            "A /31 or /32 network has no addresses to hand out; only `static-bind` entries would work.",
        ],
        "see": [_POOL_KEY, "ip address <addr:ipv4> <mask:mask> [secondary]"],
    },
    _GW: {
        "topic": "dhcp",
        "title": "default-router",
        "summary": "Tells DHCP clients which gateway (router address) to use to reach other networks "
                   "and the internet.",
        "details": (
            "This is normally the router's own address on that LAN, e.g. `192.168.1.1` for a LAN on "
            "`re1` with `ip address 192.168.1.1 255.255.255.0`.\n\n"
            "Without a `default-router`, clients get an address but **no gateway**, so they can only "
            "talk to devices on the same LAN. Typing the command again replaces the whole list."),
        "params": [
            ("r1", "The preferred gateway address (must be in the pool's network)."),
            ("r2", "Optional second gateway."),
            ("r3", "Optional third gateway."),
        ],
        "setup": _LAN + ["configure terminal", "ip dhcp pool LAN", " network 192.168.1.0/24", " exit",
                         "commit", "end"],
        "example": _in_pool(" default-router 192.168.1.1"),
        "undo": "`no default-router` (inside the pool).",
        "notes": ["Gateway addresses are automatically left out of the addresses the pool hands out.",
                  "Most clients only use the first gateway in the list."],
        "see": [_POOL_KEY, "no default-router"],
    },
    "no default-router": {
        "topic": "dhcp",
        "title": "no default-router",
        "summary": "Removes the gateway list from a DHCP pool, so clients get no default gateway.",
        "details": (
            "Use it inside `ip dhcp pool NAME` mode. Clients that renew their lease afterwards can "
            "only reach their own LAN. This is occasionally wanted for isolated networks (e.g. a "
            "management or lab network without internet)."),
        "setup": _LAN_POOL,
        "example": _in_pool(" no default-router"),
        "see": [_GW],
    },
    _DNS: {
        "topic": "dhcp",
        "title": "dns-server (DHCP pool)",
        "summary": "Tells DHCP clients which DNS servers to use for looking up names.",
        "details": (
            "If you leave this out, clients are told to use the router itself as DNS server (as long "
            "as `ip dns server` is on, which is the default). That is usually best: the router caches "
            "answers and also knows your `ip host` names.\n\n"
            "Set it when clients should use other DNS servers directly, e.g. a filtering DNS service "
            "or a DNS server in your network. Typing the command again replaces the whole list."),
        "params": [
            ("d1", "The first DNS server."),
            ("d2", "Optional second DNS server."),
            ("d3", "Optional third DNS server."),
        ],
        "setup": _LAN_POOL,
        "example": _in_pool(" dns-server 192.168.1.10 192.168.1.11"),
        "undo": "`no dns-server` (inside the pool) goes back to the router itself.",
        "notes": ["With `no ip dns server` and no `dns-server` line, clients get no DNS server at all "
                  "and cannot open websites by name."],
        "see": [_POOL_KEY, "no dns-server", "ip dns server"],
    },
    "no dns-server": {
        "topic": "dhcp",
        "title": "no dns-server",
        "summary": "Removes the DNS server list from a DHCP pool, so clients use the router as DNS server.",
        "details": (
            "Use it inside `ip dhcp pool NAME` mode. Clients are then told to use the router itself "
            "for DNS, provided `ip dns server` is on (the default)."),
        "setup": _LAN_POOL[:-2] + ["ip dhcp pool LAN", " dns-server 192.168.1.10", " exit", "commit", "end"],
        "example": _in_pool(" no dns-server"),
        "see": [_DNS, "ip dns server"],
    },
    _DOMAIN: {
        "topic": "dhcp",
        "title": "domain-name (DHCP pool)",
        "summary": "Tells DHCP clients their DNS domain (search suffix), so short names like `nas` "
                   "are completed to `nas.lan.example.com`.",
        "details": (
            "Clients add this domain to names that contain no dot when they look them up. If a pool "
            "has no `domain-name`, the router's global `ip domain-name` is sent instead (if set).\n\n"
            "Use it when different LANs should get different domains, e.g. `office.example.com` and "
            "`guest.example.com`."),
        "params": [("domain", "A domain name such as `lan.example.com` (letters, digits, `-` and dots).")],
        "setup": _LAN_POOL,
        "example": _in_pool(" domain-name lan.example.com"),
        "undo": "`no domain-name` (inside the pool).",
        "see": [_POOL_KEY, "no domain-name", "( ip domain-name | ip domain name ) <domain:word>"],
    },
    "no domain-name": {
        "topic": "dhcp",
        "title": "no domain-name (DHCP pool)",
        "summary": "Removes the pool's own domain name, so clients get the global `ip domain-name` "
                   "(or none).",
        "details": "Use it inside `ip dhcp pool NAME` mode.",
        "setup": _LAN_POOL[:-2] + ["ip dhcp pool LAN", " domain-name lan.example.com", " exit", "commit", "end"],
        "example": _in_pool(" no domain-name"),
        "see": [_DOMAIN],
    },
    _LEASE: {
        "topic": "dhcp",
        "title": "lease",
        "summary": "Sets how long a device may keep its DHCP address before it must renew it "
                   "(default 1 day).",
        "details": (
            "Clients renew their lease automatically while they are connected, so the lease time "
            "mostly matters for devices that leave: their address becomes free again only when the "
            "lease has run out.\n\n"
            "Use a short lease (a few hours) for busy guest or Wi-Fi networks where many different "
            "devices come and go, and a longer one (days) for a home or office LAN with the same "
            "devices every day."),
        "params": [
            ("infinite", "The lease never expires: each device keeps its address forever. Not "
                         "recommended unless the pool is much bigger than the number of devices."),
            ("days", "Number of days (0-365)."),
            ("hours", "Optional additional hours (0-23)."),
            ("minutes", "Optional additional minutes (0-59). The total must be at least 2 minutes."),
        ],
        "setup": _LAN_POOL,
        "example": _in_pool(" lease 0 8"),
        "undo": "`no lease` (inside the pool) goes back to 1 day.",
        "notes": ["`lease 0 8` means 0 days and 8 hours; `lease 7` means 7 days.",
                  "Leases shorter than 2 minutes are rejected (`% Lease must be at least 2 minutes`)."],
        "see": [_POOL_KEY, "no lease"],
    },
    "no lease": {
        "topic": "dhcp",
        "title": "no lease",
        "summary": "Sets the pool's lease time back to the default of 1 day.",
        "details": "Use it inside `ip dhcp pool NAME` mode.",
        "setup": _LAN_POOL[:-2] + ["ip dhcp pool LAN", " lease 0 8", " exit", "commit", "end"],
        "example": _in_pool(" no lease"),
        "see": [_LEASE],
    },
    _BIND: {
        "topic": "dhcp",
        "title": "static-bind",
        "summary": "Always gives the same IP address to one device, identified by its MAC address.",
        "details": (
            "Useful for printers, NAS boxes, cameras or anything you want to reach at a known address "
            "or forward ports to, while still letting the device use DHCP. This is often called a "
            "\"DHCP reservation\".\n\n"
            "You find a device's MAC address on its label, in its network settings, or with "
            "`show ip dhcp binding` once it has received an address from the router.\n\n"
            "The reserved address is never handed out to other devices. It must be inside the pool's "
            "`network`; it may be inside or outside the excluded addresses. Entering `static-bind` "
            "again for the same MAC replaces its reservation."),
        "params": [
            ("mac", "The device's MAC address, e.g. `00:11:22:33:44:55`, `00-11-22-33-44-55` or "
                    "`0011.2233.4455`."),
            ("addr", "The IP address the device should always get. Each address can be reserved for "
                     "only one MAC."),
            ("hostname", "Optional name for the device (letters, digits and `-`, no dots). It is sent "
                         "to the device and other LAN devices can look it up through the router's DNS."),
        ],
        "setup": _LAN_POOL,
        "example": _in_pool(" static-bind 00:11:22:33:44:55 192.168.1.20 printer"),
        "undo": "`no static-bind MAC` (inside the pool).",
        "notes": [
            "The device only gets the new address when it renews its lease; unplug/replug it or "
            "restart its network to speed this up.",
            "`commit` fails if the address is outside the pool's `network`.",
        ],
        "see": [_POOL_KEY, "no static-bind <mac:mac>", _SHOW_BIND, _EXCL],
    },
    "no static-bind <mac:mac>": {
        "topic": "dhcp",
        "title": "no static-bind",
        "summary": "Removes the address reservation of one device.",
        "details": (
            "Use it inside `ip dhcp pool NAME` mode. The device then gets a normal, changing address "
            "from the pool when its lease is renewed."),
        "params": [("mac", "The MAC address of the reservation to remove.")],
        "setup": _LAN_POOL[:-2] + ["ip dhcp pool LAN", " static-bind 00:11:22:33:44:55 192.168.1.20 printer",
                                   " exit", "commit", "end"],
        "example": _in_pool(" no static-bind 00:11:22:33:44:55"),
        "notes": ["Removing a MAC that has no reservation is silently accepted."],
        "see": [_BIND],
    },
}
