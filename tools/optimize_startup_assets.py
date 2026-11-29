"""Stage, verify and install the Cold War pie, wall and loading art changes."""

import argparse
from datetime import datetime
from hashlib import file_digest
import json
from pathlib import Path
import re
import shutil
import sys

import numpy as np
from PIL import Image, ImageChops

import isolation_wall as wall
import isolation_wall_geometry as geo
import isolation_wall_joints as joints
from isolation_wall_facing import facing_cases, rotation
from pollution_clouds import pdx
from cw import parse


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/cold_war'))
sys.path.insert(0, str(ROOT / 'tools/loading_screens'))
from pie_assets import PIE_LEFT, PIE_SIZE, PIE_WIDTH, compact_atlas, sector_mask
from compression import encode_opaque


PIE_DIR = Path('gfx/interface/APDC/cold_war')
LOAD_DIR = Path('gfx/loadingscreens')
WALL_DIR = Path('gfx/models/APDC_isolation_wall')
WALL_SCRIPT = Path('common/scripted_effects/APDC_isolation_wall_models.txt')
SHADER = Path('gfx/FX/pdxmesh.shader')
REPORT = ROOT / 'docs/performance/20261125-startup-assets.json'
SPAWN = re.compile(r'create_entity = \{ entity = (\S+) id = (\d+) x = (\S+) y = (\S+)(?: z = (\S+))? rotation = (\S+) scale = (\S+) min_zoom = (\d+) \}')


