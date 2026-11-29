"""Build the editable medical center and render its study views in Blender."""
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
from medical_complex_model import prism
from supercomputer_complex_model import box, collection, material, save_studio_model, set_view, studio

SOURCE = TOOLS.parent / 'art_source' / 'medical_center_reference'
SIZE_LIMITS = (1.86, .75, 1.09)


def outline(width, depth, corner=.008):
    x, y = width / 2, depth / 2
    return [(-x+corner, -y), (x-corner, -y), (x, -y+corner), (x, y-corner),
            (x-corner, y), (-x+corner, y), (-x, y-corner), (-x, -y+corner)]


def ribbon(group, name, profile, low, high, frame, panes, rng,
           accents=(), lit_share=.42):
    prism(group, name + '窗梃与窗背', profile, low, high, frame)
    quads = []
    for edge, (a, b) in enumerate(zip(profile, profile[1:] + profile[:1])):
        start, stop = Vector(a), Vector(b)
        direction = (stop - start).normalized()
        outward = Vector((direction.y, -direction.x)) * .00065
        length = (stop - start).length
        bays = max(1, round(length / .049))
        for bay in range(bays):
            p = start + direction * (length * bay / bays + .00074) + outward
            q = start + direction * (length * (bay + 1) / bays - .00074) + outward
            index = rng.randrange(4, 6) if rng.random() < lit_share else rng.randrange(4)
            center_x = (p.x + q.x) / 2
            for facade, left, right, panel_index in accents:
                if facade == edge and left <= center_x <= right:
                    index = panel_index
                    break
            quads.append(([(p.x, p.y, low+.0012), (q.x, q.y, low+.0012),
                           (q.x, q.y, high-.0012), (p.x, p.y, high-.0012)], index))
            if index in (4, 5):
                # Lit rooms have small ceiling highlights behind darker glazing.
                p = p.lerp(q, rng.uniform(.12, .32)) + outward
                q = q.lerp(p, rng.uniform(.12, .39)) + outward
                sill = low + (high-low)*.67
                head = low + (high-low)*.81
                quads.append(([(p.x, p.y, sill), (q.x, q.y, sill),
                               (q.x, q.y, head), (p.x, p.y, head)], index+4))
            if index == 6 and -.620 < center_x < -.390:
                p += outward
                q += outward
                quads.append(([(p.x, p.y, low+.008), (q.x, q.y, low+.008),
                               (q.x, q.y, low+.032), (p.x, p.y, low+.032)], 2))
    panel_mesh(group, name + '幕墙分格', quads, panes)


