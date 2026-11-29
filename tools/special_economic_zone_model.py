"""Build the unbranded faceted glass tower used for the special economic zone."""

import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from basic_education_research_center_model import round_profile, ring
from civilian_industrial_complex_model import dimensions
from medical_complex_model import beam, mesh_object
from supercomputer_complex_model import (
    box, collection, material, save_studio_model, set_view, studio,
)

SOURCE = TOOLS.parent/'art_source'/'special_economic_zone'
HALF_WIDTH = .160
ROOF_RADIUS = .154
PODIUM_TOP = .217
ROOF_Z = 1.622


def curtain_glass(name, lower, upper, floor_pitch=.0178, bay_pitch=.019, podium=False):
    surface = material(name,upper,.27,.31)
    nodes,links = surface.node_tree.nodes,surface.node_tree.links
    shader = nodes.get('Principled BSDF')
    shader.inputs['Coat Weight'].default_value = .27
    shader.inputs['Coat Roughness'].default_value = .19
    uv = nodes.new('ShaderNodeTexCoord').outputs['UV']
    split = nodes.new('ShaderNodeSeparateXYZ')
    links.new(uv,split.inputs[0])
    u,v = split.outputs[:2]

    def math_value(op,a,b=None):
        node = nodes.new('ShaderNodeMath')
        node.operation = op
        for value,socket in zip((a,b),node.inputs):
            if isinstance(value,bpy.types.NodeSocket):
                links.new(value,socket)
            elif value is not None:
                socket.default_value = value
        return node.outputs[0]

    def tone(weight,a,b):
        node = nodes.new('ShaderNodeMixRGB')
        links.new(weight,node.inputs[0])
        for value,socket in zip((a,b),node.inputs[1:]):
            if isinstance(value,bpy.types.NodeSocket):
                links.new(value,socket)
            else:
                socket.default_value = (*value,1)
        return node.outputs[0]

    col = math_value('MULTIPLY',u,1/bay_pitch)
    row = math_value('MULTIPLY',v,1/floor_pitch)
    cell = nodes.new('ShaderNodeCombineXYZ')
    links.new(math_value('FLOOR',col),cell.inputs['X'])
    links.new(math_value('FLOOR',row),cell.inputs['Y'])
    noise = nodes.new('ShaderNodeTexWhiteNoise')
    links.new(cell.outputs[0],noise.inputs['Vector'])
    variance = tone(noise.outputs['Value'],lower,upper)

    # Horizontal slab edges and narrow continuous vertical mullions.
    horizontal = math_value('LESS_THAN',math_value('FRACT',row),.095)
    vertical = math_value('LESS_THAN',math_value('FRACT',col),.049 if not podium else .084)
    variance = tone(horizontal,variance,(.33,.44,.52) if not podium else (.46,.51,.52))
    variance = tone(vertical,variance,(.112,.192,.252) if not podium else (.53,.58,.58))
    if not podium:
        service = math_value('MULTIPLY',math_value('GREATER_THAN',v,1.312),
                             math_value('LESS_THAN',v,1.426))
        fin = math_value('LESS_THAN',math_value('FRACT',math_value('MULTIPLY',u,155)),.32)
        variance = tone(math_value('MULTIPLY',service,fin),variance,(.062,.115,.157))
    links.new(variance,shader.inputs['Base Color'])
    return surface