def sha(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def prepare_pie(stage):
    gfx = parse((ROOT / 'interface/APDC_cold_war.gfx').read_text('utf-8'))[0]
    rows = [n for n in gfx.children if re.fullmatch(r'GFX_APDC_cw_pie_\d+', n.val('name', ''))]
    assert rows
    gui = (ROOT / 'interface/APDC_cold_war.gui').read_text('utf-8')
    assert len(re.findall(r'name = "apdc_cw_pie_\d+"[^}]*\}[^}]*centerposition = yes rotation =', gui)) == 360
    count = 0
    changed = []
    for row in rows:
        rel = Path(row.val('texturefile'))
        assert rel.parent == PIE_DIR and row.val('transparencecheck') == 'yes'
        frames = int(row.val('noOfFrames'))
        count += frames
        with Image.open(ROOT / rel) as source:
            full = source.convert('RGBA')
        if full.width == PIE_WIDTH * frames:
            packed = full
        else:
            packed = compact_atlas(full, frames)
            target = stage / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            packed.save(target)
            changed.append(rel)
            with Image.open(target) as check:
                assert check.tobytes() == packed.tobytes()
            for index in range(frames):
                old = full.crop((index * PIE_SIZE, 0, (index + 1) * PIE_SIZE, PIE_SIZE))
                tile = packed.crop((index * PIE_WIDTH, 0, (index + 1) * PIE_WIDTH, PIE_SIZE))
                expanded = Image.new('RGBA', old.size)
                expanded.paste(tile, (PIE_LEFT, 0))
                assert expanded.getchannel('A').tobytes() == old.getchannel('A').tobytes()
                delta = ImageChops.difference(expanded.convert('RGB'), old.convert('RGB'))
                assert all(not channel.getbbox() for channel in
                           ImageChops.multiply(delta, old.getchannel('A').convert('RGB')).split())
        assert packed.size == (PIE_WIDTH * frames, PIE_SIZE)
        alpha = sector_mask().tobytes()
        assert all(packed.crop((i * PIE_WIDTH, 0, (i+1) * PIE_WIDTH, PIE_SIZE)).getchannel('A').tobytes() == alpha
                   for i in range(frames))
    return changed, {'color_frames': count, 'old_rgba_bytes': count * PIE_SIZE ** 2 * 4,
                     'new_rgba_bytes': count * PIE_WIDTH * PIE_SIZE * 4}


def prepare_loading(stage):
    files = sorted(p for p in (ROOT / LOAD_DIR).glob('*.dds') if not p.stem.endswith('_small'))
    assert len(files) == 62
    changed, rows = [], []
    for index, path in enumerate(files, 1):
        if not path.stem.startswith('load_'):
            continue
        with path.open('rb') as stream:
            if stream.read(88)[84:88] == b'DXT1':
                continue
        with Image.open(path) as image:
            image = image.convert('RGBA')
        encoded, metrics = encode_opaque(image, path)
        if metrics is None:
            continue
        row = {'file': path.name, **metrics, 'accepted': encoded is not None}
        if encoded is not None:
            rel = path.relative_to(ROOT)
            target = stage / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(encoded)
            row['bytes_saved'] = path.stat().st_size - len(encoded)
            changed.append(rel)
        rows.append(row)
        print(f'Loading image {index}/{len(files)}: {path.name}', flush=True)
    return changed, {'encoded': len(changed), 'bytes_saved': sum(r.get('bytes_saved', 0) for r in rows), 'quality': rows}


def prepare_wall(stage, work):
    topology = json.loads((wall.ASSETS / 'topology.json').read_text('utf-8'))
    data = joints.configuration(topology)
    layout = joints.packed_layout(data, topology)
    written = set()

    def put(rel, content):
        rel = Path(rel)
        if rel.is_absolute():
            rel = rel.relative_to(ROOT)
        target = stage / rel
        if isinstance(content, str):
            content = content.encode('utf-8')
        if (ROOT / rel).is_file() and (ROOT / rel).read_bytes() == content:
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        written.add(rel)

    meshes = joints.build_assets(data, put, work)
    wall.models(topology, put)
    put(SHADER, geo.shader((ROOT / SHADER).read_text('utf-8')))
    runtime_path = Path('tools/assets/isolation_wall/runtime.json')
    runtime = json.loads((ROOT / runtime_path).read_text('utf-8'))
    runtime['joint_version'] = 3
    put(runtime_path, json.dumps(runtime, indent=2) + '\n')
    assert all(rel == WALL_SCRIPT or rel == SHADER or rel == runtime_path or rel.parent == WALL_DIR
               or rel.name in ('APDC_isolation_wall_joints.gfx', 'APDC_isolation_wall_joints.asset') for rel in written), written
    obsolete = {p.relative_to(ROOT) for p in (ROOT / WALL_DIR).glob('APDC_wall_joint_*.mesh') if p.name not in meshes}
    result = verify_wall(stage, written, topology, data, layout, meshes, obsolete)
    return written, obsolete, result


def verify_wall(stage, written, topology, data, layout, meshes, obsolete):
    def effective(rel):
        return stage / rel if rel in written else ROOT / rel

    # Compare every original placement after normalizing trimmed numeric fields.
    before = (ROOT / WALL_SCRIPT).read_text('utf-8')
    after = effective(WALL_SCRIPT).read_text('utf-8')
    for flag in ('APDC_wall_daily', 'APDC_wall_province_modifiers_refresh', 'APDC_wall_models_reassert'):
        assert before.count(flag) == after.count(flag), flag
    includes = Path('gfx/entities/APDC_isolation_wall_joints.asset')
    names = {n.val('name') for n in parse(effective(includes).read_text('utf-8'))}
    heights = {}
    seams = 0
    for e in topology['connections']:
        previous = data['pillars'][str(e['a'])]
        for tile in e['tiles']:
            start, end = data['tiles'][str(tile['id'])]
            assert start == previous, tile['id']
            previous = end
            for reverse in (False, True):
                a, b = (end, start) if reverse else (start, end)
                angle = float(f'{rotation(e, reverse):.5f}')
                heights[(str(tile['id']), angle)] = (a, b, tile['fraction'])
        assert previous == data['pillars'][str(e['b'])], e['id']
        seams += len(e['tiles']) - 1
    buckets, ranges = layout
    pillar = 'APDC_wall_joint_pillar_entity'
    old_rows = list(SPAWN.finditer(before))
    new_rows = list(SPAWN.finditer(after))
    old_walls = [m for m in old_rows if m[1] != pillar]
    new_walls = [m for m in new_rows if m[1] != pillar]
    new_pillars = {m[2]: m for m in new_rows if m[1] == pillar}
    assert len(new_pillars) == len(topology['provinces'])
    for pid, d in topology['provinces'].items():
        row = new_pillars[str(11000000+int(pid))]
        assert (float(row[3]), float(row[4]), float(row[5] or 0), row[6], float(row[7]), row[8]) == (
            round(d['x'], 5), round(d['z'], 5), 0, 'APDC_wall_actor_yaw', joints.scale(data['pillars'][pid]), '700')
    expected_turns = [(pid, mask, f'{rotation({"rotation": angle},True):.5f}')
                      for pid, d in topology['provinces'].items() for mask, angle in d['angles'].items()]
    actual_turns = re.findall(r'check_variable = \{ APDC_wall_pmask_(\d+) = (\d+) \} \}\s*set_temp_variable = \{ APDC_wall_actor_yaw = (\S+) \}', after)
    assert actual_turns == expected_turns
    length_error = 0.
    for old, new in zip(old_walls, new_walls, strict=True):
        oe, oi, ox, oy, oz, ora, oscale, omin = old.groups()
        ne, ni, nx, ny, nz, nra, nscale, nmin = new.groups()
        assert (oi, float(ox), float(oy), float(oz or 0), float(ora), omin) == (
            ni, float(nx), float(ny), float(nz or 0), float(nra), nmin), ni
        assert ne in names
        a, b, fraction = heights[(ni, float(nra))]
        literal=joints.packed_wall(a,b,fraction,layout)
        assert (ne,float(nscale)) == (literal[0],round(literal[1],5)), ni
        # The shipped create_entity reader uses CScopedVariable fixed point.
        fixed = round(float(nscale)*100000)
        for scale in (np.float32(fixed/100000), np.float32(fixed)*np.float32(.00001)):
            if fraction==1:
                pair=int(np.floor((scale-np.float32(1))*np.float32(8192)+np.float32(.5)))
                assert divmod(pair,256)==(a,b), ni
                continue
            remainder=int(ne.removeprefix('APDC_wall_joint_tail_').removesuffix('_entity'))
            low,first,levels=ranges[remainder]
            packed=(scale-np.float32(1))*np.float32(joints.TAIL_DIVISOR)
            slot=int(np.floor(packed))
            index,quotient=divmod(slot,levels)
            assert index+low==a and (quotient+first)*buckets+remainder==b-a,ni
            clipped=min(1.,max(.00001,float((packed-np.float32(slot)-np.float32(.01))/np.float32(.98))))
            length_error=max(length_error,abs(clipped-fraction)*geo.LENGTH)
    assert len(old_rows) == before.count('create_entity = ') and len(new_rows) == after.count('create_entity = ')
    assert length_error < .00076
    assert re.findall(r'destroy_entity = (\d+)', before) == re.findall(r'destroy_entity = (\d+)', after)
    # The public refresh, restoration and province-modifier code below edge dispatch stays byte-exact.
    suffix = 'APDC_wall_models_refresh_all = '
    assert before[before.index(suffix):] == after[after.index(suffix):]
    marker = '# APDC_ISOLATION_WALL_BEGIN'
    assert (ROOT / SHADER).read_text('utf-8').split(marker)[0] == effective(SHADER).read_text('utf-8').split(marker)[0]

    codec = pdx()
    old_wall=next(p for p in (ROOT / WALL_DIR).glob('*.mesh') if 'pillar' not in p.stem)
    reference=codec.read_meshfile(str(old_wall))
    for name in meshes:
        model = codec.read_meshfile(str(effective(WALL_DIR / name)))
        if '_pillar' in name:
            assert sha(ROOT / WALL_DIR / name) == sha(effective(WALL_DIR / name))
        else:
            for old, new in zip(reference.iter('mesh'), model.iter('mesh'), strict=True):
                assert {k: v for k, v in old.attrib.items() if k != 'u1'} == {k: v for k, v in new.attrib.items() if k != 'u1'}
                assert next(old.iter('material')).attrib == next(new.iter('material')).attrib
    return {'mesh_count': len(meshes), 'meshes_removed': len(obsolete),
            'mesh_before_bytes': sum(p.stat().st_size for p in (ROOT / WALL_DIR).glob('*.mesh')),
            'mesh_after_bytes': sum(effective(WALL_DIR / p).stat().st_size for p in meshes),
            'wall_segments_checked': len(new_walls), 'pillar_directions_checked': len(actual_turns),
            'create_before_count': len(old_rows), 'create_after_count': len(new_rows), 'max_length_error': length_error,
            'shared_seams_checked': seams,
            'script_before_bytes': (ROOT / WALL_SCRIPT).stat().st_size,
            'script_after_bytes': effective(WALL_SCRIPT).stat().st_size}


def install(stage, backup, changed, removed, report):
    files = {}
    for rel in sorted(changed | removed):
        live = ROOT / rel
        assert live.resolve().is_relative_to(ROOT.resolve()), live
        if live.is_file():
            saved = backup / 'original' / rel
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(live, saved)
        files[rel.as_posix()] = {'before': sha(live) if live.is_file() else None,
                                'after': sha(stage / rel) if rel in changed else None}
    (backup / 'manifest.json').write_text(json.dumps({'files': files, **report}, indent=2), 'utf-8')
    applied = []
    try:
        for rel in sorted(changed):
            (stage / rel).replace(ROOT / rel)
            applied.append(rel)
        for rel in sorted(removed):
            (ROOT / rel).unlink()
            applied.append(rel)
        for filename, hashes in files.items():
            path = ROOT / filename
            assert (sha(path) if path.exists() else None) == hashes['after'], filename
    except BaseException:
        for rel in reversed(applied):
            saved = backup / 'original' / rel
            if saved.exists():
                shutil.copy2(saved, ROOT / rel)
            else:
                (ROOT / rel).unlink()
        raise
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', 'utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--walls-only', action='store_true', help='Restage the wall optimization for the installed topology')
    args = parser.parse_args()
    backup = ROOT.parent / '.codex_backups/APDC' / (datetime.now().strftime('%Y%m%d-%H%M%S') + '-startup-assets')
    backup.mkdir(parents=True)
    stage = backup / 'stage'
    models, removed, wall_report = prepare_wall(stage, backup / 'wall-build')
    if args.walls_only:
        assert REPORT.is_file(), 'Install the full optimization first'
        prior=json.loads(REPORT.read_text('utf-8'))
        pie,loading=[],[]
        pie_report,loading_report=prior['pie'],prior['loading']
        report={'original_backup':prior.get('original_backup',prior['backup'])}
        for old in ('mesh_before_bytes','script_before_bytes','create_before_count'):
            if old in prior['wall']:
                wall_report[old]=prior['wall'][old]
    else:
        pie,pie_report=prepare_pie(stage)
        loading,loading_report=prepare_loading(stage)
        report={}
    report.update(backup=str(backup),pie=pie_report,wall=wall_report,loading=loading_report)
    changed = set(pie) | models | set(loading)
    if args.apply and (changed or removed):
        install(stage, backup, changed, removed, report)
    print(json.dumps({**report, 'loading': {k: v for k, v in loading_report.items() if k != 'quality'}}, ensure_ascii=False))


if __name__ == '__main__':
    main()
