"""Build the agricultural research center and render dusk and daylight views."""

import json
from pathlib import Path
import random
import sys

import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0,str(TOOLS))
from civilian_industrial_complex_model import dimensions
from medical_complex_model import beam, mesh_object
from supercomputer_complex_model import (
    aim, box, collection, material, save_studio_model, set_view, studio,
)

SOURCE = TOOLS.parent/'art_source'/'agricultural_research_center'
WIDTH, FRONT, BACK = 1.392, -.536, .541
EAVE, RIDGE, BAYS = .641, .669, 17


def pane(name, tint, clarity, roughness=.23):
    glass = material(name,tint,roughness,.23)
    nodes,links = glass.node_tree.nodes,glass.node_tree.links
    transparent = nodes.new('ShaderNodeBsdfTransparent')
    transparent.inputs['Color'].default_value = (.89,.96,.96,1)
    optical = nodes.get('Principled BSDF')
    optical.inputs['Coat Weight'].default_value = .38
    optical.inputs['Coat Roughness'].default_value = .15
    mix = nodes.new('ShaderNodeMixShader')
    mix.inputs[0].default_value = clarity
    links.new(optical.outputs[0],mix.inputs[1])
    links.new(transparent.outputs[0],mix.inputs[2])
    links.new(mix.outputs[0],nodes.get('Material Output').inputs['Surface'])
    return glass


def panel_mesh(group,name,quads,surfaces):
    vertices = [p for quad,index in quads for p in quad]
    faces = [tuple(range(i,i+4)) for i in range(0,len(vertices),4)]
    ob = mesh_object(group,name,vertices,faces,surfaces)
    for face,(_,index) in zip(ob.data.polygons,quads):
        face.material_index = index


def greenhouse_shell(exterior, cover, glazing, roof_glass, steel, mullion, belt, rng):
    pairs = [(i*WIDTH/(2*BAYS)-WIDTH/2,FRONT-.018*(i%2),
              EAVE+(RIDGE-EAVE)*(i%2)) for i in range(2*BAYS+1)]
    levels = [.011,.074,.151,.180,.196,.270,.344,.365,.429,.482,.506,.574]
    facade = []
    roof = []
    for a,b in zip(pairs,pairs[1:]):
        ax,ay,az = a
        bx,by,bz = b
        band = len(glazing)-1
        for i in range(len(levels)):
            lo = levels[i]
            up_a,up_b = (levels[i+1],)*2 if i+1<len(levels) else (az,bz)
            dark = i in (3,6,9)
            facade.append(([(ax,ay,lo),(bx,by,lo),(bx,by,up_b),(ax,ay,up_a)],
                           band if dark else rng.randrange(band)))
            beam(exterior,'折面幕墙水平窗梃',(ax,ay-.0011,lo),(bx,by-.0011,lo),
                 .0021,.0025,belt if dark else mullion)
        beam(exterior,'玻璃折面屋檐',(ax,ay,az),(bx,by,bz),.0055,.0055,steel)
        beam(exterior,'玻璃折面竖向龙骨',(ax,ay,.010),(ax,ay,az),.0041,.0041,steel)
        for i in range(12):
            p,q = i/12,(i+1)/12
            ap,aq = ay+(BACK-ay)*p,ay+(BACK-ay)*q
            bp,bq = by+(BACK-by)*p,by+(BACK-by)*q
            roof.append(([(ax,ap,az),(bx,bp,bz),(bx,bq,bz),(ax,aq,az)],
                         rng.randrange(len(roof_glass))))
            beam(cover,'沿屋盖横铺的细铝檩条',(ax,ap,az+.0016),(bx,bp,bz+.0016),
                 .0022,.0022,mullion)
        beam(cover,'连栋温室纵槽和屋脊',(ax,ay,az+.0016),(ax,BACK,az+.0016),
             .0033,.0033,steel)
        beam(cover,'后侧折线檐口',(ax,BACK,az),(bx,BACK,bz),.0053,.0053,steel)
    x,y,z = pairs[-1]
    beam(exterior,'端部幕墙竖梃',(x,y,.010),(x,y,z),.0041,.0041,steel)
    beam(cover,'最后一条端部纵梁',(x,y,z),(x,BACK,z),.0047,.0047,steel)
    panel_mesh(exterior,'整排锯齿玻璃前立面',facade,glazing)
    panel_mesh(cover,'连续浅坡温室玻璃屋面',roof,roof_glass)


