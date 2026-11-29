"""Current-map wall anchors, coastal directions, tiled native geometry and tail clip."""
from pathlib import Path
import collections, hashlib, json, math, re, sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/'tools/assets/isolation_wall'
STAGE=ASSETS/'staged'
# Canonical actor pitch. Smaller art is batched inside this fixed span so
# terrain seams, pillar anchors and cached entity IDs do not move.
SCALE=.12
LENGTH=36.2*SCALE
FOOT_OFFSET=-.04
CATEGORIES={'wasteland':1,'enclave':1,'tiny_island':1,'pastoral':1,'small_island':1,
 'rural':2,'large_island':2,'town':3,'large_town':3,'city':4,'large_city':4,'metropolis':5,'megalopolis':5}


def opening_levels(states, land_neighbors, pollution):
    from cw import parse

    levels = {}
    for sid, data in states.items():
        amount = pollution[str(sid)]['level']
        if not 0 < amount <= 40:
            continue
        state = parse(data['path'].read_text('utf-8-sig'))[0]
        american = state.get('history').val('owner') == 'USA'
        start, boundary, end = (0, 10, 40) if american else (10, 40, 100)
        if not start < amount <= boundary:
            continue
        for other in land_neighbors.get(sid, ()):
            neighbor = pollution[str(other)]
            if not neighbor['black'] and boundary < neighbor['level'] <= end:
                levels[sid] = CATEGORIES[state.val('state_category')]
                break
    return levels


def frontier_contacts(provinces,raster,stateof,regionof,candidate_edges,lake_groups=None):
    """Pair incoming boundary spokes at a real raster junction.

    Cyclic cells NW,NE,SE,SW define four physical boundary spokes. For a
    candidate A/B pair, both A and B must have another incoming pollution
    contact at that same junction. Their shared A/B border alone never counts
    as either incoming contact. This keeps separate nearby fronts separate,
    while allowing corners, cross-state/sea-source transitions and real rings.
    Source eligibility remains dynamic; this stage records only geometry.
    """
    import numpy as np
    # Horizontal world wrap is real; the north/south edges do not wrap.
    east=np.roll(raster,-1,axis=1)
    a,b,c,d=raster[:-1],east[:-1],east[1:],raster[1:]
    junction=((a!=b)&(a!=c)&(b!=c))|((a!=b)&(a!=d)&(b!=d))|((a!=c)&(a!=d)&(c!=d))
    ys,xs=np.nonzero(junction)
    patterns={tuple(map(int,(a[y,x],b[y,x],c[y,x],d[y,x]))) for y,x in zip(ys,xs)}
    candidates=set(candidate_edges);rules=collections.defaultdict(set)
    def group(receiver,other):
        key=(lake_groups or {}).get(str(other))
        if key is None:key=('L'+str(stateof[other])) if other in stateof else ('S'+str(regionof[other])) if other in regionof else None
        return key if key in provinces[str(receiver)]['groups'] else None
    for cells in patterns:
        spokes=collections.defaultdict(set)
        for i in range(4):
            p,q=cells[i],cells[(i+1)%4]
            if p!=q:spokes[p].add(q);spokes[q].add(p)
        for p in spokes:
            for q in spokes[p]:
                if p>=q or (p,q) not in candidates:continue
                for source_p in spokes[p]-{q}:
                    gp=group(p,source_p)
                    if not gp:continue
                    for source_q in spokes[q]-{p}:
                        gq=group(q,source_q)
                        if gq:rules[p,q].add((gp,gq))
    return {e:sorted(terms) for e,terms in rules.items()}


def attach_frontier_contacts(topo,raster,stateof,regionof):
    rules=frontier_contacts(topo['provinces'],raster,stateof,regionof,[(e['a'],e['b']) for e in topo['connections']],topo.get('lake_membership'))
    for e in topo['connections']:e['frontier_terms']=rules.get((e['a'],e['b']),[])
    topo['frontier_connection_version']=1
    return topo


