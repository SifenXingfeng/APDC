"""Prepare native-engine checks of the actual compiled APDC allocation API."""
import argparse
import datetime
import json
import re
import shutil
from pathlib import Path

from common import ROOT, block, check, cond, calc, setv, lower_math, parse
from native_consumer_qa import prepare as prepare_fixtures


def prepare(profile, implementation):
    prepare_fixtures(profile)
    driver = profile / 'driver'
    for name in ['common/dynamic_modifiers/APDC_economy_dynamic_modifiers.txt',
                 'common/scripted_effects/APDC_economy_native_allocation.txt']:
        source = implementation / name
        assert source.is_file(), source
        target = driver / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
    cases = json.loads((profile / 'cases.json').read_text())
    main = cases[0]['tag']

    def assertion(label, test):
        return cond(test, 'log = "QA_IMPL PASS ' + label + '"\n',
                    'log = "QA_IMPL FAIL ' + label + '"\n')

    def verify(label, requested):
        body = calc('qa_native_used', 'APDC_eco_native_zero_available',
                    ('subtract', 'num_of_civilian_factories_available_for_projects'))
        body += assertion(label,
                          check('public_civ', '=', requested) + ' '
                          + check('qa_native_used', '=', requested) + ' '
                          + check('native_public_actual', '=', requested) + ' '
                          + check('native_refresh_use', '=', 0)
                          + ' NOT = { has_country_flag = APDC_eco_native_allocation_unrepresentable }')
        body += ('log = "QA_IMPL STATE ' + label
                 + ' requested=' + str(requested) + ' public=[?APDC_eco_public_civ] '
                 'native=[?APDC_eco_qa_native_used] cap=[?APDC_eco_public_available] '
                 'ratio=[?APDC_eco_native_expected|5] pulse=[?APDC_eco_native_refresh_use]"\n')
        return body

    body = ''
    for entry in cases:
        n = 12 if entry['target'] is None else entry['target']
        case = ('set_country_flag = APDC_eco_initialized\n' + setv('public_civ', n)
                + 'APDC_eco_sync_public_allocation = yes\n' + verify(entry['name'], n))
        body += block(entry['tag'], case)

    tests = ''
    for i, n in enumerate([0, 24, 20, 24, 100, 0, 24]):
        tests += setv('public_civ', n) + 'APDC_eco_sync_public_allocation = yes\n' + verify('round_trip_' + str(i), n)
    # Reproduce the previous saved numerical cache on the same modifier ID.
    tests += (setv('public_civ', 24) + setv('native_expected', -1) + setv('native_refresh_use', 24)
              + 'force_update_dynamic_modifier = yes\nclr_country_flag = APDC_eco_native_allocation_v1\n'
              'APDC_eco_sync_public_allocation = yes\n' + verify('legacy_project_cache', 24))
    tests += (setv('public_civ', 100) + 'APDC_eco_sync_public_allocation = yes\n'
              'add_dynamic_modifier = { modifier = QA_impl_other_projects }\n'
              'APDC_eco_sync_public_allocation = yes\n' + verify('other_project_capacity_clamp', 95)
              + 'remove_dynamic_modifier = { modifier = QA_impl_other_projects }\n'
              'APDC_eco_sync_public_allocation = yes\n')
    tests += (setv('public_civ', 100) + 'add_dynamic_modifier = { modifier = QA_impl_factor }\n'
              'APDC_eco_sync_public_allocation = yes\n' + verify('factor_full_civ_calibration', 100)
              + 'remove_dynamic_modifier = { modifier = QA_impl_factor }\n'
              'APDC_eco_sync_public_allocation = yes\n')
    body += block(main, tests)
    (driver / 'common/dynamic_modifiers/QA_impl.txt').write_text(
        'QA_impl_other_projects = { enable = { always = yes } civilian_factory_use = 5 }\n'
        'QA_impl_factor = { enable = { always = yes } consumer_goods_factor = -0.2 }\n', 'utf-8')
    (driver / 'common/scripted_effects/QA_impl.txt').write_text(lower_math(block('QA_impl_test', body)), 'utf-8')
    after = lower_math(block(main, verify('later_capacity_and_allocation', 100)))
    (driver / 'common/on_actions/QA_consumer.txt').write_text(
        'on_actions = { on_startup = { effect = { log = "QA_IMPL START" '+main+' = { QA_impl_test = yes } } } '
        'on_daily_' + main + ' = { effect = { if = { limit = { NOT = { has_global_flag = QA_impl_done } } '
        + after + 'set_global_flag = QA_impl_done log = "QA_IMPL COMPLETE" } } } }\n', 'utf-8')
    meta = json.loads((profile / 'research.json').read_text())
    meta.update(implementation=str(implementation), fixture='Actual compiled APDC allocation API on native-engine fixtures')
    (profile / 'research.json').write_text(json.dumps(meta, indent=2), 'utf-8')


