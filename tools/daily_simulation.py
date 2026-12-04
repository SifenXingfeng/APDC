"""Keep daily simulation while reusing parliament and economy calculations."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/unit_overhaul'))
from cw import parse, patches

PARLIAMENT = 'common/scripted_effects/apdc_parliament_backend.txt'
ECONOMY = 'common/scripted_effects/APDC_economy_backend.txt'
ECONOMY_ACTIONS = 'common/on_actions/zz_APDC_economy.txt'
REPORT = ROOT / 'docs/performance/20261124-daily-simulation'
PARTIES = ('communism', 'socialism', 'social_democracy', 'liberalism', 'conservatism',
           'authoritarianism', 'dictatorship', 'fascism', 'fundamentalism')


def guarded(name, body):
    return (f'{name} = {{\n# APDC ZZZ country guard\n'
            'if = { limit = { APDC_country_is_active = yes }\n\n'
            f'{body.strip()}\n\n}}\n}}')


def body_nodes(effect):
    if len(effect.children) == 1 and effect.children[0].key == 'if':
        gate = effect.children[0]
        if gate.get('limit').val('APDC_country_is_active') == 'yes':
            return gate.children[1:]
    return effect.children


def variable_changed(name, actual):
    return f'NOT = {{ check_variable = {{ {name} = {actual} }} }}'


def parliament_backend(text):
    if 'apdc_parl_ensure_support = {' in text:
        return text
    effects = {node.key: node for node in parse(text)}
    refresh = effects['apdc_parl_refresh']
    daily = effects['apdc_parl_daily']
    nodes = body_nodes(refresh)

    def index(effect, field=None):
        return next(i for i, node in enumerate(nodes)
                    if node.key == effect and (field is None or node.get(field)))

    def slice_nodes(first, end):
        return text[nodes[first].start:nodes[end - 1].end]

    speed = index('set_variable', 'apdc_parl_support_speed')
    scaled = index('set_variable', 'apdc_parl_effective_communism')
    ordinary = index('set_variable', 'apdc_parl_ordinary_speed')
    end_speed = next(i + 1 for i in range(ordinary, len(nodes))
                     if nodes[i].key == 'multiply_variable' and nodes[i].get('apdc_parl_support_speed'))
    view = index('set_variable', 'apdc_parl_progress_pixels')
    assert nodes[0].key == 'apdc_nc_refresh_roles' and nodes[ordinary - 1].key == 'force_update_dynamic_modifier'
    assert 0 < speed < scaled < ordinary < end_speed < view

    snapshots = ['set_variable = { apdc_parl_support_regime = apdc_parl_regime }',
                 'set_variable = { apdc_parl_support_government = 0 }']
    changes = ['NOT = { has_country_flag = apdc_parl_support_cached_v1 }',
               variable_changed('apdc_parl_support_regime', 'apdc_parl_regime')]
    for i, party in enumerate(PARTIES, 1):
        coalition = f'APDC_governing_coalition_{party}'
        saved_flag = f'apdc_parl_support_coalition_{party}'
        snapshots += [f'if = {{ limit = {{ has_government = {party} }} set_variable = {{ apdc_parl_support_government = {i} }} }}',
                      f'if = {{ limit = {{ has_country_flag = {coalition} }} set_country_flag = {saved_flag} }}',
                      f'else = {{ clr_country_flag = {saved_flag} }}']
        changes += [f'AND = {{ has_government = {party} {variable_changed("apdc_parl_support_government", i)} }}',
                    f'AND = {{ has_country_flag = {coalition} NOT = {{ has_country_flag = {saved_flag} }} }}',
                    f'AND = {{ has_country_flag = {saved_flag} NOT = {{ has_country_flag = {coalition} }} }}']
        for field in ('seats', 'bill_attitude', 'source_values'):
            actual = f'apdc_parl_{field}_{party}' if field != 'source_values' else f'apdc_parl_{party}_source_values^num'
            cache = f'apdc_parl_support_{field}_{party}'
            snapshots.append(f'set_variable = {{ {cache} = {actual} }}')
            changes.append(variable_changed(cache, actual))
    snapshots.append('set_country_flag = apdc_parl_support_cached_v1')

    support = slice_nodes(1, speed) + '\n' + slice_nodes(scaled, ordinary) + '\n' + '\n'.join(snapshots)
    ensure = 'if = { limit = { OR = {\n    ' + '\n    '.join(changes) + '''
} }
    apdc_parl_refresh_support = yes
    add_to_variable = { apdc_parl_dirty = 1 }
}'''
    refresh_all = '''apdc_parl_refresh_support = yes
apdc_parl_refresh_speed = yes
apdc_parl_refresh_progress = yes
apdc_parl_refresh_view = yes'''
    refresh_view = 'apdc_nc_refresh_roles = yes\n' + slice_nodes(view, len(nodes))
    replacements = (
        ('apdc_parl_refresh_support', support),
        ('apdc_parl_ensure_support', ensure),
        ('apdc_parl_refresh_speed', slice_nodes(speed, scaled) + '\n' + slice_nodes(ordinary, end_speed)),
        ('apdc_parl_refresh_progress', slice_nodes(end_speed, view)),
        ('apdc_parl_refresh_view', refresh_view),
        ('apdc_parl_refresh', refresh_all),
    )
    daily_body = '''apdc_parl_initialize = yes
apdc_parl_repair_opening_calendar = yes
apdc_parl_ensure_support = yes
apdc_parl_refresh_speed = yes
if = { limit = { OR = {
    AND = { is_ai = no has_country_flag = apdc_parl_open }
    AND = { check_variable = { apdc_parl_agenda > 0 } check_variable = { apdc_parl_bill_kind = 4 } }
} }
    apdc_parl_refresh_special_catalogue = yes
}
if = { limit = { check_variable = { apdc_parl_agenda > 0 } }
    apdc_parl_refresh_progress = yes
    apdc_parl_validate_agenda = yes
    if = { limit = {
        check_variable = { apdc_parl_agenda > 0 }
        check_variable = { apdc_parl_base_days > 0 }
        check_variable = { apdc_parl_support_speed > 0 }
    }
        add_to_variable = { apdc_parl_bill_work = apdc_parl_support_speed }
        clamp_variable = { var = apdc_parl_bill_work min = 0 max = apdc_parl_bill_base_days }
        apdc_parl_refresh_progress = yes
        apdc_parl_validate_agenda = yes
    }
}
if = { limit = { is_ai = no has_country_flag = apdc_parl_open }
    apdc_parl_refresh_view = yes
}'''
    return patches(text, [(refresh.start, refresh.end, '\n'.join(guarded(*entry) for entry in replacements)),
                          (daily.start, daily.end, guarded(daily.key, daily_body))])


def economy_statistics():
    fields = (
        ('population_m', 'population_m'), ('private_civ_raw', 'civ'),
        ('private_mil_raw', 'mil'), ('private_civ', 'civ_effective'),
        ('private_mil', 'mil_effective'),
    )
    snapshot = '''APDC_eco_snapshot_state_statistics = {
    set_variable = { APDC_eco_stats_state_population_k = state_population_k }
    set_variable = { APDC_eco_stats_state_population_m = APDC_eco_stats_state_population_k }
    divide_variable = { APDC_eco_stats_state_population_m = 1000 }
    set_variable = { APDC_eco_stats_state_civ = building_level@APDC_eco_private_civ }
    set_variable = { APDC_eco_stats_state_mil = building_level@APDC_eco_private_mil }
    set_variable = { APDC_eco_stats_state_civ_effective = 0 }
    set_variable = { APDC_eco_stats_state_mil_effective = 0 }
    if = { limit = { OR = {
        check_variable = { APDC_eco_stats_state_civ > 0 }
        check_variable = { APDC_eco_stats_state_mil > 0 }
    } }
        set_variable = { APDC_eco_stats_state_factory_modifier = modifier@local_factories }
        set_temp_variable = { APDC_eco_local_multiplier = APDC_eco_stats_state_factory_modifier }
        add_to_temp_variable = { APDC_eco_local_multiplier = 1 }
        clamp_temp_variable = { var = APDC_eco_local_multiplier min = 0 }
'''
    for kind in ('civ', 'mil'):
        snapshot += f'''        if = {{ limit = {{ check_variable = {{ APDC_eco_stats_state_{kind} > 0 }} }}
            set_variable = {{ APDC_eco_stats_state_{kind}_intact = non_damaged_building_level@APDC_eco_private_{kind} }}
            set_variable = {{ APDC_eco_stats_state_{kind}_effective = APDC_eco_stats_state_{kind}_intact }}
            multiply_variable = {{ APDC_eco_stats_state_{kind}_effective = APDC_eco_local_multiplier }}
        }}
'''
    snapshot += '    }\n}\n'

    delta = 'APDC_eco_update_state_statistics = {\n'
    for _, state in fields:
        delta += f'    set_temp_variable = {{ APDC_eco_last_{state} = APDC_eco_stats_state_{state} }}\n'
    delta += '    APDC_eco_snapshot_state_statistics = yes\n'
    for country, state in fields:
        changed = variable_changed('APDC_eco_last_' + state, 'APDC_eco_stats_state_' + state)
        delta += (
            f'    if = {{ limit = {{ {changed} }}\n'
            f'        set_temp_variable = {{ APDC_eco_state_delta = APDC_eco_stats_state_{state} }}\n'
            f'        subtract_from_temp_variable = {{ APDC_eco_state_delta = APDC_eco_last_{state} }}\n'
            f'        add_to_variable = {{ PREV.APDC_eco_{country} = APDC_eco_state_delta }}\n'
            '    }\n'
        )
    delta += '}\n'

    gather = '''
add_to_variable = { global.APDC_eco_statistics_serial = 1 }
set_variable = { APDC_eco_statistics_stamp = global.APDC_eco_statistics_serial }
set_variable = { APDC_eco_statistics_controlled_count = num_of_controlled_states }
'''
    gather += ''.join(f'set_variable = {{ APDC_eco_{country} = 0 }}\n' for country, _ in fields)
    gather += '''every_controlled_state = {
    set_variable = { APDC_eco_stats_state_stamp = PREV.APDC_eco_statistics_stamp }
    APDC_eco_snapshot_state_statistics = yes
'''
    for country, state in fields:
        gather += f'    add_to_variable = {{ PREV.APDC_eco_{country} = APDC_eco_stats_state_{state} }}\n'
    gather += '''}
set_country_flag = APDC_eco_statistics_cache_v2
clr_country_flag = APDC_eco_statistics_rebuild
'''
    # Native population, damage and repair still need a poll. Ownership
    # changes and old saves use the full rollup before deltas are trusted.
    collect = '''
if = { limit = { OR = {
    NOT = { has_country_flag = APDC_eco_statistics_cache_v2 }
    NOT = { check_variable = { APDC_eco_statistics_controlled_count = num_of_controlled_states } }
} }
    set_country_flag = APDC_eco_statistics_rebuild
}
if = { limit = { NOT = { has_country_flag = APDC_eco_statistics_rebuild } }
    every_controlled_state = {
        limit = { PREV = { NOT = { has_country_flag = APDC_eco_statistics_rebuild } } }
        if = { limit = { NOT = { check_variable = { APDC_eco_stats_state_stamp = PREV.APDC_eco_statistics_stamp } } }
            PREV = { set_country_flag = APDC_eco_statistics_rebuild }
        }
        else_if = { limit = { OR = {
            NOT = { check_variable = { APDC_eco_stats_state_population_k = state_population_k } }
            NOT = { check_variable = { APDC_eco_stats_state_civ = building_level@APDC_eco_private_civ } }
            NOT = { check_variable = { APDC_eco_stats_state_mil = building_level@APDC_eco_private_mil } }
            AND = {
                OR = { check_variable = { APDC_eco_stats_state_civ > 0 } check_variable = { APDC_eco_stats_state_mil > 0 } }
                NOT = { check_variable = { APDC_eco_stats_state_factory_modifier = modifier@local_factories } }
            }
            AND = {
                check_variable = { APDC_eco_stats_state_civ > 0 }
                NOT = { check_variable = { APDC_eco_stats_state_civ_intact = non_damaged_building_level@APDC_eco_private_civ } }
            }
            AND = {
                check_variable = { APDC_eco_stats_state_mil > 0 }
                NOT = { check_variable = { APDC_eco_stats_state_mil_intact = non_damaged_building_level@APDC_eco_private_mil } }
            }
        } }
            APDC_eco_update_state_statistics = yes
        }
    }
}
if = { limit = { has_country_flag = APDC_eco_statistics_rebuild }
    APDC_eco_rebuild_country_statistics = yes
}
set_country_flag = { flag = APDC_eco_statistics_today value = 1 days = 1 }
'''
    return snapshot + delta + '\n'.join([guarded('APDC_eco_rebuild_country_statistics', gather),
                                         guarded('APDC_eco_collect_country_statistics', collect)])


def economy_backend(text):
    if 'APDC_eco_snapshot_state_statistics = {' in text:
        return text
    effects = {n.key: n for n in parse(text)}
    collect = effects['APDC_eco_collect_country_statistics']
    old = effects.get('APDC_eco_rebuild_country_statistics', collect)
    return patches(text, [(old.start, collect.end, economy_statistics())])



def economy_actions(text):
    source = parse(text)[0].get('on_state_control_changed').get('effect')
    edits = []
    for scope in ('ROOT', 'FROM'):
        old = source.get(scope)
        if not any(n.key == 'set_country_flag' and n.value == 'APDC_eco_statistics_rebuild' for n in old.children):
            edits.append((old.value_start + 1, old.value_start + 1, ' set_country_flag = APDC_eco_statistics_rebuild'))
    return patches(text, edits)


def digest(bytes_):
    return hashlib.sha256(bytes_).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    updates = {}
    for rel, transform in ((PARLIAMENT, parliament_backend), (ECONOMY, economy_backend), (ECONOMY_ACTIONS, economy_actions)):
        path = ROOT / rel
        source = path.read_bytes()
        before = source.decode('utf-8')
        after = transform(before)
        nodes = parse(after)
        assert max(Counter(n.key for n in nodes).values()) == 1, path
        if after != before:
            updates[rel] = (source, after.encode('utf-8'))
    if updates and args.apply:
        backup = ROOT.parent / '.codex_backups/APDC' / (datetime.now().strftime('%Y%m%d-%H%M%S') + '-daily-simulation')
        for rel, (before, _) in updates.items():
            original = backup / rel
            original.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, original)
            assert original.read_bytes() == before, rel
        for rel, (before, after) in updates.items():
            path = ROOT / rel
            assert path.read_bytes() == before, rel
            path.write_bytes(after)
            assert path.read_bytes() == after, rel
        REPORT.mkdir(parents=True, exist_ok=True)
        record = {'backup': str(backup), 'files': {
            rel: {'before': digest(before), 'after': digest(after)} for rel, (before, after) in updates.items()}}
        (REPORT / 'installation.json').write_text(json.dumps(record, indent=2) + '\n', 'utf-8')
    elif updates:
        raise SystemExit('Unapplied daily simulation updates: ' + ', '.join(updates))
    print(json.dumps({'passed': True, 'updated': list(updates)}))


if __name__ == '__main__':
    main()
