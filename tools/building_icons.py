"""Import approved 46 by 46 icons without regenerating building gameplay or models."""

import argparse
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from PIL import Image

from shared_buildings import (
    BASE_FRAME, BUILDINGS, BUILDING_FRAMES, GFX, GRID_ICON_FRAMES, ICON_FRAMES,
    ICON_SOURCE, PRIVATE_ICON_FRAMES, ROOT, STRIP,
)
from cw import parse, patches


BUILDING_GFX = Path('gfx/interface/buildings')
BASE = BUILDING_GFX / 'APDC_building_icon_strip.dds'
WALL = BUILDING_GFX / 'APDC_wall_building_icon_strip.dds'
PANEL = Path('tools/assets/state_panel')
ARCHIVED_STRIP = PANEL / BASE.with_suffix('.png')
CONVERSION = Path('gfx/interface/convert_ic_button.dds')
PRIVATE = Path('common/buildings/APDC_economy_buildings.txt')
STRIPS = {BASE: 32, WALL: BASE_FRAME, Path(STRIP): ICON_FRAMES}
SIDE = 46
NATIVE = {
    'stronghold_network': ('要塞群', 23, ICON_SOURCE / 'stronghold_network.png'),
    'APDC_purification_tower': ('净化塔', 32, ROOT / 'tools/assets/purification_tower/icon.png'),
    'APDC_isolation_wall': ('隔离墙', 33, ROOT / 'tools/assets/isolation_wall/icon.png'),
    'energy_infrastructure': ('强化电网', GRID_ICON_FRAMES['energy_infrastructure'], ICON_SOURCE / 'energy_infrastructure.png'),
    'industrial_infrastructure': ('大容量电网', GRID_ICON_FRAMES['industrial_infrastructure'], ICON_SOURCE / 'industrial_infrastructure.png'),
}


def serialize(image, format):
    output = BytesIO()
    image.save(output, format=format)
    data = output.getvalue()
    with Image.open(BytesIO(data)) as decoded:
        assert decoded.size == image.size and decoded.convert('RGBA').tobytes() == image.tobytes()
    return data


def replace_frames(path, count, icons):
    with Image.open(ROOT / path) as source:
        original = source.convert('RGBA')
    assert original.height == SIDE and original.width % SIDE == 0
    assert original.width <= count*SIDE
    result = Image.new('RGBA', (count*SIDE, SIDE))
    result.paste(original)
    for frame in range(1, count+1):
        left = (frame-1)*SIDE
        box = (left, 0, left+SIDE, SIDE)
        if frame in icons:
            result.paste(icons[frame], (left, 0))
            assert result.crop(box).tobytes() == icons[frame].tobytes()
        else:
            assert left < original.width and result.crop(box).tobytes() == original.crop(box).tobytes(), (path, frame)
    return result


def collect(source):
    entries = {
        **NATIVE,
        **{b.key: (b.name, BUILDING_FRAMES[b.key], ICON_SOURCE / (b.key + '.png')) for b in BUILDINGS},
        'APDC_eco_private_civ': ('私营民工', PRIVATE_ICON_FRAMES['civ'], ICON_SOURCE / 'APDC_eco_private_civ.png'),
        'APDC_eco_private_mil': ('私营军工', PRIVATE_ICON_FRAMES['mil'], ICON_SOURCE / 'APDC_eco_private_mil.png'),
        'factory_conversion': ('工厂转换', None, ICON_SOURCE / 'factory_conversion.png'),
    }
    files, icons, report = {}, {}, {}
    for key, (label, frame, archive) in entries.items():
        path = source / (label + '.png') if source else archive
        data = path.read_bytes()
        with Image.open(BytesIO(data)) as image:
            assert image.size == (SIDE, SIDE) and image.mode == 'RGBA', path
            icons[key] = image.copy()
        files[archive.relative_to(ROOT)] = data
        report[key] = {'name': label, 'frame': frame, 'source_sha256': sha256(data).hexdigest()}
    return files, icons, report


