"""Native province combat modifiers following the isolation-wall pillar flags."""
from pathlib import Path
from collections import defaultdict
import argparse
import hashlib
import json
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'tools/unit_overhaul')]
from cw import parse, walk
import isolation_wall as wall

REPORT = ROOT / 'docs/isolation-wall/20261123-province-modifiers'
EFFECTS = 'common/scripted_effects/APDC_isolation_wall_province.txt'
MODIFIERS = 'common/modifiers/APDC_isolation_wall_province.txt'
READY = 'APDC_wall_province_modifiers_ready_v1'
PREFIX = 'APDC_wall_position_'
VALUES = {'dig_in_speed_factor': .03, 'max_dig_in_factor': .02,
          'army_defence_factor': .04, 'army_attack_factor': -.04}
NAMES = {
    'simp_chinese': '隔离墙', 'english': 'Isolation Wall',
    'french': 'Mur d’isolement', 'german': 'Isolationsmauer',
    'spanish': 'Muro de aislamiento', 'braz_por': 'Muro de isolamento',
    'polish': 'Mur izolacyjny', 'russian': 'Изоляционная стена',
    'japanese': '隔離壁', 'korean': '격리벽',
}


def enabled():
    return (ROOT / EFFECTS).is_file()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def backup():
    return Path((REPORT / 'backup-path.txt').read_text('utf8').strip())


def put(rel, data):
    rel = Path(rel)
    rel = rel.relative_to(ROOT) if rel.is_absolute() else rel
    path = ROOT / rel
    data = data.encode('utf-8-sig' if path.suffix == '.yml' else 'utf8') if isinstance(data, str) else data
    if path.exists() and path.read_bytes() == data:
        return
    original = backup() / 'original' / rel
    before = json.loads((backup() / 'before-sha256.json').read_text('utf8'))
    if rel.as_posix() in before:
        assert original.is_file() and sha(original) == before[rel.as_posix()]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    ledger = backup() / 'writes.json'
    writes = json.loads(ledger.read_text('utf8')) if ledger.exists() else {}
    writes[rel.as_posix()] = {'before': before.get(rel.as_posix()), 'after': sha(path)}
    ledger.write_text(json.dumps(writes, indent=2) + '\n', 'utf8')


def extend_models(text):
    """One hook after the existing world pillar/edge refresh; no geometry edits."""
    matches = list(re.finditer(r'(?m)^APDC_wall_models_refresh_all = \{[^\r\n]*\}$', text))
    assert len(matches) == 1
    match = matches[0]
    line = match.group()
    if 'APDC_wall_province_modifiers_refresh = yes' in line:
        return text
    anchor = 'APDC_wall_models_update_edges = yes'
    assert line.count(anchor) == 1
    line = line.replace(anchor, anchor + ' APDC_wall_province_modifiers_refresh = yes')
    return text[:match.start()] + line + text[match.end():]


def extend_wall_backend(text):
    # Old saves get one normal model/predicate refresh on the first daily pulse.
    if f'NOT = {{ has_global_flag = {READY} }}' in text:
        return text
    anchor = 'NOT = { has_global_flag = APDC_wall_facing_ready_v2 }'
    assert text.count(anchor) == 1
    return text.replace(anchor, anchor + f' NOT = {{ has_global_flag = {READY} }}')


def acknowledged_preview_change(rel, expected_hash):
    """Accept only this exact hook in an earlier feature's preservation check."""
    if rel != 'common/scripted_effects/APDC_isolation_wall_models.txt':
        return False
    data = (ROOT / rel).read_bytes()
    hook = b' APDC_wall_province_modifiers_refresh = yes'
    return data.count(hook) == 1 and hashlib.sha256(data.replace(hook, b'', 1)).hexdigest() == expected_hash


def definitions():
    return ''.join(PREFIX + str(n) + ' = {\n' + ''.join(
        f' {key} = {value*n:.2f}\n' for key, value in VALUES.items()) + '}\n' for n in range(1, 11))


