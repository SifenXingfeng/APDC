"""Build regional specializations, their state modifiers and the law drawer."""

import argparse
from pathlib import Path
import re

from state_upgrades import ROOT, block, category_trigger, defined_text
from state_category_modifiers import CATEGORY_IDS, GAME, effective_buildings
from state_icons import texture as state_icon_texture
from cw import parse
from shared_buildings import write_files


PREFIX = 'APDC_region_spec_'
EFFECTS_FILE = Path('common/scripted_effects/APDC_state_specialization.txt')
MODES = {'auto': 0, 'capital': 1, 'downtown': 2, 'industrial': 3,
         'suburb': 4, 'military': 5, 'contract': 6, 'uninhabited': 7}
MANUAL = ('downtown', 'industrial', 'suburb', 'military')
LOCKED = ('capital', 'contract', 'uninhabited')
RURAL = ('wasteland', 'enclave', 'tiny_island', 'pastoral', 'small_island', 'rural')
RURAL_SPLIT = ('large_island', 'town')
URBAN_SPLIT = ('city', 'large_city')
URBAN = ('metropolis', 'megalopolis')
ALLOWED = {'downtown': URBAN_SPLIT + URBAN,
           'industrial': RURAL_SPLIT + ('large_town',) + URBAN_SPLIT,
           'suburb': RURAL + RURAL_SPLIT}
FACTORIES = ('industrial_complex', 'arms_factory', 'dockyard')
FACTORY_STOCK = (*FACTORIES, 'APDC_eco_private_civ', 'APDC_eco_private_mil')
INDUSTRY = ('APDC_civilian_industrial_complex', 'APDC_military_industrial_complex', 'APDC_dockyard_industrial_complex')
SERVICES = tuple('APDC_' + name for name in ('basic_education_school', 'officer_school', 'social_sciences_school',
                                             'research_center', 'medical_center', 'office_park', 'administrative_hub'))
URBAN_SPECIAL = ('APDC_supercomputer_complex', 'APDC_medical_complex', 'APDC_basic_education_research_center',
                 'APDC_officer_education_base', 'APDC_academy_of_social_sciences', 'APDC_special_economic_zone',
                 'APDC_government_building')
RURAL_SPECIAL = ('stronghold_network', 'APDC_agricultural_research_center', 'APDC_mining_hub')
AGRICULTURE = ('APDC_agricultural_park',)
LABELS = {
    'auto': ('自动选择', 'Automatic'), 'capital': ('首都', 'Capital'),
    'downtown': ('市中心', 'City Centre'), 'industrial': ('工业区', 'Industrial District'),
    'suburb': ('郊区', 'Suburbs'), 'military': ('军管区', 'Military Administration'),
    'contract': ('私人承包区', 'Private Concession'), 'uninhabited': ('无人区', 'Uninhabited Zone'),
}

