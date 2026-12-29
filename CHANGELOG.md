# Changelog

## Unreleased

- Fill the solid correctly beside holes. A voxel was left empty if all three grid lines through it pass
  through holes, and the dent could add short false branches to the skeleton. Such voxels now follow
  their neighbours.
- Fill cavities in closed meshes too. Where a mesh cuts through itself, single voxels could stay empty,
  and each of them added false branches. The example tree now has 79 endpoints at a resolution of 512
  and the same skeleton as before at 256. For solids that are hollow on purpose, use the new option
  `--keep_cavities`.
- Extract skeletons two to nine times faster, with the same result. The distances and the thinning are
  now compiled with Numba, a new dependency, and all steps on voxels use several processor cores. A
  sphere at a resolution of 512 takes 6 seconds on eight cores instead of 51, and 3.3 GB of memory
  instead of 9. Thin shapes such as the example tree need more memory than before, 1.6 GB instead of 1.1.
- Change the title of the citation and the documentation. The DOI is the same.
- Rename the GitHub repository to `curve-skeleton-thinning`. The Python package keeps its name.

## 2.1.1 (23 December 2026)

This version corrects two errors in 2.0.0 and 2.1.0. Please extract your skeletons again if you used

- `--closing_iterations` with any value above 0,
- `--keep_loops` or `--no_simplify`,
- any settings at a high resolution. The example tree has the same skeleton as before at a resolution of
  256, but 86 endpoints at 512, where 2.1.0 found 81. Correction: 7 of the 86 are false, see above.

Changes:

- Correct the thinning after `--closing_iterations`, which gave wrong skeletons or stopped with an error.
- Remove loops that do not go around a hole. At a resolution of 512 with `--keep_loops`, the example tree
  had 68 loops, although its solid has only one hole.
- Add tests for both errors.

## 2.1.0 (23 December 2026)

- Extract thin shapes about four times faster at a resolution of 512, with the same result.
- Explain in the README when to use this package.
- Add the unit tests, run them on GitHub for Linux and Windows, and add a contributing guide.

## 2.0.0 (23 December 2026)

- Rewrite the package in separate modules. `SkeletonExtractor` keeps the interface of version 1.
- Fill meshes with holes by following grid lines along three axes.
- Thin the solid without losing branches, and correct a shift of half a voxel in all points.
- Store the inscribed radius at every node.
- Add `mesh-skeleton-verify`, which measures the error on shapes with a known skeleton.
- Change the license from MIT to Apache 2.0.

## 1.0.3 (16 July 2026)

- Remove loops and short side branches from the graph (`--no_simplify` keeps them).
- Add `--clip_base` and `--closing_iterations`.
- Join separate pieces at their closest points. Earlier versions compared a random sample of points.

## 1.0.2 (23 April 2026)

- Add an example image to the README.

## 1.0.1 (23 April 2026)

- Export the version number and complete the package metadata.

## 1.0.0 (9 April 2026)

- First release: voxel filling, thinning, connected graph, command line and Python interface.
