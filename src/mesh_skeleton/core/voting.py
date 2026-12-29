"""Combines the votes of the grid lines along three axes."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .crossings import LineCrossings

# A single line outweighs one neighbour, but not two.
LINE_WEIGHT = 1.5


def decide(votes: np.ndarray, crossings: Sequence[LineCrossings]) -> np.ndarray:
    """Which voxels are inside a mesh with holes, from the sum of the votes along the three axes.

    Where two lines agree, we follow them. The other voxels lie on lines through holes, so that votes
    are missing or wrong. They follow their neighbours, beginning beside the voxels that are decided.
    A neighbour does not count if the surface runs between the two.
    """
    shape = votes.shape
    side = np.where(np.abs(votes) >= 2, np.sign(votes), 0).astype(np.int8)
    for axis in range(3):
        np.moveaxis(side, axis, 0)[[0, -1]] = -1  # the grid encloses the mesh
    side = side.ravel()
    voxels = np.flatnonzero(side == 0)
    lines = LINE_WEIGHT * np.sign(votes.ravel()[voxels])
    neighbours, linked = [], []
    for along_axis, step in zip(crossings, (shape[1] * shape[2], shape[2], 1)):
        behind = np.ravel_multi_index(along_axis.voxels_behind, shape)
        neighbours += [voxels - step, voxels + step]
        linked += [~np.isin(voxels, behind), ~np.isin(voxels + step, behind)]
    neighbours, linked = np.stack(neighbours, axis=1), np.stack(linked, axis=1)

    while len(voxels):
        support = (side[neighbours] * linked).sum(axis=1)
        reached = support != 0
        if not reached.any():
            side[voxels] = np.sign(lines)
            break
        side[voxels[reached]] = np.where(support + lines > 0, 1, -1)[reached]
        voxels, lines = voxels[~reached], lines[~reached]
        neighbours, linked = neighbours[~reached], linked[~reached]
    return (side > 0).reshape(shape)
