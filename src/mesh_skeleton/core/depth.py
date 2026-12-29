"""Exact distance of the voxels of a solid to the nearest empty voxel."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import numpy as np
from numba import njit

from .parallel import n_cores, share


def depth_of(inside: np.ndarray) -> np.ndarray:
    """Distance in voxels, zero outside. The outermost layer of the grid must be empty.

    Squared distances along the rows are extended to the other two axes, one line of voxels at a
    time (Meijster, Roerdink and Hesselink, 2000).
    """
    inside = np.ascontiguousarray(inside)
    squared = np.zeros(inside.shape, dtype=np.int32)
    depth = np.empty(inside.shape, dtype=np.float32)
    with ThreadPoolExecutor(n_cores()) as pool:
        share(pool, _measure_rows, len(inside), 1, inside, squared)
        share(pool, _extend, len(inside), 1, squared)
        across = squared.swapaxes(0, 1)
        share(pool, _extend, len(across), 1, across)
        share(pool, _take_root, len(inside), 1, squared, depth)
    return depth


@njit(nogil=True, cache=True)
def _measure_rows(inside, squared, start, stop):
    """Squared distance to the nearest empty voxel in the same row."""
    for x in range(start, stop):
        for y in range(inside.shape[1]):
            row, result = inside[x, y], squared[x, y]
            steps = 0
            for z in range(len(row)):
                steps = steps + 1 if row[z] else 0
                result[z] = steps
            steps = 0
            for z in range(len(row) - 1, -1, -1):
                steps = min(steps + 1, result[z])
                result[z] = steps * steps


@njit(nogil=True, cache=True)
def _extend(squared, start, stop):
    """Extend squared distances along the second axis."""
    n = squared.shape[1]
    line = np.empty(n, dtype=np.int64)
    nearest, since = np.empty(n, dtype=np.int64), np.empty(n, dtype=np.int64)
    for i in range(start, stop):
        for k in range(squared.shape[2]):
            for j in range(n):
                line[j] = squared[i, j, k]
            first = 0
            while first < n - 1:
                if line[first + 1] == 0:
                    first += 1
                    continue
                last = first + 1
                while line[last]:
                    last += 1
                _extend_run(line, first, last, nearest, since, squared[i, :, k])
                first = last


@njit(nogil=True, cache=True)
def _extend_run(line, first, last, nearest, since, result):
    """Extend the squared distances in a line between two empty voxels.

    From the voxel ``since[top]`` on, the shortest way leads through the voxel ``nearest[top]``.
    """
    top = 0
    nearest[0] = since[0] = first
    for j in range(first + 1, last + 1):
        while top >= 0:
            here, other = since[top], nearest[top]
            if (here - other) ** 2 + line[other] <= (here - j) ** 2 + line[j]:
                break
            top -= 1
        if top < 0:
            top = 0
            nearest[0], since[0] = j, first
            continue
        other = nearest[top]
        change = 1 + (j * j - other * other + line[j] - line[other]) // (2 * (j - other))
        if change <= last:
            top += 1
            nearest[top], since[top] = j, change
    for j in range(last, first, -1):
        other = nearest[top]
        result[j] = (j - other) ** 2 + line[other]
        if j == since[top]:
            top -= 1


@njit(nogil=True, cache=True)
def _take_root(squared, depth, start, stop):
    for x in range(start, stop):
        for y in range(squared.shape[1]):
            for z in range(squared.shape[2]):
                depth[x, y, z] = np.sqrt(np.float32(squared[x, y, z]))
