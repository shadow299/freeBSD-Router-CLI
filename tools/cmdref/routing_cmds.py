"""Detailed documentation: dynamic routing (OSPF, RIP, BGP sub-modes) - routercli/cli/commands/routing_cmds.py."""

# ---- shared scenarios ------------------------------------------------------------
# OSPF/RIP: this router (R1) has its LAN on re0 (192.168.1.0/24) and a point-to-point
# link to the neighbouring router R2 on re1 (192.168.12.0/30, R1 = .1, R2 = .2).
_R1_IFS = [
    "configure terminal",
    "interface re0", " description LAN", " ip address 192.168.1.1 255.255.255.0", " exit",
    "interface re1", " description Link to R2", " ip address 192.168.12.1 255.255.255.252", " exit",
]
_OSPF = _R1_IFS + [
    "router ospf 1",
    " router-id 1.1.1.1",
    " network 192.168.1.0 0.0.0.255 area 0",
    " network 192.168.12.0 0.0.0.3 area 0",
    " exit",
]
_OSPF_DONE = _OSPF + ["commit", "end"]
_RIP = _R1_IFS + [
    "router rip",
    " version 2",
    " network 192.168.1.0",
    " network 192.168.12.0",
    " exit",
]
# BGP: we are AS 65001 and own 198.51.100.0/24 (on re2); our ISP is AS 64500, reachable on re1.
_BGP_IFS = [
    "configure terminal",
    "interface re0", " description LAN", " ip address 192.168.1.1 255.255.255.0", " exit",
    "interface re1", " description ISP uplink", " ip address 203.0.113.2 255.255.255.252", " exit",
    "interface re2", " description Public servers", " ip address 198.51.100.1 255.255.255.0", " exit",
]
_BGP_DONE = _BGP_IFS + [
    "router bgp 65001",
    " bgp router-id 203.0.113.2",
    " neighbor 203.0.113.1 remote-as 64500",
    " neighbor 203.0.113.1 description ISP-A transit",
    " network 198.51.100.0 mask 255.255.255.0",
    " exit",
    "commit",
    "end",
]

_ROUTER_OSPF = "router ospf <pid:int(1-65535)>"
_ROUTER_RIP = "router rip"
_ROUTER_BGP = "router bgp <asn:int(1-4294967295)>"
_OSPF_NET = "network <net:ipv4> <wild:wildcard> area <area:area>"
_RIP_NET = "network <net:ipv4>"
_BGP_NET = "network <net:ipv4> [mask <mask:mask>]"
_BGP_NET6 = "network <pfx:ipv6pfx>"
_NB = "neighbor <nb:ip> remote-as <asn:int(1-4294967295)>"
_SHOW_OSPF = "show ip ospf {what:neighbor|interface|database}"
_SHOW_RIP = "show ip rip [{what:database|status}]"
_SHOW_BGP = "show ip bgp [summary]"
_SHOW_ROUTE = "show ip route [{proto:connected|static|rip|ospf|bgp}]"
_STATIC = "ip route <net:ipv4> <mask:mask> ( <nh:ipv4> | <ifname:iface> | Null0 ) [<dist:int(1-255)>]"

_COMMIT_NOTE = ("All routing protocols run in FRR. A commit that changes the routing configuration "
                "regenerates FRR's configuration and restarts FRR, so OSPF/RIP neighbours and BGP sessions "
                "briefly go down and come back. Group your routing changes into one commit.")

