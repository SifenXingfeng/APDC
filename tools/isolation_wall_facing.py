"""Face the wall's numbered surface toward its active higher-pollution side."""
from pathlib import Path
import argparse,collections,hashlib,json,math,re,shutil,sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import isolation_wall as wall
import isolation_wall_geometry as geo
REPORT=ROOT/'docs/isolation-wall/20261123-facing'


def backup():return Path((ROOT/'tools/.isolation-wall-facing-backup').read_text().strip())


def put(rel,data):
    p=Path(rel)
    if p.is_absolute():rel=p.relative_to(ROOT)
    else:rel=p;p=ROOT/rel
    data=data.encode('utf-8-sig' if p.suffix=='.yml' else 'utf8') if isinstance(data,str) else data
    if p.exists() and p.read_bytes()==data:return
    manifest=backup()/'writes.json';d=json.loads(manifest.read_text()) if manifest.exists() else {}
    old=backup()/'original'/rel
    created=rel.as_posix() in d and d[rel.as_posix()]['before'] is None
    if p.exists() and not old.exists() and not created:old.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,old)
    d[rel.as_posix()]={'before':hashlib.sha256(old.read_bytes()).hexdigest() if old.exists() else None,'after':hashlib.sha256(data).hexdigest()}
    p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);manifest.write_text(json.dumps(d,indent=2)+'\n')


def acknowledged_change(rel,before):
    marker=ROOT/'tools/.isolation-wall-facing-backup'
    allowed=rel in ('gfx/entities/APDC_isolation_wall.gfx','gfx/entities/APDC_isolation_wall.asset') or (rel.startswith('gfx/models/APDC_isolation_wall/') and rel.endswith('.mesh'))
    if not marker.exists() or not allowed:return False
    m=backup()/'writes.json'
    if not m.exists():return False
    value=json.loads(m.read_text()).get(rel,{})
    return value.get('before')==before and value.get('after')==hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()


def facing_cases(topo,edge):
    """Source front is Blender -Y, exported to native -Z.

    At native yaw theta local -Z points (sin(theta), -cos(theta)). Project
    the two receivers' actual qualifying-source vectors onto that normal.
    Only sources belonging to a real frontier-continuation term are used.
    """
    normal=(math.sin(edge['rotation']),-math.cos(edge['rotation']));out=[]
    for g,h in edge['frontier_terms']:
        vectors=[v for pid,key in ((edge['a'],g),(edge['b'],h)) for v in topo['provinces'][str(pid)]['groups'][key]]
        score=sum(x*normal[0]+z*normal[1] for x,z,pid in vectors)
        assert abs(score)>1e-7,('Wall source has no unambiguous perpendicular side',edge['id'],g,h)
        out.append({'g':g,'h':h,'reverse':score<0,'score':score})
    # Equal pollution levels have a stable geometric tie-break, never ID order
    # or refresh order. Different levels select the more polluted active side.
    return sorted(out,key=lambda c:(-abs(c['score']),c['g'],c['h']))


def rotation(edge,reverse):
    return (edge['rotation']+math.pi+math.pi)%(2*math.pi)-math.pi if reverse else edge['rotation']


def choose_reverse(topo,edge,levels):
    sa,sb=(topo['provinces'][str(edge[k])]['state'] for k in ('a','b'))
    eligible=[c for c in facing_cases(topo,edge) if levels[c['g']]>levels['L'+str(sa)] and levels[c['h']]>levels['L'+str(sb)]]
    return max(eligible,key=lambda c:max(levels[c['g']],levels[c['h']]))['reverse'] if eligible else False


def selection_code(topo,edge):
    cases=facing_cases(topo,edge);directions={c['reverse'] for c in cases}
    if len(directions)<=1:return 'set_temp_variable = { APDC_wall_wanted_reverse = '+str(int(next(iter(directions),False)))+' }'
    sa,sb=(topo['provinces'][str(edge[k])]['state'] for k in ('a','b'))
    from isolation_wall_lakes import higher as source_higher,value
    def higher(sid,g):
        condition=source_higher(g)
        return f'{sid} = {{ {condition} }}'
    body=['set_temp_variable = { APDC_wall_wanted_reverse = 0 } set_temp_variable = { APDC_wall_best_face_level = -1 }']
    for c in cases:
        g,h=c['g'],c['h'];a,b=value(g),value(h)
        body.append(f'''if = {{ limit = {{ {higher(sa,g)} {higher(sb,h)} }}
 set_temp_variable = {{ APDC_wall_candidate_face_level = {a} }}
 if = {{ limit = {{ check_variable = {{ APDC_wall_candidate_face_level < {b} }} }} set_temp_variable = {{ APDC_wall_candidate_face_level = {b} }} }}
 if = {{ limit = {{ check_variable = {{ APDC_wall_candidate_face_level > APDC_wall_best_face_level }} }}
  set_temp_variable = {{ APDC_wall_best_face_level = APDC_wall_candidate_face_level }}
  set_temp_variable = {{ APDC_wall_wanted_reverse = {int(c['reverse'])} }}
 }}
}}''')
    return '\n'.join(body)


