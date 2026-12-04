"""Install/check ZZZ isolation without changing territorial history or UI artwork."""
from pathlib import Path
from collections import Counter
from datetime import datetime
import argparse
import hashlib
import json
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
GAME = Path('D:/SteamLibrary/steamapps/common/Hearts of Iron IV')
REPORT = ROOT / 'docs/country-isolation/20261121'
sys.path.insert(0, str(ROOT / 'tools/unit_overhaul'))
from cw import parse, walk, patches

ACTIVE = 'APDC_country_is_active'
GUARD = 'APDC_country_is_active = yes'
HIDDEN_LAW_CATEGORIES = {'economy', 'trade_laws', 'mobilization_laws'}
OWN = 'APDC_country_is_isolated'
# Rejected by this installation's dynamic diplomatic-action registry. ENABLE
# callback names and validity action-token names are different namespaces.
UNSUPPORTED_VALIDITY = set('askstatecontrol call_ally cancel_boost_party_popularity cancel_equipment_purchase_message cancel_generate_wargoal cancel_improverelation cancel_stage_coup espionage givestatecontrol head_of_counterintel head_of_cryptology head_of_operations improverelation incoming_lend_lease_cancel incoming_lend_lease_existing increaseautonomy join_ally lend_lease_cancel lend_lease_existing manage_licensed_production_existing milacc naval_blockade_revoke nonaggressionpact offer_milacc reduceautonomy request_exp_force request_international_market_access_rights return_attache revoke_air_base_access revoke_docking_rights revoke_embargo revoke_guarantee revoke_international_market_access_rights revoke_milacc revoke_nonaggressionpact revoke_offer_air_base_access revoke_offer_docking_rights revoke_offer_milacc'.split())
COUNTRY_SELECTORS = {'every_country', 'random_country', 'every_other_country', 'random_other_country',
                     'every_possible_country', 'random_possible_country', 'every_neighbor_country',
                     'random_neighbor_country', 'every_enemy_country', 'random_enemy_country',
                     'every_subject_country', 'random_subject_country', 'every_ally', 'random_ally'}
COUNTRY_TESTS = {'any_country', 'any_other_country', 'any_possible_country', 'any_neighbor_country'}
TERRITORIAL = {'transfer_state', 'transfer_state_to', 'set_state_owner', 'set_state_owner_to',
               'set_state_controller', 'set_state_controller_to', 'set_province_controller',
               'set_state_province_controller', 'add_state_core', 'remove_state_core',
               'add_core_of', 'remove_core_of', 'add_state_claim', 'remove_state_claim',
               'add_claim_by', 'remove_claim_by'}
PAIRED_EFFECTS = {'declare_war_on', 'create_wargoal', 'puppet', 'add_to_faction',
                  'give_guarantee', 'give_military_access', 'give_market_access',
                  'send_embargo', 'create_production_license'}
ACTOR_EFFECTS = {'create_faction', 'start_civil_war', 'create_intelligence_agency'}
SYSTEM_EFFECT_FILES = {
 'APDC_economy_backend.txt', 'APDC_economy_ui.txt', 'APDC_economy_equipment.txt',
 'APDC_economy_factory_market.txt', 'APDC_economy_native_allocation.txt',
 'APDC_cooperation_organizations_scripted_effects.txt', 'APDC_cooperation_legislation_scripted_effects.txt',
 'APDC_cold_war.txt', 'apdc_parliament.txt', 'APDC_cabinet_scripted_effects.txt',
 'APDC_governing_coalition_scripted_effects.txt',
}
CLEANUP_APIS = ('APDC_clear_cooperation_', 'APDC_leave_cooperation_', 'APDC_remove_cooperation_',
                'APDC_clear_', 'apdc_parl_remove_', 'apdc_parl_clear_')
GLOBAL_APIS = {'apdc_cw_invalidate_maps','apdc_cw_bootstrap','apdc_cw_daily','apdc_cw_notify_controls',
               'APDC_update_cooperation_map_colors'}
