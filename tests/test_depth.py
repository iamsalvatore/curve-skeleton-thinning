"""The depth must equal the exact distance transform of SciPy."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.ndimage import distance_transform_edt, gaussian_filter

from mesh_skeleton.core.depth import depth_of


def _random_solid(threshold: float) -> np.ndarray:
    noise = gaussian_filter(np.random.default_rng(0).normal(size=(30, 41, 36)), 2)
    return np.pad(noise > threshold * noise.std(), 1)


@pytest.mark.parametrize("threshold", [-9, -3, -1, 0, 1, 2, 9])
def test_depth_is_exact(threshold):
    solid = _random_solid(threshold)
    expected = distance_transform_edt(solid).astype(np.float32)
    np.testing.assert_array_equal(depth_of(solid), expected)