def runtime(topo):
    states = defaultdict(list)
    for pid, data in topo['provinces'].items():
        states[data['state']].append(int(pid))
    all_tiers = ' '.join(PREFIX + str(n) for n in range(1, 11))
    lines = ['# World scope. Use exactly the pillar flags from the preceding model refresh.',
             '# Province-only native static modifiers; never add a state/country modifier.',
             '# Resolve the province and tier only when its modifier actually changes.',
             'APDC_wall_remove_province_tiers = {',
             ' meta_effect = {',
             f'  text = {{ remove_province_modifier = {{ static_modifiers = {{ {all_tiers} }} province = [PROVINCE] }} }}',
             '  PROVINCE = "[?APDC_wall_modifier_province|0..]"',
             ' }',
             '}',
             'APDC_wall_add_province_tier = {',
             ' meta_effect = {',
             f'  text = {{ add_province_modifier = {{ static_modifiers = {{ {PREFIX}[TIER] }} province = [PROVINCE] }} }}',
             '  PROVINCE = "[?APDC_wall_modifier_province|0..]"',
             '  TIER = "[?building_level@APDC_isolation_wall|0..]"',
             ' }',
             '}',
             'APDC_wall_province_modifiers_refresh = {',
             ' if = { limit = { has_global_flag = APDC_pollution_ready_v1 }']
    for sid, pids in sorted(states.items()):
        lines.append(f'  {sid} = {{')
        for pid in sorted(pids):
            cache = f'APDC_wall_province_level_{pid}'
            lines += [f'   if = {{ limit = {{ has_state_flag = APDC_wall_p{pid} check_variable = {{ building_level@APDC_isolation_wall > 0 }} }}',
                      f'    if = {{ limit = {{ NOT = {{ check_variable = {{ {cache} = building_level@APDC_isolation_wall }} }} }}',
                      f'     set_temp_variable = {{ APDC_wall_modifier_province = {pid} }}',
                      '     APDC_wall_remove_province_tiers = yes APDC_wall_add_province_tier = yes']
            lines += [f'     set_variable = {{ {cache} = building_level@APDC_isolation_wall }}',
                      '    }', f'   }} else_if = {{ limit = {{ check_variable = {{ {cache} > 0 }} }}',
                      f'    set_temp_variable = {{ APDC_wall_modifier_province = {pid} }}',
                      '    APDC_wall_remove_province_tiers = yes', f'    set_variable = {{ {cache} = 0 }}', '   }']
        lines.append('  }')
    lines += [f'  set_global_flag = {READY}', ' }', '}']
    from regional_weekly import wall_provinces
    return wall_provinces('\n'.join(lines) + '\n')


def install():
    topo = json.loads((wall.ASSETS / 'topology.json').read_text('utf8'))
    put(MODIFIERS, definitions())
    put(EFFECTS, runtime(topo))
    import isolation_wall_province_icon as presentation
    if presentation.enabled():
        presentation.install()
    else:
        for lang, name in NAMES.items():
            put(f'localisation/{lang}/APDC_isolation_wall_province_l_{lang}.yml',
                'l_' + lang + ':\n' + ''.join(f' {PREFIX}{n}:0 "{name}"\n' for n in range(1, 11)))
    for rel, fn in [('common/scripted_effects/APDC_isolation_wall_models.txt', extend_models),
                    ('common/scripted_effects/APDC_isolation_wall.txt', extend_wall_backend)]:
        put(rel, fn((ROOT / rel).read_text('utf8')))


