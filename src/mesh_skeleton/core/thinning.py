"""Topological thinning of a voxel solid to curves one voxel wide."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from itertools import product

import numpy as np
from numba import njit

from .parallel import n_cores, share

DEPTH_STEP = 0.5

# A voxel is solid, and it must be tested again whenever one of its neighbours was removed.
_SOLID, _UNTESTED = 1, 2
# Handing fewer voxels than this to a thread takes longer than testing them.
_SMALLEST_SHARE = 2000

# The cube of 27 voxels around a voxel is stored as the bits of one integer, in the order of _CUBE.
_CUBE = np.array(list(product((-1, 0, 1), repeat=3)))
_BIT_STEPS = (9, 3, 1)  # from a voxel of the cube to the next one along each axis

LayerObserver = Callable[[np.ndarray], None]


def _bits(selected: np.ndarray) -> int:
    return sum(1 << int(i) for i in np.flatnonzero(selected))


_DISTANCE = np.abs(_CUBE).sum(axis=1)
_FACES = _bits(_DISTANCE == 1)
_FACES_AND_EDGES = _bits((_DISTANCE == 1) | (_DISTANCE == 2))
_HAS_NEXT = tuple(_bits(_CUBE[:, axis] < 1) for axis in range(3))
_HAS_PREVIOUS = tuple(_bits(_CUBE[:, axis] > -1) for axis in range(3))


def thin(solid: np.ndarray, depth: np.ndarray, observer: LayerObserver | None = None) -> np.ndarray:
    """Remove voxels from the outside inwards until only curves remain.

    A voxel is removed only if that changes neither the number of pieces nor the number of holes,
    and if it is not the tip of a curve. The outermost layer of the grid must be empty.

    ``depth`` is the distance of every voxel from the outside, in voxels. ``observer`` is called with
    the remaining voxels after every layer. Returns the indices ``(N, 3)`` of the voxels that are left.
    """
    state = np.where(solid, np.uint8(_SOLID | _UNTESTED), np.uint8(0)).ravel()
    steps = _CUBE @ np.array([solid.shape[1] * solid.shape[2], solid.shape[2], 1])
    layers = np.ceil(np.ravel(depth) / DEPTH_STEP).astype(np.int32)
    voxels, starts = _sort(state, layers, solid.shape, int(layers.max(initial=0)) + 1)

    # Voxels of the same parity class never touch, so they can be removed at the same time.
    exposed = [voxels[:0]] * 8
    with ThreadPoolExecutor(n_cores()) as pool:
        for layer in np.flatnonzero(np.diff(starts[::8])):
            for parity in range(8):
                new = voxels[slice(*starts[8 * layer + parity :][:2])]
                exposed[parity] = np.concatenate([exposed[parity], new])
            removed = True
            while removed:
                removed = False
                for parity, group in enumerate(exposed):
                    if sum(share(pool, _remove, len(group), _SMALLEST_SHARE, state, steps, group)):
                        exposed[parity] = group[state[group] != 0]
                        removed = True
            if observer:
                observer(state.reshape(solid.shape) != 0)
    left = np.sort(np.concatenate(exposed))
    return np.stack(np.unravel_index(left, solid.shape), axis=1)


@njit(nogil=True, cache=True)
def _sort(state, layers, shape, n_layers):
    """Sort the solid voxels by layer and parity class.

    Returns their positions in memory and where each of the ``8 * n_layers`` groups starts.
    """
    starts = np.zeros(8 * n_layers + 1, dtype=np.int64)
    for counting in (True, False):
        if not counting:
            starts = np.cumsum(starts)
            voxels, free = np.empty(starts[-1], dtype=np.int64), starts.copy()
        voxel = 0
        for x in range(shape[0]):
            for y in range(shape[1]):
                for z in range(shape[2]):
                    if state[voxel]:
                        group = 8 * layers[voxel] + (x % 2 + 2 * (y % 2) + 4 * (z % 2))
                        if counting:
                            starts[group + 1] += 1
                        else:
                            voxels[free[group]] = voxel
                            free[group] += 1
                    voxel += 1
    return voxels, starts


@njit(nogil=True, cache=True)
def _remove(state, steps, group, start, stop):
    """Remove the voxels of a group that can go, and return their number."""
    n_removed = 0
    for voxel in group[start:stop]:
        if not state[voxel] & _UNTESTED:
            continue
        neighbours = 0
        for i in range(27):
            if i != 13 and state[voxel + steps[i]]:
                neighbours |= 1 << i
        if not _is_removable(neighbours):
            state[voxel] = _SOLID
            continue
        state[voxel] = 0
        n_removed += 1
        for step in steps:
            if state[voxel + step]:
                state[voxel + step] = _SOLID | _UNTESTED
    return n_removed


@njit(nogil=True, cache=True)
def _is_removable(solid):
    """Whether a voxel with these solid neighbours can go without changing the topology."""
    if solid & (solid - 1) == 0:  # fewer than two neighbours, so the voxel is the tip of a curve
        return False
    empty = ~solid & _FACES_AND_EDGES
    open_faces = empty & _FACES
    if open_faces == 0:
        return False
    # All solid neighbours must touch each other, and all open faces must be joined outside.
    reached, grown = 0, solid & -solid
    while grown != reached:
        reached = grown
        for axis in range(3):
            grown |= _beside(grown, axis)
        grown &= solid
    if reached != solid:
        return False
    reached, grown = 0, open_faces & -open_faces
    while grown != reached:
        reached = grown
        for axis in range(3):
            grown |= _beside(reached, axis)
        grown &= empty
    return reached & _FACES == open_faces


@njit(nogil=True, cache=True)
def _beside(cube, axis):
    """The voxels of the cube before and after the given ones along an axis."""
    step = _BIT_STEPS[axis]
    return (cube & _HAS_NEXT[axis]) << step | (cube & _HAS_PREVIOUS[axis]) >> step
