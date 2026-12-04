"""Install and check the approved shared-slot construction set."""
import argparse
from collections import Counter
import csv
from datetime import datetime
import hashlib
import io
import json
from pathlib import Path
import re
import sys

from shared_building_catalog import (
    BUILDINGS, GLASS_TEXTURE, GRID_ICON_FRAMES, NEW_ICON_FRAMES, NORMAL_TEXTURE, OUTPUTS,
    POLITICAL_POWER_PER_HUB, PRIVATE_ICON_FRAMES, SPECIAL_GROUP, SPECIAL_KEYS, SPECULAR_TEXTURE,
)
from economy_progress import FIXED_BUILDING_GAIN

ROOT = Path(__file__).resolve().parents[1]
GAME = Path('D:/SteamLibrary/steamapps/common/Hearts of Iron IV')
sys.path.insert(0, str(ROOT/'tools/unit_overhaul'))
from cw import parse, patches

KEYS = {b.key: b for b in BUILDINGS}
GRIDS = tuple(GRID_ICON_FRAMES)
PRIORITY_BUILDINGS = SPECIAL_KEYS + GRIDS
BASE_FRAME = 33
ICON_SOURCE = ROOT / 'tools/assets/building_icons'
BUILDING_FRAMES = {b.key: index for index, b in enumerate(
    (building for building in BUILDINGS if building.key not in NEW_ICON_FRAMES), BASE_FRAME + 1)}
BUILDING_FRAMES.update(NEW_ICON_FRAMES)
ICON_FRAMES = max(*BUILDING_FRAMES.values(), *PRIVATE_ICON_FRAMES.values(), *GRID_ICON_FRAMES.values())
MODEL_DIR = 'gfx/models/buildings/APDC_shared_buildings'
STRIP = 'gfx/interface/buildings/APDC_shared_building_icon_strip.dds'
GFX = 'interface/zzzzz_APDC_shared_buildings.gfx'
NATIVE_BUILDINGS = 'common/buildings/00_buildings.txt'
SHARED_BUILDINGS = 'common/buildings/APDC_shared_buildings.txt'
BUILDING_MODIFIERS = 'common/modifier_definitions/APDC_shared_buildings.txt'
GRID_LOCK = 'APDC_specialization_requires_grid'
GRID_LOCK_TECH = 'APDC_internal_specialization_grid_lock'
RUNTIME_EFFECTS = 'common/scripted_effects/APDC_shared_buildings.txt'
RUNTIME_MODIFIERS = 'common/dynamic_modifiers/APDC_shared_buildings.txt'
RUBLE_ICON = '£APDC_ruble_texticon£'
OFFICE_TAX_K = 100
TRACK_LABELS = {
    'education': ('教育水平', 'Education level'), 'defense': ('国防发展等级', 'Defense development'),
    'society': ('社会发展等级', 'Social development'), 'science': ('科研发展等级', 'Scientific development'),
    'medical': ('医疗水平', 'Healthcare level'), 'food': ('温饱水平', 'Food security'),
}


def block(name, lines):
    return f'{name} = {{\n' + ''.join('    '+line+'\n' for line in lines) + '}\n'


def state_modifiers(b):
    if b.track == 'political_power':
        return {'APDC_building_daily_political_power': str(POLITICAL_POWER_PER_HUB)}
    if b.track:
        return {f'APDC_building_weekly_{b.track}': str(OFFICE_TAX_K) if b.track == 'finance' else str(FIXED_BUILDING_GAIN)}
    if b.boosts:
        target = 'APDC_' + b.boosts
        track = KEYS[target].track
        return {f'APDC_building_output_{track}_factor': '0.25',
                f'state_production_speed_{target}_factor': '0.15'}
    if b.factory:
        return {'local_factory_energy_consumption': '-0.25',
                f'state_production_speed_{b.factory}_factor': '0.15',
                f'state_repair_speed_{b.factory}_factor': '0.25'}
    assert b.key == 'APDC_mining_hub'
    return {'state_resources_factor': '0.25', 'state_production_speed_infrastructure_factor': '0.25'}


def building_definitions(specialized=False):
    definitions = [] if specialized else block(GRID_LOCK, [
        'base_cost = 1', 'icon_frame = 30', 'show_on_map = 0', 'value = 0',
        'always_shown = no', 'hide_if_missing_tech = yes',
        f'level_cap = {{ state_max = 1 group_by = {SPECIAL_GROUP} }}',
    ]).rstrip().splitlines()
    for b in BUILDINGS:
        if b.special != specialized:
            continue
        cap = f'state_max = {b.cap} shares_slots = yes'
        if b.special:
            cap += ' group_by = ' + SPECIAL_GROUP
        modifiers = ' '.join(f'{key} = {amount}' for key, amount in state_modifiers(b).items())
        rows = [f'base_cost = {b.cost}', f'icon_frame = {BUILDING_FRAMES[b.key]}', f'show_on_map = {b.cap}',
                'value = 1', 'show_modifier = yes', 'infrastructure_construction_effect = yes',
                f'level_cap = {{ {cap} }}', f'state_modifiers = {{ {modifiers} }}']
        if b.coastal:
            rows.append('only_costal = yes')
        if b.factory:
            rows.append('affects_energy = yes')
        definitions.extend(block(b.key, rows).rstrip().splitlines())
    return block('buildings', definitions)


def stronghold_definition(content):
    node = next(n.get('stronghold_network') for n in parse(content) if n.key == 'buildings')
    edits = [(child.start, child.end, '') for child in node.children
             if child.key in ('dlc_allowed', 'hide_if_missing_tech')]
    cap = node.get('level_cap')
    group = cap.get('group_by')
    edit = (group.value_start, group.value_end, SPECIAL_GROUP) if group else (
        cap.value_end-1, cap.value_end-1, '\tgroup_by = '+SPECIAL_GROUP+'\n\t\t')
    return patches(content, edits+[edit])


