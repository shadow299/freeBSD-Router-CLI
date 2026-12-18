"""Detailed documentation for every router-cli command (source of docs/COMMANDS.md).

One module per command module in routercli/cli/commands/ holds a DOCS dict:

    DOCS = {
        "<exact syntax string>": {          # as registered, with "no " prefix for no-only commands
            "topic": "nat",                 # key of TOPICS below (section in COMMANDS.md)
            "title": "ip nat inside source list",   # optional, heading; default: leading keywords
            "summary": "One plain-English sentence: what it does.",
            "details": "Paragraphs (Markdown) for a beginner: why and when you use it.",
            "params": [("acl", "the access list that selects ..."), ...],   # name as in the syntax
            "example": ["configure terminal", "...", "end"],  # typed lines, starting at router#
            "setup": [...],                 # optional lines run before the example (not shown)
            "start": "priv",                # optional: "exec" to start the example at router>
            "verify": "run",                # optional: "parse" = only check that each line parses
            "expect": ["text"],             # optional: strings that must appear in the output;
                                            #   a "%" line is only allowed if it contains one
            "output": "sample output",      # optional, shown as-is (illustrative)
            "undo": "How to remove or reverse it.",                 # optional
            "notes": ["Watch out for ..."],                         # optional
            "see": ["<syntax key of a related command>", ...],      # optional
        },
    }

tests/test_command_docs.py checks that every command has an entry and that every example runs
in the sandbox without a '%' error (tools/check_command_docs.py).
"""

import importlib
import re

MODULES = ["exec_cmds", "global_cmds", "interface_cmds", "dhcp_cmds", "acl_nat_cmds", "routing_cmds",
           "policy_cmds"]

TOPICS = [
    ("session", "Logging in, modes and getting help"),
    ("workflow", "Configuration workflow: change, commit, save, roll back"),
    ("system", "System settings"),
    ("interfaces", "Interfaces and IP addresses"),
    ("vlan", "VLANs"),
    ("pppoe", "PPPoE internet connections (dialer interfaces)"),
    ("dhcp", "DHCP server"),
    ("dns", "DNS and name resolution"),
    ("nat", "NAT and port forwarding"),
    ("acl", "Access lists (firewall)"),
    ("static", "Static routing"),
    ("policy", "Policy routing and multi-ISP failover"),
    ("ospf", "OSPF"),
    ("rip", "RIP"),
    ("bgp", "BGP"),
    ("ipv6", "IPv6"),
    ("monitor", "Monitoring and troubleshooting"),
    ("maintenance", "Maintenance: clear, reload"),
]

FIELDS = {"topic", "title", "summary", "details", "params", "example", "setup", "start", "verify",
          "expect", "output", "undo", "notes", "see"}
REQUIRED = {"topic", "summary", "details", "example"}


def load_docs() -> dict:
    """All entries: syntax key -> entry (with 'module' added)."""
    docs = {}
    for name in MODULES:
        mod = importlib.import_module(f"tools.cmdref.{name}")
        for key, entry in mod.DOCS.items():
            if key in docs:
                raise ValueError(f"command {key!r} is documented twice")
            docs[key] = dict(entry, module=name)
    return docs


def command_key(cd) -> str:
    return ("" if cd.positive else "no ") + cd.syntax


def registered_commands() -> dict:
    """syntax key -> (CommandDef, [modes]) in registration order."""
    from routercli.cli.commands import registry
    out = {}
    for mode, entries in registry.by_mode.items():
        for cd, _variant in entries:
            key = command_key(cd)
            if key not in out:
                out[key] = (cd, [])
            if mode not in out[key][1]:
                out[key][1].append(mode)
    return out


def default_title(key: str) -> str:
    words = []
    for tok in key.split():
        if tok[0] in "<[({|":
            break
        words.append(tok)
    return " ".join(words)


def title(key: str, entry: dict) -> str:
    return entry.get("title") or default_title(key)


def syntax_names(key: str) -> set:
    names = set(re.findall(r"[<{](\w+):", key))
    names |= {t for t in re.split(r"[\s\[\](){}|]+", key) if t and not t.startswith(("<", "{"))
              and ":" not in t}
    return names


def problems(docs: dict, commands: dict) -> list:
    """Schema and coverage problems (empty list = OK)."""
    out = []
    for key in commands:
        if key not in docs:
            out.append(f"undocumented command: {key!r}")
    topics = {k for k, _ in TOPICS}
    titles = {}
    for key, e in docs.items():
        where = f"{e['module']}: {key!r}"
        if key not in commands:
            out.append(f"{where}: no such command (stale entry or typo in the syntax key)")
            continue
        extra = set(e) - FIELDS - {"module"}
        if extra:
            out.append(f"{where}: unknown fields {sorted(extra)}")
        missing = REQUIRED - set(e)
        if missing:
            out.append(f"{where}: missing fields {sorted(missing)}")
            continue
        if e["topic"] not in topics:
            out.append(f"{where}: unknown topic {e['topic']!r}")
        for f in ("summary", "details"):
            if not isinstance(e[f], str) or not e[f].strip():
                out.append(f"{where}: {f} must be non-empty text")
        if not e["summary"].rstrip().endswith("."):
            out.append(f"{where}: summary must be a full sentence ending with '.'")
        if not isinstance(e["example"], list) or not e["example"] or \
                not all(isinstance(x, str) for x in e["example"]):
            out.append(f"{where}: example must be a non-empty list of lines")
        names = syntax_names(key)
        for p in e.get("params", []):
            if not (isinstance(p, (list, tuple)) and len(p) == 2):
                out.append(f"{where}: params entries are (name, explanation) pairs")
            elif p[0] not in names:
                out.append(f"{where}: parameter {p[0]!r} is not in the syntax")
        for s in e.get("see", []):
            if s not in commands:
                out.append(f"{where}: 'see' refers to unknown command {s!r}")
        if e.get("start", "priv") not in ("priv", "exec"):
            out.append(f"{where}: start must be 'priv' or 'exec'")
        if e.get("verify", "run") not in ("run", "parse"):
            out.append(f"{where}: verify must be 'run' or 'parse'")
        t = title(key, e)
        if not t:
            out.append(f"{where}: needs a 'title'")
        elif t in titles:
            out.append(f"{where}: title {t!r} is also used by {titles[t]!r} - set a unique 'title'")
        titles[t] = key
    return out
