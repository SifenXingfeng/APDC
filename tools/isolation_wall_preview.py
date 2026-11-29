"""Live wall-level pollution forecasts; building completion needs no polling."""
from pathlib import Path
import argparse, hashlib, json, re, shutil, sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/unit_overhaul'))
from cw import parse, walk, patches

REPORT = ROOT / 'docs/isolation-wall/20261123-live-preview'
RUNTIME = 'common/scripted_effects/APDC_isolation_wall_preview.txt'
LANGUAGES = ('simp_chinese','english','french','german','spanish','braz_por','polish','russian','japanese','korean')
FLAG = 'APDC_wall_live_preview_v1'
SOURCE_LIMITS = {'land': 13, 'sea': 5}


def enabled():
    return (ROOT / RUNTIME).is_file()


def put(rel, data):
    p = Path(rel)
    rel = p.relative_to(ROOT) if p.is_absolute() else p
    p = ROOT / rel
    data = data.encode('utf-8-sig' if p.suffix == '.yml' else 'utf8') if isinstance(data, str) else data
    if p.exists() and p.read_bytes() == data:
        return
    backup = Path((REPORT / 'backup-path.txt').read_text('utf8').strip())
    initial = json.loads((backup / 'before-sha256.json').read_text('utf8'))
    old = backup / 'original' / rel
    if p.exists() and rel.as_posix() in initial and not old.exists():
        old.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, old)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    record = backup / 'writes.json'
    manifest = json.loads(record.read_text('utf8')) if record.exists() else {}
    manifest[rel.as_posix()] = {'before': initial.get(rel.as_posix()),
                              'after': hashlib.sha256(data).hexdigest()}
    record.write_text(json.dumps(manifest, indent=2) + '\n', 'utf8')


def extend_land_backend(text):
    import isolation_wall as wall
    def change(old):
        if 'APDC_wall_cache_live_previews = yes' in old:
            return old
        old = old.replace('    APDC_wall_prepare_receiver = yes',
                          '    APDC_wall_prepare_receiver = yes\n    APDC_wall_reset_raw_sources = yes', 1)
        anchor = '                multiply_variable = { global.APDC_pollution_contribution = PREV.APDC_wall_pass_factor }'
        assert anchor in old
        capture = '''                PREV = {
                    add_to_array = { array = APDC_wall_raw_land_sources value = PREV }
                    add_to_array = { array = APDC_wall_raw_land_levels value = PREV.APDC_pollution }
                    add_to_array = { array = APDC_wall_raw_land_amounts value = global.APDC_pollution_contribution }
                }
'''
        old = old.replace(anchor, capture + anchor, 1)
        return old.rstrip()[:-1] + '    APDC_wall_cache_live_previews = yes\n}'
    return wall.replace_effect(text, 'APDC_pollution_preview', change)


def extend_sea_backend(text):
    import isolation_wall as wall
    def change(old):
        if 'array = APDC_wall_raw_sea_sources' in old:
            return old
        anchor = '                multiply_temp_variable = { APDC_sea_land_contribution = APDC_wall_pass_factor }'
        assert anchor in old
        capture = '''                add_to_array = { array = APDC_wall_raw_sea_sources value = global.APDC_sea_source_index }
                add_to_array = { array = APDC_wall_raw_sea_levels value = global.APDC_sea_pollution^global.APDC_sea_source_index }
                add_to_array = { array = APDC_wall_raw_sea_amounts value = APDC_sea_land_contribution }
'''
        return old.replace(anchor, capture + anchor, 1)
    return wall.replace_effect(text, 'APDC_sea_pollution_preview_land', change)


def extend_wall_backend(text):
    # The model cache is updated by several other APIs. It cannot also serve as
    # the forecast's change detector, or a model refresh can swallow completion.
    old = 'NOT = { check_variable = { APDC_wall_cached_level = building_level@APDC_isolation_wall } }'
    new = 'OR = { NOT = { has_state_flag = ' + FLAG + ' } NOT = { check_variable = { APDC_wall_preview_level = building_level@APDC_isolation_wall } } }'
    return text.replace(old, new)


