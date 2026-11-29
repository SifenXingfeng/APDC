"""Build the editable medical complex and render its Blender previews."""
import json
import math
from pathlib import Path
import random
import sys

import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from supercomputer_complex_model import (
    align_to_ground, box, collection, material, save_studio_model, set_view, studio,
)

SOURCE = TOOLS.parent / 'art_source' / 'medical_complex'


def mesh_object(group, name, vertices, faces, materials):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    for surface in materials:
        mesh.materials.append(surface)
    ob = bpy.data.objects.new(name, mesh)
    group.objects.link(ob)
    return ob


def prism(group, name, outline, bottom, top, side, cap=None):
    n = len(outline)
    vertices = [(x, y, z) for z in (bottom, top) for x, y in outline]
    faces = [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
    faces += [tuple(reversed(range(n))), tuple(range(n, 2*n))]
    ob = mesh_object(group, name, vertices, faces, [side, cap] if cap else [side])
    if cap:
        ob.data.polygons[-1].material_index = 1
    return ob


def resized(outline, center, factor):
    cx, cy = center
    return [(cx + (x - cx) * factor, cy + (y - cy) * factor) for x, y in outline]


def beam(group, name, a, b, width, depth, surface):
    a, b = Vector(a), Vector(b)
    ob = box(group, name, (a+b)*.5, (width, depth, (b-a).length), surface)
    ob.rotation_euler = (b-a).to_track_quat('Z', 'Y').to_euler()


def arc(cx, cy, rx, ry, angles):
    return [(cx + rx*math.cos(math.radians(t)), cy + ry*math.sin(math.radians(t))) for t in angles]


def roof_material(name, base, variants, frit):
    surface = material(name, base, .26, .25)
    nodes = surface.node_tree.nodes
    links = surface.node_tree.links
    vector = nodes.new('ShaderNodeTexCoord').outputs['UV']
    split = nodes.new('ShaderNodeSeparateXYZ')
    links.new(vector, split.inputs[0])

    def scalar(op, *values):
        node = nodes.new('ShaderNodeMath')
        node.operation = op
        for value, socket in zip(values, node.inputs):
            if isinstance(value, bpy.types.NodeSocket):
                links.new(value, socket)
            else:
                socket.default_value = value
        return node.outputs[0]

    u, v = split.outputs[:2]
    u_edge = scalar('ABSOLUTE', scalar('SUBTRACT', scalar('FRACT', u), .5))
    v_edge = scalar('ABSOLUTE', scalar('SUBTRACT', scalar('FRACT', v), .5))
    joint = scalar('GREATER_THAN', scalar('MAXIMUM', u_edge, v_edge), .465)
    panel_index = nodes.new('ShaderNodeCombineXYZ')
    links.new(scalar('FLOOR', u), panel_index.inputs['X'])
    links.new(scalar('FLOOR', v), panel_index.inputs['Y'])
    noise = nodes.new('ShaderNodeTexWhiteNoise')
    links.new(panel_index.outputs[0], noise.inputs['Vector'])
    panel = nodes.new('ShaderNodeMixRGB')
    panel.inputs[1].default_value = (*base, 1)
    panel.inputs[2].default_value = (*variants, 1)
    links.new(noise.outputs['Value'], panel.inputs[0])
    glass = panel.outputs[0]
    if frit:
        grain = nodes.new('ShaderNodeTexNoise')
        grain.inputs['Scale'].default_value = 11.0
        grain.inputs['Detail'].default_value = 1.1
        links.new(vector, grain.inputs['Vector'])
        dither = nodes.new('ShaderNodeMixRGB')
        links.new(scalar('MULTIPLY', scalar('GREATER_THAN', grain.outputs['Fac'], .59), .56),
                  dither.inputs[0])
        links.new(glass, dither.inputs[1])
        dither.inputs[2].default_value = (.47, .54, .58, 1)
        glass = dither.outputs[0]
    mix = nodes.new('ShaderNodeMixRGB')
    links.new(joint, mix.inputs[0])
    links.new(glass, mix.inputs[1])
    mix.inputs[2].default_value = (.075, .126, .155, 1)
    shader = nodes.get('Principled BSDF')
    links.new(mix.outputs[0], shader.inputs['Base Color'])
    return surface


def roof_shell(group, name, surface_function, across, along, glass, frame):
    vertices = [surface_function(2*i/across - 1, 2*j/along - 1)
                for j in range(along + 1) for i in range(across + 1)]
    row = across + 1
    faces = [(j*row+i, j*row+i+1, (j+1)*row+i+1, (j+1)*row+i)
             for j in range(along) for i in range(across)]
    ob = mesh_object(group, name, vertices, faces, [glass])
    uv = ob.data.uv_layers.new(name='弧顶玻璃分格')
    for face in ob.data.polygons:
        face.use_smooth = True
        for vertex_id, loop_id in zip(face.vertices, face.loop_indices):
            j, i = divmod(vertex_id, row)
            uv.data[loop_id].uv = (i, j)
    boundary = vertices[:row] + vertices[2*row-1::row]
    boundary += vertices[-2:-row-1:-1] + vertices[-2*row:0:-row]
    n = len(boundary)
    mesh_object(group, name + ' 金属檐口', boundary + [(x, y, z-.008) for x, y, z in boundary],
                [(i, i+n, (i+1)%n+n, (i+1)%n) for i in range(n)], [frame])


def diagonal_fins(group, name, outline, bottom, top, metal, contrast):
    """Sweep straight diagonal fins around the facade, clipping at the floor bands."""
    vertices, faces = [], []
    face_materials = []
    distance = 0.0
    slope, pitch, width = 1.02, .019, .0078
    height = top - bottom
    edges = []
    for a, b in zip(outline, outline[1:] + outline[:1]):
        dx, dy = b[0]-a[0], b[1]-a[1]
        length = math.hypot(dx, dy)
        edges.append((length, Vector((dx/length, dy/length)), Vector((dy/length, -dx/length))))
    miters = [(previous[2]+edge[2])/(1+previous[2].dot(edge[2]))
              for previous, edge in zip(edges[-1:]+edges[:-1], edges)]

    def clip(panel, limit, sign):
        result = []
        for a, b in zip(panel[-1:]+panel[:-1], panel):
            before = (a[0]-limit)*sign >= 0
            after = (b[0]-limit)*sign >= 0
            if before != after:
                weight = (limit-a[0])/(b[0]-a[0])
                if 0 < weight < 1:
                    result.append((limit, a[1]+weight*(b[1]-a[1])))
            if after:
                result.append(b)
        return result

    for i, (length, direction, normal) in enumerate(edges):
        origin = Vector(outline[i])
        first = math.floor((distance - slope*height - width) / pitch)
        last = math.ceil((distance + length) / pitch)
        for k in range(first, last+1):
            intercept = k*pitch - distance
            far = intercept+slope*height
            panel = clip(clip([(intercept,0), (intercept+width,0),
                               (far+width,height), (far,height)], 0, 1), length, -1)
            n = len(panel)
            if n < 3:
                continue
            index = len(vertices)
            for depth in (0.0, .0034):
                for s,z in panel:
                    offset = normal
                    if s == 0:
                        offset = miters[i]
                    elif s == length:
                        offset = miters[(i+1)%len(edges)]
                    p = origin + direction*s + offset*depth
                    vertices.append((p.x,p.y,bottom+z))
            faces.append(tuple(range(index+n, index+2*n)))
            face_materials.append(0)
            for a in range(n):
                b = (a+1)%n
                if panel[a][0] == panel[b][0] and panel[a][0] in (0,length):
                    continue
                faces.append((index+a,index+b,index+n+b,index+n+a))
                face_materials.append(1)
        distance += length
    ob = mesh_object(group, name, vertices, faces, [metal, contrast])
    for face, index in zip(ob.data.polygons, face_materials):
        face.material_index = index


def curtain_wall(group, name, outline, bottom, top, frames, glazing, rng):
    prism(group, name + ' 立梃基底', outline, bottom, top, frames)
    vertices, faces = [], []
    for a, b in zip(outline, outline[1:] + outline[:1]):
        dx, dy = b[0]-a[0], b[1]-a[1]
        length = math.hypot(dx, dy)
        nx, ny = dy/length*.0015, -dx/length*.0015
        bays = max(1, round(length / .047))
        gap = min(.19, .0018*bays/length)
        for bay in range(bays):
            u, v = (bay+gap)/bays, (bay+1-gap)/bays
            i = len(vertices)
            vertices.extend((a[0]+dx*t+nx, a[1]+dy*t+ny, z)
                            for t,z in ((u,bottom+.003), (v,bottom+.003), (v,top-.003), (u,top-.003)))
            faces.append((i,i+1,i+2,i+3))
    ob = mesh_object(group, name, vertices, faces, glazing)
    for face in ob.data.polygons:
        face.material_index = rng.randrange(len(glazing))


def building(scene):
    model = collection(scene, '医疗综合体')
    structure = collection(scene, '01｜裙楼与斜格栅', model)
    atrium = collection(scene, '02｜玻璃拱顶', model)
    gardens = collection(scene, '03｜屋顶花园', model)
    entrances = collection(scene, '04｜入口与连廊', model)
    rng = random.Random(723)
    limestone = material('暖白混凝土及屋缘', (.61, .58, .48), .66)
    louvre = material('香槟色斜向铝格栅', (.79, .67, .44), .45, .31)
    louvre_shade = material('格栅侧边的浅棕阴影', (.39, .31, .175), .53, .20)
    backing = material('格栅后衬', (.257, .208, .124), .72)
    dark_frame = material('暗灰金属立梃', (.072, .101, .102), .53, .2)
    roof_trim = material('浅钢灰拱顶收边', (.38, .45, .47), .37, .33)
    greens = [material('屋顶植物 %d' % i, color, .86) for i,color in enumerate(
        ((.055,.111,.037), (.092,.167,.045), (.129,.215,.054), (.159,.245,.071), (.07,.137,.067)))]
    lawn = material('庭院草地', (.139,.210,.062), .88)
    nodes, links = lawn.node_tree.nodes, lawn.node_tree.links
    grain = nodes.new('ShaderNodeTexNoise')
    grain.inputs['Scale'].default_value = 64
    colors = nodes.new('ShaderNodeValToRGB')
    colors.color_ramp.elements[0].color = (.078,.127,.032,1)
    colors.color_ramp.elements[1].color = (.191,.268,.077,1)
    links.new(grain.outputs['Fac'], colors.inputs[0])
    links.new(colors.outputs['Color'], nodes.get('Principled BSDF').inputs['Base Color'])
    paving = material('浅米灰石材步道', (.48,.446,.35), .74)
    water = material('橄榄绿色庭院浅水', (.073,.128,.092), .18, .20)
    glazing = [material('连续玻璃带 %d' % i, color, .23, .22) for i,color in enumerate(
        ((.074,.144,.149), (.085,.166,.163), (.113,.19,.183), (.121,.196,.189), (.095,.158,.172)))]
    wing_glass = roof_material('两翼银蓝丝印玻璃', (.18,.30,.39), (.35,.46,.52), True)
    spine_glass = roof_material('中央蓝灰玻璃拱顶', (.10,.225,.34), (.24,.38,.47), False)

    left = [(-.688,.412)] + arc(-.47,-.318,.218,.228,range(180,326,9)) + [
        (-.285,-.456),(-.125,-.456),(-.125,.456),(-.625,.474),(-.680,.450)]
    right = [(.125,-.456),(.588,-.455),(.646,-.442),(.678,-.414),(.692,-.377),
             (.692,.399),(.665,.450),(.596,.474),(.125,.456)]
    box(entrances, '正门步道', (0,-.521,.024), (.206,.149,.007), limestone)
    for name, outline, center in (('西翼圆角裙楼',left,(-.405,-.005)), ('东翼裙楼',right,(.405,-.005))):
        outline_in = resized(outline, center, .964)
        curtain_wall(structure, name+' 首层', outline_in, .022, .113, dark_frame, glazing, rng)
        curtain_wall(structure, name+' 中层玻璃带', outline_in, .171, .250, dark_frame, glazing, rng)
        curtain_wall(structure, name+' 顶层玻璃带', resized(outline,center,.924), .328, .435,
                     dark_frame, glazing, rng)
        for level, bottom, top in (('下层',.081,.176), ('上层',.235,.339)):
            prism(structure, name+level+' 内衬', outline, bottom, top, backing)
            diagonal_fins(structure, name+level+' 斜向格栅', outline, bottom+.002, top-.002,
                          louvre, louvre_shade)
            prism(structure, name+level+' 分层边梁', resized(outline,center,1.006),
                  top, top+.007, limestone)
        terrace = resized(outline, center, .982)
        prism(structure, name+' 上部露台挑檐', terrace, .425,.449, limestone)
        prism(gardens, name+' 露台草地', resized(terrace,center,.935), .449,.452, lawn)
        for side in (-1,1):
            for i in range(6):
                x = center[0] + (i-2.5)*.075
                box(structure, name+' 上层廊柱', (x,side*.408,.382), (.012,.012,.090), limestone)

    center_outline = [(-.119,-.390),(-.087,-.451),(-.035,-.474),(.034,-.474),
                      (.088,-.451),(.119,-.393),(.119,.433),(-.119,.433)]
    curtain_wall(entrances, '中央内凹玻璃门厅', center_outline, .023,.447, dark_frame,glazing,rng)
    box(entrances,'门厅横向结构梁',(0,-.459,.202),(.175,.015,.017),roof_trim)
    box(entrances,'正门雨棚',(0,-.472,.123),(.215,.106,.015),limestone,bevel=.002)
    box(entrances,'正门分隔',(0,-.477,.062),(.008,.008,.079),roof_trim)
    for x in (-.042,.042):
        box(entrances,'正门通高玻璃',(x,-.476,.063),(.072,.007,.077),glazing[2])

    def wing(cx, cy, width, depth):
        def point(u, v):
            arch = ((1-abs(u)**2.5)*(1-abs(v)**2.25))**.57
            return (cx+u*width*(1-.165*abs(v)**6),
                    cy+v*depth*(1-.067*abs(u)**5), .455+.207*arch)
        return point

    def spine(u, v):
        taper = .055 + .945*((v+1)/2)**.40
        half = .177*taper*(1.0+.25*math.sin((v+1)*math.pi/2))
        span = (1-v*v)**.62
        arch = span * (.27+.73*(1-u*u)**.63)
        return (.011+u*half, -.039+v*.427, .449+.281*arch)

    roof_shell(atrium, '西翼低拱丝印玻璃', wing(-.321,.052,.331,.342), 23, 27, wing_glass,roof_trim)
    roof_shell(atrium, '东翼低拱丝印玻璃', wing(.315,.055,.312,.340), 23, 27, wing_glass,roof_trim)
    roof_shell(atrium, '中间高拱采光顶', spine, 15, 32, spine_glass,roof_trim)

    terrace_path = arc(-.461,-.365,.169,.146,range(0,360,10))
    prism(gardens, '圆角花园回游步道', terrace_path, .449,.454, paving)
    pool = []
    for t in range(0,360,10):
        angle = math.radians(t)
        radius = 1+.15*math.sin(3*angle)+.14*math.cos(2*angle-.8)
        pool.append((-.489+.087*radius*math.cos(angle),-.382+.071*radius*math.sin(angle)))
    prism(gardens,'有机形水池浅色池边', resized(pool,(-.489,-.382),1.145), .454,.459, limestone)
    prism(gardens,'屋顶花园浅水池', pool,.458,.460, water)
    box(gardens,'东侧屋顶检修步道',(.640,.074,.455),(.028,.619,.006),paving)
    for i in range(12):
        box(gardens,'东侧步道短横梁',(.637,.053+(i-5.5)*.047,.461),(.057,.006,.009),limestone)
    for name,x,y,w,d,h in (('西翼后方屋顶机房',-.523,.382,.140,.142,.084),
                           ('西翼前方设备间',-.278,-.368,.161,.094,.061),
                           ('桥头机房及通风顶',-.357,.422,.151,.116,.103)):
        box(gardens,name,(x,y,.447+h/2),(w,d,h),limestone,bevel=.0019)
        box(gardens,name+' 内凹屋面',(x,y,.447+h),(w-.013,d-.013,.006),paving)
        for offset in (-.23,.17):
            box(gardens,'机械通风罩',(x+w*offset,y,.452+h),(w*.17,d*.29,.013),roof_trim,bevel=.0012)

    # Reuse one coarse canopy mesh for the green edges and small planted clusters.
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1)
    leaf = bpy.context.object.data
    leaf.materials.append(greens[0])
    bpy.data.objects.remove(bpy.context.object, do_unlink=True)

    def hedge(x,y,z,length):
        ob = bpy.data.objects.new('低矮成组绿化',leaf)
        gardens.objects.link(ob)
        ob.location = (x,y,z)
        ob.scale = (length,rng.uniform(.009,.015),rng.uniform(.008,.014))
        ob.rotation_euler.z = rng.uniform(-.45,.45)
        ob.material_slots[0].link = 'OBJECT'
        ob.material_slots[0].material = rng.choice(greens)

    for i in range(20):
        x = .144 + i*.025
        hedge(x,-.417,.455,rng.uniform(.015,.021))
        hedge(x,.434,.455,rng.uniform(.014,.019))
    for i in range(19):
        x = -.593+i*.024
        hedge(x,.439,.455,rng.uniform(.014,.020))
    for x,y in arc(-.47,-.318,.186,.193,range(180,320,8)):
        hedge(x,y,.456,.016)
    for i in range(10):
        hedge(-.590,-.211+i*.049,.456,.014)
    for i in range(12):
        x = -.649 + i*.105
        if abs(x) > .15:
            hedge(x,-.510,.033,rng.uniform(.021,.032))

    bx, start, end = -.367, .444, .592
    bw = .107
    box(entrances,'连廊末端竖向交通体',(bx,end,.213),(.124,.072,.383),limestone,bevel=.002)
    box(entrances,'连廊承重底板',(bx,(start+end)*.5,.386),(bw,end-start,.012),roof_trim)
    box(entrances,'封闭连廊上盖',(bx,(start+end)*.5,.475),(bw,end-start,.012),limestone)
    for side in (-1,1):
        x = bx + side*(bw/2-.003)
        box(entrances,'连廊烟蓝玻璃侧面',(x,(start+end)*.5,.433),
            (.005,end-start,.079),glazing[1])
        for i in range(3):
            y1,y2 = start+(end-start)*i/3,start+(end-start)*(i+1)/3
            beam(entrances,'人行连廊三角桁架',(x+side*.004,y1,.393),(x+side*.004,y2,.469),
                 .005,.005,roof_trim)
            beam(entrances,'人行连廊竖框',(x+side*.004,y1,.393),(x+side*.004,y1,.469),
                 .004,.005,roof_trim)

    model['建筑名称'] = '医疗综合体'
    model['规划建筑槽'] = '共享建筑槽'
    model['地图布置'] = '每座对应一栋模型'
    return model


