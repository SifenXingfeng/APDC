"""Half-size wall art with stable actors, shared terrain joints and gameplay."""
from pathlib import Path
import argparse,hashlib,json,re,sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import isolation_wall_geometry as geo
import isolation_wall_joints as joints

REPORT=ROOT/'docs/isolation-wall/20261123-half-size'
CONFIG=geo.ASSETS/'display_size.json'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def backup():return Path((REPORT/'backup-path.txt').read_text('utf8').strip())
def enabled():return CONFIG.is_file() and (REPORT/'writes.json').is_file()
def dump(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n','utf8')


def mutable_runtime(rel):
    return bool(re.fullmatch(r'gfx/models/APDC_isolation_wall/APDC_wall_[A-Za-z0-9_]+\.mesh',rel)) or rel in {
        'gfx/entities/APDC_isolation_wall.gfx','gfx/entities/APDC_isolation_wall.asset',
        'gfx/entities/APDC_isolation_wall_joints.gfx','gfx/entities/APDC_isolation_wall_joints.asset',
        'tools/assets/isolation_wall/legacy_sources/APDC_wall_pillar.mesh',
        'tools/assets/isolation_wall/legacy_sources/APDC_wall_tile_p0.mesh',
        'tools/assets/isolation_wall/runtime.json'}


def put(rel,data):
    rel=Path(rel);rel=rel.relative_to(ROOT) if rel.is_absolute() else rel
    name=rel.as_posix();assert mutable_runtime(name),name
    path=ROOT/rel;data=data.encode('utf8') if isinstance(data,str) else data
    if path.exists() and path.read_bytes()==data:return
    original=backup()/'original'/rel
    assert original.exists() or not path.exists(),f'Missing original backup: {name}'
    record=REPORT/'writes.json'
    writes=json.loads(record.read_text('utf8')) if record.exists() else {}
    writes[name]={'before':sha(original) if original.exists() else None,
                  'after':hashlib.sha256(data).hexdigest()}
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    dump(record,writes)


def acknowledged_change(rel,expected_hash):
    """An older guard may accept only this recorded, approved mesh replacement."""
    if not enabled() or not mutable_runtime(rel):return False
    item=json.loads((REPORT/'writes.json').read_text('utf8')).get(rel)
    return bool(item and item['before']==expected_hash and sha(ROOT/rel)==item['after'])


def protect():
    if (REPORT/'protected-sha256.json').exists():return
    prior=ROOT/'docs/isolation-wall/20261123-province-modifiers/backup-path.txt'
    previous=Path(prior.read_text('utf8').strip())
    names=set(json.loads((previous/'protected-sha256.json').read_text('utf8')))
    names.update({
        'common/scripted_effects/APDC_isolation_wall_models.txt',
        'common/scripted_effects/APDC_isolation_wall.txt',
        'common/scripted_effects/APDC_isolation_wall_preview.txt',
        'common/scripted_effects/APDC_isolation_wall_province.txt',
        'common/modifiers/APDC_isolation_wall_province.txt',
        'common/scripted_guis/APDC_pollution.txt',
        'tools/assets/isolation_wall/topology.json','tools/assets/isolation_wall/joints.json',
        'tools/assets/isolation_wall/pillar_mesh.json','tools/assets/isolation_wall/wall_mesh.json',
        'art_source/isolation_wall/APDC_isolation_wall.blend'})
    dump(REPORT/'protected-sha256.json',{p:sha(ROOT/p) for p in sorted(names) if not mutable_runtime(p)})


def apply():
    protect()
    topo=json.loads((geo.ASSETS/'topology.json').read_text('utf8'))
    print('HALF_SIZE_BUILDING_NATIVE_MESHES',flush=True)
    geo.native_assets(topo,put,mesh_only=True)
    print('HALF_SIZE_BUILDING_SHARED_JOINT_MESHES',flush=True)
    joints.build_assets(joints.configuration(topo),put)
    data=json.loads((geo.ASSETS/'runtime.json').read_text('utf8'))
    data.update(display_linear_ratio=.5,display_map_scale=.06,
                wall_piece_length=2.172,wall_pieces_per_actor=2,wall_actor_span=geo.LENGTH)
    put('tools/assets/isolation_wall/runtime.json',json.dumps(data,indent=2)+'\n')
    print('HALF_SIZE_WALL_MODELS_INSTALLED',flush=True)


def check():
    import numpy as np
    from pollution_clouds import pdx
    config=json.loads(CONFIG.read_text('utf8'))
    assert config['linear_ratio']==.5 and config['wall_pieces_per_actor']==2
    assert abs(config['wall_piece_length']*2-geo.LENGTH)<1e-9
    protected=json.loads((REPORT/'protected-sha256.json').read_text('utf8'))
    from startup_memory import acknowledged_change as optimized
    changed=[p for p,h in protected.items() if not (ROOT/p).exists() or sha(ROOT/p)!=h]
    import isolation_wall_lakes
    approved_lakes=[p for p in changed if isolation_wall_lakes.acknowledged_change(p,protected[p])]
    import isolation_wall_province_icon
    approved_icons=[p for p in changed if isolation_wall_province_icon.acknowledged_change(p,protected[p])]
    assert set(changed)==set(approved_lakes+approved_icons),changed
    writes=json.loads((REPORT/'writes.json').read_text('utf8'))
    assert all(mutable_runtime(p) and (optimized(p,v['after']) or
               isolation_wall_lakes.acknowledged_change(p,v['after']) or
               ((ROOT/p).exists() and sha(ROOT/p)==v['after'])) for p,v in writes.items())
    reader=pdx();base=ROOT/'gfx/models/APDC_isolation_wall'
    expected={};triangles={};indices={};sizes={}
    for kind in ('pillar','wall'):
        raw=json.loads((geo.ASSETS/(kind+'_mesh.json')).read_text('utf8'))
        d=geo.display_geometry(kind,raw)
        p=np.array(d['p']).reshape(-1,3)
        index=np.array(d['tri']).reshape(-1,3)
        if d.get('coordinate_system')!='clausewitz_lh_v2':
            p[:,2]*=-1
            index=index[:,[0,2,1]]
        indices[kind]=index.ravel()
        expected[kind]=p;triangles[kind]=len(d['tri'])//3
        original=np.array(raw['p']).reshape(-1,3)
        if raw.get('coordinate_system')!='clausewitz_lh_v2':original[:,2]*=-1
        assert np.allclose(np.ptp(p,axis=0)[1:],np.ptp(original,axis=0)[1:]*.5,atol=1e-6)
        if kind=='pillar':assert np.allclose(np.ptp(p,axis=0),np.ptp(original,axis=0)*.5,atol=1e-6)
        else:
            nv=len(original);assert np.allclose(p[:nv],original*.5+[-geo.LENGTH/4,0,0],atol=1e-6)
            assert np.allclose(p[nv:],original*.5+[geo.LENGTH/4,0,0],atol=1e-6)
        sizes[kind]={'visible_piece_ratio_xyz':[.5,.5,.5],
                     'pieces_per_actor':d['pieces_per_actor'],'triangles_per_actor':triangles[kind]}
    count=0
    for file in sorted(base.glob('*.mesh')):
        root=reader.read_meshfile(str(file));mesh=next(root.iter('mesh'))
        actual=np.array(mesh.attrib['p']).reshape(-1,3)
        kind='pillar' if 'pillar' in file.stem else 'wall'
        target=expected[kind].copy()
        if kind=='wall' and not file.stem.startswith('APDC_wall_joint_'):
            key=file.stem[len('APDC_wall_tile_'):]
            slope=-int(key[1:]) if key.startswith('m') else int(key[1:])
            target[:,1]+=target[:,0]*(slope*.1/geo.LENGTH)
        actual_corners=actual[np.array(mesh.attrib['tri'])]
        expected_corners=target[indices[kind]]
        assert np.allclose(actual_corners,expected_corners,atol=2e-6,rtol=1e-7),file.name
        assert len(mesh.attrib['tri'])//3==triangles[kind],file.name
        if file.stem.startswith('APDC_wall_joint_'):
            assert 'u1' in mesh.attrib and len(mesh.attrib['u1'])==2*len(actual)
        count+=1
    topo=json.loads((geo.ASSETS/'topology.json').read_text('utf8'))
    heights=joints.configuration(topo);seams=0;max_length_error=0.;max_height_error=0.
    for edge in topo['connections']:
        previous=heights['pillars'][str(edge['a'])]
        for tile in edge['tiles']:
            a,b=heights['tiles'][str(tile['id'])];assert a==previous;previous=b
            for reverse in (False,True):
                first,last=(b,a) if reverse else (a,b)
                h,f=joints.decoded(joints.scale(first,tile['fraction']));assert h==first
                max_length_error=max(max_length_error,geo.LENGTH*abs(f-tile['fraction']))
                y=np.float32(np.float32(h)*np.float32(.1)-np.float32(.04))
                end=np.float32(y+np.float32(last-first)*np.float32(.1))
                max_height_error=max(max_height_error,abs(float(end)-(last*.1-.04)))
            seams+=1
        assert previous==heights['pillars'][str(edge['b'])]
    assert max_length_error<.001 and max_height_error<.00001
    result={'passed':True,'linear_ratio':.5,'models':sizes,'native_meshes_checked':count,
            'unchanged_wall_actor_span':geo.LENGTH,'shared_terrain_tiles_checked':seams,
            'maximum_tail_length_error':max_length_error,'maximum_height_error':max_height_error,
            'gameplay_topology_shader_textures_source_model_unchanged':not changed,
            'protected_files_unchanged':len(protected)-len(changed),'later_approved_lake_files':len(approved_lakes)}
    dump(REPORT/'static-validation.json',result)
    sources={}
    for rel in ('AGENTS.md','tools/README.md','tools/compile.py','tools/isolation_wall_geometry.py',
                'tools/isolation_wall_size.py','tools/isolation_wall_preview.py','tools/isolation_wall_province.py',
                'tools/assets/isolation_wall/display_size.json'):
        old=backup()/'original'/rel
        sources[rel]={'before':sha(old) if old.exists() else None,'after':sha(ROOT/rel)}
    dump(REPORT/'final-manifest.json',{'files':writes,'maintenance_sources':sources})
    print(json.dumps(result),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    if args.apply:apply()
    check()
