"""Continuous pollution-contact wall chains; preserve geometry and genuine rings."""
from pathlib import Path
import argparse,collections,hashlib,json,shutil,sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import isolation_wall as wall
import isolation_wall_geometry as geo
REPORT=ROOT/'docs/isolation-wall/20261123-frontier-connections'


def backup():return Path((ROOT/'tools/.isolation-wall-frontier-backup').read_text('utf8').strip())


def put(rel,data):
    path=Path(rel)
    if path.is_absolute():rel=path.relative_to(ROOT)
    else:rel=path;path=ROOT/rel
    data=data.encode('utf-8-sig' if path.suffix=='.yml' else 'utf8') if isinstance(data,str) else data
    if path.exists() and path.read_bytes()==data:return
    original=backup()/'original'/rel
    if path.exists() and not original.exists():original.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,original)
    manifest=backup()/'writes.json';d=json.loads(manifest.read_text()) if manifest.exists() else {}
    d[rel.as_posix()]={'before':hashlib.sha256(original.read_bytes()).hexdigest() if original.exists() else None,'after':hashlib.sha256(data).hexdigest()}
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data);manifest.write_text(json.dumps(d,indent=2)+'\n')


def apply():
    from strategic_regions import load_map,load_states,load_regions
    topo=json.loads((wall.ASSETS/'topology.json').read_text('utf8'))
    _,raster,*_=load_map();_,stateof=load_states();_,regionof=load_regions()
    geo.attach_frontier_contacts(topo,raster,stateof,regionof)
    put('tools/assets/isolation_wall/topology.json',json.dumps(topo,separators=(',',':')))
    wall.models(topo,put);wall.definitions(put)
    runtime=json.loads((wall.ASSETS/'runtime.json').read_text());runtime.update(version=max(2,runtime.get('version',0)),frontier_connection_version=1)
    put('tools/assets/isolation_wall/runtime.json',json.dumps(runtime,indent=2)+'\n')
    print('FRONTIER_INSTALLED',sum(bool(e['frontier_terms']) for e in topo['connections']))


def graph(topo,levels,walls):
    p=topo['provinces']
    active={int(pid) for pid,d in p.items() if walls.get(d['state'],0)>0 and any(levels[g]>levels['L'+str(d['state'])] for g in d['groups'])}
    old={(e['a'],e['b']) for e in topo['connections'] if e['a'] in active and e['b'] in active}
    new={(e['a'],e['b']) for e in topo['connections'] if (e['a'],e['b']) in old and any(levels[g]>levels['L'+str(p[str(e['a'])]['state'])] and levels[h]>levels['L'+str(p[str(e['b'])]['state'])] for g,h in e['frontier_terms'])}
    return active,old,new


def stats(active,edges):
    adj={p:set() for p in active}
    for p,q in edges:adj[p].add(q);adj[q].add(p)
    triangles=[(p,q,r) for p in sorted(adj) for q in sorted(adj[p]) if q>p for r in sorted(adj[p]&adj[q]) if r>q]
    unseen=set(active);components=0
    while unseen:
        components+=1;todo=[unseen.pop()]
        while todo:
            p=todo.pop()
            for q in adj[p]&unseen:unseen.remove(q);todo.append(q)
    return {'edges':len(edges),'triangles':triangles,'components':components,'isolated_pillars':sum(not x for x in adj.values()),'cycle_rank':len(edges)-len(active)+components}


def opening(topo):
    initial=json.loads((ROOT/'tools/assets/pollution/initial_states.json').read_text())
    sea=json.loads((ROOT/'tools/assets/pollution/sea/initial_seas.json').read_text())['sea_regions']
    levels={'L'+sid:float(d['level']) for sid,d in initial.items()};levels.update({'S'+sid:float(d['level']) for sid,d in sea.items()})
    from isolation_wall_lakes import levels as lake_levels
    levels=lake_levels(topo,levels)
    return graph(topo,levels,{int(s):level for s,level in topo['opening_states'].items()})


