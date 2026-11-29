"""Maintain regional weekly work without changing the settlement order."""
import argparse
from collections import defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/unit_overhaul'))
from cw import parse, patches

EFFECTS = Path('common/scripted_effects')
MODEL_FILE = EFFECTS / 'APDC_isolation_wall_models.txt'
PROVINCE_FILE = EFFECTS / 'APDC_isolation_wall_province.txt'
WALL_FILE = EFFECTS / 'APDC_isolation_wall.txt'
INCREMENTAL_FILE = EFFECTS / 'APDC_wall_incremental.txt'
CAP_FILE = EFFECTS / 'APDC_pollution_cap.txt'
RECONSTRUCTION_FILE = EFFECTS / 'APDC_reconstruction.txt'
TOPOLOGY = Path('tools/assets/isolation_wall/topology.json')
READY = 'APDC_wall_incremental_ready_v1'
PARTIAL = 'APDC_wall_incremental_refresh'
LAND_CHANGED = 'APDC_wall_land_input_changed'
PILLARS_DIRTY = 'APDC_wall_pillars_dirty'


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Expected one occurrence of {old!r}')
    return text.replace(old, new, 1)


def dependencies(topology):
    receivers = defaultdict(set)
    edge_receivers = defaultdict(set)
    provinces = topology['provinces']
    for province in provinces.values():
        receivers[province['state']].update(province['groups'])
    for edge in topology['connections']:
        a, b = (provinces[str(edge[key])]['state'] for key in ('a', 'b'))
        edge_receivers[edge['state']].update((a, b))
        for left, right in edge['frontier_terms']:
            receivers[a].add(left)
            receivers[b].add(right)
    return receivers, edge_receivers


def source_dirty(source):
    kind, index = source[0], source[1:]
    if kind == 'L':
        return f'{index} = {{ has_state_flag = {LAND_CHANGED} }}'
    return f'has_global_flag = APDC_wall_changed_{kind}{index}'


