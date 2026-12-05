"""Fresh-process packing benchmark (includes the process's Python/import RSS)."""

import argparse
import ctypes
import json
import os
import sys
from dataclasses import fields
from time import perf_counter

from tissue_infill.packing import Config, pack
from tissue_infill.growth import grow

CASES = {
    "small": dict(box_x=30, box_y=30, box_z=30, r_max=4),
    "default": {},
    "stress": dict(
        box_x=30,
        box_y=30,
        box_z=30,
        r_min=0.3,
        r_max=3,
        target_solid_fraction=1.0,
        max_spheres=1200,
    ),
}


def peak_mib():
    if os.name == "nt":
        from ctypes import wintypes as w

        class Counters(ctypes.Structure):
            _fields_ = [("cb", w.DWORD), ("faults", w.DWORD)] + [
                (name, ctypes.c_size_t)
                for name in "peak working paged_peak paged nonpaged_peak nonpaged pagefile pagefile_peak".split()
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(-1), ctypes.byref(counters), counters.cb
        ):
            raise ctypes.WinError()
        return counters.peak / 2**20
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (
        2**20 if sys.platform == "darwin" else 1024
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=CASES)
    parser.add_argument("engine", choices=["python", "cpp"])
    args = parser.parse_args()
    params = CASES[args.case].copy()
    if "engine" in {f.name for f in fields(Config)}:
        params["engine"] = args.engine
    c = Config(**params)
    start = perf_counter()
    p = pack(c)
    print(
        json.dumps(
            dict(
                case=args.case,
                engine=args.engine,
                seconds=perf_counter() - start,
                peak_process_MiB=peak_mib(),
                stones=len(p.spheres),
                estimated_fraction=p.stats["expected_material_fraction"],
                stop=p.stats.get("stopping_reason") or p.stats["class_log"][-1]["stop"],
            )
        )
    )


if __name__ == "__main__":
    main()
