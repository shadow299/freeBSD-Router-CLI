"""Detailed documentation for routercli/cli/commands/exec_cmds.py (see tools/cmdref/__init__.py)."""

_PING = "ping <host:host> [repeat <count:int(1-100000)>] [size <size:int(36-18024)>] [source <src:ip>]"
_ROUTE = "show ip route [{proto:connected|static|rip|ospf|bgp}]"
_STATIC = "ip route <net:ipv4> <mask:mask> ( <nh:ipv4> | <ifname:iface> | Null0 ) [<dist:int(1-255)>]"
_COMMIT = "commit [confirmed [<minutes:int(1-60)>]] [comment <text:line>]"
_WRITE = "( write [memory] | copy running-config startup-config )"
_PPPOE_CLIENT = "pppoe-client dial-pool-number <pool:int(1-255)> [service-name <svc:pppoesvc>]"

_LAN_POOL = [
    "configure terminal",
    "interface re0", " ip address 192.168.1.1 255.255.255.0", " exit",
    "ip dhcp excluded-address 192.168.1.1 192.168.1.99",
    "ip dhcp pool LAN", " network 192.168.1.0 255.255.255.0", " default-router 192.168.1.1",
    " dns-server 192.168.1.1", " lease 1", " exit",
    "commit", "end",
]