def wall_runtime(topology):
    from isolation_wall_lakes import value

    receivers, _ = dependencies(topology)
    lakes = topology.get('lake_components', {})
    used_lakes = set(lakes).intersection(set().union(*receivers.values()))
    sources = set().union(*receivers.values(), *(lakes[key]['sources'] for key in used_lakes))
    seas = sorted((key for key in sources if key.startswith('S')), key=lambda key: int(key[1:]))
    lines = ['# Generated from current wall topology. Reuse the native pillar, edge and modifier code.',
             'APDC_wall_seed_inputs = {', '    every_state = {',
             '        set_variable = { APDC_wall_cached_level = building_level@APDC_isolation_wall }',
             '        set_variable = { APDC_wall_checked_pollution = APDC_pollution }', '    }']
    for source in seas:
        lines.append(f'    set_variable = {{ global.APDC_wall_checked_{source} = {value(source)} }}')
    lines += [f'    set_global_flag = {READY}', '}', '', 'APDC_wall_compare_inputs = {',
              '    every_state = {',
              f'        clr_state_flag = {PILLARS_DIRTY}',
              f'        clr_state_flag = {LAND_CHANGED}',
              '        if = { limit = { NOT = { check_variable = { APDC_wall_checked_pollution = APDC_pollution } } }',
              '            set_variable = { APDC_wall_checked_pollution = APDC_pollution }',
              f'            set_state_flag = {LAND_CHANGED}', '        }',
              '        if = { limit = { NOT = { check_variable = { APDC_wall_cached_level = building_level@APDC_isolation_wall } } }',
              '            set_variable = { APDC_wall_cached_level = building_level@APDC_isolation_wall }',
              f'            set_state_flag = {PILLARS_DIRTY}', '        }', '    }']
    for source in seas:
        actual = value(source)
        cache = f'global.APDC_wall_checked_{source}'
        flag = f'APDC_wall_changed_{source}'
        lines += [f'    clr_global_flag = {flag}',
                  f'    if = {{ limit = {{ NOT = {{ check_variable = {{ {cache} = {actual} }} }} }}',
                  f'        set_variable = {{ {cache} = {actual} }}',
                  f'        set_global_flag = {flag}', '    }']
    for key in sorted(used_lakes, key=lambda item: int(item[1:])):
        lake = value(key)
        inputs = lakes[key]['sources']
        if not inputs:
            continue
        dirty = ' '.join(source_dirty(source) for source in inputs)
        flag = f'APDC_wall_changed_{key}'
        lines += [f'    clr_global_flag = {flag}', f'    if = {{ limit = {{ OR = {{ {dirty} }} }}',
                  f'        set_temp_variable = {{ APDC_wall_previous_lake = {lake} }}',
                  f'        set_variable = {{ {lake} = 0 }}']
        for source in inputs:
            source_value = value(source)
            lines.append(f'        if = {{ limit = {{ check_variable = {{ {lake} < {source_value} }} }} '
                         f'set_variable = {{ {lake} = {source_value} }} }}')
        lines += [f'        if = {{ limit = {{ NOT = {{ check_variable = {{ {lake} = APDC_wall_previous_lake }} }} }} '
                  f'set_global_flag = {flag} }}', '    }']
    for sid, sources in sorted(receivers.items()):
        dirty = ' '.join(source_dirty(source) for source in sorted(sources) if source != f'L{sid}')
        lines += [f'    {sid} = {{ if = {{ limit = {{ check_variable = {{ APDC_wall_cached_level > 0 }} '
                  f'OR = {{ has_state_flag = {LAND_CHANGED} {dirty} }} }}',
                  f'        set_state_flag = {PILLARS_DIRTY}', '    } }']
    lines += ['}', '', 'APDC_wall_models_refresh_changed = {',
              f'    if = {{ limit = {{ NOT = {{ has_global_flag = {READY} }} }}',
              '        APDC_wall_models_refresh_all = yes', '    }', '    else = {',
              '        APDC_wall_compare_inputs = yes', f'        set_global_flag = {PARTIAL}',
              '        APDC_wall_models_update_pillars = yes', '        APDC_wall_models_update_edges = yes',
              '        APDC_wall_province_modifiers_refresh = yes', f'        clr_global_flag = {PARTIAL}',
              '    }', '}']
    return '\n'.join(lines) + '\n'


def guard_states(section, make_condition):
    # Each existing numeric state scope owns one contiguous generated block.
    state_blocks = list(re.finditer(r'(?m)^([ ]*)(\d+) = \{', section))
    if not state_blocks:
        raise ValueError('Expected generated state blocks')
    edits = []
    for index, match in enumerate(state_blocks):
        end = state_blocks[index + 1].start() if index + 1 < len(state_blocks) else len(section)
        closing = section.rindex('}', match.end(), end)
        condition = make_condition(int(match[2]))
        edits.append((match.end(), match.end(), f' if = {{ limit = {{ OR = {{ NOT = {{ has_global_flag = {PARTIAL} }} {condition} }} }}'))
        edits.append((closing, closing, '} '))
    parts, offset = [], 0
    for start, stop, replacement in edits:
        parts.extend((section[offset:start], replacement))
        offset = stop
    return ''.join(parts) + section[offset:]


def wall_models(text, topology):
    if 'APDC_wall_seed_inputs = yes' in text:
        return text
    _, edge_receivers = dependencies(topology)
    pillars = text.index('APDC_wall_models_update_pillars = {\n')
    # The effects are large. Their zero-indented closing braces delimit the blocks.
    edge_start = text.index('APDC_wall_models_update_edges = {\n', pillars)
    pillar_close = text.rindex('\n}', pillars, edge_start)
    edge_close = text.index('\nAPDC_wall_models_refresh_all = ', edge_start)
    edge_close = text.rindex('\n}', edge_start, edge_close)
    changed = f'has_state_flag = {PILLARS_DIRTY}'
    pillar_body = guard_states(text[pillars:pillar_close], lambda _: changed)
    edge_body = guard_states(text[edge_start:edge_close], lambda sid: ' '.join(
        changed if receiver == sid else f'{receiver} = {{ {changed} }}'
        for receiver in sorted(edge_receivers[sid])))
    text = patches(text, [(pillars, pillar_close, pillar_body), (edge_start, edge_close, edge_body)])
    return replace_once(text, 'every_state = { set_variable = { APDC_wall_cached_level = building_level@APDC_isolation_wall } }',
                        'APDC_wall_seed_inputs = yes')


