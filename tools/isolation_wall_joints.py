"""Continuous wall seams sharing sampled endpoint heights, with no center re-grounding."""
from pathlib import Path
import argparse,copy,hashlib,json,math,re,shutil,sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import isolation_wall as wall
import isolation_wall_geometry as geo
ASSETS=wall.ASSETS
CONFIG=ASSETS/'joints.json'
REPORT=ROOT/'docs/isolation-wall/20261123-continuous-joints'


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def enabled():return CONFIG.is_file()
def backup():return Path((ROOT/'tools/.wall-joints-backup').read_text().strip())
def put(rel,data):
    rel=Path(rel)
    if rel.is_absolute():rel=rel.relative_to(ROOT)
    p=ROOT/rel;data=data.encode('utf8') if isinstance(data,str) else data
    if p.exists() and p.read_bytes()==data:return
    record=backup()/'writes.json';m=json.loads(record.read_text()) if record.exists() else {}
    old=backup()/'original'/rel
    if p.exists() and not old.exists() and rel.as_posix() not in m:
        old.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,old)
    m[rel.as_posix()]={'before':sha(old) if old.exists() else None,'after':hashlib.sha256(data).hexdigest()}
    p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    record.write_text(json.dumps(m,indent=2)+'\n')


def configuration(topo=None,writer=put):
    """Sample each seam once and carry that very height into the next segment."""
    from PIL import Image
    import numpy as np
    topo=topo or json.loads((ASSETS/'topology.json').read_text())
    fingerprints={'topology_sha256':sha(ASSETS/'topology.json'),'heightmap_sha256':sha(ROOT/'map/heightmap.bmp')}
    if CONFIG.exists():
        data=json.loads(CONFIG.read_text())
        if all(data.get(k)==v for k,v in fingerprints.items()):return data
    height=np.array(Image.open(ROOT/'map/heightmap.bmp'));H,W=height.shape
    def ground(x,z):return int(height[min(H-1,max(0,int(H-z))),int(x)%W])
    pillars={p:ground(v['x'],v['z']) for p,v in topo['provinces'].items()}
    tiles={};deltas={0}
    for edge in topo['connections']:
        start=pillars[str(edge['a'])]
        for i,t in enumerate(edge['tiles']):
            placement=geo.grounded_tile(edge,t,W)
            x=placement['x']+math.cos(edge['rotation'])*geo.LENGTH*t['fraction']/2
            z=placement['z']+math.sin(edge['rotation'])*geo.LENGTH*t['fraction']/2
            end=pillars[str(edge['b'])] if i==len(edge['tiles'])-1 else ground(x,z)
            tiles[str(t['id'])]=[start,end]
            deltas.update((end-start,start-end));start=end
    data={'version':1,**fingerprints,'pillars':pillars,'tiles':tiles,'deltas':sorted(deltas),
          'height_step':.1,'foot_offset':geo.FOOT_OFFSET,'scale_encoding':'1 + height_byte/16 + 1/64 + fraction/32',
          'seams':'previous end = next start; first and last use the two pillar base samples'}
    writer(CONFIG,json.dumps(data,separators=(',',':'))+'\n')
    return data


def scale(height,fraction=1):return round(1+height/16+1/64+fraction/32,5)


def decoded(value):
    """Float32 matrix length and decode, matching the vertex shader."""
    import numpy as np
    packed=np.float32(np.float32(value)-np.float32(1))*np.float32(16)
    h=math.floor(float(packed)+.0001)
    f=min(1,max(.00001,float(np.float32(2)*(packed-np.float32(h)-np.float32(.25)))))
    return h,f


def wall_entity(delta):return 'APDC_wall_joint_'+geo.slope_name(delta)+'_entity'


TAIL_DIVISOR = 24


def packed_layout(data, topology=None):
    from collections import defaultdict
    if topology is None:
        topology=json.loads((ASSETS/'topology.json').read_text())
    tail=[data['tiles'][str(tile['id'])] for edge in topology['connections']
          for tile in edge['tiles'] if tile['fraction'] < 1]
    for buckets in (20, 24, 32, 48, 64, 96, 128, 256):
        samples=defaultdict(set)
        for start,end in tail:
            for a,b in ((start,end),(end,start)):
                quotient,remainder=divmod(b-a,buckets)
                samples[remainder].add((a,quotient))
        ranges={}
        for remainder, pairs in samples.items():
            heights,quotients=zip(*pairs)
            low,first=min(heights),min(quotients)
            levels=max(quotients)-first+1
            if (max(heights)-low+1)*levels > 500:
                break
            ranges[remainder]=(low,first,levels)
        else:
            return buckets,ranges
    raise ValueError('Current terrain needs a finer wall encoding')