def topology(writer=None):
    import numpy as np
    from PIL import Image
    from scipy.ndimage import find_objects
    from strategic_regions import load_map,load_states,load_regions
    defs,raster,centres,areas,borders,neighbors=load_map()
    states,stateof=load_states();regions,regionof=load_regions()
    seas=json.loads((ROOT/'tools/assets/pollution/sea/initial_seas.json').read_text('utf8'))['sea_regions']
    initial=json.loads((ROOT/'tools/assets/pollution/initial_states.json').read_text('utf8'))
    H,W=raster.shape;cuts=find_objects(raster)
    land={p for p in stateof if defs[p]['type']=='land'}
    ocean={p for p,d in defs.items() if d['type']=='sea' and str(regionof.get(p)) in seas}
    from isolation_wall_lakes import components
    lake_components,lake_membership=components(defs,neighbors,stateof,regionof,ocean)
    lakes={int(p) for p in lake_membership}
    coords={}
    for p in land|ocean|lakes:
        x,y=centres[p];ix,iy=int(round(x)),int(round(y))
        if p in land and not(0<=ix<W and 0<=iy<H and raster[iy,ix]==p):
            box=cuts[p-1];yy,xx=np.nonzero(raster[box]==p);xx+=box[1].start;yy+=box[0].start
            j=np.argmin((xx-x)**2+(yy-y)**2);x,y=float(xx[j]),float(yy[j])
        coords[p]=[round(x+.5,5),round(H-y-.5,5)]
    candidates={p for p in land if any(q in ocean or q in lakes or q in land and stateof[q]!=stateof[p] for q in neighbors[p])}
    adj=collections.defaultdict(set)
    for p in candidates:
        for q in neighbors[p]&land:
            if stateof[p]!=stateof[q]:adj[stateof[p]].add(stateof[q])
    opening=opening_levels(states,adj,initial)
    provinces={};ambiguous=[]
    for p in sorted(candidates):
        groups=collections.defaultdict(list);x,z=coords[p]
        for q in sorted(neighbors[p]&(land|ocean|lakes)):
            if q in lakes:key=lake_membership[str(q)]
            elif q in land:
                if stateof[q]==stateof[p]:continue
                key='L'+str(stateof[q])
            else:key='S'+str(regionof[q])
            dx=(coords[q][0]-x+W/2)%W-W/2;dz=coords[q][1]-z;d=math.hypot(dx,dz)
            if d:groups[key].append([dx/d,dz/d,q])
        cases={}
        for mask in range(1,1<<len(groups)):
            selected=[v for i,v in enumerate(groups.values()) if mask&(1<<i)]
            vx=sum(a for g in selected for a,b,q in g);vz=sum(b for g in selected for a,b,q in g)
            if math.hypot(vx,vz)<1e-7:ambiguous.append([p,mask]);continue
            # Native entity yaw turns +X toward +Z (left-handed map coordinates).
            cases[str(mask)]=round(-math.atan2(vx,vz),5)
        provinces[str(p)]={'state':stateof[p],'x':x,'z':z,'groups':dict(groups),'angles':cases}
    assert not ambiguous,('Undefined average direction requires user rule',ambiguous[:10])
    edges=sorted({tuple(sorted((p,q))) for p in candidates for q in neighbors[p]&candidates})
    height=np.array(Image.open(ROOT/'map/heightmap.bmp'))
    def ground(x,z):return float(height[min(H-1,max(0,int(H-z))),int(x)%W])*.1-.04
    all_slopes={0};connections=[]
    old=json.loads((ASSETS/'topology.json').read_text('utf8')) if (ASSETS/'topology.json').exists() else {}
    old_ids={(e['a'],e['b']):e['id'] for e in old.get('connections',[])}
    next_id=max(old_ids.values(),default=-1)+1
    for p,q in edges:
        identity=old_ids.get((p,q))
        if identity is None:identity=next_id;next_id+=1
        x,z=coords[p];dx=(coords[q][0]-x+W/2)%W-W/2;dz=coords[q][1]-z
        length=math.hypot(dx,dz);direction=[dx/length,dz/length];tiles=[]
        distance=0.0
        while distance<length-1e-6:
            amount=min(LENGTH,length-distance);fraction=amount/LENGTH
            if fraction<.01:break # Entire tiny terminal remainder is inside its pillar.
            a=[x+direction[0]*distance,z+direction[1]*distance]
            b=[x+direction[0]*(distance+amount),z+direction[1]*(distance+amount)]
            ga,gb=ground(*a),ground(*b)
            slope=int(round((gb-ga)/fraction*10));all_slopes.add(slope)
            mid=[(a[0]+direction[0]*LENGTH/2)%W,a[1]+direction[1]*LENGTH/2]
            tiles.append({'x':round(mid[0],5),'z':round(mid[1],5),'y':round(ga+slope*.05,5),
                          'fraction':round(fraction,5),'slope':slope,'id':20000000+identity*1000+len(tiles)})
            distance+=amount
        assert len(tiles)<1000
        connections.append({'a':p,'b':q,'id':identity,'state':min(stateof[p],stateof[q]),
                            'rotation':round(math.atan2(dz,dx),5),'tiles':tiles})
    for p,d in provinces.items():d['y']=round(ground(d['x'],d['z']),5)
    result={'width':W,'height':H,'provinces':provinces,'connections':connections,
            'opening_states':{str(s):v for s,v in sorted(opening.items())},'slopes':sorted(all_slopes),
            'coastal_models':True,'opening_land_contacts_only':True,'ambiguous_directions':ambiguous,
            'lake_frontier_version':1,'lake_components':lake_components,'lake_membership':lake_membership,
            'inputs':{rel:hashlib.sha256((ROOT/rel).read_bytes()).hexdigest() for rel in ['map/provinces.bmp','map/definition.csv','map/heightmap.bmp']}}
    attach_frontier_contacts(result,raster,stateof,regionof)
    result['connections'].sort(key=lambda e:e['id'])
    data=json.dumps(result,separators=(',',':'))
    if writer:writer(ASSETS/'topology.json',data)
    else:(ASSETS/'topology.json').write_text(data,'utf8')
    print('WALL_TOPOLOGY',len(opening),len(provinces),len(connections),len(all_slopes),flush=True)
    return result