def runtime():
    lines = ['# State scope. Snapshot all legal wall levels, without advancing pollution.',
             '# UI chooses the native building level directly, including on the completion frame.',
             'APDC_wall_reset_raw_sources = {']
    for kind in ('land', 'sea'):
        for field in ('sources', 'levels', 'amounts'):
            lines.append(f' clear_array = APDC_wall_raw_{kind}_{field}')
    lines += ['}', 'APDC_wall_cache_live_previews = {',
              ' set_temp_variable = { APDC_wall_other_weekly = APDC_pollution_weekly }',
              ' subtract_from_temp_variable = { APDC_wall_other_weekly = APDC_pollution_diffusion }']
    for level in range(11):
        factor = f'{(10-level)/10:.1f}'
        lines += [f' # Native wall level {level}. Threshold each source after reduction.',
                  ' set_temp_variable = { APDC_wall_live_diffusion = 0 }',
                  ' set_temp_variable = { APDC_wall_live_ceiling = APDC_pollution }',
                  f' set_variable = {{ APDC_wall_source_count_{level} = 0 }}']
        for kind, count in SOURCE_LIMITS.items():
            lines.append(f' clear_array = APDC_wall_{kind}_amounts_{level}')
            # Explicit receiver-state indices avoid native for_each_loop's
            # temporary value binding to its caller rather than this state.
            for index in range(count):
                lines += [f' if = {{ limit = {{ check_variable = {{ APDC_wall_raw_{kind}_amounts^num > {index} }} }}',
                      f'  set_temp_variable = {{ APDC_wall_live_amount = APDC_wall_raw_{kind}_amounts^{index} }}',
                      f'  multiply_temp_variable = {{ APDC_wall_live_amount = {factor} }}',
                      '  if = { limit = { check_variable = { APDC_wall_live_amount < 0.01 } }',
                      '   set_temp_variable = { APDC_wall_live_amount = 0 }',
                      '  } else = {',
                      '   add_to_temp_variable = { APDC_wall_live_diffusion = APDC_wall_live_amount }',
                      f'   add_to_variable = {{ APDC_wall_source_count_{level} = 1 }}',
                      f'   if = {{ limit = {{ check_variable = {{ APDC_wall_live_ceiling < APDC_wall_raw_{kind}_levels^{index} }} }}',
                      f'    set_temp_variable = {{ APDC_wall_live_ceiling = APDC_wall_raw_{kind}_levels^{index} }}',
                      '   }', '  }',
                      f'  add_to_array = {{ array = APDC_wall_{kind}_amounts_{level} value = APDC_wall_live_amount }}', ' }']
        lines += [' set_temp_variable = { APDC_wall_live_headroom = APDC_wall_live_ceiling }',
                  ' subtract_from_temp_variable = { APDC_wall_live_headroom = APDC_pollution }',
                  f' multiply_temp_variable = {{ APDC_wall_live_headroom = {factor} }}',
                  ' clamp_temp_variable = { var = APDC_wall_live_diffusion min = 0 max = APDC_wall_live_headroom }',
                  f' set_variable = {{ APDC_wall_weekly_{level} = APDC_wall_live_diffusion }}',
                  f' add_to_variable = {{ APDC_wall_weekly_{level} = APDC_wall_other_weekly }}',
                  f' if = {{ limit = {{ has_state_flag = APDC_pollution_black }} set_variable = {{ APDC_wall_weekly_{level} = 0 }} }}']
    lines += [f' set_state_flag = {FLAG}',
              ' set_variable = { APDC_wall_preview_level = building_level@APDC_isolation_wall }', '}']
    # Keep the scratch values in the receiving state, independent of callers.
    result = '\n'.join(lines) + '\n'
    for operation in ('set', 'subtract_from', 'multiply', 'add_to', 'clamp'):
        result = result.replace(operation + '_temp_variable', operation + '_variable')
    import purification_tower
    if purification_tower.enabled():result=purification_tower.extend_wall_cache(result)
    return result


def level_condition(level, condition):
    return f'AND = {{ check_variable = {{ building_level@APDC_isolation_wall = {level} }} {condition} }}'


def signed_condition(sign):
    import purification_tower
    if purification_tower.enabled():return purification_tower.signed_condition(sign)
    variants = ' '.join(level_condition(n, f'check_variable = {{ APDC_wall_weekly_{n} {sign} 0 }}') for n in range(11))
    return f'OR = {{ AND = {{ NOT = {{ has_state_flag = {FLAG} }} check_variable = {{ APDC_pollution_weekly {sign} 0 }} }} AND = {{ has_state_flag = {FLAG} OR = {{ {variants} }} }} }}'