def check():
    topo = json.loads((wall.ASSETS / 'topology.json').read_text('utf8'))
    assert (ROOT / EFFECTS).read_text('utf8') == runtime(topo)
    assert (ROOT / MODIFIERS).read_text('utf8') == definitions()
    # The generated effects are large but regular. Validate each province's
    # branch separately, avoiding a full in-memory token tree for the world.
    effect = (ROOT / EFFECTS).read_text('utf8')
    assert effect.count('{') == effect.count('}')
    chunks = re.findall(r'(?ms)^   if = .*?^   }$', effect)
    assert len(chunks) == len(topo['provinces'])
    for chunk in chunks:
        parse(chunk)
        pid = re.search(r'has_state_flag = APDC_wall_p(\d+)', chunk)[1]
        assert chunk.count('APDC_wall_add_province_tier = yes') == 1
        assert chunk.count('APDC_wall_remove_province_tiers = yes') == 2
        assert len(re.findall(r'APDC_wall_modifier_province = ' + pid + r'\b', chunk)) == 2
        assert 'add_dynamic_modifier' not in chunk
    parse((ROOT / MODIFIERS).read_text('utf8'))
    models = (ROOT / 'common/scripted_effects/APDC_isolation_wall_models.txt').read_text('utf8')
    old_models = (backup() / 'original/common/scripted_effects/APDC_isolation_wall_models.txt').read_text('utf8')
    import isolation_wall_lakes
    if isolation_wall_lakes.enabled():assert isolation_wall_lakes.generated_models_current(topo)
    else:assert models == extend_models(old_models)
    assert extend_models(models) == models
    backend = (ROOT / 'common/scripted_effects/APDC_isolation_wall.txt').read_text('utf8')
    assert extend_wall_backend(backend) == backend
    expected_backend=extend_wall_backend((backup() / 'original/common/scripted_effects/APDC_isolation_wall.txt').read_text('utf8'))
    if isolation_wall_lakes.enabled():expected_backend=isolation_wall_lakes.extend_wall_backend(expected_backend)
    assert backend == expected_backend
    for lang in NAMES:
        data = (ROOT / f'localisation/{lang}/APDC_isolation_wall_province_l_{lang}.yml').read_bytes()
        assert data.startswith(b'\xef\xbb\xbf')
        assert len(re.findall(r'^ ' + PREFIX + r'\d+:0', data.decode('utf-8-sig'), re.M)) == 10
    protected = json.loads((backup() / 'protected-sha256.json').read_text('utf8'))
    changed = [p for p, h in protected.items() if not (ROOT/p).exists() or sha(ROOT/p) != h]
    import isolation_wall_size
    approved_sizes = [p for p in changed if isolation_wall_size.acknowledged_change(p, protected[p])]
    approved_lakes = [p for p in changed if isolation_wall_lakes.acknowledged_change(p, protected[p])]
    import isolation_wall_province_icon as presentation
    approved_icons = [p for p in changed if presentation.acknowledged_change(p, protected[p])]
    assert set(changed) == set(approved_sizes+approved_lakes+approved_icons), changed
    import isolation_wall_preview
    isolation_wall_preview.check(REPORT / 'preview-compatibility.json')
    result = {'passed': True, 'candidate_provinces': len(chunks), 'native_tiers': 10,
              'per_level': VALUES, 'uses_exact_existing_pillar_flags': True,
              'only_province_static_modifiers': True, 'tier_replacement_and_removal': True,
              'models_changed_only_by_refresh_hook': not isolation_wall_lakes.enabled(), 'ten_languages': True,
              'generator_extensions_idempotent': True, 'protected_files_unchanged': len(protected)-len(changed),
              'later_approved_half_size_assets': len(approved_sizes), 'later_approved_lake_files':len(approved_lakes)}
    (REPORT / 'static-validation.json').write_text(json.dumps(result, indent=2) + '\n', 'utf8')
    print(json.dumps(result))


def expect(label, condition):
    return f'if = {{ limit = {{ {condition} }} log = "QA_WALL PASS {label}" }} else = {{ log = "QA_WALL FAIL {label}" }}'