def wall_provinces(text):
    if PARTIAL in text:
        return text
    start = text.index('APDC_wall_province_modifiers_refresh = {')
    end = text.index('  set_global_flag = APDC_wall_province_modifiers_ready_v1', start)
    body = guard_states(text[start:end], lambda _: f'has_state_flag = {PILLARS_DIRTY}')
    return text[:start] + body + text[end:]


def wall_daily(text):
    if 'APDC_wall_models_refresh_changed = yes' in text:
        return text
    anchor = 'NOT = { has_global_flag = APDC_wall_facing_ready_v2 }'
    text = replace_once(text, anchor, f'{anchor} NOT = {{ has_global_flag = {READY} }}')
    return replace_once(text, '   APDC_wall_models_refresh_all = yes\n   set_variable = { global.APDC_wall_dirty = 0 }',
                        '   APDC_wall_models_refresh_changed = yes\n   set_variable = { global.APDC_wall_dirty = 0 }')


def pollution_refresh(text):
    if 'APDC_wall_models_refresh_changed = yes' in text:
        return text
    marker = '    set_global_flag = APDC_pollution_changed_map'
    text = text.replace(marker, marker + '\n    set_global_flag = APDC_pollution_land_changed_map', 1)
    text = replace_once(text, '        APDC_pollution_refresh_status = yes\n        set_global_flag = APDC_pollution_changed_map',
                        '        APDC_pollution_refresh_status = yes\n        set_global_flag = APDC_pollution_changed_map\n        set_global_flag = APDC_pollution_land_changed_map')
    return replace_once(text, '''    force_update_map_mode = { mapmode = APDC_pollution_map_mode }
    APDC_wall_models_refresh_all = yes
    clr_global_flag = APDC_pollution_changed_map''', '''    if = { limit = { has_global_flag = APDC_pollution_land_changed_map }
        force_update_map_mode = { mapmode = APDC_pollution_map_mode }
        clr_global_flag = APDC_pollution_land_changed_map
    }
    APDC_wall_models_refresh_changed = yes
    clr_global_flag = APDC_pollution_changed_map''')