# Keys, signed percentages, Chinese labels and the beneficial direction.
MODIFIERS = {
    'capital': [('state_production_speed_buildings_factor', 50, '当地建设速度', 1),
                ('local_factory_energy_consumption', -25, '当地工厂能源消耗', -1),
                ('local_factory_energy_consumption_per_infrastructure', -25, '每级基础设施带来的工厂能耗修正', -1)],
    'downtown': [(f'state_production_speed_{key}_factor', 25, '当地'+label+'建设速度', 1)
                 for key, label in zip(SERVICES, ('基础教育学校', '军官学校', '社科学校', '科研中心', '医疗中心', '办公园区', '行政中枢'))],
    'industrial': [(f'state_production_speed_{key}_factor', 25, '当地'+label+'建设速度', 1)
                   for key, label in zip(FACTORIES, ('民用工厂', '军用工厂', '海军船坞'))],
    'suburb': [(f'state_production_speed_{key}_factor', 25, '当地'+label+'建设速度', 1)
               for key, label in zip(('bunker', 'coastal_bunker', AGRICULTURE[0], 'infrastructure'),
                                     ('陆上要塞', '海岸要塞', '农业园区', '基础设施'))],
    'military': [('resistance_target', -20, '抵抗目标', -1),
                 ('resistance_growth', -25, '抵抗增长速度', -1),
                 ('resistance_activity', -25, '抵抗活动几率', -1),
                 ('resistance_garrison_penetration_chance', -50, '驻军渗透几率', -1),
                 ('resistance_damage_to_garrison', -25, '驻军所受伤害', -1),
                 ('required_garrison_factor', 25, '驻军需求', -1),
                 ('local_factory_sabotage', -25, '破坏建设几率', -1),
                 ('state_production_speed_buildings_factor', -25, '当地建设速度', 1),
                 ('local_non_core_manpower', 15, '本地非核心人力', 1)],
    'contract': [('recruitable_population_factor', -100, '地区可征募人口', 1),
                 ('local_factories', -100, '当地可用工厂数', 1),
                 ('state_resources_factor', -100, '当地可用资源', 1),
                 ('local_supplies', -100, '当地补给能力', 1),
                 ('state_production_speed_buildings_factor', -100, '当地建设速度', 1)],
}
ENGLISH_MODIFIERS = {
    'state_production_speed_buildings_factor': 'Local construction speed',
    'local_factory_energy_consumption': 'Local factory energy consumption',
    'local_factory_energy_consumption_per_infrastructure': 'Factory energy consumption per infrastructure level',
    'resistance_target': 'Resistance target', 'resistance_growth': 'Resistance growth speed',
    'resistance_activity': 'Resistance activity chance',
    'resistance_garrison_penetration_chance': 'Garrison penetration chance',
    'resistance_damage_to_garrison': 'Damage to garrisons', 'required_garrison_factor': 'Required garrisons',
    'local_factory_sabotage': 'Construction sabotage chance', 'local_non_core_manpower': 'Local non-core manpower',
    'recruitable_population_factor': 'Local recruitable population', 'local_factories': 'Local available factories',
    'state_resources_factor': 'Local available resources', 'local_supplies': 'Local supply capacity',
}


def check(variable, value, comparison='='):
    return f'check_variable = {{ {variable} {comparison} {value} }}'


def assign(variable, value, temp=False):
    return f'set_{"temp_" if temp else ""}variable = {{ {variable} = {value} }}'


def option(mode, variable='APDC_spec_mode'):
    return check(variable, MODES[mode])


def branch(key, condition, body):
    return block(key, block('limit', condition) + body)


def either(conditions):
    return 'OR = { ' + ' '.join(conditions) + ' }'


def negated(condition):
    return 'NOT = { ' + condition + ' }'


def has_buildings(buildings):
    return either(check('building_level@'+key, 0, '>') for key in buildings)


def auto_choice():
    def compare(categories, first, second, preferred, other, yes, no):
        # A completed specialization takes precedence over the numerical comparison.
        comparison = ['set_temp_variable = { APDC_spec_balance = 0 }']
        for effect, buildings in (('add_to_temp_variable', first), ('subtract_from_temp_variable', second)):
            comparison.extend(f'{effect} = {{ APDC_spec_balance = building_level@{b} }}' for b in buildings)
        return branch('else_if', category_trigger(categories),
                      branch('if', has_buildings(preferred), assign('APDC_spec_wanted', MODES[yes], True)) +
                      branch('else_if', has_buildings(other), assign('APDC_spec_wanted', MODES[no], True)) +
                      block('else', '\n'.join(comparison)+'\n'+
                            branch('if', check('APDC_spec_balance', 0, '>'), assign('APDC_spec_wanted', MODES[yes], True))+
                            block('else', assign('APDC_spec_wanted', MODES[no], True))))

    return block('APDC_spec_resolve_auto',
                 branch('if', 'APDC_spec_auto_needs_military = yes', assign('APDC_spec_wanted', MODES['military'], True)) +
                 branch('else_if', category_trigger(URBAN), assign('APDC_spec_wanted', MODES['downtown'], True)) +
                 branch('else_if', category_trigger(('large_town',)), assign('APDC_spec_wanted', MODES['industrial'], True)) +
                 compare(RURAL_SPLIT, FACTORY_STOCK, AGRICULTURE, INDUSTRY, RURAL_SPECIAL, 'industrial', 'suburb') +
                 compare(URBAN_SPLIT, SERVICES, FACTORY_STOCK, URBAN_SPECIAL, INDUSTRY, 'downtown', 'industrial') +
                 block('else', assign('APDC_spec_wanted', MODES['suburb'], True)))


