"""Install and validate fixed opening caps and cached weekly pollution settlement."""
import argparse
import io
import json
from datetime import datetime
from pathlib import Path
import shutil

import pollution
import sea_diffusion
from cw import parse, patches, walk
from isolation_wall import replace_effect

ROOT = pollution.ROOT
ASSETS = pollution.ASSETS
LAND_CAPS = ROOT / 'common/scripted_effects/APDC_pollution_land_caps.txt'
LAND = ROOT / 'common/scripted_effects/APDC_pollution.txt'
RUNTIME = ROOT / 'common/scripted_effects/APDC_pollution_cap.txt'
ACTIONS = ROOT / 'common/on_actions/APDC_pollution.txt'
WALL = ROOT / 'common/scripted_effects/APDC_isolation_wall.txt'
GFX = ROOT / 'interface/APDC_pollution.gfx'
GUI = ROOT / 'interface/APDC_pollution.gui'
SCRIPTED_GUI = ROOT / 'common/scripted_guis/APDC_pollution.txt'
ART = ASSETS / '上限条.png'
TEXTURE = ROOT / 'gfx/interface/APDC_pollution/cap.dds'
REPORT = ROOT / 'docs/pollution/20261123-caps'
TOOLTIP = 'APDC_POLLUTION_CAP_TOOLTIP'
LABELS = {
    'simp_chinese': '地区污染度上限', 'english': 'State pollution cap',
    'french': 'Plafond de pollution de l’État', 'german': 'Verschmutzungsgrenze des Staates',
    'spanish': 'Límite de contaminación del estado', 'braz_por': 'Limite de poluição do estado',
    'polish': 'Limit zanieczyszczenia regionu', 'russian': 'Предел загрязнения региона',
    'japanese': '州の汚染度上限', 'korean': '주 오염도 상한',
}


def install_defaults(dist, put, *, caps=None):
    caps = caps or {}
    rows = [f'    {sid} = {{ set_variable = {{ APDC_pollution_cap = {caps.get(sid, data["level"]):.2f} }} }}'
            for sid, data in sorted(dist.items(), key=lambda entry: int(entry[0]))]
    put(LAND_CAPS, '# Generated from the canonical opening pollution distribution.\n'
        'APDC_pollution_load_land_caps = {\n' + '\n'.join(rows) + '\n}\n')


def replace_once(text, before, after):
    assert text.count(before) == 1, before
    return text.replace(before, after, 1)


def extend_land_backend(text):
    if 'APDC_pollution_apply_weekly_state = yes' in text:
        return text

    def preview(body):
        return body.rstrip()[:-1] + '''    set_variable = { APDC_pollution_preview_tower_level = building_level@APDC_purification_tower }
    clr_state_flag = APDC_pollution_preview_dirty
}'''

    def refresh_status(body):
        return replace_once(body, '    clamp_variable = { var = APDC_pollution min = 0 max = 100 }', '''    clamp_variable = { var = APDC_pollution min = 0 max = 100 }
    if = { limit = { has_variable = APDC_pollution_cap NOT = { has_state_flag = APDC_pollution_black } }
        clamp_variable = { var = APDC_pollution min = 0 max = APDC_pollution_cap }
    }''')

    def set_level(body):
        first = body.index('    APDC_pollution_preview = yes')
        return body[:first] + '''    APDC_pollution_mark_changed = yes
    APDC_pollution_preview_dirty_regions = yes
    APDC_pollution_refresh_changed_map = yes
}'''

    def weekly(body):
        body = replace_once(body, '    APDC_sea_pollution_initialize = yes',
                            '    APDC_sea_pollution_initialize = yes\n    APDC_pollution_caps_initialize = yes')
        start = body.index('    # Pass 1 observes')
        end = body.index('    APDC_sea_pollution_write_all = yes', start)
        body = body[:start] + '''    # Forecasts and both write passes use one pre-tick snapshot.
    APDC_pollution_preview_dirty_regions = yes
    every_state = { APDC_pollution_apply_weekly_state = yes }
''' + body[end:]
        end = body.index('    # Show the next week')
        return body[:end] + '''    # Changed values invalidate only affected forecasts for next week.
    if = { limit = { has_global_flag = APDC_pollution_changed_map }
        APDC_pollution_preview_dirty_regions = yes
        APDC_pollution_refresh_changed_map = yes
    }
}'''

    def initialize(body):
        body = replace_once(body, '        every_state = { APDC_pollution_preview = yes }\n', '')
        return replace_once(body, '    APDC_sea_pollution_initialize = yes',
                            '    APDC_sea_pollution_initialize = yes\n    APDC_pollution_caps_initialize = yes')

    for effect, edit in (
        ('preview', preview), ('refresh_status', refresh_status), ('set_level', set_level),
        ('weekly_tick', weekly), ('initialize', initialize),
    ):
        text = replace_effect(text, f'APDC_pollution_{effect}', edit)
    return text