def specialization_order(native, special_blocks):
    group = parse(native)[0]
    ordered = [n for n in group.children if n.key in PRIORITY_BUILDINGS]
    regular_shared = [n for n in group.children if n.key not in PRIORITY_BUILDINGS
                      and n.get('level_cap') and n.get('level_cap').val('shares_slots') == 'yes']
    assert regular_shared and group.key == 'buildings'
    content = dict(special_blocks)
    for key in ('stronghold_network', *GRIDS):
        node = group.get(key)
        content[key] = native[node.start:node.end]
        if key in GRID_ICON_FRAMES:
            frame = node.get('icon_frame')
            content[key] = patches(content[key], [(frame.value_start-node.start, frame.value_end-node.start,
                                                   str(GRID_ICON_FRAMES[key]))])
    assert set(content) == set(PRIORITY_BUILDINGS)
    if ([node.key for node in ordered] == list(PRIORITY_BUILDINGS)
            and ordered[-1].end < regular_shared[0].start
            and all(native[node.start:node.end] == content[node.key] for node in ordered)):
        return native

    def whole_entry(node):
        return native.rfind('\n', 0, node.start)+1, native.index('\n', node.end)+1

    edits = []
    for node in ordered:
        start, end = whole_entry(node)
        blank_line = re.match(r'[ \t]*\n', native[end:])
        edits.append((start, end + (blank_line.end() if blank_line else 0), ''))
    start, _ = whole_entry(regular_shared[0])
    new_blocks = ''.join('\t'+content[key]+'\n\n' for key in PRIORITY_BUILDINGS)
    return patches(native, [*edits, (start, start, new_blocks)])


def forward_modifier_names():
    # Native construction inserts each type into the grid in registry order.
    # Declare the speed/repair tokens that the earlier buildings reference.
    names = {key for b in BUILDINGS if b.special for key in state_modifiers(b)
             if key.startswith(('state_production_speed_', 'state_repair_speed_'))}
    names.update(('state_production_speed_bunker_factor', 'state_production_speed_coastal_bunker_factor',
                  'state_bunker_max_level_terrain_limit', 'state_coastal_bunker_max_level_terrain_limit'))
    names.discard('state_production_speed_infrastructure_factor')
    return sorted(names)


def forward_modifier_definitions():
    return ''.join(f'{name} = {{ category = state color_type = good value_type = '
                   + ('number' if name.endswith('_terrain_limit') else 'percentage')
                   + ' precision = 2 }\n' for name in forward_modifier_names())


def modifiers():
    result = []
    for track in OUTPUTS:
        interval = 'daily' if track == 'political_power' else 'weekly'
        result.append(f'APDC_building_{interval}_{track} = {{ category = state color_type = good value_type = number precision = 2 }}')
        result.append(f'APDC_building_output_{track}_factor = {{ category = state color_type = good value_type = percentage precision = 2 }}')
    return '\n'.join(result)+'\n'+forward_modifier_definitions()


def scaled_specialization_effects():
    # Add only the difference from the building's native effect. This retains
    # the base effects in its construction tooltip and leaves other sources alone.
    effects = [
        '# State scope. A zero factor cancels only the affected building bonuses.',
        'set_temp_variable = { APDC_shared_effects_changed = 0 }',
    ]
    dynamic_modifiers = []
    for building in (b for b in BUILDINGS if b.special):
        name = f'APDC_shared_efficiency_{building.source}'
        weighted_levels = name + '_levels'
        has_modifier = f'has_dynamic_modifier = {{ modifier = {name} }}'
        level = f'non_damaged_building_level@{building.key}'
        effects += [
            f'if = {{ limit = {{ NOT = {{ check_variable = {{ APDC_shared_factory_delta = 0 }} }} check_variable = {{ {level} > 0 }} }}',
            f'    set_temp_variable = {{ APDC_shared_next_levels = {level} }}',
            '    multiply_temp_variable = { APDC_shared_next_levels = APDC_shared_factory_delta }',
            f'    if = {{ limit = {{ OR = {{ NOT = {{ {has_modifier} }}',
            f'        NOT = {{ check_variable = {{ {weighted_levels} = APDC_shared_next_levels }} }}',
            '    } }',
            f'        set_variable = {{ {weighted_levels} = APDC_shared_next_levels }}',
        ]
        rows = ['enable = { always = yes }']
        for index, (key, amount) in enumerate(state_modifiers(building).items(), 1):
            assert key != 'local_factories', 'An effect must not change its own efficiency input'
            value = f'{name}_effect_{index}'
            rows.append(f'{key} = {value}')
            effects += [
                f'        set_variable = {{ {value} = {weighted_levels} }}',
                f'        multiply_variable = {{ {value} = {amount} }}',
            ]
        effects += [
            f'        if = {{ limit = {{ NOT = {{ {has_modifier} }} }} add_dynamic_modifier = {{ modifier = {name} }} }}',
            '        set_temp_variable = { APDC_shared_effects_changed = 1 }',
            '    }',
            '}',
            f'else_if = {{ limit = {{ {has_modifier} }}',
            f'    remove_dynamic_modifier = {{ modifier = {name} }}',
            '    set_temp_variable = { APDC_shared_effects_changed = 1 }',
            '}',
        ]
        dynamic_modifiers.append(block(name, rows))
    effects.append('if = { limit = { check_variable = { APDC_shared_effects_changed = 1 } } force_update_dynamic_modifier = yes }')
    refresh = block('APDC_shared_refresh_building_effects', [
        'set_temp_variable = { APDC_shared_factory_delta = modifier@local_factories }',
        'clamp_temp_variable = { var = APDC_shared_factory_delta min = -1 }',
        'if = { limit = { check_variable = { APDC_shared_factory_delta = 0 } }',
        '    if = { limit = { NOT = { has_state_flag = APDC_shared_zero_scaling_checked } }',
        '        APDC_shared_apply_building_efficiency = yes',
        '        set_state_flag = APDC_shared_zero_scaling_checked',
        '    }',
        '}',
        'else = {',
        '    clr_state_flag = APDC_shared_zero_scaling_checked',
        '    APDC_shared_apply_building_efficiency = yes',
        '}',
    ]) + block('APDC_shared_apply_building_efficiency', effects)
    return refresh, '\n'.join(dynamic_modifiers)


