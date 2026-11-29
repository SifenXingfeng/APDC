"""Build the standalone blue factory hall from the two site photos."""

import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from medical_complex_model import arc, beam, mesh_object, prism
from supercomputer_complex_model import (
    align_to_ground, box, collection, material, save_studio_model, set_view, studio,
)

SOURCE = TOOLS.parent / 'art_source' / 'civilian_industrial_complex'


def rounded_rect(width, depth, radius):
    x, y = width/2-radius, depth/2-radius
    return (arc(x, y, radius, radius, range(0,91,10))
            + arc(-x, y, radius, radius, range(90,181,10))
            + arc(-x, -y, radius, radius, range(180,271,10))
            + arc(x, -y, radius, radius, range(270,361,10)))


def ribbed_skin(name, colors, spacing, strength):
    surface = material(name, colors[0][1], .42, .19)
    nodes, links = surface.node_tree.nodes, surface.node_tree.links
    shader = nodes.get('Principled BSDF')
    tex = nodes.new('ShaderNodeTexCoord')
    gradient = nodes.new('ShaderNodeSeparateXYZ')
    links.new(tex.outputs['Generated'], gradient.inputs[0])
    ramp = nodes.new('ShaderNodeValToRGB')
    for idx, (position, rgb) in enumerate(colors):
        if idx < 2:
            slot = ramp.color_ramp.elements[idx]
            slot.position = position
        else:
            slot = ramp.color_ramp.elements.new(position)
        slot.color = (*rgb, 1)
    links.new(gradient.outputs['X'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], shader.inputs['Base Color'])
    uv = nodes.new('ShaderNodeSeparateXYZ')
    links.new(tex.outputs['UV'], uv.inputs[0])
    scale = nodes.new('ShaderNodeMath')
    scale.operation = 'MULTIPLY'
    scale.inputs[1].default_value = math.tau / spacing
    links.new(uv.outputs['X'], scale.inputs[0])
    ridge = nodes.new('ShaderNodeMath')
    ridge.operation = 'COSINE'
    links.new(scale.outputs[0], ridge.inputs[0])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = strength
    bump.inputs['Distance'].default_value = .0010
    links.new(ridge.outputs[0], bump.inputs['Height'])
    links.new(bump.outputs[0], shader.inputs['Normal'])
    return surface


def wall_mesh(group, name, outline, bottom, top, skin, cap):
    ob = prism(group, name, outline, bottom, top, skin, cap)
    uv = ob.data.uv_layers.new(name='钢板立缝展开')
    distance = 0.0
    for i, (a, b) in enumerate(zip(outline, outline[1:]+outline[:1])):
        next_distance = distance+math.dist(a,b)
        for loop, point in zip(ob.data.polygons[i].loop_indices,
                               ((distance,0), (next_distance,0),
                                (next_distance,top-bottom), (distance,top-bottom))):
            uv.data[loop].uv = point
        distance = next_distance
    ob.data.polygons[-2].material_index = 1
    return ob


def photovoltaic(group, name, coords, surface):
    ob = mesh_object(group,name,coords,[(0,1,2,3)],[surface])
    uv = ob.data.uv_layers.new(name='单元组件阵列')
    for loop, point in enumerate(((0,0),(3,0),(3,35),(0,35))):
        uv.data[loop].uv = point


def photovoltaic_material():
    surface = material('蓝黑色光伏电池与铝边框', (.030,.081,.142), .31, .43)
    nodes,links = surface.node_tree.nodes, surface.node_tree.links
    uv = nodes.new('ShaderNodeTexCoord').outputs['UV']
    coords = nodes.new('ShaderNodeSeparateXYZ')
    links.new(uv, coords.inputs[0])

    def calc(op,a,b=None):
        node = nodes.new('ShaderNodeMath')
        node.operation = op
        links.new(a, node.inputs[0])
        if isinstance(b,bpy.types.NodeSocket):
            links.new(b, node.inputs[1])
        elif b is not None:
            node.inputs[1].default_value = b
        return node.outputs[0]

    u,v = coords.outputs[:2]
    u_border = calc('ABSOLUTE',calc('SUBTRACT',calc('FRACT',u),.5))
    v_border = calc('ABSOLUTE',calc('SUBTRACT',calc('FRACT',v),.5))
    border = calc('GREATER_THAN',calc('MAXIMUM',u_border,v_border),.471)
    cell_index = nodes.new('ShaderNodeCombineXYZ')
    links.new(calc('FLOOR',u),cell_index.inputs['X'])
    links.new(calc('FLOOR',v),cell_index.inputs['Y'])
    cell = nodes.new('ShaderNodeTexWhiteNoise')
    links.new(cell_index.outputs[0],cell.inputs['Vector'])
    blue = nodes.new('ShaderNodeMixRGB')
    links.new(cell.outputs['Value'],blue.inputs[0])
    blue.inputs[1].default_value = (.024,.055,.096,1)
    blue.inputs[2].default_value = (.049,.108,.16,1)
    mix = nodes.new('ShaderNodeMixRGB')
    links.new(border,mix.inputs[0])
    links.new(blue.outputs[0],mix.inputs[1])
    mix.inputs[2].default_value = (.186,.255,.307,1)
    links.new(mix.outputs[0],nodes.get('Principled BSDF').inputs['Base Color'])
    return surface


