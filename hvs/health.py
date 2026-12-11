"""Worker liveness: a heartbeat file the container healthcheck reads.

The worker touches the file on every poll loop (about twice a second).
`python -m hvs.health` exits 0 when the file is fresh and 1 otherwise.
"""

from __future__ import annotations

import os
import sys
import time

DEFAULT_FILE = "/tmp/stream_worker.alive"
DEFAULT_MAX_AGE_SEC = 30.0


def health_file() -> str:
    return os.getenv("HEALTH_FILE", DEFAULT_FILE)


def touch() -> None:
    """Record that the worker loop is alive. Never raises."""
    try:
        with open(health_file(), "a"):
            pass
        os.utime(health_file(), None)
    except OSError:
        pass


def is_healthy(max_age_sec: float | None = None) -> bool:
    limit = (
        max_age_sec
        if max_age_sec is not None
        else float(os.getenv("HEALTH_MAX_AGE_SEC", DEFAULT_MAX_AGE_SEC))
    )
    try:
        age = time.time() - os.path.getmtime(health_file())
    except OSError:
        return False
    return age <= limit


def main() -> None:
    sys.exit(0 if is_healthy() else 1)


if __name__ == "__main__":
    main()
