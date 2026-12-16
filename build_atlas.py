"""Build the small anatomical lookup tables from the local FlyWire v783 release.

Run with the parent project's PyArrow environment. The desktop app needs
only NumPy and the result. See README for the data source and orientation.
"""
from pathlib import Path
import json

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.ipc as ipc

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "flywire_synapses_783.feather"
CIRCUIT = json.loads((ROOT / "native/circuit.json").read_text())
NAMES = ("Central brain", "Medulla and lamina", "Lobula and lobula plate",
         "Antennal lobes", "Mushroom bodies", "Central complex", "Gnathal ganglion")
# FlyWire x,y projection in the original file order. Do not assign laterality.
X0, Y0, WIDTH, HEIGHT = 66000, 24000, 864, 448
BIN = 1000


def region(code):
    base = code.removesuffix("_R").removesuffix("_L")
    if base in ("ME", "AME", "LA"):
        return 1
    if base in ("LO", "LOP"):
        return 2
    if base == "AL":
        return 3
    if base.startswith("MB_"):
        return 4
    if base in ("EB", "FB", "PB", "NO"):
        return 5
    if base == "GNG":
        return 6
    return 0


def build():
    nodes = np.array(CIRCUIT["nodes"], dtype=np.int64)
    density = np.zeros((len(NAMES), HEIGHT, WIDTH), dtype=np.uint32)
    footprints = np.zeros((len(nodes), HEIGHT//2, WIDTH//2), dtype=np.uint32)
    regions = np.zeros((len(nodes), len(NAMES)), dtype=np.int64)
    assigned = pa.array(nodes)
    fields = ["pre_pt_root_id", "neuropil", "pre_pt_position_x", "pre_pt_position_y"]
    with pa.memory_map(str(DATA)) as data:
        schema = ipc.open_file(data).schema
        opts = ipc.IpcReadOptions(included_fields=[schema.get_field_index(k) for k in fields])
        reader = ipc.open_file(data, options=opts)
        total = 0
        for i in range(reader.num_record_batches):
            b = reader.get_batch(i)
            total += b.num_rows
            codes = pc.dictionary_encode(b["neuropil"])
            lookup = np.array([region(name) for name in codes.dictionary.to_pylist()]+[-1], dtype=np.int32)
            zones = lookup[pc.fill_null(codes.indices, -1).to_numpy()]
            x = (b[fields[2]].to_numpy() - X0)//BIN
            y = (b[fields[3]].to_numpy() - Y0)//BIN
            ok = (zones >= 0) & (x >= 0) & (x < WIDTH) & (y >= 0) & (y < HEIGHT)
            np.add.at(density, (zones[ok], y[ok], x[ok]), 1)
            cell = pc.fill_null(pc.index_in(b[fields[0]], value_set=assigned), -1).to_numpy()
            use = ok & (cell >= 0)
            np.add.at(footprints, (cell[use], y[use]//2, x[use]//2), 1)
            np.add.at(regions, (cell[use], zones[use]), 1)
            if i % 500 == 0:
                print(i, "batches", total, "rows read", flush=True)
    assert np.all(regions.sum(axis=1) > 0)
    assert np.all(regions.sum(axis=1) == footprints.sum(axis=(1, 2)))
    print("Source rows", total, "mapped", density.sum(), "selected", regions.sum())
    print("Region totals", density.sum(axis=(1, 2)))
    np.savez_compressed(ROOT / "native/atlas.npz", ids=nodes, names=NAMES, counts=regions,
                        density=density, sites=footprints, rows=total)


if __name__ == "__main__":
    build()