def synthetic_checks():
    import numpy as np
    # Three same-state provinces surrounded by a higher-pollution land region:
    # all three genuine outer-boundary continuations must survive.
    p={str(i):{'state':1,'groups':{'L2':[]}} for i in (1,2,3)}
    raster=np.array([[9,9,9,9],[9,1,1,9],[9,2,3,9],[9,9,9,9]])
    stateof={1:1,2:1,3:1,9:2};edges=[(1,2),(1,3),(2,3)]
    rings=geo.frontier_contacts(p,raster,stateof,{},edges)
    assert set(rings)==set(edges) and all(v==[('L2','L2')] for v in rings.values())
    # Two adjacent vertical defended strips face different, separated fronts.
    # Their shared internal A/B edge must not create a transverse connector.
    p={'1':{'state':1,'groups':{'L2':[]}},'2':{'state':1,'groups':{'L3':[]}}}
    raster=np.array([[8,8,8,8],[9,1,2,10],[9,1,2,10],[8,8,8,8]])
    assert not geo.frontier_contacts(p,raster,{8:1,9:2,10:3,1:1,2:1},{},[(1,2)])
    # A continuous front across two receiving states and two sea regions.
    p={'1':{'state':1,'groups':{'S90':[]}},'2':{'state':2,'groups':{'S91':[]}}}
    mixed=geo.frontier_contacts(p,np.array([[9,10],[1,2]]),{1:1,2:2},{9:90,10:91},[(1,2)])
    assert mixed[(1,2)]==[('S90','S91')]
    # A central province can legitimately appear on three boundary arms.
    p={str(i):{'state':1,'groups':{'L2':[]}} for i in (1,2,3,4)}
    branch=geo.frontier_contacts(p,np.array([[9,9,9,9,9],[9,2,1,3,9],[9,1,1,1,9],[9,4,1,1,9],[9,9,9,9,9]]),{1:1,2:1,3:1,4:1,9:2},{},[(1,2),(1,3),(1,4)])
    assert set(branch)=={(1,2),(1,3),(1,4)}
    p={str(i):{'state':1,'groups':{'L2':[]}} for i in (1,2)}
    seam=geo.frontier_contacts(p,np.array([[9,9,9,9],[2,8,8,1],[8,8,8,8]]),{1:1,2:1,8:1,9:2},{},[(1,2)])
    assert seam[(1,2)]==[('L2','L2')]
    assert not geo.frontier_contacts(p,np.array([[1,9],[9,2]]),{1:1,2:1,9:2},{},[(1,2)])
    return {'three_province_genuine_triangle_retained':True,'parallel_fronts_not_cross_connected':True,'cross_state_and_sea_source_transition_retained':True,'genuine_three_arm_branch_retained':True,'horizontal_world_seam_continuation_retained':True,'corner_only_contact_rejected':True}


def check():
    import isolation_wall_qa as qa
    topo=json.loads((wall.ASSETS/'topology.json').read_text());old=json.loads((backup()/'original/tools/assets/isolation_wall/topology.json').read_text())
    cleaned=json.loads(json.dumps(topo));cleaned.pop('frontier_connection_version')
    for e in cleaned['connections']:e.pop('frontier_terms')
    assert cleaned==old,'Only frontier predicates may change; no anchors, yaw, tile geometry or IDs.'
    protected=json.loads((backup()/'protected-sha256.json').read_text())
    changes=[(p,h) for p,h in protected.items() if hashlib.sha256((ROOT/p).read_bytes()).hexdigest()!=h]
    import isolation_wall_grounding as grounding
    import isolation_wall_facing as facing
    assert all(grounding.acknowledged_change(p,h) or facing.acknowledged_change(p,h) for p,h in changes),changes
    result=synthetic_checks();active,old_edges,new_edges=opening(topo)
    before,after=stats(active,old_edges),stats(active,new_edges)
    assert len(active)==224 and len(old_edges)==238 and len(new_edges)==211
    assert len(before['triangles'])==24 and len(after['triangles'])==0 and after['cycle_rank']>=1
    result.update(passed=True,pillars=len(active),before=before,after=after,all_geometry_and_ids_unchanged=True,protected_files=len(protected),cross_state_connections=sum(topo['provinces'][str(a)]['state']!=topo['provinces'][str(b)]['state'] for a,b in new_edges))
    REPORT.mkdir(parents=True,exist_ok=True);(REPORT/'frontier-static-validation.json').write_text(json.dumps(result,indent=2)+'\n')
    wall.REPORT=REPORT;qa.check();print(json.dumps(result))