def economic_output():
    fields = {track: f'APDC_eco_{track}_building_gain' for track in OUTPUTS if track != 'political_power'}
    body = [f'set_variable = {{ {field} = 0 }}' for field in fields.values()]
    body.extend([
        'every_controlled_state = {',
        '    APDC_shared_refresh_building_effects = yes',
        '    set_temp_variable = { APDC_shared_output_efficiency = modifier@local_factories }',
        '    add_to_temp_variable = { APDC_shared_output_efficiency = 1 }',
        '    clamp_temp_variable = { var = APDC_shared_output_efficiency min = 0 }',
    ])
    for track in fields:
        b = OUTPUTS[track]
        # Work in fixed-point ticks until the state's output multiplier is applied.
        # Apply the state's percentage bonus before converting levels to output.
        level = f'non_damaged_building_level@{b.key}'
        cache = f'APDC_shared_{track}_output'
        modifier = f'modifier@APDC_building_output_{track}_factor'
        body.extend([
            f'    if = {{ limit = {{ check_variable = {{ {level} > 0 }} }}',
            '        if = { limit = { OR = {',
            f'            NOT = {{ check_variable = {{ {cache}_level = {level} }} }}',
            f'            NOT = {{ check_variable = {{ {cache}_efficiency = APDC_shared_output_efficiency }} }}',
            f'            NOT = {{ check_variable = {{ {cache}_factor = {modifier} }} }}',
            '        } }',
            f'            set_variable = {{ {cache}_level = {level} }}',
            f'            set_variable = {{ {cache}_efficiency = APDC_shared_output_efficiency }}',
            f'            set_variable = {{ {cache}_factor = {modifier} }}',
            f'            set_variable = {{ {cache} = {cache}_level }}',
            f'            multiply_variable = {{ {cache} = APDC_shared_output_efficiency }}',
            f'            set_temp_variable = {{ APDC_building_multiplier = {cache}_factor }}',
            '            add_to_temp_variable = { APDC_building_multiplier = 1 }',
            f'            multiply_variable = {{ {cache} = APDC_building_multiplier }}',
            '        }',
            f'        add_to_variable = {{ PREV.{fields[track]} = {cache} }}',
            '    }',
        ])
    body.append('}')
    body.extend([
        'set_variable = { APDC_eco_finance_building_gain_k = APDC_eco_finance_building_gain }',
        f'multiply_variable = {{ APDC_eco_finance_building_gain_k = {OFFICE_TAX_K} }}',
    ])
    for track, field in fields.items():
        factor = OFFICE_TAX_K / 1000 if track == 'finance' else FIXED_BUILDING_GAIN
        body.append(f'multiply_variable = {{ {field} = {factor} }}')
    return block('APDC_eco_collect_shared_building_output', body)


def administrative_output():
    return block('APDC_remove_administrative_contribution', [
        'if = { limit = { has_variable = APDC_admin_state_controller }',
        '    set_temp_variable = { APDC_admin_previous_output = APDC_admin_state_output }',
        '    var:APDC_admin_state_controller = { subtract_from_variable = { APDC_admin_pp_next = APDC_admin_previous_output } }',
        '    clear_variable = APDC_admin_state_controller',
        '}',
    ]) + block('APDC_collect_administrative_output', [
        'if = { limit = { NOT = { has_global_flag = APDC_admin_contributions_ready } }',
        '    clear_variable = APDC_admin_state_controller',
        '}',
        'if = { limit = { check_variable = { non_damaged_building_level@APDC_administrative_hub > 0 } controller = { exists = yes } }',
        '    set_temp_variable = { APDC_admin_current_controller = 0 }',
        '    controller = { set_temp_variable = { APDC_admin_current_controller = THIS } }',
        '    if = { limit = { OR = {',
        '        NOT = { check_variable = { APDC_admin_state_controller = APDC_admin_current_controller } }',
        '        NOT = { check_variable = { APDC_admin_state_intact = non_damaged_building_level@APDC_administrative_hub } }',
        '        NOT = { check_variable = { APDC_admin_state_efficiency = modifier@local_factories } }',
        '        NOT = { check_variable = { APDC_admin_state_bonus = modifier@APDC_building_output_political_power_factor } }',
        '    } }',
        '        APDC_remove_administrative_contribution = yes',
        '        set_variable = { APDC_admin_state_controller = APDC_admin_current_controller }',
        '        set_variable = { APDC_admin_state_intact = non_damaged_building_level@APDC_administrative_hub }',
        '        set_variable = { APDC_admin_state_efficiency = modifier@local_factories }',
        '        set_variable = { APDC_admin_state_bonus = modifier@APDC_building_output_political_power_factor }',
        '        set_temp_variable = { APDC_admin_output = APDC_admin_state_efficiency }',
        '        add_to_temp_variable = { APDC_admin_output = 1 }',
        '        clamp_temp_variable = { var = APDC_admin_output min = 0 }',
        '        set_temp_variable = { APDC_admin_bonus = APDC_admin_state_bonus }',
        '        add_to_temp_variable = { APDC_admin_bonus = 1 }',
        '        multiply_temp_variable = { APDC_admin_output = APDC_admin_bonus }',
        '        multiply_temp_variable = { APDC_admin_output = APDC_admin_state_intact }',
        f'        multiply_temp_variable = {{ APDC_admin_output = {POLITICAL_POWER_PER_HUB} }}',
        '        set_variable = { APDC_admin_state_output = APDC_admin_output }',
        '        controller = { add_to_variable = { APDC_admin_pp_next = APDC_admin_output } }',
        '    }',
        '}',
        'else_if = { limit = { has_variable = APDC_admin_state_controller } APDC_remove_administrative_contribution = yes }',
    ]) + block('APDC_update_administrative_output', [
        'if = { limit = { NOT = { check_variable = { APDC_admin_pp = APDC_admin_pp_next } } }',
        '    set_variable = { APDC_admin_pp = APDC_admin_pp_next }',
        '    if = { limit = { check_variable = { APDC_admin_pp > 0 } }',
        '        if = { limit = { NOT = { has_dynamic_modifier = { modifier = APDC_administrative_political_power } } }',
        '            add_dynamic_modifier = { modifier = APDC_administrative_political_power }',
        '        }',
        '    }',
        '    else = { remove_dynamic_modifier = { modifier = APDC_administrative_political_power } }',
        '    force_update_dynamic_modifier = yes',
        '}',
    ])


