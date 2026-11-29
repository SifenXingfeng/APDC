"""Build an editable supercomputer complex and studio previews with Blender."""
import json
import math
from pathlib import Path
import random

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'art_source/supercomputer_complex'
MODEL = SOURCE / '超级计算机组.blend'
PREVIEWS = SOURCE / 'renders'
DOUBLE_SIZE_ASSETS = {
    'supercomputer_complex',
    'medical_complex',
    'civilian_industrial_complex',
    'military_industrial_complex',
    'dockyard_industrial_complex',
    'basic_education_research_center',
    'officer_education_base',
    'academy_of_social_sciences',
    'special_economic_zone',
    'agricultural_research_center',
    'mining_hub',
}


def collection(scene, name, parent=None):
    result = bpy.data.collections.new(name)
    (parent or scene.collection).children.link(result)
    return result


def material(name, rgb, roughness=.5, metallic=0):
    result = bpy.data.materials.new(name)
    result.diffuse_color = (*rgb, 1)
    result.use_nodes = True
    surface = result.node_tree.nodes.get('Principled BSDF')
    surface.inputs['Base Color'].default_value = (*rgb, 1)
    surface.inputs['Roughness'].default_value = roughness
    surface.inputs['Metallic'].default_value = metallic
    return result


def perforated_aluminium():
    result = material('穿孔银白铝板', (.75, .79, .83), .42, .23)
    nodes = result.node_tree.nodes
    links = result.node_tree.links

    def connect(value, target):
        if isinstance(value, bpy.types.NodeSocket):
            links.new(value, target)
        else:
            target.default_value = value

    def calc(operation, left, right=None):
        node = nodes.new('ShaderNodeMath')
        node.operation = operation
        connect(left, node.inputs[0])
        if right is not None:
            connect(right, node.inputs[1])
        return node.outputs[0]

    def mix(weight, dark, light):
        node = nodes.new('ShaderNodeMixRGB')
        connect(weight, node.inputs[0])
        connect(dark, node.inputs[1])
        connect(light, node.inputs[2])
        return node.outputs[0]

    uv = nodes.new('ShaderNodeTexCoord').outputs['UV']
    split = nodes.new('ShaderNodeSeparateXYZ')
    links.new(uv, split.inputs[0])
    u, v = split.outputs[:2]
    column = calc('MULTIPLY', u, 96)
    row = calc('MULTIPLY', v, 96)
    stagger = calc('MULTIPLY', calc('MODULO', calc('FLOOR', row), 2), .5)
    x = calc('SUBTRACT', calc('FRACT', calc('ADD', column, stagger)), .5)
    y = calc('SUBTRACT', calc('FRACT', row), .5)
    radius = calc('SQRT', calc('ADD', calc('MULTIPLY', x, x), calc('MULTIPLY', y, y)))
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 6.5
    noise.inputs['Detail'].default_value = 2
    links.new(uv, noise.inputs['Vector'])
    variation = noise.outputs['Fac']
    hole_radius = calc('ADD', .205, calc('MULTIPLY', variation, .085))
    recess = calc('SUBTRACT', hole_radius, radius)
    transition = nodes.new('ShaderNodeMapRange')
    transition.clamp = True
    transition.interpolation_type = 'SMOOTHSTEP'
    transition.inputs['From Min'].default_value = -.032
    transition.inputs['From Max'].default_value = .025
    links.new(recess, transition.inputs['Value'])
    holes = transition.outputs['Result']
    alloy = mix(variation, (.69, .73, .77, 1), (.88, .90, .92, 1))
    backing = mix(variation, (.045, .069, .098, 1), (.19, .245, .29, 1))
    surface = nodes.get('Principled BSDF')
    links.new(mix(holes, alloy, backing), surface.inputs['Base Color'])
    links.new(calc('ADD', .42, calc('MULTIPLY', holes, .22)), surface.inputs['Roughness'])
    bump = nodes.new('ShaderNodeBump')
    bump.invert = True
    bump.inputs['Strength'].default_value = .24
    bump.inputs['Distance'].default_value = .00065
    links.new(holes, bump.inputs['Height'])
    links.new(bump.outputs['Normal'], surface.inputs['Normal'])
    return result


