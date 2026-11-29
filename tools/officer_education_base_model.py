"""Build the officer education base as an editable faceted building model."""

import json
import math
from pathlib import Path
import random
import sys

import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from civilian_industrial_complex_model import dimensions
from medical_complex_model import beam, mesh_object
from supercomputer_complex_model import (
    align_to_ground, box, collection, material, save_studio_model, set_view, studio,
)

SOURCE = TOOLS.parent / 'art_source' / 'officer_education_base'
SPIRES = 17
HIP = .716
EAVE = .219
SHOULDER = .679
APEX = 1.214


def folded_aluminium(name, base_color):
    surface = material(name, base_color, .38, .27)
    nodes, links = surface.node_tree.nodes, surface.node_tree.links
    coord = nodes.new('ShaderNodeTexCoord')
    split = nodes.new('ShaderNodeSeparateXYZ')
    links.new(coord.outputs['UV'], split.inputs[0])
    rows = nodes.new('ShaderNodeMath')
    rows.operation = 'MULTIPLY'
    rows.inputs[1].default_value = 11.3
    links.new(split.outputs['Y'], rows.inputs[0])
    phase = nodes.new('ShaderNodeMath')
    phase.operation = 'FRACT'
    links.new(rows.outputs[0], phase.inputs[0])
    narrow_joint = nodes.new('ShaderNodeMath')
    narrow_joint.operation = 'LESS_THAN'
    narrow_joint.inputs[1].default_value = .024
    links.new(phase.outputs[0], narrow_joint.inputs[0])
    mix = nodes.new('ShaderNodeMixRGB')
    mix.inputs[1].default_value = (*base_color,1)
    mix.inputs[2].default_value = tuple(value*.57 for value in base_color)+(1,)
    links.new(narrow_joint.outputs[0], mix.inputs[0])
    links.new(mix.outputs[0], nodes.get('Principled BSDF').inputs['Base Color'])
    return surface


def metal_surface(group, name, polygons, materials):
    vertices, faces, finishes = [], [], []
    for polygon, finish in polygons:
        faces.append(tuple(range(len(vertices), len(vertices)+len(polygon))))
        vertices.extend(polygon)
        finishes.append(finish)
    ob = mesh_object(group,name,vertices,faces,materials)
    uv = ob.data.uv_layers.new(name='折板沿高度分缝')
    for face,finish in zip(ob.data.polygons,finishes):
        face.material_index = finish
        for corner,vertex in zip(face.loop_indices,face.vertices):
            x,y,z = vertices[vertex]
            uv.data[corner].uv = (x+y*.12,z)
    return ob


def side_glass(group,name,triangle,surface):
    ob = mesh_object(group,name,triangle,[(0,1,2)],[surface])
    uv = ob.data.uv_layers.new(name='三角玻璃分格')
    for loop,vertex in enumerate(triangle):
        uv.data[loop].uv = (vertex[0],vertex[2])


def glass_grid():
    surface = material('深蓝灰三角侧窗与金属格',(.035,.085,.123),.22,.32)
    nodes,links = surface.node_tree.nodes,surface.node_tree.links
    coord = nodes.new('ShaderNodeTexCoord')
    cells = nodes.new('ShaderNodeTexBrick')
    cells.offset = .12
    cells.inputs['Scale'].default_value = 68
    cells.inputs['Brick Width'].default_value = .95
    cells.inputs['Row Height'].default_value = .88
    cells.inputs['Mortar Size'].default_value = .057
    cells.inputs['Mortar Smooth'].default_value = .021
    cells.inputs['Color1'].default_value = (.025,.056,.086,1)
    cells.inputs['Color2'].default_value = (.078,.154,.184,1)
    cells.inputs['Mortar'].default_value = (.167,.201,.218,1)
    links.new(coord.outputs['UV'],cells.inputs['Vector'])
    links.new(cells.outputs['Color'],nodes.get('Principled BSDF').inputs['Base Color'])
    return surface


