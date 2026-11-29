"""Build APDC's editable decorative city blocks in Blender."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from math import cos, pi, sin
from pathlib import Path
from random import Random
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from city_block_layouts import BLOCKS


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'art_source/city_blocks'
BLENDER = Path('D:/APDC_ArtTools/blender-4.2.23-windows-x64/blender.exe')
FILENAME = 'APDC_city_blocks.blend'
PITCH = 2.0
EDGE = .96

REGIONS = {
    'temperate': ('温带街区', 'gable', 'sill', (.53, .38, .28), (.26, .106, .077), .38),
    'cold': ('寒冷多雪', 'steep', 'vestibule', (.58, .53, .43), (.086, .127, .15), .48),
    'dry': ('炎热干燥', 'parapet', 'brise_soleil', (.69, .49, .28), (.51, .37, .22), .19),
    'monsoon': ('湿热季风', 'hip', 'arcade', (.53, .54, .50), (.15, .255, .218), .41),
    'humid': ('湿热沿海', 'deep_eaves', 'porch', (.61, .50, .39), (.28, .16, .105), .42),
}
EMISSION = {
    'lit_warm': ((1.0,.46,.17),2.5),
    'lit_cool': ((.52,.76,1.0),2.0),
    'lamp': ((1.0,.69,.34),4.8),
}


def materials(region):
    from government_building_model import material

    _, _, _, walls, roof, green = REGIONS[region]
    palette = {
        'walls': (walls, .78, 0),
        'lighter': (tuple(min(.87, v*1.18+.05) for v in walls), .74, 0),
        'darker': (tuple(v*.76 for v in walls), .78, 0),
        'roof': (roof, .69, .12),
        'concrete': ((.57, .56, .50), .72, 0),
        'masonry': ((.43, .42, .39), .86, 0),
        'metal': ((.19, .23, .25), .51, .34),
        'industrial': ((.30, .38, .40), .68, .16),
        'frame': ((.085, .097, .100), .56, .32),
        'glazing': ((.109, .223, .263), .29, .31),
        'glazing_light': ((.23, .371, .423), .35, .22),
        'glazing_dark': ((.06, .122, .147), .33, .24),
        'warm_window': ((.53, .37, .195), .48, .06),
        'lit_warm': ((.17, .245, .254), .35, .19),
        'lit_cool': ((.15, .268, .319), .34, .24),
        'lamp': ((.68, .66, .59), .42, 0),
        'asphalt': ((.15, .165, .17), .89, 0),
        'pavement': ((.45, .455, .42), .88, 0),
        'pavers': ((.52, .47, .39), .91, 0),
        'marking': ((.81, .76, .59), .70, 0),
        'grass': ((green*.72, green, green*.49), .96, 0),
        'canopy': ((green*.47, green*.75, green*.35), .94, 0),
        'canopy_light': ((green*.76, green, green*.51), .94, 0),
        'bark': ((.27, .204, .146), .88, 0),
    }
    result = {}
    for key,value in palette.items():
        mat,shader = material(f'{region} | {key}',*value)
        mat.use_fake_user = True
        if key in EMISSION:
            color,strength = EMISSION[key]
            shader.inputs['Emission Color'].default_value=(*color,1)
            driver=shader.inputs['Emission Strength'].driver_add('default_value').driver
            driver.expression=f'{strength} * (frame >= 2)'
        result[key]=mat
    return result


class LocalBuilding:
    """Architectural pieces built in the building's local frame."""

    def __init__(self, group, palette, building, number):
        from government_building_model import Geometry

        self.building = building
        self.angle = building.turn*pi/2
        self.parts = {part: Geometry(f'{number:02d} | {building.kind} | {part}', group, palette)
                      for part in ('楼体', '屋顶', '窗与立面', '气候构件', '灯光面')}

    def box(self, part, x, y, w, d, bottom, top, material):
        assert w > 0 and d > 0 and top > bottom
        self.parts[part].box(x-w/2, x+w/2, y-d/2, y+d/2, bottom, top, material)

    def mass(self, x, y, w, d, bottom, top, finish):
        self.box('楼体', x, y, w, d, bottom, top, finish)

    def face_strip(self, part, side, w, d, value, span, z, height, key, projection=.013):
        if side < 2:
            y = (-1 if side == 0 else 1)*(d/2 + projection*.35)
            self.box(part, value, y, span, projection, z, z+height, key)
        else:
            x = (-1 if side == 2 else 1)*(w/2 + projection*.35)
            self.box(part, x, value, projection, span, z, z+height, key)

    def facade_surface(self, side, w, d, value, span, z, height, key, offset):
        a, b = value-span/2, value+span/2
        top = z+height
        if side < 2:
            y = (-1 if side==0 else 1)*(d/2+offset)
            points = [(a,y,z),(b,y,z),(b,y,top),(a,y,top)]
            faces = [(0,1,2,3) if side==0 else (3,2,1,0)]
        else:
            x = (-1 if side==2 else 1)*(w/2+offset)
            points = [(x,a,z),(x,b,z),(x,b,top),(x,a,top)]
            faces = [(3,2,1,0) if side==2 else (0,1,2,3)]
        part='灯光面' if key in EMISSION else '窗与立面'
        self.parts[part].add(points,faces,key)

    def finish(self, anchor=None):
        b = self.building
        c, s = cos(self.angle), sin(self.angle)
        for part in self.parts.values():
            if part.faces:
                part.vertices = [(b.x+x*c-y*s, b.y+x*s+y*c, z) for x,y,z in part.vertices]
                part.finish()["building_anchor"] = (b.x, b.y) if anchor is None else anchor