def runtime():
    core = 'is_core_of = OWNER'
    needs_military = 'APDC_spec_auto_needs_military = yes'
    military_result = option('military', 'APDC_spec_result')
    triggers = [block('APDC_spec_is_capital', 'is_capital = yes'),
                block('APDC_spec_owned', 'is_owned_by = ROOT'),
                block('APDC_spec_can_edit', '\n'.join([
                    'APDC_spec_owned = yes', 'NOT = { is_owned_by = ZZZ }', 'APDC_spec_is_capital = no',
                    negated(option('contract')), negated(option('capital')), negated(option('uninhabited')),
                ])), block('APDC_spec_can_pay', 'ROOT = { NOT = { has_political_power < 50 } }'),
                block('APDC_spec_auto_needs_military', negated(core)+' OR = { resistance > 50 compliance < 50 }'),
                block('APDC_spec_auto_military_changed', either((
                    f'AND = {{ {military_result} {negated(needs_military)} }}',
                    f'AND = {{ {negated(military_result)} {needs_military} }}',
                )))]
    for mode in MANUAL:
        valid = negated(core) if mode == 'military' else category_trigger(ALLOWED[mode])
        triggers.append(block('APDC_spec_eligible_'+mode, valid))
    triggers.append(block('APDC_spec_manual_valid', either(
        'AND = { '+option(mode)+' APDC_spec_eligible_'+mode+' = yes }' for mode in MANUAL)))
    effects = [auto_choice()]
    effects.append(block('APDC_spec_publish', branch('if', negated(check('APDC_spec_result','APDC_spec_wanted')),
        ''.join(branch('if', f'has_dynamic_modifier = {{ modifier = {PREFIX}{mode} }}',
                       f'remove_dynamic_modifier = {{ modifier = {PREFIX}{mode} }}') for mode in MODIFIERS) +
        ''.join(branch('if', option(mode, 'APDC_spec_wanted'), f'add_dynamic_modifier = {{ modifier = {PREFIX}{mode} }}')
                for mode in MODIFIERS) + 'force_update_dynamic_modifier = yes\n' +
        branch('if', either((option('contract', 'APDC_spec_result'), option('contract', 'APDC_spec_wanted'))),
               'APDC_shared_refresh_building_effects = yes') +
        assign('APDC_spec_result','APDC_spec_wanted'))))
    # Per-type counters distinguish additions from demolition or damage. Only
    # the two groups whose result depends on construction need these counters.
    buildings = sorted(set(effective_buildings(GAME)) - {'APDC_specialization_requires_grid'})
    watch = []
    for key in buildings:
        cached_level = 'APDC_spec_seen_'+key
        live_level = 'building_level@'+key
        changed = negated(check(live_level, cached_level))
        update = (branch('if', check(live_level, cached_level, '>'), assign('APDC_spec_dirty', 1, True)) +
                  assign(cached_level, live_level))
        watch.append((changed, branch('if', changed, update)))
    # With stable levels the engine only evaluates conditions, with one effect
    # branch per group. Comparing each type keeps simultaneous gains and losses visible.
    building_checks = []
    for start in range(0, len(watch), 8):
        group = watch[start:start+8]
        building_checks.append(branch('if', either(changed for changed, _ in group),
                                      ''.join(update for _, update in group)))
    effects.append(block('APDC_spec_watch_construction', ''.join(building_checks)))

    effects.append(block('APDC_spec_refresh_auto',
        assign('APDC_spec_category', 0, True)+'\n'+
        ''.join(branch('if' if index==1 else 'else_if', f'has_state_category = {category}',
                       assign('APDC_spec_category', index, True)) for category,index in CATEGORY_IDS.items())+
        assign('APDC_spec_core', 0, True)+'\n'+branch('if', core, assign('APDC_spec_core', 1, True))+
        branch('if', either((negated(check('APDC_spec_category', 'APDC_spec_last_category')),
                            negated(check('APDC_spec_core', 'APDC_spec_last_core')),
                            negated('has_variable = APDC_spec_result'),
                            f'AND = {{ {check("APDC_spec_core", 0)} APDC_spec_auto_military_changed = yes }}')),
               assign('APDC_spec_dirty', 1, True)+'\n'+
               assign('APDC_spec_last_category', 'APDC_spec_category')+'\n'+assign('APDC_spec_last_core', 'APDC_spec_core'))+
        branch('if', category_trigger(RURAL_SPLIT+URBAN_SPLIT)+' '+negated(needs_military), 'APDC_spec_watch_construction = yes')+
        'APDC_spec_publish_dirty_auto = yes'))
    effects.append(block('APDC_spec_publish_dirty_auto', branch('if', check('APDC_spec_dirty', 1),
                                                                'APDC_spec_resolve_auto = yes\nAPDC_spec_publish = yes')))

    def enforce(mode):
        return (assign('APDC_spec_mode', MODES[mode])+'\n'+assign('APDC_spec_wanted', MODES[mode], True)+
                '\nAPDC_spec_publish = yes')

    def enforce_once(mode):
        return branch('if', either((negated(option(mode)), negated(option(mode,'APDC_spec_result')))), enforce(mode))

    update_watch = 'APDC_spec_update_watch = yes'
    # Ownership priority takes precedence over capital status, then script locks.
    effects.append(block('APDC_spec_refresh',
        branch('if', 'is_owned_by = ZZZ', enforce_once('uninhabited')) +
        branch('else_if', 'APDC_spec_is_capital = yes', enforce_once('capital')) +
        branch('else_if', option('contract'), enforce_once('contract')) +
        block('else', assign('APDC_spec_dirty', 0, True)+'\n'+
              branch('if', either((negated('has_variable = APDC_spec_mode'),
                                  f'AND = {{ {negated(option("auto"))} APDC_spec_manual_valid = no }}')),
                     assign('APDC_spec_mode', 0)+'\n'+assign('APDC_spec_dirty', 1, True))+
              branch('if', option('auto'), 'APDC_spec_refresh_auto = yes')+
              block('else', assign('APDC_spec_wanted','APDC_spec_mode',True)+'\nAPDC_spec_publish = yes')) +
        update_watch))

    refresh = 'APDC_spec_refresh = yes'
    mixed_category = category_trigger(RURAL_SPLIT + URBAN_SPLIT)
    automatic_watch = either((negated(core), mixed_category))
    watched = either((
        option('capital'),
        option('military'),
        f'AND = {{ {option("auto")} {automatic_watch} }}',
    ))
    watch_index = 'global.APDC_spec_watched_states'
    pending_index = 'global.APDC_spec_pending_watch_updates'
    watch_flag = 'APDC_spec_watched'
    polling_flag = 'APDC_spec_polling_watched_states'
    sync_watch = 'APDC_spec_sync_watch = yes'

    effects.append(block('APDC_spec_reset_watch', [
        f'clear_array = {watch_index}',
        f'clear_array = {pending_index}',
        f'clr_global_flag = {polling_flag}',
    ]))
    effects.append(block('APDC_spec_initialize_watched_state',
        f'clr_state_flag = {watch_flag}\n{refresh}'))
    effects.append(block('APDC_spec_sync_watch',
        branch('if', watched, branch('if', negated(f'has_state_flag = {watch_flag}'),
            f'add_to_array = {{ array = {watch_index} value = THIS }}\nset_state_flag = {watch_flag}')) +
        branch('else_if', f'has_state_flag = {watch_flag}',
            f'remove_from_array = {{ array = {watch_index} value = THIS }}\nclr_state_flag = {watch_flag}')))
    # Apply index mutations after iteration so removing a state cannot skip its neighbor.
    effects.append(block('APDC_spec_update_watch',
        branch('if', f'has_global_flag = {polling_flag}',
               f'add_to_array = {{ array = {pending_index} value = THIS }}') +
        block('else', sync_watch)))
    effects.append(block('APDC_spec_poll_watched_states', [
        f'set_global_flag = {polling_flag}',
        f'for_each_scope_loop = {{ array = {watch_index} APDC_spec_poll_state = yes }}',
        f'clr_global_flag = {polling_flag}',
        f'for_each_scope_loop = {{ array = {pending_index} {sync_watch} }}',
        f'clear_array = {pending_index}',
    ]))

    auto_inputs_changed = either((
        f'AND = {{ {check("APDC_spec_last_core", 1)} {negated(core)} }}',
        f'AND = {{ {check("APDC_spec_last_core", 0)} {either((core, "APDC_spec_auto_military_changed = yes"))} }}',
    ))
    effects.append(block('APDC_spec_poll_state',
        branch('if', option('auto'),
               branch('if', auto_inputs_changed, refresh) +
               branch('else_if', mixed_category+' '+negated(military_result),
                      assign('APDC_spec_dirty', 0, True)+'\nAPDC_spec_watch_construction = yes\nAPDC_spec_publish_dirty_auto = yes')) +
        branch('else_if', option('capital'),
               branch('if', 'APDC_spec_is_capital = no', refresh)) +
        branch('else_if', option('military')+' '+core, refresh)))

    # The native capital scope finds new capitals; the watch also keeps the old
    # capital until it has been released, even if its former country disappeared.
    effects.append(block('APDC_spec_poll_capital', block('capital_scope',
        branch('if', negated(option('capital'))+' APDC_spec_is_capital = yes NOT = { is_owned_by = ZZZ }', refresh))))
    effects += [
        block('APDC_spec_set_private_contract', branch('if',
              'NOT = { is_owned_by = ZZZ } APDC_spec_is_capital = no',
              enforce('contract')+'\n'+update_watch)),
        block('APDC_spec_release_private_contract', branch('if', option('contract'),
              'clear_variable = APDC_spec_mode\nAPDC_spec_refresh = yes')),
        block('APDC_spec_toggle_drawer', branch('if','APDC_spec_owned = yes','APDC_spec_refresh = yes\n'+
              branch('if','has_variable = APDC_spec_open','clear_variable = APDC_spec_open')+
              block('else','clear_variable = APDC_sd_open\nclear_variable = APDC_upgrade_open\nset_variable = { APDC_spec_open = 1 }'))),
    ]
    for mode in ('auto', *MANUAL):
        guard = 'APDC_spec_can_edit = yes '+negated(option(mode))
        if mode != 'auto':
            guard += f' APDC_spec_eligible_{mode} = yes APDC_spec_can_pay = yes'
        triggers.append(block('APDC_spec_can_choose_'+mode, guard))
        effects.append(block('APDC_spec_choose_'+mode, branch('if', f'APDC_spec_can_choose_{mode} = yes',
            'clear_variable = APDC_spec_mode\nAPDC_spec_refresh = yes' if mode == 'auto' else
            'ROOT = { add_political_power = -50 }\n'+enforce(mode)+'\n'+update_watch)))
    # FROM.FROM is the transferred state. Daily reconciliation covers changes
    # without a dedicated callback, such as construction and capital moves.
    actions = block('on_actions', 'on_state_owner_changed = { effect = { FROM.FROM = { APDC_spec_refresh = yes } } }')
    return {
        EFFECTS_FILE: '\n'.join(effects),
        Path('common/scripted_triggers/APDC_state_specialization.txt'): '\n'.join(triggers),
        Path('common/dynamic_modifiers/APDC_state_specialization.txt'): '\n'.join(
            block(PREFIX+mode, ['enable = { always = yes }', *[f'{k} = {v / 100:.2f}' for k,v,_,_ in entries]])
            for mode,entries in MODIFIERS.items()),
        Path('common/on_actions/APDC_state_specialization.txt'): actions,
    }