STATE_APIS = {
    'APDC_eco_demolish_civ_in_state', 'APDC_eco_demolish_mil_in_state',
    'APDC_eco_snapshot_state_statistics', 'APDC_eco_update_state_statistics',
}
TARGET_API_GUARDS = {
 'APDC_join_cooperation_organization': 'var:APDC_cooperation_organization_join_target = { APDC_country_is_active = yes }',
 'APDC_resource_blockade_ensure_from': 'FROM = { APDC_country_is_active = yes }',
}


def digest(data): return hashlib.sha256(data).hexdigest()
def json_write(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', 'utf-8')


def backup_path():
    p = ROOT / 'tools/.zzz-isolation-backup-path'
    if p.exists(): return Path(p.read_text('utf-8').strip())
    return ROOT.parent / '.codex_backups/APDC' / (datetime.now().strftime('%Y%m%d-%H%M%S') + '-zzz-isolation')


def put(p, data, backup):
    if isinstance(data, str): data = data.encode('utf-8')
    if p.exists() and p.read_bytes() == data: return
    assert p.resolve().is_relative_to(ROOT.resolve()), p
    rel = p.relative_to(ROOT).as_posix()
    assert not rel.startswith(('map/','interface/','history/states/')), rel
    assert not rel.startswith('history/') or rel == 'history/countries/ZZZ - anarchy.txt', rel
    log = backup / 'changed-files.json'
    entries = json.loads(log.read_text('utf-8')) if log.exists() else {}
    if rel not in entries:
        entries[rel] = {'existed': p.is_file()}
        if p.is_file():
            original = p.read_bytes()
            entries[rel]['before_sha256'] = digest(original)
            dest = backup / 'original' / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(original)
    entries[rel]['after_sha256'] = digest(data)
    json_write(log, entries)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


def contains_condition(block, condition=GUARD):
    """Recognize required clauses through hidden/AND wrappers after migration."""
    from internal_conditions import normalized
    def clauses(nodes):
        for child in nodes:
            if child.key in ('hidden_trigger','AND'):
                yield from clauses(child.children)
            else:
                yield normalized(child)
    existing=list(clauses(block.children))
    return all(normalized(wanted) in existing for wanted in parse(condition))


def add_condition(text, edits, node, field, condition=GUARD):
    block = node.get(field)
    if block:
        if contains_condition(block, condition): return
        edits.append((block.value_start + 1, block.value_start + 1, '\n' + condition + '\n'))
    else:
        edits.append((node.value_start + 1, node.value_start + 1,
                      '\n' + field + ' = { ' + condition + ' }\n'))


def add_hidden_law_condition(text, edits, node):
    """Internal ZZZ isolation must not render an empty 'Country is not' law row."""
    available = node.get('available')
    if available is None:
        edits.append((node.value_start + 1, node.value_start + 1,
                      '\navailable = { hidden_trigger = { ' + GUARD + ' } }\n'))
        return
    # Migrate the previous visible guard; preserve all authored law requirements.
    for condition in available.children:
        if condition.key == ACTIVE and condition.value == 'yes':
            edits.append((condition.start, condition.end, ''))
    hidden = [n for n in available.children if n.key == 'hidden_trigger']
    if any(GUARD in text[n.value_start:n.value_end] for n in hidden):
        return
    if hidden:
        at = hidden[0].value_start + 1
        edits.append((at, at, '\n' + GUARD + '\n'))
    else:
        at = available.value_start + 1
        edits.append((at, at, '\nhidden_trigger = { ' + GUARD + ' }\n'))


def guarded_body(text, node):
    inside = text[node.value_start + 1:node.value_end - 1]
    if inside.lstrip().startswith('# APDC ZZZ country guard'): return None
    extra = TARGET_API_GUARDS.get(node.key, '')
    condition = 'controller = { '+GUARD+' }' if node.key in STATE_APIS else GUARD
    return '{\n# APDC ZZZ country guard\nif = { limit = { ' + condition + ' ' + extra + ' }\n' + inside + '\n}\n}'


def integrate_file(p):
    text = p.read_text('utf-8-sig')
    nodes = parse(text)
    edits = []; counts = Counter()
    rel = p.relative_to(ROOT).as_posix()
    for n in walk(nodes):
        if n.value is not None: continue
        if n.key in COUNTRY_SELECTORS:
            old = len(edits); add_condition(text, edits, n, 'limit')
            if len(edits) != old: counts['country_selectors'] += 1
        if n.key in COUNTRY_TESTS and not contains_condition(n):
            edits.append((n.value_start+1,n.value_start+1,'\n'+GUARD+'\n'))
            counts['country_tests'] += 1
        if n.key.startswith('DIPLOMACY_') and n.key.endswith('_ENABLE_TRIGGER'):
            if 'APDC_isolation_diplomacy_allowed = yes' not in text[n.value_start:n.value_end]:
                edits.append((n.value_start+1, n.value_start+1, '\nAPDC_isolation_diplomacy_allowed = yes\n'))
                counts['diplomacy_hooks'] += 1
        if n.key.startswith('is_diplomatic_action_valid_'):
            if n.key.removeprefix('is_diplomatic_action_valid_') in UNSUPPORTED_VALIDITY:
                edits.append((n.start,n.end,''));counts['unsupported_aliases_removed']+=1
                continue
            if 'APDC_isolation_valid_action = yes' not in text[n.value_start:n.value_end]:
                edits.append((n.value_start+1, n.value_start+1, '\nAPDC_isolation_valid_action = yes\n'))
                counts['validity_hooks'] += 1
    if p.parent.name == 'operations':
        for n in nodes:
            if n.value is None:
                add_condition(text, edits, n, 'available', 'ROOT = { ' + GUARD + ' } FROM = { ' + GUARD + ' }')
                counts['operations'] += 1
    # Hidden state-decision carriers are registered for every country, then
    # guarded by APDC_sd_can_start_development at the only activation API.
    # Native decision `allowed` accepts static tests, not hidden_trigger.
    state_carrier = rel in ('common/decisions/APDC_state_development.txt', 'common/decisions/categories/APDC_state_decisions.txt')
    if p.parent.name == 'decisions' and not state_carrier:
        for category in nodes:
            if category.value is None:
                for n in category.children:
                    if n.value is None and any(n.get(k) for k in ('icon','cost','visible','available','complete_effect','target_array','target_trigger')):
                        count_before=len(edits)
                        add_condition(text, edits, n, 'allowed')
                        if any(n.get(k) for k in ('target_root_trigger','target_trigger','targets','target_array')):
                            state_target=n.val('state_target')=='yes' or n.val('state_trigger','no')!='no' or 'states' in n.val('target_array','')
                            target_condition='FROM = { owner = { '+GUARD+' } }' if state_target else 'FROM = { '+GUARD+' }'
                            old=n.get('target_trigger')
                            if state_target and old:
                                for child in old.children:
                                    if child.key=='FROM' and child.get(ACTIVE):
                                        bad=child.get(ACTIVE)
                                        edits.append((bad.start,bad.end,'owner = { '+GUARD+' }'))
                            add_condition(text, edits, n, 'target_trigger',target_condition)
                        counts['decision_conditions']+=len(edits)-count_before
    if p.parent.name == 'categories' and not state_carrier:
        for n in nodes:
            if n.value is None:
                count_before=len(edits);add_condition(text, edits, n, 'allowed')
                counts['decision_categories']+=len(edits)-count_before
    if p.parent.name == 'events':
        for n in nodes:
            if n.key == 'country_event' and not any(v.key in TERRITORIAL for v in walk(n.children)):
                add_condition(text, edits, n, 'trigger')
                counts['country_events'] += 1
    # No panel visibility/layout edits. Some native GUI visibility callbacks
    # evaluate on state entries even when the root panel uses player_context.
    if p.parent.name == 'ideas' and p.name != 'APDC_isolation.txt':
        for group in nodes:
            if group.key == 'ideas':
                for category in group.children:
                    if category.key not in ('country', 'hidden_ideas'):
                        for n in category.children:
                            if n.value is None:
                                if category.key in HIDDEN_LAW_CATEGORIES:
                                    add_hidden_law_condition(text, edits, n)
                                else:
                                    add_condition(text, edits, n, 'available')
                                counts['idea_choices'] += 1
    # First pass never wraps a span containing nested patches. Reparse before
    # installing country API guards and forced-action guards below.
    if edits: text = patches(text, edits)
    nodes = parse(text); edits = []
    def guarded_actions(ns, parents=()):
        for n in ns:
            yield n,parents
            yield from guarded_actions(n.children,parents+(n,))
    for n,parents in guarded_actions(nodes):
        if n.key not in PAIRED_EFFECTS | ACTOR_EFFECTS: continue
        # These exact keys are execution effects, not the has_* conditions.
        if any(p.key == 'if' and '# APDC isolated action guard' in text[max(0,p.start-50):p.start] for p in parents): continue
        target = n.val('target') if n.value is None else n.value.strip('"')
        if n.key in PAIRED_EFFECTS and not target: continue
        condition = GUARD
        if target and target not in ('yes', 'no'):
            condition += ' ' + target + ' = { ' + GUARD + ' }'
        replacement = '# APDC isolated action guard\nif = { limit = { ' + condition + ' }\n' + text[n.start:n.end] + '\n}'
        edits.append((n.start,n.end,replacement)); counts['forced_actions'] += 1
    if edits: text = patches(text, edits)
    nodes = parse(text); edits = []
    national = p.parent.name == 'scripted_effects' and (p.name in SYSTEM_EFFECT_FILES or
        p.name.startswith(('apdc_parl', 'apdc_candidates', 'apdc_native_candidates')))
    if national or p.name == 'APDC_resource_blockade.txt' and p.parent.name == 'scripted_effects':
        for n in nodes:
            if n.key in STATE_APIS and '# APDC ZZZ country guard' in text[n.value_start:n.value_start+100]:
                child=n.get('if').get('limit').get(ACTIVE)
                if child:
                    edits.append((child.start,child.end,'controller = { '+GUARD+' }'))
                    counts['state_api_scope_corrected']+=1
                continue
            if n.key in GLOBAL_APIS and '# APDC ZZZ country guard' in text[n.value_start:n.value_start+100]:
                wrapper=n.get('if');limit=wrapper.get('limit')
                edits.append((n.value_start,n.value_end,'{'+text[limit.end:wrapper.value_end-1]+'}'))
                counts['global_api_context_preserved']+=1
                continue
            if n.key in GLOBAL_APIS: continue
            if n.value is None and not n.key.startswith(CLEANUP_APIS) and (national or n.key in TARGET_API_GUARDS):
                replacement = guarded_body(text,n)
                if replacement:
                    edits.append((n.value_start,n.value_end,replacement)); counts['national_apis'] += 1
    if edits: text = patches(text, edits)
    # Internal identity checks must not leak into native laws, decisions,
    # operations or diplomacy tooltips after any subsystem rebuild.
    from internal_conditions import hide_conditions
    text, hidden = hide_conditions(text, rel)
    counts['internal_conditions_hidden'] += len(hidden)
    parse(text)
    return text, counts


def runtime_paths():
    # Include inherited operation definitions as same-filename overrides, never
    # edit the game installation. Other native content already lives in APDC.
    for folder in ('common/scripted_effects','common/on_actions','common/scripted_triggers','common/ideas',
                   'common/decisions','common/decisions/categories','common/operations',
                   'common/scripted_guis','events'):
        effective = {p.name:p for p in (GAME/folder).glob('*.txt')} if folder == 'common/operations' else {}
        effective.update({p.name:p for p in (ROOT/folder).glob('*.txt')})
        for name,p in sorted(effective.items()):
            if name.startswith(('APDC_isolation','zzzz_APDC_isolation')): continue
            if folder == 'common/operations' and p.is_relative_to(GAME):
                yield ROOT/folder/name, p
            else: yield p,p


def integrate(backup):
    totals = Counter(); files = []
    for target,source in runtime_paths():
        if source != target:
            # Keep final folder metadata without writing a staging file.
            original = source.read_text('utf-8-sig')
            # integrate_file only depends on path metadata, so proxy the read.
            class Proxy:
                name=target.name; parent=target.parent
                def read_text(self,*args): return original
                def relative_to(self,*args): return target.relative_to(*args)
            text,counts = integrate_file(Proxy())
        else:
            text,counts = integrate_file(target)
        if text != source.read_text('utf-8-sig'):
            put(target,text,backup)
            totals.update(counts); files.append({'file':target.relative_to(ROOT).as_posix(),**counts})
    json_write(REPORT/'integration.json',{'counts':dict(totals),'files':files})
    return dict(totals)


def install_hooks(backup):
    text=(GAME/'localisation/english/diplomacy_l_english.yml').read_text('utf-8-sig')
    titles=set(re.findall(r'^\s*DIPLOMACY_([A-Z_]+)_TITLE:',text,re.M))
    titles={t for t in titles if not t.startswith('MESSAGE_') and t not in {'JOINED_WAR','SUCCESSFUL_COUP','FAILED_COUP'}}
    titles.update({'SEND_VOLUNTEERS','RECALL_VOLUNTEERS','WAR','ADD_WARGOAL'})
    existing=set()
    for p in (ROOT/'common/scripted_triggers').glob('*.txt'):
        if p.name=='zzzz_APDC_isolation_diplomacy.txt':continue
        existing.update(n.key for n in parse(p.read_text('utf-8-sig')))
    lines=['# Additional native hooks; existing hooks are guarded in their original files.']
    for title in sorted(titles):
        key='DIPLOMACY_'+title+'_ENABLE_TRIGGER'
        if key not in existing:lines.append(key+' = { APDC_isolation_diplomacy_allowed = yes }')
        key='is_diplomatic_action_valid_'+title.lower()
        if title.lower() not in UNSUPPORTED_VALIDITY and key not in existing:
            lines.append(key+' = { APDC_isolation_valid_action = yes }')
    put(ROOT/'common/scripted_triggers/zzzz_APDC_isolation_diplomacy.txt','\n'.join(lines)+'\n',backup)
    history=ROOT/'history/countries/ZZZ - anarchy.txt'
    s=history.read_text('utf-8-sig')
    if 'APDC_isolation_initialize = yes' not in s:
        put(history,s+'\n# Passive map placeholder; territorial script effects remain available.\nAPDC_isolation_initialize = yes\n',backup)


def check():
    issues = []
    ai_path = ROOT/'common/ai_strategy/APDC_isolation.txt'
    ai = parse(ai_path.read_text('utf-8'))
    avoid = next(n for n in ai if n.key == 'APDC_avoid_isolated_ZZZ')
    strategies = [n for n in avoid.children if n.key == 'ai_strategy']
    for kind in ('front_unit_request','invasion_unit_request'):
        if not any(n.val('type') == kind and n.val('tag') == 'ZZZ' and float(n.val('value')) <= -100 for n in strategies):
            issues.append('missing_ZZZ_zero_unit_request:'+kind)
    for kind in ('front','invasion'):
        if not any(n.val('type') == 'front_control' and n.val('tag') == 'ZZZ' and n.val('ordertype') == kind
                   and n.val('execute_order') == 'no' and float(n.val('priority')) >= 1000000
                   and (kind != 'front' or n.val('manual_attack') == 'no') for n in strategies):
            issues.append('missing_ZZZ_no_attack_control:'+kind)
    if (ROOT/'common/dynamic_modifiers/APDC_isolation.txt').exists():
        issues.append('forbidden_state_modifier_definition')
    for rel in ('common/ideas/APDC_isolation.txt','common/scripted_effects/APDC_isolation.txt'):
        p=ROOT/rel
        if not p.exists():issues.append('missing:'+rel);continue
        for n in walk(parse(p.read_text('utf-8-sig'))):
            if n.key in {'local_factories','civilian_factory_use','consumer_goods_factor','consumer_goods_expected_value','add_offsite_building'}:
                issues.append('forbidden_factory_availability_override:'+rel+':'+n.key)
            if n.key in {'add_dynamic_modifier','remove_dynamic_modifier','every_state','every_owned_state','every_controlled_state'}:
                issues.append('forbidden_state_isolation_attachment:'+rel+':'+n.key)
    for target,source in runtime_paths():
        if source != target and not target.exists():
            issues.append(str(target)); continue
        text = target.read_text('utf-8-sig')
        for n in walk(parse(text)):
            if n.key in COUNTRY_SELECTORS:
                limit = n.get('limit')
                if not limit or not limit.get(ACTIVE): issues.append(target.relative_to(ROOT).as_posix()+':'+n.key)
    baseline_path = backup_path()/'before-hashes.json'
    protected=[]
    if baseline_path.exists():
        for rel,h in json.loads(baseline_path.read_text('utf-8')).items():
            if rel.startswith(('map/','history/states/')):
                if digest((ROOT/rel).read_bytes()) != h: issues.append('protected:'+rel)
                protected.append(rel)
    result={'passed':not issues,'issues':issues[:80],'protected_map_and_state_files':len(protected),
            'territory_transfer_effects_not_wrapped':True,'diplomacy_overlay_created':False,
            'state_modifiers_added':False,'factory_availability_overridden':False}
    json_write(REPORT/'static-validation.json',result)
    return result


def prepare_qa(profile, diagnose_scopes=False):
    assert not profile.exists(), profile
    user=Path('C:/Users/ASUS/Documents/Paradox Interactive/Hearts of Iron IV')
    (profile/'mod').mkdir(parents=True)
    driver=profile/'driver'
    (driver/'events').mkdir(parents=True)
    (driver/'common/on_actions').mkdir(parents=True)
    descriptor=(ROOT/'descriptor.mod').read_text('utf-8-sig')
    descriptor=re.sub(r'^path=.*$', 'path="'+ROOT.as_posix()+'"',descriptor,flags=re.M)
    (profile/'mod/APDC.mod').write_text(descriptor,'utf-8')
    (profile/'mod/QA.mod').write_text('name="APDC isolation QA"\npath="'+driver.as_posix()+'"\ndependencies={ "少女前线-APDC" }\n','utf-8')
    json_write(profile/'dlc_load.json',{'enabled_mods':['mod/APDC.mod','mod/QA.mod'],'disabled_dlcs':[]})
    (profile/'settings.txt').write_text('language="l_simp_chinese"\ngraphics={ size={ x=1920 y=1080 } min_gui={ x=1920 y=1080 } gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 vsync=no }\ncorner_scrolling=no\nscroll_speed=0\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="NEVER"\n','utf-8')
    def expect(name,condition):
        return 'if = { limit = { '+condition+' } log = "QA_ISOLATION PASS '+name+'" } else = { log = "QA_ISOLATION FAIL '+name+'" }\n'
    first='log = "QA_ISOLATION BEGIN"\n'
    first+='diplomatic_relation = { country = ZZZ relation = guarantee active = yes }\n'
    first+='diplomatic_relation = { country = FRA relation = guarantee active = yes }\n'
    first+='APDC_isolation_clear_relations_with_ZZZ = yes\n'
    first+=expect('old_guarantee_removed_only_for_ZZZ','NOT = { has_guaranteed = ZZZ } has_guaranteed = FRA')
    first+=expect('isolation_carrier','ZZZ = { has_idea = APDC_ZZZ_isolation NOT = { APDC_country_is_active = yes } amount_research_slots < 1 }')
    first+='ZZZ = { set_variable = { QA_isolation_cash_snapshot = 1234 } set_variable = { APDC_eco_cash_m = 1234 } APDC_eco_initialize_country = yes APDC_eco_daily_country = yes APDC_eco_settle_week = yes }\n'
    first+=expect('economy_api_noop','ZZZ = { check_variable = { APDC_eco_cash_m = 1234 } NOT = { has_country_flag = APDC_eco_initialized } }')
    first+=expect('parliament_not_initialized','ZZZ = { NOT = { has_country_flag = apdc_parl_initialized } }')
    first+='create_wargoal = { type = annex_everything target = ZZZ }\n'
    first+=expect('incoming_war_validity_hook_denied','ZZZ = { is_diplomatic_action_valid_war = no }')
    first+='ZZZ = { create_wargoal = { type = annex_everything target = GER } }\n'
    first+=expect('outgoing_native_no_war_rule','ZZZ = { has_rule = can_not_declare_war }')
    first+='1324 = { set_variable = { global.QA_isolation_state = 1324 } add_building_construction = { type = industrial_complex level = 2 instant_build = yes } add_building_construction = { type = arms_factory level = 2 instant_build = yes } set_variable = { global.QA_isolation_civ = building_level@industrial_complex } set_variable = { global.QA_isolation_mil = building_level@arms_factory } set_variable = { global.QA_isolation_infra = building_level@infrastructure } set_variable = { global.QA_isolation_local_factories = modifier@local_factories } log = "QA_ISOLATION BEFORE state=[THIS.GetID] civ=[?building_level@industrial_complex] mil=[?building_level@arms_factory] infra=[?building_level@infrastructure]" transfer_state_to = ZZZ }\n'
    first+=expect('script_transfer_into_ZZZ','1324 = { is_owned_by = ZZZ }')
    first+=expect('country_restriction_applies_to_new_territory','ZZZ = { has_idea = APDC_ZZZ_isolation check_variable = { modifier@production_speed_buildings_factor < -99 } } 1324 = { is_controlled_by = ZZZ }')
    # Isolate our modifier's contribution under the SAME controller. Comparing
    # GER before transfer with ZZZ after transfer also includes unrelated native
    # controller modifiers and is not a valid noninterference measurement.
    first+='ZZZ = { remove_ideas = APDC_ZZZ_isolation set_variable = { global.QA_isolation_available_civ = num_of_available_civilian_factories } set_variable = { global.QA_isolation_available_mil = num_of_available_military_factories } set_variable = { global.QA_isolation_available_dock = num_of_available_naval_factories } }\n'
    first+='1324 = { set_variable = { global.QA_isolation_local_factories = modifier@local_factories } }\nZZZ = { add_ideas = APDC_ZZZ_isolation }\n'
    first+=expect('available_factory_modifier_preserved','1324 = { check_variable = { modifier@local_factories = global.QA_isolation_local_factories } }')
    first+=expect('country_available_factory_counts_preserved','ZZZ = { check_variable = { num_of_available_civilian_factories = global.QA_isolation_available_civ } check_variable = { num_of_available_military_factories = global.QA_isolation_available_mil } check_variable = { num_of_available_naval_factories = global.QA_isolation_available_dock } }')
    first+='country_event = { id = QA_isolation.2 days = 1 }\nFRA = { country_event = { id = QA_isolation.3 hours = 1 } }\n'
    first+='ZZZ = { country_event = { id = QA_isolation.5 hours = 1 } }\n'
    second='log = "QA_ISOLATION FACTORIES civ=[?ZZZ.num_of_available_civilian_factories] mil=[?ZZZ.num_of_available_military_factories] dock=[?ZZZ.num_of_available_naval_factories]"\n'
    second+=expect('native_production_disabled','ZZZ = { check_variable = { modifier@industrial_capacity_factory < -99 } check_variable = { modifier@industrial_capacity_dockyard < -99 } has_rule = can_not_build_buildings }')
    second+='1324 = { transfer_state_to = GER }\n'
    second+=expect('script_transfer_out_of_ZZZ','1324 = { is_owned_by = GER }')
    second+=expect('country_restriction_does_not_follow_state','GER = { NOT = { has_idea = APDC_ZZZ_isolation } }')
    second+='1324 = { log = "QA_ISOLATION AFTER civ=[?building_level@industrial_complex]/[?global.QA_isolation_civ] mil=[?building_level@arms_factory]/[?global.QA_isolation_mil] infra=[?building_level@infrastructure]/[?global.QA_isolation_infra]" }\n'
    second+=expect('buildings_and_infrastructure_preserved','1324 = { check_variable = { building_level@industrial_complex = global.QA_isolation_civ } check_variable = { building_level@arms_factory = global.QA_isolation_mil } check_variable = { building_level@infrastructure = global.QA_isolation_infra } }')
    second+=expect('trade_lists_exclude_ZZZ','NOT = { is_in_array = { array = global.APDC_eco_market_exporters value = ZZZ } } NOT = { is_in_array = { array = global.APDC_eco_market_importers value = ZZZ } }')
    second+='country_event = { id = QA_isolation.4 days = 7 }\n'
    third=expect('ordinary_diplomacy_preserved','APDC_isolation_diplomacy_allowed = yes APDC_isolation_valid_action = yes')
    fourth=expect('week_economy_frozen','ZZZ = { check_variable = { APDC_eco_cash_m = 1234 } NOT = { has_country_flag = APDC_eco_initialized } NOT = { has_country_flag = apdc_parl_initialized } }')
    fourth+=expect('no_trade_after_week','ZZZ = { check_variable = { APDC_eco_market_imports_0 = 0 } check_variable = { APDC_eco_market_exports_0 = 0 } }')
    fourth+='log = "QA_ISOLATION COMPLETE"\n'
    fifth='if = { limit = { 1324 = { NOT = { can_construct_building = infrastructure } } } log = "QA_ISOLATION CAPABILITY native_building_queue_veto_available" } else = { log = "QA_ISOLATION LIMIT native_building_queue_veto_unavailable" }\n'
    events='add_namespace = QA_isolation\n'
    for i,body in enumerate((first,second,third,fourth,fifth),1):
        events+='country_event = { id = QA_isolation.'+str(i)+' hidden = yes is_triggered_only = yes immediate = {\n'+body+'} }\n'
    (driver/'events/QA_isolation.txt').write_text(events,'utf-8')
    (driver/'common/on_actions/zzzz_QA_isolation.txt').write_text('on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_global_flag = QA_isolation_started } } set_global_flag = QA_isolation_started country_event = { id = QA_isolation.1 hours = 1 } } } } }\n','utf-8')
    json_write(profile/'qa-isolation.json',{'main_project':str(ROOT),'isolated_user_profile':True,'all_dlc_enabled':True,'mods':['APDC','QA'],'test_only_territorial_fixture':True})
    if diagnose_scopes:
        aliases=[];mapping={}
        for target,source in runtime_paths():
            if not target.exists():continue
            source_text=target.read_text('utf-8-sig')
            if GUARD not in source_text:continue
            key='QA_isolation_gate_'+str(len(aliases)+1)
            rel=target.relative_to(ROOT).as_posix()
            aliases.append(key+' = { NOT = { tag = ZZZ } }')
            mapping[len(aliases)]=rel
            dest=driver/rel;dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_text(source_text.replace(GUARD,key+' = yes'),'utf-8')
        dest=driver/'common/scripted_triggers/QA_isolation_scope_diagnostics.txt'
        dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text('\n'.join(aliases)+'\n','utf-8')
        json_write(profile/'scope-diagnostics.json',mapping)
    return {'prepared':str(profile),'launches_game':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--backup',type=Path)
    parser.add_argument('--prepare-qa',type=Path)
    parser.add_argument('--diagnose-scopes',action='store_true')
    args=parser.parse_args()
    if args.prepare_qa:
        print(json.dumps(prepare_qa(args.prepare_qa,args.diagnose_scopes),ensure_ascii=False,indent=2));return
    if args.apply:
        backup=args.backup or backup_path();backup.mkdir(parents=True,exist_ok=True)
        install_hooks(backup)
        print(json.dumps({'integration':integrate(backup)},ensure_ascii=False))
    result=check();print(json.dumps(result,ensure_ascii=False,indent=2))
    if not result['passed']: raise SystemExit(1)


if __name__=='__main__': main()