def roof(obj, w, d, top, shape):
    layer = obj.parts['屋顶']
    if shape == 'sawtooth':
        length = d/3
        for index in range(3):
            a = -d/2+index*length
            b = a+length
            peak = b-.024
            height = .077
            layer.add([(-w/2,a,top),(w/2,a,top),(w/2,peak,top+height),
                       (-w/2,peak,top+height),(-w/2,b,top),(w/2,b,top)],
                      [(0,1,2,3),(0,3,4),(1,5,2)],'roof')
            layer.add([(-w/2,peak,top+height),(w/2,peak,top+height),
                       (w/2,b,top),(-w/2,b,top)],[(0,1,2,3)],'glazing')
        return

    if shape == 'parapet':
        obj.box('屋顶', 0, 0, w+.012, d+.012, top-.004, top+.018, 'roof')
        for sign in (-1, 1):
            obj.box('屋顶', 0, sign*d*.48, w+.012, .017, top+.015, top+.051, 'lighter')
            obj.box('屋顶', sign*w*.48, 0, .017, d-.018, top+.015, top+.051, 'lighter')
        obj.box('屋顶', w*.22, d*.17, w*.22, d*.24, top+.016, top+.050, 'metal')
        return

    eave = .032 if shape == 'deep_eaves' else .017
    ridge_height = min(d*.59,.215) if shape == 'steep' else min(d*.35,.14)
    a, b = w/2+eave, d/2+eave
    inset = min(a*.29, b*.46) if shape in ('hip', 'deep_eaves') else 0
    layer.add([(-a,-b,top), (a,-b,top), (a,b,top), (-a,b,top),
               (-a+inset,0,top+ridge_height), (a-inset,0,top+ridge_height)],
              [(3,2,1,0), (0,1,5,4), (1,2,5), (2,3,4,5), (3,0,4)], 'roof')
    for sign in (-1, 1):
        obj.box('屋顶', 0, sign*b, 2*a, .013, top-.009, top+.010, 'metal')
    if w < .62 and shape in ('gable', 'steep'):
        obj.box('屋顶', w*.25, d*.14, .035, .035, top+.019, top+ridge_height+.025, 'masonry')


