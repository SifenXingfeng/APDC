"""Build and render the editable office park from its architectural reference."""
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from academy_of_social_sciences_model import loft
from agricultural_research_center_model import panel_mesh
from civilian_industrial_complex_model import dimensions
from medical_complex_model import beam, prism
from supercomputer_complex_model import box, collection, material, save_studio_model, set_view, studio

SOURCE = TOOLS.parent / 'art_source' / 'office_park'
MODEL_SCALE = 1.65
LIMITS = (1.07, .55, .83)


def footprint(width, depth, left_wing, right_wing, recess, right_inset, chamfer):
    x, y = width/2, -depth/2
    lo, hi = -x+left_wing, x-right_wing
    return [(-x, y), (lo, y), (lo+chamfer, y+recess),
            (hi-chamfer, y+recess), (hi, y+right_inset),
            (x, y+right_inset), (x, -y), (-x, -y)]


def projected(profile, projection):
    return [(x*(1+projection), y*(1+projection)) for x, y in profile]


def glass(name, tint):
    surface = material(name, tint, .19, .31)
    nodes = surface.node_tree.nodes
    links = surface.node_tree.links
    geometry = nodes.new('ShaderNodeNewGeometry')
    reflection = nodes.new('ShaderNodeTexNoise')
    reflection.inputs['Scale'].default_value = 39 / MODEL_SCALE
    reflection.inputs['Detail'].default_value = 1.5
    links.new(geometry.outputs['Position'], reflection.inputs['Vector'])
    shade = nodes.new('ShaderNodeMixRGB')
    shade.inputs[1].default_value = (*(v*.61 for v in tint), 1)
    shade.inputs[2].default_value = (*(v*1.41 for v in tint), 1)
    links.new(reflection.outputs['Fac'], shade.inputs[0])
    links.new(shade.outputs[0], nodes['Principled BSDF'].inputs['Base Color'])
    return surface


def glazing(group, name, profile, lower, upper, frame, stone, panes, rng):
    prism(group, name + '玻璃背墙与立梃', profile, lower, upper, frame)
    surfaces = [*panes, stone]
    quads = []
    for side, (a, b) in enumerate(zip(profile, profile[1:] + profile[:1])):
        start, end = Vector(a), Vector(b)
        length = (end-start).length
        direction = (end-start).normalized()
        outside = Vector((direction.y, -direction.x)) * .00065
        stone_side = side in (5, 7)
        bays = max(1, round(length / (.041 if stone_side else .0195)))
        for bay in range(bays):
            p = start.lerp(end, bay/bays) + outside
            q = start.lerp(end, (bay+1)/bays) + outside
            panel = rng.randrange(len(panes))
            if stone_side:
                edge = p.lerp(q, .43)
                quads.append(([(p.x, p.y, lower), (edge.x, edge.y, lower),
                               (edge.x, edge.y, upper), (p.x, p.y, upper)], len(panes)))
                p = edge
            p += direction * .00062
            q -= direction * .00062
            quads.append(([(p.x, p.y, lower+.0009), (q.x, q.y, lower+.0009),
                           (q.x, q.y, upper-.0009), (p.x, p.y, upper-.0009)], panel))
    panel_mesh(group, name + '幕墙及浅色侧墙', quads, surfaces)


def roof_rail(group, profile, level, surface):
    rail_height = .021
    for a, b in zip(profile, profile[1:] + profile[:1]):
        length = (Vector(b)-Vector(a)).length
        segments = max(1, round(length/.055))
        for height in (level+.007, level+rail_height):
            beam(group, '屋面护栏横杆', (*a, height), (*b, height), .0014, .0014, surface)
        for post in range(segments):
            x, y = Vector(a).lerp(Vector(b), post/segments)
            box(group, '屋面护栏立柱', (x, y, level+rail_height/2),
                (.0027, .0027, rail_height+.0014), surface)