DOCS = {
    # ------------------------------------------------------------------ session
    "enable": {
        "topic": "session",
        "summary": "Switches from user mode (router>) to privileged mode (router#) after asking for "
                   "the enable password.",
        "details": (
            "When you log in you start in **user mode**, shown by the `>` prompt. There you can only "
            "look at things (`show`, `ping`). To change the configuration, save it or reset anything "
            "you need **privileged mode**, shown by the `#` prompt.\n\n"
            "`enable` asks for the password that was set with `enable secret`. You get three tries; "
            "after that the command fails with `% Bad secrets`."),
        "start": "exec",
        "example": ["enable", "show privilege"],
        "output": "router>enable\nPassword:\nrouter#show privilege\nCurrent privilege level is 15",
        "undo": "`disable` goes back to user mode.",
        "notes": [
            "If no enable secret is configured, `enable` refuses with `% No password set`.",
            "The password is not shown while you type it.",
        ],
        "see": ["disable", "enable secret ( [0] <password:line> | 9 <hash:line> )", "show privilege"],
    },
    "disable": {
        "topic": "session",
        "summary": "Leaves privileged mode (router#) and goes back to user mode (router>).",
        "details": (
            "Use it when you are done making changes but want to keep the session open, for example "
            "to hand the console to someone who should only look. To get back you need `enable` and "
            "the password again."),
        "example": ["disable", "show privilege"],
        "output": "router#disable\nrouter>show privilege\nCurrent privilege level is 1",
        "undo": "`enable`.",
        "see": ["enable", "( exit | logout | quit )"],
    },
    "( exit | logout | quit )": {
        "topic": "session",
        "title": "exit / logout / quit (end the session)",
        "summary": "Ends your CLI session and logs you out.",
        "details": (
            "At the `router>` or `router#` prompt, `exit`, `logout` and `quit` all do the same thing: "
            "they close the CLI. Inside configuration mode `exit` means something else (it goes up "
            "one level), see `exit (configuration modes)`."),
        "example": ["exit"],
        "notes": [
            "`exit` in privileged mode does not drop you back to user mode; it ends the session, just "
            "like Cisco IOS. Use `disable` for that.",
            "Leaving does not save anything: committed changes stay active, but use `write memory` "
            "if they must survive a reboot.",
        ],
        "see": ["disable", "exit", _WRITE],
    },
    "terminal length <lines:int(0-512)>": {
        "topic": "session",
        "summary": "Sets how many lines are printed before the output pauses with --More--.",
        "details": (
            "Long outputs such as `show running-config` are shown one screen at a time; press a key "
            "at `--More--` to continue. By default the page size is the height of your terminal.\n\n"
            "`terminal length 0` turns paging off, which is handy when you copy output into a file "
            "or a ticket."),
        "params": [("lines", "Lines per page, or `0` for no paging.")],
        "example": ["terminal length 0", "show running-config"],
        "notes": ["The setting only lasts for the current session; it is not part of the configuration.",
                  "Output is never paged when it is not going to a terminal (scripts, pipes)."],
        "see": ["show history", "show running-config [interface <ifname:iface>]"],
    },
    "configure [terminal]": {
        "topic": "workflow",
        "title": "configure terminal",
        "summary": "Enters configuration mode, where you stage changes that take effect only when you "
                   "commit them.",
        "details": (
            "The prompt changes to `router(config)#`. Everything you type there is collected in a "
            "**candidate configuration**, a working copy. Nothing changes on the router until you type "
            "`commit`; `show configuration changes` shows what you are about to apply.\n\n"
            "`configure` and `configure terminal` are the same.\n\n"
            "When you are done, `commit` and then `end` (or Ctrl-Z) to return to `router#`. If you "
            "leave with uncommitted changes, the router asks whether to commit them."),
        "example": [
            "configure terminal",
            "hostname edge1",
            "show configuration changes",
            "commit",
            "end",
        ],
        "output": ("router#configure terminal\n"
                   "Enter configuration commands, one per line.  End with CNTL/Z.\n"
                   "Changes are staged in a candidate configuration; use 'commit' to apply.\n"
                   "router(config)#hostname edge1\n"
                   "edge1(config)#show configuration changes\n"
                   "--- running-config\n"
                   "+++ candidate-config\n"
                   "@@ -1,5 +1,5 @@\n"
                   " version router-cli/FreeBSD\n"
                   " !\n"
                   "-hostname router\n"
                   "+hostname edge1\n"
                   " !\n"
                   "edge1(config)#commit\n"
                   "Updated: /etc/rc.conf\n"
                   "Commit 2 applied.\n"
                   "edge1(config)#end\n"
                   "edge1#"),
        "undo": "`abort` throws away the uncommitted changes and returns to `router#`.",
        "notes": [
            "Committed changes are active but not yet saved for the next reboot; run `write memory` too.",
            "Privileged commands work inside configuration mode with `do`, e.g. `do show ip route`.",
        ],
        "see": [_COMMIT, "abort", "show configuration changes", "end", _WRITE],
    },
    "show privilege": {
        "topic": "session",
        "summary": "Shows whether you are in user mode (level 1) or privileged mode (level 15).",
        "details": "Level 1 is the `router>` prompt, level 15 the `router#` prompt (after `enable`).",
        "example": ["show privilege"],
        "output": "Current privilege level is 15",
        "see": ["enable", "disable"],
    },
    "show history": {
        "topic": "session",
        "summary": "Lists the commands you typed in this session (the last 50).",
        "details": (
            "Useful to remember what you just did, or to copy a sequence of commands. You can also "
            "recall earlier commands with the up-arrow key."),
        "example": ["show clock", "show privilege", "show history"],
        "output": "  show clock\n  show privilege\n  show history",
        "notes": ["Only commands of the current session are listed, including mistyped ones."],
        "see": ["terminal length <lines:int(0-512)>"],
    },
    "show users": {
        "topic": "session",
        "summary": "Shows who is logged in to the router right now.",
        "details": (
            "Lists the logged-in system users with their terminal, login time and the address they "
            "came from (the output of FreeBSD's `who`). Check it before a `reload` so you do not "
            "surprise a colleague."),
        "example": ["show users"],
        "verify": "parse",
        "output": ("admin            pts/0        Dec 17 20:58 (192.168.1.10)\n"
                   "noc              pts/1        Dec 17 21:12 (192.168.1.20)"),
        "see": ["show version", "reload"],
    },
    # ------------------------------------------------------------------ monitor
    _PING: {
        "topic": "monitor",
        "summary": "Tests whether another device answers, by sending it ICMP echo requests (pings).",
        "details": (
            "The first thing to try when something \"does not work\": if the target answers, the "
            "path to it and back is working. Each reply line shows the round-trip time; the summary "
            "at the end shows how many packets were lost.\n\n"
            "By default 5 pings are sent. A destination with `:` in it (an IPv6 address) is pinged "
            "over IPv6. Press Ctrl-C to stop early."),
        "params": [
            ("host", "IP address or host name to ping, e.g. `192.168.1.20` or `example.com`."),
            ("count", "How many pings to send (default 5)."),
            ("size", "Total packet size in bytes including the IP header, e.g. `1492` to test the "
                     "full MTU of a PPPoE link."),
            ("src", "Send from this address of the router, e.g. its LAN address, to test that replies "
                    "find their way back to the LAN."),
        ],
        "example": ["ping 192.168.1.20", "ping example.com repeat 3",
                    "ping 198.51.100.1 size 1492 source 192.168.1.1"],
        "verify": "parse",
        "output": ("router#ping 192.168.1.20\n"
                   "PING 192.168.1.20 (192.168.1.20): 56 data bytes\n"
                   "64 bytes from 192.168.1.20: icmp_seq=0 ttl=64 time=0.412 ms\n"
                   "64 bytes from 192.168.1.20: icmp_seq=1 ttl=64 time=0.388 ms\n"
                   "64 bytes from 192.168.1.20: icmp_seq=2 ttl=64 time=0.401 ms\n"
                   "64 bytes from 192.168.1.20: icmp_seq=3 ttl=64 time=0.395 ms\n"
                   "64 bytes from 192.168.1.20: icmp_seq=4 ttl=64 time=0.390 ms\n"
                   "\n"
                   "--- 192.168.1.20 ping statistics ---\n"
                   "5 packets transmitted, 5 packets received, 0.0% packet loss\n"
                   "round-trip min/avg/max/stddev = 0.388/0.397/0.412/0.009 ms"),
        "notes": [
            "Many hosts (e.g. Windows PCs with the firewall on) do not answer pings; no reply does "
            "not always mean the host is down.",
            "Host names are resolved to IPv4. To ping an IPv6 host, type its IPv6 address.",
            "The output is FreeBSD's `ping` output, not the Cisco `!!!!!` style.",
        ],
        "see": ["traceroute <host:host>", "show ( arp | ip arp )", _ROUTE],
    },
    "traceroute <host:host>": {
        "topic": "monitor",
        "summary": "Shows every router (hop) on the path to a destination.",
        "details": (
            "When `ping` fails, `traceroute` tells you *where* the path breaks: each line is one "
            "router on the way, with three round-trip times. A `*` means that hop did not answer "
            "within 2 seconds.\n\n"
            "IPv6 addresses are traced with `traceroute6`. Press Ctrl-C to stop."),
        "params": [("host", "IP address or host name of the destination.")],
        "example": ["traceroute example.com"],
        "verify": "parse",
        "output": ("traceroute to example.com (93.184.215.14), 64 hops max, 40 byte packets\n"
                   " 1  198.51.100.1  4.812 ms  4.233 ms  4.120 ms\n"
                   " 2  198.51.100.65  5.017 ms  4.998 ms  5.102 ms\n"
                   " 3  * * *\n"
                   " 4  203.0.113.9  12.418 ms  12.377 ms  12.502 ms\n"
                   " 5  93.184.215.14  13.010 ms  12.944 ms  12.981 ms"),
        "notes": ["Some routers on the Internet never answer traceroute; a few `* * *` lines in the "
                  "middle are normal if the destination itself is reached."],
        "see": [_PING, _ROUTE],
    },
    "show version": {
        "topic": "monitor",
        "summary": "Shows the router-cli version, the FreeBSD kernel, the hostname and the uptime.",
        "details": "Include this output when you ask for help or report a problem.",
        "example": ["show version"],
        "verify": "parse",
        "output": ("router-cli 1.0.0, Cisco IOS-style shell for FreeBSD\n"
                   "Kernel: FreeBSD 14.2-RELEASE FreeBSD 14.2-RELEASE GENERIC\n"
                   "Machine: amd64, hostname router\n"
                   "Python 3.11.11\n"
                   "9:32PM  up 12 days,  3:04, 1 user, load averages: 0.08, 0.05, 0.01"),
        "see": ["show clock", "show users"],
    },
    "show clock": {
        "topic": "monitor",
        "summary": "Shows the router's current date and time.",
        "details": (
            "Log messages and DHCP leases use this clock, so it should be right. If it is wrong, "
            "configure an NTP server and check `show ntp associations`."),
        "example": ["show clock"],
        "output": "*21:32:42.000 PST Thu Dec 17 2026",
        "see": ["show ntp associations", "ntp server <server:host>"],
    },
    "show interfaces [<ifname:iface>]": {
        "topic": "monitor",
        "summary": "Shows the detailed state of the network interfaces (link, addresses, MTU, MAC).",
        "details": (
            "Without a name it lists every interface; with a name it shows just that one. For each "
            "interface you see, like on Cisco IOS:\n\n"
            "- **`is up, line protocol is up`**: the first word is the admin state (`administratively "
            "down` after `shutdown`), the second whether there is a working link (cable plugged in, or "
            "PPPoE session connected).\n"
            "- **Hardware / address**: the MAC address.\n"
            "- **Internet address**: the IPv4 address and prefix length, plus secondary and IPv6 "
            "addresses.\n"
            "- **Encapsulation**: `802.1Q Virtual LAN` for VLAN subinterfaces, `PPP` for dialers.\n"
            "- **Duplex/speed** of the link, then the **packet, byte and error counters**. Growing "
            "`input errors` usually mean a bad cable or a duplex mismatch.\n\n"
            "For a one-line-per-interface overview use `show ip interface brief`."),
        "params": [("ifname", "Optional interface name, e.g. `re0`, `re0.10` or `dialer1`.")],
        "example": ["show interfaces re0"],
        "verify": "parse",
        "output": ("re0 is up, line protocol is up\n"
                   "  Hardware is Ethernet, address is 000d.b94a.1234 (bia 000d.b94a.1234)\n"
                   "  Description: LAN\n"
                   "  Internet address is 192.168.1.1/24\n"
                   "  MTU 1500 bytes, BW 1000000 Kbit/sec\n"
                   "  Encapsulation ARPA, loopback not set\n"
                   "  Full-duplex, 1000Mb/s, media type is 1000baseT\n"
                   "     1843302 packets input, 1270433987 bytes\n"
                   "     0 input errors\n"
                   "     1210554 packets output, 301228850 bytes\n"
                   "     0 output errors, 0 collisions"),
        "notes": ["`line protocol is down` on an enabled Ethernet port means no cable, or the device "
                  "at the other end is off.",
                  "The counters count since boot; `clear counters` does not reset them."],
        "see": ["show ip interface brief", "interface <ifname:iface>"],
    },
    "show ip interface brief": {
        "topic": "monitor",
        "summary": "Shows one line per interface with its IPv4 address and whether it is up.",
        "details": (
            "The quickest health check. **Status** is `up` when the interface is enabled and "
            "`administratively down` when it was turned off with `shutdown`. **Protocol** is `up` "
            "when there is a working link (cable plugged in, or PPPoE session connected).\n\n"
            "**Method** tells where the address comes from: `manual` (`ip address`), `DHCP` "
            "(`ip address dhcp`), `IPCP` (a PPPoE dialer; the address is shown only while connected) "
            "or `unset`."),
        "example": ["show ip interface brief"],
        "verify": "parse",
        "output": ("Interface       IP-Address        OK?  Method  Status                 Protocol\n"
                   "lo0             127.0.0.1         YES  unset   up                     up\n"
                   "re0             192.168.1.1       YES  manual  up                     up\n"
                   "re0.10          192.168.10.1      YES  manual  up                     up\n"
                   "re1             unassigned        YES  unset   up                     up\n"
                   "re2             unassigned        YES  unset   administratively down  down\n"
                   "dialer1         203.0.113.45      YES  IPCP    up                     up"),
        "notes": ["A dialer that shows `up` / `down` is still dialing or its login was rejected: see "
                  "`show pppoe session` and `show pppoe log`."],
        "see": ["show interfaces [<ifname:iface>]", "ip address <addr:ipv4> <mask:mask> [secondary]",
                "shutdown"],
    },
    "show ( arp | ip arp )": {
        "topic": "monitor",
        "title": "show arp / show ip arp",
        "summary": "Shows the ARP table: which MAC address belongs to which IP address on your local networks.",
        "details": (
            "Before the router can send a packet to a device on a LAN it has to learn the device's "
            "MAC (hardware) address. The ARP table lists what it has learned. If a device you just "
            "pinged appears here, it is reachable at Ethernet level, even if it ignored the ping.\n\n"
            "`show arp` and `show ip arp` are the same. **Age** is the number of minutes since the "
            "entry was learned (`-` = the router's own address); `Incomplete` means the router asked "
            "but got no answer."),
        "example": ["show ip arp"],
        "verify": "parse",
        "output": ("Protocol  Address          Age (min)  Hardware Addr   Type   Interface\n"
                   "Internet  192.168.1.1             -   000d.b94a.1234  ARPA   re0\n"
                   "Internet  192.168.1.20            1   3c22.fb11.2233  ARPA   re0\n"
                   "Internet  192.168.10.50           5   58ef.68aa.bbcc  ARPA   re0.10"),
        "undo": "`clear arp-cache` empties the table; it is relearned automatically.",
        "see": ["clear arp-cache", _PING],
    },
    "show ntp associations": {
        "topic": "monitor",
        "summary": "Shows the NTP time servers the router uses and how well it is synchronized.",
        "details": (
            "The line starting with `*` is the server the clock is currently synchronized to; `+` "
            "marks good candidates, `x` and `-` servers that are ignored; `~` marks servers you "
            "configured with `ntp server`. `offset` is how far off the clock is (in milliseconds); "
            "`reach` is 377 when the last 8 queries were all answered. If no line has a `*`, the clock "
            "is not synchronized yet (this can take a few minutes after start-up)."),
        "example": ["show ntp associations"],
        "verify": "parse",
        "output": ("  address         ref clock       st   when   poll reach  delay  offset   disp\n"
                   "*~203.0.113.123   .GPS.            1     34     64   377 11.204  -0.318  0.142\n"
                   "+~198.51.100.123  203.0.113.5      2     12     64   377 15.877   0.611  0.201\n"
                   " * sys.peer, # selected, + candidate, - outlyer, x falseticker, ~ configured"),
        "notes": ["`%NTP is not enabled.` means no `ntp server` is configured."],
        "see": ["ntp server <server:host>", "show clock"],
    },
    "show hosts": {
        "topic": "monitor",
        "summary": "Shows the DNS settings: domain name, name servers, whether the DNS server is on, "
                   "and the static host table.",
        "details": (
            "Use it to check how the router resolves names. The host table lists the names added "
            "with `ip host`; when `ip dns server` is enabled, LAN clients can resolve these names "
            "through the router too."),
        "setup": ["configure terminal", "ip domain-name example.com", "ip name-server 1.1.1.1 9.9.9.9",
                  "ip dns server", "ip host nas 192.168.1.10", "ip host printer 192.168.1.11", "commit", "end"],
        "example": ["show hosts"],
        "output": ("Default domain is example.com\n"
                   "Name servers are 1.1.1.1, 9.9.9.9\n"
                   "DNS server (dnsmasq) is enabled\n"
                   "\n"
                   "Host                            Address\n"
                   "nas                             192.168.1.10\n"
                   "printer                         192.168.1.11"),
        "see": ["ip host <name:word> <addr:ip>", "ip name-server <a:ip> [<b:ip> [<c:ip>]]", "ip dns server",
                "( ip domain-name | ip domain name ) <domain:word>"],
    },
    "show vlans": {
        "topic": "monitor",
        "summary": "Lists the configured VLAN subinterfaces with their parent port and address.",
        "details": (
            "Each VLAN is a subinterface such as `re0.10` (VLAN 10 on port `re0`), created with "
            "`interface re0.10`. This table shows them all at a glance."),
        "setup": ["configure terminal",
                  "interface re0.10", " ip address 192.168.10.1 255.255.255.0", " exit",
                  "interface re0.20", " ip address 192.168.20.1 255.255.255.0", " exit",
                  "commit", "end"],
        "example": ["show vlans"],
        "output": ("VLAN  Interface     Parent    Address\n"
                   "10    re0.10        re0       192.168.10.1/24\n"
                   "20    re0.20        re0       192.168.20.1/24"),
        "see": ["encapsulation dot1Q <vid:int(1-4094)>", "interface <ifname:iface>"],
    },
    "show ip protocols": {
        "topic": "monitor",
        "summary": "Summarizes every configured routing protocol (OSPF, RIP, BGP): networks, passive "
                   "interfaces, redistribution and neighbors.",
        "details": (
            "A good first look when dynamic routing does not behave: it shows which networks each "
            "protocol advertises, which interfaces are passive, what is redistributed and which "
            "neighbors routes are learned from. Protocols that are not configured are not listed; "
            "with none configured the output is empty."),
        "example": ["show ip protocols"],
        "verify": "parse",
        "output": ('Routing Protocol is "ospf 1"\n'
                   "  Outgoing update filter list for all interfaces is not set\n"
                   "  Incoming update filter list for all interfaces is not set\n"
                   "  Router ID 192.168.1.1\n"
                   "  It is an autonomous system boundary router\n"
                   "  Redistributing External Routes from,\n"
                   "    connected, includes subnets in redistribution\n"
                   "  Number of areas in this router is 1. 1 normal 0 stub 0 nssa\n"
                   "  Routing for Networks:\n"
                   "    192.168.1.0 0.0.0.255 area 0\n"
                   "    10.0.0.0 0.0.0.255 area 0\n"
                   "  Passive Interface(s):\n"
                   "    re0\n"
                   "  Distance: (default is 110)"),
        "see": ["show ip ospf {what:neighbor|interface|database}", "show ip rip [{what:database|status}]",
                "show ip bgp [summary]", _ROUTE],
    },
    "show pppoe session": {
        "topic": "pppoe",
        "summary": "Shows each PPPoE dialer: its port, whether ppp is running, whether the session is "
                   "up, and the addresses the ISP assigned.",
        "details": (
            "One line per `interface dialerN`. **PPPoE port** is the Ethernet port(s) whose "
            "`pppoe-client dial-pool-number` matches the dialer's pool. **ppp** is `running`, "
            "`stopped` or `shutdown`. **Session** is `UP` once the login succeeded; then "
            "**Address** is your public address, **Peer** the ISP's gateway and **MTU** the "
            "negotiated MTU (usually 1492).\n\n"
            "If the session stays DOWN while ppp is running, the router is still dialing or the ISP "
            "rejected the login: look at `show pppoe log`."),
        "example": ["show pppoe session"],
        "verify": "parse",
        "output": ("Interface  PPPoE port      ppp       Session  Address          Peer             MTU\n"
                   "dialer1    re1             running   UP       203.0.113.45     198.51.100.1     1492\n"
                   "dialer2    re2             running   DOWN     -                -                -\n"
                   "\n"
                   "Session DOWN while ppp is running = still dialing or login rejected: see 'show pppoe log'."),
        "notes": ["Without any dialer configured it prints `No PPPoE client configured`."],
        "see": ["show pppoe log", "clear pppoe all", _PPPOE_CLIENT, "dialer pool <pool:int(1-255)>"],
    },
    "show pppoe log": {
        "topic": "pppoe",
        "summary": "Shows the last 100 lines of the PPP log, to find out why a dialer does not connect.",
        "details": (
            "When `show pppoe session` says a dialer is DOWN although ppp is running, the log tells "
            "you why: no answer from the ISP (wrong port, VLAN or cable), a rejected login "
            "(wrong user name or password), or an address negotiation problem. The lines come from "
            "`/var/log/ppp.log`."),
        "example": ["show pppoe log"],
        "verify": "parse",
        "output": ("Dec 17 21:30:01 router ppp[1834]: Phase: deflink: Connected!\n"
                   "Dec 17 21:30:02 router ppp[1834]: LCP: deflink: State change Ack-Sent --> Opened\n"
                   "Dec 17 21:30:02 router ppp[1834]: Phase: deflink: his = CHAP 0x05, mine = none\n"
                   "Dec 17 21:30:02 router ppp[1834]: Phase: Chap Output: user1@isp1.example\n"
                   "Dec 17 21:30:02 router ppp[1834]: Phase: Chap Input: SUCCESS\n"
                   "Dec 17 21:30:02 router ppp[1834]: IPCP: myaddr 203.0.113.45 hisaddr = 198.51.100.1\n"
                   "Dec 17 21:30:02 router ppp[1834]: Phase: bundle: Network"),
        "notes": ["Only available in privileged mode (router#).",
                  "Add `| include CHAP` or `| include IPCP` to narrow the output."],
        "see": ["show pppoe session", "clear pppoe all", "ppp chap password ( [0] <pw:line> | 7 <enc:word> )"],
    },
    "show ip dhcp binding": {
        "topic": "dhcp",
        "summary": "Lists the addresses the DHCP server has handed out, with MAC address, lease end and host name.",
        "details": (
            "Use it to find which IP address a device got, or to check that the DHCP server works at "
            "all. The list comes from the DHCP server's lease file; it is empty until the first "
            "client has received an address."),
        "example": ["show ip dhcp binding"],
        "verify": "parse",
        "output": ("IP address        Hardware address    Lease expiration          Hostname\n"
                   "192.168.1.100     3c:22:fb:11:22:33   Dec 18 2026 09:14 PM      laptop\n"
                   "192.168.1.101     58:ef:68:aa:bb:cc   Dec 18 2026 07:02 AM      phone\n"
                   "192.168.1.10      00:11:32:0a:0b:0c   Infinite                  nas"),
        "notes": ["Static bindings (`static-bind`) appear here only after the device has asked for its address."],
        "see": ["show ip dhcp pool [<pname:dhcppool>]", "ip dhcp pool <name:dhcppool>"],
    },
    "show ip dhcp pool [<pname:dhcppool>]": {
        "topic": "dhcp",
        "summary": "Shows the settings of the DHCP pools and the range of addresses each one can hand out.",
        "details": (
            "For every pool it shows the network, the default router and DNS servers given to "
            "clients, the lease time, how many addresses are **assignable** (the network minus "
            "excluded addresses) and the static bindings.\n\n"
            "Check it when clients get no address: an empty range usually means the excluded "
            "addresses cover the whole network."),
        "params": [("pname", "Optional pool name, to show only that pool.")],
        "setup": _LAN_POOL,
        "example": ["show ip dhcp pool LAN"],
        "output": ("Pool LAN :\n"
                   " Network               : 192.168.1.0/24\n"
                   " Default router        : 192.168.1.1\n"
                   " DNS servers           : 192.168.1.1\n"
                   " Lease                 : 86400s\n"
                   " Assignable addresses  : 155\n"
                   "   192.168.1.100 - 192.168.1.254"),
        "see": ["ip dhcp pool <name:dhcppool>", "ip dhcp excluded-address <lo:ipv4> [<hi:ipv4>]",
                "show ip dhcp binding"],
    },
    # ------------------------------------------------------------------ routing
    _ROUTE: {
        "topic": "static",
        "title": "show ip route",
        "summary": "Shows the IPv4 routing table: for every destination network, where the router sends the traffic.",
        "details": (
            "Each line starts with a code telling where the route came from: `C` connected (a network "
            "on one of your interfaces), `L` local (the router's own address), `S` static (`ip route`, "
            "or a default route from DHCP/PPPoE), `O` OSPF, `R` RIP, `B` BGP. A `*` after the code "
            "marks the **default route** (0.0.0.0/0), used for everything else - normally towards "
            "your ISP.\n\n"
            "Learned routes show `[distance/metric]` and `via` the next router. When two sources "
            "know the same network, the lower distance wins.\n\n"
            "Add a protocol keyword to see only those routes, e.g. `show ip route ospf`."),
        "params": [("proto", "Optional filter: `connected` (C and L), `static`, `rip`, `ospf` or `bgp`.")],
        "example": ["show ip route", "show ip route static"],
        "verify": "parse",
        "output": ("Codes: L - local, C - connected, S - static, R - RIP, B - BGP\n"
                   "       O - OSPF, IA - OSPF inter area\n"
                   "       E1 - OSPF external type 1, E2 - OSPF external type 2\n"
                   "       i - IS-IS, * - candidate default\n"
                   "\n"
                   "Gateway of last resort is 198.51.100.1 to network 0.0.0.0\n"
                   "\n"
                   "S*    0.0.0.0/0 [1/0] via 198.51.100.1\n"
                   "      192.168.1.0/24 is variably subnetted, 2 subnets, 2 masks\n"
                   "C        192.168.1.0/24 is directly connected, re0\n"
                   "L        192.168.1.1/32 is directly connected, re0\n"
                   "O     192.168.2.0/24 [110/20] via 10.0.0.2, 00:12:41, re2\n"
                   "S     192.168.50.0/24 [1/0] via 192.168.1.254"),
        "notes": ["When OSPF, RIP or BGP is configured the table comes from the routing daemon (FRR); "
                  "otherwise it is read from the kernel."],
        "see": [_STATIC, "show ipv6 route", "show ip protocols", "traceroute <host:host>"],
    },
    "show ipv6 route": {
        "topic": "ipv6",
        "summary": "Shows the IPv6 routing table.",
        "details": (
            "Lists every IPv6 route in Cisco style: the code letter (`C` connected, `L` the router's "
            "own address, `S` static, `B` BGP), the prefix, `[distance/metric]`, and on the next line "
            "where the traffic goes. `::/0` is the IPv6 default route. Link-local (`FE80::`) and "
            "multicast routes are not shown."),
        "example": ["show ipv6 route"],
        "verify": "parse",
        "output": ("IPv6 Routing Table - default - 5 entries\n"
                   "Codes: C - Connected, L - Local, S - Static, B - BGP, R - RIP\n"
                   "       O - OSPF Intra, OI - OSPF Inter, OE1 - OSPF ext 1, OE2 - OSPF ext 2\n"
                   "\n"
                   "S   ::/0 [1/0]\n"
                   "     via 2001:DB8:FFFF::1\n"
                   "C   2001:DB8:1::/64 [0/0]\n"
                   "     via re0, directly connected\n"
                   "L   2001:DB8:1::1/128 [0/0]\n"
                   "     via re0, receive\n"
                   "C   2001:DB8:FFFF::/64 [0/0]\n"
                   "     via re1, directly connected\n"
                   "L   2001:DB8:FFFF::2/128 [0/0]\n"
                   "     via re1, receive"),
        "see": ["ipv6 route <pfx:ipv6pfx> ( <nh:ipv6> | <ifname:iface> | Null0 )", "ipv6 unicast-routing", _ROUTE],
    },
    "show ip ospf {what:neighbor|interface|database}": {
        "topic": "ospf",
        "summary": "Shows OSPF neighbors, OSPF-enabled interfaces, or the OSPF link-state database.",
        "details": (
            "`neighbor` is the one you need most: every OSPF router next to you should be listed in "
            "state `FULL` (on Ethernet `FULL/DR`, `FULL/BDR` or `FULL/DROTHER`). A neighbor stuck in "
            "`INIT` or `EXSTART`, or missing entirely, usually means mismatched area, hello/dead "
            "timers, network type or MTU.\n\n"
            "`interface` shows each interface's area, cost, state, designated router and timers. "
            "`database` lists the link-state advertisements (LSAs) the router knows - mostly useful "
            "for experts."),
        "params": [("what", "`neighbor`, `interface` or `database`.")],
        "example": ["show ip ospf neighbor"],
        "verify": "parse",
        "output": ("\n"
                   "Neighbor ID     Pri   State           Dead Time   Address         Interface\n"
                   "192.168.2.1       1   FULL/DR         00:00:36    10.0.0.2        re2\n"
                   "192.168.3.1       1   FULL/BDR        00:00:33    10.0.0.3        re2"),
        "notes": ["Prints nothing if OSPF is not configured, and `% Routing process is not running` if "
                  "the routing daemon is down."],
        "see": ["router ospf <pid:int(1-65535)>", "network <net:ipv4> <wild:wildcard> area <area:area>",
                "show ip protocols", "clear ip ospf process"],
    },
    "show ip rip [{what:database|status}]": {
        "topic": "rip",
        "summary": "Shows the routes RIP knows (database) or the RIP settings and neighbors (status).",
        "details": (
            "Without a keyword, or with `database`, it lists every network in the RIP database: "
            "connected ones, redistributed ones, and those learned from neighbors with `[hop count] "
            "via` the neighbor and the time until the route expires.\n\n"
            "`status` shows the same summary as `show ip protocols` does for RIP: version, timers, "
            "interfaces, networks and the neighbors updates were received from."),
        "params": [("what", "`database` (default) or `status`.")],
        "example": ["show ip rip"],
        "verify": "parse",
        "output": ("192.168.1.0/24    directly connected, re0\n"
                   "192.168.2.0/24\n"
                   "    [2] via 10.0.0.2, 00:02:41, re2\n"
                   "192.168.50.0/24    redistributed"),
        "notes": ["Prints nothing if RIP is not configured, and `% Routing process is not running` if "
                  "the routing daemon is down."],
        "see": ["router rip", "version {v:1|2}", "show ip protocols"],
    },
    "show ip bgp [summary]": {
        "topic": "bgp",
        "summary": "Shows the BGP table (all received and advertised networks) or, with summary, the "
                   "state of each BGP neighbor.",
        "details": (
            "`show ip bgp summary` is the health check: every neighbor should show a number of "
            "received prefixes in the last column. A word there instead (`Idle`, `Active`, `Connect`) "
            "means the session is not established - check addresses, AS numbers and reachability.\n\n"
            "`show ip bgp` lists every network: `*` valid, `>` best (the one used), with next hop, "
            "metric, local preference, weight and the AS path; the last letter is the origin."),
        "params": [("summary", "Show only the neighbor summary.")],
        "example": ["show ip bgp summary", "show ip bgp"],
        "verify": "parse",
        "output": ("router#show ip bgp summary\n"
                   "BGP router identifier 192.168.1.1, local AS number 65001\n"
                   "BGP table version is 7, main routing table version 7\n"
                   "3 network entries using 576 bytes of memory\n"
                   "\n"
                   "Neighbor        V           AS MsgRcvd MsgSent   TblVer  InQ OutQ Up/Down  State/PfxRcd\n"
                   "198.51.100.1    4        64500     212     205        0    0    0 03:21:07        2\n"
                   "router#show ip bgp\n"
                   "BGP table version is 7, local router ID is 192.168.1.1\n"
                   "Status codes: s suppressed, d damped, h history, * valid, > best, i - internal,\n"
                   "              S Stale, m multipath\n"
                   "Origin codes: i - IGP, e - EGP, ? - incomplete\n"
                   "\n"
                   "     Network          Next Hop            Metric LocPrf Weight Path\n"
                   " *>  0.0.0.0/0        198.51.100.1             0             0 64500 i\n"
                   " *>  192.168.1.0      0.0.0.0                  0          32768 i\n"
                   " *>  203.0.113.0      198.51.100.1             0             0 64500 i"),
        "notes": ["Fails with `% BGP not active` if BGP is not configured."],
        "see": ["router bgp <asn:int(1-4294967295)>", "neighbor <nb:ip> remote-as <asn:int(1-4294967295)>",
                "clear ip bgp *", "show ip protocols"],
    },
}


