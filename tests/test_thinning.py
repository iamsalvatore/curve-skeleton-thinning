"""Thinning must keep every piece, hole and arm of the solid."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.ndimage import distance_transform_edt, gaussian_filter, label
from skimage.measure import euler_number

from mesh_skeleton.core import thinning
from mesh_skeleton.core.thinning import thin

ALL_NEIGHBOURS = np.ones((3, 3, 3))


def _thinned(solid):
    result = np.zeros_like(solid)
    result[tuple(thin(solid, distance_transform_edt(solid)).T)] = True
    return result


@pytest.mark.parametrize("seed", range(6))
def test_topology_of_a_random_solid_is_kept(seed):
    noise = np.random.default_rng(seed).normal(size=(38, 39, 40))
    solid = np.pad(gaussian_filter(noise, 1.5 + seed / 3) > 0.02, 1)
    curves = _thinned(solid)
    assert not (curves & ~solid).any()
    assert curves.sum() < solid.sum() / 5
    # Pieces, cavities and, through the Euler number, holes.
    assert label(curves, ALL_NEIGHBOURS)[1] == label(solid, ALL_NEIGHBOURS)[1]
    assert label(~curves)[1] == label(~solid)[1]
    assert euler_number(curves, 3) == euler_number(solid, 3)


def test_memory_layout_does_not_matter():
    noise = np.random.default_rng(0).normal(size=(20, 24, 28))
    solid = np.pad(gaussian_filter(noise, 1.5) > 0.02, 1)
    depth = distance_transform_edt(solid)
    expected = thin(solid, depth)
    cut_out = np.pad(solid, 2)[2:-2, 2:-2, 2:-2]
    for same_solid in (np.asfortranarray(solid), cut_out):
        np.testing.assert_array_equal(thin(same_solid, depth), expected)


@pytest.mark.parametrize("width", range(1, 7))
def test_no_arm_is_lost(width):
    solid = np.zeros((60, 60, 60), dtype=bool)
    along, across = slice(2, 58), slice(28, 28 + width)
    solid[along, across, across] = True
    solid[across, along, across] = True
    solid[across, across, along] = True
    voxels = np.argwhere(_thinned(solid))
    assert (voxels.min(axis=0) <= 2 + width).all()
    assert (voxels.max(axis=0) >= 57 - width).all()


def test_sharing_the_work_does_not_matter(monkeypatch):
    noise = np.random.default_rng(0).normal(size=(60, 60, 60))
    solid = np.pad(gaussian_filter(noise, 3) > 0, 1)
    expected = _thinned(solid)
    monkeypatch.setattr(thinning, "_SMALLEST_SHARE", 5)
    np.testing.assert_array_equal(_thinned(solid), expected)


def test_voxel_goes_only_if_no_piece_hole_or_cavity_changes():
    """Compare the test of a voxel with a count of the pieces before and after."""
    filling = np.linspace(0.05, 0.95, 300)[:, None, None, None]
    for cube in np.random.default_rng(0).random((300, 3, 3, 3)) < filling:
        solid = np.pad(cube, 1)
        solid[2, 2, 2] = True
        without = solid.copy()
        without[2, 2, 2] = False
        code = sum(1 << i for i in np.flatnonzero(cube) if i != 13)
        same = euler_number(solid, 3) == euler_number(without, 3) and all(
            label(a, structure)[1] == label(b, structure)[1]
            for a, b, structure in ((solid, without, ALL_NEIGHBOURS), (~solid, ~without, None))
        )
        assert thinning._is_removable(code) == (same and without.sum() > 1)
