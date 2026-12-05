"""Run as python -m benchmarks.profile_pipeline small|default|stress. Warm imports."""

import sys
import time
from collections import Counter
from functools import wraps
from tissue_infill import growth, solid_mesh
from tissue_infill.packing import Config
from tissue_infill.viewer import Viewer

CASES = dict(
    small=dict(box_x=30, box_y=30, box_z=30, r_max=4),
    default={},
    stress=dict(
        box_x=30,
        box_y=30,
        box_z=30,
        r_min=0.3,
        r_max=3,
        target_solid_fraction=1.0,
        max_spheres=1200,
    ),
)


def run(name):
    times = Counter()

    def call(label, fn):
        @wraps(fn)
        def wrapped(*args, **kw):
            t = time.perf_counter()
            try:
                return fn(*args, **kw)
            finally:
                times[label] += time.perf_counter() - t

        return wrapped

    # Contact generator timing excludes the caller's work between yields.
    original = growth.contacts

    def contacts(*args):
        gen = original(*args)
        while True:
            t = time.perf_counter()
            try:
                value = next(gen)
            except StopIteration:
                times["contacts"] += time.perf_counter() - t
                return
            times["contacts"] += time.perf_counter() - t
            yield value

    growth.contacts = contacts

    def graph(*args):
        before = times["contacts"]
        t = time.perf_counter()
        result = oldgraph(*args)
        times["graph"] = time.perf_counter() - t
        times["contacts"] = before
        return result

    oldgraph = growth.graph
    growth.graph = graph
    for func, label in [
        ("stone_shape", "noise+primitive"),
        ("union", "boolean"),
        ("as_trimesh", "materialize"),
    ]:
        setattr(solid_mesh, func, call(label, getattr(solid_mesh, func)))
    p = call("pack", growth.grow)(Config(**({"max_spheres": 3000} | CASES[name])))
    m = call("mesh", solid_mesh.build)(p)
    viewer = call("viewer", Viewer)(p, m, off_screen=True)
    call("viewer", viewer.cut)(viewer.layer // 2)
    call("viewer", viewer.plot.screenshot)(return_img=True)
    viewer.plot.close()
    print(name, len(p.spheres), dict(times), flush=True)


if __name__ == "__main__":
    run(sys.argv[1])
