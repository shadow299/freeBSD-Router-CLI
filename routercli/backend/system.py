"""Safe subprocess execution and atomic file I/O.

* Commands are always executed with an argv list (never a shell string).
* Environment is reset to a minimal, known PATH.
* In sandbox mode (ROUTERCLI_SANDBOX) mutating commands are only logged, and
  validation commands run only if the tool exists on the host.
"""

import os
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import ExitStack
from dataclasses import dataclass

from routercli.backend import paths

SAFE_ENV = {"PATH": "/sbin:/bin:/usr/sbin:/usr/bin:/usr/local/sbin:/usr/local/bin", "LC_ALL": "C"}

# FRR daemons and vtysh write internal log lines such as
# "2026/11/28 15:01:17 [H0DHT-S9KF2][EC 100663299] setsockopt_so_recvbuf: ..." to the terminal.
_FRR_LOG_LINE = re.compile(r"^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)? \[[A-Z0-9]{5}-[A-Z0-9]{5}\]")


def strip_frr_logs(text: str) -> str:
    return "".join(line for line in text.splitlines(keepends=True) if not _FRR_LOG_LINE.match(line))


class CommandError(RuntimeError):
    def __init__(self, argv, rc, output):
        super().__init__(f"command failed (rc={rc}): {' '.join(argv)}\n{output.strip()}")
        self.argv, self.rc, self.output = argv, rc, output


@dataclass
class Result:
    rc: int
    output: str
    skipped: bool = False


class Runner:
    def __init__(self, sandbox: bool = bool(paths.SANDBOX)):
        self.sandbox = sandbox
        self.log = []                 # human-readable record of what was executed

    def _log_sandbox(self, argv):
        os.makedirs(os.path.dirname(paths.COMMAND_LOG), exist_ok=True)
        with open(paths.COMMAND_LOG, "a") as fh:
            fh.write(f"{time.strftime('%H:%M:%S')} {' '.join(argv)}\n")

    def run(self, argv, *, mutating=True, check=True, timeout=120, input_=None, include_stderr=True) -> Result:
        self.log.append(" ".join(argv))
        if self.sandbox and mutating:
            self._log_sandbox(argv)
            return Result(0, "", skipped=True)
        if self.sandbox and shutil.which(argv[0], path=SAFE_ENV["PATH"]) is None:
            return Result(0, f"(sandbox: {argv[0]} not available, skipped)", skipped=True)
        with ExitStack() as stack:
            # FRR daemons can inherit service output descriptors after the service exits.
            file_capture = argv[:2] == ["service", "frr"]
            if file_capture:
                stdout = stack.enter_context(tempfile.TemporaryFile(mode="w+t", encoding="utf-8"))
                stderr = stack.enter_context(tempfile.TemporaryFile(mode="w+t", encoding="utf-8"))
                capture = {"stdout": stdout, "stderr": stderr}
            else:
                capture = {"capture_output": True}
            try:
                cp = subprocess.run(argv, input=input_, text=True, timeout=timeout, env=SAFE_ENV,
                                    stdin=None if input_ else subprocess.DEVNULL, **capture)
            except FileNotFoundError:
                if check:
                    raise CommandError(argv, 127, f"{argv[0]}: not found")
                return Result(127, f"{argv[0]}: not found")
            except subprocess.TimeoutExpired as exc:
                if file_capture:
                    stdout.seek(0)
                    stderr.seek(0)
                    outputs = (stdout.read() or exc.stdout, stderr.read() or exc.stderr)
                else:
                    outputs = (exc.stdout, exc.stderr)
                parts = []
                for output in outputs:
                    if output:
                        parts.append(output.decode(errors="replace") if isinstance(output, bytes) else output)
                detail = strip_frr_logs("\n".join(parts)).strip()
                raise CommandError(argv, -1, f"timed out after {timeout}s" + (f"\n{detail}" if detail else ""))
            if file_capture:
                stdout.seek(0)
                stderr.seek(0)
                out, err = stdout.read(), stderr.read()
            else:
                out, err = cp.stdout or "", cp.stderr or ""
        if include_stderr or cp.returncode != 0:
            out += err
        out = strip_frr_logs(out)
        if check and cp.returncode != 0:
            raise CommandError(argv, cp.returncode, out)
        return Result(cp.returncode, out)


def read_file(path: str) -> str:
    try:
        with open(path) as fh:
            return fh.read()
    except FileNotFoundError:
        return ""


def write_atomic(path: str, content: str, mode: int = 0o644) -> None:
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    try:
        mode = os.stat(path).st_mode & 0o7777
    except FileNotFoundError:
        pass
    fd, tmp = tempfile.mkstemp(prefix=".rcli-", dir=d)
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    dfd = os.open(d, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)


def write_temp(content: str, suffix: str) -> str:
    fd, tmp = tempfile.mkstemp(prefix="rcli-validate-", suffix=suffix)
    with os.fdopen(fd, "w") as fh:
        fh.write(content)
    return tmp
