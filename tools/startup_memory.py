"""Identify the reviewed startup optimization in checks against earlier snapshots."""
from hashlib import file_digest
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'docs/performance/20261123-startup-memory'


def acknowledged_change(relative_path, expected_hash):
    manifest = REPORT / 'changes.json'
    if not manifest.is_file():
        return False
    change = json.loads(manifest.read_text('utf8')).get(relative_path)
    if change is None or not change['before'] or change['before']['sha256'] != expected_hash:
        return False
    path = ROOT / relative_path
    if change['after'] is None:
        return not path.exists()
    with path.open('rb') as current:
        return file_digest(current, 'sha256').hexdigest() == change['after']['sha256']


def legacy_wall_asset(path):
    relative = Path(path).as_posix()
    return relative in {'gfx/entities/APDC_isolation_wall.gfx', 'gfx/entities/APDC_isolation_wall.asset'} or (
        relative.startswith('gfx/models/APDC_isolation_wall/') and
        relative.endswith('.mesh') and not Path(relative).name.startswith('APDC_wall_joint_')
    )


def compact_wall_mesh(mesh):
    """Keep the exact ordered vertex attributes of every triangle corner."""
    import numpy as np

    widths = {'p': 3, 'n': 3, 'ta': 4, 'u0': 2, 'u1': 2}
    assert set(mesh.attrib) <= {*widths, 'tri', 'boundingsphere'}
    arrays = {name: np.asarray(mesh.attrib[name], dtype=np.float32).reshape(-1, width)
              for name, width in widths.items() if name in mesh.attrib}
    vertices = np.ascontiguousarray(np.column_stack(list(arrays.values())))
    key = vertices.view(np.dtype(f'V{vertices.shape[1] * vertices.itemsize}')).ravel()
    _, first, inverse = np.unique(key, return_index=True, return_inverse=True)
    order = np.argsort(first)
    new_index = np.empty(len(order), dtype=np.int64)
    new_index[order] = np.arange(len(order))
    first = first[order]
    triangles = np.array(mesh.attrib['tri'], dtype=np.int64)
    indices = new_index[inverse[triangles]]
    assert np.array_equal(vertices[first[indices]].view(np.uint32), vertices[triangles].view(np.uint32))
    for name, array in arrays.items():
        mesh.set(name, array[first].ravel().tolist())
    mesh.set('tri', indices.tolist())