def box(group, name, location, size, sides, top=None, bevel=0):
    x, y, z = (dimension / 2 for dimension in size)
    vertices = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z),
                (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    polygons = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
                (4, 5, 6, 7), (3, 2, 1, 0)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], polygons)
    mesh.materials.append(sides)
    if top is not None:
        mesh.materials.append(top)
    layer = mesh.uv_layers.new(name='Facade UV')
    for face in mesh.polygons:
        index = face.index
        width = size[0] if index in (0, 2, 4, 5) else size[1]
        height = size[2] if index < 4 else size[1]
        face.material_index = int(top is not None and index >= 4)
        for loop, uv in zip(face.loop_indices, [(0, 0), (width, 0), (width, height), (0, height)]):
            layer.data[loop].uv = uv
    ob = bpy.data.objects.new(name, mesh)
    group.objects.link(ob)
    ob.location = location
    if bevel:
        chamfer = ob.modifiers.new('毫米级倒角', 'BEVEL')
        chamfer.width = bevel
        chamfer.segments = 2
        chamfer.affect = 'EDGES'
        normal = ob.modifiers.new('硬边加权法线', 'WEIGHTED_NORMAL')
        normal.keep_sharp = True
    return ob


def make_building(scene):
    model = collection(scene, '超级计算机组')
    tower = collection(scene, '01｜塔楼', model)
    podium = collection(scene, '02｜退台裙楼', model)
    glazing = collection(scene, '03｜玻璃幕墙与格栅', model)
    landscaping = collection(scene, '04｜露台绿化', model)
    cladding = perforated_aluminium()
    caps = material('浅银色铝合金收边', (.73, .77, .80), .37, .26)
    decking = material('冷灰色露台铺面', (.28, .33, .36), .68)
    support = material('阴影处的深灰钢构', (.072, .095, .114), .59, .17)
    mullion = material('铝幕墙立梃', (.28, .34, .37), .36, .56)
    windows = [material('烟蓝低反射玻璃 %02d' % i, rgb, .20 + i * .014, .31)
               for i, rgb in enumerate(((.075, .133, .170), (.092, .146, .177),
                                        (.115, .180, .216), (.138, .190, .215)))]
    leaf_mats = [material('露台植物 %02d' % i, rgb, .82) for i, rgb in enumerate(
        ((.023, .068, .044), (.044, .108, .065), (.064, .132, .088),
         (.086, .162, .103), (.112, .190, .119), (.040, .088, .074)))]
    bark = material('树干灰褐色', (.10, .091, .076), .82)
    dark_roof = material('灰色屋面与设备隔振基座', (.37, .41, .45), .69)
    rng = random.Random(42061)

    tower_x, tower_y = .053, .055
    box(tower, '通体穿孔铝板主塔', (tower_x, tower_y, 1.217), (.933, .696, 1.436), cladding, caps, .0011)
    box(tower, '齐平屋顶压边', (tower_x, tower_y, 1.938), (.936, .698, .010), caps, bevel=.0013)
    box(tower, '幕墙底部收边', (tower_x, tower_y, .495), (.936, .698, .010), caps, bevel=.0010)
    box(tower, '退后的一层承托结构', (tower_x, tower_y, .461), (.854, .631, .058), support)
    for i in range(23):
        x = tower_x + (i - 11) * .038
        box(tower, f'塔底阴影格栅 {i+1:02d}', (x, tower_y, .488), (.004, .682, .009), mullion)
    for side in (-1, 1):
        box(tower, '屋面长女儿墙', (tower_x, tower_y + side * .341, 1.949), (.931, .012, .014), caps, bevel=.0007)
        box(tower, '屋面短女儿墙', (tower_x + side * .462, tower_y, 1.949), (.012, .677, .014), caps, bevel=.0007)
    box(tower, '屋面内侧', (tower_x, tower_y, 1.944), (.902, .664, .005), dark_roof)
    for i, x in enumerate((-.129, .194)):
        box(tower, f'低矮的屋面设备罩 {i+1}', (x, .123, 1.949), (.144, .111, .013), caps, bevel=.0009)

    box(podium, '落地入口与深色踢脚', (-.030, -.047, .041), (1.071, .862, .051), support, bevel=.002)

    def curtainwall(name, cx, cy, bottom, top, width, depth, count):
        mid = (bottom + top) / 2
        height = top - bottom
        box(glazing, name + ' 暗色内腔', (cx, cy, mid), (width, depth, height), support)
        for front in (-1, 1):
            for index in range(count):
                x = cx + width * ((index + .5) / count - .5)
                window = windows[rng.randrange(len(windows))]
                box(glazing, name + f' 长面玻璃 {front} {index:02d}', (x, cy + front * (depth / 2 + .0008), mid),
                    (width / count - .0030, .0024, height - .004), window)
        side_count = max(6, round(count * depth / width))
        for side in (-1, 1):
            for index in range(side_count):
                y = cy + depth * ((index + .5) / side_count - .5)
                window = windows[rng.randrange(len(windows))]
                box(glazing, name + f' 短面玻璃 {side} {index:02d}', (cx + side * (width / 2 + .0008), y, mid),
                    (.0024, depth / side_count - .0032, height - .004), window)

    curtainwall('首层大厅', -.030, -.047, .030, .089, 1.078, .867, 18)
    box(glazing, '入口门框', (-.13, -.483, .051), (.167, .009, .052), mullion, bevel=.001)
    for x in (-.173, -.121, -.069):
        box(glazing, '入口烟蓝玻璃门', (x, -.489, .052), (.046, .004, .045), windows[1])

    def foliage(subdivisions, name):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdivisions, radius=1)
        prototype = bpy.context.object
        mesh = prototype.data
        mesh.name = name
        mesh.materials.append(leaf_mats[0])
        bpy.data.objects.remove(prototype, do_unlink=True)
        return mesh

    shrub_mesh = foliage(1, '共用的低模灌木叶冠')
    tree_mesh = foliage(2, '共用的小乔木叶冠')

    def leaves(name, x, y, z, radii, mesh):
        plant = bpy.data.objects.new(name, mesh)
        landscaping.objects.link(plant)
        plant.location = (x, y, z)
        plant.scale = radii
        plant.rotation_euler = (.1, .16, rng.random() * math.tau)
        plant.material_slots[0].link = 'OBJECT'
        plant.material_slots[0].material = rng.choice(leaf_mats)

    decks = [
        # level, center, overhang footprint, upper glazing footprint
        (.091, -.027, -.043, 1.192, .995, 1.041, .846),
        (.174, -.012, -.024, 1.148, .938, 1.000, .791),
        (.255, -.034, -.036, 1.198, 1.012, 1.048, .813),
        (.335, -.024, -.005, 1.105, .908, .961, .760),
        (.417, .019, .034, 1.067, .840, .867, .666),
    ]
    for i, (height, cx, cy, width, depth, inner_x, inner_y) in enumerate(decks, 1):
        box(podium, f'第 {i} 层穿孔飘檐', (cx, cy, height), (width, depth, .028), cladding, decking, .0014)
        box(podium, f'第 {i} 层灰色底板', (cx, cy, height - .018), (width - .026, depth - .024, .009), support)
        hi = decks[i][0] - .015 if i < len(decks) else .459
        curtainwall(f'第 {i} 层退进玻璃', cx + .014, cy + .021, height + .014,
                    hi, inner_x, inner_y, 13)
        for side in (-1, 1):
            y = cy + side * (depth / 2 - .035)
            box(landscaping, f'第 {i} 层长边种植槽 {side}', (cx, y, height + .017),
                (width - .089, .035, .008), decking)
            for j in range(13):
                x = cx + (j / 12 - .5) * (width - .143) + rng.uniform(-.009, .009)
                radius = rng.uniform(.022, .034)
                leaves(f'第 {i} 层长边植被 {side} {j:02d}', x, y + rng.uniform(-.008, .008),
                       height + .026, (radius * 1.52, radius * .60, radius * rng.uniform(.46, .78)), shrub_mesh)
        for side in (-1, 1):
            x = cx + side * (width / 2 - .044)
            for j in range(7):
                y = cy + (j / 6 - .5) * (depth - .139)
                radius = rng.uniform(.022, .032)
                leaves(f'第 {i} 层短边植被 {side} {j:02d}', x, y, height + .023,
                       (radius * .63, radius * 1.54, radius * .68), shrub_mesh)

    trees = [(-.405, -.345, .438, .047), (.351, -.337, .441, .035),
             (.491, .262, .436, .030), (-.528, -.101, .273, .030), (.477, -.434, .271, .034),
             (-.329, -.470, .109, .025), (.402, .334, .354, .029)]
    for i, (x, y, z, radius) in enumerate(trees, 1):
        box(landscaping, f'露台小乔木 {i} 树干', (x, y, z + radius * .57),
            (radius * .11, radius * .11, radius * 1.13), bark)
        for j in range(7):
            angle = j * (math.tau / 7)
            dx, dy = math.cos(angle) * radius * .65, math.sin(angle) * radius * .55
            height = z + radius * rng.uniform(.78, 1.83)
            leaves(f'露台小乔木 {i} 叶冠 {j+1}', x + dx, y + dy, height,
                   (radius * rng.uniform(.38, .68), radius * rng.uniform(.37, .56),
                    radius * rng.uniform(.48, .69)), tree_mesh)

    model['建筑名称'] = '超级计算机组'
    model['规划建筑槽'] = '共享建筑槽'
    model['地图布置'] = '每座对应一栋模型'
    model['轴向'] = 'Blender Z 向上，游戏原生 Y 向上'
    return model


