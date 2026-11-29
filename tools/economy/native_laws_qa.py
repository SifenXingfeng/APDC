"""Prepare or verify isolated engine checks for native laws; never launch."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

from common import ROOT, block, parse, walk
from native_laws import CIVIL_GOVERNMENTS, EXTRA_GOVERNMENTS

OUT = ROOT / 'docs/economy/20261120-native-law-rules'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(profile):
    assert not profile.exists(), profile
    driver = profile / 'driver'
    for folder in ('mod', 'driver/common/on_actions', 'driver/common/scripted_effects', 'driver/common/scripted_localisation', 'driver/common/dynamic_modifiers'):
        (profile / folder).mkdir(parents=True, exist_ok=True)
    descriptor = (ROOT / 'descriptor.mod').read_text('utf-8-sig')
    descriptor = re.sub(r'^path=.*$', 'path="' + ROOT.as_posix() + '"', descriptor, flags=re.M)
    (profile / 'mod/APDC.mod').write_text(descriptor, encoding='utf-8')
    overlay = 'name="APDC native law QA"\npath="' + driver.as_posix() + '"\ndependencies={ "少女前线-APDC" }\n'
    (profile / 'mod/QA.mod').write_text(overlay, encoding='utf-8')
    (driver / 'descriptor.mod').write_text(overlay, encoding='utf-8')
    (profile / 'dlc_load.json').write_text(json.dumps({'enabled_mods': ['mod/APDC.mod', 'mod/QA.mod'], 'disabled_dlcs': []}), encoding='utf-8')
    (profile / 'settings.txt').write_text('language="l_simp_chinese"\ngraphics={ size={ x=1280 y=720 } min_gui={ x=1280 y=720 } gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 vsync=no }\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="NEVER"\n', encoding='utf-8')
    ideas = {}
    texts = {}
    for filename in ('_economic.txt', '_manpower.txt'):
        raw = (ROOT / 'common/ideas' / filename).read_text('utf-8-sig')
        for group in parse(raw)[0].children:
            for idea in group.children:
                if idea.value is None:
                    ideas[idea.key] = idea
                    texts[idea.key] = raw
    def available(idea_id, without_tension=False):
        a = ideas[idea_id].get('available')
        raw = texts[idea_id][a.value_start + 1:a.value_end - 1]
        if without_tension:
            from common import patches
            raw = patches(raw, [(n.start, n.end, '') for n in parse(raw) if n.key == 'threat'])
        return raw
    cases = []
    script = ''
    def expect(name, condition, yes=True):
        nonlocal script
        if not yes:
            condition = 'NOT = { AND = { ' + condition + ' } }'
        cases.append(name)
        script += 'if = { limit = { ' + condition + ' } log = "QA_NATIVE PASS ' + name + '" } else = { log = "QA_NATIVE FAIL ' + name + '" }\n'
    # Test support at zero tension. Cancelling the world-tension bonus with an
    # opposing modifier introduces float cancellation at exact boundaries.
    expect('zero_tension_fixture', 'NOT = { threat > 0.001 }')
    # GER also has existing parliamentary war-support modifiers. Neutralize
    # the country's actual aggregate in this QA overlay, not in the product.
    (driver / 'common/dynamic_modifiers/QA_native_laws.txt').write_text(
        'QA_native_support_neutralizer = { enable = { always = yes } war_support_factor = QA_native_support_offset }\n', encoding='utf-8')
    script += ('set_variable = { QA_native_support_offset = modifier@war_support_factor }\n'
               'log = "QA_NATIVE EXISTING_SUPPORT_MODIFIER [?QA_native_support_offset|5]"\n'
               'multiply_variable = { QA_native_support_offset = -1 }\n'
               'add_dynamic_modifier = { modifier = QA_native_support_neutralizer }\n'
               'set_war_support = 0.5\n')
    expect('effective_support_fixture_half', 'has_war_support > 0.49999 has_war_support < 0.50001')
    script += 'set_war_support = 0\n'
    expect('effective_support_fixture_zero', 'has_war_support < 0.001')
    for support in (0, .149, .15, .151, .249, .25, .3):
        for starting in ('war_economy', 'civilian_economy', 'isolation', 'undisturbed_isolation'):
            script += 'add_ideas = ' + starting + '\nset_war_support = ' + str(support) + '\nset_political_power = 123\nAPDC_eco_enforce_native_economy = yes\n'
            expected = 'undisturbed_isolation' if support <= .15 else 'isolation' if .15 < support <= .25 and starting not in ('isolation', 'undisturbed_isolation') else starting
            expect('demotion_' + str(support).replace('.', '_') + '_' + starting, 'has_idea = ' + expected + ' has_political_power = 123 NOT = { has_political_power = 124 }')
    for idea_id, threshold in [('isolation', .15), ('civilian_economy', .25), ('low_economic_mobilisation', .5), ('partial_economic_mobilisation', .5), ('war_economy', .75)]:
        script += 'set_politics = { ruling_party = authoritarianism elections_allowed = no }\n'
        for number, value in enumerate([threshold - .001, threshold, threshold + .001]):
            script += 'clear_variable = APDC_eco_law_native_economy_next_date\nset_war_support = ' + str(value) + '\n'
            expect(idea_id + '_support_' + str(number), available(idea_id, without_tension=True), value > threshold)
    for idea_id in ('low_economic_mobilisation', 'partial_economic_mobilisation', 'war_economy'):
        n = ideas[idea_id].get('available').get('threat')
        expect(idea_id + '_low_tension', texts[idea_id][n.start:n.end], False)
    script += 'add_named_threat = { threat = 100 name = QA_NATIVE_TENSION }\n'
    expect('high_tension_fixture', 'threat > 0.75')
    for idea_id in ('low_economic_mobilisation', 'partial_economic_mobilisation', 'war_economy'):
        n = ideas[idea_id].get('available').get('threat')
        expect(idea_id + '_high_tension', texts[idea_id][n.start:n.end])
    for idea_id in ('war_economy', 'extensive_conscription', 'service_by_requirement', 'closed_economy'):
        node = next(n for n in walk([ideas[idea_id].get('available')]) if n.key == 'OR' and {'fascism', 'communism'} <= {c.value for c in n.children if c.key == 'has_government'})
        condition = texts[idea_id][node.start:node.end]
        for gov in EXTRA_GOVERNMENTS:
            script += 'set_politics = { ruling_party = ' + gov + ' elections_allowed = no }\n'
            expect(idea_id + '_' + gov, condition)
    script += 'add_ideas = war_economy\nclear_variable = APDC_eco_law_native_trade_laws_next_date\n'
    for gov in (*CIVIL_GOVERNMENTS, *EXTRA_GOVERNMENTS, 'communism', 'fascism'):
        script += 'set_politics = { ruling_party = ' + gov + ' elections_allowed = no }\n'
        expect('limited_exports_' + gov, available('limited_exports'), gov not in CIVIL_GOVERNMENTS)
    script += 'clr_country_flag = APDC_fully_blockaded\n'
    expect('uncontrolled_without_blockade', available('uncontrolled_exports'), False)
    script += 'set_country_flag = APDC_fully_blockaded\n'
    expect('uncontrolled_with_blockade', available('uncontrolled_exports'))
    for supply in (9, 10, 11):
        script += 'set_variable = { APDC_eco_demand_m = 10 }\nset_variable = { APDC_eco_supply_m = ' + str(supply) + ' }\n'
        expect('autarky_supply_' + str(supply), available('autarkic_economy_improved'), supply >= 10)
    for law, coefficient in [('undisturbed_isolation', 1.4), ('isolation', 1.15)]:
        script += 'add_ideas = ' + law + '\nAPDC_eco_refresh_policies = yes\n'
        expect('coefficient_' + law, 'check_variable = { APDC_eco_population_base = ' + str(coefficient) + ' }')
    summaries = json.loads((ROOT / 'tools/assets/native_laws/summaries.json').read_text('utf-8'))['summaries']
    loc = ''
    for number, idea_id in enumerate(summaries):
        name = 'QANativeSummary' + str(number)
        loc += block('defined_text', 'name = ' + name + '\ntext = { localization_key = ' + idea_id + '_desc }')
        script += 'log = "QA_NATIVE SUMMARY ' + idea_id + ' |[' + name + ']|"\n'
    script += 'log = "QA_NATIVE COMPLETE"\n'
    (driver / 'common/scripted_effects/QA_native_laws.txt').write_text(block('QA_native_laws', script), encoding='utf-8')
    (driver / 'common/scripted_localisation/QA_native_laws.txt').write_text(loc, encoding='utf-8')
    (driver / 'common/on_actions/zzzz_QA_native_laws.txt').write_text('on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_country_flag = QA_native_done } } set_country_flag = QA_native_done QA_native_laws = yes } } } }\n', encoding='utf-8')
    user = Path('C:/Users/ASUS/Documents/Paradox Interactive/Hearts of Iron IV')
    protected = [user / n for n in ('settings.txt', 'pdx_settings.txt', 'dlc_load.json', 'continue_game.json', 'gameplaysettings.txt', 'launcher-v2.sqlite', 'save games/autosave.hoi4') if (user / n).is_file()]
    (profile / 'expectations.json').write_text(json.dumps(dict(cases=cases, summaries=summaries, user_files={str(p): sha(p) for p in protected}), ensure_ascii=False, indent=2), encoding='utf-8')
    shutil.copy2(ROOT / 'tools/performance/launch_private_qa.ps1', profile / 'launch_probe.ps1')
    shutil.copy2(ROOT / 'tools/performance/test_process_cleanup.ps1', profile / 'test_process_cleanup.ps1')
    print(profile, len(cases))


def verify(profile):
    expected = json.loads((profile / 'expectations.json').read_text('utf-8'))
    log = (profile / 'logs/game.log').read_text('utf-8-sig').replace('\x11', '§').replace('\x13', '£')
    assert 'QA_NATIVE COMPLETE' in log
    failures = re.findall(r'QA_NATIVE FAIL (\S+)', log)
    assert not failures, failures
    assert set(re.findall(r'QA_NATIVE PASS (\S+)', log)) == set(expected['cases'])
    for idea_id, summary in expected['summaries'].items():
        assert 'QA_NATIVE SUMMARY ' + idea_id + ' |§L' + summary + '§!|' in log, idea_id
    assert all(sha(Path(p)) == value for p, value in expected['user_files'].items())
    result = dict(profile=str(profile), passed=len(expected['cases']), resolved_summaries=20, user_files_unchanged=True, visual_verified=False)
    (OUT / 'runtime-validation.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result))


def main():
    global OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('prepare', 'verify'))
    parser.add_argument('profile', type=Path)
    parser.add_argument('--output', type=Path, default=OUT)
    args = parser.parse_args()
    OUT = args.output
    OUT.mkdir(parents=True, exist_ok=True)
    (prepare if args.operation == 'prepare' else verify)(args.profile)


if __name__ == '__main__':
    main()
