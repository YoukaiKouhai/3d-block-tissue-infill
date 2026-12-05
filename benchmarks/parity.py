"""Compare stored golden hashes to the binding, native fixture executable and Node/WASM."""

import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from tissue_infill.native import pack

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/stone_hashes.json"


def digest(data):
    rec = np.empty(
        len(data["x"]),
        dtype=[
            (k, t)
            for k, t in zip(
                ["x", "y", "z", "r", "parent_id", "anchored_flag", "wall_flags"],
                ["<f8"] * 4 + ["<i4", "u1", "u1"],
            )
        ],
    )
    for name in rec.dtype.names:
        rec[name] = data[name]
    return hashlib.sha256(rec.tobytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as d:
        for case in json.loads(FIXTURES.read_text()):
            cfg = case["config"]
            path = Path(d) / "records.bin"
            subprocess.run(
                [args.native.resolve(), path, *[f"{k}={v}" for k, v in cfg.items()]],
                check=True,
            )
            native = hashlib.sha256(path.read_bytes()).hexdigest()
            js = subprocess.check_output(
                ["node", str(ROOT / "web/hash.mjs"), json.dumps(cfg)], text=True
            ).strip()
            python = digest(pack(cfg))
            if not native == js == python == case["sha256"]:
                raise RuntimeError(
                    f"Parity failure: {native=} {js=} {python=} expected {case['sha256']}"
                )
            print(cfg["seed"], native)


if __name__ == "__main__":
    main()
