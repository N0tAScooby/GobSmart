"""How many copies of the voice, and how many language models each keeps loaded, for this machine.

No torch in here, so the tests can import it. Sizes are measured (torch 0.4 GB, each language
model about 0.5 GB, a little more while speaking), not guessed."""

import os
from pathlib import Path

GB = 1e9
BASE, MODEL = 0.45, 0.5   # GB: the library itself; one language loaded
MARGIN = 0.15             # GB more while speaking
OTHERS = 0.6              # GB the rest of the stack needs on the same machine
OWN = 0.15                # ... when this container has a memory limit of its own
LANGUAGES = 3             # German, English, Spanish


def read(path: str):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def memory_limit(root: str = "/sys/fs/cgroup"):
    """Bytes this container may use, or None when nothing limits it (cgroup v2, then v1)."""
    for name in ("memory.max", "memory/memory.limit_in_bytes"):
        value = read(f"{root}/{name}")
        if value and value != "max" and int(value) < 1 << 60:
            return int(value)
    return None


def cpu_limit(root: str = "/sys/fs/cgroup") -> float:
    cores = float(len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1)
    quota = (read(f"{root}/cpu.max") or "max").split()
    if quota[0] != "max":
        cores = min(cores, int(quota[0]) / int(quota[1]))
    return cores


def available_memory(meminfo: str = "/proc/meminfo") -> float:
    for line in (read(meminfo) or "").splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024 / GB
    return 2.0


def detect(cpus=None, limit=..., available=None) -> dict:
    """The automatic choice: {"workers", "models", "usable_gb", "cpus", "limit_gb"}."""
    cpus = cpu_limit() if cpus is None else cpus
    limit = memory_limit() if limit is ... else limit
    available = available_memory() if available is None else available
    room = min(available, limit / GB if limit else available)
    usable = max(room - (OWN if limit else OTHERS), 0)
    one = BASE + MARGIN + MODEL   # one copy with one language
    workers = int(max(1, min(cpus // 3, usable // (one + (LANGUAGES - 1) * MODEL), 4)))
    models = int(max(1, min(LANGUAGES, (usable / workers - BASE - MARGIN) // MODEL)))
    return {"workers": workers, "models": models, "usable_gb": round(usable, 2), "cpus": round(cpus, 1),
            "limit_gb": round(limit / GB, 2) if limit else None}


def choose(detected: dict, workers=0, models=0) -> dict:
    """The detected values, except where the owner asked for something (0 or empty: automatic)."""
    return {"workers": int(workers or 0) or detected["workers"], "models": int(models or 0) or detected["models"]}
