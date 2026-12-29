"""Runs compiled loops on all processor cores."""

from __future__ import annotations

import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor


def n_cores() -> int:
    """The number of processor cores that this process may use."""
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0))
    return os.cpu_count() or 1


def share(pool: ThreadPoolExecutor, loop: Callable, n: int, smallest: int, *arguments) -> list:
    """Call ``loop(*arguments, start, stop)`` on parts of ``range(n)`` and return the results.

    The loop must release the global interpreter lock. Parts have at least ``smallest`` items, since
    handing a part to a thread takes longer than a short loop.
    """
    n_parts = min(4 * n_cores(), n // smallest)
    if n_parts < 2:
        return [loop(*arguments, 0, n)]
    bounds = [n * i // n_parts for i in range(n_parts + 1)]
    parts = [pool.submit(loop, *arguments, a, b) for a, b in zip(bounds, bounds[1:])]
    return [part.result() for part in parts]
