#!/usr/bin/env python3
"""Check the command documentation in tools/cmdref (used by tests/test_command_docs.py).

    python3 tools/check_command_docs.py              # coverage + run every example
    python3 tools/check_command_docs.py --no-run     # coverage/schema only (any OS)
    python3 tools/check_command_docs.py --module dhcp_cmds --key "ip dhcp pool"

Every example runs in a fresh sandbox router (ROUTERCLI_SANDBOX, interfaces re0 re1 re2,
enable secret Example123) and must not print a '%' error. Needs a Unix host (FreeBSD/Linux).
"""

import argparse
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENABLE_SECRET = "Example123"
IFACES = "re0 re1 re2"


def _init_sandbox(sb: str) -> None:
    os.makedirs(os.path.join(sb, "etc"))
    open(os.path.join(sb, "etc", "rc.conf"), "w").close()
    from routercli.auth import hash_secret
    from routercli.config.store import Store
    res = Store().call("init", payload={"config": {"hostname": "router",
                                                   "enable_secret": hash_secret(ENABLE_SECRET)}})
    if not res.get("ok"):
        raise RuntimeError(f"sandbox init failed: {res}")


def _reset(sb: str, template: str) -> None:
    shutil.rmtree(sb)
    shutil.copytree(template, sb)


def _in_process_backend() -> None:
    """Windows development mode: run router-apply in this process instead of a subprocess.

    The backend needs fcntl/pwd and directory fsync, which Windows lacks; they are stubbed.
    The final check must still run on FreeBSD (real subprocess backend, pfctl validation).
    """
    import types
    fcntl = types.ModuleType("fcntl")
    fcntl.LOCK_EX, fcntl.LOCK_UN, fcntl.flock = 2, 8, lambda fd, op: None
    pwd = types.ModuleType("pwd")
    pwd.getpwuid = lambda uid: types.SimpleNamespace(pw_name="router")
    sys.modules.setdefault("fcntl", fcntl)
    sys.modules.setdefault("pwd", pwd)
    if not hasattr(os, "getuid"):
        os.getuid = lambda: 0
    real_open = os.open
    scratch = os.path.join(tempfile.gettempdir(), "rcli-cmdref-fsync")

    def open_(path, flags, *a, **kw):
        if os.path.isdir(path):                    # write_atomic fsyncs the directory
            return real_open(scratch, os.O_RDWR | os.O_CREAT)
        return real_open(path, flags, *a, **kw)
    os.open = open_

    from routercli.backend import helper
    from routercli.config.store import Store

    def call(self, op, *args, payload=None, timeout=300):
        stdin, stdout = sys.stdin, sys.stdout
        sys.stdin, sys.stdout = io.StringIO(json.dumps(payload or {})), io.StringIO()
        try:
            helper.main([op, *args])
            text = sys.stdout.getvalue()
        finally:
            sys.stdin, sys.stdout = stdin, stdout
        return json.loads(text.strip().splitlines()[-1])
    Store.call = call


def run_example(key: str, entry: dict) -> list:
    """Run one entry's setup + example lines; return a list of problems."""
    import getpass
    from routercli.cli import modes as M
    from routercli.cli.app import Session
    from routercli.cli.parser import ParseError
    from routercli.config.store import Store
    from tools.cmdref import command_key

    s = Session(Store(), interactive=False)
    s.run_local = lambda argv, timeout=30: ""
    s.run_interactive = lambda argv: None
    s.ask = lambda question: "no"
    s.push(M.PRIV)
    if entry.get("start") == "exec":
        s.to_mode(M.EXEC)
    parse_only = entry.get("verify") == "parse"
    expect = entry.get("expect", [])
    buf = io.StringIO()
    getpass_orig = getpass.getpass
    getpass.getpass = lambda prompt="": ENABLE_SECRET
    try:
        with contextlib.redirect_stdout(buf):
            for line in entry.get("setup", []):
                s.execute(line)
            print("--- example ---")
            for line in entry["example"]:
                print(f"{s.prompt()}{line}")
                if parse_only and line.strip() and not line.strip().startswith("!"):
                    try:
                        cd, _a, neg, _m, _sh = s._resolve(line.split(), s.mode)
                        if command_key(cd) == key or (neg and "no " + cd.syntax == key):
                            continue
                    except ParseError:
                        pass
                s.execute(line)
    finally:
        getpass.getpass = getpass_orig
    text = buf.getvalue()
    issues = []
    setup_out, _, example_out = text.partition("--- example ---")
    for part, label in ((setup_out, "setup"), (example_out, "example")):
        for line in part.splitlines():
            if line.lstrip().startswith("%") and not any(x in line for x in expect):
                issues.append(f"{label} printed: {line.strip()}")
    for x in expect:
        if x not in example_out:
            issues.append(f"expected output {x!r} not found")
    if issues:
        issues.append("output:\n" + "\n".join("    " + l for l in text.splitlines()))
    return issues


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-run", action="store_true", help="only check coverage and schema")
    ap.add_argument("--module", help="only check entries of this tools/cmdref module")
    ap.add_argument("--key", help="only check entries whose syntax contains this text")
    ap.add_argument("--in-process", action="store_true",
                    help="run the backend in-process (default on Windows; development only)")
    args = ap.parse_args(argv)

    tmp = tempfile.mkdtemp(prefix="rcli-cmdref-")
    sb, template = os.path.join(tmp, "sb"), os.path.join(tmp, "template")
    os.environ["ROUTERCLI_SANDBOX"] = sb
    os.environ["ROUTERCLI_IFACES"] = IFACES
    sys.path.insert(0, ROOT)
    if args.in_process or os.name == "nt":
        _in_process_backend()
    from tools.cmdref import load_docs, problems, registered_commands

    try:
        docs = load_docs()
        commands = registered_commands()
        found = problems(docs, commands)
        if args.module or args.key:
            found = [p for p in found if (not args.module or p.startswith(args.module + ":"))
                     and (not args.key or args.key in p)]
        for p in found:
            print(f"SCHEMA: {p}")
        failed = len(found)
        if not args.no_run:
            _init_sandbox(sb)
            shutil.copytree(sb, template)
            checked = 0
            for key, entry in docs.items():
                if key not in commands or (args.module and entry["module"] != args.module) or \
                        (args.key and args.key not in key):
                    continue
                if "example" not in entry:
                    continue
                _reset(sb, template)
                issues = run_example(key, entry)
                checked += 1
                if issues:
                    failed += 1
                    print(f"EXAMPLE FAILED: {entry['module']}: {key!r}")
                    for i in issues:
                        print(f"  {i}")
            print(f"{checked} examples run")
        print("OK" if not failed else f"{failed} problem(s)")
        return 1 if failed else 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