def building(scene):
    model = collection(scene, '医疗中心')
    lobby = collection(scene, '01｜地面门厅与下层横窗', model)
    transfer = collection(scene, '02｜内退转换层', model)
    upper = collection(scene, '03｜上部横窗与设备屋顶', model)

    concrete = material('浅灰结构与柱', (.44, .46, .46), .67)
    silver = material('下层银白横向遮阳板', (.70, .75, .78), .39, .25)
    pale = material('上层暖灰铝板', (.60, .56, .50), .43, .18)
    frame = material('深灰绿幕墙立梃', (.063, .084, .089), .43, .27)
    plant = material('石墨灰设备机房', (.19, .21, .22), .62)
    louver = material('设备百叶水平折边', (.245, .268, .28), .46, .18)
    roof = material('灰色屋面', (.323, .352, .363), .74)
    shaft = material('灰白竖向铝覆板', (.76, .79, .79), .53, .12)
    seam = material('覆板细缝', (.56, .60, .63), .54, .12)
    orange = material('转换层橙色墙板', (.70, .262, .075), .57)
    burgundy = material('转换层暗红内墙', (.305, .072, .066), .57)
    green_steel = material('首层绿色进气百叶', (.13, .24, .22), .46, .23)

    panes = [material(name, color, .25, .29) for name, color in (
        ('灰绿色玻璃', (.105, .175, .177)), ('暗蓝玻璃', (.079, .141, .165)),
        ('浅灰绿色玻璃', (.145, .206, .207)), ('反光玻璃', (.164, .219, .228)),
        ('室内暖白窗格', (.184, .206, .182)), ('室内浅金窗格', (.218, .210, .176)),
    )]
    lit = []
    warm_white, warm_gold = (1, .83, .60), (1, .69, .37)
    panes.extend((orange, burgundy, material('窗内冷暖白灯', (.34, .34, .27)),
                  material('窗内浅金灯', (.36, .33, .23))))
    for surface, color, strength in (
        (panes[4], warm_white, .29), (panes[5], warm_gold, .44),
        (panes[8], warm_white, 1.7), (panes[9], warm_gold, 2.3),
        (orange, (1, .32, .081), .18),
    ):
        bsdf = surface.node_tree.nodes['Principled BSDF']
        bsdf.inputs['Emission Color'].default_value = (*color, 1)
        lit.append((bsdf.inputs['Emission Strength'], strength))
    rng = random.Random(60218)

    # The entrance podium is part of the structure and begins at ground level.
    prism(lobby, '首层墙脚', outline(1.668, .942), 0, .012, concrete)
    ribbon(lobby, '底层通高入口', outline(1.668, .942), .012, .076, frame, panes, rng)
    for side in (-1, 1):
        for bay in range(9):
            box(lobby, '首层结构立柱', ((bay-4)*.194, side*.488, .042),
                (.017, .022, .084), concrete)
        for bay in range(3):
            box(lobby, '山墙结构立柱', (side*.849, (bay-1)*.28, .041),
                (.023, .019, .082), concrete)
    box(lobby, '正面门厅短雨棚', (-.241, -.497, .055), (.275, .089, .010), silver,
        bevel=.0012)
    box(lobby, '端部进气机柜', (-.844, -.207, .019), (.046, .230, .038), frame)
    for row in range(4):
        box(lobby, '进气机柜绿色横叶', (-.870, -.207, .008+row*.009),
            (.013, .233, .0048), green_steel)

    prism(lobby, '首层上缘遮檐', outline(1.846, 1.057), .076, .092, silver)
    for floor in range(5):
        z = .092 + floor*.054
        width = 1.84 - floor*.006
        depth = 1.055 - floor*.004
        ribbon(lobby, f'下部第{floor+1}道横窗', outline(width-.025, depth-.028),
               z, z+.022, frame, panes, rng, lit_share=.51)
        loft(lobby, f'下部第{floor+1}道外倾遮阳板', [
            (z+.022, outline(width-.018, depth-.018)),
            (z+.027, outline(width, depth)),
            (z+.051, outline(width-.023, depth-.022)),
            (z+.054, outline(width-.023, depth-.022)),
        ], silver)

    prism(transfer, '转换层外沿楼板', outline(1.806, 1.026), .362, .369, silver)
    ribbon(transfer, '内退转换层通高幕墙', outline(1.654, .901), .369, .426,
           frame, panes, rng, accents=((0, -.718, -.333, 6),
                                      (2, .510, .728, 7)), lit_share=.59)
    for side in (-1, 1):
        for bay in range(7):
            box(transfer, '转换层承托柱', ((bay-3)*.258, side*.481, .3975),
                (.010, .015, .057), concrete)
        for bay in (-1, 1):
            box(transfer, '转换层端柱', (side*.856, bay*.333, .3975),
                (.014, .011, .057), concrete)
    box(transfer, '正面转换层短红色窗下沿', (.579, -.452, .374),
        (.329, .007, .004), burgundy)

    prism(upper, '上部外挑底面', outline(1.835, 1.041), .426, .441, pale)
    for floor in range(3):
        z = .441 + floor*.048
        ribbon(upper, f'上部第{floor+1}道横窗', outline(1.817, 1.021),
               z, z+.022, frame, panes, rng, lit_share=.54)
        prism(upper, f'上部第{floor+1}道暖灰横带', outline(1.835, 1.041),
              z+.022, z+.048, pale)
    prism(upper, '屋面女儿墙压顶与屋面', outline(1.831, 1.037), .585, .593, pale, roof)
    box(upper, '长条灰色设备机房', (0, .051, .630), (1.506, .735, .074), plant, roof,
        bevel=.0014)
    for y in (.051-.368, .051+.368):
        for row in range(10):
            box(upper, '设备机房水平百叶', (0, y, .600 + row*.0068),
                (1.499, .0032, .0012), louver)

    for x in (-.365, .339):
        box(upper, '白色竖向设备塔', (x, .024, .665), (.152, .773, .144),
            shaft, shaft, bevel=.0013)
        for side in (-1, 1):
            for line in range(-2, 3):
                box(upper, '设备塔白铝板竖缝', (x + line*.024, .024+side*.387, .666),
                    (.0009, .0012, .140), seam)
        for y in (-.312, .353):
            box(upper, '设备塔屋面检修盖板', (x, y, .739), (.082, .048, .004), roof)
    for x in (-.642, -.140, .127, .606):
        box(upper, '低矮屋面排气口', (x, .151, .668), (.087, .069, .010), louver,
            bevel=.0014)

    model['尺寸倍率'] = 1.0
    return model, lit


def lighting(lit, dusk):
    scene = bpy.context.scene
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Strength'].default_value = .25 if dusk else .48
    background.inputs['Color'].default_value = (.40, .53, .90, 1) if dusk else (.66, .76, .90, 1)
    for name, night, day in (('主光', 145, 435), ('补光', 73, 175), ('轮廓光', 110, 330)):
        bpy.data.objects[name].data.energy = night if dusk else day
    for socket, strength in lit:
        socket.default_value = strength if dusk else .019


def build():
    renders = SOURCE / 'renders'
    renders.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '医疗中心｜模型预览'
    model, lit = building(scene)
    camera = studio(scene)
    scene.render.resolution_x, scene.render.resolution_y = 1220, 850
    scene.render.threads = 6
    metrics = dimensions(model, limits=SIZE_LIMITS)
    views = [
        ('01_横窗与退台暮色', (-3.3, -6.75, 1.80), 2.32, .352, True),
        ('02_屋顶与裙楼俯视', (4.15, -6.50, 4.22), 2.31, .326, False),
    ]
    set_view(camera, views[0][1], views[0][2], target=(0, 0, .352))
    lighting(lit, False)
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector((0, 0, .352))
                space.region_3d.view_distance = 3.5
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model, camera, metrics, SOURCE / '医疗中心.blend')
    for name, location, scale, height, dusk in views:
        set_view(camera, location, scale, target=(0, 0, height))
        lighting(lit, dusk)
        scene.render.filepath = str(renders / (name + '.png'))
        bpy.ops.render.render(write_still=True)
    print('MEDICAL_CENTER_MODEL', metrics, flush=True)


if __name__ == '__main__':
    build()