def reconstruction(text):
    if 'APDC_reconstruction_publish = {' in text:
        return text
    nodes = {node.key: node for node in parse(text)}
    preview = nodes['APDC_reconstruction_preview']
    refresh = nodes['APDC_reconstruction_refresh']
    weekly = nodes['APDC_reconstruction_weekly_state']
    tower = next((node for node in preview.children if node.key == 'APDC_tower_cache_repairs'), None)
    edits = []
    if tower:
        edits.append((text.rindex('\n', preview.start, tower.start) + 1, tower.end + 1, ''))
    view = next(node for node in refresh.children if node.key == 'set_variable' and node.get('APDC_reconstruction_fill_y'))
    apply = '''APDC_reconstruction_publish = {
    set_temp_variable = { APDC_reconstruction_next_penalty_pct = APDC_reconstruction }
    add_to_temp_variable = { APDC_reconstruction_next_penalty_pct = -100 }
    if = { limit = { OR = {
            NOT = { has_variable = APDC_reconstruction_penalty_pct }
            NOT = { check_variable = { APDC_reconstruction_penalty_pct = APDC_reconstruction_next_penalty_pct } }
            AND = { check_variable = { APDC_reconstruction < 100 } NOT = { has_dynamic_modifier = { modifier = APDC_reconstruction_effect } } }
            AND = { check_variable = { APDC_reconstruction = 100 } has_dynamic_modifier = { modifier = APDC_reconstruction_effect } }
        } }
        set_variable = { APDC_reconstruction_penalty_pct = APDC_reconstruction_next_penalty_pct }
        set_variable = { APDC_reconstruction_penalty = APDC_reconstruction_penalty_pct }
        divide_variable = { APDC_reconstruction_penalty = 100 }
        if = { limit = { check_variable = { APDC_reconstruction < 100 } }
            if = { limit = { NOT = { has_dynamic_modifier = { modifier = APDC_reconstruction_effect } } }
                add_dynamic_modifier = { modifier = APDC_reconstruction_effect }
            }
        }
        else = { if = { limit = { has_dynamic_modifier = { modifier = APDC_reconstruction_effect } }
            remove_dynamic_modifier = { modifier = APDC_reconstruction_effect }
        } }
        force_update_dynamic_modifier = yes
    }
'''
    if tower:
        apply += '    APDC_tower_cache_repairs = yes\n'
    apply += '    ' + text[view.start:refresh.end] + '''
APDC_reconstruction_refresh = {
    APDC_reconstruction_preview = yes
    APDC_reconstruction_publish = yes
}'''
    weekly_body = '''APDC_reconstruction_weekly_state = {
    APDC_reconstruction_preview = yes
    set_temp_variable = { APDC_reconstruction_next = APDC_reconstruction }
    add_to_temp_variable = { APDC_reconstruction_next = APDC_reconstruction_weekly }
    clamp_temp_variable = { var = APDC_reconstruction_next min = 0 max = APDC_reconstruction_cap }
    if = { limit = { NOT = { check_variable = { APDC_reconstruction = APDC_reconstruction_next } } }
        set_variable = { APDC_reconstruction = APDC_reconstruction_next }
    }
    APDC_reconstruction_publish = yes
}'''
    edits += [(refresh.start, refresh.end, apply), (weekly.start, weekly.end, weekly_body)]
    return patches(text, edits)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    topology = json.loads((ROOT / TOPOLOGY).read_text(encoding='utf-8'))
    transforms = {MODEL_FILE: lambda text: wall_models(text, topology), PROVINCE_FILE: wall_provinces,
                  WALL_FILE: wall_daily, INCREMENTAL_FILE: lambda _: wall_runtime(topology),
                  CAP_FILE: pollution_refresh, RECONSTRUCTION_FILE: reconstruction}
    changes = {}
    for relative, transform in transforms.items():
        file = ROOT / relative
        before = file.read_bytes() if file.exists() else b''
        after = transform(before.decode('utf-8')).encode('utf-8')
        if after != before:
            if after.count(b'{') != after.count(b'}'):
                raise ValueError(f'Unbalanced braces in {relative}')
            if relative != MODEL_FILE:
                parse(after.decode('utf-8'))
            changes[relative] = before, after
    if changes and not args.apply:
        raise SystemExit('Unapplied regional weekly updates: ' + ', '.join(path.as_posix() for path in changes))
    if changes:
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        backup = ROOT.parent / '.codex_backups/APDC' / f'{stamp}-regional-weekly'
        hashes = {}
        for relative, (before, _) in changes.items():
            if before:
                file = backup / relative
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(before)
        for relative, (before, after) in changes.items():
            path = ROOT / relative
            assert (path.read_bytes() if path.exists() else b'') == before, path
            path.write_bytes(after)
            hashes[relative.as_posix()] = {'before': hashlib.sha256(before).hexdigest() if before else None,
                                          'after': hashlib.sha256(after).hexdigest()}
        (backup / 'manifest.json').write_text(json.dumps(hashes, indent=2) + '\n', encoding='utf-8')
        print(backup)
    print(json.dumps({'updated': [path.as_posix() for path in changes]}))


if __name__ == '__main__':
    main()
