"""docs/COMMANDS.md source: every command is documented and every example works.

    python3 -m unittest tests.test_command_docs -v
"""
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECKER = os.path.join(ROOT, "tools", "check_command_docs.py")


def _run(*args):
    return subprocess.run([sys.executable, CHECKER, *args], capture_output=True, text=True, timeout=1800)


class TestCommandDocs(unittest.TestCase):
    def test_every_command_documented(self):
        res = _run("--no-run")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_examples_run(self):
        res = _run()
        self.assertEqual(res.returncode, 0, res.stdout[-20000:] + res.stderr[-5000:])

    def test_reference_is_up_to_date(self):
        env = dict(os.environ, ROUTERCLI_SANDBOX=os.path.join(ROOT, ".docgen-sandbox"), PYTHONIOENCODING="utf-8")
        out = subprocess.run([sys.executable, "-c",
                              "import sys; sys.path.insert(0, sys.argv[1]);"
                              "from tools.gen_command_reference import render; sys.stdout.write(render())", ROOT],
                             capture_output=True, text=True, env=env, encoding="utf-8")
        self.assertEqual(out.returncode, 0, out.stderr)
        with open(os.path.join(ROOT, "docs", "COMMANDS.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), out.stdout,
                             "docs/COMMANDS.md is out of date: run python3 tools/gen_command_reference.py")


if __name__ == "__main__":
    unittest.main()