def runtime_economy():
    """Update only the affected branches of the currently installed economy."""
    backend = 'common/scripted_effects/APDC_economy_backend.txt'
    welfare = 'common/scripted_effects/APDC_economy_living_growth.txt'
    ui = 'common/scripted_localisation/APDC_economy_ui.txt'
    files = {name: (ROOT/name).read_text(encoding='utf-8-sig') for name in (backend, welfare, ui)}

    def append_once(content, anchor, line, before=False):
        if line in content:
            return content
        assert content.count(anchor) == 1, anchor
        return content.replace(anchor, line+'\n'+anchor if before else anchor+'\n'+line, 1)

    text = files[backend]
    income = re.search(r'^set_variable = \{ APDC_eco_weekly_income_m = (\w+) \}$', text, re.M)
    assert income
    text = append_once(text, income[0], f'add_to_temp_variable = {{ {income[1]} = APDC_eco_finance_building_gain }}', before=True)
    anchor = 'clr_country_flag = APDC_eco_research_counted_today\nAPDC_eco_calculate_budget = yes'
    if 'APDC_eco_collect_shared_building_output = yes' not in text:
        assert text.count(anchor) == 1
        text = text.replace(anchor, anchor.replace('\n', '\nAPDC_eco_collect_shared_building_output = yes\n', 1), 1)
    for track in ('society', 'science', 'defense'):
        text = append_once(text, f'add_to_variable = {{ APDC_eco_{track} = modifier@APDC_eco_{track}_weekly }}',
                           f'add_to_variable = {{ APDC_eco_{track} = APDC_eco_{track}_building_gain }}')
    files[backend] = text
    for track in ('food', 'education', 'medical'):
        files[welfare] = append_once(files[welfare],
            f'subtract_from_variable = {{ APDC_eco_{track}_change = APDC_eco_living_population_base }}',
            f'add_to_variable = {{ APDC_eco_{track}_change = APDC_eco_{track}_building_gain }}')

    display = [('APDCEconomySourceWeeklyFinanceBuildingGain', 'APDC_ECO_WEEKLY_TIP', [
        ('APDC_ECO_BUILDING_TAX_M', 'APDC_eco_finance_building_gain < 1', 'APDC_eco_finance_building_gain > 0'),
        ('APDC_ECO_BUILDING_TAX_LARGE', 'NOT = { check_variable = { APDC_eco_finance_building_gain < 1 } }', ''),
    ])]
    values = {
        'APDC_ECO_BUILDING_TAX_M': r'金融税收：§G+[?APDC_eco_finance_building_gain_k|2]§!K£APDC_ruble_texticon£\n',
        'APDC_ECO_BUILDING_TAX_LARGE': r'金融税收：§G+[?APDC_eco_finance_building_gain|2]§!M£APDC_ruble_texticon£\n',
    }
    for track in ('food', 'education', 'medical'):
        key = 'APDC_ECO_FIXED_BUILDING_'+track.upper()
        name = 'APDCEconomyBuilding'+track.title()+'Gain'
        display.append((name, f'APDC_ECO_{track.upper()}_WEEKLY_TIP', [
            (key, f'APDC_eco_{track}_building_gain > 0', ''),
        ]))
        values[key] = f'{OUTPUTS[track].name}：§G+[?APDC_eco_{track}_building_gain|2]§!\\n'
    for name, _, branches in display:
        if f'name = {name}\n' in files[ui]:
            continue
        rows = [f'name = {name}']
        for key, condition, extra in branches:
            trigger = condition if condition.startswith('NOT =') else f'check_variable = {{ {condition} }}'
            if extra:
                trigger += f' check_variable = {{ {extra} }}'
            rows.append(f'text = {{ trigger = {{ {trigger} }} localization_key = {key} }}')
        rows.append('text = { localization_key = APDC_ECO_EMPTY }')
        files[ui] += '\n'+block('defined_text', rows)
    for lang in ('simp_chinese', 'english'):
        path = f'localisation/{lang}/APDC_economy_panel_l_{lang}.yml'
        text = (ROOT/path).read_text(encoding='utf-8-sig')
        for name, target, _ in display:
            pattern = rf'^( {target}:0 "[^\r\n]*)(")$'
            match = re.search(pattern, text, re.M)
            assert match, target
            reference = f'[{name}]'
            if reference not in match[1]:
                text = text[:match.end(1)]+reference+text[match.end(1):]
        for key, value in values.items():
            if f' {key}:0 ' not in text:
                text = text.rstrip('\n')+f'\n {key}:0 "{value}"\n'
        files[path] = text
    return files