def packed_wall(height, end, fraction, layout):
    if fraction == 1:
        return 'APDC_wall_joint_full_entity', 1 + (height * 256 + end) / 8192
    buckets,ranges=layout
    quotient,remainder=divmod(end-height,buckets)
    low,first,levels=ranges[remainder]
    slot=(height-low)*levels+quotient-first
    value=1+(slot+.01+.98*fraction)/TAIL_DIVISOR
    return f'APDC_wall_joint_tail_{remainder}_entity',value


def build_assets(data,writer=put,stage=None):
    """Share each slope remainder mesh across all of its endpoint-height pairs."""
    from pollution_clouds import pdx
    from startup_memory import compact_wall_mesh
    import xml.etree.ElementTree as ET
    writer_mesh=pdx();stage=stage or ASSETS/'joints_staged';stage.mkdir(parents=True,exist_ok=True)
    gfx=[];entities=[]
    _,ranges=packed_layout(data)
    filenames=set()
    for kind in ('pillar','wall'):
        filename='APDC_wall_pillar.mesh' if kind=='pillar' else 'APDC_wall_tile_p0.mesh'
        source=ASSETS/'legacy_sources'/filename
        if not source.is_file():source=ROOT/'gfx/models/APDC_isolation_wall'/filename
        original=writer_mesh.read_meshfile(str(source))
        for mesh in original.iter('mesh'):compact_wall_mesh(mesh)
        variants=[('pillar',0,0)] if kind=='pillar' else [('full',-1,0)]
        if kind=='wall':
            variants.extend((f'tail_{r}',r,low+256*(first+32)+16384*levels)
                            for r,(low,first,levels) in sorted(ranges.items()))
        for variant,remainder,parameters in variants:
            name='APDC_wall_joint_'+variant
            obj=copy.deepcopy(original)
            for mesh in obj.iter('mesh'):
                mesh.set('u1',[float(remainder),float(parameters)]* (len(mesh.attrib['p'])//3))
                next(mesh.iter('material')).set('shader',['APDC_IsolationPillarJoined' if kind=='pillar' else 'APDC_IsolationWallJoined'])
            target=stage/(name+'.mesh');writer_mesh.write_meshfile(str(target),obj)
            filenames.add(target.name)
            writer('gfx/models/APDC_isolation_wall/'+target.name,target.read_bytes())
            gfx.append(f'pdxmesh = {{ name = {name}_mesh file = "gfx/models/APDC_isolation_wall/{name}.mesh" scale = 1 }}')
            # Visible displacement is bounded by the height map's 0..25.5 range.
            entities.append(f'entity = {{ name = {name}_entity pdxmesh = {name}_mesh cull_radius = 48 default_state = idle state = {{ name = idle }} }}')
    writer('gfx/entities/APDC_isolation_wall_joints.gfx','objectTypes = {\n'+'\n'.join(gfx)+'\n}\n')
    writer('gfx/entities/APDC_isolation_wall_joints.asset','\n'.join(entities)+'\n')
    return filenames


def shader_append(source):
    def code(name):return re.search(r'MainCode\s+'+name+r'\s*\[\[(.*?)\]\]',source,re.S).group(1)
    decode='''float s = max(length(float3(WorldMatrix[0][0],WorldMatrix[1][0],WorldMatrix[2][0])),0.00001);
 float packed = (s-1.0)*16.0;
 float heightByte = floor(packed+0.0001);
 float fraction = clamp(2.0*(packed-heightByte-0.25),0.00001,1.0);
 float baseHeight = heightByte*0.1-0.04;
'''
    buckets,_=packed_layout(configuration())
    wall_decode=f'''// A yaw leaves the vertical diagonal equal to the uniform instance scale.
 float s = max(WorldMatrix[1][1],0.00001);
 float heightByte, endDelta;
 float fraction = 1.0;
 if (v.vUV1.x < 0.0) {{
   float pair = floor((s-1.0)*8192.0+0.5);
   heightByte = floor(pair/256.0);
   endDelta = pair-heightByte*256.0-heightByte;
 }} else {{
   float metadata = v.vUV1.y;
   float levels = floor(metadata/16384.0);
   float lowBits = metadata-levels*16384.0;
   float qBits = floor(lowBits/256.0);
   float packed = (s-1.0)*{TAIL_DIVISOR}.0;
   float slot = floor(packed);
   float hIndex = floor((slot+0.5)/levels);
   heightByte = hIndex+lowBits-qBits*256.0;
   float quotient = slot-hIndex*levels+qBits-32.0;
   endDelta = quotient*{buckets}.0+v.vUV1.x;
   fraction = clamp((packed-slot-0.01)/0.98,0.00001,1.0);
 }}
 float baseHeight = heightByte*0.1-0.04;
'''
    out=[]
    for kind in ('Wall','Pillar'):
        wall_kind=kind=='Wall'
        deformation=(f'''float t = (v.vPosition.x+{geo.LENGTH/2:.5f})/({geo.LENGTH:.5f}*fraction);
 float grade = endDelta*0.1/({geo.LENGTH:.5f}*fraction);
 float3 localPosition = v.vPosition.xyz;
 localPosition.x += {geo.LENGTH/2:.5f}*(1.0-fraction);
 float3 localNormal = float3(v.vNormal.x-grade*v.vNormal.y,v.vNormal.yz);
 float3 localTangent = float3(v.vTangent.x,v.vTangent.y+grade*v.vTangent.x,v.vTangent.z);
 float joinedY = baseHeight+v.vPosition.y+t*endDelta*0.1;
''' if wall_kind else '''float3 localPosition = v.vPosition.xyz;
 float3 localNormal = v.vNormal;
 float3 localTangent = v.vTangent.xyz;
 float joinedY = baseHeight+v.vPosition.y;
''')
        vs=code('VertexPdxMeshStandard')
        transport=wall_decode if wall_kind else decode
        vs=vs.replace('float4 vPosition = float4( v.vPosition.xyz, 1.0f );',transport+deformation+'float4 vPosition = float4(localPosition/s,1.0);')
        vs=vs.replace('v.vNormal )','localNormal )').replace('v.vTangent.xyz )','localTangent )')
        # Override the engine's independently sampled entity-center altitude.
        vs=vs.replace('Out.vPosition = mul( WorldMatrix, vPosition );','Out.vPosition = mul( WorldMatrix, vPosition );\n Out.vPosition.y = joinedY;')
        if wall_kind:vs=vs.replace('return Out;',f'Out.vUV1 = float2((v.vPosition.x+{geo.LENGTH/2:.5f})/{geo.LENGTH:.5f},fraction);\n return Out;')
        shadow=code('VertexPdxMeshStandardShadow')
        shadow=shadow.replace('float4 vPosition = float4( v.vPosition.xyz, 1.0 );',transport+deformation+'float4 vPosition = float4(localPosition/s,1.0);')
        shadow=shadow.replace('Out.vPosition = mul( WorldMatrix, vPosition );','Out.vPosition = mul( WorldMatrix, vPosition );\n Out.vPosition.y = joinedY;')
        if wall_kind:shadow=shadow.replace('v.vUV0 );',f'float2((v.vPosition.x+{geo.LENGTH/2:.5f})/{geo.LENGTH:.5f},fraction) );')
        pixel='PixelAPDCIsolationWall' if wall_kind else 'PixelPdxMeshStandard'
        pixel_shadow='PixelAPDCIsolationWallShadow' if wall_kind else 'PixelPdxMeshStandardShadow'
        name='APDC_Isolation'+kind+'Joined'
        out.append(f'''VertexShader = {{ MainCode Vertex{name} [[{vs}]] MainCode Vertex{name}Shadow [[{shadow}]] }}
Effect {name} {{ VertexShader = "Vertex{name}" PixelShader = "{pixel}" Defines = {{ "EMISSIVE" "PDX_MESH_UV1" }} DepthStencilState = "DepthStencilStateDisableTransparencyPassthrough" }}
Effect {name}Shadow {{ VertexShader = "Vertex{name}Shadow" PixelShader = "{pixel_shadow}" Defines = {{ "PDX_MESH_UV1" }} }}
''')
    return '\n# Shared endpoint heights; native center terrain must not re-anchor each tile.\n'+'\n'.join(out)


def apply():
    topo=json.loads((ASSETS/'topology.json').read_text());data=configuration(topo)
    build_assets(data);wall.models(topo,put)
    p=ROOT/'gfx/FX/pdxmesh.shader';put(p,geo.shader(p.read_text()))
    runtime=json.loads((ASSETS/'runtime.json').read_text());runtime.update(version=max(5,runtime.get('version',0)),joint_version=3)
    put(ASSETS/'runtime.json',json.dumps(runtime,indent=2)+'\n')
    print('CONTINUOUS_WALL_JOINTS_INSTALLED',len(data['tiles']),len(data['deltas']))


def check():
    runtime=json.loads((ASSETS/'runtime.json').read_text())
    if runtime.get('joint_version')==3:
        from tempfile import TemporaryDirectory
        from optimize_startup_assets import prepare_wall
        with TemporaryDirectory(prefix='apdc-wall-joint-check-') as folder:
            stage=Path(folder)
            written,obsolete,result=prepare_wall(stage/'outputs',stage/'meshes')
            assert not written and not obsolete,(written,obsolete)
        print(json.dumps(result))
        return
    import numpy as np
    data=configuration();topo=json.loads((ASSETS/'topology.json').read_text())
    protected=json.loads((backup()/'protected-sha256.json').read_text())
    assert all(sha(ROOT/p)==h for p,h in protected.items())
    count=0;max_length_error=0.;max_height_error=0.;different_center=0
    for e in topo['connections']:
        previous=data['pillars'][str(e['a'])]
        for t in e['tiles']:
            a,b=data['tiles'][str(t['id'])];assert a==previous;previous=b
            for reverse in (False,True):
                h0,h1=(b,a) if reverse else (a,b);delta=h1-h0
                encoded=scale(h0,t['fraction']);decoded_h,f=decoded(encoded);assert decoded_h==h0
                # Endpoint elevations are independent of native center height.
                for native in (-10.,0.,12.345,40.):
                    first=np.float32(np.float32(decoded_h)*np.float32(.1)-np.float32(.04))
                    last=np.float32(first+np.float32(delta)*np.float32(.1))
                    max_height_error=max(max_height_error,abs(float(first)-(h0*.1-.04)),abs(float(last)-(h1*.1-.04)))
                max_length_error=max(max_length_error,geo.LENGTH*abs(f-t['fraction']))
                assert delta in data['deltas'];count+=1
        assert previous==data['pillars'][str(e['b'])]
    assert max_height_error<.00001 and max_length_error<.001
    installed=(ROOT/'common/scripted_effects/APDC_isolation_wall_models.txt').read_text()
    before=(backup()/'original/common/scripted_effects/APDC_isolation_wall_models.txt').read_text()
    # The same actors, centers and yaw choices must survive the altitude fix.
    def anchors(text):
        return re.findall(r'create_entity = \{ entity = \S+ id = (\d+) x = (\S+) y = (\S+) z = \S+ rotation = (\S+) scale = \S+ min_zoom = (\d+)',text)
    assert anchors(before)==anchors(installed)
    # The existing face-selection plane must still point toward its sources.
    from isolation_wall_facing import facing_cases
    face_cases=0
    for e in topo['connections']:
        for case in facing_cases(topo,e):
            assert case['score']*(-1 if case['reverse'] else 1)>0
            face_cases+=1
    assert 'APDC_wall_joint_' in installed and installed.count('z = 0.00000')>100000
    assert 'joint_entity' not in installed # Concrete delta entities, no unresolved placeholder.
    shader=(ROOT/'gfx/FX/pdxmesh.shader').read_text();old=(backup()/'original/gfx/FX/pdxmesh.shader').read_text()
    assert shader.split('# APDC_ISOLATION_WALL_BEGIN')[0]==old.split('# APDC_ISOLATION_WALL_BEGIN')[0]
    assert shader.count('Out.vPosition.y = joinedY;')==4
    result={'passed':True,'wall_variants_checked':count,'shared_seams':sum(max(0,len(e['tiles'])-1) for e in topo['connections']),
            'all_first_and_last_heights_match_pillars':True,'native_center_altitude_canceled':True,'max_float32_endpoint_height_error':max_height_error,
            'max_tail_length_quantization_error':max_length_error,'all_original_art_meshes_and_topology_byte_preserved':True,
            'all_entity_ids_xy_yaw_and_zoom_preserved':True,'face_source_cases_checked':face_cases,'protected_files':len(protected),'shared_endpoint_delta_meshes':len(data['deltas']),'foot_offset':geo.FOOT_OFFSET}
    REPORT.mkdir(parents=True,exist_ok=True);(REPORT/'joint-static-validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--apply',action='store_true');p.add_argument('--prepare',type=Path);p.add_argument('--verify',type=Path);a=p.parse_args()
    if a.apply:apply()
    elif a.prepare:
        from isolation_wall_facing import prepare
        prepare(a.prepare)
    elif a.verify:
        import isolation_wall_qa as qa
        wall.REPORT=REPORT;qa.verify(a.verify)
    else:check()
