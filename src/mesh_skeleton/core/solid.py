"""Turns a triangle mesh into a voxel solid."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from functools import cached_property, partial

import numpy as np
import trimesh
from scipy.ndimage import binary_closing, generate_binary_structure, label
from scipy.spatial import cKDTree

from ..config import VoxelConfig
from .crossings import LineCrossings
from .depth import depth_of
from .grid import VoxelGrid
from .parallel import n_cores
from .voting import decide


@dataclass(frozen=True)
class Solid:
    """The voxels inside a mesh, and points on its surface about one voxel apart."""

    grid: VoxelGrid
    inside: np.ndarray
    surface: np.ndarray

    @cached_property
    def depth(self) -> np.ndarray:
        """Distance of every voxel to the nearest empty voxel, in voxels."""
        return depth_of(self.inside)

    @cached_property
    def _surface_tree(self) -> cKDTree:
        return cKDTree(self.surface)

    def radius(self, points: np.ndarray) -> np.ndarray:
        """Distance from points to the surface."""
        return self._surface_tree.query(points, workers=n_cores())[0]

    def contains(self, points: np.ndarray) -> np.ndarray:
        """Whether the voxels around points belong to the solid."""
        indices = np.rint(self.grid.to_indices(points)).astype(int)
        return self.inside[tuple(indices.T)]

    def without_base(self, fraction: float, axis: int) -> Solid:
        """The solid without the lowest ``fraction`` of its height along ``axis``."""
        inside = self.inside.copy()
        n_layers = round(fraction * (inside.shape[axis] - 2))
        np.moveaxis(inside, axis, 0)[: n_layers + 1] = False
        return replace(self, inside=inside)


class Voxelizer:
    """Finds the voxels whose centre is inside a mesh.

    We follow grid lines through the mesh and count how often each line enters and leaves it. One
    direction is enough for a closed mesh. If the mesh has holes, a line through a hole does not
    leave as often as it enters. We ignore such lines and let the lines along the three axes vote.
    Voxels without a clear vote follow their neighbours.

    Cavities are filled by default, since a mesh that cuts through itself can leave single voxels
    empty. The skeleton would have to go around each of them.
    """

    def __init__(self, config: VoxelConfig = VoxelConfig()) -> None:
        self._config = config

    def fill(self, mesh: trimesh.Trimesh, grid: VoxelGrid | None = None) -> Solid:
        """The solid enclosed by a mesh, on a grid that encloses it or on one made to fit."""
        if len(mesh.faces) == 0:
            raise ValueError("The mesh has no faces.")
        grid = grid or VoxelGrid.around(mesh, self._config.resolution)
        vertices = grid.to_indices(mesh.vertices)
        closed, oriented = mesh.is_watertight, mesh.is_winding_consistent
        with ThreadPoolExecutor(min(3, n_cores())) as pool:
            find = partial(LineCrossings.find, vertices, mesh.faces)
            crossings = list(pool.map(find, range(3)))
            voters = crossings[:1] if closed else crossings
            votes = sum(pool.map(lambda lines: lines.vote(grid.shape, oriented), voters))
        inside = self._close_gaps(votes > 0 if closed else decide(votes, crossings))
        if not self._config.keep_cavities:
            inside = _without_cavities(inside)
        surface = np.concatenate([along_axis.on_boundary(inside) for along_axis in crossings])
        solid = Solid(grid, inside, grid.to_world(surface))
        if self._config.clip_base > 0:
            up = self._config.up
            axis = "xyz".index(up) if up else int(np.argmax(mesh.extents))
            solid = solid.without_base(self._config.clip_base, axis)
        return solid

    def _close_gaps(self, inside: np.ndarray) -> np.ndarray:
        iterations = self._config.closing_iterations
        if iterations == 0:
            return inside
        margin = iterations + 1
        structure = generate_binary_structure(3, 2)
        closed = binary_closing(np.pad(inside, margin), structure, iterations)
        return closed[(slice(margin, -margin),) * 3]


def _without_cavities(inside: np.ndarray) -> np.ndarray:
    """The solid with all empty voxels filled that are cut off from the corner of the grid."""
    empty, _ = label(~inside)
    return empty != empty[0, 0, 0]
