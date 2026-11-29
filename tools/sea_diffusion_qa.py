"""Verify coupled diffusion using native cases and an independent graph model."""
from pathlib import Path
from decimal import Decimal, ROUND_DOWN
import argparse
import hashlib
import json
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
REPORT=ROOT/'docs/pollution/20261122-diffusion-threshold'
sys.path.insert(0,str(ROOT/'tools'))
sys.path.insert(0,str(ROOT/'tools/unit_overhaul'))
from pollution import sha,write_json
from sea_diffusion import config


def expect(name, condition):
    return f'if = {{ limit = {{ {condition} }} log = "QA_SEA_DIFFUSION PASS {name}" }} else = {{ log = "QA_SEA_DIFFUSION FAIL {name}" }}\n'


def check():
    from PIL import Image
    from cw import parse,walk
    seas=config()
    land=json.loads((ROOT/'tools/assets/pollution/initial_states.json').read_text('utf-8'))
    for rid,d in seas.items():
        assert 0 <= d['level'] <= 100
        for sid in d['land_neighbors']:assert str(sid) in land
        for other in d['sea_neighbors']:assert int(rid) in seas[str(other)]['sea_neighbors']
    for rel in ('common/scripted_effects/APDC_sea_pollution.txt','common/scripted_effects/APDC_pollution.txt','common/on_actions/APDC_pollution.txt','common/scripted_localisation/APDC_pollution.txt','interface/naval_strategic_region_view.gui'):
        p=ROOT/rel;parse(p.read_text('utf-8'));assert not p.read_bytes().startswith(b'\xef\xbb\xbf')
    sea_text=(ROOT/'common/scripted_effects/APDC_sea_pollution.txt').read_text('utf-8')
    assert not any(s in sea_text for s in ('add_dynamic_modifier','add_province_modifier','transfer_state','naval_attrition','naval_speed_factor'))
    temporary=set(re.findall(r'(?:set|add_to|subtract_from|multiply)_temp_variable\s*=\s*{\s*([A-Za-z0-9_]+)\s*=',sea_text))
    globals_used=set(re.findall(r'global\.([A-Za-z0-9_]+)',sea_text))
    assert temporary.isdisjoint(globals_used),('Temporary values shadow global sea scratch',temporary & globals_used)
    body=(ROOT/'common/scripted_effects/APDC_pollution.txt').read_text('utf-8')
    assert 'min = 0.01' not in body+sea_text, 'Diffusion must discard small sources, not round up'
    for text,name in ((body,'global.APDC_pollution_contribution'),(sea_text,'APDC_sea_land_contribution'),(sea_text,'global.APDC_sea_contribution')):
        assert f'NOT = {{ check_variable = {{ {name} < 0.01 }} }}' in text,name
    tick=next(n for n in parse(body) if n.key=='APDC_pollution_weekly_tick')
    keys=[n.key for n in tick.children]
    assert keys.index('APDC_sea_pollution_preview_all') < keys.index('APDC_sea_pollution_write_all')
    assert body.count('APDC_sea_pollution_initialize = yes')==2
    gui=parse((ROOT/'interface/naval_strategic_region_view.gui').read_text('utf-8'))
    header=next(n for n in walk(gui) if n.val('name')=='Header').get('position')
    assert (header.val('x'),header.val('y'))==('-1','-2')
    assert 'binding_probe' not in str(gui)
    with Image.open(ROOT/'tools/assets/pollution/sea/naval_region_header.png') as a, Image.open(ROOT/'gfx/interface/strategicnavy/naval_region_header.dds') as b:
        assert a.size==(435,62) and a.convert('RGBA').tobytes()==b.convert('RGBA').tobytes()
    backup=Path((ROOT/'tools/.sea-runtime-backup-path').read_text('utf-8').strip())
    protected=json.loads((backup/'protected-sha256.json').read_text('utf-8'))
    changed=[rel for rel,h in protected.items() if sha((ROOT/rel).read_bytes())!=h]
    import reconstruction
    if reconstruction.enabled():
        changed=[rel for rel in changed if not reconstruction.acknowledged_previous_change(rel,protected[rel])]
    assert not changed,changed
    result={'passed':True,'sea_regions':len(seas),'coastal_edges':sum(len(d['land_neighbors']) for d in seas.values()),'sea_edges':sum(len(d['sea_neighbors']) for d in seas.values())//2,'protected_histories_and_modifiers':len(protected),'header_center_x':216.5,'no_sea_ui_or_modifiers':True}
    write_json(REPORT/'static-validation.json',result);print(json.dumps(result,ensure_ascii=False))


def prepare(profile):
    from sea_pollution import private_profile
    private_profile(profile)
    (profile/'settings.txt').write_text('language="l_simp_chinese"\ngraphics={size={x=1920 y=1080} min_gui={x=1920 y=1080} gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 vsync=no}\ncorner_scrolling=no\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="MONTHLY"\n','utf-8')
    driver=profile/'driver';seas=config()
    land=json.loads((ROOT/'tools/assets/pollution/initial_states.json').read_text('utf-8'))
    fixture='APDC_pollution_initialize = yes\nlog = "QA_SEA_DIFFUSION BEGIN"\n'
    fixture+=expect('sea_initialized','has_global_flag = APDC_sea_pollution_ready_v1 check_variable = { global.APDC_sea_pollution_ids^num = 111 }')
    fixture+='for_each_loop = { array = global.APDC_sea_sea_neighbors_18 set_variable = { global.QA_default_loop = v } log = "QA_SEA_DIFFUSION LOOP_DEFAULT value=[?global.QA_default_loop]" }\nfor_each_loop = { array = global.APDC_sea_sea_neighbors_18 value = sea_test_value set_variable = { global.QA_lower_loop = sea_test_value } log = "QA_SEA_DIFFUSION LOOP_LOWER value=[?global.QA_lower_loop]" }\n'
    for rid,d in seas.items():fixture+=expect('initial_sea_'+rid,f'check_variable = {{ global.APDC_sea_pollution^{rid} = {d["level"]:.2f} }}')
    for sid,d in land.items():fixture+=expect('land_initial_preserved_'+sid,f'{sid} = {{ check_variable = {{ APDC_pollution = {d["level"]:.2f} }} }}')
    fixture+='64 = { set_variable = { QA_sea_backup = APDC_pollution } clear_array = APDC_pollution_neighbors clear_array = APDC_pollution_sea_neighbors set_variable = { APDC_pollution = 30 } }\n65 = { set_variable = { QA_sea_backup = APDC_pollution } clear_array = APDC_pollution_neighbors clear_array = APDC_pollution_sea_neighbors set_variable = { APDC_pollution = 10 } }\n'
    for rid in seas:fixture+=f'set_variable = {{ global.QA_sea_backup^{rid} = global.APDC_sea_pollution^{rid} }} clear_array = global.APDC_sea_land_neighbors_{rid} clear_array = global.APDC_sea_sea_neighbors_{rid} set_variable = {{ global.APDC_sea_pollution^{rid} = 0 }}\n'
    fixture+='set_variable = { global.APDC_sea_pollution^16 = 20 } set_variable = { global.APDC_sea_pollution^18 = 10 }\n64 = { add_to_array = { array = global.APDC_sea_land_neighbors_16 value = THIS } }\nadd_to_array = { array = global.APDC_sea_sea_neighbors_18 value = 16 }\n65 = { add_to_array = { array = APDC_pollution_sea_neighbors value = 16 } APDC_pollution_preview = yes }\nAPDC_sea_pollution_preview_all = yes\n'
    fixture+=expect('land_to_sea_1pct','check_variable = { global.APDC_sea_pollution_weekly^16 = 0.1 }')
    fixture+=expect('sea_to_sea_1pct','check_variable = { global.APDC_sea_pollution_weekly^18 = 0.1 }')
    fixture+=expect('sea_to_land_1pct','65 = { check_variable = { APDC_pollution_weekly = 0.1 } check_variable = { APDC_pollution_sea_sources^0 = 16 } }')
    fixture+='log = "QA_SEA_DIFFUSION NUMBERS s16=[?global.APDC_sea_pollution^16] s18=[?global.APDC_sea_pollution^18] w16=[?global.APDC_sea_pollution_weekly^16] w18=[?global.APDC_sea_pollution_weekly^18]"\n65 = { log = "QA_SEA_DIFFUSION LAND rate=[?APDC_pollution_weekly] sea_source_count=[?APDC_pollution_sea_sources^num]" }\n'
    fixture+='APDC_sea_pollution_write_all = yes\n'
    fixture+=expect('sea_commits_snapshot_not_cascade','check_variable = { global.APDC_sea_pollution^16 = 20.1 } check_variable = { global.APDC_sea_pollution^18 = 10.1 }')
    fixture+='set_variable = { global.APDC_sea_pollution^16 = 20 }\n65 = { 64 = { add_to_array = { array = PREV.APDC_pollution_neighbors value = THIS } } APDC_pollution_preview = yes }\n'
    fixture+=expect('land_2pct_and_sea_1pct_add','65 = { check_variable = { APDC_pollution_weekly = 0.5 } }')
    (driver/'common/scripted_localisation/QA_sea_diffusion.txt').write_text('defined_text = { name = QASeaLandTooltip text = { localization_key = APDC_POLLUTION_WEEKLY_TOOLTIP } }\n','utf-8')
    fixture+='65 = { log = "QA_SEA_DIFFUSION TOOLTIP |[QASeaLandTooltip]|" }\n'
    fixture+='set_variable = { global.APDC_sea_pollution^16 = 10 } set_variable = { global.APDC_sea_pollution^18 = 40 }\n65 = { set_variable = { APDC_pollution = 20 } add_to_array = { array = global.APDC_sea_land_neighbors_16 value = THIS } }\nadd_to_array = { array = global.APDC_sea_sea_neighbors_16 value = 18 }\nAPDC_sea_pollution_preview_all = yes\n'
    fixture+=expect('mixed_multiple_sources','check_variable = { global.APDC_sea_pollution_weekly^16 = 0.6 }')
    # Exercise each direction below, exactly at, and just above the cutoff.
    for direction in ('land_land','land_sea','sea_sea','sea_land'):
        fraction=Decimal('.02') if direction=='land_land' else Decimal('.01')
        for label,amount in (('below',Decimal('.00999')),('at',Decimal('.01')),('above',Decimal('.01001'))):
            source=Decimal(10)+amount/fraction
            fixture+=f'64 = {{ clear_array = APDC_pollution_neighbors clear_array = APDC_pollution_sea_neighbors set_variable = {{ APDC_pollution = {source} }} }} 65 = {{ clear_array = APDC_pollution_neighbors clear_array = APDC_pollution_sea_neighbors set_variable = {{ APDC_pollution = 10 }} }}\n'
            fixture+=f'clear_array = global.APDC_sea_land_neighbors_16 clear_array = global.APDC_sea_sea_neighbors_16 set_variable = {{ global.APDC_sea_pollution^16 = 10 }} set_variable = {{ global.APDC_sea_pollution^18 = {source} }}\n'
            if direction=='land_land':
                fixture+='65 = { 64 = { add_to_array = { array = PREV.APDC_pollution_neighbors value = THIS } } }\n'
            elif direction=='land_sea':
                fixture+='64 = { add_to_array = { array = global.APDC_sea_land_neighbors_16 value = THIS } }\n'
            elif direction=='sea_sea':
                fixture+='add_to_array = { array = global.APDC_sea_sea_neighbors_16 value = 18 }\n'
            else:
                fixture+='65 = { add_to_array = { array = APDC_pollution_sea_neighbors value = 18 } }\n'
            fixture+='65 = { APDC_pollution_preview = yes } APDC_sea_pollution_preview_all = yes\n'
            expected=0 if label=='below' else amount
            if direction in ('land_land','sea_land'):
                kind='sea_' if direction=='sea_land' else ''
                count=0 if label=='below' else 1
                condition=f'65 = {{ check_variable = {{ APDC_pollution_weekly = {expected} }} check_variable = {{ APDC_pollution_{kind}sources^num = {count} }} }}'
            else:
                condition=f'check_variable = {{ global.APDC_sea_pollution_weekly^16 = {expected} }}'
            fixture+=expect(direction+'_threshold_'+label,condition)
    fixture+='64 = { set_variable = { APDC_pollution = 10.75 } add_to_array = { array = global.APDC_sea_land_neighbors_16 value = THIS } } 65 = { set_variable = { APDC_pollution = 10.75 } add_to_array = { array = global.APDC_sea_land_neighbors_16 value = THIS } } set_variable = { global.APDC_sea_pollution^18 = 10.75 } add_to_array = { array = global.APDC_sea_sea_neighbors_16 value = 18 } APDC_sea_pollution_preview_all = yes\n'
    fixture+=expect('small_sea_sources_discarded_before_sum','check_variable = { global.APDC_sea_pollution_weekly^16 = 0 }')
    fixture+='set_variable = { global.APDC_sea_pollution^16 = 10.75 } 64 = { set_variable = { APDC_pollution = 10.375 } } 65 = { set_variable = { APDC_pollution = 10 } 64 = { add_to_array = { array = PREV.APDC_pollution_neighbors value = THIS } } add_to_array = { array = APDC_pollution_sea_neighbors value = 16 } APDC_pollution_preview = yes }\n'
    fixture+=expect('small_land_sources_discarded_before_sum','65 = { check_variable = { APDC_pollution_weekly = 0 } check_variable = { APDC_pollution_sources^num = 0 } check_variable = { APDC_pollution_sea_sources^num = 0 } }')
    fixture+='set_variable = { global.APDC_sea_pollution^16 = 20 } APDC_sea_pollution_preview_all = yes\n'
    fixture+=expect('equal_or_lower_no_diffusion','check_variable = { global.APDC_sea_pollution_weekly^16 = 0 }')
    fixture+='set_variable = { global.APDC_sea_pollution^16 = 100 } APDC_sea_pollution_preview_all = yes APDC_sea_pollution_write_all = yes\n'
    fixture+=expect('sea_100_clamped_without_black_status','check_variable = { global.APDC_sea_pollution^16 = 100 }')
    fixture+='set_variable = { APDC_sea_pollution_region = 16 } set_variable = { APDC_sea_pollution_requested_level = 7 } APDC_sea_pollution_set_level = yes\n'
    fixture+=expect('sea_setter_reads_callers_index','check_variable = { global.APDC_sea_pollution^16 = 7 }')
    fixture+='64 = { set_variable = { APDC_pollution = QA_sea_backup } } 65 = { set_variable = { APDC_pollution = QA_sea_backup } }\n'
    for rid in seas:fixture+=f'set_variable = {{ global.APDC_sea_pollution^{rid} = global.QA_sea_backup^{rid} }}\n'
    fixture+='APDC_pollution_install_neighbors = yes APDC_sea_pollution_install_neighbors = yes every_state = { APDC_pollution_preview = yes } APDC_sea_pollution_preview_all = yes\nlog = "QA_SEA_DIFFUSION RESTORED"\ncountry_event = { id = QA_sea_diffusion.2 days = 35 }\n'
    (driver/'events/QA_sea_diffusion.txt').write_text('add_namespace = QA_sea_diffusion\ncountry_event = { id = QA_sea_diffusion.1 hidden = yes is_triggered_only = yes immediate = { '+fixture+' } }\ncountry_event = { id = QA_sea_diffusion.2 hidden = yes is_triggered_only = yes immediate = { log = "QA_SEA_DIFFUSION COMPLETE weeks=[?global.APDC_sea_pollution_weeks]" } }\n','utf-8')
    (driver/'common/on_actions/zzzzzz_QA_sea_diffusion.txt').write_text('on_actions = { on_startup = { effect = { GER = { country_event = { id = QA_sea_diffusion.1 } } } } }\n','utf-8')
    write_json(REPORT/'runtime-preparation.json',{'profile':str(profile),'expected_checks':fixture.count('QA_SEA_DIFFUSION PASS '),'events_restore_levels_and_graph_before_natural_weeks':True})
    print(profile)


def graph_model():
    land=json.loads((ROOT/'tools/assets/pollution/initial_states.json').read_text('utf-8'))
    seas=config()
    levels={('land',int(s)):Decimal(str(d['level'])) for s,d in land.items()}
    levels.update({('sea',int(s)):Decimal(str(d['level'])) for s,d in seas.items()})
    neighbors={('land',int(s)):[('land',n) for n in d['neighbors']] for s,d in land.items()}
    for s,d in seas.items():
        key=('sea',int(s));neighbors[key]=[('land',n) for n in d['land_neighbors']]+[('sea',n) for n in d['sea_neighbors']]
        for n in d['land_neighbors']:neighbors['land',n].append(key)
    black={('land',int(s)) for s,d in land.items() if d['black']}
    return levels,neighbors,black


def rates(levels,neighbors,black):
    result={}
    for node,ns in neighbors.items():
        if node in black:result[node]=Decimal(0);continue
        current=levels[node];higher=[(n,levels[n]) for n in ns if levels[n]>current]
        total=Decimal(0)
        for n,source in higher:
            fraction=Decimal('.02') if node[0]==n[0]=='land' else Decimal('.01')
            amount=((source-current)*fraction).quantize(Decimal('.00001'),rounding=ROUND_DOWN)
            if amount>=Decimal('.01'):total+=amount
        result[node]=min(total,max((v-current for _,v in higher),default=Decimal(0)))
    return result


def verify(profile):
    from audit_political_save import section,records
    from cw import parse
    log=(profile/'logs/game.log').read_text('utf-8-sig',errors='replace')
    passed=re.findall(r'QA_SEA_DIFFUSION PASS (\S+)',log);failed=re.findall(r'QA_SEA_DIFFUSION FAIL (\S+)',log)
    prep=json.loads((REPORT/'runtime-preparation.json').read_text('utf-8'))
    assert not failed,failed
    assert len(passed)==prep['expected_checks'],(len(passed),prep['expected_checks'])
    assert 'QA_SEA_DIFFUSION RESTORED' in log and 'QA_SEA_DIFFUSION COMPLETE' in log
    tooltip=re.search(r'QA_SEA_DIFFUSION TOOLTIP \|(.*?)\|',log,re.S)[1]
    assert not any(t in tooltip for t in ('[?','APDC_','STRATEGICREGION_')) and '北海' in tooltip,tooltip
    save=profile/'save games/autosave.hoi4';text=save.read_text('utf-8-sig')
    globals_node=parse(section(text,'variables'))
    gv={n.key:n.value for n in globals_node}
    weeks=int(Decimal(gv['apdc_sea_pollution_weeks']))
    initial,neighbors,black=graph_model();expected=initial.copy()
    for _ in range(weeks):
        delta=rates(expected,neighbors,black);expected={k:v+delta[k] for k,v in expected.items()}
    actual={};land_previews={}
    for sid,body in records(section(text,'states'),r'^\t(\d+)=\{'):
        state=parse(body)[0];v={n.key:n.value for n in state.get('variables').children if n.value is not None}
        actual['land',int(sid)]=Decimal(v['apdc_pollution'])
        land_previews[int(sid)]=Decimal(v['apdc_pollution_weekly'])
        assert (state.val('owner')=='ZZZ') == (actual['land',int(sid)]>40 or ('land',int(sid)) in black),sid
    for rid in config():actual['sea',int(rid)]=Decimal(gv['apdc_sea_pollution^'+rid])
    mismatches=[(str(k),str(expected[k]),str(actual[k])) for k in expected if abs(expected[k]-actual[k])>Decimal('.0001')]
    assert not mismatches,mismatches[:15]
    preview=rates(actual,neighbors,black)
    for sid,value in land_previews.items():assert abs(value-preview['land',sid])<=Decimal('.0001'),sid
    for rid in config():assert abs(Decimal(gv['apdc_sea_pollution_weekly^'+rid])-preview['sea',int(rid)])<=Decimal('.0001'),rid
    protected=json.loads((profile/'user-file-protection.json').read_text('utf-8'))['user_files_before']
    assert all(Path(p).is_file() and sha(Path(p).read_bytes())==h for p,h in protected.items())
    result={'passed':True,'native_checks':len(passed),'failed':failed,'save':str(save),'save_sha256':sha(save.read_bytes()),'date':re.search(r'^date="([^"]+)"',text,re.M)[1],'natural_weekly_updates':weeks,'land_states':1646,'sea_regions':111,'all_levels_match_simultaneous_model':True,'sea_previews_match':True,'land_sea_tooltip':tooltip,'user_files_unchanged':True}
    write_json(REPORT/'runtime-validation.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--check',action='store_true');p.add_argument('--prepare',type=Path);p.add_argument('--verify',type=Path);a=p.parse_args()
    if a.check:check()
    if a.prepare:prepare(a.prepare)
    if a.verify:verify(a.verify)
