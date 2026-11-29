"""Export effective state/province panel artwork as lossless PNGs; no game edits."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/unit_overhaul'))
from cw import parse, walk

RASTER = {'.dds', '.tga', '.png', '.bmp', '.jpg', '.jpeg'}
STATE_KEYS = {
    'state_resources_factor', 'local_factories', 'local_factory_sabotage',
    'local_building_slots_factor', 'local_building_slots',
    'army_speed_factor_for_controller', 'local_supplies_for_controller',
    'disable_strategic_redeployment_for_controller', 'attrition_for_controller',
    'recruitable_population_factor', 'local_non_core_manpower',
}
LABELS = {
    'ww_stateview_bg': '主面板背景',
    'ww_building_standing_entry_stateview': '独立建筑槽底板',
    'build_slot_bg': '共享建筑槽底板',
    'building_status_overlay': '建筑状态覆盖层',
    'APDC_building_icon_strip': '当前建筑图标整条_含净化塔',
    'building_icon_strip': '原版建筑图标整条',
    'APDC_purification_tower_icon': '净化塔单独图标',
    'province_landmark_bg': '地标与特殊建筑底板',
    'building_damage_bar': '建筑损坏条前景',
    'building_damage_bar_bg': '建筑损坏条背景',
    'province_landmark_damage_bar': '特殊建筑损坏条前景',
    'province_landmark_damage_bar_bg': '特殊建筑损坏条背景',
    'population_icon': '人口图标',
    'resistance_icon': '抵抗图标',
    'compliance_icon': '顺从图标',
    'victorypoint_stateview_bg': '胜利点与能源数值底板',
    'destroy_railway': '焦土按钮',
    'cancel_conversion_button': '拆除建筑按钮',
    'generic_text_bg_48': '建筑等级数值底板',
}


def norm(value):
    return re.sub('/+', '/', value.replace('\\', '/')).lstrip('/')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def scalar(node, key, default=None):
    child = next((c for c in node.children if c.key.lower() == key.lower()), None)
    return child.value.strip('"') if child and child.value is not None else default


def safe(value):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', value).rstrip('. ')


class Files:
    def __init__(self, game, documents, vanilla=False):
        self.game = game
        self.documents = documents
        self.vanilla = vanilla
        self.layers = [('原版', game)]
        self.cache = {}
        self.parse_errors = []
        log = documents / 'logs/system.log'
        self.log = log.read_text('utf-8-sig', errors='replace') if log.exists() else ''
        active_dlc = set(re.findall(r'Active DLC: ([^\r\n]+)', self.log))
        dlc_load_path = documents / 'dlc_load.json'
        self.load = json.loads(dlc_load_path.read_text('utf-8-sig'))
        disabled = {norm(x).lower() for x in self.load.get('disabled_dlcs', [])}
        self.dlc = []
        for descriptor in sorted((game / 'dlc').rglob('*.dlc')):
            text = descriptor.read_text('utf-8-sig', errors='replace')
            names = re.findall(r'(?m)^\s*name\s*=\s*"([^"]+)"', text)
            name = names[0] if names else descriptor.parent.name
            if active_dlc and name not in active_dlc:
                continue
            if norm(str(descriptor.relative_to(game))).lower() in disabled:
                continue
            paths = re.findall(r'(?m)^\s*path\s*=\s*"([^"]+)"', text)
            folder = game / norm(paths[0]) if paths else descriptor.parent
            if folder.is_dir():
                self.layers.append(('DLC：' + name, folder))
                self.dlc.append(name)
        if vanilla:
            self.load = dict(self.load, enabled_mods=[])
            return
        mods = []
        for enabled in self.load.get('enabled_mods', []):
            descriptor = documents / norm(enabled)
            text = descriptor.read_text('utf-8-sig')
            name = re.search(r'(?m)^\s*name\s*=\s*"([^"]+)"', text).group(1)
            location = re.search(r'(?m)^\s*path\s*=\s*"([^"]+)"', text).group(1)
            folder = Path(location)
            if not folder.is_absolute():
                folder = documents / folder
            mods.append((name, folder.resolve()))
        logged = re.findall(r'Active Mod: ([^\r\n]+)', self.log)
        if set(logged) == {n for n, _ in mods}:
            mods.sort(key=lambda item: logged.index(item[0]))
        self.layers.extend(mods)
        if not any(folder.resolve() == ROOT for _, folder in mods):
            raise RuntimeError('APDC is not enabled at the current project path.')

    def files(self, folder, suffixes):
        key = folder, tuple(sorted(suffixes))
        if key not in self.cache:
            merged = {}
            for layer, root in self.layers:
                path = root / folder
                if path.is_dir():
                    for item in sorted(path.rglob('*')):
                        if item.is_file() and item.suffix.lower() in suffixes:
                            rel = item.relative_to(root).as_posix()
                            merged[rel.lower()] = (rel, layer, item)
            self.cache[key] = merged
        return list(self.cache[key].values())

    def resolve(self, relative):
        relative = norm(relative)
        for layer, root in reversed(self.layers):
            path = root / relative
            if path.is_file():
                return relative, layer, path
        return None

    def nodes(self, item):
        rel, _, path = item
        try:
            return parse(path.read_text('utf-8-sig', errors='replace'))
        except (ValueError, IndexError) as error:
            self.parse_errors.append({'file': rel, 'source': str(path), 'error': str(error)})
            return []


def collect(files, reference=None):
    sprites = {}
    duplicates = {}
    for item in sorted(files.files('interface', {'.gfx'}), key=lambda x: x[0].lower()):
        for node in walk(files.nodes(item)):
            name = scalar(node, 'name')
            if not name or not name.startswith('GFX_'):
                continue
            if name in sprites:
                duplicates.setdefault(name, []).append(str(sprites[name]['source'][2]))
            sprites[name] = {'node': node, 'source': item}

    panel = files.resolve('interface/countrystateview.gui')
    if panel is None:
        raise RuntimeError('Missing effective countrystateview.gui')
    reasons = {}

    def add(name, why):
        if name and name.startswith('GFX_'):
            reasons.setdefault(name, set()).add(why)

    def gui_refs(nodes, why):
        for node in walk(nodes):
            if node.key.lower() in {'spritetype', 'quadtexturesprite', 'background', 'foreground'} and node.value:
                add(node.value.strip('"'), why)

    gui_refs(files.nodes(panel), '地区面板直接引用')
    direct = set(reasons)
    if reference:
        for record in reference['assets']:
            for usage in record['sprites']:
                if usage['name'] in sprites:
                    add(usage['name'], '上一份项目素材的原版GFX对应')
    for name, entry in sprites.items():
        rel = entry['source'][0].lower()
        if rel == 'interface/countrystateview.gfx':
            add(name, '原版地区面板配套素材及动态地形图')
        if (name.startswith('GFX_div_templ_') or
                re.match(r'GFX_unit_.*_icon_medium(?:_white)?$', name) or
                name == 'GFX_division_icon_bg'):
            add(name, '驻军模板可选动态图标')

    for item in files.files('common/buildings', {'.txt'}):
        for node in walk(files.nodes(item)):
            if node.key.lower() == 'special_icon' and node.value:
                add(node.value.strip('"'), '建筑定义中的特殊图标')
    for item in files.files('common/dynamic_modifiers', {'.txt'}):
        for node in files.nodes(item):
            keys = {n.key for n in node.children}
            if keys & STATE_KEYS or any(k.startswith(('state_resource', 'state_production_speed_', 'state_repair_speed_')) for k in keys):
                add(scalar(node, 'icon'), '具有州级效果的动态地区修正：' + node.key)
    for item in files.files('common/strategic_locations', {'.txt'}):
        for node in walk(files.nodes(item)):
            if node.value and node.key.lower() in {'icon', 'gfx', 'picture'}:
                add(node.value.strip('"'), '战略地点图标')
    for item in files.files('common/resistance_compliance_modifiers', {'.txt'}):
        for node in walk(files.nodes(item)):
            if node.value and node.key.lower() in {'icon', 'small_icon', 'icon_small'}:
                add(node.value.strip('"').split(':')[0], '抵抗与顺从的派生图标')
    for item in files.files('interface', {'.gui'}):
        if item == panel:
            continue
        # State-panel children injected by scripted GUIs have a separate named window.
        # Keep the search small and only inspect actual state-panel declarations.
        text = item[2].read_text('utf-8-sig', errors='replace')
        if 'countrystateview' in text.lower():
            gui_refs(files.nodes(item), '包含地区面板扩展的界面文件：' + item[0])

    textures = {}
    missing_sprites = []
    missing_textures = []
    selected = []
    for name in sorted(reasons):
        entry = sprites.get(name)
        if entry is None:
            missing_sprites.append({'name': name, 'reasons': sorted(reasons[name])})
            continue
        node = entry['node']
        try:
            frames = int(scalar(node, 'noOfFrames', '1'))
        except ValueError:
            frames = 1
        fields = []
        for child in walk(node.children):
            if child.value is None:
                continue
            value = norm(child.value.strip('"'))
            if Path(value).suffix.lower() not in RASTER:
                continue
            resolved = files.resolve(value)
            # Native GUI definitions still name some old .tga assets whose
            # shipped/replaced physical texture is the same-stem .dds file.
            if resolved is None and Path(value).suffix.lower() == '.tga':
                resolved = files.resolve(str(Path(value).with_suffix('.dds')))
            if resolved is None:
                missing_textures.append({'sprite': name, 'texture': value, 'definition': str(entry['source'][2])})
                continue
            rel, layer, source = resolved
            record = textures.setdefault(rel.lower(), {'virtual_path': rel, 'layer': layer, 'source': str(source), 'sprites': [], 'reasons': set()})
            usage = {'name': name, 'field': child.key, 'requested_texture': value,
                     'frames': frames, 'type': node.key,
                     'vertical_frames': scalar(node, 'verticalFrames', 'no').lower() == 'yes',
                     'definition': str(entry['source'][2]), 'direct': name in direct}
            if usage not in record['sprites']:
                record['sprites'].append(usage)
            record['reasons'].update(reasons[name])
            fields.append(rel)
        selected.append({'sprite': name, 'textures': fields, 'reasons': sorted(reasons[name]), 'definition': str(entry['source'][2])})
    if reference:
        for record in reference['assets']:
            if record['virtual_path'].lower().startswith('gfx/flags/'):
                continue
            resolved = files.resolve(record['virtual_path'])
            if resolved:
                rel, layer, path = resolved
                textures.setdefault(rel.lower(), {'virtual_path': rel, 'layer': layer, 'source': str(path),
                                                   'sprites': [], 'reasons': {'上一份项目素材相同路径的原版文件'}})
    return {
        'panel': {'virtual_path': panel[0], 'layer': panel[1], 'source': str(panel[2]), 'sha256': digest(panel[2].read_bytes())},
        'textures': textures, 'sprites': selected, 'direct_sprites': sorted(direct),
        'dynamic_texture_bindings': {'GFX_mapicon_unit_flag_stripe': '由引擎指定当前国家的旗帜贴图；对应素材位于06_动态国旗'},
        'missing_sprites': missing_sprites, 'missing_textures': missing_textures,
        'sprite_overrides': {n: duplicates[n] + [str(sprites[n]['source'][2])] for n in reasons if n in duplicates},
    }


def category(record):
    path = record['virtual_path'].lower()
    names = ' '.join(s['name'].lower() for s in record['sprites'])
    if 'gfx/flags/' in path:
        return '06_动态国旗'
    if 'terrains/' in path or any(x in names for x in ('gfx_terrain_', 'weather_', 'temperature_', 'snow_', 'mud_icon', 'impassable')):
        return '04_地形与天气'
    if 'buildings/' in path or any(x in names for x in ('building_', 'buildings_', 'build_slot', 'damage_bar', 'landmark_')):
        return '02_建筑图标槽位与损坏条'
    if any(x in names for x in ('resistance', 'compliance', 'occupation_', 'population', 'resources_strip', 'modifiers_energy')):
        return '03_人口资源抵抗与顺从'
    if any(x in why for why in record['reasons'] for x in ('动态地区修正', '战略地点')) or 'state_modifiers/' in path:
        return '05_地区修正与战略地点'
    if any('驻军模板' in why for why in record['reasons']):
        return '07_驻军模板动态图标'
    return '01_面板背景按钮与边框'


def export(files, plan, output, include_flags):
    from PIL import Image
    if output.exists() and any(output.iterdir()):
        raise RuntimeError('Output directory must be new or empty: ' + str(output))
    output.mkdir(parents=True, exist_ok=True)
    textures = plan.pop('textures')
    if include_flags:
        for rel, layer, source in files.files('gfx/flags', RASTER):
            textures.setdefault(rel.lower(), {'virtual_path': rel, 'layer': layer, 'source': str(source),
                                              'sprites': [], 'reasons': {'国家归属、核心、宣称等动态旗帜：全部有效文件及尺寸版本'}})
    records = []
    used_names = set()
    split_records = []
    for key in sorted(textures):
        record = textures[key]
        source = Path(record['source'])
        data = source.read_bytes()
        with Image.open(io.BytesIO(data)) as original:
            rgba = original.convert('RGBA')
        stem = source.stem
        label = LABELS.get(stem, '')
        filename = safe((label + '_' if label else '') + stem) + '.png'
        group = category(record)
        if group == '06_动态国旗':
            flag_rel = Path(record['virtual_path']).relative_to('gfx/flags')
            destination = output / group / flag_rel.parent / filename
        else:
            destination = output / group / filename
        if str(destination).lower() in used_names:
            destination = destination.with_name(destination.stem + '_' + source.suffix[1:].lower() + '_' + digest(key.encode())[:6] + '.png')
        used_names.add(str(destination).lower())
        destination.parent.mkdir(parents=True, exist_ok=True)
        rgba.save(destination, format='PNG')
        with Image.open(destination) as check:
            if check.size != rgba.size or check.convert('RGBA').tobytes() != rgba.tobytes():
                raise RuntimeError('PNG pixel verification failed: ' + str(destination))
        if digest(source.read_bytes()) != digest(data):
            raise RuntimeError('Source changed during export: ' + str(source))
        record.update({'png': destination.relative_to(output).as_posix(), 'width': rgba.width, 'height': rgba.height,
                       'source_sha256': digest(data), 'rgba_sha256': digest(rgba.tobytes()),
                       'png_sha256': digest(destination.read_bytes()), 'pixel_verified': True})
        record['reasons'] = sorted(record['reasons'])
        formats = set()
        for usage in record['sprites']:
            count = usage['frames']
            vertical = usage['vertical_frames']
            if count <= 1 or (count, vertical) in formats:
                continue
            formats.add((count, vertical))
            extent = rgba.height if vertical else rgba.width
            if extent % count:
                usage['frame_split'] = '图像尺寸不能按帧数整除，仅保留完整原图'
                continue
            step = extent // count
            frame_dir = output / '08_图条逐帧拆分' / safe(usage['name'])
            frame_dir.mkdir(parents=True, exist_ok=True)
            for index in range(count):
                box = (0, index * step, rgba.width, (index + 1) * step) if vertical else (index * step, 0, (index + 1) * step, rgba.height)
                piece = rgba.crop(box)
                piece_path = frame_dir / f'{index + 1:03d}.png'
                piece.save(piece_path)
                with Image.open(piece_path) as check:
                    if check.convert('RGBA').tobytes() != piece.tobytes():
                        raise RuntimeError('Frame verification failed: ' + str(piece_path))
                split_records.append({'png': piece_path.relative_to(output).as_posix(), 'parent': record['png'],
                                      'sprite': usage['name'], 'frame': index + 1, 'box': box,
                                      'width': piece.width, 'height': piece.height, 'pixel_verified': True})
        records.append(record)
    plan.update({'created': datetime.now(timezone(timedelta(hours=8))).isoformat(), 'output': str(output),
                 'mode': 'vanilla' if files.vanilla else 'enabled_mods',
                 'layers': [{'name': name, 'path': str(root)} for name, root in files.layers],
                 'enabled_mods': files.load.get('enabled_mods', []), 'active_dlcs': files.dlc,
                 'parse_errors': files.parse_errors, 'assets': records, 'frames': split_records,
                 'source_images': len(records), 'split_frame_images': len(split_records),
                 'png_count': len(records) + len(split_records), 'all_pixels_verified': True,
                 'direct_reference_complete': not any(x['name'] in plan['direct_sprites'] for x in plan['missing_sprites'])
                 and not any(x['sprite'] in plan['direct_sprites'] for x in plan['missing_textures'])})
    (output / '素材清单.json').write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    with (output / '素材清单.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['PNG文件', '宽', '高', '用途', '游戏贴图路径', '实际来源', 'GFX名称及帧数', '像素核对'])
        for record in records:
            writer.writerow([record['png'], record['width'], record['height'], '；'.join(record['reasons']),
                             record['virtual_path'], record['source'],
                             '；'.join(s['name'] + ' / ' + str(s['frames']) + '帧' for s in record['sprites']), '通过'])
    main = next((r for r in records if any(s['name'] == 'GFX_ww_stateview_bg' for s in r['sprites'])), None)
    text = (
        ('原版地区／地块面板美术素材\n\n' if files.vanilla else 'APDC 当前地区／地块面板美术素材\n\n') +
        f'已导出 {len(records)} 张原始贴图 PNG，另拆分 {len(split_records)} 张图条帧。\n'
        f'主面板背景：{main["png"] if main else "见清单"}\n\n'
        '保留实际素材的原始尺寸、颜色与透明通道；每张 PNG 均与原文件解码后的 RGBA 像素逐字节核对。\n'
        + ('只从原版游戏及当前DLC目录取图，不读取任何模组的美术覆盖。\n' if files.vanilla else
           '按当前启用模组、最近实际运行日志与同路径覆盖关系选取素材，优先使用当前 APDC 已覆盖版本。\n') +
        '01 为面板背景、按钮、边框；02 为建筑图标、建筑槽与损坏条；03 为人口、资源、抵抗及顺从。\n'
        '04 为动态地形和天气；05 为地区修正与战略地点；06 为归属／核心／宣称可能使用的动态国旗及不同尺寸。\n'
        '07 为驻军模板动态图片；08 为明确声明多帧的图片拆分，帧号从 001 开始，与游戏帧号一致。\n'
        '原始完整图条仍保留在前面的目录中；替换游戏贴图时应依清单还原完整图条。\n'
        '部分按钮的悬浮变亮、按下变暗由引擎着色器生成，并不存在额外的独立贴图。\n'
        '动态目录包含面板可能切换到的内容，不表示所有图片同时显示在一个州。字体、地图3D模型及其材质不属于本次面板贴图。\n'
        'GFX_mapicon_unit_flag_stripe 由引擎动态指定国旗，没有单独的固定贴图，其旗帜素材已放入06_动态国旗。\n'
        '本次没有替换任何游戏美术，也没有启动游戏。\n'
    )
    if plan['direct_reference_complete']:
        text += f'\n地区面板直接引用的 {len(plan["direct_sprites"])} 个 GFX 定义均已找到实际贴图。\n'
    if plan['missing_sprites'] or plan['missing_textures']:
        text += '\n附加动态内容中存在原版定义引用的缺失源图，详见“原版缺失素材说明.txt”；未使用其他图片冒充。\n'
        details = ['以下是原版备用动态图标的缺失引用，不是本次转换失败。',
                   '地区面板直接使用的背景、按钮、槽位、资源及抵抗顺从素材均已解析。', '']
        details.extend(json.dumps(x, ensure_ascii=False, indent=2) for x in plan['missing_sprites'] + plan['missing_textures'])
        (output / '原版缺失素材说明.txt').write_text('\n'.join(details) + '\n', encoding='utf-8-sig')
    (output / '说明.txt').write_text(text, encoding='utf-8-sig')
    return plan


def correspondence(reference, reference_path, native, output):
    by_path = {r['virtual_path'].lower(): r for r in native['assets']}
    by_usage = {}
    for record in native['assets']:
        for usage in record['sprites']:
            by_usage.setdefault((usage['name'], usage['field'].lower()), []).append(record)
    rows = []
    for current in reference['assets']:
        matches = []
        exact = by_path.get(current['virtual_path'].lower())
        if exact:
            matches.append(exact)
        for usage in current['sprites']:
            for match in by_usage.get((usage['name'], usage['field'].lower()), []):
                if match not in matches:
                    matches.append(match)
        rows.append({'project_png': current['png'], 'project_texture': current['virtual_path'],
                     'vanilla_pngs': [r['png'] for r in matches],
                     'vanilla_textures': [r['virtual_path'] for r in matches],
                     'status': '已导出原版对应素材' if matches else '项目新增素材，无原版对应'})
    with (output / '与APDC素材对应表.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['APDC版本PNG', 'APDC贴图路径', '原版PNG', '原版贴图路径', '说明'])
        for row in rows:
            writer.writerow([row['project_png'], row['project_texture'], '；'.join(row['vanilla_pngs']),
                             '；'.join(row['vanilla_textures']), row['status']])
    native['reference_manifest'] = str(reference_path)
    native['reference_manifest_sha256'] = digest(reference_path.read_bytes())
    native['correspondence'] = rows
    native['matched_project_assets'] = sum(bool(r['vanilla_pngs']) for r in rows)
    native['project_only_assets'] = sum(not r['vanilla_pngs'] for r in rows)
    (output / '素材清单.json').write_text(json.dumps(native, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    with (output / '说明.txt').open('a', encoding='utf-8') as handle:
        handle.write('\n与上一份APDC素材的对应关系见“与APDC素材对应表.csv”。项目新增、原版没有的素材仅作标注，不伪造原版图片。\n')


def reassemble(folder, backup=None):
    """Replace an exported PNG strip with its numbered frames, never a game DDS."""
    from PIL import Image
    export_root = folder.parents[1]
    manifest_path = export_root / '素材清单.json'
    manifest = json.loads(manifest_path.read_text('utf-8-sig'))
    matches = [(asset, usage) for asset in manifest['assets'] for usage in asset['sprites']
               if usage['name'] == folder.name]
    if len(matches) != 1:
        raise ValueError('Expected exactly one strip in the export manifest: ' + folder.name)
    asset, usage = matches[0]
    target = (export_root / asset['png']).resolve()
    if not target.is_relative_to(export_root.resolve()) or target.suffix.lower() != '.png':
        raise ValueError('Target must be an exported PNG inside the same asset folder')
    count = usage['frames']
    frames = sorted(folder.glob('*.png'), key=lambda p: int(p.stem))
    if [int(p.stem) for p in frames] != list(range(1, count + 1)):
        raise ValueError('Frames must be contiguous, beginning with 001, with the declared count')
    images = []
    source_bytes = []
    for path in frames:
        data = path.read_bytes()
        source_bytes.append(data)
        with Image.open(io.BytesIO(data)) as source:
            images.append(source.convert('RGBA'))
    sizes = {image.size for image in images}
    if len(sizes) != 1:
        raise ValueError('Every frame must have the same dimensions')
    width, height = images[0].size
    vertical = usage.get('vertical_frames', False)
    merged = Image.new('RGBA', (width, height * count) if vertical else (width * count, height))
    with Image.open(target) as original:
        before = original.convert('RGBA')
    changed = []
    for index, (path, image) in enumerate(zip(frames, images)):
        x, y = (0, index * height) if vertical else (index * width, 0)
        merged.paste(image, (x, y))  # No mask: preserve all RGBA bytes, including translucent pixels.
        box = (x, y, x + width, y + height)
        if before.size != merged.size or before.crop(box).tobytes() != image.tobytes():
            changed.append(path.name)
    encoded = io.BytesIO()
    merged.save(encoded, format='PNG')
    png = encoded.getvalue()
    with Image.open(io.BytesIO(png)) as decoded:
        decoded = decoded.convert('RGBA')
        for index, image in enumerate(images):
            x, y = (0, index * height) if vertical else (index * width, 0)
            if decoded.crop((x, y, x + width, y + height)).tobytes() != image.tobytes():
                raise RuntimeError('Reassembled PNG failed frame pixel verification')
    if any(path.read_bytes() != data for path, data in zip(frames, source_bytes)):
        raise RuntimeError('A source frame changed during reassembly; no output replaced')
    if backup is None:
        stamp = datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%d-%H%M%S')
        backup = ROOT.parent / '.codex_backups/APDC' / (stamp + '-strip-reassembly')
    backup.mkdir(parents=True, exist_ok=True)
    for path in (target, manifest_path, export_root / '素材清单.csv'):
        destination = backup / 'before' / path.relative_to(export_root)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)
    source_dir = backup / 'frames'
    source_dir.mkdir(exist_ok=True)
    for path, data in zip(frames, source_bytes):
        (source_dir / path.name).write_bytes(data)
    report = {'sprite': folder.name, 'target': str(target), 'frame_folder': str(folder),
              'frame_count': count, 'frame_size': [width, height], 'strip_size': list(merged.size),
              'changed_frames': changed, 'pixel_verified': True, 'backup': str(backup),
              'created': datetime.now(timezone(timedelta(hours=8))).isoformat(),
              'png_sha256_before': digest(target.read_bytes()), 'png_sha256_after': digest(png),
              'frames': [{'name': p.name, 'sha256': digest(data)} for p, data in zip(frames, source_bytes)]}
    temporary = target.with_name(target.name + '.reassembling')
    temporary.write_bytes(png)
    os.replace(temporary, target)
    asset.update({'width': merged.width, 'height': merged.height, 'rgba_sha256': digest(merged.tobytes()),
                  'png_sha256': digest(png), 'post_export_edit': report,
                  'pixel_verified': True, 'pixel_verification_basis': 'numbered_frame_pngs'})
    for frame in manifest['frames']:
        if frame['sprite'] == folder.name:
            index = frame['frame'] - 1
            frame.update({'rgba_sha256': digest(images[index].tobytes()),
                          'png_sha256': digest(source_bytes[index]), 'pixel_verified': True,
                          'pixel_verification_basis': 'reassembled_strip'})
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    csv_path = export_root / '素材清单.csv'
    rows = list(csv.reader(io.StringIO(csv_path.read_text('utf-8-sig'))))
    for row in rows[1:]:
        if row[0] == asset['png']:
            row[1:3] = [str(merged.width), str(merged.height)]
            row[3] += '；由逐帧PNG重新合并'
            row[-1] = '逐帧像素一致'
    with csv_path.open('w', encoding='utf-8-sig', newline='') as handle:
        csv.writer(handle).writerows(rows)
    (backup / 'reassembly.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return {k: v for k, v in report.items() if k != 'frames'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-dir', type=Path, default=Path(os.environ.get('APDC_GAME_DIR', 'D:/SteamLibrary/steamapps/common/Hearts of Iron IV')))
    parser.add_argument('--documents-dir', type=Path, default=Path('C:/Users/ASUS/Documents/Paradox Interactive/Hearts of Iron IV'))
    parser.add_argument('--output', type=Path)
    parser.add_argument('--plan', action='store_true')
    parser.add_argument('--no-flags', action='store_true')
    parser.add_argument('--vanilla', action='store_true', help='Read only base-game and DLC assets, excluding every mod')
    parser.add_argument('--reference-manifest', type=Path, help='Also export vanilla counterparts of a prior APDC export')
    parser.add_argument('--merge-frames', type=Path, help='Reassemble numbered frames and replace the corresponding exported PNG')
    parser.add_argument('--backup-dir', type=Path, help='Backup folder for frame reassembly')
    args = parser.parse_args()
    if args.merge_frames:
        print(json.dumps(reassemble(args.merge_frames.resolve(), args.backup_dir), ensure_ascii=False, indent=2))
        return
    if args.reference_manifest and not args.vanilla:
        parser.error('--reference-manifest currently requires --vanilla')
    reference = json.loads(args.reference_manifest.read_text('utf-8-sig')) if args.reference_manifest else None
    files = Files(args.game_dir, args.documents_dir, args.vanilla)
    plan = collect(files, reference)
    if args.plan:
        preview = {k: v for k, v in plan.items() if k != 'textures'}
        preview['texture_count'] = len(plan['textures'])
        preview['layers'] = [(name, str(path)) for name, path in files.layers]
        preview['parse_errors'] = files.parse_errors
        print(json.dumps(preview, ensure_ascii=False, indent=2))
        return
    if args.output is None:
        parser.error('--output is required unless --plan is used')
    result = export(files, plan, args.output.resolve(), not args.no_flags)
    if reference:
        correspondence(reference, args.reference_manifest.resolve(), result, args.output.resolve())
    print(json.dumps({k: result[k] for k in ('output', 'source_images', 'split_frame_images', 'png_count', 'missing_sprites', 'missing_textures', 'all_pixels_verified')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