def prepare_apdc(profile, implementation):
    """Use unchanged APDC 2060 history and actual GUI effects on a private profile."""
    assert not profile.exists(), profile
    driver = profile / 'driver'
    driver.mkdir(parents=True)
    files = ['common/dynamic_modifiers/APDC_economy_dynamic_modifiers.txt',
             'common/scripted_effects/APDC_economy_native_allocation.txt',
             'common/scripted_effects/APDC_economy_backend.txt',
             'common/scripted_effects/APDC_economy_factory_market.txt',
             'common/on_actions/zz_APDC_economy.txt',
             'common/scripted_guis/APDC_economy_panel_ui.txt']
    for name in files:
        target = driver / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(implementation / name, target)
    gui = (implementation / files[-1]).read_text('utf-8-sig')
    panel = parse(gui)[0].get('APDC_eco_panel_ui')
    callbacks = panel.get('effects')
    triggers = panel.get('triggers')

    def contents(text, node):
        return text[node.value_start + 1:node.value_end - 1]

    def assertion(label, test):
        return cond(test, 'log = "QA_APDC PASS ' + label + '"\n',
                    'log = "QA_APDC FAIL ' + label + '"\n')

    def verify(label, expected):
        b = calc('qa_apdc_used', 'APDC_eco_qa_apdc_zero_free',
                 ('subtract', 'num_of_civilian_factories_available_for_projects'))
        b += assertion(label, check('public_civ', '=', expected) + ' '
                       + check('qa_apdc_used', '=', expected) + ' '
                       + check('native_refresh_use', '=', 0) + ' '
                       'NOT = { has_country_flag = APDC_eco_native_allocation_unrepresentable } '
                       'check_variable = { APDC_eco_qa_apdc_projects = modifier@civilian_factory_use }')
        return b + ('log = "QA_APDC STATE ' + label + ' public=[?APDC_eco_public_civ] '
                    'native=[?APDC_eco_qa_apdc_used] cap=[?APDC_eco_public_available] '
                    'free=[?num_of_civilian_factories_available_for_projects] '
                    'project=[?modifier@civilian_factory_use]"\n')

    b = setv('qa_apdc_original', 'APDC_eco_public_civ')
    b += setv('qa_apdc_projects', 'modifier@civilian_factory_use')
    b += setv('public_civ', 0) + 'APDC_eco_refresh_current_supply = yes\n'
    b += setv('qa_apdc_zero_free', 'num_of_civilian_factories_available_for_projects')
    b += verify('zero', 0)
    b += calc('qa_apdc_requested', 'APDC_eco_public_available', ('min', 24))
    b += setv('public_civ', 'APDC_eco_qa_apdc_requested') + 'APDC_eco_refresh_current_supply = yes\n'
    b += verify('requested_24_or_cap', 'APDC_eco_qa_apdc_requested')
    # Invoke the exact GUI callback and enabled trigger, without advancing time.
    for direction in ['minus', 'plus']:
        for i in range(4):
            key = 'APDC_eco_public_' + direction + '_click'
            action = contents(gui, callbacks.get(key))
            enabled = contents(gui, triggers.get(key + '_enabled'))
            b += cond(enabled, action, 'log = "QA_APDC FAIL button_' + direction + '_disabled"\n')
            delta = (i + 1) if direction == 'minus' else (3 - i)
            b += calc('qa_apdc_expected', 'APDC_eco_qa_apdc_requested', ('subtract', delta))
            b += verify('button_' + direction + '_' + str(i), 'APDC_eco_qa_apdc_expected')
    b += setv('public_civ', 'APDC_eco_public_available') + 'APDC_eco_refresh_current_supply = yes\n'
    b += verify('full_capacity', 'APDC_eco_public_available')
    b += setv('qa_apdc_full', 'APDC_eco_public_civ')
    b += contents(gui, callbacks.get('APDC_eco_public_minus_click'))
    b += contents(gui, callbacks.get('APDC_eco_public_plus_click'))
    b += verify('full_capacity_down_up', 'APDC_eco_qa_apdc_full')
    b += (setv('native_expected', -1) + setv('native_refresh_use', 'APDC_eco_public_civ')
          + 'force_update_dynamic_modifier = yes\nclr_country_flag = APDC_eco_native_allocation_v1\n'
          'APDC_eco_refresh_current_supply = yes\n' + verify('legacy_numerical_cache', 'APDC_eco_qa_apdc_full'))
    b += (setv('public_civ', 'APDC_eco_qa_apdc_original') + 'APDC_eco_refresh_current_supply = yes\n'
          + verify('restore_original', 'APDC_eco_qa_apdc_original'))
    b += ('every_country = { limit = { exists = yes } '
          'if = { limit = { OR = { NOT = { has_country_flag = APDC_eco_native_allocation_v1 } '
          'has_country_flag = APDC_eco_native_allocation_unrepresentable '
          'NOT = { check_variable = { APDC_eco_native_refresh_use = 0 } } } } '
          'log = "QA_APDC FAIL world_allocation [THIS.GetTag]" } }\n'
          'log = "QA_APDC INITIAL_COMPLETE"\n')
    b = lower_math(b)
    later = lower_math(verify('after_daily_refresh', 'APDC_eco_qa_apdc_original'))
    onactions = ('on_actions = { on_daily_GER = { effect = { if = { limit = { '
                 'NOT = { has_country_flag = QA_apdc_started } } set_country_flag = QA_apdc_started\n'
                 + b + '} else_if = { limit = { NOT = { has_country_flag = QA_apdc_done } } '
                 + later + 'set_country_flag = QA_apdc_done log = "QA_APDC COMPLETE" } } } }\n')
    (driver / 'common/on_actions/zzzz_QA_native_allocation.txt').write_text(onactions, 'utf-8')
    (profile / 'mod').mkdir()
    descriptor = (ROOT / 'descriptor.mod').read_text('utf-8-sig')
    descriptor = re.sub(r'^path=.*$', 'path="' + ROOT.as_posix() + '"', descriptor, flags=re.M)
    (profile / 'mod/APDC.mod').write_text(descriptor, 'utf-8')
    overlay = ('name="APDC native allocation integration QA"\npath="' + driver.as_posix()
               + '"\nsupported_version="1.19.*"\ndependencies={ "少女前线-APDC" }\n')
    (profile / 'mod/QA_native.mod').write_text(overlay, 'utf-8')
    (driver / 'descriptor.mod').write_text(overlay, 'utf-8')
    (profile / 'dlc_load.json').write_text(json.dumps({'enabled_mods':['mod/APDC.mod','mod/QA_native.mod'], 'disabled_dlcs':[]}), 'utf-8')
    (profile / 'settings.txt').write_text('language="l_simp_chinese"\ngraphics={ size={ x=1280 y=720 } min_gui={ x=1280 y=720 } gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 vsync=no }\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="NEVER"\n', 'utf-8')
    (profile / 'research.json').write_text(json.dumps({'profile':str(profile),'project':str(ROOT),'implementation':str(implementation),'player':'GER','fixture':'APDC normal 2060 history; actual GUI triggers and callbacks; no map or building-level fixture overrides'},indent=2), 'utf-8')
    print(profile)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', type=Path, default=Path('D:/APDC_NativeAllocationQA_' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S')))
    parser.add_argument('--implementation', type=Path, default=ROOT)
    parser.add_argument('--apdc', action='store_true', help='Use the actual APDC 2060 GER opening and GUI callbacks')
    args = parser.parse_args()
    (prepare_apdc if args.apdc else prepare)(args.profile, args.implementation)