def facets(group, edges, lower, roof, glazing, trim):
    vertices = lower+roof
    faces = []
    directions = []
    for i in range(4):
        j = (i+1)%4
        faces.extend([(i,j,4+i),(j,4+j,4+i)])
        directions.extend((Vector(lower[j])-Vector(lower[i]),Vector(roof[j])-Vector(roof[i])))
    ob = mesh_object(group,'四个正向与四个倒向的整幅玻璃切面',vertices,faces,glazing)
    uv = ob.data.uv_layers.new(name='楼层和竖梃的实际间距')
    for face,direction in zip(ob.data.polygons,directions):
        face.material_index = (face.index+face.index//2)%len(glazing)
        tangent = direction.normalized()
        for loop,idx in zip(face.loop_indices,face.vertices):
            x,y,z = vertices[idx]
            uv.data[loop].uv = (x*tangent.x+y*tangent.y+.37,z)
    for i in range(4):
        j = (i+1)%4
        for start in (lower[i],lower[j]):
            beam(edges,'沿斜切面上升的细银边',start,roof[i],.0029,.0028,trim)


def podium(group, wall, glass, trim, dark):
    box(group,'与塔身齐平的首层幕墙', (0,0,.1085),(.320,.320,.217),wall)
    box(group,'幕墙和塔身间的水平金属腰线',(0,0,.217),(.321,.321,.0037),trim)
    for side in (-1,1):
        for i in range(19):
            p = (i-9)*.017
            z = .111
            box(group,'首层细直的金属竖板',(p,side*.1607,z),(.0018,.0017,.210),trim)
            box(group,'首层细直的金属竖板',(side*.1607,p,z),(.0017,.0018,.210),trim)
    box(group,'街面内凹式深色入口框',(-.023,-.162,.032),(.128,.009,.064),dark)
    for i in range(5):
        x = -.023+(i-2)*.024
        box(group,'塔楼玻璃门扇',(x,-.168,.030),(.020,.004,.051),glass)
    box(group,'与门厅相连的薄铝雨棚',(-.023,-.170,.066),(.137,.022,.0048),trim)


def antenna(group, steel, rim, dark):
    origin = (0,0)
    ring(group,'屋顶圆形设备台',origin,.101,ROOF_Z,1.634,steel,40)
    ring(group,'圆形机务层深色外圈',origin,.095,1.634,1.650,dark,40)
    ring(group,'圆形设备台上沿',origin,.101,1.650,1.656,rim,40)
    for i in range(24):
        angle = i*math.tau/24
        dx,dy = math.cos(angle),math.sin(angle)
        beam(group,'圆形冠部竖杆',(.096*dx,.096*dy,1.632),(.096*dx,.096*dy,1.652),
             .0019,.0019,steel)
    round_profile(group,'分段收细的屋顶尖塔',origin,
                  [(.019,1.655),(.017,1.681),(.010,1.738),(.009,1.794),
                   (.007,1.856),(.0057,1.919),(.0044,1.983),(.0028,2.016),(.0008,2.047)],
                  steel,14)
    for z,radius in ((1.737,.014),(1.788,.012),(1.831,.010),(1.877,.009),
                     (1.919,.0078),(1.959,.0067),(1.995,.0049)):
        ring(group,'尖塔沿高处分段的套箍',origin,radius,z,z+.0042,rim,14)
    for i in range(4):
        angle = i*math.tau/4+math.pi/4
        dx,dy = math.cos(angle),math.sin(angle)
        beam(group,'尖塔下部的斜向支撑',(.074*dx,.074*dy,1.655),(0,0,1.742),
             .0016,.0016,steel)


def building(scene):
    model = collection(scene,'经济特区')
    entry = collection(scene,'01｜首层入口与金属幕墙',model)
    glass = collection(scene,'02｜塔楼八面斜切玻璃',model)
    edges = collection(scene,'03｜幕墙银色收边和屋顶',model)
    spire = collection(scene,'04｜圆形冠部与塔尖',model)
    aluminium = material('干净的银灰阳极铝',(.62,.706,.74),.39,.37)
    soft_metal = material('暖灰色天线和金属环',(.368,.417,.424),.45,.29)
    dark = material('深蓝灰色裙部结构',(.077,.109,.123),.55,.18)
    deck = material('深色顶层设备屋面',(.132,.182,.210),.68)
    entrance_glass = material('首层深蓝灰色入口玻璃',(.085,.168,.205),.23,.27)
    panel = curtain_glass('首层浅绿灰板与连续的竖条',(.252,.315,.321),(.379,.443,.440),
                          floor_pitch=.040,bay_pitch=.017,podium=True)
    colours = [
        ('阴面蓝钢色玻璃',(.087,.172,.250),(.147,.272,.365)),
        ('明面银蓝色玻璃',(.164,.262,.335),(.270,.419,.527)),
        ('灰蓝反光幕墙',(.117,.223,.306),(.200,.352,.461)),
        ('冷蓝色斜窗面',(.090,.197,.298),(.178,.332,.444)),
    ]
    curtain = [curtain_glass(name,base,upper) for name,base,upper in colours]
    podium(entry,panel,entrance_glass,aluminium,dark)

    a,r = HALF_WIDTH,ROOF_RADIUS
    lower = [(-a,-a,PODIUM_TOP),(a,-a,PODIUM_TOP),(a,a,PODIUM_TOP),(-a,a,PODIUM_TOP)]
    roof = [(0,-r,ROOF_Z),(r,0,ROOF_Z),(0,r,ROOF_Z),(-r,0,ROOF_Z)]
    facets(glass,edges,lower,roof,curtain,aluminium)
    vertices = [(x,y,z) for z in (ROOF_Z-.006,ROOF_Z) for x,y,_ in roof]
    mesh_object(edges,'菱形顶层与窄银色压边',vertices,
                [(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7),(4,5,6,7),
                 (3,2,1,0)],[deck,aluminium]).data.polygons.foreach_set(
                     'material_index',[1,1,1,1,0,0])
    for v,w in zip(roof,roof[1:]+roof[:1]):
        beam(edges,'屋顶外侧细银沿',v,w,.0031,.0032,aluminium)
    antenna(spire,soft_metal,aluminium,dark)

    model['建筑名称'] = '经济特区'
    model['规划建筑槽'] = '共享建筑槽'
    model['地图布置'] = '每座对应一栋模型'
    return model


def build():
    renders = SOURCE/'renders'
    renders.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '经济特区｜模型预览'
    model = building(scene)
    camera = studio(scene)
    scene.render.resolution_x,scene.render.resolution_y = 940,1210
    scene.cycles.samples = 32
    metrics = dimensions(model,limits=(.40,2.05,.40))
    views = [
        ('01_塔楼斜视',(3.35,-6.45,1.61),2.26,(0,0,.995)),
        ('02_斜切幕墙与塔冠',(-4.28,-5.42,3.28),2.28,(0,0,.997)),
    ]
    set_view(camera,*views[0][1:])
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector((0,0,.98))
                space.region_3d.view_distance = 3.75
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model, camera, metrics, SOURCE/'经济特区.blend')
    for name,location,scale,target in views:
        set_view(camera,location,scale,target)
        scene.render.filepath = str(renders/(name+'.png'))
        bpy.ops.render.render(write_still=True)
    (SOURCE/'model-validation.json').write_text(
        json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('SPECIAL_ECONOMIC_ZONE_MODEL',json.dumps(metrics),flush=True)


if __name__ == '__main__':
    build()
