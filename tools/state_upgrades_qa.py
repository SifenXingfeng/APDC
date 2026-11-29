"""Prepare and inspect isolated engine checks for regional development."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

from state_upgrades import IDS, PREDECESSORS, REPORT, ROOT, TIERS, block, infrastructure_cost


def expect(name, condition):
    return (f'if = {{ limit = {{ {condition} }} log = "QA_UPGRADE PASS {name}" }} '
            f'else = {{ log = "QA_UPGRADE FAIL {name}" }}\n')


def prepare(profile, resume_from=None):
    from sea_pollution import private_profile
    private_profile(profile)
    settings = profile / 'settings.txt'
    settings.write_text(settings.read_text('utf-8').replace('x=1280 y=720', 'x=1920 y=1080'), 'utf-8')
    driver = profile / 'driver'
    dynamic = driver / 'common/dynamic_modifiers'
    dynamic.mkdir(parents=True)
    (dynamic / 'QA_upgrade.txt').write_text(
        'QA_upgrade_no_factories = { enable = { always = yes } civilian_factory_use = 100000 }\n', 'utf-8')
    from cw import parse
    decision_state = None
    for path in sorted((ROOT / 'history/states').glob('*.txt')):
        state = parse(path.read_text('utf-8-sig'))[0]
        history = state.get('history')
        if (state.val('id') not in ('64', '65') and history.val('owner') == 'GER'
                and history.get('buildings') and int(history.get('buildings').val('infrastructure', '0')) > 0):
            decision_state = state.val('id')
            break
    if not decision_state:
        raise ValueError('No separate German state is available to exercise decision reservations.')
    body = ['log = "QA_UPGRADE BEGIN"', 'add_offsite_building = { type = industrial_complex level = 100 }',
            'set_variable = { QA_upgrade_use_before = modifier@civilian_factory_use }']
    for sid in (64, 65):
        body.append(f'{sid} = {{ add_extra_state_shared_building_slots = 48 set_building_level = {{ type = infrastructure level = 5 }} }}')
    body.append('64 = {')
    body.append('APDC_sd_toggle_drawer = yes APDC_upgrade_toggle_drawer = yes')
    body.append(expect('upgrade_closes_decisions', 'has_variable = APDC_upgrade_open NOT = { has_variable = APDC_sd_open }'))
    body.append('APDC_sd_toggle_drawer = yes')
    body.append(expect('decisions_close_upgrade', 'has_variable = APDC_sd_open NOT = { has_variable = APDC_upgrade_open }'))
    body.append('clear_variable = APDC_sd_open')
    for target, sources in PREDECESSORS.items():
        for source in sources:
            duration = 90 * (TIERS[target] - TIERS[source])
            body.append(f'set_state_category = {source} APDC_sync_state_category_modifier = yes')
            body.append(expect('ready_' + source + '_to_' + target, f'APDC_upgrade_{target}_can_start = yes'))
            body.append(f'APDC_upgrade_{target}_start = yes')
            body.append(expect('duration_' + source + '_to_' + target, f'''
has_state_flag = APDC_upgrade_active
check_variable = {{ APDC_upgrade_remaining = {duration} }}
check_variable = {{ APDC_upgrade_target = {IDS[target]} }}
'''))
            body.append(expect('infrastructure_' + source + '_to_' + target, f'''
check_variable = {{ APDC_upgrade_infrastructure_cost = {infrastructure_cost(source, target)} }}
check_variable = {{ building_level@infrastructure = 5 }}
'''))
            body.append('APDC_upgrade_cancel = yes')
    body.append(expect('cancelling_preserves_infrastructure', '''
check_variable = { building_level@infrastructure = 5 }
NOT = { has_variable = APDC_upgrade_infrastructure_cost }
'''))
    body.append('set_state_category = rural APDC_upgrade_large_town_start = yes APDC_upgrade_town_start = yes')
    body.append(expect('one_upgrade_per_state', f'check_variable = {{ APDC_upgrade_target = {IDS["large_town"]} }}'))
    body.append('APDC_upgrade_cancel = yes')
    body.append('set_state_category = wasteland')
    body.append('ROOT = { add_dynamic_modifier = { modifier = QA_upgrade_no_factories } force_update_dynamic_modifier = yes }')
    body.append(expect('factory_shortage_disables', 'NOT = { APDC_upgrade_rural_can_start = yes }'))
    body.append('APDC_upgrade_rural_start = yes')
    body.append(expect('factory_shortage_cannot_start', 'NOT = { has_state_flag = APDC_upgrade_active }'))
    body.append('ROOT = { remove_dynamic_modifier = { modifier = QA_upgrade_no_factories } force_update_dynamic_modifier = yes }')
    body.append('set_state_category = enclave APDC_upgrade_rural_start = yes')
    body.append('}\n65 = { set_state_category = tiny_island APDC_upgrade_small_island_start = yes }')
    body.append(expect('two_states_reserve_ten', 'check_variable = { APDC_upgrade_reserved_civs = 10 }'))
    body.append(f'{decision_state} = {{ APDC_sd_take_development = yes }}')
    body.append(expect('decision_and_upgrade_reservations_add', '''
check_variable = { APDC_upgrade_reserved_civs = 10 }
check_variable = { APDC_sd_total_civilian_factory_use = 5 }
'''))
    body.append(f'{decision_state} = {{ APDC_sd_1_cancel = yes }}')
    body.append('64 = { APDC_upgrade_cancel = yes }')
    body.append('65 = { APDC_upgrade_cancel = yes }')
    body.append(expect('reservations_released', 'NOT = { has_dynamic_modifier = { modifier = APDC_upgrade_ongoing } }'))
    # The private fixture makes these projects due before the separate natural 90-day run.
    body.append('65 = { set_state_category = wasteland remove_building = { type = infrastructure level = 2 }')
    body.append(expect('insufficient_infrastructure_disables', '''
check_variable = { building_level@infrastructure = 3 }
NOT = { APDC_upgrade_rural_can_start = yes }
APDC_upgrade_pastoral_can_start = yes
'''))
    body.append('APDC_upgrade_rural_start = yes')
    body.append(expect('insufficient_infrastructure_does_not_start', 'NOT = { has_state_flag = APDC_upgrade_active }'))
    body.append('set_building_level = { type = infrastructure level = 4 } APDC_upgrade_rural_start = yes')
    body.append(expect('exact_infrastructure_cost_allows_start', 'has_state_flag = APDC_upgrade_active check_variable = { building_level@infrastructure = 4 }'))
    body.append('remove_building = { type = infrastructure level = 1 } set_variable = { APDC_upgrade_end = global.APDC_sd_today } APDC_upgrade_daily_state = yes')
    body.append(expect('completion_waits_for_infrastructure', '''
has_state_flag = APDC_upgrade_active
has_state_category = wasteland
check_variable = { building_level@infrastructure = 3 }
check_variable = { APDC_upgrade_remaining = 0 }
'''))
    body.append('set_building_level = { type = infrastructure level = 5 } APDC_upgrade_daily_state = yes')
    body.append(expect('two_tier_completion_removes_four', 'has_state_category = rural check_variable = { building_level@infrastructure = 1 } NOT = { has_state_flag = APDC_upgrade_active }'))
    body.append('APDC_upgrade_finish = yes')
    body.append(expect('completed_upgrade_cannot_charge_twice', 'check_variable = { building_level@infrastructure = 1 }'))
    body.append('set_building_level = { type = infrastructure level = 5 } APDC_upgrade_large_town_start = yes set_variable = { APDC_upgrade_end = global.APDC_sd_today } APDC_upgrade_daily_state = yes')
    body.append(expect('three_tier_completion_removes_five', 'has_state_category = large_town check_variable = { building_level@infrastructure = 0 } NOT = { has_state_flag = APDC_upgrade_active }'))
    body.append('set_state_category = wasteland set_building_level = { type = infrastructure level = 5 } APDC_upgrade_pastoral_start = yes')
    body.append('clear_variable = APDC_upgrade_infrastructure_cost set_variable = { APDC_upgrade_end = global.APDC_sd_today } APDC_upgrade_daily_state = yes')
    body.append(expect('old_project_without_saved_cost_completes', 'has_state_category = pastoral check_variable = { building_level@infrastructure = 5 } NOT = { has_state_flag = APDC_upgrade_active }'))
    body.append('}')
    body.append('64 = { set_state_category = city APDC_upgrade_large_city_start = yes }')
    body.append(expect('ninety_day_project_started', '64 = { has_state_category = city check_variable = { APDC_upgrade_remaining = 90 } }'))
    body.append('65 = { set_state_category = tiny_island APDC_upgrade_small_island_start = yes set_state_category = enclave }')
    body.append('country_event = { id = QA_upgrade.2 days = 2 } country_event = { id = QA_upgrade.3 days = 89 } country_event = { id = QA_upgrade.4 days = 91 }')
    phase2 = expect('external_category_change_cancels', '65 = { NOT = { has_state_flag = APDC_upgrade_active } }')
    phase2 += expect('countdown_advanced', '64 = { check_variable = { APDC_upgrade_remaining < 90 } has_state_category = city }')
    phase2 += expect('one_project_reserves_five', 'check_variable = { APDC_upgrade_reserved_civs = 5 }')
    phase2 += '65 = { set_state_category = tiny_island APDC_upgrade_small_island_start = yes FRA = { transfer_state = PREV } }\n'
    phase2 += 'country_event = { id = QA_upgrade.5 days = 2 }\n'
    phase3 = expect('still_running_before_day_ninety', '64 = { has_state_category = city has_state_flag = APDC_upgrade_active }')
    phase4 = expect('upgrade_completed_after_day_ninety', '64 = { has_state_category = large_city NOT = { has_state_flag = APDC_upgrade_active } }')
    phase4 += expect('one_tier_completion_removes_two', '64 = { check_variable = { building_level@infrastructure = 3 } }')
    phase4 += expect('completion_releases_factories', 'NOT = { has_dynamic_modifier = { modifier = APDC_upgrade_ongoing } }')
    phase4 += expect('new_category_modifier', '64 = { has_dynamic_modifier = { modifier = APDC_state_category_large_city } }')
    phase4 += 'log = "QA_UPGRADE DONE"\n'
    phase5 = expect('loss_of_ownership_cancels', '65 = { NOT = { has_state_flag = APDC_upgrade_active } has_state_category = tiny_island }')
    phase5 += '65 = { GER = { transfer_state = PREV } }\n'
    events = ['add_namespace = QA_upgrade']
    for number, effects in enumerate(('\n'.join(body), phase2, phase3, phase4, phase5), 1):
        events.append(block('country_event', f'id = QA_upgrade.{number} hidden = yes is_triggered_only = yes\n' + block('immediate', effects)))
    if resume_from:
        resumed = expect('resume_active_target', f'''64 = {{
has_state_flag = APDC_upgrade_active has_state_category = city
check_variable = {{ APDC_upgrade_target = {IDS['large_city']} }}
check_variable = {{ APDC_upgrade_remaining > 0 }} }}''')
        resumed += expect('resume_factory_reservation', '''
check_variable = { APDC_upgrade_reserved_civs = 5 }
check_variable = { modifier@civilian_factory_use = 5 }''')
        resumed += f'{decision_state} = {{ APDC_sd_take_development = yes }}\nforce_update_dynamic_modifier = yes\n'
        resumed += expect('resumed_native_factory_reservations_stack', 'check_variable = { modifier@civilian_factory_use = 10 }')
        resumed += f'{decision_state} = {{ APDC_sd_1_cancel = yes }}\nforce_update_dynamic_modifier = yes\n'
        resumed += expect('resumed_decision_releases_only_its_five', 'check_variable = { modifier@civilian_factory_use = 5 }')
        events.append(block('country_event', 'id = QA_upgrade.6 hidden = yes is_triggered_only = yes\n' + block('immediate', resumed)))
        (driver / 'common/on_actions/zzzzz_QA_upgrade_resume.txt').write_text('''on_actions = {
on_daily = { effect = {
    if = { limit = { NOT = { has_global_flag = QA_upgrade_resume_checked } }
        set_global_flag = QA_upgrade_resume_checked
        GER = { country_event = { id = QA_upgrade.6 hours = 1 } }
    }
} }
}
''', 'utf-8')
        saves = profile / 'save games'
        saves.mkdir(parents=True)
        shutil.copy2(resume_from / 'save games/autosave.hoi4', saves / 'autosave.hoi4')
        shutil.copy2(resume_from / 'continue_game.json', profile / 'continue_game.json')
    (driver / 'events/QA_state_upgrade.txt').write_text('\n'.join(events), 'utf-8')
    (driver / 'common/on_actions/zzzz_QA_state_upgrade.txt').write_text(
        'on_actions = { on_startup = { effect = { GER = { country_event = { id = QA_upgrade.1 hours = 2 } } } } }\n', 'utf-8')
    print(profile)


def verify(profile, resume_profile=None):
    profiles = [profile] + ([resume_profile] if resume_profile else [])
    game_logs = [(path / 'logs/game.log').read_text('utf-8', errors='replace') for path in profiles]
    game = '\n'.join(game_logs)
    errors = '\n'.join((path / 'logs/error.log').read_text('utf-8', errors='replace') for path in profiles)
    failures = re.findall(r'QA_UPGRADE FAIL (\w+)', game)
    passed = re.findall(r'QA_UPGRADE PASS (\w+)', game)
    related = [line for line in errors.splitlines()
               if re.search(r'APDC_state_(?:upgrade|category|decisions)|APDC_upgrade|APDC_STATE_CATEGORY|QA_state_upgrade|QA_upgrade', line, re.I)]
    # Existing decision initialization removes its already-absent country modifier.
    # Keep those diagnostics in the report, separate from upgrade failures.
    existing_cleanup = [line for line in related if re.search(
        r'APDC_state_decisions\.txt:\d+: remove_dynamic_modifier modifier does not exist: APDC_sd_ongoing$', line)]
    related = [line for line in related if line not in existing_cleanup]
    expected = {
        'upgrade_closes_decisions', 'decisions_close_upgrade', 'one_upgrade_per_state',
        'factory_shortage_disables', 'factory_shortage_cannot_start', 'two_states_reserve_ten',
        'decision_and_upgrade_reservations_add', 'reservations_released', 'ninety_day_project_started',
        'external_category_change_cancels', 'countdown_advanced', 'one_project_reserves_five',
        'loss_of_ownership_cancels', 'still_running_before_day_ninety',
        'upgrade_completed_after_day_ninety', 'completion_releases_factories', 'new_category_modifier',
        'cancelling_preserves_infrastructure', 'insufficient_infrastructure_disables',
        'insufficient_infrastructure_does_not_start', 'exact_infrastructure_cost_allows_start',
        'completion_waits_for_infrastructure', 'two_tier_completion_removes_four',
        'completed_upgrade_cannot_charge_twice', 'three_tier_completion_removes_five',
        'old_project_without_saved_cost_completes', 'one_tier_completion_removes_two',
    }
    expected.update(prefix + source + '_to_' + target
                    for target, sources in PREDECESSORS.items() for source in sources
                    for prefix in ('ready_', 'duration_', 'infrastructure_'))
    if resume_profile:
        expected.update(('resume_active_target', 'resume_factory_reservation',
                         'resumed_native_factory_reservations_stack', 'resumed_decision_releases_only_its_five'))
    missing = sorted(expected.difference(passed))
    protections = [json.loads((path / 'user-file-protection.json').read_text('utf-8')) for path in profiles]
    user_ok = all(hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
                  for protection in protections for path, digest in protection['user_files_before'].items())
    cleanup = [json.loads((path / 'silent-stop.json').read_text('utf-8-sig')) for path in profiles]
    processes_stopped = all(not item['still_running'] and not item['remaining_helpers'] for item in cleanup)
    environments = []
    for path in profiles:
        system = (path / 'logs/system.log').read_text('utf-8', errors='replace')
        environments.append({'profile': str(path),
                             'launch': json.loads((path / 'silent-process.json').read_text('utf-8-sig')),
                             'active_mods': re.findall(r'Active Mod: (.+)', system),
                             'active_dlcs': re.findall(r'Active DLC: (.+)', system)})
    result = {'passed_cases': passed, 'distinct_passed_cases': len(set(passed)),
              'missing_cases': missing, 'failed_cases': failures, 'related_errors': related,
              'existing_decision_cleanup_message_count': len(existing_cleanup),
              'existing_decision_cleanup_examples': existing_cleanup[:1],
              'user_files_unchanged': user_ok, 'test_processes_stopped': processes_stopped,
              'profiles': [str(path) for path in profiles], 'environments': environments,
              'completed': all('QA_UPGRADE DONE' in log for log in game_logs)}
    REPORT.mkdir(parents=True, exist_ok=True)
    (REPORT / 'runtime-validation.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if missing or failures or related or not user_ok or not processes_stopped or not result['completed']:
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare', type=Path)
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--resume-from', type=Path, help='With --prepare, copy an ongoing QA autosave for a read/load check.')
    parser.add_argument('--resume-profile', type=Path, help='With --verify, also inspect the continuation profile.')
    args = parser.parse_args()
    if args.prepare:
        prepare(args.prepare, args.resume_from)
    elif args.verify:
        verify(args.verify, args.resume_profile)
    else:
        parser.error('Choose --prepare or --verify.')
