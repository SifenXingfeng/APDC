"""Native terrain-relative grounding for approved isolation-wall models."""
from pathlib import Path
import argparse,hashlib,json,math,re,shutil,sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import isolation_wall as wall
import isolation_wall_geometry as geo
REPORT=ROOT/'docs/isolation-wall/20261123-grounding'


def backup():return Path((ROOT/'tools/.isolation-wall-grounding-backup').read_text().strip())


def put(rel,data):
    p=Path(rel)
    if p.is_absolute():rel=p.relative_to(ROOT)
    else:rel=p;p=ROOT/rel
    data=data.encode('utf-8-sig' if p.suffix=='.yml' else 'utf8') if isinstance(data,str) else data
    if p.exists() and p.read_bytes()==data:return
    old=backup()/'original'/rel
    if p.exists() and not old.exists():old.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,old)
    manifest=backup()/'writes.json';m=json.loads(manifest.read_text()) if manifest.exists() else {}
    m[rel.as_posix()]={'before':hashlib.sha256(old.read_bytes()).hexdigest() if old.exists() else None,'after':hashlib.sha256(data).hexdigest()}
    p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);manifest.write_text(json.dumps(m,indent=2)+'\n')


def acknowledged_change(rel,before):
    marker=ROOT/'tools/.isolation-wall-grounding-backup'
    if not marker.exists() or rel!='gfx/FX/pdxmesh.shader':return False
    mpath=backup()/'writes.json'
    if not mpath.exists():return False
    m=json.loads(mpath.read_text()).get(rel,{})
    return m.get('before')==before and m.get('after')==hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()


def apply():
    topo=json.loads((wall.ASSETS/'topology.json').read_text());wall.models(topo,put)
    p=ROOT/'gfx/FX/pdxmesh.shader';put(p,geo.shader(p.read_text('utf8')))
    runtime=json.loads((wall.ASSETS/'runtime.json').read_text());runtime.update(version=max(3,runtime.get('version',0)),grounding_version=1)
    put('tools/assets/isolation_wall/runtime.json',json.dumps(runtime,indent=2)+'\n')
    print('WALL_GROUNDING_INSTALLED')


def check():
    t=json.loads((wall.ASSETS/'topology.json').read_text());protected=json.loads((backup()/'protected-sha256.json').read_text())
    import isolation_wall_facing as facing
    assert all(acknowledged_change(p,h) or facing.acknowledged_change(p,h) or hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in protected.items())
    old=(backup()/'original/common/scripted_effects/APDC_isolation_wall_models.txt').read_text();new=(ROOT/'common/scripted_effects/APDC_isolation_wall_models.txt').read_text()
    # Facing branches may contain both variants of the same native entity ID.
    assert set(re.findall(r'create_entity = \{[^{}]*?\bid = (\d+)',old))==set(re.findall(r'create_entity = \{[^{}]*?\bid = (\d+)',new))
    assert 'Grounding v1:' in new and 'z = -0.04000' in new
    shader=(ROOT/'gfx/FX/pdxmesh.shader').read_text();previous=(backup()/'original/gfx/FX/pdxmesh.shader').read_text()
    assert shader.split('# APDC_ISOLATION_WALL_BEGIN')[0]==previous.split('# APDC_ISOLATION_WALL_BEGIN')[0]
    assert 'GroundPillarProbe' not in shader and shader.count('wallPosition.x += 2.17200 * (1.0-s)')==2
    worst=0.;worst_height=0.;tails=0;count=0
    for e in t['connections']:
        ux,uz=math.cos(e['rotation']),math.sin(e['rotation'])
        for tile in e['tiles']:
            q=geo.grounded_tile(e,tile,t['width']);shift=geo.LENGTH*(1-tile['fraction'])/2
            q={k:round(v,5) for k,v in q.items()} # Actual generated native arguments.
            # Actor reposition and local vertex compensation cancel exactly.
            x=(q['x']+ux*shift)%t['width'];z=q['z']+uz*shift
            err=math.hypot((x-tile['x']+t['width']/2)%t['width']-t['width']/2,z-tile['z'])
            worst=max(worst,err);assert err<.00001
            # At the visible midpoint the mesh's shear and actor offset cancel;
            # the remaining -0.04 is the existing tiny ground embed, no sea-level
            # or absolute-altitude value is added to native terrain a second time.
            footprint=q['offset']-tile['slope']*.1/geo.LENGTH*shift
            worst_height=max(worst_height,abs(footprint-geo.FOOT_OFFSET));assert abs(footprint-geo.FOOT_OFFSET)<.000006
            tails+=tile['fraction']<1;count+=1
    result={'passed':True,'candidate_pillars':len(t['provinces']),'wall_tiles_checked':count,'short_tail_centers_checked':tails,
            'max_serialized_horizontal_render_displacement':worst,'max_serialized_visible_midpoint_offset_error':worst_height,
            'all_entity_ids_unchanged':True,'all_frontier_conditions_unchanged':True,
            'other_shaders_and_cloud_code_byte_preserved':True,'protected_files':len(protected),
            'native_vertical_argument':'offset above engine terrain','foot_offset':geo.FOOT_OFFSET}
    REPORT.mkdir(parents=True,exist_ok=True);(REPORT/'grounding-static-validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


def prepare(profile):
    import isolation_wall_frontier as f
    f.prepare(profile)
    p=profile/'mod/QA.mod';p.write_text(p.read_text().replace('APDC Isolation Wall Frontier QA','APDC Isolation Wall Grounding QA'))


def verify(profile):
    import isolation_wall_qa as qa
    wall.REPORT=REPORT;qa.verify(profile)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--apply',action='store_true');p.add_argument('--prepare',type=Path);p.add_argument('--verify',type=Path);a=p.parse_args()
    if a.apply:apply()
    elif a.prepare:prepare(a.prepare)
    elif a.verify:verify(a.verify)
    else:check()