def slope_name(n):return ('m'+str(-n)) if n<0 else 'p'+str(n)


def grounded_tile(edge,tile,width=5120,reverse=False):
    """create_entity z is relative to native terrain, never absolute altitude.

    Put a clipped tail's actor at the midpoint of its visible part. The wall
    vertex shader translates the local mesh by the opposite amount, keeping
    both horizontal endpoints unchanged. Cancel the slope at that midpoint so
    the bottom sits at native ground, with only the existing small embed.
    """
    shift=LENGTH*(1-tile['fraction'])/2
    return {'x':(tile['x']-math.cos(edge['rotation'])*shift)%width,
            'z':tile['z']-math.sin(edge['rotation'])*shift,
            'offset':FOOT_OFFSET+(-1 if reverse else 1)*tile['slope']*.1/LENGTH*shift}


def display_geometry(kind,data):
    """Scale each authored piece uniformly, then tile pieces inside one actor."""
    config=ASSETS/'display_size.json'
    if not config.exists():return data
    import numpy as np
    ratio=json.loads(config.read_text('utf8'))['linear_ratio']
    assert 0<ratio<=1
    count=round(1/ratio) if kind=='wall' else 1
    assert kind!='wall' or abs(count*ratio-1)<1e-9
    result=dict(data)
    p=np.array(data['p'],dtype=float).reshape(-1,3)*ratio
    positions=[];triangles=[];nv=len(p)
    for i in range(count):
        part=p.copy()
        if kind=='wall':part[:,0]+=(i-(count-1)/2)*LENGTH*ratio
        positions.extend(part.ravel().tolist())
        triangles.extend(v+i*nv for v in data['tri'])
    result.update(p=positions,n=data['n']*count,u0=data['u0']*count,tri=triangles,
                  scale=data.get('scale',SCALE)*ratio,display_linear_ratio=ratio,
                  pieces_per_actor=count,piece_width=data['width']*ratio,
                  width=data['width']*(count if kind=='wall' else 1)*ratio)
    return result