def windows(obj, w, d, h, kind, number, *, bottom=.042):
    glazed = kind == 'office'
    housing_group = kind in ('slab', 'point', 'mixed')
    commercial = kind in ('shop', 'mid_shop', 'mixed')
    rows = max(1, round((h-bottom) / (.105 if glazed else .142)))
    floor = (h-bottom) / rows
    rng = Random(f'{kind}:{obj.building.x}:{obj.building.y}:{w}:{d}:{h}:{number}')
    for side, length in enumerate((w,w,d,d)):
        bays = max(1, round(length / (.112 if glazed else .159)))
        bay = length / bays
        for row in range(rows):
            for col in range(bays):
                selection = rng.randrange(19)
                shop = row == 0 and commercial and side < 2
                value = (col+.5)*bay - length/2
                shade = ('warm_window' if selection == 11 and not glazed else
                         'glazing_light' if selection % 3 == 0 else
                         'glazing_dark' if selection % 5 == 0 else 'glazing')
                if selection < (10 if shop else 4 if glazed else 7):
                    shade = 'lit_cool' if glazed or shop and selection%3==0 else 'lit_warm'
                pane_width = bay * (.88 if glazed or shop else .58)
                pane_height = floor * (.76 if glazed or shop else .55)
                sill = bottom + row*floor + floor*(.07 if shop else .24)
                obj.facade_surface(side,w,d,value,pane_width+.009,sill-.003,pane_height+.006,'frame',.002)
                obj.facade_surface(side,w,d,value,pane_width,sill,pane_height,shade,.003)
                if housing_group and row > 0 and side < 2 and (col+number)%3 == 0:
                    obj.face_strip('窗与立面',side,w,d,value,bay*.73,sill-.018,.018,'concrete',.039)
            if glazed or housing_group and side < 2 and row%2 == 1:
                obj.facade_surface(side,w,d,0,length-.010,bottom+(row+1)*floor-.009,.012,'metal',.004)


def entrances(obj, w, d, kind, number):
    spans = {
        'house': (0,), 'duplex': (-.25,.25), 'row': tuple((j+.5)/max(1,round(w/.25))-.5
                                                        for j in range(max(1,round(w/.25)))),
        'mid': (0,), 'slab': (-.30,.30), 'point': (0,),
    }
    for alignment in spans.get(kind, ()):
        x = alignment*w
        width = min(.052,w*.16)
        obj.facade_surface(0,w,d,x,width+.011,.033,.107,'frame',.004)
        obj.facade_surface(0,w,d,x,width,.039,.094,
                           ('roof','glazing_dark','metal')[number%3],.006)
        obj.box('气候构件',x,-d/2-.012,width+.025,.027,.021,.041,'masonry')


def climate_detail(obj, w, d, h, region, kind):
    _, _, climate, *_ = REGIONS[region]
    part = '气候构件'
    if climate == 'brise_soleil':
        for side in (0, 1):
            for level in range(1, max(2, int(h/.22))):
                obj.face_strip(part,side,w,d,0,w*.87,level*.18,.015,'lighter',.032)
    elif climate in ('arcade', 'porch'):
        obj.box(part,0,-d/2-.024,w*.87,.064,.129,.152,'roof')
        for col in (-.37, .37):
            obj.box(part,col*w,-d/2-.047,.017,.017,.025,.135,'lighter')
    elif climate == 'vestibule':
        obj.box(part,0,-d/2-.018,min(w*.42,.19),.053,.025,.142,'lighter')
        obj.box(part,0,-d/2-.048,min(w*.31,.13),.013,.046,.126,'glazing')
    elif kind not in ('office','shed','logistics'):
        obj.face_strip(part,0,w,d,0,min(w*.43,.22),.129,.018,'masonry',.030)