def aim(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat('-Z', 'Y').to_euler()


def studio(scene):
    group = collection(scene, '预览｜摄影棚')
    floor = material('浅灰蓝背景', (.315, .368, .420), .83)
    box(group, '预览地面', (0, 0, -.037), (200, 200, .070), floor)
    world = bpy.data.worlds.new('冷白天空散射')
    world.use_nodes = True
    background = world.node_tree.nodes.get('Background')
    background.inputs['Color'].default_value = (.66, .76, .90, 1)
    background.inputs['Strength'].default_value = .48
    scene.world = world
    for name, point, power, radius, color in (
            ('主光', (-3, -4, 5), 435, 4.4, (1, .92, .82)),
            ('补光', (4, -2, 2.7), 175, 3.0, (.75, .86, 1)),
            ('轮廓光', (0.7, 3.5, 4.3), 330, 3.2, (.80, .91, 1))):
        data = bpy.data.lights.new(name, 'AREA')
        data.energy, data.size, data.color = power, radius, color
        light = bpy.data.objects.new(name, data)
        group.objects.link(light)
        light.location = point
        aim(light, (0, 0, .92))
    camera_data = bpy.data.cameras.new('检查视角')
    camera_data.type = 'ORTHO'
    camera = bpy.data.objects.new('检查视角', camera_data)
    group.objects.link(camera)
    scene.camera = camera
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = .04
    scene.cycles.max_bounces = 4
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 4
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 1224
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    return camera


def set_view(camera, location, scale, target=(0, 0, .99)):
    factor = camera.get('预览尺寸倍率', 1.0)
    camera.location = Vector(location) * factor
    aim(camera, Vector(target) * factor)
    camera.data.ortho_scale = scale * factor


def keep_world_material_scale(factor):
    for surface in bpy.data.materials:
        if not surface.use_nodes:
            continue
        nodes = surface.node_tree.nodes
        links = surface.node_tree.links
        for geometry in [node for node in nodes if node.type == 'NEW_GEOMETRY']:
            position = geometry.outputs['Position']
            if not position.is_linked:
                continue
            targets = [edge.to_socket for edge in position.links]
            scale = nodes.new('ShaderNodeVectorMath')
            scale.operation = 'SCALE'
            scale.inputs['Scale'].default_value = 1 / factor
            scale.label = '保持原有世界坐标纹理比例'
            for target in targets:
                links.new(scale.outputs[0], target)
            links.new(position, scale.inputs[0])


def save_studio_model(model, camera, metrics, path):
    """Save this batch at its assigned scale, keeping the studio framing proportional."""
    factor = 2.0 if path.parent.name in DOUBLE_SIZE_ASSETS else 1.0
    current = model.get('尺寸倍率', 1.0)
    if current != factor:
        assert current == 1.0
        for ob in model.all_objects:
            ob.location *= factor
            ob.scale *= factor
        for ob in camera.users_collection[0].objects:
            ob.location *= factor
            if ob.type == 'LIGHT':
                ob.data.energy *= factor**2
                ob.data.size *= factor
                if ob.data.shape in {'RECTANGLE', 'ELLIPSE'}:
                    ob.data.size_y *= factor
            elif ob.type == 'CAMERA':
                ob.data.ortho_scale *= factor
            elif ob.type == 'MESH':
                ob.scale *= factor
        for screen in bpy.data.screens:
            for area in screen.areas:
                if area.type == 'VIEW_3D':
                    view = area.spaces.active.region_3d
                    view.view_location *= factor
                    view.view_distance *= factor
        keep_world_material_scale(factor)
        model['尺寸倍率'] = factor
        camera['预览尺寸倍率'] = factor
        metrics['display_scale'] = factor
        metrics['unscaled_native_xyz'] = metrics['native_xyz']
        # The existing measurements are rounded. Measure the scaled geometry in world space.
        graph = bpy.context.evaluated_depsgraph_get()
        points = []
        for ob in model.all_objects:
            evaluated = ob.evaluated_get(graph)
            mesh = evaluated.to_mesh()
            points.extend(evaluated.matrix_world @ vertex.co for vertex in mesh.vertices)
            evaluated.to_mesh_clear()
        low = [min(point[i] for point in points) for i in range(3)]
        high = [max(point[i] for point in points) for i in range(3)]
        metrics['native_xyz'] = [round(high[i]-low[i],5) for i in (0,2,1)]
        metrics['ground_offset'] = low[2]
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True)