def prepare(profile):
    from sea_pollution import private_profile
    private_profile(profile)
    body = ['log = "QA_WALL PROVINCE_BEGIN"',
            expect('province_system_initialized', f'has_global_flag = {READY}'),
            'set_variable = { global.QA_wall_province_weeks = global.APDC_sea_pollution_weeks }',
            'set_variable = { global.QA_wall_province_sea = global.APDC_sea_pollution^173 }']
    for sid in (64, 65, 68, 1301):
        body.append(f'{sid} = {{ set_variable = {{ QA_wall_province_pollution = APDC_pollution }} set_variable = {{ QA_wall_province_building = building_level@APDC_isolation_wall }} }}')
    body += ['65 = { set_variable = { APDC_pollution = 99 } set_building_level = { type = APDC_isolation_wall level = 0 } }',
             '64 = { set_variable = { APDC_pollution = 100 } }',
             'APDC_wall_models_refresh_all = yes',
             expect('no_wall_no_modifier', '65 = { NOT = { has_state_flag = APDC_wall_p6441 } check_variable = { APDC_wall_province_level_6441 = 0 } }')]
    for n in range(1, 11):
        body += ['65 = { add_building_construction = { type = APDC_isolation_wall level = 1 instant_build = yes } }',
                 'APDC_wall_daily = yes',
                 expect(f'native_tier_{n}', f'65 = {{ has_state_flag = APDC_wall_p6441 check_variable = {{ APDC_wall_province_level_6441 = {n} }} check_variable = {{ building_level@APDC_isolation_wall = {n} }} }}')]
    body += ['68 = { set_variable = { APDC_pollution = 100 } } APDC_wall_models_refresh_all = yes APDC_wall_models_refresh_all = yes',
             expect('multiple_sources_one_tier', '65 = { has_state_flag = APDC_wall_p9535 check_variable = { APDC_wall_province_level_9535 = 10 } }'),
             '64 = { set_variable = { APDC_pollution = 99 } } APDC_wall_models_refresh_all = yes',
             expect('removed_pillar_removes_modifier', '65 = { NOT = { has_state_flag = APDC_wall_p6441 } check_variable = { APDC_wall_province_level_6441 = 0 } }'),
             '65 = { set_building_level = { type = APDC_isolation_wall level = 0 } } APDC_wall_daily = yes',
             expect('demolition_removes_modifier', '65 = { NOT = { has_state_flag = APDC_wall_p9535 } check_variable = { APDC_wall_province_level_9535 = 0 } }'),
             '1301 = { set_variable = { APDC_pollution = 99 } set_building_level = { type = APDC_isolation_wall level = 0 } add_building_construction = { type = APDC_isolation_wall level = 3 instant_build = yes } }',
             'set_variable = { global.APDC_sea_pollution^173 = 100 } APDC_wall_models_refresh_all = yes',
             expect('sea_pillar_gets_modifier', '1301 = { has_state_flag = APDC_wall_p14 check_variable = { APDC_wall_province_level_14 = 3 } }'),
             'set_variable = { global.APDC_sea_pollution^173 = 99 } APDC_wall_models_refresh_all = yes',
             expect('sea_source_equal_removes_modifier', '1301 = { NOT = { has_state_flag = APDC_wall_p14 } check_variable = { APDC_wall_province_level_14 = 0 } }'),
             f'clr_global_flag = {READY}',
             '64 = { set_variable = { APDC_pollution = 100 } } 65 = { add_building_construction = { type = APDC_isolation_wall level = 1 instant_build = yes } } APDC_wall_daily = yes',
             expect('old_save_daily_migration', f'has_global_flag = {READY} 65 = {{ has_state_flag = APDC_wall_p6441 check_variable = {{ APDC_wall_province_level_6441 = 1 }} }}'),
             expect('no_extra_weekly_settlement', 'check_variable = { global.QA_wall_province_weeks = global.APDC_sea_pollution_weeks } 65 = { check_variable = { APDC_pollution = 99 } }'),
             'set_variable = { global.APDC_sea_pollution^173 = global.QA_wall_province_sea }']
    for sid in (64, 65, 68, 1301):
        body.append(f'{sid} = {{ set_variable = {{ APDC_pollution = QA_wall_province_pollution }} set_building_level = {{ type = APDC_isolation_wall level = 0 }} set_building_level = {{ type = APDC_isolation_wall level = QA_wall_province_building }} }}')
    body += ['every_state = { APDC_pollution_preview = yes } APDC_sea_pollution_preview_all = yes APDC_wall_models_refresh_all = yes',
             'log = "QA_WALL PROVINCE_DONE"']
    script = 'add_namespace = QA_wall\ncountry_event = { id = QA_wall.9101 hidden = yes is_triggered_only = yes immediate = {\n' + '\n'.join(body) + '\n} }\n'
    parse(script)
    (profile / 'driver/events/QA_wall.txt').write_text(script, 'utf8')
    (profile / 'driver/common/on_actions/zzzz_QA_wall.txt').write_text('on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_global_flag = QA_wall_province_started } } set_global_flag = QA_wall_province_started country_event = { id = QA_wall.9101 hours = 1 } } } } }\n', 'utf8')
    print(profile)


