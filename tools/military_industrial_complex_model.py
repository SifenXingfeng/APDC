"""Build an unbranded, editable industrial hall and render two studio views."""

import json
from pathlib import Path
import random
import sys

import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from civilian_industrial_complex_model import dimensions, ribbed_skin, wall_mesh
from medical_complex_model import beam, mesh_object, prism
from supercomputer_complex_model import (
    align_to_ground, box, collection, material, save_studio_model, set_view, studio,
)

SOURCE = TOOLS.parent / 'art_source' / 'military_industrial_complex'


def covered_outline(group, name, outline, z, height, width, surface):
    """Build a continuous rim on the orthogonal roof outline."""
    normals = [Vector((b[1]-a[1], a[0]-b[0])).normalized()
               for a,b in zip(outline,outline[1:]+outline[:1])]
    corners = [Vector(point) for point in outline]
    offsets = [(normal+normals[i-1])*(width/2) for i,normal in enumerate(normals)]
    outer = [p+off for p,off in zip(corners,offsets)]
    inner = [p-off for p,off in zip(corners,offsets)]
    vertices = [(p.x,p.y,level) for level in (z,z+height) for ring in (outer,inner) for p in ring]
    n = len(outline)
    faces = []
    for i in range(n):
        j = (i+1)%n
        faces.extend([(i,j,j+2*n,i+2*n),
                      (i+n,i+3*n,j+3*n,j+n),
                      (i+2*n,j+2*n,j+3*n,i+3*n),
                      (i,i+n,j+n,j)])
    mesh_object(group,name,vertices,faces,[surface])


def services(group, x, steel, dark, frame, safety):
    """External air-handling stack along the hall's service elevation."""
    y = -.548
    box(group, '通风机组底座', (x, y-.010, .024), (.072,.062,.024), steel)
    box(group, '室外通风机箱', (x,y,.068), (.052,.048,.080), steel, bevel=.0010)
    box(group, '接入厂房的扁平竖向风管', (x,y+.016,.145), (.035,.031,.112), steel)
    box(group, '高位通风格栅底板', (x,y-.001,.163), (.032,.005,.068), dark)
    for i in range(7):
        box(group, '竖向风管百叶', (x,y-.004,.137+i*.009), (.031,.0025,.0031), steel)
    outlet = box(group, '风管顶部弯头箱', (x,y+.014,.204), (.043,.037,.017), frame, bevel=.0010)
    outlet.rotation_euler.z = .011
    box(group, '检修钢平台', (x,y-.009,.042), (.071,.063,.006), dark)
    for offset in (-.028,.028):
        box(group, '检修平台落地支腿', (x+offset,y-.033,.028), (.0038,.0040,.032), dark)
        box(group, '检修平台栏杆横边', (x+offset,y-.015,.062), (.0024,.035,.0024), safety)
        box(group, '检修平台栏杆立柱', (x+offset,y-.033,.053), (.0024,.0024,.020), safety)
    for z in (.054,.063):
        box(group, '检修平台护栏', (x,y-.034,z), (.057,.0025,.0025), safety)
    beam(group, '检修平台交叉拉杆', (x-.028,y-.033,.014),(x+.028,y-.033,.040),
         .0024,.0024,dark)


def glass_entrance(group, wall, metal, window, frame, rng):
    start, end = -.273, -.063
    box(group, '入口门厅结构', (.775,(start+end)/2,.111), (.058,end-start,.177), wall)
    box(group, '玻璃幕墙暗色背板', (.805,(start+end)/2,.113),
        (.005,end-start,.173), metal)
    for column in range(7):
        y = start+(column+.5)*(end-start)/7
        for row in range(4):
            z = .045+row*.043
            box(group, '门厅玻璃', (.809,y,z), (.003,.0275,.0400), rng.choice(window))
        box(group, '玻璃门厅竖向框架', (.812,y-(end-start)/14,.110),
            (.0038,.0022,.175), frame)
    for z in (.028,.067,.110,.153,.194):
        box(group, '玻璃门厅横向细框', (.812,(start+end)/2,z), (.003,.211,.0024), frame)
    for y in (start,end):
        box(group, '入口端部立梃', (.813,y,.109), (.007,.006,.178), frame)
    box(group, '独立入口双扇玻璃门', (.814,-.157,.047), (.003,.053,.048), window[0])
    box(group, '入口门中框', (.816,-.157,.046), (.003,.0023,.048), frame)
    points = [(.758,-.278,.213),(.882,-.269,.184),(.882,-.091,.184),(.758,-.056,.206)]
    vertices = points + [(x,y,z+.010) for x,y,z in points]
    mesh_object(group, '外挑的折线形白色门厅雨棚', vertices,
                [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],
                [wall])
    for y in (-.254,-.099):
        beam(group, '玻璃门厅雨棚钢拉撑', (.818,y,.151),(.869,y,.186), .003,.003,frame)