def presentation(writer=put):
    source = (ROOT / 'common/scripted_localisation/APDC_pollution.txt').read_text('utf8')
    source_nodes = {n.val('name'): n for n in parse(source) if n.key == 'defined_text'}
    loc = []
    def defined(name, cases):
        loc.append(f'defined_text = {{ name = {name}')
        for condition, key in cases:
            loc.append(' text = { ' + (f'trigger = {{ {condition} }} ' if condition else '') + f'localization_key = {key} }}')
        loc.append('}')
    weekly = []
    for n in range(11):
        for sign, suffix in (('>', 'POSITIVE'), ('<', 'NEGATIVE')):
            weekly.append((f'has_state_flag = {FLAG} ' + level_condition(n, f'check_variable = {{ APDC_wall_weekly_{n} {sign} 0 }}'), f'APDC_WALL_WEEKLY_{suffix}_{n}'))
    weekly += [(f'NOT = {{ has_state_flag = {FLAG} }} check_variable = {{ APDC_pollution_weekly > 0 }}', 'APDC_POLLUTION_WEEKLY_POSITIVE'),
               (f'NOT = {{ has_state_flag = {FLAG} }} check_variable = {{ APDC_pollution_weekly < 0 }}', 'APDC_POLLUTION_WEEKLY_NEGATIVE'),
               (None, 'APDC_POLLUTION_WEEKLY_ZERO')]
    defined('APDC_wall_weekly_live', weekly)
    for kind, count in SOURCE_LIMITS.items():
        for i in range(count):
            eligible = ' '.join(level_condition(n, f'check_variable = {{ APDC_wall_{kind}_amounts_{n}^{i} > 0 }}') for n in range(11))
            old_array = 'APDC_pollution_sources' if kind == 'land' else 'APDC_pollution_sea_sources'
            old_key = f'APDC_POLLUTION_SOURCE_{i}' if kind == 'land' else f'APDC_POLLUTION_SEA_SOURCE_{i}'
            defined(f'APDC_wall_{kind}_source_{i}', [(f'has_state_flag = {FLAG} check_variable = {{ APDC_wall_raw_{kind}_sources^num > {i} }} OR = {{ {eligible} }}', f'APDC_WALL_{kind.upper()}_SOURCE_{i}'),
                                                    (f'NOT = {{ has_state_flag = {FLAG} }} check_variable = {{ {old_array}^num > {i} }}', old_key),
                                                    (None, 'APDC_POLLUTION_EMPTY')])
            defined(f'APDC_wall_{kind}_amount_{i}', [(f'check_variable = {{ building_level@APDC_isolation_wall = {n} }}', f'APDC_WALL_{kind.upper()}_AMOUNT_{n}_{i}') for n in range(11)] + [(None, 'APDC_POLLUTION_EMPTY')])
            if kind == 'sea':
                node = source_nodes[f'APDC_pollution_sea_name_{i}']
                loc.append(source[node.start:node.end].replace(f'APDC_pollution_sea_name_{i}', f'APDC_wall_sea_name_{i}').replace('APDC_pollution_sea_sources^', 'APDC_wall_raw_sea_sources^'))
    visible = ' '.join(level_condition(n, f'OR = {{ check_variable = {{ APDC_wall_weekly_{n} > 0 }} check_variable = {{ APDC_wall_weekly_{n} < 0 }} check_variable = {{ APDC_wall_source_count_{n} > 0 }} }}') for n in range(11))
    legacy = f'AND = {{ NOT = {{ has_state_flag = {FLAG} }} OR = {{ check_variable = {{ APDC_pollution_weekly > 0 }} check_variable = {{ APDC_pollution_weekly < 0 }} check_variable = {{ APDC_pollution_sources^num > 0 }} check_variable = {{ APDC_pollution_sea_sources^num > 0 }} }} }}'
    defined('APDCWallLiveWeeklyTooltip', [(f'OR = {{ {legacy} AND = {{ has_state_flag = {FLAG} OR = {{ {visible} }} }} }}', 'APDC_POLLUTION_WEEKLY_BODY'), (None, 'APDC_POLLUTION_EMPTY')])
    writer('common/scripted_localisation/APDC_isolation_wall_preview.txt', '\n'.join(loc) + '\n')
    for language in LANGUAGES:
        path = ROOT / f'localisation/{language}/APDC_pollution_l_{language}.yml'
        text = path.read_text('utf-8-sig')
        entries = dict(re.findall(r'^\s*(\w+):0 "(.*)"\s*$', text, re.M))
        body = entries['APDC_POLLUTION_WEEKLY_BODY']
        body = re.sub(r'\[APDC_pollution_source_(\d+)\]', r'[APDC_wall_land_source_\1]', body)
        body = re.sub(r'\[APDC_pollution_sea_source_(\d+)\]', r'[APDC_wall_sea_source_\1]', body)
        changes = {'APDC_POLLUTION_WEEKLY_BODY': body,
                   'APDC_POLLUTION_WEEKLY_VALUE': '[APDC_wall_weekly_live]',
                   'APDC_POLLUTION_WEEKLY_TOOLTIP': '[APDCWallLiveWeeklyTooltip]'}
        for key, value in changes.items():
            text = re.sub(r'(?m)^(\s*' + key + r':0 ")[^"\n]*("\s*)$', lambda m: m[1] + value + m[2], text)
        added = {}
        for n in range(11):
            added[f'APDC_WALL_WEEKLY_POSITIVE_{n}'] = f'\u00a7R+[?APDC_wall_weekly_{n}|2]%\u00a7!'
            added[f'APDC_WALL_WEEKLY_NEGATIVE_{n}'] = f'\u00a7G[?APDC_wall_weekly_{n}|2]%\u00a7!'
        for kind, count in SOURCE_LIMITS.items():
            for i in range(count):
                key = f'APDC_POLLUTION_SOURCE_{i}' if kind == 'land' else f'APDC_POLLUTION_SEA_SOURCE_{i}'
                value = entries[key]
                if kind == 'land':
                    value = value.replace('APDC_pollution_sources^', 'APDC_wall_raw_land_sources^')
                    value = value.replace(f'[?APDC_pollution_amounts^{i}|2]', f'[APDC_wall_land_amount_{i}]')
                else:
                    value = value.replace(f'[APDC_pollution_sea_name_{i}]', f'[APDC_wall_sea_name_{i}]')
                    value = value.replace(f'[?APDC_pollution_sea_amounts^{i}|2]', f'[APDC_wall_sea_amount_{i}]')
                added[f'APDC_WALL_{kind.upper()}_SOURCE_{i}'] = value
                for n in range(11):
                    added[f'APDC_WALL_{kind.upper()}_AMOUNT_{n}_{i}'] = f'[?APDC_wall_{kind}_amounts_{n}^{i}|2]'
        text = re.sub(r'(?m)^\s*APDC_WALL_[A-Z0-9_]+:0[^\n]*\n?', '', text)
        text = text.rstrip() + '\n' + ''.join(f' {k}:0 "{v}"\n' for k, v in added.items())
        writer(path, b'\xef\xbb\xbf' + text.encode('utf8'))
    path = ROOT / 'common/scripted_guis/APDC_pollution.txt'
    text = path.read_text('utf8')
    # This selected-state-only GUI must observe native construction immediately;
    # global pollution_revision changes only on script refreshes, not completion.
    text = re.sub(r'(?m)^\s*dirty = global\.APDC_pollution_revision\s*\n', '\n', text)
    edits = []
    from pollution_cap import RIGHT_ARROW_CAP
    for node in walk(parse(text)):
        if node.key in ('pollution_left_visible', 'pollution_right_visible'):
            sign = '<' if node.key == 'pollution_left_visible' else '>'
            cap = f'{RIGHT_ARROW_CAP} ' if sign == '>' and 'pollution_cap_visible' in text else ''
            edits.append((node.start, node.end, node.key + ' = { NOT = { has_state_flag = APDC_pollution_black } ' + cap + signed_condition(sign) + ' }'))
    writer(path, patches(text, edits))
    import purification_tower
    if purification_tower.enabled():purification_tower.presentation(writer)