def digits(group, name, number, x, side, paint):
    layout = bpy.data.curves.new(name,'FONT')
    layout.body = f'{number:02d}'
    layout.align_x, layout.align_y = 'CENTER', 'CENTER'
    layout.size = .052
    layout.extrude = .00012
    layout.materials.append(paint)
    ob = bpy.data.objects.new(name,layout)
    group.objects.link(ob)
    ob.scale.x = .83
    ob.location = (x,side*.6475,.186)
    ob.rotation_euler = (math.pi/2,0,0 if side == -1 else math.pi)


def building(scene):
    model = collection(scene,'民用工业复合体')
    shell = collection(scene,'01｜蓝色主厂房',model)
    docks = collection(scene,'02｜卸货层与连续雨棚',model)
    roof = collection(scene,'03｜钢屋盖与光伏',model)
    markings = collection(scene,'04｜车间编号与门窗',model)
    blue = ribbed_skin('青绿至深蓝竖纹压型钢板', [
        (0,(.012,.285,.321)), (1,(.013,.078,.346)),
        (.19,(.010,.224,.321)), (.54,(.012,.143,.355)), (.80,(.012,.107,.351))],
        .00325,.20)
    white = material('厂房编号暖白漆',(.88,.93,.91),.55)
    frame = material('银白镀锌包边与拉杆',(.65,.73,.76),.42,.28)
    dark = material('阴影处的深灰承重层',(.048,.067,.085),.70)
    shutter = material('深灰金属卷帘',(.083,.124,.148),.54,.18)
    shutter_line = material('卷帘接缝',(.027,.040,.049),.69)
    glass = material('工业用深青蓝玻璃',(.043,.161,.227),.25,.30)
    shadow_glass = material('卸货层通高玻璃',(.034,.083,.114),.41,.21)
    solar = photovoltaic_material()
    sheets = [material('银灰钢屋面幅板 %d' % i,rgb,.43,.30)
              for i,rgb in enumerate(((.40,.51,.58),(.49,.58,.635),(.37,.47,.54)))]
    canopy = ribbed_skin('连续雨棚的银灰压型板', [(0,(.552,.63,.669)),(1,(.552,.63,.669))],
                         .008,.29)

    main = rounded_rect(1.263,1.293,.035)
    floor = rounded_rect(1.220,1.241,.029)
    rim = rounded_rect(1.268,1.298,.037)
    awning = rounded_rect(1.369,1.394,.052)
    prism(docks,'后退的装卸层',floor,.020,.110,dark)
    wall_mesh(shell,'连续蓝色圆角钢板外墙',main,.101,.253,blue,dark)
    prism(roof,'屋面外圈银白包边',rim,.250,.261,frame)
    cover = wall_mesh(docks,'四面连续圆角雨棚',awning,.087,.101,frame,canopy)
    face = cover.data.polygons[-1]
    uv = cover.data.uv_layers.active
    for loop, vertex in zip(face.loop_indices,face.vertices):
        point = cover.data.vertices[vertex].co
        uv.data[loop].uv = point.xy
    prism(docks,'白色雨棚下沿阴影',rounded_rect(1.333,1.355,.047),.082,.088,dark)

    pitch = .1205
    for i in range(10):
        number = 10-i
        x = (i-4.5)*pitch
        for side in (-1,1):
            digits(markings,f'{"南" if side == -1 else "北"}立面 · {number:02d}',number,x,side,white)
            for shift in (-.033,.031):
                px = x+shift
                beam(docks,'雨棚斜拉撑',(px,side*.648,.127),(px,side*.689,.101),.0022,.0022,frame)
            door_y = side*.622
            box(docks,'装卸口钢框',(x,door_y,.048),(.078,.008,.055),shutter_line)
            box(docks,'装卸口卷门',(x,door_y+side*.0045,.049),(.066,.004,.046),shutter)
            for j in range(3):
                box(docks,'卷门水平接缝',(x,door_y+side*.007,.035+j*.013),(.065,.001,.0014),shadow_glass)
            box(markings,'两车间间的钢板伸缩缝',(x+pitch/2,side*.647,.175),(.0012,.0014,.139),shutter)
        left = x-pitch/2
        right = x+pitch/2
        roof_profile = [(left,.260),(left+.007,.264),(x-.008,.271),
                        (x+.008,.271),(right-.007,.264),(right,.260)]
        count = len(roof_profile)
        vertices = [(px,py,pz) for py in (-.617,.617) for px,pz in roof_profile]
        faces = [(j,j+1,j+count+1,j+count) for j in range(count-1)]
        faces += [tuple(reversed(range(count))),tuple(range(count,2*count)),
                  (count-1,0,count,2*count-1)]
        ob = mesh_object(roof,f'{number:02d} 号纵向金属屋盖',vertices,faces,[sheets[i%3],frame])
        for face in ob.data.polygons:
            face.material_index = int(face.index == 2 or face.index >= count-1)

        if number <= 7:
            slopes = ((left+.011,x-.010,.2661,.2720),(x+.010,right-.011,.2720,.2661))
            for j,(a,b,az,bz) in enumerate(slopes):
                py1,py2 = -.578,.589
                photovoltaic(roof,f'{number:02d}-{j+1} 光伏阵列',
                             [(a,py1,az),(b,py1,bz),(b,py2,bz),(a,py2,az)],solar)
                for px,pz in ((a,az),(b,bz)):
                    box(roof,'光伏固定长轨',(px,(py1+py2)/2,pz),(.0016,py2-py1,.0022),frame)

    for side in (-1,1):
        for i in range(15):
            y = (i-7)*.0805
            beam(docks,'侧雨棚拉撑',(side*.633,y,.127),(side*.682,y,.101),.0022,.0022,frame)
            box(docks,'侧面装卸排窗',(side*.612,y,.054),(.004,.062,.038),shadow_glass)
    for y in (-.441,-.260,-.079,.102,.283,.464):
        box(markings,'西侧厂房的竖向条窗',(-.633,y,.164),(.005,.122,.086),dark)
        for j in range(6):
            box(markings,'竖向条窗玻璃',(-.637,y+(j-2.5)*.019,.164),(.004,.0155,.076),glass)
        box(markings,'条窗下浅灰窗槛',(-.635,y,.119),(.008,.126,.004),frame)
    for x,y,side in ((-.580,-.647,-1),(-.260,-.647,-1),(.583,-.647,-1),
                     (-.504,.647,1),(.460,.647,1),(.583,.647,1)):
        box(markings,'墙面小型通风百叶',(x,y+side*.001,.191),(.013,.004,.012),shutter)

    model['建筑名称'] = '民用工业复合体'
    model['规划建筑槽'] = '共享建筑槽'
    model['地图布置'] = '每座对应一栋模型'
    return model


