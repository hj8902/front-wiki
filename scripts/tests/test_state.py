import json
import tempfile
import unittest
from pathlib import Path

from fwlib.state import State


class StateTest(unittest.TestCase):
    def test_state_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "state.json"
            state = State()
            state.cursors["/p/s.jsonl"] = 12
            state.seen_uuids.update({"u2", "u1"})
            state.memory_mtimes["/m.md"] = 1.5
            state.deploy_hashes["/d/AGENTS.md"] = "abc"
            state.save(path)
            loaded = State.load(path)
            stored = json.loads(path.read_text(encoding="utf-8"))
            leftovers = [p.name for p in path.parent.iterdir() if p.name != "state.json"]
        self.assertEqual(loaded.cursors, {"/p/s.jsonl": 12})
        self.assertEqual(loaded.seen_uuids, {"u1", "u2"})
        self.assertEqual(loaded.memory_mtimes, {"/m.md": 1.5})
        self.assertEqual(loaded.deploy_hashes, {"/d/AGENTS.md": "abc"})
        self.assertEqual(stored["seen_uuids"], ["u1", "u2"])   # set -> sorted list
        self.assertEqual(leftovers, [])                        # temp file replaced

    def test_missing_file_gives_empty_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = State.load(Path(tmp) / "none.json")
        self.assertEqual((state.cursors, state.seen_uuids, state.memory_mtimes, state.deploy_hashes),
                         ({}, set(), {}, {}))