def mechanical_terrace(group, steel, silver, louvre, base, safety):
    box(group, '平台后排机组底架', (.407,.231,.230), (.300,.052,.011), base)
    for i in range(5):
        x = .290+i*.055
        box(group, '平台后排冷却机箱', (x,.231,.259), (.047,.047,.048), steel, bevel=.0011)
        for vent in range(4):
            box(group, '冷却机箱横向百叶', (x,.206,.248+vent*.006), (.039,.002,.0021), louvre)
        box(group, '冷却机箱竖框', (x,.205,.260), (.003,.003,.042), silver)
    for i, y in enumerate((-.101,.047), 1):
        box(group, f'{i} 号设备检修底架', (.617,y,.232), (.221,.077,.013), base)
        box(group, f'{i} 号中央换气机组', (.591,y,.271), (.120,.061,.067), steel, bevel=.0014)
        box(group, '换气机组顶盖', (.590,y,.307), (.128,.066,.007), silver)
        for x in (.552,.578,.604,.630):
            box(group, '机箱排风百叶', (x,y-.031,.271), (.019,.002,.040), louvre)
        duct_z = .293
        box(group, '设备平台架空主风道', (.511,y,duct_z),
            (.147,.030,.034), silver, bevel=.003)
        for x in (.457,.484,.520,.550):
            box(group, '保温风管套箍', (x,y,duct_z), (.0028,.032,.036), steel, bevel=.0012)
        for x in (.462,.518):
            box(group, '主风道竖向钢支座', (x,y,.249), (.005,.006,.053), base)
    box(group, '带独立弯头的联通风道', (.684,-.024,.294), (.033,.178,.034), silver, bevel=.003)
    for y in (-.113,.064):
        box(group, '联通风道竖向弯头', (.684,y,.266), (.036,.031,.062), silver, bevel=.002)
    for x in (.359,.724):
        box(group, '平台小型通风帽', (x,.133,.243), (.022,.022,.033), steel, bevel=.001)
    for y in (-.234,-.187):
        box(group, '小型检修拉杆护栏', (.527,y,.250), (.004,.004,.045), safety)
    box(group, '小型检修拉杆护栏横档', (.527,-.2105,.271),
        (.004,.047,.003), safety)


