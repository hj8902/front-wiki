"""plugins.py against a stand-in `claude` command that keeps its state in a file."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "plugins.py"
PLUGIN, SOURCE = "acme-review@acme-plugins", "https://github.example.com/acme/plugins.git"
CLAUDE = """#!%s
import json, os, sys
path = os.environ["FAKE_STATE"]
state = json.load(open(path))
args = sys.argv[2:]
state["calls"].append(" ".join(args))
code = 0
if args == ["list", "--json"]:
    print(json.dumps(state["plugins"]))
elif args == ["marketplace", "list", "--json"]:
    print(json.dumps(state["markets"]))
elif state.get("fail") == args[0]:
    print("cloning\\nno access", file=sys.stderr)
    code = 1
json.dump(state, open(path, "w"))
sys.exit(code)
""" % sys.executable


class PluginsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name).resolve()
        self.app = self.dir / "front" / "apps" / "shop"
        (self.app / ".claude").mkdir(parents=True)
        (self.dir / "front" / ".git").mkdir()
        self._config({PLUGIN: SOURCE})
        (self.dir / "bin").mkdir()
        fake = self.dir / "bin" / "claude"
        fake.write_text(CLAUDE)
        fake.chmod(0o755)

    def _config(self, plugins):
        (self.app / ".claude" / "fw-project.json").write_text(json.dumps({"key": "acme-shop", "plugins": plugins}))

    def _run(self, path=None, **state):
        file = self.dir / "state.json"
        file.write_text(json.dumps(dict({"plugins": [], "markets": [], "calls": []}, **state)))
        done = subprocess.run([sys.executable, "-I", str(SCRIPT), str(self.dir / "front")], stdout=subprocess.PIPE,
                              env=dict(os.environ, FAKE_STATE=str(file), PATH=path or str(self.dir / "bin")))
        self.assertEqual(done.returncode, 0)
        calls = [c for c in json.loads(file.read_text())["calls"] if "list" not in c]
        return done.stdout.decode().split(), calls

    def test_a_missing_plugin_is_installed_with_its_marketplace(self):
        out, calls = self._run()
        self.assertEqual(out, ["installed", PLUGIN])
        self.assertEqual(calls, ["marketplace add " + SOURCE, "install %s --scope user" % PLUGIN])

    def test_a_known_marketplace_is_refreshed_first(self):
        _, calls = self._run(markets=[{"name": "acme-plugins"}])
        self.assertEqual(calls, ["marketplace update acme-plugins", "install %s --scope user" % PLUGIN])

    def test_an_installed_plugin_is_left_as_it_is(self):
        for enabled, word in ((True, "ready"), (False, "off")):
            out, calls = self._run(plugins=[{"id": PLUGIN, "scope": "user", "enabled": enabled}])
            self.assertEqual((out, calls), ([word, PLUGIN], []))

    def test_what_cannot_be_installed_is_said_and_stops_nothing(self):
        out, _ = self._run(fail="marketplace")
        self.assertEqual(out, ["skipped", PLUGIN, "marketplace:", "no", "access"])
        out, _ = self._run(path=str(self.dir))
        self.assertEqual(out[:2], ["skipped", PLUGIN])

    def test_a_project_without_plugins_asks_nothing(self):
        self._config({})
        self.assertEqual(self._run(), ([], []))


if __name__ == "__main__":
    unittest.main()