def folded_sides(skins, frames, base_frames, metals, trim, glazing):
    pitch = 2*HIP/(SPIRES-1)
    for side in (-1,1):
        polygons = []
        for i in range(SPIRES-1):
            x = -HIP+i*pitch
            next_x = x+pitch
            peak = (x,0,APEX)
            peak_next = (next_x,0,APEX)
            valley = (x+pitch*.52,0,.922)
            ha = (x,side*.205,SHOULDER)
            hm = (x+pitch*.52,side*.172,SHOULDER)
            hb = (next_x,side*.205,SHOULDER)
            foot = (x,side*.389,EAVE)
            foot_next = (next_x,side*.389,EAVE)
            knee = (x+pitch*.63,side*.331,.383)
            cell = [
                ((ha,hm,peak),0),((hm,valley,peak),1),
                ((hm,hb,peak_next),0),((hm,peak_next,valley),2),
                ((foot,knee,ha),1),((knee,hm,ha),0),
                ((knee,foot_next,hb),2),((knee,hb,hm),0),
            ]
            polygons.extend((p if side == -1 else tuple(reversed(p)),m) for p,m in cell)
            triangle = (foot,foot_next,knee)
            side_glass(skins,'下沿嵌入式三角玻璃',
                       triangle if side == -1 else tuple(reversed(triangle)),glazing)
            for a,b in ((foot,knee),(knee,foot_next),(knee,hm)):
                beam(frames,'折板下半部银色收边',a,b,.0035,.0035,trim)
            for a,b in ((ha,hm),(hm,hb),(peak,valley),(valley,peak_next),(hm,peak_next)):
                beam(frames,'折线与尖塔包边',a,b,.0032,.0032,trim)
            beam(frames,'主尖塔的铝边',ha,peak,.0035,.0035,trim)
            beam(frames,'下层斜折板结构边',foot,ha,.0043,.0043,trim)
        last_foot = (HIP,side*.389,EAVE)
        last_shoulder = (HIP,side*.205,SHOULDER)
        beam(frames,'端部尖塔的铝边',last_shoulder,(HIP,0,APEX),.0035,.0035,trim)
        beam(frames,'端部斜折板结构边',last_foot,last_shoulder,.0043,.0043,trim)
        metal_surface(skins,'连续三角银色折板',polygons,metals)
        box(base_frames,'整排折板下檐铝轨',(0,side*.389,.219),
            (2*HIP+.010,.012,.009),trim)


def end_gable(group, structure, side, metals, dark_glass, frame, bright):
    x = side*(HIP-.004)
    height_rows = [(.226,.357),(.415,.276),(.676,.168),(.997,.044),(1.118,.007)]
    metal_profile = [(.216,.390),(.413,.309),(.678,.204),(1.055,.063),(APEX,0)]
    for sign in (-1,1):
        polygons = []
        for a,b in zip(range(len(height_rows)-1),range(1,len(height_rows))):
            z0,w0 = height_rows[a]
            z1,w1 = height_rows[b]
            z2,w2 = metal_profile[a]
            z3,w3 = metal_profile[b]
            points = [(x,sign*w0,z0),(x,sign*w2,z2),(x,sign*w3,z3),(x,sign*w1,z1)]
            polygons.append((points if sign*side == 1 else points[::-1],0 if sign == -1 else 1))
        metal_surface(structure,'山墙两侧的银色折板收口',polygons,metals)
        for (z1,w1),(z2,w2) in zip(height_rows,height_rows[1:]):
            beam(group,'三角玻璃山墙斜向主框',(x+side*.003,sign*w1,z1),
                 (x+side*.003,sign*w2,z2),.007,.006,frame)

    contour = [(x,w,z) for z,w in height_rows]+[(x,-w,z) for z,w in reversed(height_rows)]
    mesh_object(group,'三角山墙整片深色基底',contour,
                [tuple(range(len(contour))) if side == 1 else tuple(reversed(range(len(contour))))],
                [dark_glass[0]])
    cap = [(x,-.007,1.118),(x,.007,1.118),(x,0,APEX)]
    metal_surface(structure,'山墙尖端金属收口',[(cap if side == 1 else cap[::-1],0)],metals)
    rng = random.Random(58 if side == 1 else 69)
    panel_surfaces = []
    vertices = []
    faces = []
    for (z1,w1),(z2,w2) in zip(height_rows,height_rows[1:]):
        rows = max(1,round((z2-z1)/.065))
        for j in range(rows):
            zlo = z1+(z2-z1)*j/rows
            zhi = z1+(z2-z1)*(j+1)/rows
            wa = w1+(w2-w1)*j/rows
            wb = w1+(w2-w1)*(j+1)/rows
            bays = max(2,round((wa+wb)/.033))
            for i in range(bays):
                t1,t2 = 2*(i+.021)/bays-1,2*(i+.979)/bays-1
                points = [(x+side*.001,wa*t1,zlo+.0014),(x+side*.001,wa*t2,zlo+.0014),
                          (x+side*.001,wb*t2,zhi-.0014),(x+side*.001,wb*t1,zhi-.0014)]
                n = len(vertices)
                vertices.extend(points)
                faces.append(tuple(range(n,n+4)) if side == 1 else tuple(range(n+3,n-1,-1)))
                panel_surfaces.append(rng.randrange(1,len(dark_glass)))
            box(group,'玻璃山墙层间细横梁',(x+side*.002,0,zlo),
                (.003,wa*2,.0025),frame)
    panels = mesh_object(group,'深蓝三角幕墙的玻璃分片',vertices,faces,dark_glass)
    for face,index in zip(panels.data.polygons,panel_surfaces):
        face.material_index = index

    for k in range(-8,9):
        y = k*.038
        high = .226
        for (z1,w1),(z2,w2) in zip(height_rows,height_rows[1:]):
            if abs(y) <= w2:
                high = z2
            elif abs(y) < w1:
                high = z1+(z2-z1)*(w1-abs(y))/(w1-w2)
                break
        if high > .236:
            box(group,'贯通山墙的纵向细梃',(x+side*.0025,y,(.226+high)/2),
                (.0032,.0028,high-.226),bright)
    box(group,'山墙底部门框',(x+side*.007,0,.260),(.011,.122,.077),frame)
    for y in (-.031,.031):
        box(group,'入口玻璃门扇',(x+side*.013,y,.261),(.003,.054,.068),dark_glass[2])
    box(group,'入口钢制门楣',(x+side*.015,0,.303),(.015,.190,.006),bright)