def extend_actions(text):
    if 'APDC_pollution_caps_initialize = yes' in text:
        return text
    anchor = next(line for line in text.splitlines() if 'APDC_sea_pollution_initialize = yes' in line)
    return replace_once(text, anchor, anchor + '''
        if = { limit = { has_global_flag = APDC_pollution_ready_v1 NOT = { has_global_flag = APDC_pollution_caps_ready_v1 } }
            APDC_pollution_caps_initialize = yes
        }''')


def extend_gfx(text):
    if 'GFX_APDC_pollution_cap' in text:
        return text
    end = parse(text)[0].value_end - 1
    return patches(text, [(end, end,
        'spriteType = { name = "GFX_APDC_pollution_cap" texturefile = "gfx/interface/APDC_pollution/cap.dds" }\n')])


def extend_gui(text):
    text = text.replace('# This image is deliberately last, above every other pollution graphic and label.',
                        '# Keep the smoke above the regular pollution controls.')
    window = next(node for node in walk(parse(text)) if node.val('name') == 'APDC_pollution_window')
    widgets = {node.val('name'): node for node in window.children if node.key == 'iconType'}
    bar = widgets['pollution_bar']
    marker = widgets['pollution_marker']
    cap = widgets.get('pollution_cap')
    if cap and bar.start < cap.start < marker.start:
        return text
    widget = ('iconType = { name = "pollution_cap" position = { x = 86 y = 37 } '
              'spriteType = "GFX_APDC_pollution_cap" pdx_tooltip = "APDC_POLLUTION_CAP_TOOLTIP" }')
    edits = []
    if cap:
        widget = text[cap.start:cap.end]
        line_start = text.rfind('\n', 0, cap.start) + 1
        line_end = text.index('\n', cap.end) + 1
        edits.append((line_start, line_end, ''))
    edits.append((marker.start, marker.start, widget + '\n    '))
    return patches(text, edits)


RIGHT_ARROW_CAP = 'check_variable = { APDC_pollution < APDC_pollution_cap }'


def extend_scripted_gui(text):
    window = parse(text)[0].get('APDC_pollution_window')
    properties = window.get('properties')
    triggers = window.get('triggers')
    right = triggers.get('pollution_right_visible')
    edits = []
    if not properties.get('pollution_cap'):
        edits.append((properties.value_end - 1, properties.value_end - 1,
                      '    pollution_cap = { x = APDC_pollution_cap_x }\n    '))
    cap_visible = triggers.get('pollution_cap_visible')
    hide_in_black_zone = 'NOT = { has_state_flag = APDC_pollution_black }'
    if not cap_visible:
        edits.append((triggers.value_end - 1, triggers.value_end - 1,
                      f'    pollution_cap_visible = {{ has_variable = APDC_pollution_cap {hide_in_black_zone} }}\n    '))
    elif hide_in_black_zone not in text[cap_visible.start:cap_visible.end]:
        edits.append((cap_visible.value_start + 1, cap_visible.value_start + 1, f' {hide_in_black_zone}'))
    if RIGHT_ARROW_CAP not in text[right.start:right.end]:
        edits.append((right.value_start + 1, right.value_start + 1, f' {RIGHT_ARROW_CAP}'))
    return patches(text, edits)