def text_files():
    definitions = [defined_text('APDCSpecEntryTooltip', [
        (option(mode, 'APDC_spec_result'), 'APDC_SPEC_ENTRY_'+mode.upper())
        for mode in MODES if mode != 'auto'
    ]+[(None,'APDC_SPEC_TIP_AUTO')]),
        defined_text('APDCSpecAutoStatus', [
            (option('auto'), 'APDC_SPEC_AUTO_STATUS'), (None, 'APDC_SPEC_EMPTY')]),
        defined_text('APDCSpecCost', [('APDC_spec_can_pay = yes','APDC_SPEC_COST_ENOUGH'), (None,'APDC_SPEC_COST_SHORT')]),
    ]
    for mode in MANUAL:
        definitions.append(defined_text('APDCSpecRequirement_'+mode, [
            ('APDC_spec_eligible_'+mode+' = yes','APDC_SPEC_PASS'), (None,'APDC_SPEC_FAIL')]))
    for category in sorted({category for allowed in ALLOWED.values() for category in allowed}):
        definitions.append(defined_text('APDCSpecCategoryColour_'+category, [
            (f'has_state_category = {category}', 'APDC_SPEC_PASS'), (None, 'APDC_SPEC_FAIL')]))
    files = {Path('common/scripted_localisation/APDC_state_specialization.txt'): '\n'.join(definitions)}
    for language in ('simp_chinese','english'):
        zh = language=='simp_chinese'
        category_text = (GAME/'localisation'/language/f'state_l_{language}.yml').read_text(encoding='utf-8-sig')
        category_names = dict(re.findall(r'^\s+(\w+):\d*\s+"([^"\n]+)"', category_text, re.MULTILINE))
        phrases = {
            'TITLE': '地区特化' if zh else 'Regional Specialization',
            'OPEN': '§G点击§!变更§Y地区特化§!' if zh else '§GClick§! to change §YRegional Specialization§!',
            'ENTRY_TOOLTIP': '[APDCSpecEntryTooltip]', 'COST': '[APDCSpecCost]',
            'AUTO_STATUS': '§G自动选择§!\\n\\n' if zh else '§GAutomatic§!\\n\\n',
            'COST_ENOUGH': '£pol_power §Y50§!', 'COST_SHORT': '£pol_power §R50§!',
            'COST_AUTO': '£pol_power §Y0§!', 'EMPTY': '', 'PASS': '§G', 'FAIL': '§R',
        }
        english_buildings = dict(zip(SERVICES+FACTORIES+AGRICULTURE+('bunker','coastal_bunker','infrastructure'),
            ('Basic Education School','Officer School','Social Sciences School','Research Center','Medical Center','Office Park','Administrative Hub',
             'Civilian Factory','Military Factory','Naval Dockyard','Agricultural Park','Land Fort','Coastal Fort','Infrastructure')))
        for mode, names in LABELS.items():
            suffix = mode.upper()
            name = names[0 if zh else 1]
            phrases['NAME_'+suffix] = name
            title = f'§Y{name}§!\\n\\n'
            if mode == 'auto':
                description = ('系统将按照地区需求自动决定§Y地区特化§!' if zh else
                               'The state automatically selects a §YRegional Specialization§! according to its needs.')
                phrases['TIP_AUTO'] = title+description
                continue
            rows = []
            for key, value, label, good in MODIFIERS.get(mode, []):
                if not zh:
                    label = ENGLISH_MODIFIERS[key] if key in ENGLISH_MODIFIERS else (
                        'Local '+english_buildings[key.removeprefix('state_production_speed_').removesuffix('_factor')]+' construction speed')
                colon = '：' if zh else ': '
                rows.append(f'{label}{colon}§{"G" if value*good>0 else "R"}{value:+d}%§!')
            body = '\\n'.join(rows)
            phrases['ENTRY_'+suffix] = title+'[APDCSpecAutoStatus]'+body if mode in MANUAL else title+body
            if mode in ALLOWED:
                header = '需要以下任一州类别：' if zh else 'Requires any of the following state categories:'
                requires = '\\n'.join([f'[APDCSpecRequirement_{mode}]{header}§!', *[
                    f'[APDCSpecCategoryColour_{category}]-{category_names[category]}§!' for category in ALLOWED[mode]
                ]])
            elif mode == 'military':
                requirement = '需要该地区为拥有国的非核心地区' if zh else 'Requires the state to be a non-core of its owner'
                requires = f'[APDCSpecRequirement_{mode}]{requirement}§!'
            else:
                requires = '§R不可手动更改§!' if zh else '§RCannot be changed manually§!'
            phrases['TIP_'+suffix] = title+requires+('\\n\\n'+body if body else '')
        files[Path(f'localisation/{language}/APDC_state_specialization_l_{language}.yml')] = (
            f'l_{language}:\n'+''.join(f' APDC_SPEC_{key}:0 "{value}"\n' for key,value in phrases.items()))
    return files