def services(group, service, ribs, glazing, frame, black):
    for side in (-1,1):
        x = side*WIDTH/2
        cells = 17
        for i in range(cells):
            lo = FRONT+(BACK-FRONT)*i/cells
            hi = FRONT+(BACK-FRONT)*(i+1)/cells
            y,span = (lo+hi)/2,hi-lo
            if i < 3 or (side == 1 and i < 8):
                panel_mesh(group,'转角连续透明窗',[
                    ([(x,lo,.011),(x,hi,.011),(x,hi,EAVE),(x,lo,EAVE)],0)
                ],[glazing])
            else:
                box(group,'实验侧墙灰色竖板',(x,y,.247),(.010,span-.002,.476),
                    service if i%3 else ribs)
                for v in (-.27,0,.27):
                    box(group,'侧墙窄缝压板',(x+side*.005,y+v*span,.245),
                        (.0018,.0016,.472),ribs)
                panel_mesh(group,'高位连续暖窗',[
                    ([(x,lo,.486),(x,hi,.486),(x,hi,EAVE),(x,lo,EAVE)],0)
                ],[glazing])
            box(group,'外侧立柱',(x,y-span*.50,.326),(.0054,.0039,.641),frame)
        for z in (.015,.180,.352,.487,EAVE):
            box(group,'侧面扣接横梁',(x,(FRONT+BACK)/2,z),(.007,BACK-FRONT,.004),frame)
    box(group,'北侧低部预制墙',(0,BACK,.240),(WIDTH,.012,.470),service)
    panel_mesh(group,'后部的连贯实验窗',[
        ([(-WIDTH/2,BACK,.475),(WIDTH/2,BACK,.475),(WIDTH/2,BACK,EAVE),
          (-WIDTH/2,BACK,EAVE)],0)
    ],[glazing])
    for i in range(BAYS+1):
        x = (i/BAYS-.5)*WIDTH
        box(group,'北侧立面细框',(x,BACK-.001,.546),(.006,.006,.181),frame)
    box(group,'北面设备出入口',(-.468,BACK+.006,.091),(.136,.006,.161),black)
    box(group,'西面出入口盖板',(-WIDTH/2-.007,.174,.155),(.071,.154,.008),ribs)


def crops(group, slabs, bin_mat, plants, frames, luminous, rng):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1,radius=1)
    prototype = bpy.context.object
    leaf = prototype.data
    leaf.materials.append(plants[0])
    bpy.data.objects.remove(prototype,do_unlink=True)
    for level,z in enumerate((.013,.195,.362,.502)):
        if level:
            box(group,'各层内退的结构楼板',(0,0,z-.009),
                (WIDTH-.037,BACK-FRONT-.044,.014),slabs)
        for i in range(9):
            x = -.585+i*.145
            center = .044 if level == 0 else -.022
            y_min,y_max = center-.372,center+.416
            box(group,'直线布置的种植槽',(x,(y_min+y_max)/2,z+.023),
                (.069,y_max-y_min,.033),bin_mat)
            for j in range(11):
                plant = bpy.data.objects.new('成组培育的矮叶植株',leaf)
                group.objects.link(plant)
                plant.location = (x+rng.uniform(-.008,.008),
                                  y_min+.033+(y_max-y_min-.053)*j/10,z+.043)
                plant.scale = (rng.uniform(.018,.030),rng.uniform(.027,.041),rng.uniform(.013,.027))
                plant.rotation_euler.z = rng.random()*3.14
                plant.material_slots[0].link = 'OBJECT'
                plant.material_slots[0].material = rng.choice(plants)
            box(group,'种植区灯架',(x,.013,z+.110),(.019,.833,.008),frames)
            box(group,'种植区线性补光灯',(x,.013,z+.105),(.012,.834,.0027),luminous[level])
    for side in (-1,1):
        for i in range(10):
            x = -.663+i*.145
            box(group,'内部的细钢柱',(x,side*.477,.32),(.006,.006,.612),frames)


def canopy(group,dark,light,steel):
    width = .432
    left = -.534
    y_front = FRONT-.149
    for i in range(4):
        a = left+width*i/4
        b = a+width/4
        c = (a+b)/2
        foot_z,peak_z = .128,.166
        for x in (a,b):
            quad = [(x,y_front,foot_z),(x,FRONT,foot_z),(c,FRONT,peak_z),
                    (c,y_front,peak_z)]
            panel_mesh(group,'入口玻璃折板雨棚',[(quad,0)],[dark])
            beam(group,'入口折板雨棚的结构边',quad[0],quad[3],.0035,.0035,steel)
            beam(group,'入口雨棚纵向边',quad[0],quad[1],.0035,.0035,steel)
        beam(group,'玻璃雨棚上脊',(c,y_front,peak_z),(c,FRONT,peak_z),.0037,.0037,steel)
        box(group,'细入口撑杆',(a,y_front+.016,.066),(.0045,.0045,.125),steel)
        box(group,'入口通高玻璃门',(c,FRONT-.010,.059),(.087,.006,.098),dark)
    box(group,'入口贴地门槛',(left+width/2,FRONT-.044,.006),(.461,.061,.012),light)


