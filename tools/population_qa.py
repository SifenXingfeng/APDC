"""Prepare/read a private zero-state-population probe; never launches a game."""
from pathlib import Path
import argparse
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/population/20261121-zero'
USER = Path('C:/Users/ASUS/Documents/Paradox Interactive/Hearts of Iron IV')

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()

def dump(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def prepare(profile):
    assert not profile.exists(), profile
    driver = profile / 'driver'
    for d in ('mod', 'driver/history/states', 'driver/common/on_actions', 'driver/events'):
        (profile / d).mkdir(parents=True, exist_ok=True)
    desc = re.sub(r'^path=.*$', 'path="' + ROOT.as_posix() + '"', (ROOT/'descriptor.mod').read_text('utf-8-sig'), flags=re.M)
    (profile/'mod/APDC.mod').write_text(desc, encoding='utf-8')
    desc = f'name="APDC zero population QA"\npath="{driver.as_posix()}"\ndependencies={{ "少女前线-APDC" }}\n'
    (profile/'mod/QA.mod').write_text(desc, encoding='utf-8')
    (driver/'descriptor.mod').write_text(desc, encoding='utf-8')
    dump(profile/'dlc_load.json', {'enabled_mods':['mod/APDC.mod','mod/QA.mod'],'disabled_dlcs':[]})
    (profile/'settings.txt').write_text('language="l_simp_chinese"\ngraphics={ size={ x=1280 y=720 } min_gui={ x=1280 y=720 } gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 vsync=no }\ncorner_scrolling=no\nscroll_speed=0\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="MONTHLY"\n',encoding='utf-8')
    state = next((ROOT/'history/states').glob('1082-*.txt'))
    src = state.read_text('utf-8-sig')
    assert re.search(r'^\s*manpower\s*=\s*1\b', src, re.M)
    overlay = re.sub(r'(?m)^(\s*manpower\s*=\s*)1\b', r'\g<1>0', src, count=1)
    (driver/'history/states'/state.name).write_text(overlay,encoding='utf-8')
    def check(label, sid, value):
        return f'if = {{ limit = {{ {sid} = {{ check_variable = {{ state_population = {value} }} }} }} log = "QA_ZERO PASS {label}" }} else = {{ log = "QA_ZERO FAIL {label}" }}\n'
    body = 'log = "QA_ZERO BEGIN"\n'
    body += check('history_zero_retained',1082,0) + check('one_person_control',1083,1)
    body += '1084 = { log = "QA_ZERO before_subtract pop=[?state_population]" owner = { set_variable = { global.QA_zero_mp_before = manpower_k } } add_manpower = -1 log = "QA_ZERO after_subtract pop=[?state_population]" owner = { log = "QA_ZERO manpower_k before=[?global.QA_zero_mp_before] after=[?manpower_k]" } }\n'
    body += check('runtime_subtract_to_zero',1084,0)
    body += '1086 = { add_manpower = -1 add_manpower = 10 }\n' + check('zero_can_be_repopulated',1086,10)
    body += '1086 = { add_manpower = -10 }\n' + check('repopulated_can_return_to_zero',1086,0)
    body += 'country_event = { id = QA_zero.2 days = 33 }\n'
    events = 'add_namespace = QA_zero\ncountry_event = { id = QA_zero.1 hidden = yes is_triggered_only = yes immediate = {\n'+body+'} }\n'
    events += 'country_event = { id = QA_zero.2 hidden = yes is_triggered_only = yes immediate = {\n'
    for sid in (1082,1084,1086): events += check('zero_survives_month_'+str(sid),sid,0)
    events += 'log = "QA_ZERO COMPLETE"\n} }\n'
    (driver/'events/QA_zero.txt').write_text(events,encoding='utf-8')
    (driver/'common/on_actions/zzzz_QA_zero.txt').write_text('on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_global_flag = QA_zero_started } } set_global_flag = QA_zero_started country_event = { id = QA_zero.1 hours = 1 } } } } }\n',encoding='utf-8')
    protected=[USER/n for n in ('settings.txt','dlc_load.json','pdx_settings.txt','continue_game.json','gameplaysettings.txt','save games/autosave.hoi4') if (USER/n).is_file()]
    dump(OUT/'preparation.json',{'profile':str(profile),'only_private_overlay_history_modified':True,'main_state':str(state),'main_state_sha256':digest(state),'user_files_before':{str(p):digest(p) for p in protected}})
    print(profile)

def verify(profile):
    text=(profile/'logs/game.log').read_text('utf-8-sig',errors='replace')
    errors=(profile/'logs/error.log').read_text('utf-8-sig',errors='replace')
    prep=json.loads((OUT/'preparation.json').read_text('utf-8'))
    passes=re.findall(r'QA_ZERO PASS (\S+)',text);fails=re.findall(r'QA_ZERO FAIL (\S+)',text)
    protected=all(Path(p).is_file() and digest(Path(p))==h for p,h in prep['user_files_before'].items())
    result={'passed':not fails and len(passes)==8 and 'QA_ZERO COMPLETE' in text,'passed_cases':passes,'failed_cases':fails,'complete':'QA_ZERO COMPLETE' in text,'main_state_unchanged':digest(Path(prep['main_state']))==prep['main_state_sha256'],'user_files_unchanged':protected,'probe_errors':[s for s in errors.splitlines() if 'QA_zero' in s or '1082-Fimbul' in s],'samples':[s for s in text.splitlines() if 'QA_ZERO ' in s]}
    dump(OUT/'validation.json',result)
    print(json.dumps(result,ensure_ascii=False,indent=2))

def prepare_weekly(profile):
    assert not profile.exists(),profile
    driver=profile/'driver';report=ROOT/'docs/population/20261121-weekly'
    for folder in ['mod','driver/common/on_actions','driver/common/scripted_effects','driver/common/dynamic_modifiers','driver/common/scripted_localisation','driver/events']:
        (profile/folder).mkdir(parents=True,exist_ok=True)
    desc=re.sub(r'^path=.*$','path="'+ROOT.as_posix()+'"',(ROOT/'descriptor.mod').read_text('utf-8-sig'),flags=re.M)
    (profile/'mod/APDC.mod').write_text(desc,'utf-8')
    desc=f'name="APDC weekly population QA"\npath="{driver.as_posix()}"\ndependencies={{ "少女前线-APDC" }}\n'
    (profile/'mod/QA.mod').write_text(desc,'utf-8');(driver/'descriptor.mod').write_text(desc,'utf-8')
    dump(profile/'dlc_load.json',{'enabled_mods':['mod/APDC.mod','mod/QA.mod'],'disabled_dlcs':[]})
    (profile/'settings.txt').write_text('language="l_simp_chinese"\ngraphics={ size={ x=1280 y=720 } min_gui={ x=1280 y=720 } gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 vsync=no }\ncorner_scrolling=no\nscroll_speed=0\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="MONTHLY"\n','utf-8')
    def expect(label,condition):
        return f'if = {{ limit = {{ {condition} }} log = "QA_POP PASS {label}" }} else = {{ log = "QA_POP FAIL {label}" }}\n'
    def pool():return 'owner = { check_variable = { manpower_k = global.QA_pop_owner_mp_k } } controller = { check_variable = { manpower_k = global.QA_pop_controller_mp_k } }'
    helpers='''QA_population_set = {
        set_variable = { APDC_population_delta = QA_population_target }
        subtract_from_variable = { APDC_population_delta = { value = state_population_k multiply = 1000 } }
        APDC_population_apply_delta = yes
        clear_variable = APDC_population_fraction
    }
    QA_population_snapshot_mp = {
        owner = { set_variable = { global.QA_pop_owner_mp_k = manpower_k } }
        controller = { set_variable = { global.QA_pop_controller_mp_k = manpower_k } }
    }
    '''
    (driver/'common/scripted_effects/QA_population.txt').write_text(helpers,'utf-8')
    (driver/'common/dynamic_modifiers/QA_population.txt').write_text('QA_population_offset = { enable = { always = yes } APDC_weekly_population_change = 0.05 }\n','utf-8')
    (driver/'common/scripted_localisation/QA_population.txt').write_text('defined_text = { name = QAPopulationStatus text = { localization_key = APDC_POLLUTION_STATUS_TOOLTIP } }\n','utf-8')
    body='log = "QA_POP BEGIN"\n'
    dist=json.loads((ROOT/'tools/assets/pollution/initial_states.json').read_text('utf-8'))
    for sid,data in dist.items():
        if data['black']:body+=expect('opening_black_zero_'+sid,f'{sid} = {{ check_variable = {{ state_population_k = 0 }} }}')
    body+='1084 = { set_variable = { APDC_pollution_requested_level = 50 } APDC_pollution_set_level = yes clear_array = APDC_pollution_neighbors set_variable = { QA_population_target = 1000 } QA_population_set = yes set_state_flag = QA_population_target }\n'
    body+='every_state = { set_variable = { QA_population_snapshot_k = state_population_k } }\n'
    body+='1084 = { QA_population_snapshot_mp = yes APDC_population_weekly_state = yes '
    body+=expect('red_rate_is_state_modifier','check_variable = { modifier@APDC_weekly_population_change = -0.1 }')
    body+=expect('one_week_ten_percent','check_variable = { state_population_k = 0.9 }')
    body+=expect('population_loss_no_manpower_gift',pool())
    body+='log = "QA_POP RED_TOOLTIP |[QAPopulationStatus]|" }\n'
    body+='set_variable = { global.QA_population_other_changes = 0 } every_state = { limit = { NOT = { has_state_flag = QA_population_target } NOT = { check_variable = { state_population_k = QA_population_snapshot_k } } } add_to_variable = { global.QA_population_other_changes = 1 } }\n'
    body+=expect('compensation_does_not_change_other_populations','check_variable = { global.QA_population_other_changes = 0 }')
    body+='1084 = { set_variable = { QA_population_target = 1000 } QA_population_set = yes }\n'
    body+='1085 = { set_variable = { APDC_pollution_requested_level = 50 } APDC_pollution_set_level = yes clear_array = APDC_pollution_neighbors set_variable = { QA_population_target = 1 } QA_population_set = yes QA_population_snapshot_mp = yes for_loop_effect = { start = 0 end = 10 APDC_population_weekly_state = yes } '
    body+=expect('fraction_accumulates_last_person_to_zero','check_variable = { state_population_k = 0 }')+expect('fractional_deaths_no_manpower_gift',pool())+'}\n'
    body+='1086 = { set_variable = { APDC_pollution_requested_level = 50 } APDC_pollution_set_level = yes clear_array = APDC_pollution_neighbors set_variable = { QA_population_target = 100 } QA_population_set = yes QA_population_snapshot_mp = yes APDC_pollution_make_black = yes '
    body+=expect('script_black_clears_immediately','check_variable = { state_population_k = 0 } has_state_flag = APDC_pollution_black')+expect('black_clear_no_manpower_gift',pool())
    body+='log = "QA_POP BLACK_TOOLTIP |[QAPopulationStatus]|" }\n'
    body+='1087 = { set_variable = { APDC_pollution_requested_level = 50 } APDC_pollution_set_level = yes clear_array = APDC_pollution_neighbors set_variable = { QA_population_target = 1000 } QA_population_set = yes add_dynamic_modifier = { modifier = QA_population_offset } APDC_population_weekly_state = yes '
    body+=expect('state_modifiers_stack','check_variable = { modifier@APDC_weekly_population_change = -0.05 } check_variable = { state_population_k = 0.95 }')
    body+='set_variable = { APDC_pollution_requested_level = 10 } APDC_pollution_set_level = yes QA_population_snapshot_mp = yes APDC_population_weekly_state = yes '
    body+=expect('positive_weekly_change','check_variable = { modifier@APDC_weekly_population_change = 0.05 } check_variable = { state_population_k = 0.997 }')+expect('positive_change_no_manpower_gift',pool())
    body+='remove_dynamic_modifier = { modifier = QA_population_offset } clear_variable = APDC_population_fraction force_update_dynamic_modifier = yes '
    body+=expect('leaving_red_removes_death_rate','check_variable = { modifier@APDC_weekly_population_change = 0 } NOT = { has_dynamic_modifier = { modifier = APDC_pollution_red } }')+'}\n'
    body+='1089 = { set_variable = { APDC_pollution_requested_level = 50 } APDC_pollution_set_level = yes clear_array = APDC_pollution_neighbors set_variable = { QA_population_target = 35000000 } QA_population_set = yes set_state_controller_to = GER QA_population_snapshot_mp = yes APDC_population_weekly_state = yes '
    body+=expect('large_population_correct','check_variable = { state_population_k = 31500 }')+expect('owner_controller_manpower_both_preserved',pool())
    body+='log = "QA_POP LARGE pop_k=[?state_population_k] fraction=[?APDC_population_fraction]" set_state_controller_to = ZZZ }\n'
    body+='country_event = { id = QA_population.3 days = 33 } log = "QA_POP INITIAL_COMPLETE"\n'
    events='add_namespace = QA_population\ncountry_event = { id = QA_population.1 hidden = yes is_triggered_only = yes immediate = {\n'+body+'} }\n'
    events+='country_event = { id = QA_population.2 hidden = yes is_triggered_only = yes immediate = {\n'
    for count,value in ((1,.9),(2,.81),(3,.729),(4,.657)):
        events+=f'if = {{ limit = {{ check_variable = {{ global.QA_population_weeks = {count} }} }} '+expect('natural_week_'+str(count),f'1084 = {{ check_variable = {{ state_population_k = {value} }} }}')+'}\n'
    events+=expect('black_stays_zero_weekly','1086 = { check_variable = { state_population_k = 0 } }')
    events+='1084 = { log = "QA_POP WEEK count=[?global.QA_population_weeks] pop_k=[?state_population_k] fraction=[?APDC_population_fraction]" }\n} }\n'
    events+='country_event = { id = QA_population.3 hidden = yes is_triggered_only = yes immediate = { '+expect('five_natural_weekly_updates','check_variable = { global.QA_population_weeks = 5 }')+expect('black_stays_zero_after_month','1086 = { check_variable = { state_population_k = 0 } }')+'log = "QA_POP COMPLETE" } }\n'
    (driver/'events/QA_population.txt').write_text(events,'utf-8')
    (driver/'common/on_actions/zzzz_QA_population.txt').write_text('''on_actions = {
        on_daily_GER = { effect = { if = { limit = { NOT = { has_global_flag = QA_population_started } } set_global_flag = QA_population_started country_event = { id = QA_population.1 hours = 1 } } } }
        on_weekly = { effect = { if = { limit = { has_global_flag = QA_population_started NOT = { has_global_flag = QA_population_week_lock } } set_global_flag = { flag = QA_population_week_lock days = 6 value = 1 } add_to_variable = { global.QA_population_weeks = 1 } GER = { country_event = { id = QA_population.2 hours = 1 } } } } }
    }\n''','utf-8')
    protected=[USER/n for n in ('settings.txt','dlc_load.json','pdx_settings.txt','continue_game.json','gameplaysettings.txt','save games/autosave.hoi4') if (USER/n).is_file()]
    dump(report/'preparation.json',{'profile':str(profile),'user_files_before':{str(p):digest(p) for p in protected},'population_backend_sha256':digest(ROOT/'common/scripted_effects/APDC_population.txt'),'game_launched_by_this_tool':False})
    print(profile)

def verify_weekly(profile):
    report=ROOT/'docs/population/20261121-weekly'
    text=(profile/'logs/game.log').read_text('utf-8-sig',errors='replace').replace('\x11','§')
    errors=(profile/'logs/error.log').read_text('utf-8-sig',errors='replace')
    prep=json.loads((report/'preparation.json').read_text('utf-8'))
    passes=re.findall(r'QA_POP PASS (\S+)',text);fails=re.findall(r'QA_POP FAIL (\S+)',text)
    samples=dict(re.findall(r'QA_POP (RED_TOOLTIP|BLACK_TOOLTIP) \|(.*?)\|(?=\r?\n\[|\r?\n\r?\n|$)',text,re.S))
    tooltip_ok=bool(samples and '每周人口变化：§R-10%§!' in samples.get('RED_TOOLTIP','') and samples.get('BLACK_TOOLTIP')=='§Y黑区§!' and not any(re.search(r'APDC_|\[|\$',s) for s in samples.values()))
    own_errors=[line for line in errors.splitlines() if re.search('APDC_population|APDC_weekly_population_change|QA_population',line,re.I)]
    result={'passed':not fails and not own_errors and tooltip_ok and 'QA_POP COMPLETE' in text,'passed_cases':passes,'failed_cases':fails,'complete':'QA_POP COMPLETE' in text,'population_errors':own_errors,'tooltip_samples':samples,'tooltips_resolved':tooltip_ok,'user_files_unchanged':all(digest(Path(p))==h for p,h in prep['user_files_before'].items()),'samples':[s for s in text.splitlines() if 'QA_POP ' in s]}
    dump(report/'validation.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--prepare',type=Path);p.add_argument('--verify',type=Path);p.add_argument('--prepare-weekly',type=Path);p.add_argument('--verify-weekly',type=Path);a=p.parse_args()
    if a.prepare:prepare(a.prepare)
    if a.verify:verify(a.verify)
    if a.prepare_weekly:prepare_weekly(a.prepare_weekly)
    if a.verify_weekly:verify_weekly(a.verify_weekly)