def building(scene):
    model = collection(scene, '办公园区')
    model['尺寸倍率'] = 1.0
    stone = material('浅灰白色石材侧墙', (.64, .69, .70), .59)
    trim = material('米白色楼层横带', (.74, .78, .78), .44, .19)
    frame = material('幕墙深蓝灰立梃', (.035, .073, .088), .39, .22)
    roof = material('浅冷灰屋面', (.295, .353, .358), .71)
    slate = material('设备百叶与护栏', (.205, .256, .266), .38, .39)
    door_glass = glass('深色通高门厅玻璃', (.035, .100, .123))
    foliage = material('入口绿篱', (.105, .199, .072), .82)
    panes = [glass(name, tint) for name, tint in (
        ('墨青反光玻璃', (.042, .112, .133)), ('湖蓝反光玻璃', (.071, .173, .211)),
        ('灰蓝反光玻璃', (.103, .177, .214)), ('浅青反光玻璃', (.105, .222, .236)),
        ('青绿反光玻璃', (.078, .178, .173)), ('植被暗色倒影玻璃', (.059, .123, .108)),
    )]
    rng = random.Random(57428)
    width, depth = .615, .476
    left, right = .204, .182
    recess, returned, cut = .128, .035, .033
    pitch = .056
    steps = (0, .033, -.018, .030, -.020)
    ground = footprint(width, depth, left, right, recess, returned, cut)
    prism(model, '建筑首层墙脚', ground, 0, .007, stone)
    for floor, step in enumerate(steps):
        low = floor*pitch
        # The glazed inner frontage jogs across alternating floors.
        shape = footprint(width, depth, left+step, right-step*.62,
                          recess+step*.42, returned, cut)
        glazing(model, f'{floor+1}层', shape, max(.007, low), low+pitch-.010,
                frame, stone, panes, rng)
        deck = low+pitch
        loft(model, f'{floor+1}层连续横带', [
            (deck-.010, projected(shape, .008)),
            (deck-.007, projected(shape, .018)),
            (deck, projected(shape, .018)),
        ], trim, roof if floor == len(steps)-1 else None)

    roof_rail(model, projected(shape, -.023), deck, slate)
    for x, length in ((-.176, .086), (.108, .131)):
        box(model, '屋面设备间', (x, .128, deck+.014), (length, .062, .028),
            stone, roof, bevel=.0008)
    for x in (-.044, 0, .044):
        box(model, '屋面通风盖板', (x, .164, deck+.005), (.025, .023, .010),
            slate, bevel=.0007)

    entrance = -depth/2+recess
    entry_x = (left-right)/2
    box(model, '内退入口玻璃门', (entry_x, entrance-.002, .024), (.074, .004, .035), door_glass)
    for shift in (-.038, 0, .038):
        box(model, '入口门框立梃', (entry_x+shift, entrance-.0044, .025),
            (.002, .0015, .035), slate)
    box(model, '悬挑门厅雨棚', (entry_x, entrance-.013, .044),
        (.089, .031, .004), trim, bevel=.00065)
    for side in (-1, 1):
        x = entry_x+side*.072
        box(model, '入口随墙花槽', (x, entrance+.002, .005),
            (.043, .039, .010), stone, bevel=.0014)
        box(model, '花槽低矮绿篱', (x, entrance-.001, .013),
            (.040, .031, .009), foliage, bevel=.0029)

    for obj in model.objects:
        obj.location *= MODEL_SCALE
        obj.scale *= MODEL_SCALE
    return model


def build():
    renders = SOURCE / 'renders'
    renders.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '办公园区｜模型预览'
    model = building(scene)
    camera = studio(scene)
    scene.render.resolution_x, scene.render.resolution_y = 1120, 840
    scene.render.threads = 6
    key = bpy.data.objects['主光'].data
    key.energy, key.size = 520, 2.15
    metrics = dimensions(model, limits=LIMITS)
    target = (0, 0, .249)
    views = [
        ('01_园区正面斜视', (-2.95, -6.95, 2.25), 1.47),
        ('02_单栋办公楼俯视', (3.45, -5.90, 4.45), 1.53),
    ]
    set_view(camera, views[0][1], views[0][2], target=target)
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector(target)
                space.region_3d.view_distance = 2.2
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model, camera, metrics, SOURCE / '办公园区.blend')
    for name, location, size in views:
        set_view(camera, location, size, target=target)
        scene.render.filepath = str(renders / (name+'.png'))
        bpy.ops.render.render(write_still=True)
    print('OFFICE_PARK_MODEL', metrics, flush=True)


if __name__ == '__main__':
    build()
