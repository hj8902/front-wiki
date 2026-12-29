"""Persistent extraction state: read cursors, seen utterance uuids, deploy bookkeeping."""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Set


@dataclass
class State:
    cursors: Dict[str, int] = field(default_factory=dict)        # jsonl path -> consumed lines
    seen_uuids: Set[str] = field(default_factory=set)
    memory_mtimes: Dict[str, float] = field(default_factory=dict)
    deploy_hashes: Dict[str, str] = field(default_factory=dict)  # deploy path -> sha256

    @classmethod
    def load(cls, path: Path) -> "State":
        path = Path(path)
        if not path.exists():
            return cls()
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            cursors={k: int(v) for k, v in data.get("cursors", {}).items()},
            seen_uuids=set(data.get("seen_uuids", [])),
            memory_mtimes={k: float(v) for k, v in data.get("memory_mtimes", {}).items()},
            deploy_hashes=dict(data.get("deploy_hashes", {})),
        )

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "cursors": dict(sorted(self.cursors.items())),
            "seen_uuids": sorted(self.seen_uuids),
            "memory_mtimes": dict(sorted(self.memory_mtimes.items())),
            "deploy_hashes": dict(sorted(self.deploy_hashes.items())),
        }
        fd, tmp = tempfile.mkstemp(prefix=".state-", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
                f.write("\n")
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