def apply():
    import isolation_wall as wall
    put(RUNTIME, runtime())
    for rel, fn in [('common/scripted_effects/APDC_pollution.txt', extend_land_backend),
                    ('common/scripted_effects/APDC_sea_pollution.txt', extend_sea_backend),
                    ('common/scripted_effects/APDC_isolation_wall.txt', extend_wall_backend)]:
        put(rel, fn((ROOT / rel).read_text('utf8')))
    presentation()
    print('WALL_LIVE_PREVIEWS_INSTALLED')


def check(output=None):
    import isolation_wall as wall
    assert (ROOT / RUNTIME).read_text('utf8') == runtime()
    for rel, fn in [('common/scripted_effects/APDC_pollution.txt', wall.extend_land_backend),
                    ('common/scripted_effects/APDC_sea_pollution.txt', wall.extend_sea_backend),
                    ('common/scripted_effects/APDC_isolation_wall.txt', extend_wall_backend)]:
        text = (ROOT / rel).read_text('utf8')
        parse(text)
        assert fn(text) == text, rel
    def unchanged(rel, data):
        p = Path(rel)
        p = p if p.is_absolute() else ROOT / p
        data = data.encode('utf8') if isinstance(data, str) else data
        assert p.read_bytes() == data, p
    import purification_tower
    if purification_tower.enabled():purification_tower.presentation(unchanged)
    else:presentation(unchanged)
    for rel in (RUNTIME, 'common/scripted_localisation/APDC_isolation_wall_preview.txt', 'common/scripted_guis/APDC_pollution.txt'):
        parse((ROOT / rel).read_text('utf8'))
    backup = Path((REPORT / 'backup-path.txt').read_text('utf8').strip())
    protected = json.loads((backup / 'protected-sha256.json').read_text('utf8'))
    changed = [p for p,h in protected.items() if not (ROOT/p).exists() or
               hashlib.sha256((ROOT/p).read_bytes()).hexdigest() != h]
    import isolation_wall_province
    approved_hooks = [p for p in changed if isolation_wall_province.enabled()
                      and isolation_wall_province.acknowledged_preview_change(p, protected[p])]
    import isolation_wall_size
    approved_sizes = [p for p in changed if isolation_wall_size.acknowledged_change(p, protected[p])]
    import isolation_wall_lakes
    approved_lakes = [p for p in changed if isolation_wall_lakes.acknowledged_change(p, protected[p])]
    import isolation_wall_province_icon
    approved_icons = [p for p in changed if isolation_wall_province_icon.acknowledged_change(p, protected[p])]
    assert set(changed) == set(approved_hooks + approved_sizes + approved_lakes + approved_icons), changed
    for language in LANGUAGES:
        data = (ROOT / f'localisation/{language}/APDC_pollution_l_{language}.yml').read_bytes()
        assert data.startswith(b'\xef\xbb\xbf')
        keys = re.findall(r'^\s*(\w+):0', data.decode('utf-8-sig'), re.M)
        assert len(keys) == len(set(keys))
    # Read the currently installed topology, rather than trusting a historic
    # neighbour maximum. Fail if a future map would exceed the explicit slots.
    maxima = {}
    for kind, rel, effect, array in (
            ('land', 'APDC_pollution_neighbors.txt', 'APDC_pollution_install_neighbors', 'PREV.APDC_pollution_neighbors'),
            ('sea', 'APDC_sea_pollution.txt', 'APDC_sea_pollution_install_neighbors', 'APDC_pollution_sea_neighbors')):
        body = next(n for n in parse((ROOT / 'common/scripted_effects' / rel).read_text('utf8')) if n.key == effect)
        counts = [sum(n.key == 'add_to_array' and n.val('array') == array for n in walk(state.children))
                  for state in body.children if state.key.isdigit()]
        maxima[kind] = max(counts)
        assert maxima[kind] <= SOURCE_LIMITS[kind], (kind, maxima[kind], SOURCE_LIMITS[kind])
    result = {'passed': True, 'all_11_native_wall_levels': True, 'captures_before_threshold': True,
              'no_new_pollution_tick': True, 'generator_idempotent': True, 'ten_languages': True,
              'models_topology_shader_building_definition_unchanged': not changed,
              'later_approved_province_modifier_hooks': approved_hooks,
              'later_approved_half_size_assets': len(approved_sizes),
              'later_approved_lake_files':len(approved_lakes), 'current_neighbor_maxima': maxima}
    REPORT.mkdir(parents=True, exist_ok=True)
    (output or REPORT / 'static-validation.json').write_text(json.dumps(result, indent=2) + '\n', 'utf8')
    print(json.dumps(result))