def plan(source):
    pending, icons, report = collect(source)
    frames = {entry['frame']: icons[key] for key, entry in report.items() if entry['frame'] is not None}
    assert len(frames) == len(icons)-1 and max(frames) == ICON_FRAMES
    art = {path: replace_frames(path, count, frames) for path, count in STRIPS.items()}
    for small, large in ((BASE, WALL), (WALL, Path(STRIP))):
        box = (0, 0, art[small].width, SIDE)
        assert art[small].tobytes() == art[large].crop(box).tobytes()
    pending.update({path: serialize(image, 'DDS') for path, image in art.items()})
    pending[ARCHIVED_STRIP] = serialize(art[BASE], 'PNG')
    for key in ('APDC_purification_tower', 'APDC_isolation_wall'):
        pending[BUILDING_GFX / (key + '_icon.dds')] = serialize(icons[key], 'DDS')
    pending[CONVERSION] = serialize(icons['factory_conversion'], 'DDS')

    manifest_path = PANEL / 'manifest.json'
    manifest = json.loads((ROOT / manifest_path).read_text('utf-8'))
    entry = next(row for row in manifest['assets'] if row['target'] == BASE.as_posix())
    entry['png_sha256'] = sha256(pending[ARCHIVED_STRIP]).hexdigest()
    entry['source_png'] = 'Approved state panel strip with updated stronghold (frame 23) and purification tower (frame 32)'
    pending[manifest_path] = (json.dumps(manifest, ensure_ascii=False, indent=2)+'\n').encode('utf-8')

    definition_files = ('00_buildings', 'APDC_purification_tower', 'APDC_isolation_wall', 'APDC_shared_buildings')
    definitions = {node.key: node for name in definition_files
                   for group in parse((ROOT / f'common/buildings/{name}.txt').read_text('utf-8-sig'))
                   if group.key == 'buildings' for node in group.children}
    for key in (*NATIVE, *(b.key for b in BUILDINGS)):
        assert int(definitions[key].val('icon_frame')) == report[key]['frame'], key
    reserved = set(PRIVATE_ICON_FRAMES.values())
    assert all(node.val('icon_frame') is None or int(node.val('icon_frame')) not in reserved
               for node in definitions.values())

    private = (ROOT / PRIVATE).read_bytes().decode('utf-8')
    private_nodes = parse(private)[0]
    edits = []
    for kind, frame in PRIVATE_ICON_FRAMES.items():
        node = private_nodes.get('APDC_eco_private_'+kind)
        assert node.val('is_buildable') == 'no'
        field = node.get('icon_frame')
        edits.append((field.value_start, field.value_end, str(frame)))
    pending[PRIVATE] = patches(private, edits).encode('utf-8')

    gfx = (ROOT / GFX).read_bytes().decode('utf-8')
    sprite = next(node for node in parse(gfx)[0].children if node.val('name') == 'GFX_buildings_strip')
    assert (sprite.val('textureFile') or sprite.val('texturefile')) == STRIP
    field = sprite.get('noOfFrames')
    with Image.open(ROOT/STRIP) as current:
        assert int(field.value)*SIDE == current.width
    assert art[Path(STRIP)].width == ICON_FRAMES*SIDE
    pending[Path(GFX)] = patches(gfx, [(field.value_start, field.value_end, str(ICON_FRAMES))]).encode('utf-8')
    return pending, report


def apply(pending, icons):
    old = {rel: (ROOT/rel).read_bytes() if (ROOT/rel).is_file() else None for rel in pending}
    changed = {rel: data for rel, data in pending.items() if data != old[rel]}
    if not changed:
        return None
    backup = ROOT.parent / '.codex_backups/APDC' / (datetime.now().strftime('%Y%m%d-%H%M%S')+'-building-icons')
    backup.mkdir(parents=True)
    files = {}
    for rel, data in changed.items():
        assert (ROOT/rel).resolve().is_relative_to(ROOT.resolve()), rel
        stage = backup / 'stage' / rel
        stage.parent.mkdir(parents=True, exist_ok=True)
        stage.write_bytes(data)
        before = old[rel]
        if before is not None:
            saved = backup / 'original' / rel
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_bytes(before)
        files[rel.as_posix()] = {'before': sha256(before).hexdigest() if before is not None else None,
                                'after': sha256(data).hexdigest()}
    (backup/'manifest.json').write_text(json.dumps({'icons': icons, 'files': files}, ensure_ascii=False, indent=2)+'\n', 'utf-8')
    installed = []
    try:
        for rel in changed:
            live = ROOT/rel
            assert (live.read_bytes() if live.is_file() else None) == old[rel], rel
            live.parent.mkdir(parents=True, exist_ok=True)
            (backup/'stage'/rel).replace(live)
            installed.append(rel)
        assert all((ROOT/rel).read_bytes() == data for rel, data in changed.items())
    except BaseException:
        for rel in reversed(installed):
            live = ROOT/rel
            if old[rel] is None:
                live.unlink()
            else:
                live.write_bytes(old[rel])
        raise
    return backup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, help='Directory containing all named building and conversion PNG files')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    pending, icons = plan(args.source)
    if args.apply:
        backup = apply(pending, icons)
    else:
        backup = None
    changed = [rel.as_posix() for rel, data in pending.items() if not (ROOT/rel).is_file() or (ROOT/rel).read_bytes() != data]
    if not args.source or args.apply:
        assert not changed, changed
    print(json.dumps({'icons': len(icons), 'building_frames': ICON_FRAMES, 'pending_changes': changed,
                      'backup': str(backup) if backup else None}, ensure_ascii=False))


if __name__ == '__main__':
    main()