def building(scene):
    model = collection(scene, '军用工业复合体')
    hull = collection(scene, '01｜浅灰厂房与深蓝腰线', model)
    roof = collection(scene, '02｜平屋面和下沉设备平台', model)
    glazing = collection(scene, '03｜下沉区玻璃门厅', model)
    fixtures = collection(scene, '04｜通风与装卸门', model)
    ivory = (.64,.67,.695)
    walls = ribbed_skin('浅灰竖缝工业墙板', [(0,ivory),(1,ivory)], .0044,.10)
    navy = (.014,.038,.072)
    stripe = ribbed_skin('深海军蓝连续腰线', [(0,navy),(1,navy)], .0044,.09)
    trim = material('浅灰墙板压边', (.66,.70,.72), .57, .19)
    membrane = material('暖浅灰平屋面', (.521,.497,.458), .76, .06)
    membrane_joint = material('平屋面压缝', (.486,.460,.429), .75, .08)
    inset = material('下沉平台灰蓝屋面', (.258,.318,.368), .77, .09)
    steel = material('通风设备灰钢', (.216,.331,.397), .53, .33)
    frame = material('喷砂淡灰铝框', (.435,.520,.557), .42, .30)
    silver = material('浅银灰金属风道', (.55,.586,.595), .38, .38)
    metal = material('暗灰门框及机座', (.073,.097,.115), .66, .24)
    louvre = material('百叶和滑轨阴影', (.083,.131,.165), .59, .21)
    safety = material('维护栏杆哑光黄', (.504,.344,.055), .65, .09)
    window = [material(f'门厅冷蓝玻璃 {i+1}',color,.25,.36)
              for i,color in enumerate(((.037,.092,.128),(.045,.109,.151),
                                         (.052,.128,.171),(.063,.145,.176)))]
    rng = random.Random(6194)

    outline = [(-.842,-.516),(.843,-.516),(.843,-.277),(.147,-.277),
               (.147,.250),(.843,.250),(.843,.513),(-.842,.513)]
    wall_mesh(hull, '高跨厂房灰色墙板', outline, .012,.276,walls,trim)
    wall_mesh(hull, '完整转角蓝色腰线', outline,.276,.313,stripe,trim)
    wall_mesh(hull, '腰线以上的灰墙收头', outline,.313,.389,walls,trim)
    prism(roof, '厂房全幅平屋面', outline,.389,.391,trim,membrane)
    covered_outline(roof, '薄女儿墙', outline,.391,.012,.008,trim)
    covered_outline(roof, '女儿墙顶压帽', outline,.403,.003,.010,frame)
    for y in (-.483,-.416,-.350,-.305,-.212,-.123,-.032,.064,.155,.228,.280,.359,.436,.481):
        end = .831 if y < -.282 or y > .255 else .132
        box(roof, '平屋面纵向接缝', ((end-.830)/2,y,.3912),
            (end+.830,.00115,.00065), membrane_joint)
    for x,y in ((-.673,.459),(-.609,.458),(-.493,.458),(-.131,.469),(.702,.462),(.102,-.331)):
        box(roof,'靠屋缘的小型排气帽',(x,y,.398),(.012,.016,.014),trim,bevel=.0008)

    box(roof, '下沉平台下方浅灰裙房', (.455,-.013,.119), (.617,.527,.215),walls)
    box(roof, '下沉设备平台顶板', (.454,-.013,.224), (.622,.527,.008),inset)
    box(roof, '设备平台外边梁', (.764,-.012,.225), (.011,.516,.020),trim)
    for x in (.217,.334,.446,.558):
        box(roof, '平台接缝', (x,-.014,.2282), (.001,.505,.0005), membrane_joint)
    mechanical_terrace(roof,steel,silver,louvre,metal,safety)
    glass_entrance(glazing,trim,metal,window,frame,rng)

    for x in (-.661,-.426,-.159):
        services(fixtures,x,steel,metal,frame,safety)
    for x in (-.760,-.518,-.309,.111,.732):
        box(fixtures, '厂房外墙维护门', (x,-.517,.037), (.017,.005,.045),steel)
        box(fixtures, '维护门门上灯', (x,-.520,.069), (.007,.005,.0035),frame)
    for x in (-.364,.309):
        box(fixtures, '侧墙物料装卸门套', (x,-.516,.046), (.045,.007,.070),metal)
        box(fixtures, '侧墙深色门板', (x,-.520,.046), (.034,.003,.065),louvre)
    for y in (-.389,.380):
        box(fixtures, '短立面高跨卷门凹框', (.844,y,.079), (.006,.131,.132),metal)
        box(fixtures, '浅灰高跨卷门', (.848,y,.079), (.006,.121,.124),steel)
        for i in range(7):
            box(fixtures,'浅灰卷门横缝',(.852,y,.028+i*.017),(.001,.119,.0011),louvre)
        box(fixtures,'卷门浅灰门楣',(.851,y,.149),(.009,.137,.009),trim)
    for x in (-.722,-.470,-.216,.038,.290,.544,.769):
        box(fixtures, '腰线上方外墙灯', (x,-.517,.344), (.006,.004,.0021),silver)
    for x in (-.582,-.263,.015,.434,.686):
        box(fixtures,'背立面地脚通风百叶',(x,.514,.054),(.026,.005,.016),louvre)

    model['建筑名称'] = '军用工业复合体'
    model['规划建筑槽'] = '共享建筑槽'
    model['地图布置'] = '每座对应一栋模型'
    return model


def build():
    renders = SOURCE / 'renders'
    renders.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '军用工业复合体｜模型预览'
    model = building(scene)
    align_to_ground(model)
    camera = studio(scene)
    scene.render.resolution_x, scene.render.resolution_y = 1200, 870
    scene.cycles.samples = 28
    metrics = dimensions(model, limits=(1.76,2.05,1.12))
    views = [
        ('01_厂房斜视', (3.70,-5.45,3.15), 2.18, (0,0,.19)),
        ('02_设备平台俯视', (5.05,-1.30,5.90), 2.40, (0,0,.17)),
    ]
    set_view(camera,*views[0][1:])
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector((0,0,.20))
                space.region_3d.view_distance = 3.4
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model, camera, metrics, SOURCE/'军用工业复合体.blend')
    for name, location, scale, target in views:
        set_view(camera,location,scale,target)
        scene.render.filepath = str(renders/(name+'.png'))
        bpy.ops.render.render(write_still=True)
    (SOURCE/'model-validation.json').write_text(
        json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('MILITARY_INDUSTRIAL_COMPLEX_MODEL',json.dumps(metrics),flush=True)


if __name__ == '__main__':
    build()