def grid_rules():
    grid = ' '.join(f'check_variable = {{ building_level@{key} > 0 }}' for key in GRIDS)
    triggers = block('APDC_state_has_specialization_grid', [f'OR = {{ {grid} }}'])
    # The internal, unbuildable level consumes only the specialization cap.
    # A terrain cap does not block shared-slot construction in the native UI.
    lock = block('technologies', block(GRID_LOCK_TECH, [
        'allow = { always = no }', 'start_year = 2060', 'research_cost = 1',
        f'enable_building = {{ building = {GRID_LOCK} level = 1 }}',
        'ai_will_do = { factor = 0 }',
    ]).rstrip().splitlines())
    effect = block('APDC_update_specialization_grid_gate', [
        f'if = {{ limit = {{ check_variable = {{ building_level@{GRID_LOCK} > 0 }} }}',
        '    if = { limit = { OR = { APDC_state_has_specialization_grid = yes has_state_flag = APDC_pollution_black } }',
        f'        set_building_level = {{ type = {GRID_LOCK} level = 0 }}',
        '    }',
        '}',
        'else_if = { limit = { APDC_state_has_specialization_grid = no NOT = { has_state_flag = APDC_pollution_black } }',
        f'    set_building_level = {{ type = {GRID_LOCK} level = 1 }}',
        '}',
    ])
    unlock = ('limit = { APDC_country_is_active = yes NOT = { has_tech = stronghold_network_tech } } '
              'set_technology = { stronghold_network_tech = 1 popup = no }')
    specialization = (ROOT/'common/scripted_effects/APDC_state_specialization.txt').is_file()
    state_pass = ('every_state = {{ APDC_update_specialization_grid_gate = yes '
                  '{} APDC_shared_refresh_building_effects = yes APDC_collect_administrative_output = yes {} }}')
    category_sync = 'APDC_sync_state_category_modifier = yes'
    spec_init = 'APDC_spec_initialize_watched_state = yes'
    spec_index_ready = 'APDC_spec_watch_index_ready'
    startup_spec = f'{spec_init} ' if specialization else ''
    startup = state_pass.format(
        f'{category_sync} {startup_spec}APDC_population_density_startup = yes',
        'clr_state_flag = APDC_roof_flag_present APDC_poll_roof_flag = yes',
    )
    daily = state_pass.format('APDC_population_density_daily = yes', 'APDC_poll_roof_flag = yes')
    native_growth_pending = 'APDC_population_native_growth_pending'
    reset_output = 'every_country = { set_variable = { APDC_admin_pp_next = 0 } }'
    ready = 'APDC_admin_contributions_ready'
    update_output = 'every_country = { APDC_update_administrative_output = yes }'
    actions = block('on_actions', [
        'on_startup = { effect = {',
        f'    every_country = {{ {unlock} }}',
        f'    clr_global_flag = {ready}',
        '    '+reset_output,
        *(['    APDC_spec_reset_watch = yes'] if specialization else []),
        '    '+startup,
        *([f'    set_global_flag = {spec_index_ready}'] if specialization else []),
        f'    set_global_flag = {ready}',
        '    '+update_output,
        '} }',
        'on_monthly = { effect = {',
        '    if = { limit = { NOT = { has_global_flag = APDC_population_native_growth_month_lock } }',
        '        set_global_flag = { flag = APDC_population_native_growth_month_lock value = 1 days = 7 }',
        f'        set_global_flag = {native_growth_pending}',
        '    }',
        '} }',
        'on_daily = { effect = {',
        f'    if = {{ {unlock} }}',
        '    if = { limit = { NOT = { has_global_flag = APDC_specialization_daily_lock } }',
        '        set_global_flag = { flag = APDC_specialization_daily_lock value = 1 days = 1 }',
        *([
            f'        if = {{ limit = {{ NOT = {{ has_global_flag = {spec_index_ready} }} }}',
            '            APDC_spec_reset_watch = yes',
            f'            every_state = {{ {category_sync} {spec_init} }}',
            f'            set_global_flag = {spec_index_ready}',
            '        }',
            '        every_country = { APDC_spec_poll_capital = yes }',
            '        APDC_spec_poll_watched_states = yes',
        ] if specialization else []),
        f'        if = {{ limit = {{ NOT = {{ has_global_flag = {ready} }} }} {reset_output} }}',
        # A legacy save made in the month-start hour has the migration flag already set.
        f'        if = {{ limit = {{ has_global_flag = APDC_population_migration_pending }} set_global_flag = {native_growth_pending} }}',
        '        '+daily,
        f'        if = {{ limit = {{ has_global_flag = {native_growth_pending} }} clr_global_flag = {native_growth_pending} }}',
        f'        if = {{ limit = {{ NOT = {{ has_global_flag = {ready} }} }} set_global_flag = {ready} }}',
        '        '+update_output,
        '        if = { limit = { has_global_flag = APDC_population_migration_pending }',
        '            APDC_population_migration_settle_month = yes',
        '            clr_global_flag = APDC_population_migration_pending',
        '        }',
        '    }',
        '} }',
        'on_state_control_changed = { effect = {',
        f'    if = {{ limit = {{ has_global_flag = {ready} }}',
        '        FROM.FROM = { APDC_collect_administrative_output = yes }',
        '        ROOT = { APDC_update_administrative_output = yes }',
        '        FROM = { APDC_update_administrative_output = yes }',
        '    }',
        '} }',
    ])
    refresh_effects, dynamic_modifiers = scaled_specialization_effects()
    return {
        'common/scripted_triggers/APDC_shared_buildings.txt': triggers,
        RUNTIME_MODIFIERS: dynamic_modifiers + block('APDC_administrative_political_power', [
            'enable = { always = yes }', 'political_power_gain = APDC_admin_pp',
        ]),
        'common/technologies/APDC_shared_buildings.txt': lock,
        RUNTIME_EFFECTS: effect+refresh_effects+economic_output()+administrative_output(),
        'common/on_actions/zz_APDC_shared_buildings.txt': actions,
    }


