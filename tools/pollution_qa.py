"""Prepare/read private native pollution tests. Never launches or controls the game."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import sys
from decimal import Decimal, ROUND_DOWN

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/pollution/20261121'
USER = Path('C:/Users/ASUS/Documents/Paradox Interactive/Hearts of Iron IV')
sys.path.insert(0, str(ROOT / 'tools'))
from pollution import write_json, sha, DIFFUSION_FRACTION


def expect(name, condition):
    return f'if = {{ limit = {{ {condition} }} log = "QA_POLLUTION PASS {name}" }} else = {{ log = "QA_POLLUTION FAIL {name}" }}\n'


def prepare(profile):
    assert not profile.exists(), profile
    for folder in ('mod', 'driver/common/on_actions', 'driver/common/scripted_effects', 'driver/common/scripted_localisation', 'driver/events'):
        (profile / folder).mkdir(parents=True, exist_ok=True)
    descriptor = re.sub(r'^path=.*$', 'path="' + ROOT.as_posix() + '"',
                        (ROOT / 'descriptor.mod').read_text('utf-8-sig'), flags=re.M)
    (profile / 'mod/APDC.mod').write_text(descriptor, 'utf-8')
    overlay = f'name="APDC pollution QA"\npath="{(profile / "driver").as_posix()}"\ndependencies={{ "少女前线-APDC" }}\n'
    (profile / 'mod/QA.mod').write_text(overlay, 'utf-8')
    (profile / 'driver/descriptor.mod').write_text(overlay, 'utf-8')
    write_json(profile / 'dlc_load.json', {'enabled_mods': ['mod/APDC.mod', 'mod/QA.mod'], 'disabled_dlcs': []})
    (profile / 'settings.txt').write_text('language="l_simp_chinese"\ngraphics={ size={ x=1920 y=1080 } min_gui={ x=1920 y=1080 } gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 vsync=no }\ncorner_scrolling=no\nscroll_speed=0\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="MONTHLY"\n', 'utf-8')
    dist = json.loads((ROOT / 'tools/assets/pollution/initial_states.json').read_text('utf-8'))
    fixture = 'log = "QA_POLLUTION BEGIN"\n'
    fixture += expect('startup_ready', 'has_global_flag = APDC_pollution_ready_v1 64 = { check_variable = { APDC_pollution_neighbors^num > 0 } }')
    fixture += 'every_state = { set_variable = { QA_pollution_level = APDC_pollution } set_variable = { QA_pollution_owner = OWNER } set_variable = { QA_pollution_was_black = 0 } set_variable = { QA_pollution_was_zzz_core = 0 } if = { limit = { has_state_flag = APDC_pollution_black } set_variable = { QA_pollution_was_black = 1 } } if = { limit = { is_core_of = ZZZ } set_variable = { QA_pollution_was_zzz_core = 1 } } }\n'
    for sid, d in dist.items():
        condition = f'check_variable = {{ APDC_pollution = {d["level"]:.2f} }} is_owned_by = {d["owner"]}'
        status = 5 if d['black'] else 4 if d['level'] > 40 else 3 if d['level'] > 10 else 2 if d['level'] > 0 else 1
        condition += f' check_variable = {{ APDC_pollution_status = {status} }}'
        if status == 2:
            condition += ' has_dynamic_modifier = { modifier = APDC_pollution_green }'
        if status == 3:
            condition += ' has_dynamic_modifier = { modifier = APDC_pollution_yellow }'
        if d['black']:
            condition += ' has_state_flag = APDC_pollution_black is_demilitarized_zone = yes'
        fixture += f'{sid} = {{ ' + expect('initial_' + sid, condition) + '}\n'
    fixture += '1 = { clear_array = APDC_pollution_neighbors set_variable = { APDC_pollution = 30 } }\n'
    fixture += '2 = { clear_array = APDC_pollution_neighbors set_variable = { APDC_pollution = 20 } 1 = { add_to_array = { array = PREV.APDC_pollution_neighbors value = THIS } } }\n'
    fixture += '3 = { clear_array = APDC_pollution_neighbors set_variable = { APDC_pollution = 10 } 2 = { add_to_array = { array = PREV.APDC_pollution_neighbors value = THIS } } }\n'
    fixture += 'APDC_pollution_weekly_tick = yes\n'
    fixture += expect('simultaneous_snapshot', '1 = { check_variable = { APDC_pollution = 30 } } 2 = { check_variable = { APDC_pollution = 20.2 } } 3 = { check_variable = { APDC_pollution = 10.2 } }')
    fixture += '2 = { set_variable = { APDC_pollution = 10 } 3 = { set_variable = { APDC_pollution = 30 } add_to_array = { array = PREV.APDC_pollution_neighbors value = THIS } } APDC_pollution_preview = yes '
    fixture += expect('multiple_sources', 'check_variable = { APDC_pollution_weekly = 0.8 } check_variable = { APDC_pollution_sources^num = 2 }')
    fixture += 'log = "QA_POLLUTION SOURCES |[APDC_POLLUTION_WEEKLY_TOOLTIP]|" }\n'
    fixture += '1 = { set_variable = { APDC_pollution = 10.005 } } 3 = { set_variable = { APDC_pollution = 0 } }\n'
    fixture += '2 = { set_variable = { APDC_pollution = 10 } APDC_pollution_preview = yes '
    fixture += expect('below_threshold_neighbor_ignored', 'check_variable = { APDC_pollution_weekly = 0 } check_variable = { APDC_pollution_sources^num = 0 }')
    fixture += 'set_variable = { APDC_pollution = 20 } APDC_pollution_preview = yes '
    fixture += expect('no_equal_or_lower_source', 'check_variable = { APDC_pollution_weekly = 0 } check_variable = { APDC_pollution_sources^num = 0 }')
    fixture += '}\n'
    for value, status in ((0, 1), (0.001, 2), (10, 2), (10.001, 3), (40, 3), (40.001, 4), (100, 4)):
        fixture += '2 = { clr_state_flag = APDC_pollution_black set_variable = { APDC_pollution_requested_level = ' + str(value) + ' } APDC_pollution_set_level = yes '
        fixture += expect('threshold_' + str(value).replace('.', '_'), f'check_variable = {{ APDC_pollution_status = {status} }} NOT = {{ has_state_flag = APDC_pollution_black }}')
        if status == 4:
            fixture += expect('red_ownership_and_core_' + str(value).replace('.', '_'), 'is_owned_by = ZZZ is_core_of = ZZZ')
        fixture += '}\n'
    fixture += '2 = { APDC_pollution_make_black = yes '
    fixture += expect('script_black_only', 'has_state_flag = APDC_pollution_black check_variable = { APDC_pollution_status = 5 } check_variable = { APDC_pollution = 100 } check_variable = { APDC_pollution_r = 0 } check_variable = { APDC_pollution_g = 0 } check_variable = { APDC_pollution_b = 0 } check_variable = { APDC_pollution_marker_x = 431 }')
    fixture += 'log = "QA_POLLUTION BLACK |[APDC_POLLUTION_BLACK_TOOLTIP]|" '
    fixture += 'add_core_of = FIN set_variable = { APDC_pollution_requested_level = 10 } APDC_pollution_clear_black = yes '
    fixture += expect('living_core_preferred', 'is_owned_by = ITA NOT = { is_core_of = ZZZ }')
    fixture += 'remove_core_of = ITA set_variable = { APDC_pollution_requested_level = 50 } APDC_pollution_set_level = yes set_variable = { APDC_pollution_requested_level = 10 } APDC_pollution_set_level = yes '
    fixture += expect('dormant_core_revived', 'is_owned_by = FIN NOT = { is_core_of = ZZZ }')
    fixture += 'add_core_of = ITA remove_core_of = FIN }\n'
    fixture += '11 = { clear_array = APDC_pollution_return_neighbors 1 = { add_to_array = { array = PREV.APDC_pollution_return_neighbors value = THIS } } set_variable = { APDC_pollution_requested_level = 10 } APDC_pollution_set_level = yes '
    fixture += expect('coreless_nearby_country_gets_core', 'is_owned_by = FRA is_core_of = FRA NOT = { is_core_of = ZZZ }')
    fixture += 'remove_core_of = FRA }\n'
    for value, label in ((10, 'GREEN'), (20, 'YELLOW'), (0, 'WHITE')):
        fixture += f'2 = {{ set_variable = {{ APDC_pollution_requested_level = {value} }} APDC_pollution_set_level = yes log = "QA_POLLUTION {label} |[APDC_POLLUTION_STATUS_TOOLTIP]|" }}\n'
    anchors = [(0, (255,255,255)), (17/349*100,(0,255,0)), (53/349*100,(255,255,0)), (227/349*100,(255,0,0)), (100,(52,0,0))]
    for value in (0, 2.5, 4.87106, 10, 15.18625, 40, 65.04298, 100):
        lo,hi = next(((a,b) for a,b in zip(anchors,anchors[1:]) if value <= b[0]), (anchors[-2],anchors[-1]))
        ratio = (value-lo[0])/(hi[0]-lo[0]); rgb = [(x+(y-x)*ratio)/255 for x,y in zip(lo[1],hi[1])]
        cond = ' '.join(f'check_variable = {{ APDC_pollution_{ch} > {v-.001:.5f} }} check_variable = {{ APDC_pollution_{ch} < {v+.001:.5f} }}' for ch,v in zip('rgb',rgb))
        fixture += f'2 = {{ set_variable = {{ APDC_pollution_requested_level = {value:.5f} }} APDC_pollution_set_level = yes ' + expect('palette_'+str(value).replace('.','_'), cond) + ' log = "QA_POLLUTION RGB p=[?APDC_pollution] r=[?APDC_pollution_r] g=[?APDC_pollution_g] b=[?APDC_pollution_b]" }\n'
    fixture += 'every_state = { set_variable = { APDC_pollution = QA_pollution_level } if = { limit = { check_variable = { QA_pollution_was_black = 1 } } set_state_flag = APDC_pollution_black } else = { clr_state_flag = APDC_pollution_black } var:QA_pollution_owner = { transfer_state = PREV } if = { limit = { check_variable = { QA_pollution_was_zzz_core = 1 } } add_core_of = ZZZ } else = { remove_core_of = ZZZ } }\n'
    fixture += 'APDC_pollution_install_neighbors = yes every_state = { APDC_pollution_refresh_status = yes } every_state = { APDC_pollution_preview = yes }\n'
    fixture += 'log = "QA_POLLUTION RESTORED" country_event = { id = QA_pollution.2 days = 8 }\n'
    wrappers = {'STATUS_TOOLTIP': 'Status', 'WEEKLY_TOOLTIP': 'Sources', 'BLACK_TOOLTIP': 'Black'}
    for key, name in wrappers.items():
        fixture = fixture.replace('[APDC_POLLUTION_' + key + ']', '[QAPollution' + name + ']')
    (profile / 'driver/common/scripted_localisation/QA_pollution.txt').write_text(''.join(
        f'defined_text = {{ name = QAPollution{name} text = {{ localization_key = APDC_POLLUTION_{key} }} }}\n'
        for key, name in wrappers.items()), 'utf-8')
    events = 'add_namespace = QA_pollution\ncountry_event = { id = QA_pollution.1 hidden = yes is_triggered_only = yes immediate = {\n' + fixture + '} }\n'
    ai_check = ('check_variable = { ai_strategy_ignore@ZZZ > 0 } '
                'check_variable = { ai_strategy_prepare_for_war@ZZZ < 0 } '
                'check_variable = { ai_strategy_contain@ZZZ < 0 } '
                'check_variable = { ai_strategy_declare_war@ZZZ < 0 } '
                'check_variable = { ai_strategy_invade@ZZZ < 0 } '
                'check_variable = { ai_strategy_dont_defend_ally_borders@ZZZ > 0 }')
    ai_checks = ('every_country = { limit = { is_ai = yes NOT = { tag = ZZZ } } '
                 'if = { limit = { '+ai_check+' } log = "QA_POLLUTION PASS ai_ignores_ZZZ_[THIS.GetTag]" } '
                 'else = { log = "QA_POLLUTION FAIL ai_ignores_ZZZ_[THIS.GetTag]" } } ')
    events += 'country_event = { id = QA_pollution.2 hidden = yes is_triggered_only = yes immediate = { '+ai_checks+'log = "QA_POLLUTION DATE_ADVANCED" country_event = { id = QA_pollution.3 days = 25 } } }\n'
    events += 'country_event = { id = QA_pollution.3 hidden = yes is_triggered_only = yes immediate = { log = "QA_POLLUTION COMPLETE" } }\n'
    (profile / 'driver/events/QA_pollution.txt').write_text(events, 'utf-8')
    (profile / 'driver/common/on_actions/zzzz_QA_pollution.txt').write_text('on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_global_flag = QA_pollution_started } } set_global_flag = QA_pollution_started country_event = { id = QA_pollution.1 hours = 1 } } } } }\n', 'utf-8')
    files = [USER / n for n in ('settings.txt', 'pdx_settings.txt', 'dlc_load.json', 'continue_game.json', 'gameplaysettings.txt', 'save games/autosave.hoi4') if (USER / n).is_file()]
    write_json(OUT / 'runtime-preparation.json', {'profile': str(profile), 'user_files_before': {str(p): sha(p.read_bytes()) for p in files},
               'mods': ['APDC', 'QA overlay'], 'all_dlc_enabled': True, 'private_desktop': True, 'fixtures_restored_before_natural_date_progress': True})
    print(profile)


def verify(profile):
    game = (profile / 'logs/game.log').read_text('utf-8-sig', errors='replace').replace('\x11', '§').replace('\x13', '£')
    passed = re.findall(r'QA_POLLUTION PASS (\S+)', game)
    failed = re.findall(r'QA_POLLUTION FAIL (\S+)', game)
    samples = dict(re.findall(r'QA_POLLUTION (SOURCES|BLACK|GREEN|YELLOW|WHITE) \|(.*?)\|(?=\r?\n\[|\r?\n\r?\n|$)', game, re.S))
    prep = json.loads((OUT / 'runtime-preparation.json').read_text('utf-8'))
    preserved = all(Path(p).is_file() and sha(Path(p).read_bytes()) == h for p, h in prep['user_files_before'].items())
    result = {'passed_cases': len(passed), 'failed_cases': failed, 'passed': not failed and len(passed) >= 1660 and 'QA_POLLUTION COMPLETE' in game,
              'fixtures_restored': 'QA_POLLUTION RESTORED' in game, 'date_advanced': 'QA_POLLUTION DATE_ADVANCED' in game,
              'complete': 'QA_POLLUTION COMPLETE' in game, 'user_files_unchanged': preserved,
              'tooltip_samples': samples, 'game_visual_verified': False}
    write_json(OUT / 'runtime-validation.json', result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def audit_save(profile):
    """Independently compare the real saved world to simultaneous graph diffusion."""
    from audit_political_save import section, records
    from cw import parse
    path = profile / 'save games/autosave.hoi4'
    text = path.read_text('utf-8-sig')
    dist = json.loads((ROOT / 'tools/assets/pollution/initial_states.json').read_text('utf-8'))
    actual = {}
    for sid, record in records(section(text, 'states'), r'^\t(\d+)=\{'):
        n = parse(record)[0]; v = n.get('variables')
        vals = {c.key: c.value for c in v.children if c.value is not None}
        actual[sid] = {'owner': n.val('owner'), 'dmz': n.val('demilitarized') == 'yes', 'values': vals,
                       'level': Decimal(vals['apdc_pollution']), 'legacy_modifier': bool(re.search(r'modifier="GFCC_area_', record))}
    assert set(actual) == set(dist)
    quant = Decimal('.00001')
    def contribution(other, level):
        amount=((other-level)*DIFFUSION_FRACTION).quantize(quant, rounding=ROUND_DOWN)
        return amount if amount >= Decimal('.01') else Decimal(0)
    def rate(sid, levels):
        if dist[sid]['black']:
            return Decimal(0)
        sources = [n for n in dist[sid]['neighbors'] if levels[str(n)] > levels[sid]]
        amount = sum((contribution(levels[str(n)], levels[sid]) for n in sources), Decimal(0))
        headroom = max((levels[str(n)]-levels[sid] for n in sources), default=Decimal(0))
        return min(amount, headroom)
    initial = {s: Decimal(str(d['level'])) for s,d in dist.items()}
    levels = dict(initial); candidates = []
    for count in range(7):
        errors = {s: str(actual[s]['level']-v) for s,v in levels.items() if abs(actual[s]['level']-v) > Decimal('.00002')}
        candidates.append((len(errors), count, errors))
        levels = {s: min(Decimal(100), levels[s]+rate(s, levels)) for s in levels}
    mismatch, weeks, model_errors = min(candidates, key=lambda x: x[0])
    assert mismatch == 0, ('Saved levels do not match weekly snapshot diffusion', min(candidates, key=lambda x:x[0])[:2], list(model_errors.items())[:10])
    observed = {s: d['level'] for s,d in actual.items()}
    expected_zzz = {s for s,d in actual.items() if d['level'] > 40 or dist[s]['black']}
    cores = {}
    for tag, record in records(section(text, 'countries'), r'^\t([A-Z0-9]{3})=\{'):
        m = re.search(r'(?m)^\t\tcores=\{([^}]*)\}', record)
        cores[tag] = set(re.findall(r'\d+', m[1])) if m else set()
    assert cores['ZZZ'] == expected_zzz, ('ZZZ cores mismatch', cores['ZZZ'] ^ expected_zzz)
    anchors = [(0.0,(255,255,255)),(17/349*100,(0,255,0)),(53/349*100,(255,255,0)),(227/349*100,(255,0,0)),(100.0,(52,0,0))]
    color_max_error = 0.0
    for sid, d in actual.items():
        v = d['values']; data = dist[sid]; level = float(d['level'])
        status = 5 if data['black'] else 4 if level > 40 else 3 if level > 10 else 2 if level > 0 else 1
        assert int(v['apdc_pollution_status']) == status
        assert d['owner'] == ('ZZZ' if status >= 4 else data['owner'])
        assert d['dmz'] == data['black']
        assert not d['legacy_modifier']
        expected_rate = rate(sid, observed)
        assert abs(Decimal(v['apdc_pollution_weekly'])-expected_rate) <= Decimal('.00002'), ('Saved weekly preview mismatch', sid)
        count = int(v.get('apdc_pollution_neighbors^num', '0'))
        saved_neighbors = [int(Decimal(v[f'apdc_pollution_neighbors^{i}'])*100000)+(1<<30) for i in range(count)]
        assert saved_neighbors == data['neighbors'], ('Saved typed state graph mismatch',sid)
        if data['black']:
            target = [0,0,0]
        else:
            lo,hi = next(((a,b) for a,b in zip(anchors,anchors[1:]) if level <= b[0]), (anchors[-2],anchors[-1]))
            ratio = (level-lo[0])/(hi[0]-lo[0])
            target = [(x+(y-x)*ratio)/255 for x,y in zip(lo[1],hi[1])]
        error = max(abs(float(v[f'apdc_pollution_{ch}'])-value) for ch,value in zip('rgb',target))
        color_max_error = max(color_max_error,error)
        assert error < .001, ('Map color differs from bar palette',sid,error)
    result = {'passed': True, 'save': str(path), 'save_sha256': sha(path.read_bytes()),
              'date': re.search(r'^date="([^"]+)"',text,re.M)[1], 'states_compared': len(actual),
              'natural_weekly_updates': weeks, 'simultaneous_diffusion_matches': True,
              'preview_matches_live_neighbors': True, 'saved_neighbor_graph_matches': True,
              'owners_and_zzz_cores_match_pollution': True, 'black_dmz_states': sum(d['dmz'] for d in actual.values()),
              'legacy_state_modifiers_remaining': 0, 'palette_max_normalized_channel_error': color_max_error,
              'new_red_transfers': sorted(int(s) for s in expected_zzz if dist[s]['owner'] != 'ZZZ')}
    write_json(OUT / 'actual-save-validation.json', result)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare', type=Path)
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--audit-save', type=Path)
    args = parser.parse_args()
    if args.prepare:
        prepare(args.prepare)
    if args.verify:
        verify(args.verify)
    if args.audit_save:
        audit_save(args.audit_save)
