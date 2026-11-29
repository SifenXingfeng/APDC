"""Pack sampled BC3 state-mask blocks into shared, one-mip DDS pages."""
from dataclasses import dataclass
from datetime import datetime
from hashlib import file_digest
from pathlib import Path
import argparse
import json
import math
import re
import shutil
import struct
import tempfile

import pollution_clouds as clouds

ROOT = clouds.ROOT
MODEL = Path('gfx/models/APDC_pollution_clouds')
LAYOUT = clouds.ASSETS / 'mask_atlas.json'
REPORT = ROOT / 'docs/pollution/20261123-cloud-mask-atlas'
PAGE_WIDTH = 2048
PAGE_HEIGHT_LIMIT = 4096


@dataclass
class Mask:
    state: str
    path: Path
    width: int
    height: int
    crop: tuple[int, int, int, int]

    @property
    def size(self):
        left, top, right, bottom = self.crop
        return right - left, bottom - top


def dds_data(path):
    data = path.read_bytes()
    assert data[:4] == b'DDS ' and data[84:88] == b'DXT5', path
    height, width, _, _, mips = struct.unpack_from('<5I', data, 12)
    assert width % 4 == height % 4 == 0 and mips <= 1, path
    assert len(data) == 128 + width * height, path
    return width, height, data


def sample_crop(samples, size):
    low, high = min(samples) * size, max(samples) * size
    # Include both bilinear taps and copy complete compressed blocks. Every
    # source quad was built with its own two-texel border inside the old mask.
    assert low >= .5 and high <= size - .5
    left = math.floor((low - .5001) / 4) * 4
    right = math.ceil((high + .5001) / 4) * 4
    assert low >= left + .5 and high <= right - .5
    return left, right


def read_masks(source, codec):
    masks = []
    for path in source.glob('APDC_cloud_mask_*.dds'):
        match = re.fullmatch(r'APDC_cloud_mask_(\d+)\.dds', path.name)
        if not match:
            continue
        state = match[1]
        width, height, _ = dds_data(path)
        tree = codec.read_meshfile(str(source / f'APDC_cloud_{state}.mesh'))
        mesh = next(tree.iter('mesh'))
        assert next(mesh.iter('material')).attrib['spec'] == [path.name]
        uvs = mesh.attrib['u0']
        left, right = sample_crop(uvs[::2], width)
        top, bottom = sample_crop(uvs[1::2], height)
        masks.append(Mask(state, path, width, height, (left, top, right, bottom)))
    return masks


def pack_shelves(masks):
    shelves = []
    for mask in sorted(masks, key=lambda m: (-m.size[1], -m.size[0], int(m.state))):
        width, height = mask.size
        assert width <= PAGE_WIDTH and height <= PAGE_HEIGHT_LIMIT
        shelf = next((s for s in shelves if s['height'] >= height and s['used'] + width <= PAGE_WIDTH), None)
        if shelf is None:
            shelf = {'height': height, 'used': 0, 'tiles': []}
            shelves.append(shelf)
        shelf['tiles'].append((mask, shelf['used']))
        shelf['used'] += width
    pages = []
    for shelf in shelves:
        page = next((p for p in pages if p['height'] + shelf['height'] <= PAGE_HEIGHT_LIMIT), None)
        if page is None:
            page = {'height': 0, 'tiles': []}
            pages.append(page)
        page['tiles'].extend((mask, x, page['height']) for mask, x in shelf['tiles'])
        page['height'] += shelf['height']
    return pages