def prepare(profile):
    from sea_pollution import private_profile
    from isolation_wall_qa import expect
    private_profile(profile)
    fixture = ['log = "QA_WALL LIVE_BEGIN"',
               expect('live_initialized', f'has_global_flag = APDC_pollution_ready_v1 65 = {{ has_state_flag = {FLAG} }}'),
               'set_variable = { global.QA_live_weeks = global.APDC_sea_pollution_weeks }',
               'set_variable = { global.QA_live_sea = global.APDC_sea_pollution^16 }']
    for sid in (64,65):
        fixture.append(f'{sid} = {{ set_variable = {{ QA_live_old_pollution = APDC_pollution }} set_variable = {{ QA_live_old_wall = building_level@APDC_isolation_wall }} }}')
    fixture += ['64 = { set_variable = { APDC_pollution = 30 } }',
                '65 = { clear_array = APDC_pollution_neighbors clear_array = APDC_pollution_sea_neighbors set_variable = { APDC_pollution = 10 } set_building_level = { type = APDC_isolation_wall level = 0 } }',
                '64 = { add_to_array = { array = 65.APDC_pollution_neighbors value = THIS } }',
                '65 = { APDC_pollution_preview = yes }']
    fixture.append(expect('base_land_forecast', '65 = { check_variable = { APDC_pollution_weekly = 0.4 } check_variable = { APDC_wall_weekly_0 = 0.4 } }'))
    fixture.append('65 = { log = "QA_WALL CACHE raw=[?APDC_wall_raw_land_amounts^0] level=[?APDC_wall_raw_land_levels^0] count=[?APDC_wall_source_count_0] w0=[?APDC_wall_weekly_0] w1=[?APDC_wall_weekly_1]" }')
    # Native construction changes the building; intentionally do not refresh
    # previews or run a daily/weekly tick before checking the UI expressions.
    fixture.append('65 = { add_building_construction = { type = APDC_isolation_wall level = 1 instant_build = yes } }')
    fixture.append(expect('completion_no_tick_land', '65 = { check_variable = { building_level@APDC_isolation_wall = 1 } check_variable = { APDC_wall_preview_level = 0 } check_variable = { APDC_wall_weekly_1 = 0.36 } check_variable = { APDC_pollution = 10 } }'))
    fixture.append('65 = { log = "QA_WALL UI_LAND_L1 value=[APDC_wall_weekly_live] source=[APDC_wall_land_source_0]" }')
    fixture.append('65 = { add_building_construction = { type = APDC_isolation_wall level = 9 instant_build = yes } }')
    fixture.append(expect('completion_full_wall_no_tick', '65 = { check_variable = { building_level@APDC_isolation_wall = 10 } check_variable = { APDC_wall_weekly_10 = 0 } check_variable = { APDC_wall_source_count_10 = 0 } }'))
    fixture.append('65 = { log = "QA_WALL UI_FULL_WALL value=[APDC_wall_weekly_live] source=[APDC_wall_land_source_0] tooltip=[APDCWallLiveWeeklyTooltip]" }')
    fixture += ['65 = { set_building_level = { type = APDC_isolation_wall level = 0 } }',
                '65 = { log = "QA_WALL UI_REMOVED_WALL value=[APDC_wall_weekly_live]" }',
                '65 = { add_building_construction = { type = APDC_isolation_wall level = 1 instant_build = yes } }',
                'APDC_wall_models_refresh_all = yes']
    fixture.append(expect('model_cache_does_not_swallow_preview', '65 = { check_variable = { APDC_wall_cached_level = 1 } check_variable = { APDC_wall_preview_level = 0 } }'))
    fixture.append('APDC_wall_daily = yes')
    fixture.append(expect('daily_sync_uses_independent_cache', '65 = { check_variable = { APDC_pollution_weekly = 0.36 } check_variable = { APDC_wall_preview_level = 1 } }'))
    fixture += ['65 = { clear_array = APDC_pollution_neighbors add_to_array = { array = APDC_pollution_sea_neighbors value = 16 } set_building_level = { type = APDC_isolation_wall level = 0 } }',
                'set_variable = { global.APDC_sea_pollution^16 = 12 }',
                '65 = { APDC_pollution_preview = yes add_building_construction = { type = APDC_isolation_wall level = 5 instant_build = yes } }']
    fixture.append(expect('sea_threshold_equal_on_completion', '65 = { check_variable = { building_level@APDC_isolation_wall = 5 } check_variable = { APDC_wall_weekly_5 = 0.01 } check_variable = { APDC_wall_source_count_5 = 1 } }'))
    fixture.append('65 = { log = "QA_WALL UI_SEA_L5 value=[APDC_wall_weekly_live] source=[APDC_wall_sea_source_0]" add_building_construction = { type = APDC_isolation_wall level = 1 instant_build = yes } }')
    fixture.append(expect('sea_threshold_below_on_upgrade', '65 = { check_variable = { building_level@APDC_isolation_wall = 6 } check_variable = { APDC_wall_weekly_6 = 0 } check_variable = { APDC_wall_source_count_6 = 0 } }'))
    fixture.append('65 = { log = "QA_WALL UI_SEA_L6 value=[APDC_wall_weekly_live] source=[APDC_wall_sea_source_0]" }')
    fixture += ['64 = { set_variable = { APDC_pollution = 10.5 } add_to_array = { array = 65.APDC_pollution_neighbors value = THIS } }',
                '65 = { clear_array = APDC_pollution_sea_neighbors set_building_level = { type = APDC_isolation_wall level = 0 } APDC_pollution_preview = yes add_building_construction = { type = APDC_isolation_wall level = 1 instant_build = yes } }']
    fixture.append(expect('land_threshold_drops_immediately', '65 = { check_variable = { APDC_wall_weekly_0 = 0.01 } check_variable = { APDC_wall_weekly_1 = 0 } check_variable = { APDC_wall_source_count_1 = 0 } }'))
    fixture.append('65 = { log = "QA_WALL UI_LAND_THRESHOLD value=[APDC_wall_weekly_live] source=[APDC_wall_land_source_0]" }')
    fixture += ['64 = { set_variable = { APDC_pollution = 30 } }',
                '65 = { set_building_level = { type = APDC_isolation_wall level = 0 } APDC_pollution_preview = yes add_to_variable = { APDC_pollution_weekly = -0.5 } APDC_wall_cache_live_previews = yes add_building_construction = { type = APDC_isolation_wall level = 1 instant_build = yes } }']
    fixture.append(expect('other_weekly_sources_preserved', '65 = { check_variable = { APDC_wall_weekly_0 = -0.1 } check_variable = { APDC_wall_weekly_1 = -0.14 } check_variable = { APDC_wall_weekly_10 = -0.5 } }'))
    fixture.append('65 = { log = "QA_WALL UI_NEGATIVE value=[APDC_wall_weekly_live]" }')
    fixture.append(expect('forecast_never_advances_pollution', '65 = { check_variable = { APDC_pollution = 10 } } check_variable = { global.APDC_sea_pollution_weeks = global.QA_live_weeks }'))
    fixture.append('set_variable = { global.APDC_sea_pollution^16 = global.QA_live_sea }')
    for sid in (64,65):
        fixture.append(f'{sid} = {{ set_variable = {{ APDC_pollution = QA_live_old_pollution }} set_building_level = {{ type = APDC_isolation_wall level = 0 }} set_building_level = {{ type = APDC_isolation_wall level = QA_live_old_wall }} }}')
    fixture += ['APDC_pollution_install_neighbors = yes APDC_sea_pollution_install_neighbors = yes',
                'every_state = { APDC_pollution_preview = yes } APDC_sea_pollution_preview_all = yes APDC_wall_models_refresh_all = yes',
                'log = "QA_WALL LIVE_DONE"']
    script = 'add_namespace = QA_wall\ncountry_event = { id = QA_wall.9001 hidden = yes is_triggered_only = yes immediate = {\n' + '\n'.join(fixture) + '\n} }\n'
    parse(script)
    (profile / 'driver/events/QA_wall.txt').write_text(script, 'utf8')
    (profile / 'driver/common/on_actions/zzzz_QA_wall.txt').write_text('on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_global_flag = QA_wall_live_started } } set_global_flag = QA_wall_live_started country_event = { id = QA_wall.9001 hours = 1 } } } } }\n', 'utf8')
    print(profile)


