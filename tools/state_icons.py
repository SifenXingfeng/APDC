"""Import and verify the approved state-panel icons without changing their pixels."""

import argparse
from io import BytesIO
from pathlib import Path
import re

from PIL import Image

from state_category_modifiers import CATEGORY_IDS, ROOT


ARCHIVE = Path('tools/assets/state_icons')
TEXTURES = Path('gfx/interface/APDC_state_icons')
SIZE = (64, 64)
STATUS = ('白区', '绿区', '黄区', '红区', '黑区')
CATEGORIES = {
    'wasteland': '荒漠', 'enclave': '飞地', 'tiny_island': '极小岛屿',
    'pastoral': '牧区', 'small_island': '小岛', 'rural': '乡村地区',
    'large_island': '大型岛屿', 'town': '发达乡村地区', 'large_town': '稀疏城镇地区',
    'city': '城镇地区', 'large_city': '密集城镇地区', 'metropolis': '大城市地区',
    'megalopolis': '大都市地区',
}
STATUS_TEXTURE = TEXTURES / 'status.dds'
STATUS_SPRITE = ('spriteType = { name = "GFX_APDC_pollution_status" '
                 f'texturefile = "{STATUS_TEXTURE.as_posix()}" noOfFrames = {len(STATUS)} }}')
STATUS_FRAME = '        pollution_status = { frame = APDC_pollution_status }'


def texture(group, key):
    return (TEXTURES / f'{group}_{key}.dds').as_posix()


def dds(image):
    output = BytesIO()
    image.save(output, format='DDS')
    data = output.getvalue()
    with Image.open(BytesIO(data)) as decoded:
        if decoded.size != image.size or decoded.convert('RGBA').tobytes() != image.tobytes():
            raise ValueError('DDS encoding changed the source pixels')
    return data


def read_icon(path):
    data = path.read_bytes()
    with Image.open(BytesIO(data)) as source:
        if source.format != 'PNG' or source.size != SIZE:
            raise ValueError(f'Expected a 64×64 PNG: {path}')
        return data, source.convert('RGBA')


def icon_files(source_folder=None, auto_icon=None, auto_overlay=None):
    from state_specialization import LABELS, MODES

    if CATEGORIES.keys() != CATEGORY_IDS.keys():
        raise ValueError('Every state category needs its own source icon')
    specializations = {key: LABELS[key][0] for key in MODES if key != 'auto'}
    groups = (
        ('地区状态', 'status', dict(enumerate(STATUS, 1))),
        ('州类别', 'category', CATEGORIES),
        ('特化', 'specialization', specializations),
    )
    files = {}
    status_strip = Image.new('RGBA', (SIZE[0] * len(STATUS), SIZE[1]))
    for folder, group, labels in groups:
        for key, title in labels.items():
            archived = ARCHIVE / group / f'{key}.png'
            path = source_folder / folder / f'{title}.png' if source_folder else ROOT / archived
            data, image = read_icon(path)
            if source_folder:
                files[archived.as_posix()] = data
            if group == 'status':
                status_strip.paste(image, ((key - 1) * SIZE[0], 0))
            else:
                files[texture(group, key)] = dds(image)
    files[STATUS_TEXTURE.as_posix()] = dds(status_strip)
    for key, source in (('auto', auto_icon), ('auto_overlay', auto_overlay)):
        archived = ARCHIVE / 'specialization' / f'{key}.png'
        data, image = read_icon(source if source else ROOT / archived)
        if source:
            files[archived.as_posix()] = data
        files[texture('specialization', key)] = dds(image)
    return files


def show_status_above_black_art(gui):
    # The black zone overlay reaches into the icon's 64×64 box.
    gui = gui.replace('# This image is deliberately last, above every other pollution graphic and label.',
                      '# The black artwork covers the normal bar and labels.')
    icon = re.search(r'^    iconType = \{ name = "pollution_status"[^\n]+\n', gui, re.M)
    if not icon:
        raise ValueError('No pollution status control')
    gui = gui[:icon.start()] + gui[icon.end():]
    hitbox = re.search(r'^    iconType = \{ name = "pollution_black_hitbox"[^\n]+\n', gui, re.M)
    if not hitbox:
        raise ValueError('No black-zone tooltip hitbox')
    return gui[:hitbox.end()] + icon[0] + gui[hitbox.end():]


def pollution_links():
    gfx_path = 'interface/APDC_pollution.gfx'
    gui_path = 'interface/APDC_pollution.gui'
    scripted_path = 'common/scripted_guis/APDC_pollution.txt'
    gfx = (ROOT / gfx_path).read_text(encoding='utf-8-sig')
    gui = (ROOT / gui_path).read_text(encoding='utf-8-sig')
    scripted = (ROOT / scripted_path).read_text(encoding='utf-8-sig')
    gfx, found = re.subn(r'^spriteType = \{ name = "GFX_APDC_pollution_status"[^\n]+$', STATUS_SPRITE, gfx, flags=re.M)
    if found != 1 or scripted.count('    properties = {\n') != 1:
        raise ValueError('Unexpected pollution sprite or property layout')
    if STATUS_FRAME not in scripted:
        scripted = scripted.replace('    properties = {\n', f'    properties = {{\n{STATUS_FRAME}\n', 1)
    return {gfx_path: gfx, gui_path: show_status_above_black_art(gui), scripted_path: scripted}


def main():
    from shared_buildings import write_files
    from state_specialization import ui as specialization_ui
    from state_upgrades import ui as category_ui
    from cw import parse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--import-art', type=Path)
    parser.add_argument('--auto-icon', type=Path)
    parser.add_argument('--auto-overlay', type=Path)
    args = parser.parse_args()
    files = icon_files(args.import_art, args.auto_icon, args.auto_overlay) | pollution_links()
    for ui in (category_ui, specialization_ui):
        files.update({path.as_posix(): content for path, content in ui().items()})
    for path, content in files.items():
        if isinstance(content, str):
            parse(content)
            files[path] = content.encode('utf-8')
    if args.apply:
        write_files(files)
    changed = [path for path, data in files.items() if not (ROOT / path).is_file() or (ROOT / path).read_bytes() != data]
    if changed:
        parser.error('Out-of-date state icons: ' + ', '.join(changed))
    print('27 lossless state-panel assets: 5 statuses, 13 categories, 7 specializations, automatic icon and overlay.')


if __name__ == '__main__':
    main()
