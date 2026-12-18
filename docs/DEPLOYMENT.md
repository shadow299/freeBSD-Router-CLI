# Deploying a complete router, step by step

This guide takes you from an empty box to a finished, secured home or small-office router:
internet over PPPoE or DHCP, a trusted LAN, a guest Wi-Fi network and an IoT network that are
kept apart, automatic addresses (DHCP), name resolution (DNS), a firewall, port forwarding,
backups and, if you have one, a second ISP with automatic failover.

You do not need to know Cisco or FreeBSD. Do the steps in order. Every step says **why** you do
it, **what to type**, **how to check** that it worked and **what to do if it did not**.

> Every command block in this guide is tested automatically (`tests/test_examples.py`): the
> blocks are typed, in order, into a test router, so they are known to be accepted as written.

Other documents:

* [BUILDING_FREEBSD.md](BUILDING_FREEBSD.md): build the installer USB stick (Part 1-4 of that guide).
* [EXAMPLES.md](EXAMPLES.md): every feature explained with small examples.
* [COMMANDS.md](COMMANDS.md): every command in detail.

## Contents

1. [What you will build](#1-what-you-will-build)
2. [What you need](#2-what-you-need)
3. [Plan your network (fill in this worksheet)](#3-plan-your-network-fill-in-this-worksheet)
4. [Install the router software](#4-install-the-router-software)
5. [First login and finding your ports](#5-first-login-and-finding-your-ports)
6. [The four rules that keep you safe](#6-the-four-rules-that-keep-you-safe)
7. [Build the configuration](#7-build-the-configuration)
8. [Set up your switch and Wi-Fi access point](#8-set-up-your-switch-and-wi-fi-access-point)
9. [Final check list](#9-final-check-list)
10. [Save and back up](#10-save-and-back-up)
11. [Optional: a second ISP with automatic failover](#11-optional-a-second-isp-with-automatic-failover)
12. [Living with your router](#12-living-with-your-router)
13. [When something goes wrong](#13-when-something-goes-wrong)

---

## 1. What you will build

```text
                         Internet
                            |
                ISP modem / ONT (bridge mode)
                            |
                       re1  (WAN: PPPoE "dialer1" or DHCP)
                    +---------------+
                    |   the router  |   firewall + NAT + DHCP + DNS
                    +---------------+
                       re0  (LAN trunk)
                            |
                    managed switch (VLANs)
          +-----------------+------------------+
          |                 |                  |
   Trusted LAN         VLAN 20 Guests      VLAN 30 IoT
   (untagged)          Wi-Fi guests        TV, cameras, smart plugs
   192.168.1.0/24      192.168.20.0/24     192.168.30.0/24
   PCs, NAS, printer   internet only       internet only, cannot reach your PCs
```

| Network | Who uses it | Can reach |
|---|---|---|
| Trusted LAN | your PCs, phones, NAS, printer | everything, including the router's management |
| Guests (VLAN 20) | visitors' devices on the guest Wi-Fi | the internet only |
| IoT (VLAN 30) | TV, cameras, smart home devices | the internet only; your PCs can still open their web pages |

If you have no managed switch yet, do everything except the VLAN parts: the trusted LAN works
on its own, and you can add the VLANs later.

---

## 2. What you need

| Item | Notes |
|---|---|
| The router box | A small PC with **at least two network ports** (for example the Realtek RTL8168H + RTL8125B boxes), 4 GB RAM, 16 GB disk |
| A USB stick | 4 GB or more, for the installer |
| A screen and keyboard for the router | Only for the installation and for emergencies (the "console") |
| A PC | Windows, macOS or Linux, to log in over the network with SSH |
| Your ISP details | Internet type (PPPoE user name and password, or "DHCP"), and a VLAN ID if the ISP uses one |
| A managed switch | Only for VLANs (guest and IoT networks). It must support "802.1Q VLANs" |
| A Wi-Fi access point | One that can put an SSID on a VLAN (most business/prosumer APs can) |
| Two network cables | WAN (router ↔ ISP modem) and LAN (router ↔ switch) |

Put the ISP modem in **bridge mode** if you use PPPoE on the router (ask your ISP how). Then the
router does the internet login itself.

---

## 3. Plan your network (fill in this worksheet)

Write this down **before** you start. The guide uses the values in the "Example" column; use
your own values wherever they differ.

| Setting | Example | Yours |
|---|---|---|
| Router name | `home-router` | |
| LAN port | `re0` | |
| WAN port | `re1` | |
| Internet type | PPPoE | PPPoE / DHCP |
| PPPoE user name | `jane@isp.example` | |
| PPPoE password | `MyIspPassword` | |
| ISP VLAN ID (only if your ISP gave one) | none | |
| Trusted LAN | `192.168.1.0/24`, router `192.168.1.1` | |
| Guest VLAN | ID `20`, `192.168.20.0/24`, router `192.168.20.1` | |
| IoT VLAN | ID `30`, `192.168.30.0/24`, router `192.168.30.1` | |
| NAS (fixed address, port forward) | `192.168.1.20`, MAC `00:11:22:33:44:55` | |
| Admin PC (fixed address) | `192.168.1.10` | |
| Public DNS servers | `1.1.1.1`, `9.9.9.9` | |

**Three passwords** exist on the router. Choose them now and keep them in a password manager:

| Password | Used for |
|---|---|
| `root` | the FreeBSD system account (emergencies, updates) |
| `router` | logging in to the router CLI |
| enable secret | the `enable` command inside the CLI (admin mode) |

**Rules for addresses.** Each network gets its own range (`192.168.X.0/24` = the 254 addresses
`192.168.X.1` to `192.168.X.254`). The router takes `.1` in every network. Do not use the same
range twice, and do not use the range of your ISP modem's own network (often `192.168.0.0/24` or
`192.168.1.0/24`: if your modem uses `192.168.1.x`, give your LAN `192.168.2.x` instead).

---

## 4. Install the router software

Choose **one** way:

**A. The installer USB stick (recommended).** Follow [BUILDING_FREEBSD.md](BUILDING_FREEBSD.md)
Parts 1 to 4: build the image (or get it from someone who built it), write it to the stick,
boot the router from the stick and install. At the end the installer asks for the `router`
password, the enable secret, and offers a **quick setup**. Answer **no** to the quick setup if
you want to follow this guide from scratch (or answer yes and use this guide to extend it).

**B. On a FreeBSD 14 or 15 system you installed yourself.** Log in as `root` and type:

```sh
pkg install -y git
git clone <the address of this project> /root/freebsd-router-cli
cd /root/freebsd-router-cli
sh setup/install.sh          # installs python, dnsmasq, doas, FRR and the router CLI
sh setup/setup_accounts.sh   # creates the 'router' account, asks for the passwords
sh setup/harden_sshd.sh      # SSH: 'router' always lands in the CLI
reboot
```

If your box has a Realtek **RTL8125** (2.5 Gbit) port on FreeBSD 15.0/15.1, `install.sh`
installs its driver; **reboot once** afterwards, see the README's "Realtek NICs" section.

> **Note on port names.** With the installer image on the Realtek box the 2.5 Gbit port is
> called `rge0` and the 1 Gbit port `re0`. This guide calls them `re1` (WAN) and `re0` (LAN):
> wherever you see `re1`, type the name your WAN port really has.

---

## 5. First login and finding your ports

**Log in on the router's own screen** (the console). Use the console for the first setup:
if you make a mistake with the network, you cannot lock yourself out of it.

```text
login: router
Password:                          <- the 'router' password (nothing is shown while typing)
router> enable
Password:                          <- the enable secret
router#
```

* `router>` is **user mode**: you can only look.
* `router#` is **admin mode** ("privileged EXEC"): you can change things.
* Logging in as `root` instead gives the FreeBSD shell. You do not need it for this guide.

**Find your network ports.** Plug in only the **LAN cable** (router ↔ switch or PC), then:

```cli
show ip interface brief
show interfaces
```

The port that shows `up` is your LAN port; the other one is the WAN port. Write the names
into the worksheet.

**Learn the three helpers now**, you will use them all the time:

| Key / word | What it does |
|---|---|
| `?` | shows what you can type next, with an explanation (try `show ?`) |
| Tab | completes a word: `conf` + Tab → `configure` |
| short words | `sh ip int br` = `show ip interface brief`, `conf t` = `configure terminal` |

---

## 6. The four rules that keep you safe

1. **Changes are a draft until you `commit`.** In configuration mode you only edit a draft.
   `show configuration changes` shows what you changed, `commit` applies it, `abort` throws
   it away. If something in the draft is wrong, `commit` refuses and tells you why.
2. **`commit` checks everything and undoes itself if it fails.** The router tests the new
   configuration before using it; if applying it fails, it puts the old one back.
3. **Over the network, use `commit confirmed 5`.** The change is undone automatically after 5
   minutes unless you type `commit` again. If a change cuts you off, wait 5 minutes and you are
   back.
4. **`write memory` saves a "known good" copy** (the startup configuration). Do it at the end of
   every successful session. `rollback` can bring back any of the last 30 commits.

```text
configure terminal          <- start editing (prompt becomes router(config)#)
 ... changes ...
show configuration changes  <- what will change?
commit                      <- apply (or: commit confirmed 5, then commit)
end                         <- back to router#
write memory                <- save as the known good configuration
```

---

## 7. Build the configuration

Type each block at the `router#` prompt. Lines starting with `!` are comments; you can skip
them. The indentation is only for readability. After each block, do the **Check** part.

### 7.1 Name, passwords, time and DNS

**Why:** the name appears in the prompt and logs; the clock must be right for logs and secure
connections; DNS servers are where the router looks up names like `example.com`.

```cli
configure terminal
hostname home-router
! the password for 'enable' (stored as a hash, never readable)
enable secret Change-This-Enable-1
banner motd Private network. Authorized access only.
ip domain-name home.lan
! DNS servers the router asks (Cloudflare and Quad9)
ip name-server 1.1.1.1 9.9.9.9
! the router answers DNS for your devices and forwards to the servers above
ip dns server
! keep the clock correct
ntp server pool.ntp.org
commit
end
```

**Check:**

```cli
show running-config | begin hostname
show hosts
```

The prompt now says `home-router#`.

### 7.2 The trusted LAN

**Why:** this gives the router its address on your home network. Your devices will use it as
their "default gateway" (the door to the internet).

```cli
configure terminal
interface re0
 description Trusted LAN
 ip address 192.168.1.1 255.255.255.0
 ! 'inside' = this network is translated (NAT) when it goes to the internet
 ip nat inside
 no shutdown
 exit
commit
end
```

**Check:** `show ip interface brief` shows `re0` with `192.168.1.1` and `up`. A PC on the LAN
with a manual address `192.168.1.100`, mask `255.255.255.0` can now `ping 192.168.1.1`.

### 7.3 Automatic addresses (DHCP) for the trusted LAN

**Why:** DHCP gives every device an address, the gateway and the DNS server automatically.
The first addresses stay free for devices with a fixed address (router, NAS, admin PC).

```cli
configure terminal
! keep .1 - .49 for fixed addresses
ip dhcp excluded-address 192.168.1.1 192.168.1.49
ip dhcp pool LAN
 network 192.168.1.0 255.255.255.0
 default-router 192.168.1.1
 dns-server 192.168.1.1
 domain-name home.lan
 ! the NAS always gets the same address (find its MAC address on its label or web page)
 static-bind 00:11:22:33:44:55 192.168.1.20 nas
 exit
commit
end
```

**Check:** set your PC back to "obtain an address automatically". It gets an address from
`192.168.1.50` up. On the router:

```cli
show ip dhcp pool
show ip dhcp binding
```

From now on you can log in from your PC instead of the console:
`ssh router@192.168.1.1` (Windows: PowerShell or PuTTY).

### 7.4 The internet connection

Choose the block that matches your ISP. If you are unsure: if your ISP gave you a user name and
password for the internet, it is **PPPoE**; if the ISP's box gives your router an address by
itself, it is **DHCP**.

**PPPoE (user name and password from the ISP):**

```cli
configure terminal
! the WAN port only carries the PPPoE connection
interface re1
 description WAN to ISP (PPPoE)
 pppoe enable group global
 pppoe-client dial-pool-number 1
 no shutdown
 exit
! the internet connection itself is the interface "dialer1"
interface dialer1
 description Internet (PPPoE)
 ip address negotiated
 ip nat outside
 encapsulation ppp
 dialer pool 1
 ppp chap hostname jane@isp.example
 ppp chap password MyIspPassword
 exit
! all internet traffic goes through dialer1
ip route 0.0.0.0 0.0.0.0 dialer1
! NAT: your private addresses share the one public address of dialer1
access-list 1 permit 192.168.0.0 0.0.255.255
ip nat inside source list 1 interface dialer1 overload
commit
end
```

If your ISP uses a **VLAN** for PPPoE (for example VLAN 35), use `interface re1.35` instead of
`interface re1` in the first part (see [EXAMPLES.md 8.3](EXAMPLES.md#83-isp-needs-a-vlan-eg-vlan-35-vlan-7)).
To type the password without showing it, type `ppp chap password` with nothing after it.

**DHCP (the ISP's box gives the address):**

<!-- alternative -->

```cli
configure terminal
interface re1
 description WAN to ISP (DHCP)
 ip address dhcp
 ip nat outside
 no shutdown
 exit
access-list 1 permit 192.168.0.0 0.0.255.255
ip nat inside source list 1 interface re1 overload
commit
end
```

With DHCP no `ip route` is needed: the ISP's box sends the default route. **Everywhere below
where the guide says `dialer1`, type `re1` instead.**

**Check:** plug the WAN cable into the ISP modem and wait 30 seconds.

```cli
show pppoe session
show ip interface brief
show ip route
```

Then test the internet from the router itself: `ping 1.1.1.1` (reaches the internet?) and
`ping example.com` (does DNS work?).

| You see | Meaning |
|---|---|
| `dialer1 ... UP` with an address in `show pppoe session` | PPPoE works |
| `Gateway of last resort is ...` in `show ip route` | the router knows the way to the internet |
| `ping 1.1.1.1` works, `ping example.com` does not | DNS problem: check `ip name-server` (7.1) |
| PPPoE stays `DOWN` | wrong password/user, cable, modem not in bridge mode: see [EXAMPLES.md 8.6](EXAMPLES.md#86-when-the-connection-does-not-come-up) and `show pppoe log` |

Now a PC on the LAN has internet. **Your inside network is already protected:** the router
blocks every connection that the internet tries to open towards you (on `ip nat outside`
interfaces), and only lets in the answers to connections your devices opened.

### 7.5 Guest and IoT networks (VLANs)

**Why:** VLANs split one cable and one switch into separate networks. Guests and smart devices
get the internet, but not your PCs and NAS.

```cli
configure terminal
interface re0.20
 description Guests
 ip address 192.168.20.1 255.255.255.0
 ip nat inside
 exit
interface re0.30
 description IoT
 ip address 192.168.30.1 255.255.255.0
 ip nat inside
 exit
ip dhcp pool GUESTS
 network 192.168.20.0 255.255.255.0
 default-router 192.168.20.1
 dns-server 192.168.20.1
 ! guests: short leases (4 hours)
 lease 0 4
 exit
ip dhcp pool IOT
 network 192.168.30.0 255.255.255.0
 default-router 192.168.30.1
 dns-server 192.168.30.1
 exit
commit
end
```

`re0.20` means "VLAN 20 on port `re0`". The number after the dot is the VLAN ID; the router
tags these packets so the switch knows which network they belong to. The NAT access list from
7.4 (`192.168.0.0 0.0.255.255`) already includes the new networks.

**Check:**

```cli
show vlans
show ip interface brief
show ip dhcp pool
```

At this point the VLANs work but are **not yet separated** from your LAN. The next step does that.

### 7.6 Firewall: keep guests and IoT away from your LAN

**Why:** without rules, every network can talk to every other network. An access list (ACL)
is a list of `permit`/`deny` lines checked from top to bottom; the first line that matches
decides, and anything not permitted at the end is denied.

The rules are applied to the traffic **coming in** from each VLAN (`ip access-group ... in`).

```cli
configure terminal
ip access-list extended GUEST-IN
 remark guests: DHCP and DNS from the router, then internet only
 permit udp any any eq 67
 permit udp any host 192.168.20.1 eq domain
 permit tcp any host 192.168.20.1 eq domain
 deny ip any 192.168.0.0 0.0.255.255
 deny ip any 10.0.0.0 0.255.255.255
 deny ip any 172.16.0.0 0.15.255.255
 permit ip any any
 exit
ip access-list extended IOT-IN
 remark IoT: DHCP and DNS, answers to the trusted LAN, then internet only
 permit udp any any eq 67
 permit udp any host 192.168.30.1 eq domain
 permit tcp any host 192.168.30.1 eq domain
 permit tcp any 192.168.1.0 0.0.0.255 established
 deny ip any 192.168.0.0 0.0.255.255
 deny ip any 10.0.0.0 0.255.255.255
 deny ip any 172.16.0.0 0.15.255.255
 permit ip any any
 exit
interface re0.20
 ip access-group GUEST-IN in
 exit
interface re0.30
 ip access-group IOT-IN in
 exit
commit confirmed 5 comment guest and IoT isolation
commit
end
```

What the lines mean:

| Line | Meaning |
|---|---|
| `permit udp any any eq 67` | allow DHCP (getting an address) |
| `permit udp/tcp any host 192.168.20.1 eq domain` | allow DNS questions to the router |
| `permit tcp any 192.168.1.0 0.0.0.255 established` | IoT devices may *answer* your PCs (so you can open a camera's web page), but cannot start connections to them |
| `deny ip any 192.168.0.0 0.0.255.255` (and `10.x`, `172.16.x`) | nothing else to any private network: not your LAN, not the router's management |
| `permit ip any any` | everything else (the internet) is allowed |

**Check:** `show access-lists`. From a phone on the guest Wi-Fi (after section 8), websites
work but `192.168.1.1` and your NAS do not answer.

### 7.7 Protect the router's management

**Why:** only your admin PC should be able to log in to the router. Guests and IoT are already
blocked by 7.6; this limits the trusted LAN too. Give the admin PC the fixed address
`192.168.1.10` (on the PC, or with a `static-bind` like the NAS in 7.3).

```cli
configure terminal
ip access-list extended LAN-IN
 remark only the admin PC may log in to the router (SSH)
 permit tcp host 192.168.1.10 any eq ssh
 deny tcp any host 192.168.1.1 eq ssh
 permit ip any any
 exit
interface re0
 ip access-group LAN-IN in
 exit
commit confirmed 5 comment router management only from the admin PC
commit
end
```

> Do this step from the admin PC itself (or the console). If you are cut off, wait 5 minutes:
> `commit confirmed` puts the old rules back.

The router is never reachable for SSH from the internet: inbound connections on the WAN are
blocked (7.4), and you should keep it that way.

### 7.8 Port forwarding (open a service to the internet)

**Why:** to reach a device in your network from the internet, for example the NAS's web page
on HTTPS. Only forward what you really need; every forward is a door into your network.

```cli
configure terminal
! internet port 443 on the public address -> NAS 192.168.1.20 port 443
ip nat inside source static tcp 192.168.1.20 443 interface dialer1 443
commit
end
```

**Check:** `show running-config | include static`. Test from **outside** (for example a phone
on mobile data) with your public address, shown in `show pppoe session`. A test from inside
your own network usually does not work (that is normal).

Some ISPs (CGNAT, addresses starting with `100.64.`-`100.127.`) do not give you a real public
address; then port forwarding cannot work. Ask your ISP for a public IPv4 address.

---

## 8. Set up your switch and Wi-Fi access point

The router side is done. The switch and access point have to put each device into the right
network. Names differ between brands; look for "VLAN", "802.1Q", "tagged/untagged" or
"trunk/access" in their manual.

**Switch:**

| Switch port | Setting | VLANs |
|---|---|---|
| port to the router (`re0`) | trunk | untagged: VLAN 1 (trusted LAN); tagged: 20, 30 |
| port to the Wi-Fi access point | trunk | untagged: VLAN 1; tagged: 20, 30 |
| ports for PCs, NAS, printer | access | VLAN 1 (untagged) |
| ports for cameras / TV (wired IoT) | access | VLAN 30 (untagged) |

**Wi-Fi access point:**

| SSID | VLAN |
|---|---|
| `Home` (your devices) | none / untagged (trusted LAN) |
| `Home-Guest` | 20 |
| `Home-IoT` (2.4 GHz is fine) | 30 |

Give the access point and the switch fixed addresses in the trusted LAN (for example
`192.168.1.2` and `192.168.1.3`, gateway `192.168.1.1`), outside the DHCP range.

**Check:** a phone on `Home-Guest` gets a `192.168.20.x` address, on `Home-IoT` a
`192.168.30.x` address (`show ip dhcp binding` on the router lists them).

---

## 9. Final check list

Go through this table once everything is connected:

| Test | How | Expected result |
|---|---|---|
| Internet works | `ping example.com` on the router; open a website on a PC | replies; the website loads |
| PCs get addresses | `show ip dhcp binding` | your devices with `192.168.1.50+` |
| NAS has its fixed address | `show ip dhcp binding` | `192.168.1.20` with the NAS's MAC |
| Guests are isolated | phone on guest Wi-Fi: open `http://192.168.1.20` | does not load; websites work |
| IoT is isolated | IoT device cannot reach PCs; PC can open the camera's page | as described |
| Router management | SSH from another LAN PC than the admin PC | refused |
| Firewall from the internet | from a phone on mobile data, try your public address on port 22 | no answer |
| Port forward | from a phone on mobile data: `https://<public address>` | the NAS page |
| Time is correct | `show clock`, `show ntp associations` | correct time; a server marked `*` |
| Nothing unsaved | `show configuration changes` in config mode | `No differences.` |

```cli
show running-config
show ip interface brief
show ip route
show access-lists
show clock
```

---

## 10. Save and back up

**Save** the finished configuration as the known good one:

```cli
write memory
show startup-config | include hostname
show archive
```

`show archive` lists every commit with its comment; `rollback NUMBER` returns to any of them.

**Back up** to your PC (do this after every bigger change). In PowerShell / a terminal on your
PC, log in as root once to copy the saved configuration:

```sh
scp root@192.168.1.1:/var/db/router-cli/startup-config.json home-router-2026-12-01.json
```

Also keep a readable copy: log in with `ssh router@192.168.1.1`, `enable`, `terminal length 0`,
`show running-config`, and copy the text into a file. You can paste that text back into
`configure terminal` (then `commit`) to rebuild the configuration on a new router. Passwords are
included in protected form (`enable secret 9 ...`, `ppp chap password 7 ...`), so keep the file
private.

**Restore** from the `.json` backup (for example after reinstalling): see
[BUILDING_FREEBSD.md Part 7](BUILDING_FREEBSD.md#part-7---updates).

---

## 11. Optional: a second ISP with automatic failover

With a second PPPoE connection on a third port (`re2`), the router can switch to it
automatically when the first ISP goes down, and switch back when it returns. You can even send
the guests over the second ISP and keep the first one for your own devices. Details and timing:
[EXAMPLES.md 8.7](EXAMPLES.md#87-several-isps-automatic-failover-and-per-vlan-preference).

<!-- alternative -->

```cli
configure terminal
interface re2
 description WAN to ISP2 (PPPoE)
 pppoe enable group global
 pppoe-client dial-pool-number 2
 no shutdown
 exit
interface dialer2
 description Internet ISP2
 ip address negotiated
 ip nat outside
 encapsulation ppp
 dialer pool 2
 ppp chap hostname jane@isp2.example
 ppp chap password Isp2Password
 exit
! NAT on the second ISP too
ip nat inside source list 1 interface dialer2 overload
! the router's own traffic: ISP1 first, ISP2 only while ISP1 is down (distance 250)
ip route 0.0.0.0 0.0.0.0 dialer2 250
! guests prefer ISP2 and fall back to ISP1; everybody else uses the routes above
ip access-list extended GUEST-NET
 permit ip 192.168.20.0 0.0.0.255 any
 exit
route-map GUESTS-ISP2 permit 10
 match ip address GUEST-NET
 set interface dialer2 dialer1
 exit
interface re0.20
 ip policy route-map GUESTS-ISP2
 exit
commit confirmed 5 comment second ISP with failover
commit
end
```

**Check:** `show pppoe session` (both `UP`), `show ip policy`. Unplug ISP1's cable: within about
a minute `show logging | include FAILOVER` shows the switch, and websites still load. Plug it
back in and traffic returns to ISP1.

---

## 12. Living with your router

**Daily use:** nothing. The router starts by itself after a power cut with the configuration
you committed.

**Useful commands to look around** (no harm possible, they only show things):

| Question | Command |
|---|---|
| Is the internet up? | `show pppoe session`, `show ip route`, `ping example.com` |
| Which devices are connected? | `show ip dhcp binding`, `show arp` |
| What does the firewall do? | `show access-lists`, `show pf rules`, `show logging` |
| Who uses the internet right now? | `show ip nat translations` |
| What did I change, and when? | `show archive`, `show archive diff NUMBER` |
| Is everything saved? | `show configuration changes` in config mode |

**Changing something later:** always the same pattern: `configure terminal`, change,
`show configuration changes`, `commit confirmed 5`, test, `commit`, `end`, `write memory`.

**Undo a change:** `show archive` to find the commit before the change, then
`rollback NUMBER`.

**Updates:** FreeBSD and the router software are updated by installing a new image and
restoring your configuration ([BUILDING_FREEBSD.md Part 7](BUILDING_FREEBSD.md#part-7---updates)).
Do this every few months for security fixes. Back up first (section 10).

**Passwords:** change the enable secret with `enable secret NEWPASSWORD` + `commit`. The login
passwords are changed as root: `passwd router`, `passwd root`.

---

## 13. When something goes wrong

| Problem | What to do |
|---|---|
| A change cut off my SSH connection | If you used `commit confirmed`: wait the minutes you gave, it undoes itself. Otherwise use the console: log in, `enable`, `rollback` (returns to the previous commit). |
| `% Commit failed: ...` | Nothing was changed. Read the message: it names the setting that is wrong (for example an address used twice). Fix it in the draft and `commit` again, or `abort`. |
| `% Invalid input detected at '^' marker.` | A typing mistake at the `^` position. Use `?` to see what is allowed there. |
| No internet, PPPoE `DOWN` | `show pppoe log`. Wrong login → check user name/password with your ISP. Nothing from the ISP → cable, modem bridge mode, ISP VLAN ID. See [EXAMPLES.md 8.6](EXAMPLES.md#86-when-the-connection-does-not-come-up). |
| Internet works on the router but not on PCs | `show running-config | include nat`: the LAN needs `ip nat inside`, the internet interface `ip nat outside`, and the NAT access list must include the PC's network. |
| Devices get no address | `show ip dhcp pool`: the pool network must match the interface address; the excluded range must not cover the whole pool. Check the switch/AP VLAN settings (section 8). |
| A device in one network cannot reach another | Probably the firewall (7.6) doing its job. `show access-lists`; to allow something, add a `permit` line **above** the `deny` lines (named ACLs: give it a smaller sequence number, e.g. `5 permit tcp ...`). |
| Forgot the enable secret | Log in as **root** on the console and run `FORCE_INIT=1 sh /usr/local/share/router-cli/setup/setup_accounts.sh` (this also resets the configuration: restore your backup afterwards). |
| Forgot the root password | See the last line of the table in [BUILDING_FREEBSD.md "When something goes wrong"](BUILDING_FREEBSD.md#when-something-goes-wrong). |
| Everything is broken | Console: `enable`, `copy startup-config running-config` returns to the last `write memory`. |

Still stuck? Collect the output of `show running-config`, `show ip interface brief`,
`show ip route`, `show pppoe session`, `show pppoe log` and `show logging` (remove your
passwords) before asking for help.
