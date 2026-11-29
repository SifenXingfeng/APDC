"""Prepare isolated native consumer-goods fixtures; does not launch the game."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
from common import GAME, ROOT, parse, patches, walk


def prepare(profile):
    assert not profile.exists(), profile
    driver = profile / 'driver'
    def put(name, text):
        p = driver / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, 'utf-8')
    # C, M, requested N, final ratio, factor1, factor2, other project use, docks, offsite C.
    rows = [
        ('naive_boundary',100,13,23,'0.212389',0,0,0,0,0),
        ('zero',1,0,0,'0',0,0,0,0,0),
        ('one_full',1,0,1,'1',0,0,0,0,0),
        ('three_one',3,0,1,'0.5',0,0,0,0,0),
        ('three_two',3,0,2,'0.83333',0,0,0,0,0),
        ('floor_14',8,2,1,'0.14',0,0,0,0,0),
        ('floor_15',8,2,1,'0.15',0,0,0,0,0),
        ('floor_19999',8,2,1,'0.19999',0,0,0,0,0),
        ('floor_20',8,2,2,'0.2',0,0,0,0,0),
        ('literal_below',100,13,23,'0.21238',0,0,0,0,0),
        ('literal_above',100,13,24,'0.21239',0,0,0,0,0),
        ('full_civ_with_mil',24,89,24,'0.21681',0,0,0,0,0),
        ('almost_full',113,0,112,'0.99557',0,0,0,0,0),
        ('full_113',113,0,113,'1',0,0,0,0,0),
        ('large_one',1000,0,1,'0.0015',0,0,0,0,0),
        ('large_almost_full',1000,0,999,'0.9995',0,0,0,0,0),
        ('large_full',1000,0,1000,'1',0,0,0,0,0),
        ('middle_97',50,47,24,'0.25257',0,0,0,0,0),
        ('factor_reduction',100,13,24,'0.27101',-.2,0,0,0,0),
        ('factor_product',100,13,24,'0.21681',-.2,.25,0,0,0),
        ('other_projects',100,13,24,'0.21681',0,0,5,0,0),
        ('dockyards',100,13,24,'0.21681',0,0,0,7,0),
        ('offsite_civ',24,89,None,'0.1',0,0,0,0,10),
        ('no_factories',0,0,0,'0',0,0,0,0,0),
    ]
    owned = []
    for path in (GAME/'history/states').glob('*.txt'):
        raw = path.read_text('utf-8-sig');node = parse(raw)[0]
        if node.get('history') and node.get('history').val('owner') == 'GER':
            owned.append((int(node.val('id')), path, raw, node))
    owned.sort(key=lambda x:x[0]);assert len(owned)>=len(rows)
    existing_tags = ''.join(p.read_text('utf-8-sig') for p in (GAME/'common/country_tags').glob('*.txt'))
    tags = [f'Q{chr(65+i//26)}{chr(65+i%26)}' for i in range(26*26)]
    tags = [t for t in tags if t+' ' not in existing_tags and t+'=' not in existing_tags][:len(rows)]
    cases=[];ideas=[];aux=[];country_tags=[]
    for i,(row,state) in enumerate(zip(rows,owned)):
        name,c,m,target,ratio,f1,f2,projects,docks,offsite=row
        sid,path,raw,node=state;tag=tags[i]
        country_tags.append(f'{tag} = "countries/QA Consumer.txt"')
        history=f'owner = {tag}\nadd_core_of = {tag}\nbuildings = {{ infrastructure = 5 industrial_complex = {c} arms_factory = {m} dockyard = {docks} }}\n'
        h=node.get('history');cat=node.get('state_category')
        raw=patches(raw,[(h.value_start,h.value_end,'{\n'+history+'}'),(cat.value_start,cat.value_end,'QA_consumer')])
        put('history/states/'+path.name,raw)
        body=f'capital = {sid}\nset_stability = 0.5\nset_war_support = 0.5\nset_politics = {{ ruling_party = neutrality elections_allowed = no }}\nset_popularities = {{ neutrality = 100 }}\nadd_ideas = {{ QA_case_{i} QA_aux_{i} }}\n'
        if offsite:body+=f'add_offsite_building = {{ type = industrial_complex level = {offsite} }}\n'
        put(f'history/countries/{tag} - Consumer Research.txt',body)
        ideas.append(f'QA_case_{i} = {{ allowed = {{ always = no }} removal_cost = -1 picture = generic_consumer_goods modifier = {{ consumer_goods_expected_value = {ratio} consumer_goods_factor = {f1} civilian_factory_use = {projects} }} }}')
        aux.append(f'QA_aux_{i} = {{ allowed = {{ always = no }} removal_cost = -1 picture = generic_consumer_goods modifier = {{ consumer_goods_factor = {f2} }} }}')
        cases.append(dict(id=i,name=name,tag=tag,state=sid,civ=c,mil=m,target=target,ratio=ratio,factor1=f1,factor2=f2,projects=projects,docks=docks,offsite=offsite))
    put('common/country_tags/zz_QA_consumer.txt','\n'.join(country_tags))
    put('common/countries/QA Consumer.txt','graphical_culture = western_european_gfx\ngraphical_culture_2d = western_european_2d\ncolor = { 100 120 140 }\n')
    put('common/ideas/QA_consumer.txt','ideas = { hidden_ideas = {\n'+'\n'.join(ideas+aux)+'\nQA_refresh = { picture = generic_consumer_goods modifier = { production_speed_buildings_factor = 0.00001 } }\n} }\n')
    source=(GAME/'common/buildings/00_buildings.txt').read_text('utf-8-sig');edits=[]
    for n in parse(source)[0].children:
        if n.key in ['industrial_complex','arms_factory','dockyard']:
            cap=n.get('level_cap').get('state_max');edits.append((cap.value_start,cap.value_end,'20000'))
    put('common/buildings/00_buildings.txt',patches(source,edits))
    put('common/state_category/QA_consumer.txt','state_categories = { QA_consumer = { local_building_slots = 30000 color = { 0 240 240 } } }')
    # Match APDC's native-zero baseline; keep all unrelated native modifiers.
    for name,key in [('common/modifiers/00_static_modifiers.txt','consumer_goods_factor'),('common/ideas/_economic.txt','consumer_goods_expected_value')]:
        s=(GAME/name).read_text('utf-8-sig');edits=[(n.value_start,n.value_end,'0') for n in walk(parse(s)) if n.key==key and n.value is not None]
        put(name,patches(s,edits))
    put('common/defines/zzzz_QA_consumer.lua','NDefines.NProduction.MINIMUM_NUMBER_OF_FACTORIES_TAKEN_BY_CONSUMER_GOODS_VALUE = 0\nNDefines.NProduction.MINIMUM_NUMBER_OF_FACTORIES_TAKEN_BY_CONSUMER_GOODS_PERCENT = 0\nNDefines.NBuildings.MAX_BUILDING_LEVELS = 2000\nNDefines.NBuildings.MAX_SHARED_SLOTS = 30000\nNDefines.NGame.GAME_SPEED_SECONDS = { 0.04, 0.04, 0.04, 0.04, 0.04 }\n')
    put('common/dynamic_modifiers/QA_consumer.txt','QA_consumer_variable = { enable = { always = yes } consumer_goods_expected_value = QA_E civilian_factory_use = QA_use_var }\n')
    def measure(phase):
        return ('QA_consumer_direct = yes\nset_temp_variable = { QA_modE = modifier@consumer_goods_expected_value }\nset_temp_variable = { QA_modF = modifier@consumer_goods_factor }\nset_temp_variable = { QA_use = modifier@civilian_factory_use }\nset_variable = { QA_consumed = num_of_civilian_factories }\nsubtract_from_variable = { QA_consumed = num_of_civilian_factories_available_for_projects }\nsubtract_from_variable = { QA_consumed = QA_use }\nlog = "QA_STATIC '+phase+' tag=[THIS.GetTag] civ=[?num_of_civilian_factories] mil=[?num_of_military_factories] total=[?num_of_factories] modE=[?QA_modE|6] modF=[?QA_modF|6] use=[?QA_use] free=[?num_of_civilian_factories_available_for_projects] freeciv=[?num_of_available_civilian_factories] consumed=[?QA_consumed] directC=[?QA_directC] directFree=[?QA_directFree]"\n')
    direct='set_variable = { QA_directC = 0 }\nset_variable = { QA_directFree = 0 }\n'
    for i in range(1000):
        direct+=f'if = {{ limit = {{ num_of_civilian_factories > {i} }} add_to_variable = {{ QA_directC = 1 }} }}\n'
        direct+=f'if = {{ limit = {{ num_of_civilian_factories_available_for_projects > {i} }} add_to_variable = {{ QA_directFree = 1 }} }}\n'
    effects='QA_consumer_direct = {\n'+direct+'}\nQA_consumer_measure = {\n'+measure('INITIAL')+'}\n'
    effects+='QA_consumer_refresh_stock = { set_variable = { QA_use_var = 1 } force_update_dynamic_modifier = yes set_variable = { QA_use_var = 0 } force_update_dynamic_modifier = yes }\n'
    main=tags[0];stage=''.join(c['tag']+' = { QA_consumer_measure = yes }\n' for c in cases)
    dynamic='remove_ideas = QA_case_0\nset_variable = { QA_E = 0 }\nadd_dynamic_modifier = { modifier = QA_consumer_variable }\nforce_update_dynamic_modifier = yes\n'+measure('DYNAMIC_ZERO')
    for target in [0,24,20,24,100,0,24]:
        dynamic+=f'set_variable = {{ QA_E = {target} }}\n'
        if target:
            dynamic+='add_to_variable = { QA_E = 0.5 }\ndivide_variable = { QA_E = 113 }\n'
        dynamic+='force_update_dynamic_modifier = yes\n'+measure('DYNAMIC_'+str(target))
        dynamic+='QA_consumer_refresh_stock = yes\n'+measure('REFRESHED_'+str(target))
    dynamic+='add_ideas = QA_refresh\nremove_ideas = QA_refresh\n'+measure('IDEA_REFRESH')
    dynamic+='set_variable = { QA_E = 20 }\nadd_to_variable = { QA_E = 0.5 }\ndivide_variable = { QA_E = 113 }\nforce_update_dynamic_modifier = yes\n'+measure('HOLD_20')
    dynamic+='set_variable = { QA_use_var = 1 }\nforce_update_dynamic_modifier = yes\n'+measure('PROJECT_1')
    dynamic+='set_variable = { QA_use_var = 0 }\nforce_update_dynamic_modifier = yes\n'+measure('PROJECT_0')
    dynamic+='set_variable = { QA_precision = 0.123456 }\nlog = "QA_PRECISION literal=[?QA_precision|5]"\n'
    dynamic+='set_variable = { QA_precision_divide = 123456 }\ndivide_variable = { QA_precision_divide = 1000000 }\nlog = "QA_PRECISION division=[?QA_precision_divide|5]"\n'
    effects+='QA_consumer_dynamic = {\n'+dynamic+'}\n'
    put('common/scripted_effects/QA_consumer.txt',effects)
    restore='set_variable = { QA_E = 24 }\nadd_to_variable = { QA_E = 0.5 }\ndivide_variable = { QA_E = 113 }\nforce_update_dynamic_modifier = yes\nQA_consumer_refresh_stock = yes\n'+measure('RESTORE_24')
    put('common/on_actions/QA_consumer.txt','on_actions = { on_startup = { effect = { log = "QA_STATIC START"\n'+stage+main+' = { QA_consumer_dynamic = yes } } } on_daily_'+main+' = { effect = { if = { limit = { NOT = { has_country_flag = QA_after_20 } } '+measure('NEXT_DAY_20')+restore+'set_country_flag = QA_after_20 } else_if = { limit = { NOT = { has_country_flag = QA_complete } } '+measure('NEXT_DAY_24')+'set_country_flag = QA_complete log = "QA_STATIC COMPLETE" } } } }')
    descriptor='name="APDC native consumer-goods research"\npath="'+driver.as_posix()+'"\nsupported_version="1.19.*"\nreplace_path="common/on_actions"\n'
    put('descriptor.mod',descriptor);(profile/'mod').mkdir()
    (profile/'mod/QA_consumer.mod').write_text(descriptor,'utf-8')
    (profile/'dlc_load.json').write_text(json.dumps({'enabled_mods':['mod/QA_consumer.mod'],'disabled_dlcs':[]}),'utf-8')
    (profile/'settings.txt').write_text('language="l_english"\ngraphics={ size={ x=1280 y=720 } min_gui={ x=1280 y=720 } gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 vsync=no }\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="NEVER"\n','utf-8')
    (profile/'cases.json').write_text(json.dumps(cases,indent=2),'utf-8')
    (profile/'research.json').write_text(json.dumps({'project_runtime_modified':False,'game_version':json.loads((GAME/'launcher-settings.json').read_text('utf-8-sig'))['version'],'game_exe_sha256':hashlib.sha256((GAME/'hoi4.exe').read_bytes()).hexdigest(),'profile':str(profile),'player':main,'cases':len(cases),'fixture':'static initial factory counts and static native consumer ideas, then dynamic same-tick test'},indent=2),'utf-8')
    print(profile)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profile',type=Path,default=Path('D:/APDC_NativeConsumerQA_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')))
    prepare(p.parse_args().profile)
