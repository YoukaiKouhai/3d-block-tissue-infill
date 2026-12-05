# Windows x64 measurements

## Phase 0 · Python before the port

Elapsed seconds on this workstation, seed 1. Each case ran in a fresh process with the geometry and viewer packages imported. Contact timing instruments the generator and therefore adds overhead. These diagnostic timings are separate from the uninstrumented packing benchmark.

| Case | Stones | Pack total | Candidate contacts | Final graph | Other packing | Noise + primitives | Boolean + materialize | Remaining mesh / verification | Viewer |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 30 mm | 133 | 0.790 | 0.248 | 0.015 | 0.527 | 0.887 | 0.713 | 0.887 | 10.925 |
| 101.6 mm | 288 | 1.170 | 0.381 | 0.019 | 0.770 | 1.650 | 1.203 | 1.530 | 2.781 |
| Small-radius stress | 1,200 | 5.101 | 1.835 | 0.087 | 3.179 | 2.898 | 3.054 | 5.067 | 3.814 |

Boolean timing includes the lazy union evaluated when requesting the manifold mesh and the conversion to trimesh. Remaining mesh time includes frame/clipping setup, watertightness, winding, split and signed volumes. Viewer includes creating an off-screen window, one mid-height closed cut, and a screenshot. First-use graphics startup can be expensive. Reproduce with `python -m benchmarks.profile_pipeline default` (also `small`, `stress`).

The default mesh pipeline took 4.383 s versus 1.170 s for packing. Moving packing to C++ cannot eliminate the cost of meshing or first display. The port targets the standalone packing workload, especially repeated growth/contact queries, and supports running it without Python in a browser.

All three cases use the same nominal envelope, radius and stopping inputs for both engines within each row. The small case uses a 30 mm cube and maximum radius 4. The default is the 101.6 mm cube. Stress uses a 30 mm cube, maximum radius 3, requested minimum radius 0.30, target 1 and a 1,200-stone cap to bound the legacy mesh workload.

## Packing through Python

Median of three calls in separate fresh processes, Windows x64, Python 3.13, seed 1. The timer includes the first pack call, extension loading and any lazy NumPy import. Peak RSS is the highest whole-process working set of the three runs. Mesh volume was measured in a separate run using the existing Python geometry pipeline. It is excluded from the timing and memory columns.

| Case | Engine | Time (s) | Peak MiB | Stones | Estimate | Measured solid | Stop |
|---|---|---:|---:|---:|---:|---:|---|
| 30 mm | Python attachment | 0.179 | 29.7 | 133 | 75.10% | 76.85% | Estimated target |
| 30 mm | C++ lattice | 0.138 | 39.3 | 216 | 75.06% | 75.37% | Estimated target |
| 101.6 mm | Python attachment | 0.419 | 29.8 | 288 | 75.02% | 77.08% | Estimated target |
| 101.6 mm | C++ lattice | 0.131 | 39.2 | 325 | 75.01% | 75.76% | Estimated target |
| Stress | Python attachment | 2.197 | 30.4 | 1,200 | 77.85% | 79.42% | Stone limit |
| Stress | C++ lattice | 0.283 | 39.3 | 1,200 | 84.37% | 84.79% | Stone limit |

The port changes both candidate selection and implementation language. These ratios describe the two finished engines on these inputs. All six measured meshes passed the one-body check. Reproduce a row with `python -m benchmarks.packing default cpp` and vary the case and engine. Re-run each in a new process to collect cold timings.