def build_building(group, palette, b, region, number):
    obj = LocalBuilding(group, palette, b, number)
    w,d,h,kind = b.width,b.depth,b.height,b.kind
    finish = ('walls','lighter','darker')[number % 3]
    roof_shape = REGIONS[region][1]
    shop_kind = kind in ('shop','mid_shop','mixed')
    obj.mass(0,0,w+.013,d+.013,.012,.043,'masonry')

    if kind in ('shed','logistics'):
        obj.mass(0,0,w,d,.043,h,'industrial' if kind=='shed' else 'lighter')
        roof(obj,w,d,h,'sawtooth' if kind=='shed' else 'parapet')
        count = max(1,round(w/.22))
        for i in range(count):
            t = (i+.5)*w/count-w/2
            obj.face_strip('窗与立面',0,w,d,t,w/count*.65,.071,h*.53,'frame',.019)
            obj.face_strip('窗与立面',0,w,d,t,w/count*.58,.074,h*.49,'metal',.026)
            obj.face_strip('窗与立面',1,w,d,t,w/count*.53,h*.65,h*.12,'glazing')
            if i%2==0:
                obj.facade_surface(1,w,d,t,w/count*.49,h*.66,h*.099,'lit_cool',.018)
                obj.facade_surface(0,w,d,t,.036,h*.69,.015,'lamp',.018)
        if kind=='logistics':
            obj.box('气候构件',0,-d/2-.025,w*.90,.075,h*.65,h*.72,'roof')

    elif kind == 'twin':
        plinth=.285
        obj.mass(0,0,w,d,.043,plinth,'concrete')
        windows(obj,w,d,plinth,'shop',number)
        obj.box('屋顶',0,0,w,d,plinth,plinth+.020,'pavers')
        for index, sign in enumerate((-1,1)):
            tower = type(b)(b.x+sign*.36,b.y+sign*.14,w*.36,d*.50,h-index*.20,'mixed')
            part = LocalBuilding(group,palette,tower,number+index+1)
            part.mass(0,0,tower.width,tower.depth,plinth, tower.height,finish)
            windows(part,tower.width,tower.depth,tower.height,'point',number+index,bottom=plinth)
            roof(part,tower.width,tower.depth,tower.height,'parapet')
            part.finish(anchor=(b.x, b.y))

    elif kind in ('office','mixed'):
        base_h = .24 if shop_kind else .185
        rw,rd = w*(.83 if shop_kind else .88), d*.85
        obj.mass(0,0,w,d,.043,base_h,'concrete')
        windows(obj,w,d,base_h,'shop',number)
        obj.box('屋顶',0,0,w+.013,d+.013,base_h,base_h+.013,'metal')
        obj.mass(0,0,rw,rd,base_h,h,'metal' if kind=='office' else finish)
        windows(obj,rw,rd,h,kind,number,bottom=base_h)
        roof(obj,rw,rd,h,'parapet')
        if kind=='office':
            obj.box('屋顶',0,0,rw*.53,rd*.55,h+.038,h+.10,'metal')
        climate_detail(obj,w,d,base_h,region,kind)

    else:
        obj.mass(0,0,w,d,.043,h,finish)
        windows(obj,w,d,h,kind,number)
        entrances(obj,w,d,kind,number)
        if kind=='duplex':
            obj.face_strip('窗与立面',0,w,d,0,.017,.043,h-.041,'lighter')
        if kind == 'row' and w > .63:
            for i in range(1,max(2,round(w/.25))):
                t=i*w/max(2,round(w/.25))-w/2
                for side in (0,1):
                    obj.face_strip('窗与立面',side,w,d,t,.015,.043,h-.043,'lighter')
        house_roof = kind in ('house','duplex','row','shop','mid','mid_shop')
        roof(obj,w,d,h,roof_shape if house_roof else 'parapet')
        climate_detail(obj,w,d,h,region,kind)
    obj.finish()


def footprint(b):
    w,d = (b.depth,b.width) if b.turn%2 else (b.width,b.depth)
    return b.x-w/2,b.y-d/2,b.x+w/2,b.y+d/2


def ground(group, palette, layout):
    from government_building_model import Geometry

    land = Geometry('道路 · 院落 · 绿化',group,palette)
    land.box(-EDGE,EDGE,-EDGE,EDGE,0,.009,'asphalt')
    theme=layout.ground
    fill = {'gardens':'grass','green':'grass','plaza':'pavers','lanes':'pavement',
            'court':'pavement','industrial':'asphalt'}[theme]
    land.box(-.856,.856,-.856,.856,.009,.015,'pavement')
    land.box(-.813,.813,-.813,.813,.015,.021,fill)
    blocks=[footprint(b) for b in layout.buildings]
    if theme in ('gardens','green','court','plaza'):
        for x,y in ((-.68,.68),(.67,.68),(-.67,-.67),(.68,-.68),(0,0),(-.18,.19),(.24,.33)):
            if any(x0-.09<x<x1+.09 and y0-.09<y<y1+.09 for x0,y0,x1,y1 in blocks):
                continue
            land.centred(x,y,.053,.018,.018,.066,'bark')
            land.column(x,y,[(.074,.035),(.118,.061),(.176,.041),(.201,.008)],
                        'canopy_light' if x*y<0 else 'canopy',sides=7)

    if theme in ('gardens','green','lanes'):
        for sign in (-1,1):
            land.box(-.030,.030,sign*.36-.39,sign*.36+.39,.022,.024,'pavers')
    if theme=='industrial':
        for i in range(4):
            a=-.40+i*.22
            land.box(a,a+.081,-.790,-.779,.022,.024,'marking')
    for sign in (-1,1):
        for step in (-.54,0,.54):
            land.box(step-.048,step+.048,sign*.929-.005,sign*.929+.005,.010,.012,'marking')
    for x,y in ((-.781,-.849),(.781,.849)):
        land.centred(x,y,.123,.010,.010,.216,'metal')
        land.centred(x,y,.232,.046,.025,.016,'metal')
        land.centred(x,y,.221,.035,.020,.008,'lamp')
    land.finish()