def localization(language):
    zh = language == 'simp_chinese'
    requirement = ('特化类建筑。每个地区最多建造一座特化类建筑，须有强化电网或大容量电网。'
                   if zh else 'Specialized building. The state may construct one specialized building and requires Reinforced or High-Capacity Grid.')
    names = {b.key: b.name if zh else b.english for b in BUILDINGS}
    values = {GRID_LOCK: '缺少电网' if zh else 'Power grid required',
              'APDC_administrative_political_power': '行政中枢' if zh else 'Administrative Hubs'}
    for b in BUILDINGS:
        name = names[b.key]
        values[b.key] = name
        plural = 'Academies of Social Sciences' if b.key == 'APDC_academy_of_social_sciences' else name+('es' if name.endswith('Complex') else 's')
        values[b.key+'_plural'] = name if zh else plural
        if b.special:
            desc = requirement
            if b.coastal:
                desc += '仅可在沿海地区建造。' if zh else ' Coastal states only.'
        elif b.track == 'finance':
            desc = (f'每座每周增加 {OFFICE_TAX_K:.2f}K{RUBLE_ICON} 金融税收。' if zh
                    else f'Each building generates {OFFICE_TAX_K:.2f}K{RUBLE_ICON} in weekly financial tax.')
        elif b.track == 'political_power':
            desc = ('每级完好的行政中枢提供每日政治点数，产出受当地可用工厂数与行政中枢产出修正影响。'
                    if zh else 'Each undamaged level provides daily political power, scaled by local available factories and local Administrative Hub output.')
        else:
            label = TRACK_LABELS[b.track][0 if zh else 1]
            desc = (f'每座每周提供固定的{label}增长。' if zh
                    else f'Each building provides a fixed increase in weekly {label.lower()}.')
        values[b.key+'_desc'] = desc
        key = f'modifier_state_production_speed_{b.key}_factor'
        values[key] = f'当地§Y{name}§!建设速度' if zh else f'Local §Y{name}§! construction speed'
        if b.key in NEW_ICON_FRAMES:
            key = f'modifier_state_repair_speed_{b.key}_factor'
            values[key] = f'当地§Y{name}§!维修速度' if zh else f'Local §Y{name}§! repair speed'
    for track, b in OUTPUTS.items():
        output = f'当地{names[b.key]}产出' if zh else f'Local {names[b.key]} output'
        interval = 'daily' if track == 'political_power' else 'weekly'
        if track == 'political_power':
            change = '每日政治点数获取' if zh else 'Daily political power gain'
        elif track == 'finance':
            unit = f'§YK{RUBLE_ICON}§!'
            change = f'每周金融税收获取（{unit}）' if zh else f'Weekly financial tax ({unit})'
        else:
            label = TRACK_LABELS[track][0 if zh else 1]
            change = f'每周{label}增长' if zh else f'Weekly {label.lower()} growth'
        for key, value in ((f'APDC_building_{interval}_{track}', change),
                           (f'APDC_building_output_{track}_factor', output)):
            values[key] = values['modifier_'+key] = value
    if zh:
        # Explicitly declared modifiers use the token itself as their tooltip key.
        for key in forward_modifier_names():
            values[key] = f'$modifier_{key}$'
    return f'l_{language}:\n'+''.join(f' {k}:0 "{v}"\n' for k, v in values.items())


def image_bytes(image, *, compressed=False):
    output = io.BytesIO()
    kw = {'pixel_format': 'DXT5'} if compressed else {}
    image.save(output, format='DDS', **kw)
    return output.getvalue()


