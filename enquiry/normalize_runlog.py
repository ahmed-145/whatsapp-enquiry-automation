"""Remove machine-specific metadata from a demo run log."""

import json
from pathlib import Path


def normalize_runlog(run_dir: str | Path) -> dict:
    log = json.loads((Path(run_dir) / "run-log.json").read_bytes())
    log.update(
        generated_at="<timestamp>", config="<path>", wall_clock_seconds="<elapsed>"
    )
    return log