def make_model(bpy, block, region, palette, prefix='', *, buildings_only=False):
    name = f'{prefix}{block.layout} | {block.label}'
    group = bpy.data.collections.new(name)
    group.use_fake_user = True
    group['地区样式'] = REGIONS[region][0]
    group['布局'] = block.layout
    group['类别'] = block.family
    group['铺放间距'] = PITCH
    group['来源'] = 'tools/city_block_layouts.py'
    for a,b in combinations(block.buildings,2):
        x,y,X,Y=footprint(a)
        u,v,U,V=footprint(b)
        assert min(X,U)-max(x,u)<=.002 or min(Y,V)-max(y,v)<=.002, block.layout
    if not buildings_only:
        ground(group,palette,block)
    for i,b in enumerate(block.buildings,1):
        build_building(group,palette,b,region,i*10)
    return group


def stage(bpy, name, groups, facing, columns, spacing, rows, *, tiled=False, night=False):
    from mathutils import Vector
    from government_building_model import aim

    scene=bpy.data.scenes.new(name)
    gallery=bpy.data.collections.new(f'{name} | 阵列')
    scene.collection.children.link(gallery)
    cameras=bpy.data.collections.new(f'{name} | 摄影棚')
    scene.collection.children.link(cameras)
    direction=Vector(facing).normalized()
    camera=bpy.data.objects.new(f'{name} | Camera',bpy.data.cameras.new(name))
    cameras.objects.link(camera)
    camera.location=direction*42+Vector((0,0,.31))
    aim(camera,(0,0,.31))
    scene.camera=camera
    camera.data.type='ORTHO'
    camera.data.clip_end=180
    right = Vector((-facing[1],facing[0],0)).normalized() if facing[0] or facing[1] else Vector((1,0,0))
    forward=Vector((-right.y,right.x,0))
    for index, group in enumerate(groups):
        x=(index%columns-(columns-1)/2)*spacing[0]
        y=((rows-1)/2-index//columns)*spacing[1]
        if tiled:
            point=Vector((x,y,0))
        else:
            point=right*x + forward*y/direction.z
        inst=bpy.data.objects.new(group.name,None)
        gallery.objects.link(inst)
        inst.instance_type='COLLECTION'
        inst.instance_collection=group
        inst.location=point

    world=bpy.data.worlds.new(f'{name} | Studio')
    scene.world=world
    world.use_nodes=True
    world.node_tree.nodes['Background'].inputs[0].default_value=(.26,.42,.68,1) if night else (.70,.78,.85,1)
    world.node_tree.nodes['Background'].inputs[1].default_value=.17 if night else .36
    key = bpy.data.lights.new(f'{name} | Sun','SUN')
    key.energy=.32 if night else 2.4
    if night:
        key.color=(.58,.72,1)
    key.angle=.09
    light = bpy.data.objects.new(key.name,key)
    cameras.objects.link(light)
    light.location=(-12,-16,24)
    aim(light,(0,0,0))

    mesh=bpy.data.meshes.new(f'{name} | backdrop')
    mesh.from_pydata([(-80,-80,-.008),(80,-80,-.008),(80,80,-.008),(-80,80,-.008)],[],[(0,1,2,3)])
    floor=bpy.data.objects.new(mesh.name,mesh)
    cameras.objects.link(floor)
    from government_building_model import material
    background = (.15,.165,.17) if tiled else (.54,.58,.59)
    mesh.materials.append(material(f'{name} | backdrop',background,.95)[0])
    scene.render.engine='CYCLES'
    scene.cycles.samples=18 if night else 10
    scene.cycles.use_denoising=True
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    scene.view_settings.view_transform='AgX'
    scene.frame_end=2
    scene.timeline_markers.new('白天',frame=1)
    scene.timeline_markers.new('夜间亮灯',frame=2)
    scene.frame_set(2 if night else 1)
    if tiled:
        scene.render.resolution_x,scene.render.resolution_y=1580,1040
        camera.data.ortho_scale=8.9
    else:
        scene.render.resolution_x,scene.render.resolution_y=1950, max(490,rows*395)
        camera.data.ortho_scale=columns*spacing[0]+.07
    return scene


def validate(block, group, region):
    points=[]
    triangles=0
    emissive_faces=0
    for obj in group.objects:
        mesh=obj.data
        assert obj.type=='MESH' and mesh.materials and len(mesh.polygons)
        assert not mesh.validate(verbose=True), obj.name
        assert all(face.area>1e-10 for face in mesh.polygons), obj.name
        points.extend(tuple(obj.matrix_world@v.co) for v in mesh.vertices)
        mesh.calc_loop_triangles()
        triangles+=len(mesh.loop_triangles)
        emissive_faces+=sum(mesh.materials[face.material_index].name.rsplit(' | ',1)[-1] in EMISSION
                            for face in mesh.polygons)
    bounds=list(zip(*(tuple(round(fn(p),5) for p in zip(*points)) for fn in (min,max))))
    lengths=[round(high-low,5) for low,high in bounds]
    assert all(low>-.985 and high<.985 for low,high in bounds[:2]), (block.layout,bounds)
    assert bounds[2][0]==0 and lengths[2]<=4
    assert emissive_faces>0
    digest=sha256(repr(points).encode()).hexdigest()
    return {'id':block.layout,'name':block.label,'family':block.family,'region':region,
            'mesh_objects':len(group.objects),'triangles':triangles,'emissive_faces':emissive_faces,
            'native_dimensions_x_y_z':[lengths[0],lengths[2],lengths[1]],'geometry_sha256':digest}


def build(target, render, selected_region):
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    first=bpy.context.scene
    palettes={region: materials(region) for region in REGIONS}
    groups=[]
    rows=[]
    for index, block in enumerate(BLOCKS,1):
        region=selected_region or block.region
        group=make_model(bpy,block,region,palettes[region])
        group.asset_mark()
        group.asset_data.description = f'{block.family} / {REGIONS[region][0]}'
        group.asset_data.tags.new(block.family)
        groups.append(group)
        rows.append(validate(block,group,region))
        scene=bpy.data.scenes.new(f'{index:02d} {block.label}')
        scene.collection.children.link(group)
        scene['APDC_native_axes']='Blender X, Z, Y'
        scene.frame_end=2
        scene.timeline_markers.new('白天',frame=1)
        scene.timeline_markers.new('夜间亮灯',frame=2)
    assert len(BLOCKS)==len({row['geometry_sha256'] for row in rows})==25
    assert sorted(Counter(b.family for b in BLOCKS).values()) == [3,3,3,4,4,4,4]

    swatches=[make_model(bpy,BLOCKS[3],region,palettes[region],f'{region} | ') for region in REGIONS]
    for group,region in zip(swatches,REGIONS,strict=True):
        validate(BLOCKS[3],group,region)
    tiled=[groups[i] for i in (0,4,22,7,19,23,3,16,12)]
    variants={
        'overview':stage(bpy,'街区目录',groups,(5,-8,7.4),5,(3.10,3.13),5),
        'plan':stage(bpy,'街区俯视',groups,(0,0,1),5,(3.10,3.13),5),
        'regions':stage(bpy,'地域构件',swatches,(5,-8,6),5,(3.10,3.13),1),
        'streets':stage(bpy,'连续铺放',tiled,(6,-8,4.8),3,(PITCH,PITCH),3,tiled=True),
        'night':stage(bpy,'夜间目录',groups,(5,-8,7.4),5,(3.10,3.13),5,night=True),
        'night_streets':stage(bpy,'低角度夜景',tiled,(6,-8,4.8),3,(PITCH,PITCH),3,tiled=True,night=True),
    }
    scene=variants['overview']
    bpy.context.window.scene=scene
    bpy.data.scenes.remove(first)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                space=area.spaces.active
                space.region_3d.view_perspective='CAMERA'
                space.overlay.show_overlays=False
                space.shading.color_type='MATERIAL'
    target.mkdir(parents=True,exist_ok=True)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(target/FILENAME),compress=True)
    report={'model_count':len(rows),'family_counts':dict(Counter(b.family for b in BLOCKS)),
            'tile_pitch':PITCH,'climate_samples':list(REGIONS),'day_frame':1,'night_frame':2,'models':rows}
    (target/'model-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
    if render:
        previews=target/'renders'
        previews.mkdir(exist_ok=True)
        for key,shot in variants.items():
            bpy.context.window.scene=shot
            shot.frame_set(shot.frame_current)
            shot.render.filepath=str(previews/f'{key}.png')
            bpy.ops.render.render(write_still=True)
    print(f'Validated {len(rows)} city blocks and {len(swatches)} region samples',flush=True)


def caption_previews(output):
    from PIL import Image, ImageDraw, ImageFont

    font_path=Path('C:/Windows/Fonts/msyh.ttc')
    label_font=ImageFont.truetype(str(font_path),24)
    title_font=ImageFont.truetype(str(font_path),39)
    text_color='#192b32'
    captions={
        'overview':('APDC 城市街区目录','25 个基础布局 · 7 类街区 · Blender 斜视渲染'),
        'plan':('APDC 城市街区俯视','25 个基础布局 · 统一边界与街巷轮廓'),
        'regions':('同一排屋街区的地域构件','五种示例搭配 · 屋顶、立面和气候构件'),
        'streets':('九个街区的低角度拼铺','2.00 单位铺放间距 · Blender 连续布局示例'),
        'night':('APDC 城市街区夜间目录','25 个街区 · 住宅暖光、商务冷光与街灯'),
        'night_streets':('城市街区低角度夜景','楼窗、装卸区和街灯 · Blender 夜间渲染'),
    }
    for key,(title,subtitle) in captions.items():
        path=output/'renders'/f'{key}.png'
        with Image.open(path) as source:
            shot=source.convert('RGB')
        canvas=Image.new('RGB',(shot.width,shot.height+125),'#edf1ee')
        canvas.paste(shot,(0,125))
        ink=ImageDraw.Draw(canvas)
        ink.text((42,26),title,font=title_font,fill=text_color)
        ink.text((44,80),subtitle,font=label_font,fill='#4c6570')
        ink.rectangle((0,121,shot.width,124),fill='#67968b')
        if key in ('overview','plan','night'):
            labels=[f'{i:02d}  {block.label}' for i,block in enumerate(BLOCKS,1)]
            for i,label in enumerate(labels):
                x=(i%5+.5)*shot.width/5
                y=125+(i//5+1)*shot.height/5-42
                ink.text((x,y),label,anchor='mt',font=label_font,
                         fill='#e6f1f2' if key=='night' else text_color)
        elif key=='regions':
            for i,(label,*_) in enumerate(REGIONS.values()):
                x=(i+.5)*shot.width/5
                ink.text((x,125+shot.height-72),label,anchor='mt',font=label_font,fill=text_color)
        canvas.save(path,optimize=True)


def main():
    embedded='--' in sys.argv
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender',type=Path,default=BLENDER)
    parser.add_argument('--output',type=Path,default=OUTPUT)
    parser.add_argument('--region',choices=REGIONS)
    parser.add_argument('--render',action='store_true')
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if embedded else None)
    if embedded:
        build(args.output.resolve(),args.render,args.region)
        return
    target=args.output.resolve()
    if args.region and target==OUTPUT:
        parser.error('--region requires a separate --output directory')
    command=[str(args.blender),'--background','--factory-startup','--python-exit-code','1',
             '--python',str(Path(__file__).resolve()),'--','--output',str(target)]
    if args.region:
        command.extend(['--region',args.region])
    if args.render:
        command.append('--render')
    subprocess.run(command,check=True)
    if args.render:
        caption_previews(target)


if __name__ == '__main__':
    main()