DOCS = {
    # ---- OSPF ------------------------------------------------------------------------
    "router-id <rid:ipv4>": {
        "topic": "ospf",
        "title": "router-id (OSPF)",
        "summary": "Sets the OSPF router ID, the unique name this router uses inside OSPF.",
        "details": (
            "Every OSPF router is identified by a 32-bit **router ID** written like an IPv4 address. "
            "Neighbours and the OSPF database (`show ip ospf database`) list routers by this ID, so it "
            "must be unique in your network.\n\n"
            "If you do not set one, FRR picks one of the router's IPv4 addresses automatically, and it "
            "can change when interfaces change. Setting it by hand (for example `1.1.1.1` on R1 and "
            "`2.2.2.2` on R2) keeps it stable and makes the outputs easy to read.\n\n"
            "Use it inside `router ospf N` mode."),
        "params": [("rid", "Any dotted value, e.g. `1.1.1.1`. It does not have to be an address "
                           "configured on the router.")],
        "example": _R1_IFS + [
            "router ospf 1",
            " router-id 1.1.1.1",
            " network 192.168.1.0 0.0.0.255 area 0",
            " network 192.168.12.0 0.0.0.3 area 0",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no router-id` (in `router ospf` mode) goes back to an automatically chosen ID.",
        "notes": [
            "Two routers with the same router ID will not form a proper adjacency - give each router "
            "its own ID (R1 = 1.1.1.1, R2 = 2.2.2.2).",
            "In BGP mode the equivalent command is `bgp router-id`.",
            _COMMIT_NOTE,
        ],
        "see": [_ROUTER_OSPF, "no router-id", _OSPF_NET, "bgp router-id <rid:ipv4>", _SHOW_OSPF],
    },
    "no router-id": {
        "topic": "ospf",
        "title": "no router-id (OSPF)",
        "summary": "Removes the manually set OSPF router ID so FRR chooses one automatically.",
        "details": (
            "After this command FRR picks the router ID itself, normally from one of the router's "
            "IPv4 addresses. Use it when you configured an ID by mistake or want to rely on the "
            "automatic choice.\n\n"
            "Use it inside `router ospf N` mode. `no router-id 1.1.1.1` does the same; the address "
            "is not checked."),
        "setup": _OSPF_DONE,
        "example": [
            "configure terminal",
            "router ospf 1",
            " no router-id",
            " exit",
            "show configuration changes",
            "commit",
            "end",
        ],
        "undo": "`router-id A.B.C.D` sets it again.",
        "notes": ["An automatically chosen ID can change later (for example after re-addressing an "
                  "interface), which resets all OSPF neighbours. A fixed ID is usually better."],
        "see": ["router-id <rid:ipv4>", _ROUTER_OSPF],
    },
    _OSPF_NET: {
        "topic": "ospf",
        "title": "network (OSPF)",
        "summary": "Turns on OSPF on every interface whose address falls in the given network and puts "
                   "it in an OSPF area.",
        "details": (
            "The OSPF `network` statement answers two questions at once: **which interfaces speak "
            "OSPF** (they look for neighbours there) and **which connected networks are advertised** "
            "to the other routers. Every interface whose IP address is inside `net`/`wild` takes part "
            "in OSPF.\n\n"
            "Typical two-router setup: R1 has its LAN `192.168.1.0/24` on re0 and a /30 link "
            "`192.168.12.0/30` to R2 on re1. On R1 you add both networks to area 0; on R2 you add the "
            "link and R2's own LAN. The two routers become neighbours over the link and each learns "
            "the other's LAN - no static routes needed.\n\n"
            "Small networks use a single area, the backbone **area 0**. Use it inside `router ospf N` "
            "mode."),
        "params": [
            ("net", "Network address, e.g. `192.168.12.0`."),
            ("wild", "Wildcard mask = inverted subnet mask: `0.0.0.255` for a /24, `0.0.0.3` for a /30, "
                     "`0.0.0.0` for exactly one address."),
            ("area", "Area number (`0`) or dotted form (`0.0.0.0`). Use `0` unless you design a multi-area "
                     "network; both routers on a link must use the same area."),
        ],
        "example": _R1_IFS + [
            "router ospf 1",
            " router-id 1.1.1.1",
            " network 192.168.1.0 0.0.0.255 area 0",
            " network 192.168.12.0 0.0.0.3 area 0",
            " passive-interface re0",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no network 192.168.12.0 0.0.0.3 area 0` - type the same network, wildcard and area.",
        "notes": [
            "On R2 the matching config would be `router ospf 1`, `router-id 2.2.2.2`, "
            "`network 192.168.12.0 0.0.0.3 area 0` plus a `network` line for R2's own LAN.",
            "A network can only be in one area: `% Network ... is already configured in another "
            "area`. Remove it from the old area first.",
            "`area 0` and `area 0.0.0.0` are the same area: either form matches the other, and "
            "`show running-config` keeps the form you typed first.",
            "Host bits are ignored: `network 192.168.1.1 0.0.0.255 area 0` is stored as 192.168.1.0/24.",
            "A LAN with only PCs on it should usually be made passive with `passive-interface`.",
        ],
        "see": [_ROUTER_OSPF, "passive-interface ( default | <ifname:iface> )", "router-id <rid:ipv4>",
                _SHOW_OSPF, _SHOW_ROUTE, _RIP_NET, _BGP_NET],
    },
    "passive-interface ( default | <ifname:iface> )": {
        "topic": "ospf",
        "title": "passive-interface",
        "summary": "Stops OSPF or RIP from sending routing updates out of an interface, while still "
                   "advertising that interface's network.",
        "details": (
            "On a LAN with only PCs, printers and phones there is no other router to talk to, so "
            "sending OSPF hellos or RIP updates there is useless and lets anyone on the LAN try to "
            "inject routes. Making the interface **passive** silences the protocol on it, but the "
            "LAN's network is still announced to your other routers.\n\n"
            "Works in both `router ospf` and `router rip` mode. You can also use "
            "`passive-interface default` to make *every* interface passive and then enable only the "
            "router-to-router links with `no passive-interface re1` - a safe default on an edge router. "
            "`show running-config` then lists the exceptions as `no passive-interface ...` lines."),
        "params": [
            ("default", "Make all interfaces passive by default; `no passive-interface IFNAME` then "
                        "lists the exceptions."),
            ("ifname", "The interface to silence, e.g. `re0` (the LAN)."),
        ],
        "example": _OSPF + [
            "router ospf 1",
            " passive-interface default",
            " no passive-interface re1",
            " exit",
            "router rip",
            " version 2",
            " network 192.168.1.0",
            " passive-interface re0",
            " exit",
            "commit",
            "end",
            "show running-config | include passive",
        ],
        "output": " passive-interface default\n no passive-interface re1\n passive-interface re0",
        "undo": "`no passive-interface re0`; `no passive-interface default` turns the default off (and "
                "drops the `no passive-interface ...` exceptions).",
        "notes": [
            "Turning `passive-interface default` on or off clears the per-interface lines, like IOS.",
            "In OSPF, router-cli writes passive interfaces to FRR as `ip ospf passive` on the "
            "interface (FRR's current syntax); you still type the IOS command.",
            "The interface must still be covered by a `network` statement - passive only stops the "
            "updates, it does not add the network.",
            "Never make the link to your neighbour router passive, or the neighbourship goes down.",
        ],
        "see": [_OSPF_NET, _RIP_NET, _ROUTER_OSPF, _ROUTER_RIP, _SHOW_OSPF],
    },
    "redistribute {src:connected|static|rip|bgp} [subnets]": {
        "topic": "ospf",
        "title": "redistribute (OSPF)",
        "summary": "Injects routes learned another way (connected, static, RIP or BGP) into OSPF.",
        "details": (
            "OSPF normally only advertises the networks you listed with `network`. **Redistribution** "
            "lets it also advertise routes from somewhere else, as OSPF external routes:\n\n"
            "- `connected`: all directly connected networks, without listing each one.\n"
            "- `static`: your `ip route` static routes, e.g. a route to a lab network behind another "
            "device.\n"
            "- `rip` / `bgp`: routes learned by those protocols on this router.\n\n"
            "Example: R1 has a static route to `10.20.0.0/16` via a device on its LAN. With "
            "`redistribute static`, R2 learns that route through OSPF automatically. Use it inside "
            "`router ospf N` mode."),
        "params": [
            ("src", "Where the routes come from: `connected`, `static`, `rip` or `bgp`."),
            ("subnets", "Accepted for Cisco compatibility. Subnets are always included, with or "
                        "without this keyword."),
        ],
        "example": _OSPF + [
            "ip route 10.20.0.0 255.255.0.0 192.168.1.254",
            "router ospf 1",
            " redistribute static subnets",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no redistribute static`.",
        "notes": [
            "Static routes are installed in the FreeBSD kernel, so `redistribute static` is passed to FRR "
            "as `redistribute kernel`. `show running-config` always shows the line with `subnets`.",
            "Redistributing BGP into OSPF can flood a small router with routes; prefer "
            "`default-information originate` towards your internal routers.",
        ],
        "see": [_STATIC, "default-information originate [always]", _OSPF_NET,
                "redistribute {src:connected|static|ospf|bgp} [metric <m:int(1-16)>]",
                "redistribute {src:connected|static|ospf|rip}"],
    },
    "default-information originate [always]": {
        "topic": "ospf",
        "title": "default-information originate (OSPF)",
        "summary": "Makes this router advertise a default route (0.0.0.0/0) into OSPF, so other routers "
                   "send internet traffic to it.",
        "details": (
            "The edge router that connects to the internet usually has a default route to the ISP. "
            "Inner routers need to know \"for everything else, go to the edge router\". With this "
            "command the edge router announces a default route to its OSPF neighbours.\n\n"
            "Without `always`, the default route is only announced while this router itself has a "
            "default route (for example `ip route 0.0.0.0 0.0.0.0 ...`). If it loses that route, the "
            "announcement is withdrawn and the other routers can use a different exit. With `always` "
            "it is announced unconditionally."),
        "params": [("always", "Announce the default route even when this router has none itself.")],
        "example": _OSPF + [
            "interface re2", " description ISP", " ip address 203.0.113.2 255.255.255.252", " exit",
            "ip route 0.0.0.0 0.0.0.0 203.0.113.1",
            "router ospf 1",
            " default-information originate",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no default-information originate` (also removes `always`).",
        "notes": ["Use `always` with care: if the internet link is down, the other routers still send "
                  "their traffic here and it is dropped."],
        "see": [_STATIC, "redistribute {src:connected|static|rip|bgp} [subnets]", _ROUTER_OSPF,
                "default-information originate"],
    },

    # ---- RIP -------------------------------------------------------------------------
    "version {v:1|2}": {
        "topic": "rip",
        "title": "version (RIP)",
        "summary": "Chooses RIP version 1 or 2 for sending and receiving updates.",
        "details": (
            "RIP comes in two versions. **Version 2** (the default here) sends the subnet mask with each "
            "route, so it works with any subnet size such as /30 links or /26 LANs, and uses multicast "
            "instead of broadcast. **Version 1** does not carry masks and only exists for very old "
            "equipment.\n\n"
            "Both routers on a link must use the same version. Use it inside `router rip` mode."),
        "params": [("v", "`2` (recommended, default) or `1`.")],
        "example": _R1_IFS + [
            "router rip",
            " version 2",
            " network 192.168.1.0",
            " network 192.168.12.0",
            " passive-interface re0",
            " exit",
            "commit",
            "end",
        ],
        "undo": "There is no `no version`; type `version 2` to go back to the default.",
        "notes": ["RIP is simple but slow and limited to 15 hops. For more than a handful of routers "
                  "OSPF is the better choice."],
        "see": [_ROUTER_RIP, _RIP_NET, _SHOW_RIP],
    },
    _RIP_NET: {
        "topic": "rip",
        "title": "network (RIP)",
        "summary": "Turns on RIP on the interfaces in a classful network and advertises those networks.",
        "details": (
            "Interfaces whose address is inside the network send and receive RIP updates, and their "
            "networks are advertised to the other RIP routers.\n\n"
            "RIP `network` takes **only an address, no mask**: the router converts it to the classful "
            "network (first number 0-127 -> /8, 128-191 -> /16, 192 and above -> /24). So "
            "`network 192.168.12.0` covers 192.168.12.0/24, and `network 10.1.2.0` covers all of "
            "10.0.0.0/8.\n\n"
            "Two-router example: R1 and R2 share the link 192.168.12.0/30 and each has a LAN. On R1 "
            "`network 192.168.1.0` and `network 192.168.12.0`; on R2 `network 192.168.12.0` and R2's "
            "LAN. After about 30 seconds each router has learned the other's LAN."),
        "params": [("net", "Any address in the classful network, e.g. `192.168.1.0`.")],
        "example": _R1_IFS + [
            "router rip",
            " version 2",
            " network 192.168.1.0",
            " network 192.168.12.0",
            " passive-interface re0",
            " exit",
            "show configuration changes",
            "commit",
            "end",
        ],
        "undo": "`no network 192.168.12.0`.",
        "notes": [
            "Because of the classful rule, `network 10.0.0.0` enables RIP on *every* interface in "
            "10.0.0.0/8. Use `passive-interface` on interfaces that should not send updates.",
            "Do not confuse with OSPF's `network ... area ...` or BGP's `network ... mask ...`: the "
            "syntax depends on the router mode you are in.",
        ],
        "see": [_ROUTER_RIP, "version {v:1|2}", "passive-interface ( default | <ifname:iface> )",
                _SHOW_RIP, _OSPF_NET],
    },
    "redistribute {src:connected|static|ospf|bgp} [metric <m:int(1-16)>]": {
        "topic": "rip",
        "title": "redistribute (RIP)",
        "summary": "Injects routes learned another way (connected, static, OSPF or BGP) into RIP.",
        "details": (
            "RIP only advertises the networks covered by `network` statements. Redistribution adds "
            "other routes, for example your static routes or all connected networks.\n\n"
            "Example: R1 has a static route to a lab network 10.20.0.0/16 behind another device on its "
            "LAN. `redistribute static` makes R2 learn it through RIP. Use it inside `router rip` mode."),
        "params": [
            ("src", "`connected`, `static`, `ospf` or `bgp`."),
            ("m", "Hop count to advertise for these routes, 1-16 (16 = unreachable). Without it FRR "
                  "uses its default metric (1)."),
        ],
        "example": _RIP + [
            "ip route 10.20.0.0 255.255.0.0 192.168.1.254",
            "router rip",
            " redistribute static metric 2",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no redistribute static`; to keep it but drop the metric, enter `redistribute static`.",
        "notes": [
            "Static routes live in the FreeBSD kernel, so `static` is passed to FRR as "
            "`redistribute kernel`.",
            "A higher metric makes neighbours prefer other paths to the same network.",
        ],
        "see": [_STATIC, "default-information originate", _RIP_NET,
                "redistribute {src:connected|static|rip|bgp} [subnets]"],
    },
    "default-information originate": {
        "topic": "rip",
        "title": "default-information originate (RIP)",
        "summary": "Makes this router advertise a default route (0.0.0.0/0) to its RIP neighbours.",
        "details": (
            "Use it on the router that connects to the internet, so the other RIP routers send all "
            "unknown traffic to it. Unlike OSPF there is no `always` keyword in RIP mode.\n\n"
            "Use it inside `router rip` mode."),
        "example": _RIP + [
            "interface re2", " description ISP", " ip address 203.0.113.2 255.255.255.252", " exit",
            "ip route 0.0.0.0 0.0.0.0 203.0.113.1",
            "router rip",
            " default-information originate",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no default-information originate`.",
        "see": ["default-information originate [always]", _ROUTER_RIP, _STATIC, _SHOW_RIP],
    },

    # ---- BGP -------------------------------------------------------------------------
    "bgp router-id <rid:ipv4>": {
        "topic": "bgp",
        "title": "bgp router-id",
        "summary": "Sets the BGP router identifier this router uses in its BGP sessions.",
        "details": (
            "Each BGP speaker has a 32-bit **router ID** written like an IPv4 address. Without this "
            "command FRR chooses one of the router's addresses automatically. Setting it explicitly - "
            "usually to the router's uplink address - keeps it stable and makes the output of "
            "`show ip bgp summary` easier to read for you and your ISP.\n\n"
            "Use it inside `router bgp ASN` mode."),
        "params": [("rid", "A dotted value, typically your uplink address, e.g. `203.0.113.2`.")],
        "example": _BGP_IFS + [
            "router bgp 65001",
            " bgp router-id 203.0.113.2",
            " neighbor 203.0.113.1 remote-as 64500",
            " network 198.51.100.0 mask 255.255.255.0",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no bgp router-id` (in `router bgp` mode).",
        "notes": ["The router ID must differ from your neighbour's, or the session will not come up.",
                  _COMMIT_NOTE],
        "see": [_ROUTER_BGP, _NB, "router-id <rid:ipv4>", _SHOW_BGP],
    },
    _NB: {
        "topic": "bgp",
        "title": "neighbor remote-as",
        "summary": "Defines a BGP neighbour (peer) by its address and AS number.",
        "details": (
            "BGP does not discover neighbours by itself: you configure each peer explicitly. The peer's "
            "**AS number** tells BGP what kind of session it is: a different AS than yours (set with "
            "`router bgp`) is **eBGP**, e.g. to your ISP; the same AS is **iBGP** between your own "
            "routers.\n\n"
            "Typical eBGP to an ISP: you are AS 65001 with the address block 198.51.100.0/24, the ISP "
            "is AS 64500 and gave you the link 203.0.113.0/30 (ISP = .1, you = .2). You configure "
            "`neighbor 203.0.113.1 remote-as 64500`; the ISP configures `neighbor 203.0.113.2 "
            "remote-as 65001`. Once the session is up (`show ip bgp summary`), you announce your block "
            "and receive the ISP's routes.\n\n"
            "IPv6 neighbours work the same way, e.g. `neighbor 2001:db8:ffff::1 remote-as 64500`."),
        "params": [
            ("nb", "The neighbour's IPv4 or IPv6 address, normally the far end of the directly "
                   "connected link."),
            ("asn", "The neighbour's AS number (1-4294967295). Your ISP tells you theirs."),
        ],
        "example": _BGP_IFS + [
            "router bgp 65001",
            " bgp router-id 203.0.113.2",
            " neighbor 203.0.113.1 remote-as 64500",
            " neighbor 203.0.113.1 description ISP-A transit",
            " network 198.51.100.0 mask 255.255.255.0",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no neighbor 203.0.113.1` (or `no neighbor 203.0.113.1 remote-as 64500`) removes the "
                "neighbour with all its settings.",
        "notes": [
            "Typing the command again with another AS number changes the neighbour's AS.",
            "No route filters are applied (FRR's `ebgp-requires-policy` is turned off): you send what "
            "you configured with `network`/`redistribute` and accept everything the peer sends. Agree "
            "with your ISP on what they send you (often just a default route).",
            "IPv4 neighbours exchange IPv4 routes only, IPv6 neighbours exchange IPv6 routes only.",
            _COMMIT_NOTE,
        ],
        "see": [_ROUTER_BGP, "neighbor <nb:ip> description <text:line>", "neighbor <nb:ip> shutdown",
                "no neighbor <nb:ip>", _BGP_NET, _SHOW_BGP],
    },
    "no neighbor <nb:ip>": {
        "topic": "bgp",
        "title": "no neighbor",
        "summary": "Deletes a BGP neighbour together with its description and shutdown setting.",
        "details": (
            "Use it when a peering is permanently removed, e.g. after cancelling a contract with an "
            "ISP. The session is closed at the next commit. To stop a session only temporarily, use "
            "`neighbor ... shutdown` instead - it keeps the configuration."),
        "params": [("nb", "Address of the neighbour to delete.")],
        "setup": _BGP_DONE,
        "example": [
            "configure terminal",
            "router bgp 65001",
            " no neighbor 203.0.113.1",
            " exit",
            "show configuration changes",
            "commit",
            "end",
        ],
        "undo": "Configure it again with `neighbor 203.0.113.1 remote-as 64500`.",
        "see": [_NB, "neighbor <nb:ip> shutdown"],
    },
    "neighbor <nb:ip> description <text:line>": {
        "topic": "bgp",
        "title": "neighbor description",
        "summary": "Attaches a free-text note to a BGP neighbour, such as the ISP name or circuit ID.",
        "details": (
            "The description has no effect on routing; it helps you and your colleagues recognise "
            "peers in `show running-config`, especially when you have several ISPs.\n\n"
            "The neighbour must already exist (configure `neighbor ... remote-as` first)."),
        "params": [("nb", "Address of an existing neighbour."),
                   ("text", "The note; it may contain spaces, e.g. `ISP-A transit circuit 4711`.")],
        "example": _BGP_IFS + [
            "router bgp 65001",
            " neighbor 203.0.113.1 remote-as 64500",
            " neighbor 203.0.113.1 description ISP-A transit circuit 4711",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no neighbor 203.0.113.1 description`.",
        "notes": ["Using it before `remote-as` fails with `% Specify remote-as or peer-group commands "
                  "first (...)`."],
        "see": [_NB, "neighbor <nb:ip> shutdown"],
    },
    "neighbor <nb:ip> shutdown": {
        "topic": "bgp",
        "title": "neighbor shutdown",
        "summary": "Administratively disables a BGP session without deleting the neighbour's configuration.",
        "details": (
            "Useful for planned maintenance: before the ISP works on its router, or to take one of two "
            "uplinks out of service, shut the session down. Your routes are withdrawn from that peer and "
            "traffic moves to the remaining paths. Afterwards `no neighbor ... shutdown` brings the "
            "session back with all settings intact.\n\n"
            "The neighbour must already exist."),
        "params": [("nb", "Address of an existing neighbour.")],
        "setup": _BGP_DONE,
        "example": [
            "configure terminal",
            "router bgp 65001",
            " neighbor 203.0.113.1 shutdown",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no neighbor 203.0.113.1 shutdown`.",
        "notes": ["`show ip bgp summary` shows the peer as administratively down while it is shut down."],
        "see": [_NB, "no neighbor <nb:ip>", _SHOW_BGP],
    },
    _BGP_NET: {
        "topic": "bgp",
        "title": "network (BGP)",
        "summary": "Announces one of your IPv4 networks to your BGP neighbours.",
        "details": (
            "In BGP, `network` does **not** enable BGP on interfaces (unlike OSPF and RIP); it only "
            "says which prefixes you **announce**. Typically this is the public address block your "
            "provider or registry assigned to you, e.g. `network 198.51.100.0 mask 255.255.255.0`.\n\n"
            "Always give the `mask`. Without it the router assumes the classful size (/8, /16 or /24 "
            "from the first number), which is rarely what you mean. Use it inside `router bgp ASN` mode."),
        "params": [
            ("net", "The network address, e.g. `198.51.100.0`."),
            ("mask", "Subnet mask of the prefix, e.g. `255.255.255.0` for a /24."),
        ],
        "example": _BGP_IFS + [
            "router bgp 65001",
            " neighbor 203.0.113.1 remote-as 64500",
            " network 198.51.100.0 mask 255.255.255.0",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no network 198.51.100.0 mask 255.255.255.0`.",
        "notes": [
            "The prefix is announced even if the router has no matching route (FRR's "
            "`bgp network import-check` is turned off). Make sure you really route that block, e.g. "
            "with a connected interface or `ip route 198.51.100.0 255.255.255.0 Null0`.",
            "Only announce address space that belongs to you; ISPs filter everything else. Never "
            "announce private 192.168.x.x networks to the internet.",
        ],
        "see": [_ROUTER_BGP, _NB, _BGP_NET6, "redistribute {src:connected|static|ospf|rip}", _STATIC,
                _OSPF_NET],
    },
    _BGP_NET6: {
        "topic": "bgp",
        "title": "network (BGP IPv6)",
        "summary": "Announces one of your IPv6 prefixes to your IPv6 BGP neighbours.",
        "details": (
            "Same idea as the IPv4 `network ... mask ...`, but the prefix is written in IPv6 notation "
            "with its length, e.g. `2001:db8:100::/48`.\n\n"
            "IPv6 prefixes are only sent over sessions with **IPv6 neighbours**, so you also need a "
            "`neighbor <IPv6 address> remote-as ...`. A typical dual-stack ISP link has one IPv4 and "
            "one IPv6 session."),
        "params": [("pfx", "Your IPv6 prefix with length, e.g. `2001:db8:100::/48`.")],
        "example": _BGP_IFS + [
            "ipv6 unicast-routing",
            "interface re1", " ipv6 address 2001:db8:ffff::2/64", " exit",
            "router bgp 65001",
            " neighbor 203.0.113.1 remote-as 64500",
            " neighbor 2001:db8:ffff::1 remote-as 64500",
            " network 198.51.100.0 mask 255.255.255.0",
            " network 2001:db8:100::/48",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no network 2001:db8:100::/48`.",
        "notes": ["Host bits are cleared: `network 2001:db8:100::1/48` is stored as `2001:db8:100::/48`.",
                  "As with IPv4, the prefix is announced even without a matching route."],
        "see": [_BGP_NET, _NB, "ipv6 address <addr:ipv6pfx>"],
    },
    "redistribute {src:connected|static|ospf|rip}": {
        "topic": "bgp",
        "title": "redistribute (BGP)",
        "summary": "Announces routes learned another way (connected, static, OSPF or RIP) to your BGP "
                   "neighbours.",
        "details": (
            "Instead of listing each prefix with `network`, BGP can take all routes of a given source. "
            "A common case is a static Null0 route for your whole public block plus "
            "`redistribute static`.\n\n"
            "Be careful towards an ISP: redistributing `connected` or `ospf` also announces your "
            "internal and link networks. Explicit `network` statements are usually safer."),
        "params": [("src", "`connected`, `static`, `ospf` or `rip`.")],
        "example": _BGP_IFS + [
            "ip route 198.51.100.0 255.255.255.0 Null0",
            "router bgp 65001",
            " neighbor 203.0.113.1 remote-as 64500",
            " redistribute static",
            " exit",
            "commit",
            "end",
        ],
        "undo": "`no redistribute static`.",
        "notes": [
            "Redistributed routes are only announced to IPv4 neighbours.",
            "`static` is passed to FRR as `redistribute kernel`, so every static route in the "
            "router's kernel table is announced - including your default route if you have one.",
            "There are no outbound filters, so everything redistributed is sent to every neighbour.",
        ],
        "see": [_BGP_NET, _STATIC, _NB, "redistribute {src:connected|static|rip|bgp} [subnets]"],
    },
}