# Configuration workflow, config/ACL/NAT shows, clear and reload.
_COMMIT = "commit [confirmed [<minutes:int(1-60)>]] [comment <text:line>]"
_WRITE = "( write [memory] | copy running-config startup-config )"
_SHOW_RUN = "show running-config [interface <ifname:iface>]"
_CHANGES = "show configuration changes"
_ARCHIVE = "show archive"
_ARCHIVE_CFG = "show archive config <id:int(1-999999)>"
_ARCHIVE_DIFF = "show archive diff <id:int(1-999999)>"
_ROLLBACK = "rollback [<id:int(1-999999)>]"
_START = "show startup-config"
_CAND = "show candidate-config"
_COPY_START = "copy startup-config running-config"
_PF = "show pf {what:rules|nat|info|states}"
_NAT_TRANS = "show ip nat translations"
_ACLS = "show access-lists [<acl:acl>]"

# A LAN address committed as archive entry 2 (entry 1 is the initial configuration).
_LAN = [
    "configure terminal",
    "interface re0", " ip address 192.168.1.1 255.255.255.0", " exit",
    "commit comment LAN address",
    "end",
]

# Interfaces, NAT and an inbound ACL, committed.
_NAT = [
    "configure terminal",
    "interface re0", " ip address 192.168.1.1 255.255.255.0", " ip nat inside", " exit",
    "interface re1", " ip address dhcp", " ip nat outside", " exit",
    "access-list 1 permit 192.168.1.0 0.0.0.255",
    "ip nat inside source list 1 interface re1 overload",
    "ip access-list extended LAN-IN",
    " permit tcp 192.168.1.0 0.0.0.255 any eq 443",
    " deny ip any any log",
    " exit",
    "interface re0", " ip access-group LAN-IN in", " exit",
    "commit",
    "end",
]