def tooltip_line(language):
    return f' {TOOLTIP}:0 "§Y{LABELS[language]}§!\\n[?APDC_pollution_cap|2]%"\n'


def install_texture(put, data):
    from PIL import Image
    with Image.open(io.BytesIO(data)) as image:
        assert image.size == (3, 38), image.size
        texture = io.BytesIO()
        image.convert('RGBA').save(texture, 'DDS')
    put(TEXTURE, texture.getvalue())


def plan(source):
    changes = {}

    def put(path, content):
        changes[path] = content.encode('utf-8') if isinstance(content, str) else content

    dist = json.loads((ASSETS / 'initial_states.json').read_text('utf-8'))
    install_defaults(dist, put)
    sea_diffusion.install_backend(dist, put)
    put(LAND, extend_land_backend(LAND.read_text('utf-8')))
    put(ACTIONS, extend_actions(ACTIONS.read_text('utf-8')))
    def wall_initialize(effect):
        if 'APDC_pollution_caps_ready_v1' in effect:
            return effect
        return replace_once(effect, '  every_state = { APDC_pollution_preview = yes }', '''  if = { limit = { NOT = { has_global_flag = APDC_pollution_caps_ready_v1 } }
   every_state = { APDC_pollution_preview = yes }
  }''')

    put(WALL, replace_effect(WALL.read_text('utf-8'), 'APDC_wall_initialize', wall_initialize))
    put(GUI, extend_gui(GUI.read_text('utf-8')))
    put(GFX, extend_gfx(GFX.read_text('utf-8')))
    put(SCRIPTED_GUI, extend_scripted_gui(SCRIPTED_GUI.read_text('utf-8')))
    art = source.read_bytes()
    put(ART, art)
    install_texture(put, art)
    for language in LABELS:
        path = ROOT / f'localisation/{language}/APDC_pollution_l_{language}.yml'
        text = path.read_text('utf-8-sig')
        if TOOLTIP not in text:
            text = text.rstrip() + '\n' + tooltip_line(language)
        assert text.count(TOOLTIP) == 1 and tooltip_line(language) in text, language
        put(path, text.encode('utf-8-sig'))

    for path, data in changes.items():
        if path.suffix in {'.txt', '.gfx', '.gui'}:
            parse(data.decode('utf-8'))
    return changes


def apply(changes):
    pending = {path: data for path, data in changes.items() if not path.exists() or path.read_bytes() != data}
    if not pending:
        return 0
    backup = ROOT.parent / '.codex_backups/APDC' / (datetime.now().strftime('%Y%m%d-%H%M%S') + '-pollution-caps')
    ledger = {}
    for path, content in pending.items():
        relative = path.relative_to(ROOT)
        previous = None
        if path.exists():
            target = backup / 'original' / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            previous = pollution.sha(target.read_bytes())
        ledger[relative.as_posix()] = {'before': previous, 'after': pollution.sha(content)}
    for path, data in pending.items():
        path.write_bytes(data)
    pollution.write_json(REPORT / 'installation.json', {'backup': str(backup), 'files': ledger})
    return len(pending)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--art', type=Path, default=ART)
    args = parser.parse_args()
    changes = plan(args.art)
    applied = apply(changes) if args.apply else 0
    assert all(path.exists() and path.read_bytes() == data for path, data in changes.items())
    runtime = {node.key: node for node in parse(RUNTIME.read_text('utf-8'))}
    assert 'APDC_pollution_set_cap' in runtime
    assert 'APDC_pollution_apply_weekly_state' in runtime
    print(json.dumps({'passed': True, 'files_checked': len(changes), 'files_updated': applied}))


if __name__ == '__main__':
    main()