def verify(profile):
    import isolation_wall as wall
    import isolation_wall_qa as qa
    log = (profile / 'logs/game.log').read_text('utf-8-sig', errors='replace')
    expected = {'LAND_L1': '0.36', 'FULL_WALL': '0.00', 'REMOVED_WALL': '0.40',
                'SEA_L5': '0.01', 'SEA_L6': '0.00', 'LAND_THRESHOLD': '0.00', 'NEGATIVE': '-0.14'}
    ui = {}
    for label, value in expected.items():
        line = next(line for line in log.splitlines() if 'QA_WALL UI_' + label + ' ' in line)
        assert value in line, (label, line)
        assert '[APDC_' not in line, line
        if label in ('FULL_WALL', 'SEA_L6', 'LAND_THRESHOLD'):
            assert re.search(r'source=\s*(?:tooltip=\s*)?$', line), line
        ui[label] = line
    wall.REPORT = REPORT
    qa.verify(profile)
    result = json.loads((REPORT / 'runtime-validation.json').read_text('utf8'))
    # Compare every saved forecast with an independent decimal calculation.
    # This covers all levels and multiple simultaneous sources, beyond the
    # construction/threshold fixtures above.
    from decimal import Decimal, ROUND_DOWN
    from audit_political_save import section, records
    saved = (profile / 'save games/autosave.hoi4').read_text('utf-8-sig')
    quant = Decimal('.00001')
    checked = 0
    for sid, body in records(section(saved, 'states'), r'^\t(\d+)=\{'):
        state = parse(body)[0]
        values = {n.key: Decimal(n.value) for n in state.get('variables').children if n.value is not None}
        flags = {n.key for n in state.get('flags').children} if state.get('flags') else set()
        own = values['apdc_pollution']
        other = values['apdc_pollution_weekly'] - values['apdc_pollution_diffusion']
        for level in range(11):
            factor = Decimal(10 - level) / 10
            accepted, ceiling = [], own
            for kind in SOURCE_LIMITS:
                prefix = 'apdc_wall_raw_' + kind
                count = int(values.get(prefix + '_amounts^num', 0))
                assert count <= SOURCE_LIMITS[kind], (sid, kind, count)
                assert int(values.get(f'apdc_wall_{kind}_amounts_{level}^num', 0)) == count
                for i in range(count):
                    amount = (values[f'{prefix}_amounts^{i}'] * factor).quantize(quant, rounding=ROUND_DOWN)
                    if amount < Decimal('.01'):
                        amount = Decimal(0)
                    else:
                        accepted.append(amount)
                        ceiling = max(ceiling, values[f'{prefix}_levels^{i}'])
                    assert values[f'apdc_wall_{kind}_amounts_{level}^{i}'] == amount, (sid, kind, level, i)
            headroom = ((ceiling - own) * factor).quantize(quant, rounding=ROUND_DOWN)
            expected = min(sum(accepted, Decimal(0)), headroom) + other
            if 'APDC_pollution_black' in flags:
                expected = Decimal(0)
            assert abs(values[f'apdc_wall_weekly_{level}'] - expected) <= quant, (sid, level, expected)
            assert int(values[f'apdc_wall_source_count_{level}']) == len(accepted), (sid, level)
            checked += 1
    result.update(native_completion_without_preview_tick=True, ui_log_values=ui,
                  native_level_reads_in_localisation=True, no_added_weekly_tick=True,
                  independently_verified_saved_forecasts=checked)
    (REPORT / 'runtime-validation.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', 'utf8')
    print('LIVE_COMPLETION_AND_UI_VERIFIED')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--apply', action='store_true')
    p.add_argument('--prepare', type=Path)
    p.add_argument('--verify', type=Path)
    a = p.parse_args()
    if a.prepare:
        prepare(a.prepare)
        return
    if a.verify:
        verify(a.verify)
        return
    if a.apply:
        apply()
    check()


if __name__ == '__main__':
    main()