def dimensions(model):
    graph = bpy.context.evaluated_depsgraph_get()
    objects = [ob.evaluated_get(graph) for ob in model.all_objects if ob.type == 'MESH']
    vertices = [ob.matrix_world @ vertex.co for ob in objects for vertex in ob.data.vertices]
    low = [min(point[i] for point in vertices) for i in range(3)]
    high = [max(point[i] for point in vertices) for i in range(3)]
    native_xyz = [round(high[i]-low[i], 5) for i in (0,2,1)]
    assert abs(low[2]) < 1e-5 and all(v <= limit for v,limit in zip(native_xyz,(1.52,2.05,1.29)))
    return {'native_xyz':native_xyz, 'ground_offset':low[2], 'editable_meshes':len(objects),
            'base_geometry_triangles':sum(len(p.vertices)-2 for ob in model.all_objects for p in ob.data.polygons),
            'preview_objects_excluded':True}


def build():
    renders = SOURCE / 'renders'
    renders.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '医疗综合体｜模型预览'
    model = building(scene)
    align_to_ground(model)
    camera = studio(scene)
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 980
    scene.view_settings.look = 'AgX - Medium High Contrast'
    metrics = dimensions(model)
    views = [
        ('01_主入口斜视', (-3.9,-5.4,3.15), 1.95, (0,0,.320)),
        ('02_屋面俯视', (.35,-2.75,6.10), 1.79, (0,0,.275)),
    ]
    set_view(camera, *views[0][1:])
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector((0,0,.31))
                space.region_3d.view_distance = 3.1
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model, camera, metrics, SOURCE / '医疗综合体.blend')
    for name, location, scale, target in views:
        set_view(camera, location, scale, target)
        scene.render.filepath = str(renders / (name+'.png'))
        bpy.ops.render.render(write_still=True)
    (SOURCE / 'model-validation.json').write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('MEDICAL_COMPLEX_MODEL', json.dumps(metrics), flush=True)


if __name__ == '__main__':
    build()