def block_rows(data, stride, left, top, width, height):
    payload = memoryview(data)[128:]
    row_bytes = width // 4 * 16
    for row in range(top // 4, (top + height) // 4):
        offset = (row * (stride // 4) + left // 4) * 16
        yield payload[offset:offset + row_bytes]


def pack(source, destination, states):
    """Stage and verify all pages and meshes before changing live files."""
    from PIL import Image

    codec = clouds.pdx()
    masks = read_masks(source, codec)
    assert {m.state for m in masks} == states, 'Expected one raw mask for every requested state'
    initial = json.loads((ROOT / 'tools/assets/pollution/initial_states.json').read_text('utf8'))
    by_group = {'opening': [], 'other': []}
    for mask in masks:
        by_group['opening' if initial[mask.state]['level'] > 0 else 'other'].append(mask)
    destination.mkdir(parents=True, exist_ok=True)
    layout = {'codec': 'DXT5', 'mip_levels': 1, 'pages': [], 'states': {},
              'old_payload_bytes': sum(m.width * m.height for m in masks)}
    max_error = 0.0
    for group, members in by_group.items():
        for index, page in enumerate(pack_shelves(members), 1):
            name = f'APDC_cloud_masks_{group}_{index}.dds'
            height = page['height']
            pixels = bytearray(PAGE_WIDTH * height)
            for mask, x, y in page['tiles']:
                _, _, data = dds_data(mask.path)
                width, high = mask.size
                for row, block in enumerate(block_rows(data, mask.width, *mask.crop[:2], width, high)):
                    offset = ((y // 4 + row) * (PAGE_WIDTH // 4) + x // 4) * 16
                    pixels[offset:offset + len(block)] = block
            header = bytearray(data[:128])
            struct.pack_into('<3I', header, 12, height, PAGE_WIDTH, len(pixels))
            atlas = destination / name
            atlas.write_bytes(header + pixels)
            with Image.open(atlas) as image:
                assert image.size == (PAGE_WIDTH, height)
                decoded = image.convert('RGBA')
            layout['pages'].append({'file': name, 'group': group, 'size': [PAGE_WIDTH, height],
                                    'tiles': len(page['tiles']), 'payload_bytes': len(pixels)})
            for mask, x, y in page['tiles']:
                mesh_name = f'APDC_cloud_{mask.state}.mesh'
                tree = codec.read_meshfile(str(source / mesh_name))
                mesh = next(tree.iter('mesh'))
                material = next(mesh.iter('material'))
                left, top, right, bottom = mask.crop
                width, high = mask.size
                original = mesh.attrib['u0']
                new_uv = [(u * mask.width - left + x) / PAGE_WIDTH if i % 2 == 0
                          else (u * mask.height - top + y) / height for i, u in enumerate(original)]
                mesh.set('u0', new_uv)
                material.set('spec', [name])
                output = destination / mesh_name
                codec.write_meshfile(str(output), tree)
                check = next(codec.read_meshfile(str(output)).iter('mesh'))
                assert {k: v for k, v in check.attrib.items() if k != 'u0'} == {
                    k: v for k, v in mesh.attrib.items() if k != 'u0'}
                assert next(check.iter('material')).attrib == material.attrib
                assert next(check.iter('aabb')).attrib == next(mesh.iter('aabb')).attrib
                for i, (old, new) in enumerate(zip(original, check.attrib['u0'], strict=True)):
                    error = abs(old * mask.width - left + x - new * PAGE_WIDTH) if i % 2 == 0 else abs(
                        old * mask.height - top + y - new * height)
                    max_error = max(max_error, error)
                # Verify every decoded texel any quad can sample, including
                # its outer feather and the neighboring bilinear taps.
                with Image.open(mask.path) as image:
                    assert decoded.crop((x, y, x + width, y + high)).tobytes() == image.convert('RGBA').crop(mask.crop).tobytes()
                layout['states'][mask.state] = {'page': name, 'xy': [x, y], 'source_crop': list(mask.crop)}
    assert max_error < .00025, max_error
    layout['max_uv_error_texels'] = max_error
    layout['new_payload_bytes'] = sum(page['payload_bytes'] for page in layout['pages'])
    layout['verified_state_samples'] = len(masks)
    return layout


def pack_stage(stage, states):
    directory = stage / MODEL
    if not list(directory.glob('APDC_cloud_mask_[0-9]*.dds')):
        return
    with tempfile.TemporaryDirectory(dir=stage) as temporary:
        prepared = Path(temporary)
        layout = pack(directory, prepared, states)
        for path in prepared.iterdir():
            path.replace(directory / path.name)
        for path in directory.glob('APDC_cloud_mask_[0-9]*.dds'):
            path.unlink()
        for path in directory.glob('APDC_cloud_masks_*.dds'):
            if path.name not in {p['file'] for p in layout['pages']}:
                path.unlink()
    clouds.dump(stage / 'tools/assets/pollution_clouds/mask_atlas.json', layout)


def check(directory, layout):
    assert not list(directory.glob('APDC_cloud_mask_[0-9]*.dds'))
    assert {p.name for p in directory.glob('APDC_cloud_masks_*.dds')} == {p['file'] for p in layout['pages']}
    codec = clouds.pdx()
    for state, row in layout['states'].items():
        mesh = next(codec.read_meshfile(str(directory / f'APDC_cloud_{state}.mesh')).iter('mesh'))
        assert next(mesh.iter('material')).attrib['spec'] == [row['page']]
    for page in layout['pages']:
        width, height, _ = dds_data(directory / page['file'])
        assert [width, height] == page['size']


def sha(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def apply():
    live = ROOT / MODEL
    states = set(json.loads((clouds.ASSETS / 'surfaces.json').read_text('utf8')))
    backups = ROOT.parent / '.codex_backups/APDC'
    backup = backups / (datetime.now().strftime('%Y%m%d-%H%M%S') + '-cloud-mask-atlas')
    backup.mkdir(parents=True)
    prepared = backup / 'prepared'
    layout = pack(live, prepared, states)
    check(prepared, layout)
    originals = [*live.glob('APDC_cloud_mask_[0-9]*.dds'),
                 *(live / f'APDC_cloud_{state}.mesh' for state in states)]
    changes = {}
    for path in originals:
        relative = path.relative_to(ROOT)
        saved = backup / 'original' / relative
        saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, saved)
        changes[relative.as_posix()] = {'before': sha(saved)}
    assert len(originals) == 2 * len(states)
    for path in prepared.iterdir():
        target = live / path.name
        path.replace(target)
        changes.setdefault(target.relative_to(ROOT).as_posix(), {'before': None})['after'] = sha(target)
    for path in live.glob('APDC_cloud_mask_[0-9]*.dds'):
        relative = path.relative_to(ROOT).as_posix()
        assert changes[relative]['before'] == sha(path)
        path.unlink()
        changes[relative]['after'] = None
    clouds.dump(LAYOUT, layout)
    clouds.dump(REPORT / 'changes.json', changes)
    clouds.text(REPORT / 'backup-path.txt', str(backup) + '\n')
    return layout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    needs_packing = any((ROOT / MODEL).glob('APDC_cloud_mask_[0-9]*.dds'))
    layout = apply() if args.apply and needs_packing else json.loads(LAYOUT.read_text('utf8'))
    check(ROOT / MODEL, layout)
    print(json.dumps({k: v for k, v in layout.items() if k != 'states'}))


if __name__ == '__main__':
    main()