def ui():
    entry_controls, entry_triggers, entry_effects, sprites = [], [], [], []
    for mode in MODES:
        sprite = f'GFX_APDC_spec_{mode}'
        texture = f'texturefile = "{state_icon_texture("specialization", mode)}"'
        sprites += [block('spriteType', f'name = "{sprite}" {texture}'),
                    block('spriteType', f'name = "{sprite}_button" {texture} effectFile = "gfx/FX/buttonstate.lua"')]
        base = option(mode,'APDC_spec_result') if mode != 'auto' else negated('has_variable = APDC_spec_result')
        static = f'APDC_spec_static_{mode}'
        clickable = f'APDC_spec_entry_{mode}'
        entry_controls += [
            f'iconType = {{ name = "{static}" position = {{ x = 0 y = 0 }} spriteType = "{sprite}" pdx_tooltip = "APDC_SPEC_ENTRY_TOOLTIP" }}',
            f'buttonType = {{ name = "{clickable}" position = {{ x = 0 y = 0 }} spriteType = "{sprite}_button" clicksound = click_default pdx_tooltip = "APDC_SPEC_ENTRY_TOOLTIP" pdx_tooltip_delayed = "APDC_SPEC_OPEN" }}',
        ]
        entry_triggers += [block(static+'_visible', base+' APDC_spec_owned = no'),
                           block(clickable+'_visible', base+' APDC_spec_owned = yes')]
        entry_effects.append(block(clickable+'_click', 'hidden_effect = { APDC_spec_toggle_drawer = yes }'))
    overlay = 'GFX_APDC_spec_auto_overlay'
    sprites.append(block('spriteType', f'name = "{overlay}" texturefile = "{state_icon_texture("specialization", "auto_overlay")}"'))
    entry_controls.append('iconType = { name = "APDC_spec_auto_overlay" position = { x = 0 y = 0 } '
                          f'spriteType = "{overlay}" alwaystransparent = yes }}')
    entry_triggers.append(block('APDC_spec_auto_overlay_visible', option('auto') + ' has_variable = APDC_spec_result'))
    entry = block('containerWindowType', ['name = "APDC_spec_window" position = { x = 535 y = 123 } size = { width = 64 height = 64 } clipping = no', *entry_controls])

    panel = [
        'name = "APDC_spec_drawer" position = { x = 110 y = 25 } show_position = { x = 612 y = 25 } size = { width = 500 height = 504 } clipping = no',
        'show_animation_type = decelerated hide_animation_type = accelerated animation_time = 300',
        'background = { name = "Background" spriteType = "GFX_tiled_plain_bg" }',
        'instantTextboxType = { name = "APDC_spec_title" position = { x = 15 y = 8 } font = "hoi_20b" text = "APDC_SPEC_TITLE" maxWidth = 450 maxHeight = 30 fixedsize = yes format = center vertical_alignment = center alwaystransparent = yes }',
        'buttonType = { name = "APDC_spec_close" position = { x = 450 y = 5 } size = { x = 40 y = 40 } spriteType = "GFX_closebutton" clicksound = click_default pdx_tooltip = "CLOSE" }',
    ]
    panel_triggers, panel_effects = [], [block('APDC_spec_close_click', 'clear_variable = APDC_spec_open')]
    for index, mode in enumerate(('auto', *MANUAL, *LOCKED)):
        row = 'APDC_spec_row_'+mode
        tooltip = 'APDC_SPEC_TIP_'+mode.upper()
        y = 54+74*min(index,5)
        x = 11
        current = option(mode)
        if mode in LOCKED:
            panel_triggers.append(block(row+'_card_visible', current))
            for suffix in ('icon', 'name'):
                panel_triggers.append(block(row+'_'+suffix+'_visible', current))
        else:
            # The existing parliament law card supplies native disabled, normal and selected art.
            panel.append(f'buttonType = {{ name = "{row}_button" position = {{ x = {x} y = {y} }} size = {{ x = 462 y = 74 }} spriteType = "GFX_apdc_parl_law_option_card" clicksound = click_default pdx_tooltip = "{tooltip}" }}')
            panel_triggers.append(block(row+'_button_click_enabled', f'APDC_spec_can_choose_{mode} = yes'))
            panel_triggers.append(block(row+'_card_visible', current))
            panel_effects.append(block(row+'_button_click', f'hidden_effect = {{ APDC_spec_choose_{mode} = yes }}'))
        transparent = 'alwaystransparent = yes' if mode not in LOCKED else f'pdx_tooltip = "{tooltip}"'
        panel += [
            f'iconType = {{ name = "{row}_card" position = {{ x = {x} y = {y} }} spriteType = "GFX_apdc_parl_law_option_card" frame = 2 {transparent} }}',
            f'iconType = {{ name = "{row}_icon" position = {{ x = {x+8} y = {y+5} }} spriteType = "GFX_APDC_spec_{mode}" {transparent} }}',
            f'instantTextboxType = {{ name = "{row}_name" position = {{ x = {x+81} y = {y+25} }} font = "hoi_18mbs" text = "APDC_SPEC_NAME_{mode.upper()}" maxWidth = 223 maxHeight = 24 truncate = no alwaystransparent = yes }}',
        ]
        if mode not in LOCKED:
            cost = 'APDC_SPEC_COST_AUTO' if mode=='auto' else 'APDC_SPEC_COST'
            panel.append(f'instantTextboxType = {{ name = "{row}_cost" position = {{ x = {x+200} y = {y+26} }} font = "hoi_16mbs" text = "{cost}" maxWidth = 142 maxHeight = 20 format = center alwaystransparent = yes }}')
    gui = block('guiTypes', entry+block('containerWindowType',panel))
    entry_sgui = block('APDC_spec_window',
        'context_type = selected_state_context parent_window_token = selected_state_view window_name = "APDC_spec_window"\n'
        'ai_enabled = { always = no }\n'+block('effects',entry_effects)+block('triggers',entry_triggers))
    drawer_sgui = block('APDC_spec_drawer',
        'context_type = selected_state_context parent_window_name = "APDC_state_decisions_drawer_hook" window_name = "APDC_spec_drawer"\n'
        'visible = { APDC_spec_owned = yes has_variable = APDC_spec_open }\n'
        'ai_enabled = { always = no }\n'+block('effects',panel_effects)+block('triggers',panel_triggers))
    return {
        Path('interface/APDC_state_specialization.gui'): gui,
        Path('interface/APDC_state_specialization.gfx'): block('spriteTypes',sprites),
        Path('common/scripted_guis/APDC_state_specialization.txt'): block('scripted_gui',entry_sgui+drawer_sgui),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    files = runtime() | text_files() | ui()
    for path, content in files.items():
        if path.suffix != '.yml':
            parse(content)
    if args.apply:
        write_files({path.as_posix(): content for path,content in files.items()})
    for path,content in files.items():
        assert (ROOT/path).read_text(encoding='utf-8-sig')==content,path
    print(f'{len(MODES)-1} specializations, {len(MANUAL)} manual choices, {sum(map(len, MODIFIERS.values()))} state effects.')


if __name__ == '__main__':
    main()