def art(stage, addition_only=False):
    from PIL import Image
    from pollution_clouds import pdx
    writer = pdx()
    base_strip = STRIP if addition_only else 'gfx/interface/buildings/APDC_wall_building_icon_strip.dds'
    with Image.open(ROOT/base_strip) as original:
        height = original.height
        assert original.width == BASE_FRAME*height or addition_only
        strip = Image.new('RGBA', (ICON_FRAMES*height, height))
        strip.paste(original.convert('RGBA'), (0, 0))
    files = {}
    gfx, assets = [], []
    for b in BUILDINGS:
        if addition_only and b.key not in NEW_ICON_FRAMES:
            continue
        index = BUILDING_FRAMES[b.key] - 1
        directory = stage/b.key
        native = json.loads((directory/'export.json').read_text(encoding='utf-8'))
        assert all(x <= limit for x, limit in zip(native['dimensions'], (6, 4, 6))), b.key
        mesh = b.key+'_mesh'
        file = f'{MODEL_DIR}/{b.key}.mesh'
        source = directory/'building.mesh'
        model = writer.read_meshfile(str(source))
        # Older staged exports have the same geometry and generic material paths.
        for material in model.find('object').iter('material'):
            material.attrib['n'] = [NORMAL_TEXTURE]
            material.attrib['spec'] = [SPECULAR_TEXTURE]
            if material.attrib['diff'] == ['glass.dds']:
                material.attrib['diff'] = [GLASS_TEXTURE]
        native_mesh = directory/'runtime.mesh'
        writer.write_meshfile(str(native_mesh), model)
        files[file] = native_mesh.read_bytes()
        native_mesh.unlink()
        diffuse = directory/'diffuse.png'
        with Image.open(diffuse) as texture:
            files[f'{MODEL_DIR}/{b.key}_diffuse.dds'] = image_bytes(texture.convert('RGBA'), compressed=True)
        approved = ICON_SOURCE / (b.key + '.png')
        with Image.open(approved if approved.is_file() else directory/'icon.png') as icon:
            strip.paste(icon.convert('RGBA').resize((height, height), Image.Resampling.LANCZOS), (index*height, 0))
        settings = [f'meshsettings = {{ name = "{b.key}Shape" index = {i} shader = "{shader}" '
                    f'texture_diffuse = "{GLASS_TEXTURE if texture == "glass.dds" else texture}" '
                    f'texture_normal = "{NORMAL_TEXTURE}" texture_specular = "{SPECULAR_TEXTURE}" }}'
                    for i, (shader, texture) in enumerate(native['material_slots'])]
        gfx.extend(block('pdxmesh', [f'name = "{mesh}"', f'file = "{file}"', *settings]).rstrip().splitlines())
        native_mesh_name = 'origo_mesh' if b.key == 'APDC_government_building' else mesh
        assets.append(block('entity', [f'name = "building_{b.key}"', f'pdxmesh = "{native_mesh_name}"',
                                      'scale = 1', 'default_state = "idle"', 'state = { name = "idle" }']))
    for filename, container, additions in (
        ('gfx/entities/APDC_shared_buildings.gfx', 'objectTypes', '\n'.join(gfx)+'\n'),
        ('gfx/entities/APDC_shared_buildings.asset', None, ''.join(assets)),
    ):
        template = (ROOT/filename).read_text(encoding='utf-8') if addition_only else ''
        nodes = parse(template)[0].children if template and container else parse(template)
        contents = [template[node.start:node.end] for node in nodes
                    if node.val('name', '').strip('"').removeprefix('building_').removesuffix('_mesh') not in NEW_ICON_FRAMES]
        contents.extend(additions.rstrip().splitlines() if not container else [additions.rstrip()])
        files[filename] = block(container, contents) if container else '\n'.join(contents)+'\n'
    if not addition_only:
        for name, rgba in {NORMAL_TEXTURE: (128, 128, 255, 255), SPECULAR_TEXTURE: (32, 32, 32, 90),
                           GLASS_TEXTURE: (139, 183, 179, 62)}.items():
            files[f'{MODEL_DIR}/{name}'] = image_bytes(Image.new('RGBA', (8, 8), rgba))
        for name in ('normal.dds', 'specular.dds', 'glass.dds'):
            files[f'{MODEL_DIR}/{name}'] = None
    icon_frames = {f'APDC_eco_private_{kind}': frame for kind, frame in PRIVATE_ICON_FRAMES.items()}
    icon_frames.update(GRID_ICON_FRAMES)
    for key, frame in icon_frames.items():
        with Image.open(ICON_SOURCE / (key + '.png')) as icon:
            assert icon.size == (height, height)
            strip.paste(icon.convert('RGBA'), ((frame-1)*height, 0))
    files[STRIP] = image_bytes(strip)
    files[GFX] = block('spriteTypes', [f'spriteType = {{ name = "GFX_buildings_strip" '
                                      f'textureFile = "{STRIP}" noOfFrames = {ICON_FRAMES} }}'])
    return files


def definitions_and_effects():
    files = {SHARED_BUILDINGS: building_definitions(), BUILDING_MODIFIERS: modifiers()}
    source = ROOT/NATIVE_BUILDINGS if (ROOT/NATIVE_BUILDINGS).is_file() else GAME/NATIVE_BUILDINGS
    native = stronghold_definition(source.read_text(encoding='utf-8-sig'))
    specialized = building_definitions(specialized=True)
    blocks = {n.key: specialized[n.start:n.end] for n in parse(specialized)[0].children}
    files[NATIVE_BUILDINGS] = specialization_order(native, blocks)
    tokens = set(KEYS)|set(GRIDS)|{GRID_LOCK}
    tokens.update(f'state_repair_speed_{key}_factor' for key in NEW_ICON_FRAMES)
    for b in BUILDINGS:
        tokens.update(state_modifiers(b))
    files['common/synchronized_dynamic_tokens/APDC_shared_buildings.txt'] = '\n'.join(sorted(tokens))+'\n'
    for lang in ('simp_chinese', 'english'):
        files[f'localisation/{lang}/APDC_shared_buildings_l_{lang}.yml'] = localization(lang)
    return files | grid_rules()


def write_files(files):
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    backup = ROOT.parent/'.codex_backups/APDC'/(stamp+'-shared-buildings')
    hashes = {}
    for rel, data in files.items():
        path = ROOT/rel
        if isinstance(data, str):
            data = data.encode('utf-8-sig' if path.suffix == '.yml' else 'utf-8')
        original = path.read_bytes() if path.exists() else None
        if original == data:
            continue
        hashes[rel] = {'before': hashlib.sha256(original).hexdigest() if original is not None else None,
                       'after': hashlib.sha256(data).hexdigest() if data is not None else None}
        if original is not None:
            target = backup/rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(original)
        if data is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name+'.tmp')
        temporary.write_bytes(data)
        temporary.replace(path)
    if hashes:
        backup.mkdir(parents=True, exist_ok=True)
        (backup/'hashes.json').write_text(json.dumps(hashes, indent=2)+'\n', encoding='utf-8')
        print(f'{len(hashes)} paths updated, backup: {backup}')