def apply():
    topo=json.loads((wall.ASSETS/'topology.json').read_text())
    runtime=json.loads((wall.ASSETS/'runtime.json').read_text())
    convert=runtime.get('handedness_version')!=1
    def assets(rel,data):
        p=ROOT/rel
        if str(rel).replace('\\','/').startswith('gfx/models/') and p.exists() and not (convert and p.suffix=='.mesh'):
            assert p.read_bytes()==data,('Existing artwork would change',rel)
            return
        put(rel,data)
    geo.native_assets(topo,assets,missing_only=not convert)
    wall.definitions(put);wall.models(topo,put)
    runtime.update(version=max(4,runtime.get('version',0)),facing_version=2,handedness_version=1)
    put('tools/assets/isolation_wall/runtime.json',json.dumps(runtime,indent=2)+'\n');print('WALL_NUMBERED_FACING_INSTALLED')


def check():
    topo=json.loads((wall.ASSETS/'topology.json').read_text());protected=json.loads((backup()/'protected-sha256.json').read_text())
    for p,h in protected.items():
        if not (p.startswith('gfx/models/APDC_isolation_wall/') and p.endswith('.mesh')):
            assert hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h,p
    converted=check_handedness()
    from isolation_wall_frontier import opening
    from sea_diffusion import config
    land=json.loads((ROOT/'tools/assets/pollution/initial_states.json').read_text());levels={'L'+s:d['level'] for s,d in land.items()};levels.update({'S'+s:d['level'] for s,d in config().items()})
    active,old,edges=opening(topo);counts=collections.Counter();worst=0.;variants=0
    pillar_cases=0
    for p in topo['provinces'].values():
        groups=list(p['groups'].values())
        for mask,angle in p['angles'].items():
            direction=[v for i,group in enumerate(groups) if int(mask)&(1<<i) for v in group]
            dx=sum(v[0] for v in direction);dz=sum(v[1] for v in direction)
            theta=rotation({'rotation':angle},True)
            assert math.sin(theta)*dx-math.cos(theta)*dz>0
            pillar_cases+=1
    for e in topo['connections']:
        cases=facing_cases(topo,e);counts['two_possible_sides' if len({c['reverse'] for c in cases})>1 else 'one_possible_side']+=bool(cases)
        if (e['a'],e['b']) in edges:
            reverse=choose_reverse(topo,e,levels);counts['opening_reversed' if reverse else 'opening_forward']+=1
            eligible=[c for c in cases if levels[c['g']]>levels['L'+str(topo['provinces'][str(e['a'])]['state'])] and levels[c['h']]>levels['L'+str(topo['provinces'][str(e['b'])]['state'])]]
            best=max(eligible,key=lambda c:max(levels[c['g']],levels[c['h']]))
            assert best['score']*(-1 if reverse else 1)>0
        for t in e['tiles']:
            for reverse in (False,True):
                p=geo.grounded_tile(e,t,topo['width'],reverse=reverse);angle=rotation(e,reverse);k=(-1 if reverse else 1)*t['slope']*.1/geo.LENGTH
                shift=geo.LENGTH*(1-t['fraction'])/2
                assert abs(p['offset']-k*shift-geo.FOOT_OFFSET)<1e-9
                # Visible local range is centered on the same actor, so turning
                # 180 degrees swaps the two endpoints without moving either.
                length=geo.LENGTH*t['fraction'];new={(round(p['x']+math.cos(angle)*s*length/2,4),round(p['z']+math.sin(angle)*s*length/2,4)) for s in (-1,1)}
                base=geo.grounded_tile(e,t,topo['width']);expected={(round(base['x']+math.cos(e['rotation'])*s*length/2,4),round(base['z']+math.sin(e['rotation'])*s*length/2,4)) for s in (-1,1)}
                assert new==expected,(e['id'],t['id'],reverse)
                variants+=1
    slopes=set(topo['slopes'])|{-x for x in topo['slopes']}
    assert all((ROOT/'gfx/models/APDC_isolation_wall'/('APDC_wall_tile_'+geo.slope_name(x)+'.mesh')).exists() for x in slopes)
    result={'passed':True,'numbered_front_native_axis':'-Z','opening_faces':dict(counts),'render_variants_checked':variants,
            'opposite_slope_variants':len(slopes),'pillar_direction_cases_checked':pillar_cases,'handedness_only_mesh_conversions':converted,'source_art_textures_and_topology_preserved':True,'protected_files':len(protected),'horizontal_endpoints_and_grounding_preserved':True}
    REPORT.mkdir(parents=True,exist_ok=True);(REPORT/'facing-static-validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


def check_handedness():
    import numpy as np
    from pollution_clouds import pdx
    reader=pdx();before=json.loads((backup()/'before-handedness-sha256.json').read_text())
    for rel,h in before.items():
        old=backup()/'before_handedness'/Path(rel).name
        assert hashlib.sha256(old.read_bytes()).hexdigest()==h
        current=ROOT/'gfx/models/APDC_isolation_wall'/Path(rel).name
        a=list(reader.read_meshfile(str(old)).iter('mesh'));b=list(reader.read_meshfile(str(current)).iter('mesh'))
        assert len(a)==len(b)
        for x,y in zip(a,b):
            for key,width,sign in [('p',3,[1,1,-1]),('n',3,[1,1,-1]),('ta',4,[1,1,-1,-1])]:
                av=np.array(x.attrib[key]).reshape(-1,width);bv=np.array(y.attrib[key]).reshape(-1,width)
                assert np.allclose(bv,av*np.array(sign),atol=1e-6),(rel,key)
            assert x.attrib['u0']==y.attrib['u0'],rel
            assert np.array_equal(np.array(x.attrib['tri']).reshape(-1,3)[:,[0,2,1]].ravel(),y.attrib['tri']),rel
    return len(before)


def prepare(profile):
    import isolation_wall_frontier as frontier
    import isolation_wall_qa as qa
    frontier.prepare(profile)
    p=profile/'mod/QA.mod';p.write_text(p.read_text().replace('APDC Isolation Wall Frontier QA','APDC Isolation Wall Facing QA'))
    topo=json.loads((wall.ASSETS/'topology.json').read_text());active,old,new=frontier.opening(topo)
    dynamic=next(e for e in topo['connections'] if (e['a'],e['b']) in new and len({c['reverse'] for c in facing_cases(topo,e)})>1 and all(c['g']==c['h'] and c['g'][0]=='L' for c in facing_cases(topo,e)))
    cases=facing_cases(topo,dynamic);sources=[int(c['g'][1:]) for c in cases];receivers={topo['provinces'][str(dynamic[k])]['state'] for k in ('a','b')};assert not receivers&set(sources)
    fixture=qa.expect('numbered_face_ready','has_global_flag = APDC_wall_facing_ready_v2')
    for sid in sorted(receivers|set(sources)):fixture+=f'{sid} = {{ set_variable = {{ QA_facing_old = APDC_pollution }} }}\n'
    for sid in receivers:fixture+=f'{sid} = {{ set_variable = {{ APDC_pollution = 10 }} }}\n'
    def condition(reverse):
        return f'{dynamic["state"]} = {{ has_state_flag = APDC_wall_e{dynamic["id"]} '+('has_state_flag = ' if reverse else 'NOT = { has_state_flag = ')+f'APDC_wall_rev_e{dynamic["id"]}'+(' }' if not reverse else '')+' }'
    for i,c in enumerate(cases):
        for j,sid in enumerate(sources):fixture+=f'{sid} = {{ set_variable = {{ APDC_pollution = {100 if i==j else 20} }} }}\n'
        fixture+='APDC_wall_models_refresh_all = yes\n'+qa.expect('face_higher_side_'+str(i),condition(c['reverse']))
    wrong='clr_state_flag' if cases[-1]['reverse'] else 'set_state_flag'
    fixture+=f'{dynamic["state"]} = {{ {wrong} = APDC_wall_rev_e{dynamic["id"]} APDC_wall_create_e{dynamic["id"]} = yes }} clr_global_flag = APDC_wall_facing_ready_v2 APDC_wall_daily = yes\n'+qa.expect('face_old_cache_migrates',condition(cases[-1]['reverse']))
    for sid in sources:fixture+=f'{sid} = {{ set_variable = {{ APDC_pollution = 60 }} }}\n'
    for label in ('face_equal_sides_stable','face_equal_sides_repeat'):
        fixture+='APDC_wall_models_refresh_all = yes\n'+qa.expect(label,condition(cases[0]['reverse']))
    for sid in sorted(receivers|set(sources)):fixture+=f'{sid} = {{ set_variable = {{ APDC_pollution = QA_facing_old }} }}\n'
    fixture+='every_state = { APDC_pollution_preview = yes } APDC_wall_models_refresh_all = yes\n'
    event=profile/'driver/events/QA_wall.txt';s=event.read_text();event.write_text(s.replace('log = "QA_WALL DONE"',fixture+'log = "QA_WALL DONE"'))
    print('FACING_NATIVE_CHECKS',event.read_text().count('QA_WALL PASS '))


def verify(profile):
    import isolation_wall_qa as qa
    wall.REPORT=REPORT;qa.verify(profile)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--apply',action='store_true');p.add_argument('--prepare',type=Path);p.add_argument('--verify',type=Path);a=p.parse_args()
    if a.apply:apply()
    elif a.prepare:prepare(a.prepare)
    elif a.verify:verify(a.verify)
    else:check()