def native_assets(topo,put,missing_only=False,mesh_only=False):
    import numpy as np
    from PIL import Image
    from pollution_clouds import pdx
    import isolation_wall_joints as joints
    joined=joints.enabled()
    path=STAGE/'gfx/models/APDC_isolation_wall';path.mkdir(parents=True,exist_ok=True)
    writer=pdx()
    def mesh(kind,data,slope=0):
        pos=np.array(data['p'],dtype=float).reshape(-1,3).copy()
        normal=np.array(data['n'],dtype=float).reshape(-1,3).copy()
        uv=np.array(data['u0'],dtype=float).reshape(-1,2)
        triangles=np.array(data['tri'],dtype=int).reshape(-1,3).copy()
        if data.get('coordinate_system')!='clausewitz_lh_v2':
            # Legacy cache used (x,z,-y), a right-handed rotation. Clausewitz
            # needs (x,z,y), with reflected winding; otherwise glyphs read back
            # to front in game. Keep the baked UVs and editable source intact.
            pos[:,2]*=-1;normal[:,2]*=-1
            triangles=triangles[:,[0,2,1]]
        if kind=='wall':
            k=slope*.1/LENGTH;pos[:,1]+=pos[:,0]*k
            normal[:,0]-=k*normal[:,1];normal/=np.maximum(np.linalg.norm(normal,axis=1,keepdims=True),1e-12)
        name='APDC_wall_pillar' if kind=='pillar' else 'APDC_wall_tile_'+slope_name(slope)
        radius=float(np.linalg.norm(pos,axis=1).max())
        if missing_only and (ROOT/'gfx/models/APDC_isolation_wall'/(name+'.mesh')).exists():return name,radius
        tangent=[]
        for i in range(0,len(pos),3):
            a,b=pos[i+1]-pos[i],pos[i+2]-pos[i];u,v=uv[i+1]-uv[i],uv[i+2]-uv[i]
            det=u[0]*v[1]-u[1]*v[0]
            t=(a*v[1]-b*u[1])/det if abs(det)>1e-10 else np.cross(normal[i],[0,0,1])
            if np.linalg.norm(t)<1e-8:t=np.array([1.,0,0])
            t=t-normal[i]*np.dot(t,normal[i]);t/=max(np.linalg.norm(t),1e-9)
            bt=(-a*v[0]+b*u[0])/det if abs(det)>1e-10 else np.cross(normal[i],t)
            w=-1 if np.dot(np.cross(normal[i],t),bt)<0 else 1
            tangent.extend([*t,w]*3)
        root=ET.Element('File',{'pdxasset':[1,0]});obj=ET.SubElement(root,'object');shape=ET.SubElement(obj,name+'Shape')
        m=ET.SubElement(shape,'mesh',{'p':pos.ravel().tolist(),'n':normal.ravel().tolist(),'ta':[float(v) for v in tangent],'u0':data['u0'],'tri':triangles.ravel().tolist()})
        m.set('boundingsphere',[0.,0.,0.,radius])
        ET.SubElement(m,'aabb',{'min':pos.min(axis=0).tolist(),'max':pos.max(axis=0).tolist()})
        ET.SubElement(m,'material',{'shader':['APDC_IsolationPillar' if kind=='pillar' else 'APDC_IsolationWall'],
          'diff':[kind+'_diffuse.dds'],'n':['flat_normal.dds'],'spec':[kind+'_specular.dds']})
        target=path/(name+'.mesh');writer.write_meshfile(str(target),root)
        return name,radius
    gfx=[];assets=[]
    for kind in ('pillar','wall'):
        if not mesh_only:
            image=Image.open(ASSETS/(kind+'_diffuse.png')).convert('RGBA');image.save(path/(kind+'_diffuse.dds'),pixel_format='DXT5')
            a=np.array(image);mask=((a[:,:,0]>225)&(a[:,:,1]>225)&(a[:,:,2]>205))|((a[:,:,0]>160)&(a[:,:,1]<100)&(a[:,:,2]<90))
            spec=np.zeros_like(a);spec[:,:,1]=55;spec[:,:,2]=mask.astype('uint8')*190;spec[:,:,3]=28
            Image.fromarray(spec).save(path/(kind+'_specular.dds'),pixel_format='DXT5')
        data=display_geometry(kind,json.loads((ASSETS/(kind+'_mesh.json')).read_text('utf8')))
        # A 180-degree face turn reverses local X. The opposite slope preserves
        # the original physical grade, including clipped tails.
        for slope in ([0] if kind=='pillar' or joined else sorted(set(topo['slopes'])|{-s for s in topo['slopes']})):
            name,radius=mesh(kind,data,slope)
            gfx.append(f'pdxmesh = {{ name = {name}_mesh file = "gfx/models/APDC_isolation_wall/{name}.mesh" scale = 1 }}')
            for tail in ([False] if kind=='pillar' else [False,True]):
                suffix='_tail' if tail else ''
                assets.append(f'entity = {{ name = {name}{suffix}_entity pdxmesh = {name}_mesh cull_radius = {math.ceil(radius*(110 if tail else 1.2))} default_state = idle state = {{ name = idle }} }}')
    if not mesh_only:Image.new('RGBA',(4,4),(128,128,255,255)).save(path/'flat_normal.dds',pixel_format='DXT5')
    for p in path.iterdir():
        if joined and p.suffix=='.mesh':
            if p.name in ('APDC_wall_pillar.mesh','APDC_wall_tile_p0.mesh'):
                put('tools/assets/isolation_wall/legacy_sources/'+p.name,p.read_bytes())
            continue
        if not mesh_only or p.suffix=='.mesh':put(p.relative_to(STAGE),p.read_bytes())
    if not joined:
        put('gfx/entities/APDC_isolation_wall.gfx','objectTypes = {\n'+'\n'.join(gfx)+'\n}\n')
        put('gfx/entities/APDC_isolation_wall.asset','\n'.join(assets)+'\n')