def verify(profile):
    import isolation_wall_qa as qa
    from audit_political_save import section, records
    wall.REPORT = REPORT
    qa.verify(profile)
    saved = (profile / 'save games/autosave.hoi4').read_text('utf-8-sig')
    topo = json.loads((wall.ASSETS / 'topology.json').read_text('utf8'))
    expected = {}
    provinces = {int(pid): d for pid, d in topo['provinces'].items()}
    by_state = defaultdict(list)
    for pid, data in provinces.items():
        by_state[data['state']].append(pid)
    for sid, body in records(section(saved, 'states'), r'^\t(\d+)=\{'):
        state = parse(body)[0]
        flags = {n.key for n in state.get('flags').children} if state.get('flags') else set()
        values = {n.key: n.value for n in state.get('variables').children if n.value is not None}
        building = state.get('buildings').get(wall.BUILDING) if state.get('buildings') else None
        level = int(building.val('level')) if building else 0
        for pid in by_state[int(sid)]:
            actual = level if f'APDC_wall_p{pid}' in flags else 0
            assert int(float(values.get(f'apdc_wall_province_level_{pid}', 0))) == actual, pid
            if actual:
                expected[pid] = actual
    weather = next(n for n in parse(section(saved, 'weather')) if n.key == 'provinces')
    actual = {}
    other_modifiers = {}
    for province in weather.children:
        pid = int(province.val('province'))
        mods = province.get('custom_modifiers')
        if not mods:
            continue
        tiers = [n for n in mods.children if n.key.startswith(PREFIX)]
        assert len(tiers) <= 1, (pid, [n.key for n in tiers])
        if tiers:
            assert tiers[0].value == '-1', (pid, tiers[0].value)
            actual[pid] = int(tiers[0].key[len(PREFIX):])
        others = [n.key for n in mods.children if not n.key.startswith(PREFIX)]
        if others:
            other_modifiers[pid] = others
    assert actual == expected, (set(actual.items()) - set(expected.items()), set(expected.items()) - set(actual.items()))
    # All tier IDs are native province weather records, never state/country records.
    assert len(re.findall(PREFIX + r'\d+=', saved)) == len(actual)
    result = json.loads((REPORT / 'runtime-validation.json').read_text('utf8'))
    result.update(native_province_modifiers_match_every_pillar=True,
                  affected_provinces=len(actual), candidate_provinces_checked=len(provinces),
                  exclusive_native_tiers=True, no_state_or_country_modifier=True,
                  other_province_modifiers=other_modifiers)
    (REPORT / 'runtime-validation.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', 'utf8')
    print('NATIVE_PROVINCE_MODIFIERS_VERIFIED', len(actual))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--prepare', type=Path)
    parser.add_argument('--verify', type=Path)
    args = parser.parse_args()
    if args.prepare:
        prepare(args.prepare)
    elif args.verify:
        verify(args.verify)
    else:
        if args.apply:
            install()
        check()


if __name__ == '__main__':
    main()
