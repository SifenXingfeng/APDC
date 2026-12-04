"""Read-only production checks and isolated native-engine blockade QA."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

from common import ROOT, parse, walk

OUT = ROOT / 'docs/economy/20261120-resource-blockade'
RUNTIME = ['common/scripted_effects/APDC_resource_blockade.txt',
           'common/scripted_triggers/APDC_resource_blockade.txt',
           'common/on_actions/APDC_resource_blockade.txt',
           'events/APDC_resource_blockade.txt',
           'common/ideas/APDC_native_trade_rules.txt']


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check():
    scripts = {p: (ROOT / p).read_text('utf-8') for p in RUNTIME}
    for p, text in scripts.items():
        assert not (ROOT / p).read_bytes().startswith(b'\xef\xbb\xbf'), p
        assert text.count('{') == text.count('}'), p
        parse(text)
    daily = parse(scripts[RUNTIME[2]])[0].get('on_daily').get('effect').get('if')
    lock = daily.get('set_global_flag')
    assert (lock.val('flag'), lock.val('value'), lock.val('days')) == (
        'APDC_resource_blockade_daily_lock', '1', '1',
    ), 'The world poll needs a nonzero one-day lock across country pulses'
    effects = {n.key: n for n in parse(scripts[RUNTIME[0]])}
    request = effects['APDC_resource_blockade_request_sync']
    assert request.get('hidden_effect').get('country_event'), 'Internal event must not be displayed in law tooltips'
    assert not request.get('country_event')
    ensure = effects['APDC_resource_blockade_ensure_from']
    assert {'send_embargo', 'remove_opinion_modifier'} <= {n.key for n in walk([ensure])}
    release = effects['APDC_resource_blockade_release_inactive']
    assert len([n for n in walk([release]) if n.key == 'break_embargo']) == 1
    assert 'APDC_resource_blockade_origin@PREV = 1' in scripts[RUNTIME[0]]
    assert len([n for n in walk([ensure]) if n.key == 'add_opinion_modifier']) == 1
    assert 'APDC_resource_blockade_origin@FROM = 2' in scripts[RUNTIME[0]]
    assert 'embargoed_us' in scripts[RUNTIME[0]]
    hooks = {n.key for n in parse(scripts[RUNTIME[1]])}
    assert 'is_diplomatic_action_valid_embargo' in hooks
    laws = (ROOT / 'common/ideas/_economic.txt').read_text('utf-8-sig')
    trade = parse(laws)[0].get('trade_laws')
    ids = ('free_trade', 'export_focus', 'limited_exports', 'closed_economy',
           'uncontrolled_exports', 'autarkic_economy_improved')
    assert all(trade.get(i).get('on_add').get('APDC_resource_blockade_request_sync') for i in ids)
    for idea_id in ('uncontrolled_exports', 'autarkic_economy_improved'):
        idea = trade.get(idea_id)
        assert idea.get('modifier').children[-1].value == 'APDC_NATIVE_TRADE_RESTRICTION_RULES'
        assert not any(n.key == 'custom_effect_tooltip' and n.value == 'APDC_NATIVE_RULE_NO_RESOURCE_IMPORT'
                       for n in walk([idea])), 'Restriction must not appear among law conditions'
        assert not idea.get('rule') or not idea.get('rule').get('can_access_market')
    permission = (ROOT / 'common/scripted_triggers/APDC_native_laws.txt').read_text('utf-8')
    assert 'AND = { APDC_is_fully_blockaded = yes' in permission
    result = dict(passed=True, native_files=len(scripts), laws_with_callbacks=len(ids),
                  full_blockade_flag='APDC_fully_blockaded', preexisting_origin=2,
                  owned_origin=1, rule_sections_in_modifiers=2, rule_lines_in_conditions=0,
                  runtime_tested=False)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'static-validation.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return result


def prepare(profile):
    check()
    assert not profile.exists(), profile
    driver = profile / 'driver'
    for folder in ('mod', 'driver/common/on_actions', 'driver/common/scripted_localisation', 'driver/events'):
        (profile / folder).mkdir(parents=True, exist_ok=True)
    desc = re.sub(r'^path=.*$', 'path="' + ROOT.as_posix() + '"',
                  (ROOT / 'descriptor.mod').read_text('utf-8-sig'), flags=re.M)
    (profile / 'mod/APDC.mod').write_text(desc, encoding='utf-8')
    overlay = 'name="APDC resource blockade QA"\npath="' + driver.as_posix() + '"\ndependencies={ "少女前线-APDC" }\n'
    (profile / 'mod/QA.mod').write_text(overlay, encoding='utf-8')
    (driver / 'descriptor.mod').write_text(overlay, encoding='utf-8')
    (profile / 'dlc_load.json').write_text(json.dumps(dict(enabled_mods=['mod/APDC.mod', 'mod/QA.mod'], disabled_dlcs=[])), encoding='utf-8')
    (profile / 'settings.txt').write_text('language="l_simp_chinese"\ngraphics={ size={ x=1280 y=720 } min_gui={ x=1280 y=720 } gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 vsync=no }\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="NEVER"\n', encoding='utf-8')
    (driver / 'common/scripted_localisation/QA_resource_blockade.txt').write_text(
        'defined_text = { name = QAResourceRuleLabel text = { localization_key = APDC_NATIVE_TRADE_RESTRICTION_RULES } }\n', encoding='utf-8')
    cases = []
    def expect(name, condition, yes=True):
        cases.append(name)
        if not yes:
            condition = 'NOT = { AND = { ' + condition + ' } }'
        return 'if = { limit = { ' + condition + ' } log = "QA_RESOURCE PASS ' + name + '" } else = { log = "QA_RESOURCE FAIL ' + name + '" }\n'
    phases = []
    phases.append('''log = "QA_RESOURCE RULE_LABEL |[QAResourceRuleLabel]|"
add_ideas = free_trade
clr_country_flag = APDC_fully_blockaded
set_variable = { APDC_eco_public_civ = 0 }
set_country_flag = APDC_eco_native_allocation_dirty
APDC_eco_sync_public_allocation = yes
FRA = { add_ideas = free_trade clr_country_flag = APDC_fully_blockaded }
CZE = { add_ideas = free_trade capital_scope = { add_resource = { type = steel amount = 1000 } } country_event = { id = qa_resource_blockade.91 hours = 1 } }
HUN = { country_event = { id = qa_resource_blockade.90 hours = 1 } }
create_import = { resource = steel amount = 8 exporter = CZE }
if = { limit = { has_rule = can_access_market } set_country_flag = QA_native_market_baseline_allowed }
else = { clr_country_flag = QA_native_market_baseline_allowed }
''' + expect('free_trade_no_hidden_carrier', 'has_idea = APDC_native_trade_market_rule', False))
    phases.append(expect('baseline_import', 'check_variable = { resource_imported@steel = 8 }')
                  + expect('ordinary_embargo_fixture', 'is_embargoed_by = HUN') + '''
set_variable = { QA_opinion_CZE = opinion@CZE }
set_variable = { QA_opinion_HUN = opinion@HUN }
APDC_begin_full_blockade = yes
''' + expect('flag_alone_allows_import', 'APDC_can_import_strategic_resources = yes')
                  + 'add_ideas = uncontrolled_exports\n'
                  + expect('restricted_law_denies_import', 'APDC_can_import_strategic_resources = yes', False)
                  + expect('restricted_law_has_market_carrier', 'has_idea = APDC_native_trade_market_rule')
                  + expect('restricted_law_blocks_native_market', 'has_rule = can_access_market', False)
                  + 'CZE = { country_event = { id = qa_resource_blockade.95 hours = 1 } }\n')
    phases.append('''set_variable = { QA_world_expected = 0 }
set_variable = { QA_world_embargoing = 0 }
every_country = {
 limit = { NOT = { tag = GER } }
 GER = { add_to_variable = { QA_world_expected = 1 } }
 if = { limit = { is_embargoing = GER } GER = { add_to_variable = { QA_world_embargoing = 1 } } }
}
''' + expect('all_countries_embargo', 'check_variable = { QA_world_expected = QA_world_embargoing }')
                  + expect('new_embargo_exists', 'is_embargoed_by = CZE')
                  + expect('original_embargo_exists', 'is_embargoed_by = HUN')
                  + expect('new_embargo_no_opinion_penalty', 'check_variable = { QA_opinion_CZE = opinion@CZE }')
                  + expect('original_opinion_penalty_preserved', 'check_variable = { QA_opinion_HUN = opinion@HUN }')
                  + expect('new_origin', 'CZE = { check_variable = { APDC_resource_blockade_origin@GER = 1 } }')
                  + expect('original_origin', 'HUN = { check_variable = { APDC_resource_blockade_origin@GER = 2 } }')
                  + expect('native_import_blocked', 'check_variable = { resource_imported@steel = 0 }')
                  + '''create_import = { resource = steel amount = 8 exporter = CZE }
add_ideas = autarkic_economy_improved
FRA = { set_country_flag = APDC_fully_blockaded add_ideas = uncontrolled_exports }
''' + expect('autarky_switch_keeps_native_market_block', 'has_idea = APDC_native_trade_market_rule NOT = { has_rule = can_access_market }'))
    phases.append(expect('forced_import_still_blocked', 'check_variable = { resource_imported@steel = 0 }')
                  + expect('switch_between_restricted_laws', 'CZE = { check_variable = { APDC_resource_blockade_origin@GER = 1 } }')
                  + expect('second_target', 'FRA = { is_embargoed_by = CZE }')
                  + expect('two_tracked_targets', 'CZE = { check_variable = { APDC_resource_blockade_targets^num = 2 } }')
                  + 'remove_ideas = APDC_native_trade_market_rule\nAPDC_native_trade_market_gate_sync = yes\n'
                  + expect('old_save_reconciliation_restores_market_rule', 'has_idea = APDC_native_trade_market_rule NOT = { has_rule = can_access_market }')
                  + 'CZE = { country_event = { id = qa_resource_blockade.94 hours = 1 } }\nHUN = { country_event = { id = qa_resource_blockade.94 hours = 1 } }\n')
    phases.append(expect('owned_embargo_repaired', 'is_embargoed_by = CZE')
                  + expect('retained_embargo_repaired', 'is_embargoed_by = HUN')
                  + expect('repaired_owned_no_penalty', 'check_variable = { QA_opinion_CZE = opinion@CZE }')
                  + expect('repaired_original_penalty', 'check_variable = { QA_opinion_HUN = opinion@HUN }')
                  + expect('repeated_sync_no_duplicate', 'CZE = { check_variable = { APDC_resource_blockade_targets^num = 2 } }')
                  + 'APDC_end_full_blockade = yes\n'
                  + expect('ending_flag_restores_permission', 'APDC_can_import_strategic_resources = yes')
                  + expect('retained_law_keeps_original_market_rule', 'has_idea = APDC_native_trade_market_rule NOT = { has_rule = can_access_market }'))
    phases.append(expect('owned_released', 'is_embargoed_by = CZE', False)
                  + expect('original_retained_after_release', 'is_embargoed_by = HUN')
                  + expect('original_penalty_after_release', 'check_variable = { QA_opinion_HUN = opinion@HUN }')
                  + expect('other_target_still_blocked', 'FRA = { is_embargoed_by = CZE }')
                  + expect('released_origin_cleared', 'CZE = { has_variable = APDC_resource_blockade_origin@GER }', False)
                  + expect('remaining_single_target', 'CZE = { check_variable = { APDC_resource_blockade_targets^num = 1 } }')
                  + 'APDC_begin_full_blockade = yes\n')
    phases.append(expect('second_cycle_owned_origin', 'CZE = { check_variable = { APDC_resource_blockade_origin@GER = 1 } }')
                  + expect('second_cycle_original_origin', 'HUN = { check_variable = { APDC_resource_blockade_origin@GER = 2 } }')
                  + '''APDC_end_full_blockade = yes
FRA = { clr_country_flag = APDC_fully_blockaded }
''')
    phases.append(expect('concurrent_release_first', 'is_embargoed_by = CZE', False)
                  + expect('concurrent_release_second', 'FRA = { is_embargoed_by = CZE }', False)
                  + expect('all_origins_cleared', 'CZE = { check_variable = { APDC_resource_blockade_targets^num = 0 } }')
                  + expect('unrelated_embargo_untouched', 'CZE = { is_embargoing = ENG }')
                  + expect('original_still_exists', 'is_embargoed_by = HUN')
                  + 'create_import = { resource = steel amount = 8 exporter = CZE }\n')
    phases.append(expect('import_restored', 'check_variable = { resource_imported@steel = 8 }')
                  + expect('released_opinion_unchanged', 'check_variable = { QA_opinion_CZE = opinion@CZE }')
                  + 'APDC_begin_full_blockade = yes\n')
    phases.append(expect('third_cycle_blocked', 'is_embargoed_by = CZE')
                  + 'add_ideas = free_trade\n'
                  + expect('law_exit_restores_permission', 'APDC_can_import_strategic_resources = yes')
                  + expect('law_exit_removes_market_carrier_immediately', 'has_idea = APDC_native_trade_market_rule', False)
                  + expect('law_exit_restores_native_market_permission', 'OR = { AND = { has_country_flag = QA_native_market_baseline_allowed has_rule = can_access_market } AND = { NOT = { has_country_flag = QA_native_market_baseline_allowed } NOT = { has_rule = can_access_market } } }'))
    phases.append(expect('law_exit_removes_owned', 'is_embargoed_by = CZE', False)
                  + expect('law_exit_keeps_original', 'is_embargoed_by = HUN')
                  + expect('law_exit_keeps_original_penalty', 'check_variable = { QA_opinion_HUN = opinion@HUN }')
                  + expect('final_owned_array_empty', 'CZE = { check_variable = { APDC_resource_blockade_targets^num = 0 } }')
                  + expect('final_original_array_empty', 'HUN = { check_variable = { APDC_resource_blockade_targets^num = 0 } }')
                  + 'add_ideas = uncontrolled_exports\n'
                  + expect('direct_add_enables_market_carrier', 'has_idea = APDC_native_trade_market_rule NOT = { has_rule = can_access_market }')
                  + 'remove_ideas = uncontrolled_exports\n'
                  + expect('direct_remove_clears_market_carrier', 'has_idea = APDC_native_trade_market_rule', False)
                  + 'add_ideas = free_trade\n'
                  + 'CZE = { country_event = { id = qa_resource_blockade.95 hours = 1 } }\nlog = "QA_RESOURCE COMPLETE"\n')
    script = 'on_actions = { on_daily_GER = { effect = {\n'
    for i, body in enumerate(phases):
        condition = 'NOT = { has_variable = QA_resource_phase }' if i == 0 else 'check_variable = { QA_resource_phase = ' + str(i) + ' }'
        script += ('if' if i == 0 else 'else_if') + ' = { limit = { ' + condition + ' }\n' + body + 'set_variable = { QA_resource_phase = ' + str(i + 1) + ' }\n}\n'
    script += '} } }\n'
    (driver / 'common/on_actions/QA_resource_blockade.txt').write_text(script, encoding='utf-8')
    hook_checks = ('if = { limit = { NOT = { APDC_can_import_strategic_resources = yes } }\n'
                   + expect('revoke_hook_blocked', 'is_diplomatic_action_valid_embargo = yes', False)
                   + expect('revoke_alias_blocked', 'is_diplomatic_action_valid_revoke_embargo = yes', False)
                   + '} else = {\n')
    # Explicit target/initiator context: GER ROOT, CZE FROM.
    hook_checks += expect('ordinary_embargo_hook_restored', 'is_diplomatic_action_valid_embargo = yes') + '}\n'
    events = '''add_namespace = qa_resource_blockade
country_event = { id = qa_resource_blockade.90 hidden = yes is_triggered_only = yes immediate = { send_embargo = GER } }
country_event = { id = qa_resource_blockade.91 hidden = yes is_triggered_only = yes immediate = { send_embargo = ENG } }
country_event = { id = qa_resource_blockade.94 hidden = yes is_triggered_only = yes immediate = { GER = { log = "QA_RESOURCE BEFORE_FORCED_BREAK [ROOT.GetTag] [?opinion@ROOT]" } set_country_flag = APDC_resource_blockade_native_action break_embargo = GER clr_country_flag = APDC_resource_blockade_native_action GER = { log = "QA_RESOURCE AFTER_FORCED_BREAK [ROOT.GetTag] [?opinion@ROOT]" APDC_resource_blockade_request_sync = yes } } }
country_event = { id = qa_resource_blockade.95 hidden = yes is_triggered_only = yes immediate = { GER = { country_event = { id = qa_resource_blockade.96 hours = 1 } } } }
country_event = { id = qa_resource_blockade.96 hidden = yes is_triggered_only = yes immediate = {
''' + hook_checks + '} }\n'
    (driver / 'events/QA_resource_blockade.txt').write_text(events, encoding='utf-8')
    user = Path('C:/Users/ASUS/Documents/Paradox Interactive/Hearts of Iron IV')
    protected = [user / n for n in ('settings.txt', 'pdx_settings.txt', 'dlc_load.json', 'continue_game.json', 'gameplaysettings.txt', 'launcher-v2.sqlite', 'save games/autosave.hoi4') if (user / n).is_file()]
    (profile / 'expectations.json').write_text(json.dumps(dict(cases=cases, user_files={str(p): sha(p) for p in protected}), indent=2), encoding='utf-8')
    for name in ('launch_private_qa.ps1', 'test_process_cleanup.ps1'):
        shutil.copy2(ROOT / 'tools/performance' / name, profile / ('launch_probe.ps1' if name.startswith('launch_') else name))
    print(json.dumps(dict(profile=str(profile), cases=len(cases))))


def verify(profile):
    data = json.loads((profile / 'expectations.json').read_text('utf-8'))
    log = (profile / 'logs/game.log').read_text('utf-8-sig').replace('\x11', '§').replace('\x13', '£')
    assert 'QA_RESOURCE COMPLETE' in log, 'Test did not finish'
    rule_match = re.search(r'QA_RESOURCE RULE_LABEL \|(.*?)\|', log, re.S)
    expected_rules = '\n设定规则：\n£trigger_no 能进入国际市场（§Y傀儡国§!与§Y宗主国§!之间总是互有市场准入）\n£trigger_no 能购买战略资源'
    assert rule_match and rule_match[1] == expected_rules, 'Both restrictions must resolve under the rules heading'
    failed = re.findall(r'QA_RESOURCE FAIL (\S+)', log)
    assert not failed, failed
    assert set(data['cases']) <= set(re.findall(r'QA_RESOURCE PASS (\S+)', log))
    errors = (profile / 'logs/error.log').read_text('utf-8-sig')
    relevant = [s for s in errors.splitlines() if 'APDC_resource_blockade' in s or 'qa_resource_blockade' in s.lower() or 'APDC_native_trade_rules' in s or 'APDC_native_trade_market' in s]
    assert not relevant, relevant[:20]
    assert all(sha(Path(p)) == digest for p, digest in data['user_files'].items())
    stop = json.loads((profile / 'silent-stop.json').read_text('utf-8-sig'))
    assert not stop['still_running'] and not stop['remaining_helpers'], stop
    result = dict(passed=True, cases=len(data['cases']), profile=str(profile),
                  user_files_unchanged=True, process_stopped=True,
                  visual_verified=False, diplomacy_hooks_evaluated_in_engine=True,
                  resource_rule_label_resolved=True,
                  native_market_permission_tested=True,
                  date_evidence=sorted(set(re.findall(r'\[(2060\.[\d.]+)\].*QA_RESOURCE', log))),
                  runtime_files_sha256={p: sha(ROOT / p) for p in RUNTIME + ['common/ideas/_economic.txt', 'common/scripted_triggers/APDC_native_laws.txt']},
                  launch=json.loads((profile / 'silent-process.json').read_text('utf-8-sig')),
                  cleanup=stop,
                  dlc_load=json.loads((profile / 'dlc_load.json').read_text('utf-8-sig')))
    (OUT / 'engine-checks.log').write_text('\n'.join(s for s in log.splitlines() if 'QA_RESOURCE' in s) + '\n', encoding='utf-8')
    (OUT / 'resolved-rules-section.txt').write_text(rule_match[1].lstrip('\n') + '\n', encoding='utf-8')
    (OUT / 'runtime-validation.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('passed', 'cases', 'profile', 'user_files_unchanged', 'process_stopped', 'visual_verified')}))


def main():
    global OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('check', 'prepare', 'verify'), nargs='?', default='check')
    parser.add_argument('profile', type=Path, nargs='?')
    parser.add_argument('--output', type=Path, default=OUT)
    args = parser.parse_args()
    OUT = args.output
    OUT.mkdir(parents=True, exist_ok=True)
    if args.operation == 'check':
        print(json.dumps(check()))
    else:
        assert args.profile is not None
        (prepare if args.operation == 'prepare' else verify)(args.profile)


if __name__ == '__main__':
    main()