def stairs(group,side,concrete,metal):
    rise = .101
    stair_start, stair_end = .736,.923
    steps = 12
    box(group,'山墙入口平台',(side*.715,0,.212),(.094,.367,.012),concrete)
    depth = (stair_end-stair_start)/steps
    for j in range(steps):
        z = .215-rise*j/steps
        box(group,'入口直跑台阶',(side*(stair_start+(j+.5)*depth),0,(z+.113)/2),
            (depth,.321,z-.113),concrete)
    for y in (-.163,.163):
        beam(group,'直跑台阶细金属扶手',(side*.741,y,.273),(side*.923,y,.175),.0044,.0044,metal)
        for j in range(5):
            u = j/4
            xx = .741+u*.182
            zz = .270-.096*u
            box(group,'台阶扶手立杆',(side*xx,y,zz-.025),(.0032,.0032,.051),metal)


def building(scene):
    model = collection(scene,'军官教育基地')
    foundation = collection(scene,'01｜架空基座和台阶',model)
    skins = collection(scene,'02｜十七座银色折板尖塔',model)
    frames = collection(scene,'03｜结构折线与屋檐',model)
    gables = collection(scene,'04｜三角玻璃山墙',model)

    brushed = [folded_aluminium(name,rgb) for name,rgb in (
        ('浅银灰阳极铝板',(.651,.697,.729)),('钢蓝银灰折面',(.464,.541,.594)),
        ('亮面银白色折板',(.761,.795,.812)))]
    aluminum = material('银色细结构包边',(.548,.630,.677),.31,.31)
    dark = material('深色窗框与底边结构',(.145,.200,.224),.47,.19)
    concrete = material('暖灰色清水混凝土',(.457,.435,.396),.79)
    pavement = material('浅米灰石质踏步',(.522,.500,.458),.81)
    inset = material('架空层阴影处的窗墙',(.050,.080,.095),.56)
    tinted = [material('山墙深蓝玻璃 %02d'%i,rgb,.25,.21) for i,rgb in enumerate(
        ((.025,.048,.069),(.034,.066,.088),(.067,.125,.166),(.043,.090,.126),(.056,.098,.127)))]

    box(foundation,'低矮的架空玻璃层',(0,0,.165),(1.412,.665,.101),inset)
    for side in (-1,1):
        for i in range(SPIRES):
            x = -HIP+(2*HIP)*i/(SPIRES-1)
            beam(foundation,'架空层外缘斜撑',(x,side*.403,.119),(x,side*.379,.216),
                 .026,.022,concrete)
            box(foundation,'斜撑座上方方形悬梁头',(x,side*.381,.214),
                (.035,.040,.022),pavement)
        for i in range(16):
            x = -.672+i*.0895
            box(foundation,'架空层的暗色连续玻璃窗',(x,side*.335,.165),
                (.074,.008,.067),tinted[0])
            box(foundation,'架空层窗梃',(x,side*.340,.164),
                (.0032,.003,.069),dark)
    folded_sides(skins,frames,foundation,brushed,aluminum,glass_grid())
    for sign in (-1,1):
        end_gable(gables,skins,sign,brushed,tinted,dark,aluminum)
        stairs(foundation,sign,pavement,aluminum)

    model['建筑名称'] = '军官教育基地'
    model['规划建筑槽'] = '共享建筑槽'
    model['地图布置'] = '每座对应一栋模型'
    model['折板尖塔数'] = SPIRES
    return model


def build():
    renders = SOURCE/'renders'
    renders.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '军官教育基地｜模型预览'
    model = building(scene)
    align_to_ground(model)
    camera = studio(scene)
    scene.render.resolution_x,scene.render.resolution_y = 1200,940
    scene.cycles.samples = 32
    metrics = dimensions(model,limits=(1.91,2.05,1.03))
    views = [
        ('01_入口斜视',(-4.10,-6.40,2.33),2.17,(0,0,.430)),
        ('02_折板尖塔俯视',(3.10,-6.60,4.17),2.20,(0,0,.405)),
    ]
    set_view(camera,*views[0][1:])
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector((0,0,.52))
                space.region_3d.view_distance = 3.7
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model, camera, metrics, SOURCE/'军官教育基地.blend')
    for name,location,scale,target in views:
        set_view(camera,location,scale,target)
        scene.render.filepath = str(renders/(name+'.png'))
        bpy.ops.render.render(write_still=True)
    (SOURCE/'model-validation.json').write_text(
        json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('OFFICER_EDUCATION_MODEL',json.dumps(metrics),flush=True)


if __name__ == '__main__':
    build()