def building(scene):
    model = collection(scene,'农业研究中心')
    exterior = collection(scene,'01｜折线玻璃幕墙与侧墙',model)
    roof = collection(scene,'02｜连续连栋温室屋面',model)
    interior = collection(scene,'03｜分层栽培设施',model)
    porch = collection(scene,'04｜入口玻璃雨棚',model)
    steel = material('深炭灰温室钢构',(.088,.119,.134),.56,.25)
    mullion = material('镀锌细窗梃',(.236,.295,.317),.50,.22)
    belt = material('深蓝灰层间遮蔽带',(.059,.082,.100),.68)
    walls = material('研究实验区浅冷灰侧墙',(.442,.494,.516),.70)
    ribs = material('侧墙竖向灰蓝板',(.204,.263,.289),.66)
    floor = material('种植层浅灰结构楼板',(.223,.267,.259),.80)
    bin_mat = material('种植槽与检修架',(.209,.285,.278),.73)
    plants = [material('温室植物绿 %d'%i,c,.86) for i,c in enumerate(
        ((.044,.153,.063),(.076,.226,.084),(.110,.292,.100),(.066,.187,.088)))]
    glazing = [pane('玻璃幕墙 %d'%i,c,.69-i*.037) for i,c in enumerate(
        ((.186,.256,.266),(.228,.293,.290),(.162,.214,.221),(.254,.313,.310)))]
    glazing.append(belt)
    roof_glass = [pane('浅透明屋顶板 %d'%i,c,.56+i*.07,.22) for i,c in enumerate(
        ((.352,.437,.443),(.396,.463,.464),(.301,.392,.421)))]
    canopy_glass = pane('入口冠部烟灰色玻璃',(.144,.197,.232),.37,.26)
    luminous = []
    for name,c in (('淡紫栽培灯',(.86,.53,1)),('中性白补光灯',(.88,.96,1)),
                   ('暖白补光灯',(1,.82,.55)),('顶层暖金补光灯',(1,.59,.24))):
        lamp = material(name,c,.49)
        shader = lamp.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Emission Color'].default_value = (*c,1)
        luminous.append(lamp)
    rng = random.Random(132)
    box(exterior,'贴地的建筑首层地坪',(0,.0025,.0065),(WIDTH,BACK-FRONT,.013),floor)
    greenhouse_shell(exterior,roof,glazing,roof_glass,steel,mullion,belt,rng)
    services(exterior,walls,ribs,glazing[0],steel,belt)
    crops(interior,floor,bin_mat,plants,steel,luminous,rng)
    canopy(porch,canopy_glass,walls,steel)
    model['建筑名称'] = '农业研究中心'
    model['规划建筑槽'] = '共享建筑槽'
    model['地图布置'] = '每座对应一栋模型'
    return model,luminous


def show_lighting(camera,luminous,dusk):
    scene = bpy.context.scene
    energy_scale = camera.get('预览尺寸倍率', 1.0)**2
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .195 if dusk else .48
    scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (
        (.447,.583,.88,1) if dusk else (.66,.76,.90,1))
    for name,night,day in (('主光',95,435),('补光',58,175),('轮廓光',73,330)):
        bpy.data.objects[name].data.energy = (night if dusk else day) * energy_scale
    for i,lamp in enumerate(luminous):
        shader = lamp.node_tree.nodes['Principled BSDF']
        shader.inputs['Emission Strength'].default_value = (3.80,1.80,1.65,4.20)[i] if dusk else .13
    group = camera.users_collection[0]
    for i,(z,colour,energy) in enumerate((
            (.170,(.82,.49,1),4.6),(.320,(.78,.86,1),1.9),(.462,(1,.79,.52),2.1),
            (.619,(1,.54,.16),5.7),(.547,(1,.57,.19),3.6))):
        for side in (-1,1):
            name = f'预览种植照明 {i+1}.{side}'
            ob = bpy.data.objects.get(name)
            if ob is None:
                data = bpy.data.lights.new(name,'AREA')
                data.shape = 'RECTANGLE'
                data.size,data.size_y,data.color = .49,.57,colour
                ob = bpy.data.objects.new(name,data)
                group.objects.link(ob)
                ob.location = (side*.305,-.138,z)
                aim(ob,(side*.305,-.228,z+(.122 if i==4 else -.133)))
                ob.hide_set(True)
            ob.data.energy = energy * energy_scale if dusk else .0


def build():
    renders = SOURCE/'renders'
    renders.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '农业研究中心｜模型预览'
    model,luminous = building(scene)
    camera = studio(scene)
    scene.render.resolution_x,scene.render.resolution_y = 1160,940
    scene.cycles.samples = 36
    scene.cycles.transparent_max_bounces = 8
    metrics = dimensions(model,limits=(1.48,2.05,1.30))
    views = [
        ('01_暮色斜视',(-3.55,-5.70,2.98),1.99,(0,0,.288),True),
        ('02_温室屋面俯视',(3.06,-5.26,4.68),2.02,(0,0,.307),False),
    ]
    _,loc,scale,target,dusk = views[0]
    set_view(camera,loc,scale,target)
    show_lighting(camera,luminous,dusk)
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector((0,0,.32))
                space.region_3d.view_distance = 3.15
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model, camera, metrics, SOURCE/'农业研究中心.blend')
    for name,loc,scale,target,dusk in views:
        set_view(camera,loc,scale,target)
        show_lighting(camera,luminous,dusk)
        scene.render.filepath = str(renders/(name+'.png'))
        bpy.ops.render.render(write_still=True)
    (SOURCE/'model-validation.json').write_text(
        json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('AGRICULTURAL_RESEARCH_MODEL',json.dumps(metrics),flush=True)


if __name__ == '__main__':
    build()
