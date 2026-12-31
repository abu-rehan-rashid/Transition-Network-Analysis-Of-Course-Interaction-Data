"""Isolated temporary per-run storage lifecycle manager (SDD Section 6 & 7, D8)."""

from __future__ import annotations

import os
import re
import shutil
import threading
import uuid
from pathlib import Path

from config import TEMP_RUNS_ROOT

_RUN_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")


class RunStore:
    """Manages isolated temporary directories and SQLite DBs without cross-run leakage."""

    def __init__(self, root_dir: Path | str = TEMP_RUNS_ROOT) -> None:
        self.root_dir = Path(root_dir).resolve()
        self._lock = threading.Lock()
        self.root_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def validate_run_id(run_id: str) -> str:
        """Strictly allowlist UUID4 hex identifiers to prevent path traversal."""
        if not isinstance(run_id, str) or not _RUN_ID_PATTERN.fullmatch(run_id):
            raise ValueError("Invalid run identifier.")
        return run_id

    def _safe_run_dir(self, run_id: str) -> Path:
        valid_id = self.validate_run_id(run_id)
        candidate = (self.root_dir / valid_id).resolve()
        if candidate.parent != self.root_dir:
            raise ValueError("Run directory escapes temporary storage root.")
        return candidate

    def create_run(self) -> tuple[str, Path, Path]:
        """Allocate a new isolated run directory and return (run_id, run_dir, db_path)."""
        with self._lock:
            self.root_dir.mkdir(parents=True, exist_ok=True)
            run_id = uuid.uuid4().hex
            run_dir = self._safe_run_dir(run_id)
            run_dir.mkdir(mode=0o700, parents=False, exist_ok=False)
            return run_id, run_dir, run_dir / "analysis.sqlite"

    def get_run_dir(self, run_id: str) -> Path | None:
        run_dir = self._safe_run_dir(run_id)
        return run_dir if run_dir.is_dir() else None

    def get_db_path(self, run_id: str) -> Path | None:
        run_dir = self.get_run_dir(run_id)
        if run_dir is None:
            return None
        db_path = run_dir / "analysis.sqlite"
        return db_path if db_path.is_file() else None

    def delete_run(self, run_id: str) -> bool:
        """Delete exactly one run's temporary directory without affecting sibling runs."""
        with self._lock:
            run_dir = self._safe_run_dir(run_id)
            if not run_dir.exists():
                return False
            shutil.rmtree(run_dir, ignore_errors=False)
            return True

    def list_runs(self) -> list[str]:
        if not self.root_dir.exists():
            return []
        return sorted(
            p.name
            for p in self.root_dir.iterdir()
            if p.is_dir() and _RUN_ID_PATTERN.fullmatch(p.name)
        )

    def cleanup_all_runs(self, *, ignore_errors: bool = True) -> int:
        """Remove all temporary run directories (used at startup for abandoned runs & shutdown)."""
        removed = 0
        with self._lock:
            if not self.root_dir.exists():
                return 0
            for entry in list(self.root_dir.iterdir()):
                if entry.is_dir() and _RUN_ID_PATTERN.fullmatch(entry.name):
                    try:
                        shutil.rmtree(entry, ignore_errors=ignore_errors)
                        removed += 1
                    except OSError:
                        if not ignore_errors:
                            raise
                elif os.path.islink(entry):
                    try:
                        entry.unlink()
                    except OSError:
                        if not ignore_errors:
                            raise
        return removed