def align_to_ground(model):
    graph = bpy.context.evaluated_depsgraph_get()
    lowest = float('inf')
    for ob in model.all_objects:
        evaluated = ob.evaluated_get(graph)
        mesh = evaluated.to_mesh()
        lowest = min(lowest, min((evaluated.matrix_world @ v.co).z for v in mesh.vertices))
        evaluated.to_mesh_clear()
    for ob in model.all_objects:
        ob.location.z -= lowest
    bpy.context.view_layer.update()


def geometry_summary(model):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    meshes = [ob for ob in model.all_objects if ob.type == 'MESH']
    evaluated = [ob.evaluated_get(depsgraph) for ob in meshes]
    points = [ob.matrix_world @ vertex.co for ob in evaluated for vertex in ob.data.vertices]
    low = [min(p[i] for p in points) for i in range(3)]
    high = [max(p[i] for p in points) for i in range(3)]
    native_xyz = [round(high[i] - low[i], 5) for i in (0, 2, 1)]
    assert abs(low[2]) < 1e-5
    assert all(value <= limit for value, limit in zip(native_xyz, (1.25, 2.05, 1.74))), native_xyz
    triangles = sum(sum(len(face.vertices)-2 for face in ob.data.polygons) for ob in meshes)
    return {'native_xyz': native_xyz, 'ground_offset': low[2], 'editable_meshes': len(meshes),
            'base_geometry_triangles': triangles, 'preview_objects_excluded': True}


def build():
    SOURCE.mkdir(parents=True, exist_ok=True)
    PREVIEWS.mkdir(exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '超级计算机组｜模型预览'
    model = make_building(scene)
    align_to_ground(model)
    camera = studio(scene)
    summary = geometry_summary(model)
    views = [
        ('01_正面斜视', (-4.3, -6.3, 1.15), 2.32, (0, 0, .955)),
        ('02_侧后方斜视', (4.8, 5.4, 3.12), 2.48, (0, 0, .95)),
    ]
    set_view(camera, *views[0][1:])
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector((0, 0, .98))
                space.region_3d.view_distance = 3.45
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model, camera, summary, MODEL)
    for name, location, scale, target in views:
        set_view(camera, location, scale, target)
        scene.render.filepath = str(PREVIEWS / (name + '.png'))
        bpy.ops.render.render(write_still=True)
    (SOURCE / 'model-validation.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('SUPERCOMPUTER_MODEL', json.dumps(summary), flush=True)


if __name__ == '__main__':
    build()
