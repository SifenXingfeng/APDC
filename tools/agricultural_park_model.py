"""Build a single arched agricultural greenhouse and render two study views."""
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from agricultural_research_center_model import pane, panel_mesh
from civilian_industrial_complex_model import dimensions
from medical_complex_model import beam, mesh_object
from supercomputer_complex_model import box, collection, material, save_studio_model, set_view, studio

SOURCE = TOOLS.parent / 'art_source' / 'agricultural_park'
HALF_WIDTH, HALF_LENGTH = .305, .707
EAVE, RISE = .104, .159
ROOF_SECTIONS, LONG_BAYS = 12, 11
LIMITS = (.64, .29, 1.45)


def arch(width=HALF_WIDTH, rise=RISE):
    return [(-width*math.cos(i*math.pi/ROOF_SECTIONS), EAVE+rise*math.sin(i*math.pi/ROOF_SECTIONS))
            for i in range(ROOF_SECTIONS+1)]


def hoop(group, name, y, half_thickness, alloy):
    outer = arch(HALF_WIDTH+.0027, RISE+.0032)
    inner = arch(HALF_WIDTH-.0027, RISE-.0032)
    outline = outer + list(reversed(inner))
    count = len(outline)
    points = [(x, position, z) for position in (y-half_thickness, y+half_thickness)
              for x, z in outline]
    faces = [(i, (i+1)%count, count+(i+1)%count, count+i) for i in range(count)]
    faces.extend((tuple(reversed(range(count))), tuple(range(count, count*2))))
    mesh_object(group, name, points, faces, [alloy])


def shell(group, glass, collar, alloy):
    profile = arch()
    bays = [-HALF_LENGTH + 2*HALF_LENGTH*i/LONG_BAYS for i in range(LONG_BAYS+1)]
    roof = []
    walls = []
    for bay, (front, back) in enumerate(zip(bays, bays[1:])):
        for cross, ((a, za), (b, zb)) in enumerate(zip(profile, profile[1:])):
            tint = (cross + bay*2) % len(glass)
            roof.append(([(a, front, za), (b, front, zb),
                          (b, back, zb), (a, back, za)], tint))
        for sign in (-1, 1):
            edge = sign*HALF_WIDTH
            wall = [(edge, front, .008), (edge, back, .008),
                    (edge, back, EAVE), (edge, front, EAVE)]
            walls.append((wall if sign > 0 else wall[::-1], 0))
    panel_mesh(group, '半透明分格拱顶', roof, glass)
    panel_mesh(group, '半透明侧墙', walls, [collar])

    for bay, y in enumerate(bays):
        hoop(group, f'横向拱架 {bay+1:02d}', y, .0033 if bay in (0, LONG_BAYS) else .0024, alloy)
        for sign in (-1, 1):
            box(group, '落地侧墙立柱', (sign*HALF_WIDTH, y, EAVE/2),
                (.0066, .0064, EAVE), alloy)
    for x, z in profile[1:-1]:
        box(group, '屋脊纵向连接杆' if abs(x) < .001 else '拱顶纵向檩条',
            (x, 0, z), (.0033, 2*HALF_LENGTH, .0033), alloy)
    for sign in (-1, 1):
        for height, size in ((.004, .008), (.037, .0041), (.072, .0041), (EAVE, .0057)):
            box(group, '温室侧沿通长横梁', (sign*HALF_WIDTH, 0, height),
                (.007, 2*HALF_LENGTH+.006, size), alloy)


def endwalls(group, glazing, doorway, alloy):
    quads = []
    profile = arch()
    door_half = .055
    for end in (-1, 1):
        y = end*HALF_LENGTH
        for (a, za), (b, zb) in zip(profile, profile[1:]):
            panel = [(a, y, EAVE-.002), (b, y, EAVE-.002), (b, y, zb), (a, y, za)]
            quads.append((panel if end < 0 else panel[::-1], 0))
        for x in (-.236, -.160, -.079, 0, .079, .160, .236):
            crown = EAVE+RISE*math.sqrt(1-(x/HALF_WIDTH)**2)
            box(group, '拱形端面竖窗梃', (x, y, (crown+EAVE)/2),
                (.0034, .0042, crown-EAVE), alloy)
        spans = [(-HALF_WIDTH, -door_half), (door_half, HALF_WIDTH)] if end < 0 else [(-HALF_WIDTH, HALF_WIDTH)]
        for a, b in spans:
            panel = [(a, y, .007), (b, y, .007), (b, y, EAVE-.002), (a, y, EAVE-.002)]
            quads.append((panel if end < 0 else panel[::-1], 0))
            for height in (.008, .034, .063, .091):
                box(group, '端面浅色横梃', ((a+b)/2, y, height),
                    (b-a, .0058, .0043), alloy)
            for fraction in (.37, .68):
                x = a+(b-a)*fraction
                box(group, '端面下窗立梃', (x, y, EAVE/2), (.0038, .0048, EAVE-.008), alloy)
        box(group, '端面拱顶横梁', (0, y, EAVE-.001), (2*HALF_WIDTH, .0053, .0055), alloy)
    panel_mesh(group, '前后端墙透明采光板', quads, [glazing])

    door_y = -HALF_LENGTH-.005
    doors = []
    for x in (-door_half/2, door_half/2):
        a, b = x-door_half/2+.0025, x+door_half/2-.0025
        doors.append(([(a, door_y, .008), (b, door_y, .008),
                       (b, door_y, .098), (a, door_y, .098)], 0))
        box(group, '拉门金属门把', (math.copysign(.010, x), door_y-.003, .053),
            (.0028, .0041, .015), alloy)
    panel_mesh(group, '双扇透明推拉门', doors, [doorway])
    for x in (-door_half, 0, door_half):
        box(group, '推拉门竖框', (x, door_y, .0525), (.0047, .007, .105), alloy)
    for height in (.003, .101):
        box(group, '推拉门横框与导轨', (0, door_y, height),
            (.117, .0076, .006), alloy)