def prioritize_installed_specializations():
    native = (ROOT/NATIVE_BUILDINGS).read_text(encoding='utf-8-sig')
    shared = (ROOT/SHARED_BUILDINGS).read_text(encoding='utf-8-sig')
    definitions = parse(shared)[0].children
    from_shared = [n for n in definitions if n.key in SPECIAL_KEYS]
    blocks = {n.key: native[n.start:n.end] for n in parse(native)[0].children
              if n.key in KEYS and KEYS[n.key].special}
    blocks.update({n.key: shared[n.start:n.end] for n in from_shared})
    kept = [(shared.rfind('\n', 0, n.start)+1, shared.index('\n', n.end)+1, '') for n in from_shared]
    current_modifiers = (ROOT/BUILDING_MODIFIERS).read_text(encoding='utf-8-sig')
    modifier_keys = {n.key for n in parse(current_modifiers)}
    forward = forward_modifier_definitions()
    additions = [forward[n.start:n.end] for n in parse(forward) if n.key not in modifier_keys]
    modifiers_text = current_modifiers + ''.join(row+'\n' for row in additions)
    write_files({NATIVE_BUILDINGS: specialization_order(native, blocks),
                 SHARED_BUILDINGS: patches(shared, kept), BUILDING_MODIFIERS: modifiers_text})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--art-stage', type=Path)
    parser.add_argument('--prioritize-specialized', action='store_true')
    parser.add_argument('--apply-effects', action='store_true', help='Update shared-building effects and their refresh hooks only.')
    parser.add_argument('--install-government-buildings', action='store_true',
                        help='Update the two government building assets and the shared definitions without reimporting legacy art.')
    parser.add_argument('--relayout', action='store_true', help='Rebuild unconstrained map positions and roof flag anchors.')
    parser.add_argument('--orient-coastal', action='store_true', help='Apply the sea-facing rule to coastal map models.')
    parser.add_argument('--state', type=int, action='append', help='Limit --relayout to these states.')
    options = parser.parse_args()
    if options.apply_effects:
        files = grid_rules()
        for data in files.values():
            parse(data)
        write_files(files)
        return check()
    if options.prioritize_specialized:
        prioritize_installed_specializations()
        return check()
    if options.install_government_buildings:
        if not options.art_stage:
            parser.error('--art-stage is required')
        write_files(art(options.art_stage, addition_only=True) | definitions_and_effects())
        return
    if options.relayout:
        from government_roof_flags import PLACEMENTS, placement_rules
        from shared_building_placement import build_positions
        positions = build_positions(ROOT, KEYS, set(options.state) if options.state else None)
        write_files({'map/buildings.txt': positions, PLACEMENTS: placement_rules(positions)})
        return check()
    if options.orient_coastal:
        from coastal_building_facing import sea_facing_rows
        from shared_building_placement import state_geography
        path = 'map/buildings.txt'
        provinces, _ = state_geography(ROOT)
        positions, report = sea_facing_rows(ROOT, (ROOT/path).read_bytes(), provinces,
                                            set(options.state) if options.state else None)
        write_files({path: positions})
        print(json.dumps(report, ensure_ascii=False))
        return check()
    if not options.apply:
        return check()
    if not options.art_stage:
        parser.error('--art-stage is required with --apply')
    from shared_building_placement import build_positions
    files = art(options.art_stage) | definitions_and_effects()
    files.update(runtime_economy())
    from government_roof_flags import PLACEMENTS, placement_rules
    files['map/buildings.txt'] = build_positions(ROOT, KEYS)
    files[PLACEMENTS] = placement_rules(files['map/buildings.txt'])
    write_files(files)
    return check()


def check():
    from PIL import Image
    native = parse((ROOT/NATIVE_BUILDINGS).read_text(encoding='utf-8'))[0]
    shared = parse((ROOT/SHARED_BUILDINGS).read_text(encoding='utf-8'))[0]
    assert {n.key for n in shared.children} == {b.key for b in BUILDINGS if not b.special}|{GRID_LOCK}
    order = [n.key for n in native.children if n.get('level_cap') and n.get('level_cap').val('shares_slots') == 'yes']
    assert order[:len(PRIORITY_BUILDINGS)] == list(PRIORITY_BUILDINGS)
    for key, frame in GRID_ICON_FRAMES.items():
        assert native.get(key).val('icon_frame') == str(frame)
    chinese = ROOT/'localisation/simp_chinese/APDC_shared_buildings_l_simp_chinese.yml'
    labels = chinese.read_text(encoding='utf-8-sig').splitlines()
    for key in forward_modifier_names():
        assert f' {key}:0 "$modifier_{key}$"' in labels, key
    gate = shared.get(GRID_LOCK)
    assert gate.val('show_on_map') == '0' and gate.val('hide_if_missing_tech') == 'yes'
    assert gate.get('level_cap').val('shares_slots') != 'yes'
    assert gate.get('level_cap').val('group_by') == SPECIAL_GROUP
    for b in BUILDINGS:
        node = (native if b.special else shared).get(b.key)
        cap = node.get('level_cap')
        assert node.val('base_cost') == str(b.cost)
        assert node.val('show_on_map') == cap.val('state_max') == str(b.cap)
        assert cap.val('shares_slots') == 'yes'
        assert (cap.val('group_by') == SPECIAL_GROUP) == b.special
        assert (node.val('only_costal') == 'yes') == b.coastal
        modifiers = node.get('state_modifiers')
        assert {n.key: n.value for n in modifiers.children} == state_modifiers(b)
        assert (ROOT/MODEL_DIR/(b.key+'.mesh')).is_file()
    stronghold = native.get('stronghold_network')
    assert stronghold.get('level_cap').val('group_by') == SPECIAL_GROUP
    for filename, expected in grid_rules().items():
        assert (ROOT/filename).read_text(encoding='utf-8-sig') == expected, filename
    with Image.open(ROOT/STRIP) as image, Image.open(ROOT/'gfx/interface/buildings/APDC_wall_building_icon_strip.dds') as base:
        assert image.width == image.height*ICON_FRAMES
        assert image.crop((0, 0, base.width, base.height)).convert('RGBA').tobytes() == base.convert('RGBA').tobytes()
        assert all(image.crop((i*image.height, 0, (i+1)*image.height, image.height)).getbbox()
                   for i in range(BASE_FRAME, ICON_FRAMES))
    points, counts = set(), Counter()
    with (ROOT/'map/buildings.txt').open(encoding='utf-8', newline='') as file:
        for state, kind, x, _, z, _, _ in csv.reader(file, delimiter=';'):
            if kind not in KEYS:
                continue
            point = state, x, z
            assert point not in points, point
            points.add(point)
            counts[state, kind] += 1
    assert counts and all(n == KEYS[kind].cap for (_, kind), n in counts.items() if not KEYS[kind].coastal)
    print(f'{len(BUILDINGS)} native definitions, {len(SPECIAL_KEYS)} specializations, {len(OUTPUTS)} output types')


if __name__ == '__main__':
    main()
