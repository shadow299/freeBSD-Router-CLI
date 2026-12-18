# Developer guide

This guide is for developers who want to change router-cli or add features to it. It explains
how the pieces fit together, walks through adding a complete feature from the command line down
to the FreeBSD files, and lists the rules every change must follow (security, tests,
documentation).

Read [README.md](../README.md) first for what the product does, and skim
[EXAMPLES.md](EXAMPLES.md) to see it from the user's side.

## Contents

1. [Development setup](#1-development-setup)
2. [Architecture](#2-architecture)
3. [Source tour](#3-source-tour)
4. [The configuration model](#4-the-configuration-model)
5. [Sessions and modes](#5-sessions-and-modes)
6. [The command grammar](#6-the-command-grammar)
7. [The backend: rendering and committing](#7-the-backend-rendering-and-committing)
8. [The privileged helper](#8-the-privileged-helper)
9. [Worked example: adding `logging host`](#9-worked-example-adding-logging-host)
10. [Other recipes](#10-other-recipes)
11. [Security rules](#11-security-rules)
12. [Testing](#12-testing)
13. [Documentation duties](#13-documentation-duties)
14. [Trying a change on a real router](#14-trying-a-change-on-a-real-router)
15. [Checklist for every change](#15-checklist-for-every-change)

---

## 1. Development setup

You can develop on Linux, macOS or FreeBSD without root, using **sandbox mode**:
`ROUTERCLI_SANDBOX=/some/dir` redirects every system path below that directory and logs
mutating commands (`ifconfig`, `service`, `pfctl`, ...) instead of running them.

```sh
git clone <repo> && cd freebsd-router-cli
python3 -m venv .venv && .venv/bin/pip install prompt_toolkit      # optional: nicer interactive CLI
export ROUTERCLI_SANDBOX=/tmp/rcli ROUTERCLI_IFACES="re0 re1 re2"
mkdir -p $ROUTERCLI_SANDBOX/etc && touch $ROUTERCLI_SANDBOX/etc/rc.conf
python3 -c 'import sys,json;sys.path.insert(0,".");from routercli.auth import hash_secret;print(json.dumps({"config":{"hostname":"r1","enable_secret":hash_secret("cisco123")}}))' \
  | python3 -I bin/router-apply init
python3 -I bin/router-cli                 # interactive; 'enable' secret: cisco123
python3 -I bin/router-cli --privileged -c "show running-config"    # scripted, starts at r1#
```

* Generated files land in `$ROUTERCLI_SANDBOX/etc/...`, the config store in
  `$ROUTERCLI_SANDBOX/var/db/router-cli/`, and the commands that would have run in
  `$ROUTERCLI_SANDBOX/var/db/router-cli/sandbox-commands.log`.
* `ROUTERCLI_IFACES` is the list of "existing" ports in the sandbox (no warnings for them).
* `--privileged` (sandbox only) skips `enable`; `-c` may be repeated, one CLI line each.

**Windows** can run the unit tests that do not need the backend
(`python -m unittest tests.test_failover tests.test_routing_show` with stubbed `fcntl`/`pwd`,
see section 12) and the command-documentation checker
(`python tools\check_command_docs.py`, which runs the backend in-process). Everything else needs
a Unix host: use WSL, a Linux/FreeBSD VM, or a test router.

---

## 2. Architecture

```text
 user ──ssh──► sshd ──ForceCommand──► bin/router-cli            uid router (unprivileged)
                                       routercli/cli/*            parser, modes, candidate config,
                                       routercli/config/*         show commands, running-config text
                                            │ Store.call(op, payload)  = JSON on stdin
                                            ▼
                    doas -n /usr/local/libexec/router-apply       uid 0 (one doas rule)
                                       routercli/backend/helper.py   re-parse + re-validate everything
                                       routercli/backend/apply.py    render, validate, write, apply live,
                                                                     roll back on failure, archive
                                            ▼
             /etc/rc.conf (managed block), /etc/pf.conf, /usr/local/etc/dnsmasq.conf,
             /usr/local/etc/frr/frr.conf, /etc/ppp/ppp.conf, /etc/ntp.conf, ...
             /var/db/router-cli/{running,startup}-config.json, archive/, backup/
```

**Three copies of the configuration**, all instances of `RouterConfig`:

| Name | Where | Changed by |
|---|---|---|
| candidate | in memory of one CLI session (`Session.candidate`) | configuration commands |
| running | `/var/db/router-cli/running-config.json` + the system files | `commit` (via the helper) |
| startup | `/var/db/router-cli/startup-config.json` | `write memory` |

**What happens at `commit`** (`Session.commit` → `Store.commit` → `helper.cmd_commit` →
`apply.commit`):

1. The CLI validates the candidate (`RouterConfig.validate()`) and sends it as JSON.
2. The helper rebuilds it with `RouterConfig.from_dict()` (unknown keys are rejected) and
   validates it again. It trusts nothing from the CLI.
3. `apply.render_all()` renders every system file from the model.
4. `apply.validate_files()` checks the rendered files with the real tools (`sh -n`,
   `pfctl -nf`, `dnsmasq --test`, `vtysh -C`).
5. Changed files are backed up and written atomically (`system.write_atomic`).
6. `apply.live_steps(old, new, changed)` computes the minimal live commands
   (`ifconfig`, `route`, `pfctl -f`, `service X restart`, ...) and `run_steps` runs them.
7. If any step fails: the old files are restored and the inverse steps
   (`live_steps(new, old, all files)`) are run best-effort; the error goes back to the CLI.
8. On success: `running-config.json` is saved and the commit is archived (last 30).

`commit confirmed N` additionally stores the previous configuration in `pending-confirm.json`
and starts a timer process that commits it back unless the user confirms. At boot,
`rc.d/routercli` rolls back an unconfirmed commit.

---

## 3. Source tour

| Path | What it contains |
|---|---|
| `bin/router-cli`, `bin/router-apply` | launchers; they import from `/usr/local/lib/router-cli` first, then from the repository |
| `routercli/cli/app.py` | `Session` (modes, candidate, output, `commit`), the REPL loops, pager, `\|` filters, `main()` |
| `routercli/cli/parser.py` | grammar compiler, matcher (abbreviations, ambiguity), `?` help and Tab completion, help texts (`KW_HELP`, `SHOW_HELP`) |
| `routercli/cli/types.py` | parameter types (`<name:type>`): conversion, validation, completion |
| `routercli/cli/modes.py` | mode names and prompts |
| `routercli/cli/commands/*.py` | the commands, one module per area: `exec_cmds` (show, commit, write, clear, ...), `global_cmds`, `interface_cmds`, `dhcp_cmds`, `acl_nat_cmds`, `routing_cmds` (OSPF/RIP/BGP), `policy_cmds` (route-maps) |
| `routercli/cli/routing_show.py` | Cisco-style rendering of FRR/kernel routing state |
| `routercli/cli/system_show.py` | Cisco-style rendering of system state (`show interfaces`, `show arp`, `show ntp associations`, `show ipv6 route`) |
| `routercli/config/model.py` | the configuration model and all validation |
| `routercli/config/showrun.py` | `show running-config` renderer (must produce re-enterable commands) |
| `routercli/config/store.py` | the CLI's client for the helper (`Store.call`) and read access to the config files |
| `routercli/backend/helper.py` | `router-apply` entry point: commit, save, init, whitelisted operations |
| `routercli/backend/apply.py` | transactional commit engine: `render_all`, `validate_files`, `live_steps`, `run_steps`, `commit` |
| `routercli/backend/render_*.py` | one renderer per system file (rc.conf block, pf.conf, dnsmasq, FRR, ppp, ntp/resolv) |
| `routercli/backend/failover.py` | PPPoE failover: floating routes, policy routing tables, ppp hooks |
| `routercli/backend/system.py` | `Runner` (safe subprocess execution, sandbox logging), `write_atomic`, `read_file` |
| `routercli/backend/paths.py` | every system path, sandbox redirection |
| `routercli/auth.py` | enable secret hashing (scrypt), Cisco type 7 |
| `setup/` | installer, account and sshd scripts, `doas.conf`, `rc.d/routercli` |
| `image/` | installer image builder |
| `tools/gen_command_reference.py`, `tools/cmdref/`, `tools/check_command_docs.py` | command reference generator, its data, and its checker |
| `tests/` | unit and end-to-end tests (section 12) |

---

## 4. The configuration model

`routercli/config/model.py` is the single source of truth. Every feature is a field in
`RouterConfig` (or in a nested dataclass such as `Interface`, `DhcpPool`, `Acl`, `RouteMap`).

Rules:

* **Dataclasses with defaults.** A new field must have a default that means "feature off", so
  existing `running-config.json` files keep loading.
* **`from_dict` lists every field explicitly** (`RouterConfig.from_dict`,
  `Interface.from_dict`, ...). If you forget it, the value is silently dropped at the
  privileged boundary. `to_dict()` is `asdict()`.
* **`RouterConfig.from_dict` rejects unknown top-level keys** (defence against a tampered CLI).
* **`validate()` normalises and checks everything** with the `check_*` helpers (`check_ip`,
  `check_v4`, `check_net`, `check_iface`, `check_name`, `check_text`, ...) and raises
  `ConfigError` via `_check(cond, message)`. It returns a list of warning strings for things that
  are allowed but probably wrong (shown as `% Warning:` at commit).
* **Cross-object rules** (references between ACLs, interfaces, pools, route-maps, ...) go into
  `RouterConfig.validate()`.
* Every string that reaches a system file must be constrained by a whitelist regex
  (`NAME_RE`, `TEXT_RE`, `HOSTNAME_RE`, ...). See [section 11](#11-security-rules).

Error messages are shown to beginners: say what is wrong and what to do
(`"dialer1 is incomplete, it needs 'dialer pool N' ..."`).

---

## 5. Sessions and modes

A command handler receives the `Session` object `s`. What you use most:

| Attribute / method | Meaning |
|---|---|
| `s.cfg` | the candidate `RouterConfig` (created from running on first access); change this in configuration commands |
| `s.running` | the committed configuration; read this in `show` commands |
| `s.candidate_or_running()` | the candidate if there is one, otherwise running (for completion/help) |
| `s.mode`, `s.context` | the current mode and its context (interface name, pool name, `(route-map, seq)` ...) |
| `s.push(mode, context)` | enter a sub-mode (e.g. `interface re0` pushes `M.IF` with `"re0"`) |
| `s.to_mode(mode)` | go back up to a mode |
| `s.print(*lines)` | output (buffered; filters and the pager apply) |
| `s.error("% message")` | abort the command with a `%` message (raises `CliError`) |
| `s.confirm(question, default)` / `s.ask(question)` | interactive questions (scripts get the default) |
| `s.run_local(argv)` | run an unprivileged, read-only command (`netstat`, `ifconfig`) and get its output |
| `s.store.call(op, *args, payload=...)` | call the privileged helper |
| `s.helper(name)` | run a whitelisted helper operation (`EXEC` in helper.py) and print its output |
| `s.store.frr(*queries)` | run whitelisted FRR queries (`FRR_QUERIES` in helper.py) |
| `s.interface_names()` | known interface names (system + configured), for completion |

Modes are defined in `routercli/cli/modes.py` (`EXEC`, `PRIV`, `CONFIG`, `IF`, `DHCP`,
`ACL_STD`, `ACL_EXT`, `RMAP`, `OSPF`, `RIP`, `BGP`) with their prompts. In a sub-mode, a command
that is not found there is tried in global configuration (IOS behaviour), which also leaves the
sub-mode.

---

## 6. The command grammar

Commands are registered with a decorator. The syntax string is compiled into all its flat
variants; the matcher handles abbreviations, `% Ambiguous command`, `?` help and Tab completion
for you.

```python
from routercli.cli import modes as M
from routercli.cli.commands import registry as R

@R.command("ip route <net:ipv4> <mask:mask> ( <nh:ipv4> | <ifname:iface> | Null0 ) [<dist:int(1-255)>]",
           [M.CONFIG], help="Establish static routes", no=True)
def ip_route(s, a, neg):
    ...
```

**Syntax mini-language**

| Element | Meaning | In `a` (the args dict) |
|---|---|---|
| `word` | keyword (case-insensitive, may be abbreviated) | `a["word"] = "word"` when an optional keyword was typed |
| `<name:type>` | typed parameter | `a["name"]` = the converted value |
| `{name:a\|b}` | choice of keywords | `a["name"] = "a"` |
| `[ ... ]` | optional group | keys of the group only present when given |
| `( a \| b c )` | alternatives | keys of the chosen alternative |

Test `"key" in a` (or `a.get(...)`) for optional parts.

**`R.command` arguments**

| Argument | Meaning |
|---|---|
| `modes` | list of modes where the command exists (`[M.CONFIG]`, `list(M.EXEC_MODES)`, `list(M.CONFIG_MODES)`, ...) |
| `help` | one-line help shown by `?` (for the first keyword unless `KW_HELP`/`SHOW_HELP` has it) |
| `no=True` | the command can also be negated: `no <same syntax>` calls the handler with `neg=True` |
| `no_only=True` | the syntax exists **only** with `no` (e.g. `no ip address` without arguments) |

The handler signature is always `handler(s, a, neg)`.

**Parameter types** (`routercli/cli/types.py`)

| Type | Accepts | Value in `a` |
|---|---|---|
| `word` | a name (`NAME_RE`) | str |
| `line` | the rest of the line (must be last) | str |
| `int(lo-hi)` | a number in range | int |
| `ipv4`, `ipv6`, `ip` | an address | normalised str |
| `mask` | a contiguous netmask | **prefix length (int)** |
| `wildcard` | an inverted mask | **prefix length (int)** |
| `ipv4pfx`, `ipv6pfx` | `addr/len` | normalised str |
| `host` | an address or DNS name | str |
| `iface` | an interface name (`Dialer1` → `dialer1`) | str |
| `ifaces` | several interface names (rest of the line) | str; split with `IfaceList().names(text, s)` |
| `mac` | `aa:bb:..`, `aabb.ccdd.eeff`, `aa-bb-..` | `aa:bb:cc:dd:ee:ff` |
| `port` | number or name (`www`, `ssh`, `domain`) | int |
| `acl`, `aclnum(std\|ext)`, `dhcppool`, `natpool`, `area`, `pppuser`, `pppoesvc` | special names | str |

A new type is a `ParamType` subclass with `convert()` (raise `ValueError` to reject),
`placeholder`, `help` and optionally `complete()`, registered in `TYPES`.

**Help texts.** Add new keywords to `KW_HELP` (configuration) or `SHOW_HELP` (`show ...`) in
`parser.py`, so `?` explains them.

**`show running-config` must round-trip.** Every configuration you can enter must be rendered by
`routercli/config/showrun.py` as commands that, typed again, produce the same configuration.
Users back up and restore by pasting this text.

---

## 7. The backend: rendering and committing

**Renderers** (`routercli/backend/render_*.py`) are pure functions `RouterConfig → str`. They
never read the system or run commands. Conventions:

* Start generated files with `# Generated by router-cli -- DO NOT EDIT`.
* rc.conf: only the managed block at the end is ours (`render_rcconf.render_block`); values go
  through `_q()`, which refuses unsafe characters.
* Files router-cli owns completely: pf.conf, dnsmasq.conf, frr.conf, ntp.conf, resolv.conf (when
  `ip name-server` is set), ppp.conf and the ppp hooks (once dialers exist).

**`apply.render_all(cfg)`** returns `{path: content}` for every file to manage. Add a file only
when its feature is configured **or the file was written by us before** (so that removing the
feature rewrites/empties it), e.g. `render_ppp.needed()`.

* `VALIDATORS[path]` (optional): a command that checks the rendered file before it is installed.
* `FILE_MODES[path]` (optional): permissions for files with secrets (`0o600`).

**`apply.live_steps(old, new, changed)`** returns the list of `Step`s that bring the running
system from `old` to `new`. `changed` is the set of file paths whose content changed. Rules:

* Only touch what changed (do not restart a service or flap a link for an unrelated change).
* Steps must work in both directions: the same function computes the rollback
  (`live_steps(new, old, all_files)`).
* `Step(desc, argv, tolerate=False, fallback=None, wait_exit=None)`: `tolerate=True` for steps
  whose failure is harmless (stopping something that may not run); `fallback` is tried when the
  step fails (e.g. `route add` → `route change`).
* Never build shell strings: `argv` is a list.

**`system.Runner.run(argv, mutating=True, check=True, timeout=...)`** runs commands with a fixed
environment. In sandbox mode mutating commands are only logged, and read-only commands run only
if the tool exists. Use `mutating=False` for queries.

---

## 8. The privileged helper

`routercli/backend/helper.py` is the only code that runs as root. The CLI reaches it through
`Store.call(op, *args, payload=dict)`, which runs `doas -n router-apply OP ARGS` with the payload
as JSON on stdin and returns the JSON reply `{"ok": bool, "message"/"error"/...}`.

| Operation | Purpose |
|---|---|
| `commit` | validate and apply a configuration (payload `config`, `comment`, `confirm_minutes`, `force`) |
| `save-startup`, `erase-startup` | `write memory`, `write erase` |
| `exec NAME` | run one operation from the `EXEC` whitelist (`pf-rules`, `clear-nat`, `reload`, ...) |
| `frr QUERY...` | run read-only `vtysh` queries from the `FRR_QUERIES` whitelist |
| `ppp-restart NAME`, `ppp-route ...` | PPPoE reconnect and failover hooks |
| `init`, `boot`, `confirm-timer` | installer, boot-time rollback, commit-confirmed timer |

**Never pass a command line from the CLI to the helper.** The CLI sends a *name*; the helper maps
it to a fixed argv. To add a privileged show or action, add an entry to `EXEC` (or
`FRR_QUERIES`) and call it by name (section 10).

---

## 9. Worked example: adding `logging host`

Goal: `logging host 192.168.1.20` sends the router's log messages to a syslog server, like on
IOS. This touches every layer. Do the steps in this order.

### 9.1 Model (`routercli/config/model.py`)

Add the field with an "off" default, load it in `from_dict`, validate it:

```python
@dataclass
class RouterConfig:
    ...
    ntp_servers: list = field(default_factory=list)
    log_hosts: list = field(default_factory=list)          # logging host A.B.C.D (remote syslog)
    ...

    @classmethod
    def from_dict(cls, d: dict) -> "RouterConfig":
        ...
                ntp_servers=list(d.get("ntp_servers", [])),
                log_hosts=list(d.get("log_hosts", [])),
        ...

    def validate(self) -> list:
        ...
        for s in self.ntp_servers:
            _check(bool(DOMAIN_RE.match(s)) or _is_ip(s), f"invalid NTP server {s!r}")
        self.log_hosts = [check_ip(h) for h in self.log_hosts]
        _check(len(self.log_hosts) <= 4, "at most 4 logging hosts")
```

### 9.2 Command (`routercli/cli/commands/global_cmds.py`)

```python
@R.command("logging host <addr:ip>", CF, help="Send log messages to a syslog server", no=True)
def logging_host(s, a, neg):
    hosts = s.cfg.log_hosts
    if neg:
        if a["addr"] not in hosts:
            s.error("% Logging host not configured")
        hosts.remove(a["addr"])
    elif a["addr"] not in hosts:
        hosts.append(a["addr"])
```

Add the new keywords to `KW_HELP` in `routercli/cli/parser.py`:
`"logging": "Modify message logging facilities"` and `"host"` already exists
(`"A single host address"`; that is fine here too).

### 9.3 `show running-config` (`routercli/config/showrun.py`)

Next to the NTP lines in `render()`:

```python
    for s in cfg.ntp_servers:
        L.append(f"ntp server {s}")
    for h in cfg.log_hosts:
        L.append(f"logging host {h}")
```

### 9.4 Path and renderer

`routercli/backend/paths.py`:

```python
SYSLOG_CONF = p("/etc/syslog.d/router-cli.conf")
```

`routercli/backend/render_misc.py` (FreeBSD `syslog.conf(5)`: `@host`, IPv6 as `@[addr]`):

```python
def render_syslog(cfg: RouterConfig) -> str:
    L = ["# Generated by router-cli -- DO NOT EDIT"]
    for h in cfg.log_hosts:
        L.append(f"*.notice\t@[{h}]" if ":" in h else f"*.notice\t@{h}")
    return "\n".join(L) + "\n"
```

### 9.5 Commit engine (`routercli/backend/apply.py`)

In `render_all()` manage the file while the feature is on, and keep rewriting it after the
feature was removed (so the old hosts disappear):

```python
    if cfg.log_hosts or read_file(paths.SYSLOG_CONF):
        files[paths.SYSLOG_CONF] = render_misc.render_syslog(cfg)
```

In `live_steps()` reload syslogd only when the file changed:

```python
    if paths.SYSLOG_CONF in changed:
        steps.append(Step("reload syslogd", ["service", "syslogd", "reload"]))
```

The same step also serves the rollback, because rollback passes all managed files as `changed`.

### 9.6 Tests

Add focused tests (new file `tests/test_logging.py` or an existing one):

```python
import unittest
from routercli.backend import apply, paths, render_misc
from routercli.config.model import ConfigError, RouterConfig


class TestLoggingHost(unittest.TestCase):
    def test_validate_and_render(self):
        c = RouterConfig(log_hosts=["192.168.1.20", "2001:db8::5"])
        c.validate()
        self.assertEqual(render_misc.render_syslog(c).splitlines()[1:],
                         ["*.notice\t@192.168.1.20", "*.notice\t@[2001:db8::5]"])
        with self.assertRaises(ConfigError):
            RouterConfig(log_hosts=["not-an-ip"]).validate()

    def test_reload_only_when_changed(self):
        steps = [s.argv for s in apply.live_steps(RouterConfig(), RouterConfig(), {paths.SYSLOG_CONF})]
        self.assertIn(["service", "syslogd", "reload"], steps)
        self.assertNotIn(["service", "syslogd", "reload"],
                         [s.argv for s in apply.live_steps(RouterConfig(), RouterConfig(), set())])

    def test_survives_json_round_trip(self):
        c = RouterConfig(log_hosts=["192.168.1.20"])
        self.assertEqual(RouterConfig.from_dict(c.to_dict()).log_hosts, ["192.168.1.20"])
```

Plus an end-to-end case in `tests/test_router_cli.py` style: type the command, `commit`, then
check `show running-config` and the rendered file in the sandbox.

### 9.7 Documentation

1. Add an entry for `"logging host <addr:ip>"` to `tools/cmdref/global_cmds.py`
   (section 13), run `python3 tools/check_command_docs.py --key "logging host"`.
2. Regenerate the reference: `python3 tools/gen_command_reference.py`.
3. Add a short example to `docs/EXAMPLES.md` (monitoring section) and a row to the
   "Translation to FreeBSD" table in `README.md`.

### 9.8 Try it

```sh
python3 -I bin/router-cli --privileged -c "configure terminal" -c "logging host 192.168.1.20" \
    -c "commit" -c "end" -c "show running-config | include logging"
cat $ROUTERCLI_SANDBOX/etc/syslog.d/router-cli.conf
grep syslogd $ROUTERCLI_SANDBOX/var/db/router-cli/sandbox-commands.log
```

---

## 10. Other recipes

### A `show` command that reads the configuration

Read `s.running` (committed) and print with `s.print`. Register in `list(M.EXEC_MODES)` if
non-admins may see it, `[M.PRIV]` otherwise. Example: `show vlans` in `exec_cmds.py`.

### A `show` command that reads system state

* Unprivileged, read-only tools (`netstat`, `ifconfig`, `arp`, `ntpq`): `s.run_local([...])`.
* Anything that needs root (pf, logs, FRR): add a fixed entry to `EXEC` (or `FRR_QUERIES`) in
  `helper.py` with `mutating=False`, then call `s.helper("name")` or `s.store.frr("name")`.
* Format the output like Cisco IOS where an IOS equivalent exists (see
  `routercli/cli/routing_show.py` and `system_show.py`); prefer JSON from tools (`--libxo json`, `vtysh ... json`)
  over parsing text.

### An operational action (`clear ...`)

Add an `EXEC` entry with `mutating=True` (the helper logs it to syslog), call it with
`s.helper("name")`, and ask `s.confirm(...)` first if it is disruptive.

### A new sub-mode

1. Add the mode constant and prompt to `modes.py` and include it in `SUB_MODES`.
2. The entering command `s.push(M.NEWMODE, context)`; commands of the mode use `s.context`.
3. Add the prompt to `tools/gen_command_reference.py` (`PROMPTS`, `MODES`).
4. Render the section in `showrun.py`. Example: `route-map` in `policy_cmds.py`.

### A new system file / service

Renderer + `paths.py` entry + `render_all` + optional `VALIDATORS`/`FILE_MODES` +
`live_steps` (start/restart/stop, symmetric) + rc.conf variables in `render_rcconf.render_vars`
if the service must start at boot.

---

## 11. Security rules

The CLI runs as an unprivileged user and anything it sends may be hostile. Every change must
keep these rules:

1. **Validate in the model, not (only) in the CLI.** The helper re-validates with
   `from_dict().validate()`; CLI checks are for friendly messages only.
2. **Whitelist every string** that reaches a file or a command with a regex. rc.conf is sourced
   by `/bin/sh`: values pass through `render_rcconf._q()`. ppp.conf values pass through
   `render_ppp.quote()`.
3. **argv lists only.** Never `shell=True`, never `os.system`, never string-built commands.
   Use `Runner.run` (fixed `PATH`, `LC_ALL=C`).
4. **No free-form operations.** The helper only runs commands it chose itself (`EXEC`,
   `FRR_QUERIES`, steps from `live_steps`).
5. **Secrets:** files with passwords get `FILE_MODES` `0o600`; never log secrets; the CLI shows
   them only as type 7 or hashes.
6. **Fail safe:** validate rendered files before installing them; keep `live_steps`
   reversible; never leave the box without a working configuration.
7. **Do not widen privileges:** the doas rule, `ForceCommand`, and the `-I` launchers stay as
   they are.

---

## 12. Testing

| Test file | What it covers | Runs on |
|---|---|---|
| `tests/test_router_cli.py` | end to end: CLI → helper → rendered files (sandbox) | Unix |
| `tests/test_examples.py` | every `cli` block in `docs/EXAMPLES.md` and `docs/DEPLOYMENT.md` | Unix |
| `tests/test_command_docs.py` | every command documented; every example in the reference runs; `COMMANDS.md` up to date | Unix (`--no-run` part anywhere) |
| `tests/test_pppoe.py`, `test_failover.py` | PPPoE model/render/live steps, failover runtime | unit parts anywhere, CLI parts Unix |
| `tests/test_routing_show.py`, `test_system_show.py`, `test_config_commands.py`, `test_frr_apply.py` | Cisco-style show output, routing/DHCP command handlers, FRR service handling | anywhere (stub `fcntl`/`pwd` on Windows) |
| `tests/test_image*.py`, `test_install_diagnostics.py` | installer image scripts | Unix |

```sh
python3 -m unittest discover -s tests -v                 # everything (Unix)
python3 -m unittest tests.test_failover -v               # one module
python3 tools/check_command_docs.py --key "ip route"     # documentation examples for some commands
```

Windows, for the unit tests that import the backend:

```powershell
python -c "import sys,types,unittest; sys.modules['fcntl']=types.ModuleType('fcntl'); sys.modules['pwd']=types.ModuleType('pwd'); unittest.main(module=None, argv=['x','tests.test_routing_show','tests.test_frr_apply'])"
```

What to test for a change:

* **Model:** valid and invalid values, cross-object rules, `from_dict(to_dict())` round trip.
* **Renderer:** the exact lines for a small config.
* **Live steps:** the right commands appear for the change, nothing unrelated restarts, and the
  reverse direction works.
* **CLI end to end:** the command is accepted, `commit` works, `show running-config` shows it,
  `no` removes it.

**Testing on FreeBSD.** The sandbox does not run `pfctl`, `ifconfig`, `service`. Before a
release, run the suite on a FreeBSD machine (the generated files are then also validated by
`pfctl -nf`, `dnsmasq --test`, ...) and try the feature on a test router (section 14).
Important: the launchers in `bin/` import `/usr/local/lib/router-cli` **first** if it exists.
On a machine with router-cli installed, the end-to-end tests would silently test the installed
copy. Run them from a copy where the launchers point at the repository, e.g.:

```sh
sed -i '' 's|("/usr/local/lib/router-cli", os.path.dirname(_here))|(os.path.dirname(_here),)|' \
    bin/router-cli bin/router-apply          # in a temporary copy only, never commit this
```

---

## 13. Documentation duties

Every user-visible change updates the documentation in the same change:

| Change | Update |
|---|---|
| new or changed command | entry in `tools/cmdref/<module>.py`, then `python3 tools/gen_command_reference.py` |
| new feature | a section or example in `docs/EXAMPLES.md` (blocks tagged `cli` are tested) |
| new FreeBSD artefact | the "Translation to FreeBSD" table in `README.md` |
| install/deploy change | `docs/DEPLOYMENT.md`, `docs/BUILDING_FREEBSD.md`, `README.md` |
| developer-facing change | this guide |

**Command reference entries** (`tools/cmdref/`, schema in `tools/cmdref/__init__.py`). The key
is the exact syntax string of the command (`"no "` + syntax for `no_only` commands):

```python
DOCS = {
    "logging host <addr:ip>": {
        "topic": "monitor",
        "summary": "Sends the router's log messages to a syslog server.",
        "details": "Plain-English explanation for a beginner: what, why, when ...",
        "params": [("addr", "IPv4 or IPv6 address of the syslog server.")],
        "example": ["configure terminal", "logging host 192.168.1.20", "commit", "end"],
        "undo": "`no logging host 192.168.1.20`.",
        "notes": ["The server must accept syslog on UDP port 514."],
        "see": ["show logging"],
    },
}
```

* Write for someone who has never used a router CLI. Explain why and when, not only what.
* Examples start at `router#`, use the example box (`re0` LAN, `re1` WAN, `re2` second WAN)
  and documentation addresses (`203.0.113.x`, `198.51.100.x`, `example.com`).
* Configuration examples end with `commit` and `end`; prerequisites go into `setup`.
* The checker fails on any `%` line in the output (including warnings), on unknown topics,
  parameters or `see` keys, and on duplicate titles.
* Never edit `docs/COMMANDS.md` by hand; `tests/test_command_docs.py` fails if it is stale.

---

## 14. Trying a change on a real router

1. Commit (or `write memory`) a known good configuration on the router and keep a console open.
2. Copy the package and install it (keeps the configuration):

   ```sh
   scp -r routercli setup bin root@ROUTER:/root/rcli-new/
   ssh root@ROUTER 'cd /root/rcli-new && NO_PKG=1 sh setup/install.sh'
   ```

   (`install.sh` copies `routercli/` to `/usr/local/lib/router-cli/` and installs the
   launchers.) Copying from Windows can turn line endings into CRLF, which breaks the shell
   scripts: convert with `sed -i '' "$(printf 's/\r$//')" setup/*.sh` on the router.
3. Test with `commit confirmed 5`, check the generated files (`/etc/pf.conf`, ...), the
   logs (`/var/log/messages`, `/var/log/ppp.log`) and the live state (`ifconfig`, `netstat -rn`,
   `pfctl -sr`).
4. Undo: `rollback` in the CLI; to go back to the previous software, reinstall the previous
   package the same way.

---

## 15. Checklist for every change

* [ ] Model: field with "off" default, in `from_dict`, validated, cross-references checked.
* [ ] CLI: command registered in the right modes, `no` form, friendly `%` errors, help texts.
* [ ] `show running-config` renders it and the output can be pasted back.
* [ ] Backend: rendered file(s), validators, minimal and reversible `live_steps`.
* [ ] Security rules (section 11) kept; no new privileged free-form input.
* [ ] Tests: model, renderer, live steps, end to end; whole suite green on Unix.
* [ ] Documentation: command reference entry + regenerated `COMMANDS.md`, examples, README.
* [ ] Tried on a FreeBSD test router (or clearly marked as untested in the change description).