def crops(group, loam, walkway, dark_pipe, leaves):
    box(group, '棚内中轴步道', (0, 0, .0015), (.094, 1.406, .003), walkway)
    rng = random.Random(26921)
    for row, x in enumerate((-.240, -.161, -.082, .082, .161, .240)):
        box(group, '条形种植土畦', (x, .018, .0055), (.063, 1.263, .011), loam,
            bevel=.0035)
        beam(group, '滴灌细管', (x, -.595, .012), (x, .640, .012), .0019, .0019, dark_pipe)
        points, faces, colors = [], [], []
        for plant in range(28):
            px, py = x+rng.uniform(-.006, .006), -.573+plant*.0435+rng.uniform(-.009, .009)
            rotation = rng.uniform(0, math.tau)
            variety = rng.randrange(len(leaves))
            for leaf in range(9):
                angle = rotation + leaf*2.39996
                dx, dy = math.cos(angle), math.sin(angle)
                length = rng.uniform(.015, .033)
                width = length*rng.uniform(.24, .41)
                raised = rng.uniform(.013, .027)
                cx, cy = px+dx*length*.59, py+dy*length*.59
                offset = len(points)
                points.extend(((px, py, .0105), (cx-dy*width, cy+dx*width, raised),
                               (px+dx*length, py+dy*length, raised+rng.uniform(-.004, .006)),
                               (cx+dy*width, cy-dx*width, raised), (cx, cy, raised+.005)))
                faces.extend(tuple(offset+i for i in triangle) for triangle in (
                    (0, 3, 4), (3, 2, 4), (2, 1, 4), (1, 0, 4)))
                colors.extend(((variety+leaf)%len(leaves),)*4)
        bed = mesh_object(group, f'第{row+1}排栽培作物', points, faces, leaves)
        for face, color in zip(bed.data.polygons, colors):
            face.material_index = color


def building(scene):
    model = collection(scene, '农业园区')
    model['尺寸倍率'] = 1.0
    structure = collection(scene, '单座拱顶温室', model)
    garden = collection(scene, '温室内种植区', model)
    alloy = material('浅银灰温室骨架', (.68, .74, .72), .40, .24)
    collar = pane('浅青色端墙和侧墙采光板', (.34, .53, .48), .78, .21)
    doorway = pane('浅色推拉门采光板', (.43, .60, .55), .69, .20)
    glass = [pane(f'棚顶透明采光板 {number}', tint, clarity, roughness)
             for number, (tint, clarity, roughness) in enumerate((
                 ((.47, .62, .57), .88, .17), ((.42, .57, .54), .84, .19),
                 ((.55, .68, .63), .89, .21)), start=1)]
    loam = material('温室深褐色耕作土', (.103, .062, .029), .91)
    walkway = material('棚内浅灰步道', (.33, .35, .309), .84)
    dark_pipe = material('深灰滴灌软管', (.072, .079, .064), .64)
    leaves = [material(f'作物叶片 {i+1}', color, .69) for i, color in enumerate((
        (.091, .255, .042), (.156, .327, .071), (.050, .171, .040),
        (.231, .380, .081), (.118, .219, .047), (.189, .289, .075)))]
    shell(structure, glass, collar, alloy)
    endwalls(structure, collar, doorway, alloy)
    crops(garden, loam, walkway, dark_pipe, leaves)
    return model


def build():
    renders = SOURCE / 'renders'
    renders.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '农业园区｜模型预览'
    model = building(scene)
    camera = studio(scene)
    scene.render.resolution_x, scene.render.resolution_y = 1120, 912
    scene.render.threads = 6
    scene.cycles.samples = 48
    scene.cycles.transparent_max_bounces = 10
    metrics = dimensions(model, limits=LIMITS)
    target = (0, 0, .122)
    views = [
        ('01_单座温室俯视', (3.35, -5.38, 4.55), 1.56),
        ('02_入口与拱架斜视', (-4.40, -5.98, 2.47), 1.56),
    ]
    set_view(camera, views[0][1], views[0][2], target=target)
    for obj in camera.users_collection[0].objects:
        obj.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector(target)
                space.region_3d.view_distance = 2.4
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model, camera, metrics, SOURCE / '农业园区.blend')
    for name, location, size in views:
        set_view(camera, location, size, target=target)
        scene.render.filepath = str(renders / (name+'.png'))
        bpy.ops.render.render(write_still=True)
    print('AGRICULTURAL_PARK_MODEL', metrics, flush=True)


if __name__ == '__main__':
    build()
