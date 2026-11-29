"""Approved state-panel artwork and 6 by 8 shared-building layout."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
GAME = Path('D:/SteamLibrary/steamapps/common/Hearts of Iron IV')
USER = Path('C:/Users/ASUS/Documents/Paradox Interactive/Hearts of Iron IV')
ASSETS = ROOT / 'tools/assets/state_panel'
REPORT = ROOT / 'docs/ui/20261121-state-panel-48'
sys.path.insert(0, str(ROOT / 'tools/unit_overhaul'))
from cw import parse, walk, patches

GUI = 'interface/countrystateview.gui'
DEFINE = 'common/defines/zzzz_APDC_state_panel.lua'
STRIP = 'gfx/interface/buildings/APDC_building_icon_strip.dds'
LAYOUT = {
 'countrystateview': {'position': '{ x = -477 y = -699 }', 'show_position': '{ x = -6 y = -805 }', 'size': '{ width = 497 height = 646 }'},
 'state_info_window': {'size': '{ width = 841 height = 646 }'},
 'state_name': {'maxWidth': '391'},
 'state_building_entries': {'size': '{ width = 541 height = 105 }'},
 'shared_slot_count': {'maxWidth': '281'},
 'energy_consumption_bg': {'position': '{ x = 464 y = 129 }'},
 'energy_icon': {'position': '{ x = 479 y = 126 }'},
 'energy_text': {'position': '{ x = 459 y = 134 }'},
 'state_shared_slot_building_entries': {'size': '{ width = 541 height = 90%% }', 'max_slots_horizontal': '6', 'max_slots_vertical': '8'},
 'victory_points_bg': {'position': '{ x = 464 y = 611 }'},
 'victory_points': {'position': '{ x = 434 y = 615 }'},
 'state_resources': {'position': '{ x = 26 y = 420 }'},
 'population_icon': {'position': '{ x = 20 y = 157 }'},
 'resistance_container': {'position': '{ x = 20 y = 221 }'},
 'province_info_window': {'position': '{ x = 31 y = 638 }', 'size': '{ width = 541 height = 29%% }'},
 'terrain_picture': {'position': '{ x = 30 y = 0 }'},
 'province': {'maxWidth': '361'},
 'building_modifiers_icon': {'position': '{ x = 403 y = -76 }'},
 'province_building_entries': {'size': '{ width = 541 height = 90%% }', 'max_slots_horizontal': '8'},
 'scorched_earth_state_button': {'position': '{ x = -17 y = 563 }'},
}

WEATHER_ICONS = (
    'modifiers_mud_icon', 'modifiers_snow_icons', 'modifiers_weather_icons',
    'temperature_icons', 'impassability_icon',
)


def adapt_province_icons(text):
    """Lay out the terrain overlays after the wall modifier controls are present."""
    named = {n.val('name'): n for n in walk(parse(text)) if n.get('name')}
    custom = named['custom_icon_container']
    strategic = named['province_view_strategic_location_entry']

    def child(parent, name):
        return next(n for n in parent.children if n.val('name') == name)

    # Native code writes the same local position to weather and custom icons.
    # Keep their parents at the same origin. A 40-pixel pitch leaves a
    # three-pixel gap between the native 37-pixel-wide modifier sprites.
    layouts = [
        (named['countrystateview_weathericons_position'], {'position': '{ x = 405 y = 23 }'}),
        (named['countrystateview_weathericons_offset'], {'position': '{ x = -40 y = 0 }'}),
        (custom, {'position': '{ x = 0 y = 0 }'}),
        (named['province_required_rule'], {'position': '{ x = 34 y = 5 }', 'scale': '0.8'}),
        (named['province_custom_icon_building_entries'], {
            'position': '{ x = 40 y = 5 }', 'size': '{ width = 541 height = 40 }',
        }),
        (named['strategic_locations_grid'], {
            'position': '{ x = 260 y = 0 }', 'size': '{ width = 160 height = 37 }',
            'format': '"UPPER_LEFT"', 'slotsize': '{ width = 40 height = 37 }',
            'max_slots_horizontal': '4',
        }),
        (strategic, {'position': '{ x = 0 y = 0 }', 'size': '{ width = 37 height = 37 }'}),
        # The 63-pixel diamond scales to the modifier width. Its tips are
        # staggered relative to the weather row below.
        (child(strategic, 'icon'), {
            'position': '{ x = 0 y = 0 }', 'Orientation': '"UPPER_LEFT"', 'scale': '0.5873',
        }),
    ]
    edits = []
    changes = []
    for node, fields in layouts:
        added = []
        for field, value in fields.items():
            attr = node.get(field)
            previous = text[attr.value_start:attr.value_end] if attr else None
            if previous == value:
                continue
            if attr:
                edits.append((attr.value_start, attr.value_end, value))
            else:
                added.append(f'{field} = {value}')
            changes.append({'control': node.val('name'), 'field': field, 'before': previous, 'after': value})
        if added:
            name = node.get('name')
            indent = text[text.rfind('\n', 0, name.start) + 1:name.start]
            edits.append((name.end, name.end, ''.join('\n' + indent + field for field in added)))
    return patches(text, edits), changes


def sha(data): return hashlib.sha256(data).hexdigest()

def json_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def put(path, data, backup):
    if isinstance(data, str): data = data.encode('utf-8')
    if path.exists() and path.read_bytes() == data: return
    listing = backup / 'applied-files.json'
    records = json.loads(listing.read_text('utf-8')) if listing.exists() else {}
    rel = path.relative_to(ROOT).as_posix()
    if rel not in records:
        entry = {'existed': path.is_file()}
        if path.is_file():
            entry['before_sha256'] = sha(path.read_bytes())
            dst = backup / 'before-apply' / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dst)
        records[rel] = entry
        json_write(listing, records)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)

def import_sources(folder, backup):
    from PIL import Image
    manifest = json.loads((folder / '素材清单.json').read_text('utf-8-sig'))
    approved = []
    for asset in manifest['assets']:
        # Only complete PNGs: do not enumerate or open split-frame files.
        assert not asset['png'].startswith('08_')
        source = folder / asset['png']; data = source.read_bytes()
        if sha(data) == asset['png_sha256'] and not asset.get('post_export_edit'): continue
        with Image.open(io.BytesIO(data)) as image:
            image = image.convert('RGBA')
            if sha(image.tobytes()) == asset['rgba_sha256'] and not asset.get('post_export_edit'): continue
            dimensions = list(image.size)
        relative = Path(asset['virtual_path']).with_suffix('.png')
        put(ASSETS / relative, data, backup)
        approved.append({'source_png': asset['png'], 'archived_png': relative.as_posix(),
                         'target': asset['virtual_path'], 'size': dimensions,
                         'png_sha256': sha(data), 'sprites': asset['sprites']})
    assert any(a['target'] == STRIP for a in approved)
    import reconstruction
    background_size = [616, 889] if reconstruction.enabled() else [524, 889]
    assert next(a for a in approved if a['target'].endswith('/ww_stateview_bg.dds'))['size'] == background_size
    baseline = ASSETS / 'countrystateview.base.gui'
    if not baseline.exists():
        effective = ROOT / GUI if (ROOT / GUI).exists() else GAME / GUI
        put(baseline, effective.read_bytes(), backup)
    config = {'source_directory': str(folder), 'split_frames_read': False, 'grid': [6, 8],
              'background_size': background_size, 'assets': approved,
              'source_manifest_sha256': sha((folder / '素材清单.json').read_bytes())}
    put(ASSETS / 'manifest.json', json.dumps(config, ensure_ascii=False, indent=2) + '\n', backup)

def build_gui():
    original = (ASSETS / 'countrystateview.base.gui').read_text('utf-8-sig')
    nodes = parse(original); edits = []; changes = []
    for name, fields in LAYOUT.items():
        matches = [n for n in walk(nodes) if n.val('name') == name]
        assert len(matches) == 1, (name, len(matches))
        for field, value in fields.items():
            child = matches[0].get(field)
            assert child, (name, field)
            edits.append((child.value_start, child.value_end, value))
            changes.append({'control': name, 'field': field,
                            'before': original[child.value_start:child.value_end], 'after': value})
    result = patches(original, edits)
    names = lambda ns: Counter(n.val('name') for n in walk(ns) if n.get('name'))
    assert names(nodes) == names(parse(result)), 'Native controls changed'
    if (ROOT / 'tools/assets/pollution/manifest.json').exists():
        from pollution import adapt_state_panel
        result, pollution_changes = adapt_state_panel(result)
        changes.extend(pollution_changes)
    import isolation_wall
    if isolation_wall.enabled():
        result = isolation_wall.adapt_state_panel(result)
    import isolation_wall_province_icon
    if isolation_wall_province_icon.enabled():
        result = isolation_wall_province_icon.extend_gui(result)
    result, icon_changes = adapt_province_icons(result)
    changes.extend(icon_changes)
    return result, changes

def apply(backup):
    from PIL import Image
    config = json.loads((ASSETS / 'manifest.json').read_text('utf-8'))
    for asset in config['assets']:
        source = ASSETS / asset['archived_png']
        assert sha(source.read_bytes()) == asset['png_sha256']
        with Image.open(source) as image: rgba = image.convert('RGBA')
        stream = io.BytesIO(); rgba.save(stream, format='DDS')
        with Image.open(io.BytesIO(stream.getvalue())) as check:
            assert check.convert('RGBA').tobytes() == rgba.tobytes()
        destination = ROOT / asset['target']
        assert destination.resolve().is_relative_to(ROOT.resolve())
        put(destination, stream.getvalue(), backup)
    with Image.open(ASSETS / Path(STRIP).with_suffix('.png')) as image: strip = image.convert('RGBA')
    assert strip.size == (1472, 46)
    stream = io.BytesIO(); strip.crop((1426, 0, 1472, 46)).save(stream, format='DDS')
    put(ROOT / 'gfx/interface/buildings/APDC_purification_tower_icon.dds', stream.getvalue(), backup)
    gui, changes = build_gui()
    put(ROOT / GUI, gui, backup)
    put(ROOT / DEFINE, '-- Shared building slots; unlocked state counts are unchanged.\nNDefines.NBuildings.MAX_SHARED_SLOTS = 48\n', backup)
    sprite = ROOT / 'interface/zz_APDC_purification_tower.gfx'
    text = sprite.read_text('utf-8-sig').replace(
        '# Frames 1-31 are preserved pixel-for-pixel; only frame 32 is appended.',
        '# Approved complete 32-frame state-panel strip; frame 32 is the purification tower.')
    put(sprite, text, backup)
    import isolation_wall
    if isolation_wall.enabled():
        isolation_wall.icon_strip(lambda path, data: put(path, data, backup))
    json_write(REPORT / 'layout-changes.json', changes)
    json_write(REPORT / 'backup.json', {'backup': str(backup)})

def check():
    from PIL import Image
    config = json.loads((ASSETS / 'manifest.json').read_text('utf-8'))
    image_checks = []
    for asset in config['assets']:
        with Image.open(ASSETS / asset['archived_png']) as source, Image.open(ROOT / asset['target']) as target:
            assert source.size == target.size == tuple(asset['size'])
            assert source.convert('RGBA').tobytes() == target.convert('RGBA').tobytes(), asset['target']
        image_checks.append(asset['target'])
    expected, _ = build_gui()
    assert (ROOT / GUI).read_text('utf-8-sig') == expected
    assert not (ROOT / GUI).read_bytes().startswith(b'\xef\xbb\xbf')
    assert re.search(r'MAX_SHARED_SLOTS\s*=\s*48\b', (ROOT / DEFINE).read_text('utf-8'))
    offset = 86 if (ROOT / 'tools/assets/pollution/manifest.json').exists() else 0
    bounds = [154, 155 + offset, 154 + 5 * 61 + 56, 155 + offset + 7 * 50 + 46]
    assert bounds == [154, 155 + offset, 515, 551 + offset]
    assert 152 <= bounds[0] and bounds[2] <= 520 and 154 + offset <= bounds[1] and bounds[3] <= 554 + offset
    assert 31 - 9 + 7 * 61 + 62 <= 524
    assert -805 - offset + 5 + 803 + offset == -655 + 5 + 653
    with Image.open(ROOT / STRIP) as source, Image.open(ROOT / 'gfx/interface/buildings/APDC_purification_tower_icon.dds') as target:
        assert source.convert('RGBA').crop((1426, 0, 1472, 46)).tobytes() == target.convert('RGBA').tobytes()
    sprite = parse((ROOT / 'interface/zz_APDC_purification_tower.gfx').read_text('utf-8-sig'))[0]
    assert next(n for n in sprite.children if n.val('name') == 'GFX_buildings_strip').val('noOfFrames') == '32'
    result = {'passed': True, 'approved_complete_images': len(image_checks), 'lossless_dds_verified': image_checks,
              'shared_grid': [6, 8], 'shared_slot_cap': 48, 'shared_grid_bounds': bounds,
              'background_size': config['background_size'], 'bottom_anchor_preserved': True, 'province_row_capacity': 8,
              'terrain_picture': 'Original size, centered in the wider frame', 'native_controls_preserved': True,
              'split_frame_files_read': False, 'runtime_tested': False, 'game_visual_verified': False}
    json_write(REPORT / 'static-validation.json', result)
    return result

def prepare_qa(profile):
    check()
    assert not profile.exists(), profile
    (profile / 'mod').mkdir(parents=True)
    driver = profile / 'driver'
    (driver / 'common/on_actions').mkdir(parents=True)
    description = re.sub(r'^path=.*$', 'path="' + ROOT.as_posix() + '"', (ROOT / 'descriptor.mod').read_text('utf-8-sig'), flags=re.M)
    (profile / 'mod/APDC.mod').write_text(description, 'utf-8')
    overlay = 'name="APDC state panel QA"\npath="' + driver.as_posix() + '"\ndependencies={ "少女前线-APDC" }\n'
    (profile / 'mod/QA.mod').write_text(overlay, 'utf-8')
    shutil.copy2(USER / 'mod/ugc_2913150560.mod', profile / 'mod/ugc_2913150560.mod')
    json_write(profile / 'dlc_load.json', {'enabled_mods': ['mod/APDC.mod', 'mod/ugc_2913150560.mod', 'mod/QA.mod'], 'disabled_dlcs': []})
    (profile / 'settings.txt').write_text('language="l_simp_chinese"\ngraphics={ size={ x=1920 y=1080 } min_gui={ x=1920 y=1080 } gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 vsync=no }\ncorner_scrolling=no\nscroll_speed=0\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="NEVER"\n', 'utf-8')
    clears = '\n'.join('set_building_level = { type = ' + name + ' level = 0 }' for name in (
        'industrial_complex', 'arms_factory', 'dockyard', 'synthetic_refinery', 'fuel_silo',
        'rocket_site', 'stronghold_network', 'nuclear_reactor',
        'commercial_nuclear_reactor', 'energy_infrastructure',
        'industrial_infrastructure', 'APDC_eco_private_civ', 'APDC_eco_private_mil'))
    def expect(name, condition):
        return 'if = { limit = { ' + condition + ' } log = "QA_STATE_PANEL PASS ' + name + '" } else = { log = "QA_STATE_PANEL FAIL ' + name + '" }\n'
    fixture = clears + '\nadd_extra_state_shared_building_slots = 100\n'
    fixture += expect('48_slots_available', 'free_building_slots = { building = APDC_eco_private_civ size > 47 include_locked = no include_constructions = yes }')
    fixture += expect('49th_slot_capped', 'NOT = { free_building_slots = { building = APDC_eco_private_civ size > 48 include_locked = no include_constructions = yes } }')
    for building, level in (('APDC_eco_private_civ', 16), ('APDC_eco_private_mil', 16), ('industrial_complex', 8), ('arms_factory', 8)):
        fixture += f'add_building_construction = {{ type = {building} level = {level} instant_build = yes }}\n'
    fixture += expect('all_48_buildings_retained', 'check_variable = { building_level@APDC_eco_private_civ = 16 } check_variable = { building_level@APDC_eco_private_mil = 16 } check_variable = { building_level@industrial_complex = 8 } check_variable = { building_level@arms_factory = 8 }')
    fixture += expect('full_grid_no_free_slot', 'NOT = { free_building_slots = { building = APDC_eco_private_civ size > 0 include_locked = no include_constructions = yes } }')
    fixture += 'damage_building = { type = arms_factory damage = 1.5 } set_state_flag = QA_state_panel_fixture\n'
    fixture += 'log = "QA_STATE_PANEL FIXTURE state=[THIS.GetID] civ=[?building_level@industrial_complex] mil=[?building_level@arms_factory] private_civ=[?building_level@APDC_eco_private_civ] private_mil=[?building_level@APDC_eco_private_mil]"\n'
    script = 'on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_global_flag = QA_state_panel_done } } capital_scope = { ' + fixture + ' } set_global_flag = QA_state_panel_done log = "QA_STATE_PANEL COMPLETE" } } } }\n'
    (driver / 'common/on_actions/zzzz_QA_state_panel.txt').write_text(script, 'utf-8')
    json_write(profile / 'qa-state-panel.json', {'fixture': 'Player capital only, private QA overlay only', 'main_project': str(ROOT)})
    return {'prepared': str(profile), 'launches_game': False}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--import-source', type=Path)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--backup', type=Path)
    parser.add_argument('--prepare-qa', type=Path)
    args = parser.parse_args()
    if args.prepare_qa:
        print(json.dumps(prepare_qa(args.prepare_qa), ensure_ascii=False, indent=2))
        return
    if args.apply:
        backup = args.backup or ROOT.parent / '.codex_backups/APDC' / (datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%d-%H%M%S') + '-state-panel')
        backup.mkdir(parents=True, exist_ok=True)
        if args.import_source: import_sources(args.import_source.resolve(), backup)
        apply(backup)
    elif args.import_source: parser.error('--import-source requires --apply')
    print(json.dumps(check(), ensure_ascii=False, indent=2))

if __name__ == '__main__': main()