def shader(source):
    source=re.sub(r'(?ms)^# APDC_ISOLATION_WALL_BEGIN\n.*?^# APDC_ISOLATION_WALL_END[^\n]*\n?','',source).rstrip()
    def code(name):return re.search(r'MainCode\s+'+name+r'\s*\[\[(.*?)\]\]',source,re.S).group(1)
    vs=code('VertexPdxMeshStandard')
    placed=f'float s = max(length(float3(WorldMatrix[0][0],WorldMatrix[1][0],WorldMatrix[2][0])),0.00001);\n float3 wallPosition = v.vPosition.xyz; wallPosition.x += {LENGTH/2:.5f} * (1.0-s);\n float4 vPosition = float4(wallPosition / s,1.0);'
    vs=vs.replace('float4 vPosition = float4( v.vPosition.xyz, 1.0f );',placed)
    vs=vs.replace('return Out;',f'Out.vUV1 = float2((v.vPosition.x + {LENGTH/2:.5f}) / {LENGTH:.5f}, s);\n return Out;')
    ps=code('PixelPdxMeshStandard').replace('ApplySnowMesh','ApplyWallSnowMesh')
    ps=ps.replace('float2 vUV0 = In.vUV0;','clip(In.vUV1.y - In.vUV1.x); clip(In.vUV1.x);\n float2 vUV0 = In.vUV0;')
    sh=code('VertexPdxMeshStandardShadow').replace('float4 vPosition = float4( v.vPosition.xyz, 1.0 );',placed)
    sh=sh.replace('v.vUV0 );',f'float2((v.vPosition.x + {LENGTH/2:.5f}) / {LENGTH:.5f},s) );')
    sp=code('PixelPdxMeshStandardShadow').replace('return float4(', 'clip(In.vDepthUV0.w-In.vDepthUV0.z); clip(In.vDepthUV0.z);\n return float4(',1)
    appendix=f'''\n# APDC_ISOLATION_WALL_BEGIN
VertexShader = {{ MainCode VertexAPDCIsolationWall [[{vs}]] MainCode VertexAPDCIsolationWallShadow [[{sh}]] }}
PixelShader = {{ MainCode PixelAPDCIsolationWall [[{ps}]] MainCode PixelAPDCIsolationWallShadow [[{sp}]] }}
Effect APDC_IsolationWall {{ VertexShader = "VertexAPDCIsolationWall" PixelShader = "PixelAPDCIsolationWall" Defines = {{ "EMISSIVE" }} DepthStencilState = "DepthStencilStateDisableTransparencyPassthrough" }}
Effect APDC_IsolationWallShadow {{ VertexShader = "VertexAPDCIsolationWallShadow" PixelShader = "PixelAPDCIsolationWallShadow" }}
Effect APDC_IsolationPillar {{ VertexShader = "VertexPdxMeshStandard" PixelShader = "PixelPdxMeshStandard" Defines = {{ "EMISSIVE" }} DepthStencilState = "DepthStencilStateDisableTransparencyPassthrough" }}
Effect APDC_IsolationPillarShadow {{ VertexShader = "VertexPdxMeshStandardShadow" PixelShader = "PixelPdxMeshStandardShadow" }}
# APDC_ISOLATION_WALL_END
'''
    import isolation_wall_joints as joints
    if joints.enabled():
        appendix=appendix.replace('# APDC_ISOLATION_WALL_END',joints.shader_append(source+appendix)+'# APDC_ISOLATION_WALL_END')
    return source+appendix
