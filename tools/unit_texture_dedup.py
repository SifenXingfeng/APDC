"""Share byte-identical DDS assets across APDC unit meshes."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import file_digest
import json
from pathlib import Path
import shutil
from struct import pack

from pollution_clouds import ROOT, pdx
from cw import parse, patches, walk


UNITS = Path('gfx/models/units')
POOL = UNITS / 'APDC_shared_textures'
TEXTURE_FIELDS = ('diff', 'n', 'spec')


def sha(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def material_slots(mesh):
    return [
        (key, names[0])
        for material in mesh.iter('material')
        for key, names in material.attrib.items()
        if key in TEXTURE_FIELDS
    ]


def string_property(key, value):
    name = key.encode('ascii')
    data = value.encode('ascii') + b'\0'
    return b'!' + bytes([len(name)]) + name + b's' + pack('<II', 1, len(data)) + data


def repoint_mesh(source, slots, names):
    # Patch complete native properties so every other mesh byte is preserved.
    # Use offsets in the input to prevent a replacement being applied twice.
    edits = []
    for (field, old), count in Counter(slots).items():
        new = names[old]
        if old == new:
            continue
        before = string_property(field, old)
        after = string_property(field, new)
        assert source.count(before) == count, (field, old, count)
        position = source.find(before)
        while position >= 0:
            edits.append((position, position + len(before), after))
            position = source.find(before, position + len(before))
    chunks = []
    offset = 0
    for start, stop, out in sorted(edits):
        assert start >= offset
        chunks.extend((source[offset:start], out))
        offset = stop
    chunks.append(source[offset:])
    return b''.join(chunks)


def asset_bindings(mesh_paths, texture_paths):
    edits = {}
    bound = set()
    for directory in ('gfx', 'interface'):
        for path in (ROOT / directory).rglob('*'):
            if path.suffix not in ('.gfx', '.asset', '.gui'):
                continue
            data = path.read_bytes()
            assert not any(name in data for name in texture_paths), f'Explicit DDS reference in {path}'
            if b'gfx/models/units/' not in data:
                continue
            text = data.decode('utf-8')
            replacements = []
            for node in walk(parse(text)):
                if node.key != 'pdxmesh' or node.value is not None:
                    continue
                source = node.val('file')
                if source and source.startswith(UNITS.as_posix() + '/APDC_'):
                    assert source in mesh_paths, f'Missing APDC unit mesh {source} in {path}'
                if source not in mesh_paths:
                    continue
                bound.add(source)
                assert not any(n.key.startswith('texture_') for n in walk(node.children)), path
                target = mesh_paths[source].as_posix()
                if source != target:
                    field = node.get('file')
                    replacements.append((field.value_start, field.value_end, f'"{target}"'))
            if replacements:
                edits[path.relative_to(ROOT)] = patches(text, replacements).encode('utf-8')
    return edits, bound


def prepare():
    paths = sorted(p.relative_to(ROOT) for p in (ROOT / UNITS).rglob('*')
                   if p.suffix in ('.dds', '.mesh') and p.name.startswith('APDC_'))
    textures = {p: sha(ROOT / p) for p in paths if p.suffix == '.dds'}
    canonical = {}
    for path in sorted(textures, key=lambda p: (p.parent != POOL, p.as_posix())):
        canonical.setdefault(textures[path], path)
    targets = {POOL / path.name: path for path in canonical.values()}
    assert len({p.as_posix().casefold() for p in targets}) == len(canonical), 'Conflicting DDS names'

    codec = pdx()
    models = {}
    for path in paths:
        if path.suffix != '.mesh':
            continue
        slots = material_slots(codec.read_meshfile(str(ROOT / path)))
        names = {name: canonical[textures[path.parent / name]].name for _, name in slots}
        models[path] = (slots, names)
    mesh_paths = {path.as_posix(): POOL / path.name for path in models}
    assert len({str(p).casefold() for p in mesh_paths.values()}) == len(models), 'Conflicting mesh names'
    old_textures = textures.keys() - targets.keys()
    target_names = {path.name for path in targets}
    old_names = {p.name.encode('ascii') for p in old_textures if p.name not in target_names}
    old_refs = old_names | {p.as_posix().encode('ascii') for p in old_textures}
    bindings, bound = asset_bindings(mesh_paths, old_refs)
    return codec, textures, targets, models, mesh_paths, bindings, bound


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    codec, textures, targets, models, mesh_paths, bindings, bound = prepare()
    changes = {
        **{target: ROOT / source for target, source in targets.items() if target != source},
        **bindings,
    }
    for path, (slots, names) in models.items():
        target = mesh_paths[path.as_posix()]
        if target != path or any(old != new for old, new in names.items()):
            changes[target] = repoint_mesh((ROOT / path).read_bytes(), slots, names)

    removed = (textures.keys() - targets.keys()) | (models.keys() - set(mesh_paths.values()))
    before_bytes = sum((ROOT / path).stat().st_size for path in textures)
    after_bytes = sum((ROOT / path).stat().st_size for path in targets.values())
    summary = {
        'meshes': len(models), 'bound_meshes': len(bound),
        'material_texture_slots': sum(len(slots) for slots, _ in models.values()),
        'dds_before': len(textures), 'dds_after': len(targets), 'dds_saved_bytes': before_bytes - after_bytes,
        'changed_bindings': len(bindings), 'pending_changes': len(changes) + len(removed),
    }
    if not args.apply or not summary['pending_changes']:
        print(json.dumps(summary))
        return

    backup = ROOT.parent / '.codex_backups/APDC' / (datetime.now().strftime('%Y%m%d-%H%M%S') + '-unit-dds-dedup')
    backup.mkdir(parents=True)
    stage = backup / 'prepared'
    original = backup / 'original'
    before = {}
    for path in sorted(changes.keys() | removed):
        live = ROOT / path
        assert live.resolve().is_relative_to(ROOT.resolve()), live
        before[path] = sha(live) if live.is_file() else None
        if before[path]:
            saved = original / path
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(live, saved)
            assert sha(saved) == before[path], path
    for path, data in changes.items():
        staged = stage / path
        staged.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, Path):
            shutil.copy2(data, staged)
        else:
            staged.write_bytes(data)

    def prepared(path):
        return stage / path if path in changes else ROOT / path

    for path, source in targets.items():
        assert sha(prepared(path)) == textures[source], path
    for path, (slots, names) in models.items():
        readback = material_slots(codec.read_meshfile(str(prepared(mesh_paths[path.as_posix()]))))
        assert readback == [(key, names[name]) for key, name in slots], path
    after = {path: sha(stage / path) for path in changes}
    records = {path.as_posix(): {'before': digest, 'after': after.get(path)} for path, digest in before.items()}
    (backup / 'manifest.json').write_text(json.dumps({'summary': summary, 'files': records}, indent=2), 'utf-8')

    installed = []
    try:
        assert all((sha(ROOT / p) if (ROOT / p).is_file() else None) == h for p, h in before.items())
        for path in changes:
            live = ROOT / path
            live.parent.mkdir(parents=True, exist_ok=True)
            (stage / path).replace(live)
            installed.append(path)
        for path in sorted(removed):
            (ROOT / path).unlink()
            installed.append(path)
        assert all(sha(ROOT / p) == digest for p, digest in after.items())
        assert not any((ROOT / path).exists() for path in removed)
    except BaseException:
        for path in reversed(installed):
            if before[path] is None:
                (ROOT / path).unlink()
            else:
                shutil.copy2(original / path, ROOT / path)
        raise
    print(json.dumps({**summary, 'backup': str(backup)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
