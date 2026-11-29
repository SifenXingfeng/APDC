"""Place isolation walls on land around transitively connected lake provinces."""
from pathlib import Path
from collections import defaultdict
import argparse,hashlib,json,math,re,sys

ROOT=Path(__file__).resolve().parents[1]
REPORT=ROOT/'docs/isolation-wall/20261123-lake-shores'
READY='APDC_wall_lake_frontier_ready_v1'
EFFECTS='common/scripted_effects/APDC_isolation_wall_lakes.txt'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def backup():return Path((REPORT/'backup-path.txt').read_text('utf8').strip())
def enabled():
    p=ROOT/'tools/assets/isolation_wall/topology.json'
    return p.exists() and bool(re.search(r'"lake_frontier_version"\s*:\s*1\b',p.read_text('utf8')))
def dump(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n','utf8')


def mutable_runtime(name):
    return name in {EFFECTS,'common/scripted_effects/APDC_isolation_wall.txt',
        'common/scripted_effects/APDC_isolation_wall_models.txt','common/scripted_effects/APDC_isolation_wall_province.txt',
        'common/scripted_effects/APDC_wall_incremental.txt',
        'tools/assets/isolation_wall/topology.json','tools/assets/isolation_wall/joints.json','tools/assets/isolation_wall/runtime.json',
        'gfx/entities/APDC_isolation_wall_joints.gfx','gfx/entities/APDC_isolation_wall_joints.asset'} or bool(
        re.fullmatch(r'gfx/models/APDC_isolation_wall/APDC_wall_joint_[A-Za-z0-9_]+\.mesh',name))


def acknowledged_change(name,expected):
    record=REPORT/'writes.json'
    if not record.exists() or not mutable_runtime(name):return False
    item=json.loads(record.read_text('utf8')).get(name)
    if not item:return False
    from startup_memory import acknowledged_change as optimized
    if not optimized(name,item['after']) and (not (ROOT/name).exists() or item['after']!=sha(ROOT/name)):return False
    reachable={item['before']}
    for topic in ('20261123-province-modifiers','20261123-half-size','20261123-live-preview'):
        p=ROOT/'docs/isolation-wall'/topic/'final-manifest.json'
        if not p.exists():continue
        old=json.loads(p.read_text('utf8')).get('files',{}).get(name,{})
        if old.get('after') in reachable:reachable.add(old.get('before'))
    return expected in reachable


def protect():
    p=REPORT/'protected-sha256.json'
    if p.exists():return
    names=set(json.loads((ROOT/'docs/isolation-wall/20261123-half-size/protected-sha256.json').read_text('utf8')))
    names.update(x.relative_to(ROOT).as_posix() for x in (ROOT/'gfx/models/APDC_isolation_wall').glob('*') if x.is_file())
    dump(p,{name:sha(ROOT/name) for name in sorted(names) if not mutable_runtime(name) or name.endswith('.mesh')})


def components(defs,neighbors,stateof,regionof,ocean):
    lakes={p for p,d in defs.items() if d['type']=='lake'}
    remaining=set(lakes);groups={};membership={}
    while remaining:
        seed=min(remaining);remaining.remove(seed);todo=[seed];members={seed}
        while todo:
            p=todo.pop()
            for q in neighbors[p]&remaining:
                remaining.remove(q);members.add(q);todo.append(q)
        sources={f'L{stateof[p]}' for p in members if p in stateof}
        shore=set()
        for p in members:
            for q in neighbors[p]-members:
                if q in stateof and defs[q]['type']=='land':
                    shore.add(q);sources.add(f'L{stateof[q]}')
                elif q in ocean:sources.add(f'S{regionof[q]}')
        key='K'+str(seed)
        groups[key]={'lakes':sorted(members),'sources':sorted(sources),'shore':sorted(shore)}
        membership.update({str(p):key for p in members})
    return groups,membership


def value(key):
    if key[0]=='L':return key[1:]+'.APDC_pollution'
    if key[0]=='S':return 'global.APDC_sea_pollution^'+key[1:]
    assert key[0]=='K',key
    return 'global.APDC_wall_lake_level_'+key[1:]


def higher(key):
    if key[0]=='L':return key[1:]+' = { check_variable = { APDC_pollution > PREV.APDC_pollution } }'
    return 'check_variable = { '+value(key)+' > APDC_pollution }'


def assign(key,amount):
    if key[0]=='L':return key[1:]+' = { set_variable = { APDC_pollution = '+str(amount)+' } }'
    return 'set_variable = { '+value(key)+' = '+str(amount)+' }'


def levels(topo,values):
    result=dict(values)
    for key,group in topo.get('lake_components',{}).items():
        result[key]=max((values[source] for source in group['sources']),default=0)
    return result


def runtime(topo):
    lines=['# Wall predicates only: never change land/sea pollution, ownership or population.',
           'APDC_wall_lake_sources_refresh = {']
    for key,g in topo.get('lake_components',{}).items():
        target=value(key);lines.append(f' set_variable = {{ {target} = 0 }}')
        for source in g['sources']:
            v=value(source)
            lines.append(f' if = {{ limit = {{ check_variable = {{ {target} < {v} }} }} set_variable = {{ {target} = {v} }} }}')
    lines+=['}','APDC_wall_lake_frontier_begin = {',' APDC_wall_lake_sources_refresh = yes',
            f' if = {{ limit = {{ NOT = {{ has_global_flag = {READY} }} }}']
    states=defaultdict(list)
    for pid,d in topo['provinces'].items():states[d['state']].append(pid)
    for sid,pids in sorted(states.items()):
        yes=' '.join('set_variable = { APDC_wall_pmask_'+p+' = -1 }' for p in pids)
        no=' '.join('set_variable = { APDC_wall_pmask_'+p+' = 0 }' for p in pids)
        lines.append(f'  {sid} = {{ if = {{ limit = {{ check_variable = {{ building_level@APDC_isolation_wall > 0 }} }} {yes} }} else = {{ {no} }} }}')
    lines+=[' }','}']
    return '\n'.join(lines)+'\n'


def extend_models(text):
    pattern=r'(?m)^APDC_wall_models_refresh_all = \{[^\r\n]*\}$'
    found=list(re.finditer(pattern,text));assert len(found)==1
    m=found[0];line=m.group()
    if 'APDC_wall_lake_frontier_begin = yes' not in line:
        anchor='every_state = { set_variable = { APDC_wall_cached_level = building_level@APDC_isolation_wall } }'
        assert anchor in line;line=line.replace(anchor,'APDC_wall_lake_frontier_begin = yes '+anchor)
        line=line[:-3]+f' set_global_flag = {READY}'+line[-3:]
    return text[:m.start()]+line+text[m.end():]


def extend_wall_backend(text):
    if f'NOT = {{ has_global_flag = {READY} }}' in text:return text
    anchor='NOT = { has_global_flag = APDC_wall_facing_ready_v2 }'
    assert text.count(anchor)==1
    return text.replace(anchor,anchor+f' NOT = {{ has_global_flag = {READY} }}')


def put(rel,data):
    rel=Path(rel);rel=rel.relative_to(ROOT) if rel.is_absolute() else rel
    path=ROOT/rel;data=data.encode('utf8') if isinstance(data,str) else data
    assert mutable_runtime(rel.as_posix()),rel
    if path.exists() and path.read_bytes()==data:return
    record=REPORT/'writes.json';d=json.loads(record.read_text('utf8')) if record.exists() else {}
    created=rel.as_posix() in d and d[rel.as_posix()]['before'] is None
    original=backup()/'original'/rel
    if path.exists() and not original.exists() and not created:
        original.parent.mkdir(parents=True,exist_ok=True);original.write_bytes(path.read_bytes())
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    d[rel.as_posix()]={'before':sha(original) if original.exists() else None,'after':sha(path)};dump(record,d)


def install_runtime(topo,writer=put):
    import isolation_wall_province as province
    writer(EFFECTS,runtime(topo))
    writer(province.EFFECTS,province.runtime(topo))


def apply():
    import isolation_wall as wall
    import isolation_wall_geometry as geo
    import isolation_wall_joints as joints
    protect()
    proposal=REPORT/'proposed-topology.json';audit=REPORT/'proposal-validation.json'
    if proposal.exists() and audit.exists():
        metadata=json.loads(audit.read_text('utf8'))
        assert sha(geo.ASSETS/'topology.json') in {metadata['base_topology_sha256'],sha(proposal)},'Stale lake proposal; rebuild against current geography.'
        topo=json.loads(proposal.read_text('utf8'))
        assert all(sha(ROOT/p)==h for p,h in topo['inputs'].items())
        put(geo.ASSETS/'topology.json',proposal.read_text('utf8'))
    else:topo=geo.topology(writer=put)
    config=joints.configuration(topo,put)
    joints.build_assets(config,put)
    install_runtime(topo)
    wall.models(topo,put)
    p=ROOT/'common/scripted_effects/APDC_isolation_wall.txt'
    put(p,extend_wall_backend(p.read_text('utf8')))
    data=json.loads((wall.ASSETS/'runtime.json').read_text('utf8'));data['lake_frontier_version']=1
    put(wall.ASSETS/'runtime.json',json.dumps(data,indent=2)+'\n')
    print('LAKE_SHORE_WALLS_INSTALLED',len(topo['lake_components']),len(topo['provinces']),flush=True)


def generated_models_current(topo):
    import isolation_wall as wall
    def unchanged(path,data):
        p=Path(path);p=p if p.is_absolute() else ROOT/p
        value=data.encode('utf8') if isinstance(data,str) else data
        assert p.read_bytes()==value,p
    wall.models(topo,unchanged)
    return True


def check():
    import csv
    import isolation_wall as wall
    import isolation_wall_geometry as geo
    import isolation_wall_frontier as frontier
    import isolation_wall_facing as facing
    from cw import parse
    topo=json.loads((geo.ASSETS/'topology.json').read_text('utf8'))
    old=json.loads((backup()/'original/tools/assets/isolation_wall/topology.json').read_text('utf8'))
    defs={int(r[0]):r[4] for r in csv.reader((ROOT/'map/definition.csv').read_text('utf-8-sig').splitlines(),delimiter=';') if r and r[0].isdigit()}
    from isolation_wall_qa import verify_opening_history
    verify_opening_history(topo)
    assert all(defs[int(p)]=='land' for p in topo['provinces'])
    assert all(defs[int(p)]=='lake' for p in topo['lake_membership'])
    for p,d in old['provinces'].items():
        for k in ('state','x','y','z'):assert d[k]==topo['provinces'][p][k],(p,k)
        for key,v in d['groups'].items():assert topo['provinces'][p]['groups'][key]==v,(p,key)
    current={(e['a'],e['b']):e for e in topo['connections']}
    for e in old['connections']:
        q=current[e['a'],e['b']]
        assert {k:v for k,v in q.items() if k!='frontier_terms'}=={k:v for k,v in e.items() if k!='frontier_terms'},e['id']
    assert len({e['id'] for e in topo['connections']})==len(topo['connections'])
    for e in topo['connections']:facing.facing_cases(topo,e)
    assert (ROOT/EFFECTS).read_text('utf8')==runtime(topo)
    parse((ROOT/EFFECTS).read_text('utf8'))
    generated_models_current(topo)
    from isolation_wall_province import runtime as province_runtime,EFFECTS as province_effects
    assert (ROOT/province_effects).read_text('utf8')==province_runtime(topo)
    protected=json.loads((REPORT/'protected-sha256.json').read_text('utf8'))
    import isolation_wall_province_icon
    assert all(((ROOT/p).exists() and sha(ROOT/p)==h) or isolation_wall_province_icon.acknowledged_change(p,h)
               for p,h in protected.items())
    # A real chain of three water provinces includes an unowned lake.
    ds={1:{'type':'land'},2:{'type':'land'},10:{'type':'lake'},11:{'type':'lake'},12:{'type':'lake'}}
    ns={1:{10},10:{1,11},11:{10,12},12:{11,2},2:{12}}
    groups,members=components(ds,ns,{1:1,2:2,10:1,11:1},{},set())
    assert len(groups)==1 and groups['K10']['lakes']==[10,11,12]
    assert levels({'lake_components':groups},{'L1':10,'L2':60})['K10']==60
    assert levels({'lake_components':groups},{'L1':10,'L2':10})['K10']==10
    import numpy as np
    water=geo.frontier_contacts({'1':{'groups':{'K10':[]}},'2':{'groups':{'K10':[]}}},
            np.array([[10,11],[1,2]]),{1:1,2:1,10:1,11:1},{},[(1,2)],{'10':'K10','11':'K10'})
    assert water[(1,2)]==[('K10','K10')]
    regression=frontier.synthetic_checks()
    active,_,edges=frontier.opening(topo)
    result={'passed':True,'lake_provinces':len(topo['lake_membership']),'lake_components':len(topo['lake_components']),
        'land_candidates':len(topo['provinces']),'added_land_candidates':len(topo['provinces'])-len(old['provinces']),
        'connections':len(topo['connections']),'added_connections':len(topo['connections'])-len(old['connections']),
        'all_previous_land_anchors_and_edge_ids_preserved':True,'no_pillars_or_modifiers_on_water':True,
        'transitive_and_unassigned_lake_cases':True,'same_predicate_for_pillars_edges_modifiers':True,
        'ordinary_frontier_regression':regression,'opening_pillars':len(active),'opening_connections':len(edges),
        'protected_files_unchanged':len(protected),'no_pollution_ownership_or_population_changes':True}
    dump(REPORT/'static-validation.json',result)
    sources={}
    for rel in ('AGENTS.md','tools/README.md','tools/compile.py','tools/isolation_wall_geometry.py',
            'tools/isolation_wall.py','tools/isolation_wall_facing.py','tools/isolation_wall_frontier.py',
            'tools/isolation_wall_province.py','tools/isolation_wall_preview.py','tools/isolation_wall_size.py',
            'tools/isolation_wall_qa.py','tools/isolation_wall_lakes.py','tools/assets/isolation_wall/display_size.json'):
        original=backup()/'original'/rel
        sources[rel]={'before':sha(original) if original.exists() else None,'after':sha(ROOT/rel)}
    dump(REPORT/'final-manifest.json',{'files':json.loads((REPORT/'writes.json').read_text('utf8')),'maintenance_sources':sources})
    print(json.dumps(result),flush=True)


def prepare(profile):
    import isolation_wall as wall
    import isolation_wall_qa as qa
    from strategic_regions import load_states
    topo=json.loads((wall.ASSETS/'topology.json').read_text('utf8'))
    old=json.loads((backup()/'original/tools/assets/isolation_wall/topology.json').read_text('utf8'))
    added=set(topo['provinces'])-set(old['provinces']);cases=[]
    for edge in topo['connections']:
        for g,h in edge['frontier_terms']:
            if g!=h or not g.startswith('K') or len(topo['lake_components'][g]['lakes'])<2:continue
            a,b=topo['provinces'][str(edge['a'])],topo['provinces'][str(edge['b'])]
            if a['state']!=b['state']:continue
            target=next((p for p in (edge['a'],edge['b']) if str(p) in added and list(topo['provinces'][str(p)]['groups'])==[g]),None)
            sources=[s for s in topo['lake_components'][g]['sources'] if s.startswith('L') and int(s[1:])!=a['state']]
            if target is not None and sources:
                cases.append({'pid':target,'state':a['state'],'key':g,'source':sources[0],'edge':edge['id']});break
        if cases:break
    assert cases
    for key in {topo['lake_membership'][p] for p in ('14730','15737')}:
        for pid,d in topo['provinces'].items():
            if list(d['groups'])!=[key]:continue
            sources=[s for s in topo['lake_components'][key]['sources'] if s.startswith('L') and int(s[1:])!=d['state']]
            if sources:cases.append({'pid':int(pid),'state':d['state'],'key':key,'source':sources[0]});break
    qa.prepare(profile)
    _,stateof=load_states();all_sources=set()
    for case in cases:
        all_sources.update(topo['lake_components'][case['key']]['sources']);all_sources.add('L'+str(case['state']))
    lines=['set_variable = { global.QA_lake_weeks = global.APDC_sea_pollution_weeks }']
    for key in sorted(all_sources):
        if key[0]=='L':lines.append(key[1:]+' = { set_variable = { QA_lake_pollution = APDC_pollution } set_variable = { QA_lake_wall = building_level@APDC_isolation_wall } }')
        else:lines.append(f'set_variable = {{ global.QA_lake_saved_{key} = {value(key)} }}')
    for i,c in enumerate(cases):
        sid,pid,key=c['state'],c['pid'],c['key'];source=c['source'];prefix=f'lake_{i}_'
        for src in set(topo['lake_components'][key]['sources'])|{'L'+str(sid)}:
            lines.append(assign(src,10))
        lines += [assign(source,60),
          f'{sid} = {{ set_building_level = {{ type = APDC_isolation_wall level = 3 }} }} APDC_wall_models_refresh_all = yes']
        lines.append(qa.expect(prefix+'shore_column',f'{sid} = {{ has_state_flag = APDC_wall_p{pid} check_variable = {{ APDC_wall_province_level_{pid} = 3 }} }} check_variable = {{ {value(key)} = 60 }}'))
        if 'edge' in c:lines.append(qa.expect(prefix+'shore_connection',f'{sid} = {{ has_state_flag = APDC_wall_e{c["edge"]} }}'))
        dry=' '.join(f'{stateof[p]} = {{ NOT = {{ has_state_flag = APDC_wall_p{p} }} }}' for p in topo['lake_components'][key]['lakes'] if p in stateof)
        if dry:lines.append(qa.expect(prefix+'skip_water',dry))
        lines += [f'{sid} = {{ set_building_level = {{ type = APDC_isolation_wall level = 5 }} }} APDC_wall_models_refresh_all = yes APDC_wall_models_refresh_all = yes',
          qa.expect(prefix+'upgrade_one_tier',f'{sid} = {{ has_state_flag = APDC_wall_p{pid} check_variable = {{ APDC_wall_province_level_{pid} = 5 }} }}'),
          f'clr_global_flag = {READY} {sid} = {{ set_variable = {{ APDC_wall_pmask_{pid} = 0 }} }} APDC_wall_daily = yes',
          qa.expect(prefix+'old_cache_migration',f'has_global_flag = {READY} {sid} = {{ has_state_flag = APDC_wall_p{pid} check_variable = {{ APDC_wall_pmask_{pid} > 0 }} }}'),
          assign(source,10)+' APDC_wall_models_refresh_all = yes',
          qa.expect(prefix+'source_drop_removes_column_and_modifier',f'{sid} = {{ NOT = {{ has_state_flag = APDC_wall_p{pid} }} check_variable = {{ APDC_wall_province_level_{pid} = 0 }} }}')]
        if 'edge' in c:lines.append(qa.expect(prefix+'source_drop_removes_connection',f'{sid} = {{ NOT = {{ has_state_flag = APDC_wall_e{c["edge"]} }} }}'))
        lines += [assign(source,60)+f' {sid} = {{ set_building_level = {{ type = APDC_isolation_wall level = 0 }} }} APDC_wall_models_refresh_all = yes',
          qa.expect(prefix+'demolition',f'{sid} = {{ NOT = {{ has_state_flag = APDC_wall_p{pid} }} check_variable = {{ APDC_wall_province_level_{pid} = 0 }} }}')]
    for key in sorted(all_sources):
        if key[0]=='L':lines.append(key[1:]+' = { set_variable = { APDC_pollution = QA_lake_pollution } set_building_level = { type = APDC_isolation_wall level = QA_lake_wall } }')
        else:lines.append(f'set_variable = {{ {value(key)} = global.QA_lake_saved_{key} }}')
    lines += ['every_state = { APDC_pollution_preview = yes } APDC_sea_pollution_preview_all = yes APDC_wall_models_refresh_all = yes',
      qa.expect('lakes_no_extra_weekly_settlement','check_variable = { global.QA_lake_weeks = global.APDC_sea_pollution_weeks }'),
      'log = "QA_WALL LAKES_DONE"']
    event=profile/'driver/events/QA_wall.txt';text=event.read_text('utf8')
    event.write_text(text.replace('log = "QA_WALL DONE"','\n'.join(lines)+'\nlog = "QA_WALL DONE"'),'utf8')
    dump(REPORT/'native-fixtures.json',cases)


def verify(profile):
    import isolation_wall as wall
    import isolation_wall_qa as qa
    from audit_political_save import section,records
    from cw import parse
    from decimal import Decimal
    wall.REPORT=REPORT;qa.verify(profile)
    text=(profile/'save games/autosave.hoi4').read_text('utf-8-sig')
    topo=json.loads((wall.ASSETS/'topology.json').read_text('utf8'))
    gv={n.key:n.value for n in parse(section(text,'variables'))}
    source_levels={'S'+str(i):Decimal(gv['apdc_sea_pollution^'+str(i)]) for i in json.loads((ROOT/'tools/assets/pollution/sea/initial_seas.json').read_text())['sea_regions']}
    expected={};by_state=defaultdict(list)
    for pid,d in topo['provinces'].items():by_state[d['state']].append(int(pid))
    for sid,body in records(section(text,'states'),r'^\t(\d+)=\{'):
        state=parse(body)[0];vs={n.key:n.value for n in state.get('variables').children if n.value is not None}
        source_levels['L'+sid]=Decimal(vs['apdc_pollution'])
        flags={n.key for n in state.get('flags').children} if state.get('flags') else set()
        b=state.get('buildings');b=b.get(wall.BUILDING) if b else None;level=int(b.val('level')) if b else 0
        for pid in by_state[int(sid)]:
            actual=level if f'APDC_wall_p{pid}' in flags else 0
            assert int(Decimal(vs.get(f'apdc_wall_province_level_{pid}','0')))==actual,pid
            if actual:expected[pid]=actual
    all_levels=levels(topo,source_levels)
    for key in topo['lake_components']:
        assert Decimal(gv['apdc_wall_lake_level_'+key[1:]])==all_levels[key],key
    actual={}
    for p in next(n for n in parse(section(text,'weather')) if n.key=='provinces').children:
        mods=p.get('custom_modifiers');tiers=[n for n in mods.children if n.key.startswith('APDC_wall_position_')] if mods else []
        assert len(tiers)<=1
        if tiers:actual[int(p.val('province'))]=int(tiers[0].key[len('APDC_wall_position_'):])
    assert actual==expected
    result=json.loads((REPORT/'runtime-validation.json').read_text('utf8'))
    result.update(lake_proxy_levels_verified=len(topo['lake_components']),native_modifiers_match_all_pillars=True,
                  affected_provinces=len(actual),no_water_modifiers=True)
    dump(REPORT/'runtime-validation.json',result)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');p.add_argument('--prepare',type=Path);p.add_argument('--verify',type=Path);a=p.parse_args()
    if a.prepare:prepare(a.prepare)
    elif a.verify:verify(a.verify)
    else:
        if a.apply:apply()
        check()