def dimensions(model, limits=(1.39,2.05,1.41)):
    graph = bpy.context.evaluated_depsgraph_get()
    points = []
    triangles = 0
    for ob in model.all_objects:
        ob = ob.evaluated_get(graph)
        mesh = ob.to_mesh()
        points.extend(ob.matrix_world @ vertex.co for vertex in mesh.vertices)
        triangles += sum(len(p.vertices)-2 for p in mesh.polygons)
        ob.to_mesh_clear()
    low = [min(p[i] for p in points) for i in range(3)]
    high = [max(p[i] for p in points) for i in range(3)]
    native_xyz = [round(high[i]-low[i],5) for i in (0,2,1)]
    assert abs(low[2]) < 1e-6
    assert all(a <= b for a,b in zip(native_xyz,limits)), native_xyz
    return {'native_xyz':native_xyz,'ground_offset':low[2],'objects':len(model.all_objects),
            'evaluated_triangles':triangles,'preview_objects_excluded':True}


def build():
    renders = SOURCE / 'renders'
    renders.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '民用工业复合体｜模型预览'
    model = building(scene)
    align_to_ground(model)
    camera = studio(scene)
    scene.render.resolution_x, scene.render.resolution_y = 1200, 930
    scene.cycles.samples = 28
    metrics = dimensions(model)
    views = [
        ('01_编号立面斜视', (1.18,-5.60,2.69), 1.80, (0,0,.125)),
        ('02_背面与光伏屋顶', (-3.85,5.20,3.93), 2.08, (0,0,.12)),
    ]
    set_view(camera,*views[0][1:])
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector((0,0,.14))
                space.region_3d.view_distance = 3.1
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model, camera, metrics, SOURCE/'民用工业复合体.blend')
    for name, location, scale, target in views:
        set_view(camera,location,scale,target)
        scene.render.filepath = str(renders/(name+'.png'))
        bpy.ops.render.render(write_still=True)
    (SOURCE/'model-validation.json').write_text(
        json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('CIVILIAN_INDUSTRIAL_COMPLEX_MODEL',json.dumps(metrics),flush=True)


if __name__ == '__main__':
    build()