_DIALER = [
    "configure terminal",
    "ip name-server 1.1.1.1",
    "interface re1", " pppoe enable group global", " pppoe-client dial-pool-number 1", " exit",
    "interface dialer1", " ip address negotiated", " ip nat outside", " dialer pool 1",
    " ppp chap hostname user1@isp1.example", " ppp chap password Isp1Password", " exit",
    "commit",
    "end",
]

_MODEL = (
    "router-cli keeps **three configurations**:\n\n"
    "* **candidate** - your draft. `configure terminal` copies the running configuration into it, "
    "and every configuration command you type changes only the draft. Nothing on the router "
    "changes yet.\n"
    "* **running** - what the router is doing right now. `commit` checks the candidate, applies it "
    "to the system and makes it the new running configuration.\n"
    "* **startup** - a saved \"known good\" copy, written only by `write memory`.")

_MORE = {
    # ------------------------------------------------------------------ show configurations
    _SHOW_RUN: {
        "topic": "workflow",
        "summary": "Shows the configuration the router is using right now (the last commit).",
        "details": (
            "The running configuration is the result of your last `commit`. It is printed in the same "
            "command format you type, so you can copy lines from it.\n\n"
            "Uncommitted changes you made in configuration mode are **not** shown here; use "
            "`show candidate-config` or `show configuration changes` for those.\n\n"
            "Add `interface NAME` to see only one interface, or filter the output with `| include` / "
            "`| section`, e.g. `show running-config | include nat`."),
        "params": [("ifname", "Show only this interface's section, e.g. `re0`.")],
        "setup": _LAN,
        "example": [
            "show running-config",
            "show running-config interface re0",
        ],
        "expect": ["ip address 192.168.1.1 255.255.255.0"],
        "output": "interface re0\n ip address 192.168.1.1 255.255.255.0\n no shutdown\n!\nend",
        "notes": [
            "`% Interface re1 is not configured` means the interface has no settings in the running "
            "configuration yet (or you forgot to `commit`).",
            "The `enable secret` is shown only as a hash, never as the password itself.",
        ],
        "see": ["write terminal", _CAND, _CHANGES, _START],
    },
    "write terminal": {
        "topic": "workflow",
        "summary": "Shows the running configuration (the old Cisco name for show running-config).",
        "details": "Prints exactly the same as `show running-config`. It does **not** save anything.",
        "example": ["write terminal"],
        "expect": ["hostname router"],
        "see": [_SHOW_RUN, _WRITE],
    },
    _START: {
        "topic": "workflow",
        "summary": "Shows the configuration that was last saved with write memory.",
        "details": (
            "The startup configuration is a saved copy, a \"known good\" snapshot you can return to "
            "with `copy startup-config running-config`.\n\n"
            "Note: in router-cli, `commit` already makes changes survive a reboot (it writes the "
            "FreeBSD system files such as `/etc/rc.conf`). The startup configuration is **not** what "
            "the router loads at boot; it is your backup point."),
        "setup": [
            "configure terminal", "hostname edge", "commit", "end",
            "write memory",
        ],
        "example": ["show startup-config | include hostname"],
        "expect": ["hostname edge"],
        "output": "hostname edge",
        "notes": ["`% startup-config is not present` appears after `write erase`; save again with "
                  "`write memory`."],
        "see": [_WRITE, _COPY_START, "write erase", _SHOW_RUN],
    },
    _CAND: {
        "topic": "workflow",
        "summary": "Shows the complete draft configuration you are editing, including uncommitted changes.",
        "details": (
            _MODEL + "\n\n"
            "`show candidate-config` prints the whole draft. It works in configuration mode (no `do` "
            "needed) and in `router#`; outside configuration mode there is no draft, so it shows the "
            "running configuration."),
        "example": [
            "configure terminal",
            "hostname edge",
            "show candidate-config | include hostname",
            "commit",
            "end",
        ],
        "expect": ["hostname edge"],
        "output": "hostname edge",
        "notes": ["For a large configuration, `show configuration changes` (only the differences) is "
                  "usually easier to read."],
        "see": [_CHANGES, _COMMIT, _SHOW_RUN],
    },
    _CHANGES: {
        "topic": "workflow",
        "summary": "Shows what your uncommitted changes would change, as a diff between running and candidate.",
        "details": (
            _MODEL + "\n\n"
            "Before you `commit`, check your draft with `show configuration changes`. Lines starting "
            "with `+` will be added, lines starting with `-` will be removed. `No differences.` means "
            "there is nothing to commit.\n\n"
            "It works directly in configuration mode (no `do` needed)."),
        "example": [
            "configure terminal",
            "interface re0",
            " ip address 192.168.1.1 255.255.255.0",
            " exit",
            "show configuration changes",
            "commit",
            "end",
        ],
        "expect": ["+ ip address 192.168.1.1 255.255.255.0"],
        "output": ("--- running-config\n+++ candidate-config\n@@ -8,4 +8,8 @@\n !\n !\n+interface re0\n"
                   "+ ip address 192.168.1.1 255.255.255.0\n+ no shutdown\n+!\n !\n end"),
        "notes": ["Entering an interface (`interface re2`, `exit`) without changing anything is not "
                  "counted as a change."],
        "see": [_COMMIT, "abort", _CAND],
    },

    # ------------------------------------------------------------------ archive
    _ARCHIVE: {
        "topic": "workflow",
        "summary": "Lists the history of commits (the archive), newest first.",
        "details": (
            "Every successful `commit` (also `rollback`, `commit force` and `copy startup-config "
            "running-config`, which commit internally) stores a complete copy of the new configuration "
            "with a number (ID), the time, the user and the commit comment. Entry 1 is the initial "
            "configuration from installation.\n\n"
            "Use the IDs with `show archive config`, `show archive diff` and `rollback`. If a "
            "`commit confirmed` is waiting for confirmation, the remaining time until the automatic "
            "rollback is shown at the end."),
        "setup": _LAN,
        "example": ["show archive"],
        "expect": ["LAN address", "initial configuration"],
        "output": ("ID      Time                      User        Comment\n"
                   "2       2026-12-01 10:15:02 UTC   admin       LAN address\n"
                   "1       2026-11-30 18:02:41 UTC   root        initial configuration"),
        "notes": ["Only the last 30 commits are kept; older ones are deleted automatically.",
                  "Give commits a comment (`commit comment ...`) so you can find them later."],
        "see": [_ARCHIVE_CFG, _ARCHIVE_DIFF, _ROLLBACK, _COMMIT],
    },
    _ARCHIVE_CFG: {
        "topic": "workflow",
        "summary": "Shows a complete configuration from the commit history.",
        "details": ("Use it to look at how the router was configured at an earlier commit before you "
                    "roll back to it."),
        "params": [("id", "Archive entry number from `show archive`.")],
        "setup": _LAN,
        "example": ["show archive config 2 | include ip address"],
        "expect": ["ip address 192.168.1.1 255.255.255.0"],
        "output": " ip address 192.168.1.1 255.255.255.0",
        "notes": ["`% Archive N not found` means the entry does not exist (never created, or older "
                  "than the last 30 commits)."],
        "see": [_ARCHIVE, _ARCHIVE_DIFF, _ROLLBACK],
    },
    _ARCHIVE_DIFF: {
        "topic": "workflow",
        "summary": "Shows the differences between an archived configuration and the running configuration.",
        "details": (
            "Lines with `-` are in the archived entry only, lines with `+` are in the running "
            "configuration only. In other words: the `+` lines were added since that commit. "
            "`No differences.` means the running configuration equals that entry."),
        "params": [("id", "Archive entry number from `show archive`.")],
        "setup": _LAN,
        "example": ["show archive diff 1"],
        "expect": ["+ ip address 192.168.1.1 255.255.255.0"],
        "output": ("--- archive-1\n+++ running-config\n@@ -8,4 +8,8 @@\n !\n !\n+interface re0\n"
                   "+ ip address 192.168.1.1 255.255.255.0\n+ no shutdown\n+!\n !\n end"),
        "see": [_ARCHIVE, _ARCHIVE_CFG, _ROLLBACK],
    },

    # ------------------------------------------------------------------ ACL / pf / NAT state
    _ACLS: {
        "topic": "acl",
        "summary": "Lists the access lists of the running configuration with their line numbers.",
        "details": (
            "Shows each committed access list (standard or extended) and its entries with their "
            "sequence numbers, which you need to insert or delete single lines of a named list.\n\n"
            "Give a name or number to show only one list. Uncommitted changes are not shown. The "
            "list does not show hit counters; for those use `show pf rules`."),
        "params": [("acl", "Number or name of one access list (optional).")],
        "setup": _NAT,
        "example": ["show access-lists LAN-IN"],
        "expect": ["permit tcp 192.168.1.0 0.0.0.255 any eq 443"],
        "output": ("Extended IP access list LAN-IN\n    10 permit tcp 192.168.1.0 0.0.0.255 any eq 443\n"
                   "    20 deny ip any any log\n\n(Hit counters: 'show pf rules')"),
        "notes": ["`% Access list X not found` means no such list is committed."],
        "see": ["ip access-list {kind:standard|extended} <name:acl>", _PF, "clear counters"],
    },
    _PF: {
        "topic": "acl",
        "title": "show pf",
        "summary": "Shows the state of the FreeBSD pf firewall that implements your ACLs and NAT.",
        "details": (
            "router-cli translates access lists and NAT rules into the FreeBSD packet filter (pf). "
            "These commands show what pf is actually doing:\n\n"
            "* `rules` - the active filter rules with counters (packets/bytes that matched each rule). "
            "Use it to see whether an ACL line is hit.\n"
            "* `nat` - the active NAT (translation) rules.\n"
            "* `info` - global counters: number of states, matches, dropped packets.\n"
            "* `states` - the current connection table (same as `show ip nat translations`)."),
        "params": [("what", "`rules`, `nat`, `info` or `states`.")],
        "setup": _NAT,
        "example": ["show pf rules"],
        "verify": "parse",
        "output": ("pass in quick on re0 inet proto tcp from 192.168.1.0/24 to any port = https flags S/SA keep state\n"
                   "  [ Evaluations: 1520      Packets: 8834      Bytes: 6123456     States: 12    ]\n"
                   "block drop in log quick on re0 inet all\n"
                   "  [ Evaluations: 85        Packets: 85        Bytes: 6420        States: 0     ]"),
        "notes": ["The rules use pf syntax, not Cisco syntax; each ACL line becomes a `pass` or "
                  "`block` rule on the interface it is applied to.",
                  "`clear counters` resets the counters to zero."],
        "see": [_ACLS, _NAT_TRANS, "show ip nat statistics", "clear counters"],
    },
    _NAT_TRANS: {
        "topic": "nat",
        "summary": "Shows the current connections through the router, including their NAT translations.",
        "details": (
            "Every connection a LAN device opens to the internet creates an entry (a pf *state*). For "
            "NAT connections you see the private address and port, the public address the router "
            "translated it to, and the remote host. Use it to check that NAT works and which devices "
            "are talking to what.\n\n"
            "It shows the same as `show pf states`."),
        "setup": _NAT,
        "example": ["show ip nat translations"],
        "verify": "parse",
        "output": ("all tcp 203.0.113.7:61234 (192.168.1.50:52144) -> 198.51.100.10:443       ESTABLISHED:ESTABLISHED\n"
                   "all udp 203.0.113.7:53011 (192.168.1.50:53011) -> 198.51.100.53:53       MULTIPLE:SINGLE"),
        "notes": ["The list can be long on a busy network: filter it, e.g. "
                  "`show ip nat translations | include 192.168.1.50`."],
        "see": ["show ip nat statistics", "clear ip nat translation *", _PF],
    },
    "show ip nat statistics": {
        "topic": "nat",
        "summary": "Shows global firewall/NAT counters such as the number of active translations.",
        "details": ("Prints the pf status and counters (same as `show pf info`): how many states "
                    "(connections) exist and how many packets were matched or dropped."),
        "example": ["show ip nat statistics"],
        "verify": "parse",
        "output": ("Status: Enabled for 3 days 04:12:55           Debug: Urgent\n\n"
                   "State Table                          Total             Rate\n"
                   "  current entries                      143\n"
                   "  searches                         9812345           35.4/s\n"
                   "  inserts                            81234            0.3/s\n"
                   "  removals                           81091            0.3/s"),
        "see": [_NAT_TRANS, _PF],
    },
    "show logging": {
        "topic": "monitor",
        "summary": "Shows the last 200 lines of the system log.",
        "details": (
            "The system log (`/var/log/messages`) records events such as interfaces going up or down, "
            "PPPoE reconnects, commits and who made them, and packets blocked by ACL lines with "
            "`log`. Look here first when something stopped working."),
        "example": ["show logging | include router-cli"],
        "verify": "parse",
        "output": ("Dec  1 10:15:02 router router-cli[2231]: commit 2 by admin: LAN address\n"
                   "Dec  1 10:20:44 router router-cli[2290]: startup-config saved by admin"),
        "notes": ["PPPoE details are in a separate log: `show pppoe log`."],
        "see": ["show pppoe log", _PF],
    },

    # ------------------------------------------------------------------ commit / save / rollback
    _COMMIT: {
        "topic": "workflow",
        "summary": "Checks your draft (candidate) configuration and applies it to the router.",
        "details": (
            _MODEL + "\n\n"
            "`commit` validates the candidate (and refuses it with `% Commit failed: ...` if something "
            "is wrong), writes the FreeBSD system files, applies the changes live, and stores the new "
            "configuration in the archive with a number. The change **survives a reboot** from this "
            "moment on. You stay in configuration mode and can continue editing.\n\n"
            "**`commit confirmed`** is a safety net for remote work: the change is applied, but if you do "
            "not type `commit` again within the given minutes (default 10), the router automatically "
            "goes back to the previous configuration. If a change locks you out (for example a wrong "
            "ACL on the interface you are connected through), just wait. A reboot during the waiting "
            "time also rolls back."),
        "params": [
            ("confirmed", "Apply with automatic rollback unless confirmed by a second `commit`."),
            ("minutes", "Minutes until the automatic rollback, 1-60, default 10."),
            ("text", "A comment stored in the archive (`show archive`), e.g. `comment guest VLAN`."),
        ],
        "example": [
            "configure terminal",
            "hostname edge",
            "show configuration changes",
            "commit confirmed 5 comment rename router",
            "end",
            "show archive",
            "commit",
        ],
        "expect": ["Automatic rollback in 5 minute(s)", "Commit confirmed; automatic rollback cancelled."],
        "output": ("edge(config)#commit confirmed 5 comment rename router\n"
                   "Updated: /etc/rc.conf\n"
                   "Commit 2 applied. Automatic rollback in 5 minute(s) unless confirmed with 'commit'.\n"
                   "...\n"
                   "edge#commit\n"
                   "Commit confirmed; automatic rollback cancelled."),
        "undo": "`rollback` returns to the configuration before the last commit.",
        "notes": [
            "Leaving configuration mode with `end` without `commit` discards your changes "
            "(an interactive session asks first).",
            "`% Warning: ...` lines after a commit are hints (e.g. an ACL that does not exist yet); "
            "the commit was still applied.",
            "`No configuration changes to commit.` means the draft equals the running configuration.",
            "`commit` makes changes permanent, but does not update the startup configuration; run "
            "`write memory` when you are happy with the result.",
        ],
        "see": [_CHANGES, "abort", _ROLLBACK, _WRITE, _ARCHIVE],
    },
    "commit force": {
        "topic": "workflow",
        "summary": "Re-writes and re-applies the whole running configuration to the system.",
        "details": (
            "A normal `commit` only touches what changed. `commit force` regenerates every system "
            "file and re-applies every setting. Use it when someone changed the FreeBSD files or "
            "services outside router-cli, or after repairing the system, to bring everything back in "
            "line with the running configuration.\n\n"
            "It asks for confirmation and is stored in the archive with the comment `commit force`."),
        "example": ["commit force"],
        "expect": ["Commit 2 applied."],
        "output": ("Re-apply every setting (interfaces may flap)? [confirm]\n"
                   "Updated: /etc/pf.conf, /etc/rc.conf, /usr/local/etc/dnsmasq.conf\n"
                   "Commit 2 applied."),
        "notes": ["Interfaces may briefly go down and up and PPPoE may reconnect: avoid it during busy "
                  "hours or when connected remotely."],
        "see": [_COMMIT],
    },
    _WRITE: {
        "topic": "workflow",
        "title": "write memory",
        "summary": "Saves the running configuration as the startup configuration (your known-good backup).",
        "details": (
            _MODEL + "\n\n"
            "`write memory` (or `write`, or `copy running-config startup-config`) copies the running "
            "configuration into the startup configuration.\n\n"
            "Unlike on Cisco routers, your commits already survive a reboot without this. Saving is "
            "still useful: the startup configuration is a fixed point you can return to at any time "
            "with `copy startup-config running-config`, and it is the file to back up. Save when "
            "everything works."),
        "setup": ["configure terminal", "hostname edge", "commit", "end"],
        "example": [
            "write memory",
            "show startup-config | include hostname",
        ],
        "expect": ["[OK]", "hostname edge"],
        "output": "Building configuration...\n[OK]",
        "undo": "Save again after more commits, or delete it with `write erase`.",
        "notes": ["Uncommitted changes are not saved: `commit` first, then `write memory`."],
        "see": [_START, _COPY_START, "write erase", _COMMIT],
    },
    "write erase": {
        "topic": "workflow",
        "summary": "Deletes the saved startup configuration.",
        "details": (
            "Only the saved copy is deleted. The router keeps running with its current configuration, "
            "and that configuration still survives a reboot (commits are stored in the system files).\n\n"
            "Afterwards `show startup-config` and `copy startup-config running-config` report "
            "`% startup-config is not present` until you `write memory` again. It asks for "
            "confirmation."),
        "example": ["write erase"],
        "verify": "parse",
        "output": ("Erasing the startup-config file system will remove all configuration files! "
                   "Continue? [confirm]\nErase of startup-config: complete"),
        "undo": "`write memory` creates a new startup configuration from the running one.",
        "see": [_WRITE, _START],
    },
    _COPY_START: {
        "topic": "workflow",
        "summary": "Replaces the running configuration with the saved startup configuration.",
        "details": (
            "This is the \"go back to my last saved state\" button. It shows the differences, asks "
            "for confirmation, and then commits the startup configuration, discarding every commit "
            "made since the last `write memory`.\n\n"
            "Because it is a normal commit, it appears in `show archive` and can itself be undone with "
            "`rollback`."),
        "setup": [
            "write memory",
            "configure terminal", "hostname experiment", "commit", "end",
        ],
        "example": [
            "copy startup-config running-config",
            "show running-config | include hostname",
        ],
        "expect": ["Apply startup-config now?", "hostname router"],
        "output": ("--- running-config\n+++ startup-config\n@@ -1,5 +1,5 @@\n version router-cli/FreeBSD\n"
                   " !\n-hostname experiment\n+hostname router\n !\n...\n"
                   "Apply startup-config now? [confirm]\nUpdated: /etc/rc.conf\nCommit 4 applied."),
        "undo": "`rollback` (returns to the configuration before this commit).",
        "notes": ["`% startup-config is not present` means nothing was saved yet (or it was erased "
                  "with `write erase`)."],
        "see": [_WRITE, _START, _ROLLBACK],
    },
    _ROLLBACK: {
        "topic": "workflow",
        "summary": "Returns the router to a configuration from the commit history.",
        "details": (
            "Without a number, `rollback` goes back to the configuration *before the most recent "
            "commit* (an \"undo\"). With a number it goes to that archive entry from `show archive`. "
            "It first shows what will change and asks for confirmation.\n\n"
            "A rollback is itself a new commit (comment `rollback to N`). So typing `rollback` twice "
            "undoes the rollback, and nothing in the history is ever lost."),
        "params": [("id", "Archive entry to return to (default: the one before the latest commit).")],
        "setup": _LAN,
        "example": [
            "show archive",
            "rollback",
            "show archive",
        ],
        "expect": ["Roll back to configuration 1?", "rollback to 1"],
        "output": ("--- running-config\n+++ archive-1\n@@ -8,8 +8,4 @@\n !\n !\n-interface re0\n"
                   "- ip address 192.168.1.1 255.255.255.0\n- no shutdown\n-!\n !\n end\n"
                   "Roll back to configuration 1? [confirm]\nUpdated: /etc/rc.conf\nCommit 3 applied."),
        "notes": [
            "`% No such archived configuration` means the ID does not exist (see `show archive`) or "
            "there is no earlier commit to go back to.",
            "To undo a risky change automatically, use `commit confirmed` instead.",
        ],
        "see": [_ARCHIVE, _ARCHIVE_DIFF, _COMMIT, _COPY_START],
    },
    "abort": {
        "topic": "workflow",
        "summary": "Throws away all uncommitted changes and leaves configuration mode.",
        "details": (
            "Use it when you made a mistake in your draft and want to start over. The candidate "
            "configuration is discarded and you return to `router#`; the running configuration is "
            "not touched. It works in every configuration mode."),
        "example": [
            "configure terminal",
            "hostname wrong-name",
            "abort",
            "show configuration changes",
        ],
        "expect": ["No differences."],
        "notes": ["Changes that were already committed are not undone; use `rollback` for that."],
        "see": [_CHANGES, _COMMIT, _ROLLBACK],
    },

    # ------------------------------------------------------------------ clear / reload
    "clear ip nat translation *": {
        "topic": "maintenance",
        "summary": "Deletes all current connection/NAT entries from the firewall.",
        "details": (
            "Flushes the whole pf state table. Use it after changing NAT or ACL rules so that "
            "existing connections are re-evaluated with the new rules (pf keeps using the old decision "
            "for connections that are already open)."),
        "example": ["clear ip nat translation *"],
        "verify": "parse",
        "notes": ["All open connections through the router are interrupted, possibly including your "
                  "own SSH session; devices reconnect by themselves."],
        "see": [_NAT_TRANS, "clear counters"],
    },
    "clear arp-cache": {
        "topic": "maintenance",
        "summary": "Empties the ARP table (the list of IP-to-MAC address mappings on the LANs).",
        "details": ("Use it after replacing a device or moving an IP address to another device, when "
                    "the router still sends traffic to the old MAC address. The table refills "
                    "automatically within seconds."),
        "example": ["clear arp-cache", "show arp"],
        "verify": "parse",
        "see": ["show ( arp | ip arp )"],
    },
    "clear ip ospf process": {
        "topic": "maintenance",
        "summary": "Restarts OSPF, which drops and re-forms all OSPF neighbor relationships.",
        "details": ("Use it when OSPF is stuck or after some changes that need a fresh start. It asks "
                    "`Reset ALL OSPF processes? [no]:` - answer `yes`; just pressing Enter cancels."),
        "example": ["clear ip ospf process"],
        "verify": "parse",
        "output": "Reset ALL OSPF processes? [no]: yes",
        "notes": ["OSPF routes disappear until the neighbors are back (usually tens of seconds)."],
        "see": ["show ip ospf {what:neighbor|interface|database}"],
    },
    "clear ip bgp *": {
        "topic": "maintenance",
        "summary": "Resets all BGP sessions.",
        "details": ("All BGP sessions are closed and re-established, so all BGP routes are learned "
                    "again. Use it after changing BGP policies or when a session is stuck."),
        "example": ["clear ip bgp *"],
        "verify": "parse",
        "notes": ["BGP routes are missing until the sessions come back; with full tables this can "
                  "take minutes."],
        "see": ["show ip bgp [summary]"],
    },
    "clear pppoe all": {
        "topic": "maintenance",
        "summary": "Disconnects and redials all active PPPoE (dialer) internet connections.",
        "details": ("Use it when the internet connection hangs, or after the ISP changed something. "
                    "The sessions need a few seconds to come back; check with `show pppoe session`."),
        "setup": _DIALER,
        "example": ["clear pppoe all"],
        "verify": "parse",
        "output": ("Restarted PPPoE dialer1 (the session needs a few seconds to come up: "
                   "'show pppoe session')"),
        "notes": ["`% No active PPPoE (dialer) interface` means no dialer is configured or all are "
                  "shut down.", "The internet connection is interrupted briefly and your public "
                  "address may change."],
        "see": ["clear interface <ifname:iface>", "show pppoe session"],
    },
    "clear interface <ifname:iface>": {
        "topic": "maintenance",
        "summary": "Reconnects one PPPoE (dialer) interface.",
        "details": ("Like `clear pppoe all`, but only for one ISP connection. Only dialer interfaces "
                    "can be cleared."),
        "params": [("ifname", "A configured, not shut down dialer interface, e.g. `dialer1`.")],
        "setup": _DIALER,
        "example": ["clear interface dialer1"],
        "verify": "parse",
        "output": ("Restarted PPPoE dialer1 (the session needs a few seconds to come up: "
                   "'show pppoe session')"),
        "notes": ["`% Only dialer interfaces can be cleared` appears for Ethernet ports like `re0`; "
                  "use `shutdown` / `no shutdown` on them instead."],
        "see": ["clear pppoe all", "show pppoe session"],
    },
    "clear counters": {
        "topic": "maintenance",
        "summary": "Resets the firewall rule counters shown by show pf rules to zero.",
        "details": ("Clear the counters, generate some traffic, then look at `show pf rules` to see "
                    "exactly which ACL lines that traffic hit."),
        "example": ["clear counters", "show pf rules"],
        "verify": "parse",
        "notes": ["Interface counters (`show interfaces`) are not reset."],
        "see": [_PF, _ACLS],
    },
    "reload": {
        "topic": "maintenance",
        "summary": "Restarts the router.",
        "details": (
            "If the running configuration differs from the saved startup configuration, it first asks "
            "`System configuration has been modified. Save? [yes/no]:` (`yes` runs `write memory`). "
            "Then it asks for confirmation and reboots.\n\n"
            "Your committed configuration is applied after the restart even if you answer `no`; "
            "uncommitted changes are lost. A `commit confirmed` that was not confirmed yet is rolled "
            "back during the boot."),
        "example": ["reload"],
        "verify": "parse",
        "output": ("System configuration has been modified. Save? [yes/no]: yes\nBuilding configuration...\n"
                   "[OK]\nProceed with reload? [confirm]"),
        "notes": ["The router is unreachable for one to a few minutes. Make sure you have console "
                  "access when working remotely."],
        "see": [_WRITE, _COMMIT],
    },
    "show debug-state": {
        "topic": "monitor",
        "summary": "Shows internal state of your CLI session, for troubleshooting router-cli itself.",
        "details": ("Prints the current mode, the mode stack, whether there are uncommitted changes "
                    "(`dirty`), whether the CLI runs in a sandbox, the Python version and the process "
                    "ID. Mainly useful when reporting a bug."),
        "example": ["show debug-state"],
        "expect": ['"mode": "priv"'],
        "output": ('{\n "mode": "priv",\n "stack": [\n  "exec",\n  "priv"\n ],\n "dirty": false,\n'
                   ' "sandbox": false,\n "python": "3.11.9",\n "pid": 4242\n}'),
        "see": [_CHANGES],
    },
}

DOCS.update(_MORE)
