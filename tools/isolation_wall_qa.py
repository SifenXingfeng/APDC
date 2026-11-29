"""Scoped isolation-wall checks and private native-game fixtures."""
from pathlib import Path
import argparse, collections, hashlib, json, re, sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import isolation_wall as wall
from cw import parse,walk


def dump(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n','utf8')


def verify_opening_history(topo):
    from isolation_wall_geometry import opening_levels
    from strategic_regions import load_states

    states, _ = load_states()
    pollution = json.loads((ROOT / 'tools/assets/pollution/initial_states.json').read_text('utf-8'))
    adjacent = collections.defaultdict(set)
    for province in topo['provinces'].values():
        adjacent[province['state']].update(int(source[1:]) for source in province['groups'] if source.startswith('L'))
    expected = opening_levels(states, adjacent, pollution)
    assert expected == {int(sid): level for sid, level in topo['opening_states'].items()}
    actual = {}
    for sid, data in states.items():
        state = parse(data['path'].read_text('utf-8-sig'))[0]
        history = state.get('history')
        entries = [entry for entry in walk(history.children) if entry.key == wall.BUILDING]
        if entries:
            buildings = history.get('buildings')
            assert buildings and entries == [buildings.get(wall.BUILDING)], sid
            actual[sid] = int(entries[0].value)
    assert actual == expected
    return len(states)


def check():
    from PIL import Image
    topo=json.loads((wall.ASSETS/'topology.json').read_text('utf8'))
    backup=Path((ROOT/'tools/.isolation-wall-backup').read_text('utf8').strip())
    checked_states=verify_opening_history(topo)
    building=(ROOT/'common/buildings/APDC_isolation_wall.txt').read_text('utf8')
    assert 'base_cost = 3000' in building and 'state_max = 10' in building
    assert 'shares_slots' not in building and 'province_max' not in building
    a=Image.open(ROOT/'gfx/interface/buildings/APDC_building_icon_strip.dds').convert('RGBA')
    b=Image.open(ROOT/'gfx/interface/buildings/APDC_wall_building_icon_strip.dds').convert('RGBA')
    assert b.size==(1518,46) and b.crop((0,0,a.width,a.height)).tobytes()==a.tobytes()
    land=(ROOT/'common/scripted_effects/APDC_pollution.txt').read_text('utf8')
    sea=(ROOT/'common/scripted_effects/APDC_sea_pollution.txt').read_text('utf8')
    assert wall.extend_land_backend(land)==land and wall.extend_sea_backend(sea)==sea
    for text in (land,sea,(ROOT/'common/scripted_effects/APDC_isolation_wall.txt').read_text('utf8')):parse(text)
    preview=next(n for n in parse(land) if n.key=='APDC_pollution_preview')
    pv=land[preview.start:preview.end]
    assert pv.index('global.APDC_pollution_contribution = PREV.APDC_wall_pass_factor')<pv.index('global.APDC_pollution_contribution < 0.01')
    sea_p=next(n for n in parse(sea) if n.key=='APDC_sea_pollution_preview_land')
    sv=sea[sea_p.start:sea_p.end]
    assert sv.index('APDC_sea_land_contribution = APDC_wall_pass_factor')<sv.index('APDC_sea_land_contribution < 0.01')
    shader=(ROOT/'gfx/FX/pdxmesh.shader').read_text('utf8')
    before=(backup/'original/gfx/FX/pdxmesh.shader').read_text('utf8')
    assert shader.split('# APDC_ISOLATION_WALL_BEGIN')[0].rstrip()==before.rstrip()
    ids=[11000000+int(p) for p in topo['provinces']]+[t['id'] for e in topo['connections'] for t in e['tiles']]
    assert len(ids)==len(set(ids))
    assert not topo['ambiguous_directions']
    assert all(.01<=t['fraction']<=1 for e in topo['connections'] for t in e['tiles'])
    assert len({(e['a'],e['b']) for e in topo['connections']})==len(topo['connections'])
    assert any(topo['provinces'][str(e['a'])]['state']!=topo['provinces'][str(e['b'])]['state'] for e in topo['connections'])
    # Native yaw maps local +X to (cos(theta), sin(theta)) in the X/Z plane.
    # Verify every tile starts at the preceding end and the clipped tail ends at
    # the next pillar, without assuming the sign from a modelling application.
    import math
    worst=0.
    for e in topo['connections']:
        a,b=(topo['provinces'][str(e[k])] for k in ('a','b'))
        dx=(b['x']-a['x']+topo['width']/2)%topo['width']-topo['width']/2
        dz=b['z']-a['z'];length=math.hypot(dx,dz)
        ux,uz=math.cos(e['rotation']),math.sin(e['rotation'])
        assert abs(ux-dx/length)<.00001 and abs(uz-dz/length)<.00001
        passed=0.
        for t in e['tiles']:
            start=(t['x']-ux*4.344/2,t['z']-uz*4.344/2)
            expected=(a['x']+dx/length*passed,a['z']+dz/length*passed)
            err=math.hypot((start[0]-expected[0]+topo['width']/2)%topo['width']-topo['width']/2,start[1]-expected[1])
            worst=max(worst,err);assert err<.0001
            passed+=t['fraction']*4.344
        assert abs(length-passed)<.044 # tiny tail wholly inside terminal pillar
    script=(ROOT/'common/scripted_effects/APDC_isolation_wall_models.txt').read_text('utf8')
    assert script.count('{')==script.count('}')
    assert 'global.APDC_sea_pollution^' in script
    for lang in ('simp_chinese','english','french','german','spanish','braz_por','polish','russian','japanese','korean'):
        p=ROOT/f'localisation/{lang}/APDC_isolation_wall_l_{lang}.yml'
        assert p.read_bytes().startswith(b'\xef\xbb\xbf')
        assert 'APDC_pollution_diffusion_factor:0 ' in p.read_text('utf-8-sig')
    result={'passed':True,'opening_states':len(topo['opening_states']),'opening_levels':sum(topo['opening_states'].values()),
            'levels_distribution':dict(collections.Counter(topo['opening_states'].values())),
            'opening_history_states_checked':checked_states,'land_and_sea_threshold_after_reduction':True,
            'coastal_model_candidates':sum(any(g.startswith('S') for g in p['groups']) for p in topo['provinces'].values()),
            'candidate_pillars':len(topo['provinces']),'candidate_edges':len(topo['connections']),
            'unique_entity_ids':len(ids),'shared_native_meshes':len(list((ROOT/'gfx/models/APDC_isolation_wall').glob('*.mesh'))),
            'prior_icons_and_shader_preserved':True,'generator_extensions_idempotent':True,
            'native_yaw_and_center_to_center_tiles_checked':len(topo['connections']),'maximum_tile_endpoint_error':worst}
    dump(wall.REPORT/'static-validation.json',result);print(json.dumps(result))


def expect(name,condition):
    return f'if = {{ limit = {{ {condition} }} log = "QA_WALL PASS {name}" }} else = {{ log = "QA_WALL FAIL {name}" 65 = {{ log = "QA_WALL VALUES {name} pollution=[?APDC_pollution] weekly=[?APDC_pollution_weekly] factor=[?APDC_wall_pass_factor] lands=[?APDC_pollution_sources^num] seas=[?APDC_pollution_sea_sources^num] a0=[?APDC_pollution_amounts^0] sa0=[?APDC_pollution_sea_amounts^0]" }} }}\n'


def prepare(profile):
    from sea_pollution import private_profile
    private_profile(profile)
    (profile/'settings.txt').write_text('language="l_simp_chinese"\ngraphics={size={x=1920 y=1080} min_gui={x=1920 y=1080} gui_scale=1.0 fullScreen=no borderless=no shadows=yes multi_sampling=0 vsync=no}\ncorner_scrolling=no\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="MONTHLY"\n','utf8')
    topo=json.loads((wall.ASSETS/'topology.json').read_text('utf8'))
    fixture='log = "QA_WALL BEGIN"\n'
    fixture+=expect('initialized','has_global_flag = APDC_wall_ready_v1 GER = { has_tech = APDC_isolation_wall_unlock }')
    for sid,level in topo['opening_states'].items():fixture+=expect('opening_'+sid,f'{sid} = {{ check_variable = {{ building_level@APDC_isolation_wall = {level} }} }}')
    # Isolate just the source arrays for two states; no ownership/status update occurs.
    fixture+='64 = { set_variable = { QA_wall_old = APDC_pollution } set_variable = { QA_wall_level = building_level@APDC_isolation_wall } }\n65 = { set_variable = { QA_wall_old = APDC_pollution } set_variable = { QA_wall_level = building_level@APDC_isolation_wall } }\nset_variable = { global.QA_wall_sea = global.APDC_sea_pollution^16 }\n'
    fixture+='64 = { set_variable = { APDC_pollution = 30 } }\n65 = { clear_array = APDC_pollution_neighbors clear_array = APDC_pollution_sea_neighbors set_variable = { APDC_pollution = 10 } }\n64 = { add_to_array = { array = 65.APDC_pollution_neighbors value = THIS } }\n'
    for level,amount in ((0,.4),(1,.36),(5,.2),(10,0)):
        fixture+=f'65 = {{ set_building_level = {{ type = APDC_isolation_wall level = {level} }} APDC_pollution_preview = yes }}\n'
        fixture+=expect(f'land_level_{level}',f'65 = {{ check_variable = {{ APDC_pollution_weekly = {amount} }} }}')
    fixture+=expect('full_wall_hides_land_sources','65 = { check_variable = { APDC_pollution_sources^num = 0 } }')
    fixture+='65 = { clear_array = APDC_pollution_neighbors add_to_array = { array = APDC_pollution_sea_neighbors value = 16 } }\nset_variable = { global.APDC_sea_pollution^16 = 30 }\n'
    for level,amount in ((0,.2),(1,.18),(5,.1),(10,0)):
        fixture+=f'65 = {{ set_building_level = {{ type = APDC_isolation_wall level = {level} }} APDC_pollution_preview = yes }}\n'
        fixture+=expect(f'sea_level_{level}',f'65 = {{ check_variable = {{ APDC_pollution_weekly = {amount} }} }}')
    fixture+=expect('full_wall_hides_sea_sources','65 = { check_variable = { APDC_pollution_sea_sources^num = 0 } }')
    # Native 1.20 set_building_level 10->5 returns 0: reset first so fixtures
    # exercise the requested receiver level, independent of that engine quirk.
    fixture+='65 = { set_building_level = { type = APDC_isolation_wall level = 0 } set_building_level = { type = APDC_isolation_wall level = 5 } }\nset_variable = { global.APDC_sea_pollution^16 = 11 }\n65 = { APDC_pollution_preview = yes }\n'
    fixture+=expect('sea_below_threshold_ignored','65 = { check_variable = { APDC_pollution_weekly = 0 } check_variable = { APDC_pollution_sea_sources^num = 0 } }')
    fixture+='set_variable = { global.APDC_sea_pollution^16 = 12 }\n65 = { APDC_pollution_preview = yes }\n'
    fixture+=expect('sea_equal_threshold_kept','65 = { check_variable = { APDC_pollution_weekly = 0.01 } check_variable = { APDC_pollution_sea_sources^num = 1 } }')
    fixture+='65 = { clear_array = APDC_pollution_sea_neighbors }\n64 = { set_variable = { APDC_pollution = 10.5 } add_to_array = { array = 65.APDC_pollution_neighbors value = THIS } }\n65 = { APDC_pollution_preview = yes }\n'
    fixture+=expect('land_below_threshold_ignored','65 = { check_variable = { APDC_pollution_weekly = 0 } check_variable = { APDC_pollution_sources^num = 0 } }')
    fixture+='64 = { set_variable = { APDC_pollution = 11 } }\n65 = { APDC_pollution_preview = yes }\n'
    fixture+=expect('land_equal_threshold_kept','65 = { check_variable = { APDC_pollution_weekly = 0.01 } check_variable = { APDC_pollution_sources^num = 1 } }')
    fixture+='set_variable = { global.APDC_sea_pollution^16 = global.QA_wall_sea }\n'
    for sid in (64,65):fixture+=f'{sid} = {{ set_variable = {{ APDC_pollution = QA_wall_old }} set_building_level = {{ type = APDC_isolation_wall level = QA_wall_level }} }}\n'
    fixture+='APDC_pollution_install_neighbors = yes APDC_sea_pollution_install_neighbors = yes every_state = { APDC_pollution_preview = yes } APDC_wall_models_refresh_all = yes log = "QA_WALL DONE"\n'
    # on_daily runs after main initialization; fixture restores real state before time resumes.
    (profile/'driver/events/QA_wall.txt').write_text('add_namespace = QA_wall\ncountry_event = { id = QA_wall.1 hidden = yes is_triggered_only = yes immediate = {\n'+fixture+'} }\n','utf8')
    (profile/'driver/common/on_actions/zzzz_QA_wall.txt').write_text('on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_global_flag = QA_wall_started } } set_global_flag = QA_wall_started country_event = { id = QA_wall.1 hours = 1 } } } } }\n','utf8')
    parse((profile/'driver/events/QA_wall.txt').read_text('utf8'))
    print(profile)


def verify(profile):
    from decimal import Decimal,ROUND_DOWN
    from audit_political_save import section,records
    from sea_diffusion_qa import graph_model
    topo=json.loads((wall.ASSETS/'topology.json').read_text('utf8'))
    log=(profile/'logs/game.log').read_text('utf-8-sig',errors='replace')
    failed=re.findall(r'QA_WALL FAIL (\S+)',log);passed=re.findall(r'QA_WALL PASS (\S+)',log)
    expected_checks=(profile/'driver/events/QA_wall.txt').read_text().count('QA_WALL PASS ')
    assert not failed and len(passed)==expected_checks,(failed,len(passed),expected_checks)
    save=profile/'save games/autosave.hoi4';text=save.read_text('utf-8-sig')
    gv={n.key:n.value for n in parse(section(text,'variables'))}
    weeks=int(Decimal(gv['apdc_sea_pollution_weeks']));states={};actual={}
    for sid,body in records(section(text,'states'),r'^\t(\d+)=\{'):
        n=parse(body)[0];variables={c.key:c.value for c in n.get('variables').children if c.value is not None}
        buildings=n.get('buildings');b=buildings.get(wall.BUILDING) if buildings else None
        level=int(b.val('level')) if b else 0
        assert level==topo['opening_states'].get(sid,0),(sid,level)
        flags={c.key for c in n.get('flags').children} if n.get('flags') else set()
        states[int(sid)]={'v':variables,'level':level,'flags':flags}
        actual['land',int(sid)]=Decimal(variables['apdc_pollution'])
    for rid in json.loads((ROOT/'tools/assets/pollution/sea/initial_seas.json').read_text())['sea_regions']:
        actual['sea',int(rid)]=Decimal(gv['apdc_sea_pollution^'+rid])
    initial,neighbors,black=graph_model();predicted=initial.copy();quant=Decimal('.00001')
    def rates(levels):
        result={}
        for node,ns in neighbors.items():
            if node in black:result[node]=Decimal(0);continue
            f=Decimal(1)-Decimal('.1')*states[node[1]]['level'] if node[0]=='land' else Decimal(1)
            total=Decimal(0);headroom=Decimal(0)
            for other in ns:
                if levels[other]<=levels[node]:continue
                rate=Decimal('.02') if node[0]==other[0]=='land' else Decimal('.01')
                amount=((levels[other]-levels[node])*rate).quantize(quant,rounding=ROUND_DOWN)
                amount=(amount*f).quantize(quant,rounding=ROUND_DOWN)
                if amount>=Decimal('.01'):
                    total+=amount;headroom=max(headroom,levels[other]-levels[node])
            result[node]=min(total,(headroom*f).quantize(quant,rounding=ROUND_DOWN))
        return result
    for _ in range(weeks):
        delta=rates(predicted);predicted={k:v+delta[k] for k,v in predicted.items()}
    mismatches=[(str(k),str(v),str(actual[k])) for k,v in predicted.items() if abs(actual[k]-v)>Decimal('.0002')]
    assert not mismatches,mismatches[:10]
    from isolation_wall_lakes import levels as lake_levels
    face_levels=lake_levels(topo,{('L' if kind=='land' else 'S')+str(sid):value for (kind,sid),value in actual.items()})
    active=set();coastal=0
    for pid,d in topo['provinces'].items():
        s=states[d['state']];mask=0
        if s['level']:
            for i,g in enumerate(d['groups']):
                if face_levels[g]>actual['land',d['state']]:mask|=1<<i
        present=('APDC_wall_p'+pid) in s['flags']
        assert present==bool(mask),(pid,present,mask)
        assert int(Decimal(s['v'].get('apdc_wall_pmask_'+pid,'0')))==mask,pid
        if mask:
            active.add(int(pid))
            coastal+=any(g[0]=='S' and mask&(1<<i) for i,g in enumerate(d['groups']))
    edges=[]
    facing_version=json.loads((wall.ASSETS/'runtime.json').read_text()).get('facing_version',0)
    reverse_count=0
    for e in topo['connections']:
        present=('APDC_wall_e'+str(e['id'])) in states[e['state']]['flags']
        expected=e['a'] in active and e['b'] in active
        if topo.get('frontier_connection_version'):
            sa,sb=(topo['provinces'][str(e[k])]['state'] for k in ('a','b'))
            def higher(source,sid):return face_levels[source]>actual['land',sid]
            expected=expected and any(higher(g,sa) and higher(h,sb) for g,h in e['frontier_terms'])
        assert present==expected,e['id']
        if facing_version:
            from isolation_wall_facing import choose_reverse
            reverse=choose_reverse(topo,e,face_levels) if expected else False
            assert (('APDC_wall_rev_e'+str(e['id'])) in states[e['state']]['flags'])==reverse,('Numbered face',e['id'])
            reverse_count+=reverse
        if expected:edges.append(e)
    protection=json.loads((profile/'user-file-protection.json').read_text())['user_files_before']
    changed=[p for p,h in protection.items() if hashlib.sha256(Path(p).read_bytes()).hexdigest()!=h]
    assert not changed,changed
    error=(profile/'logs/error.log').read_text('utf-8-sig',errors='replace')
    own=[line for line in error.splitlines() if re.search(r'APDC_wall|isolation_wall|APDC_Isolation|QA_wall|pdxmesh.shader',line)]
    assert not own,own[:5]
    result={'passed':True,'native_checks':len(passed),'failed':failed,'date':re.search(r'^date="([^"]+)"',text,re.M)[1],
            'save_sha256':hashlib.sha256(save.read_bytes()).hexdigest(),'natural_weekly_updates':weeks,
            'simultaneous_land_and_sea_model_matches':True,'states':len(states),'sea_regions':111,
            'all_pillar_masks_and_connections_match_saved_world':True,
            'candidate_pillars_checked':len(topo['provinces']),'candidate_connections_checked':len(topo['connections']),
            'saved_pillars':len(active),'saved_coastal_pillars':coastal,'saved_connections':len(edges),
            'saved_wall_tiles':sum(len(e['tiles']) for e in edges),'wall_related_errors':own,'user_files_unchanged':True}
    result['frontier_connection_version']=topo.get('frontier_connection_version',0)
    if facing_version:result.update(facing_version=facing_version,saved_numbered_faces_checked=len(edges),saved_reversed_faces=reverse_count)
    if topo.get('frontier_connection_version'):
        from isolation_wall_frontier import stats
        result['saved_frontier_graph']=stats(active,{(e['a'],e['b']) for e in edges})
    dump(wall.REPORT/'runtime-validation.json',result);print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--prepare',type=Path);p.add_argument('--verify',type=Path);a=p.parse_args()
    if a.prepare:prepare(a.prepare)
    elif a.verify:verify(a.verify)
    else:check()