def prepare(profile):
    import isolation_wall_qa as qa
    qa.prepare(profile)
    (profile/'mod/QA.mod').write_text('name="APDC Isolation Wall Frontier QA"\npath="'+(profile/'driver').as_posix()+'"\ndependencies={ "少女前线-APDC" }\n','utf8')
    topo=json.loads((wall.ASSETS/'topology.json').read_text());p=topo['provinces'];by_pair={(e['a'],e['b']):e for e in topo['connections']}
    active,old,new=opening(topo);removed=sorted(old-new);fake=by_pair[removed[0]]
    test=qa.expect('frontier_ready','has_global_flag = APDC_wall_frontier_ready_v1')
    for label,e,present in [('discard_cross_connector',fake,False),('retain_cross_state',next(by_pair[e] for e in sorted(new) if p[str(e[0])]['state']!=p[str(e[1])]['state']),True)]:
        term=f'{e["state"]} = {{ has_state_flag = APDC_wall_e{e["id"]} }}'
        test+=qa.expect(label,term if present else 'NOT = { '+term+' }')
    # Emulate cached all-neighbor flags/entities from a pre-frontier save.
    test+=f'{fake["state"]} = {{ set_state_flag = APDC_wall_e{fake["id"]} APDC_wall_create_e{fake["id"]} = yes }} clr_global_flag = APDC_wall_frontier_ready_v1 APDC_wall_daily = yes\n'
    test+=qa.expect('migrate_cached_false_edge',f'has_global_flag = APDC_wall_frontier_ready_v1 {fake["state"]} = {{ NOT = {{ has_state_flag = APDC_wall_e{fake["id"]} }} }}')
    for pid in (fake['a'],fake['b']):test+=qa.expect('retain_pillar_'+str(pid),f'{p[str(pid)]["state"]} = {{ has_state_flag = APDC_wall_p{pid} }}')
    # Real 3-pillar ring across land/land/sea contacts; no triangle-size rule.
    ring=[by_pair[e] for e in ((993,4100),(993,7016),(4100,7016))]
    for sid in (1240,282,1019):test+=f'{sid} = {{ set_variable = {{ QA_frontier_old = APDC_pollution }} set_variable = {{ APDC_pollution = {10 if sid==1240 else 100} }} }}\n'
    test+='set_variable = { global.QA_frontier_sea_old = global.APDC_sea_pollution^90 } set_variable = { global.APDC_sea_pollution^90 = 100 } APDC_wall_models_refresh_all = yes\n'
    for e in ring:test+=qa.expect('genuine_triangle_'+str(e['id']),f'{e["state"]} = {{ has_state_flag = APDC_wall_e{e["id"]} }}')
    sea_edge=ring[2];test+='set_variable = { global.APDC_sea_pollution^90 = 0 } APDC_wall_models_refresh_all = yes\n'
    test+=qa.expect('dynamic_sea_contact_off',f'{sea_edge["state"]} = {{ NOT = {{ has_state_flag = APDC_wall_e{sea_edge["id"]} }} }}')
    test+='set_variable = { global.APDC_sea_pollution^90 = 100 } APDC_wall_models_refresh_all = yes\n'
    test+=qa.expect('dynamic_sea_contact_returns',f'{sea_edge["state"]} = {{ has_state_flag = APDC_wall_e{sea_edge["id"]} }}')
    for sid in (1240,282,1019):test+=f'{sid} = {{ set_variable = {{ APDC_pollution = QA_frontier_old }} }}\n'
    test+='set_variable = { global.APDC_sea_pollution^90 = global.QA_frontier_sea_old } every_state = { APDC_pollution_preview = yes } APDC_wall_models_refresh_all = yes\n'
    event=profile/'driver/events/QA_wall.txt';s=event.read_text();assert s.count('log = "QA_WALL DONE"')==1
    event.write_text(s.replace('log = "QA_WALL DONE"',test+'log = "QA_WALL DONE"'),'utf8')
    print('FRONTIER_NATIVE_CHECKS',event.read_text().count('QA_WALL PASS '))


def verify(profile):
    import isolation_wall_qa as qa
    wall.REPORT=REPORT;qa.verify(profile)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--apply',action='store_true');p.add_argument('--prepare',type=Path);p.add_argument('--verify',type=Path);a=p.parse_args()
    if a.apply:apply()
    elif a.prepare:prepare(a.prepare)
    elif a.verify:verify(a.verify)
    else:check()
