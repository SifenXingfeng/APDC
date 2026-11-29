"""Build the gray-stone officer school as a standalone Blender asset."""

import json
import math
from pathlib import Path
import random
import sys

import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0,str(TOOLS))
from academy_of_social_sciences_model import concrete, face_box, frame
from civilian_industrial_complex_model import dimensions
from medical_complex_model import mesh_object
from supercomputer_complex_model import box, collection, material, save_studio_model, set_view, studio

SOURCE = TOOLS.parent/'art_source'/'officer_school'
HALF = .934
FRONT, BACK = -.312,.333
WING_ROOF, TOWER_HEIGHT = .596,.803


def fieldstone():
    surface = material('深灰色粗砌石外墙',(.225,.244,.252),.84)
    nodes,links = surface.node_tree.nodes,surface.node_tree.links
    world = nodes.new('ShaderNodeNewGeometry').outputs['Position']
    stretch = nodes.new('ShaderNodeVectorMath')
    stretch.operation = 'MULTIPLY'
    stretch.inputs[1].default_value = (1,1,1.36)
    links.new(world,stretch.inputs[0])
    stone = nodes.new('ShaderNodeTexVoronoi')
    stone.feature = 'DISTANCE_TO_EDGE'
    stone.inputs['Scale'].default_value = 94
    links.new(stretch.outputs[0],stone.inputs['Vector'])
    grain = nodes.new('ShaderNodeTexNoise')
    grain.inputs['Scale'].default_value = 29
    grain.inputs['Detail'].default_value = 3
    links.new(world,grain.inputs['Vector'])
    tones = nodes.new('ShaderNodeMixRGB')
    tones.inputs[1].default_value = (.131,.152,.163,1)
    tones.inputs[2].default_value = (.270,.285,.286,1)
    links.new(grain.outputs['Fac'],tones.inputs[0])
    seam = nodes.new('ShaderNodeMath')
    seam.operation = 'LESS_THAN'
    seam.inputs[1].default_value = .054
    links.new(stone.outputs['Distance'],seam.inputs[0])
    colour = nodes.new('ShaderNodeMixRGB')
    colour.inputs[2].default_value = (.091,.103,.108,1)
    links.new(seam.outputs[0],colour.inputs[0])
    links.new(tones.outputs[0],colour.inputs[1])
    shader = nodes.get('Principled BSDF')
    links.new(colour.outputs[0],shader.inputs['Base Color'])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Distance'].default_value = .0019
    bump.inputs['Strength'].default_value = .32
    links.new(stone.outputs['Distance'],bump.inputs['Height'])
    links.new(bump.outputs['Normal'],shader.inputs['Normal'])
    return surface


def stacked_window(group, edge, s, z, paint, frame_stone, dark, width=.034,height=.043):
    face_box(group,'石窄窗洞与阴影',edge,s,.002,z,(width+.009,.009,height+.007),dark)
    face_box(group,'窄窗灰色浅框',edge,s,.007,z,(width+.004,.005,height+.004),frame_stone)
    for offset in (-.24,.24):
        face_box(group,'窄窗有色玻璃',edge,s+width*offset,.010,z,
                 (width*.416,.003,height-.004),paint)
    face_box(group,'窄窗口横向窗梃',edge,s,.012,z+.003,(width,.002,.0024),frame_stone)
    face_box(group,'外挑成排小窗台',edge,s,.007,z-height/2-.004,
             (width+.012,.013,.0036),frame_stone)


def arch_z(x,half,spring,rise):
    c = half*.55
    radius = half+c
    u = (abs(x)+c)/radius
    return spring+rise*math.sqrt(max(0,1-u*u))/math.sqrt(1-(c/radius)**2)


def arch_panel(group,name,cx,y,base,spring,rise,half,surface,stop=None):
    stations = [-half+2*half*i/24 for i in range(25)]
    heights = [arch_z(x,half,spring,rise) for x in stations]
    if stop is None:
        vertices = [(cx+x,y,z) for x,z0 in zip(stations,heights) for z in (base,z0)]
    else:
        vertices = [(cx+x,y,z) for x,z0 in zip(stations,heights) for z in (z0,stop)]
    return mesh_object(group,name,vertices,[(2*i,2*i+2,2*i+3,2*i+1) for i in range(24)],[surface])


def arch_ring(group,name,cx,y,spring,rise,half,width,stone):
    vertices = []
    for i in range(25):
        t = (i-12)/12
        for w,h in ((half,rise),(half+width,rise+width*.92)):
            x = t*w
            vertices.append((cx+x,y,arch_z(x,w,spring,h)))
    ob = mesh_object(group,name,vertices,[(2*i,2*i+1,2*i+3,2*i+2) for i in range(24)],[stone])
    thickness = ob.modifiers.new('拱券浅浅凸出','SOLIDIFY')
    thickness.thickness = .004


def gateway(group,stone,cut,shadow,glass,lit):
    y = -.369
    box(group,'中央门楼高挑灰石主体',(0,-.020,.401),(.342,.632,.802),stone)
    box(group,'高窗上方无饰牌的石材女儿墙',(0,y,.755),(.161,.031,.083),cut)
    arch_panel(group,'主塔高窗上侧的石墙填块',0,y-.019,.25,.636,.058,.082,stone,stop=.723)
    arch_panel(group,'跨层主玻璃尖拱窗',0,y-.017,.236,.636,.058,.082,lit)
    arch_ring(group,'主玻璃窗石质尖拱券',0,y-.020,.636,.058,.082,.010,cut)
    for s in (-1,1):
        for px,w,h in ((s*.096,.020,.827),(s*.153,.017,.805)):
            box(group,'门楼的细长浅石翼柱',(px,y-.023,h/2),(w,.048,h),cut)
            box(group,'门楼翼柱下脚石',(px,y-.030,.043),(w+.011,.054,.075),stone)
        arch_panel(group,'高窗旁的狭长暗玻璃槽',s*.125,y-.019,.137,.663,.026,.019,shadow)
        arch_panel(group,'暗槽内窄段蓝玻璃',s*.125,y-.020,.202,.656,.021,.011,glass)
        box(group,'中央玻璃窗下面的厚石材墙',(s*.068,y-.010,.192),(.055,.029,.102),stone)
        arch_panel(group,'中央门楼侧门拱口',s*.117,y-.031,.016,.070,.023,.019,shadow)
        arch_ring(group,'侧门入口石拱券',s*.117,y-.033,.070,.023,.019,.005,cut)
    for x in (-.058,-.040,-.020,0,.020,.040,.058):
        height = arch_z(x,.082,.636,.058)-.236
        box(group,'主玻璃跨层竖向窗梃',(x,y-.020,.236+height/2),
            (.0032,.004,height),cut)
    for z in (.273,.319,.366,.413,.460,.507,.554,.601,.645):
        available = [.082*i/60 for i in range(61) if arch_z(.082*i/60,.082,.636,.058)>=z]
        box(group,'主玻璃跨层横窗梃',(0,y-.021,z),(max(available)*2,.004,.0028),cut)
    arch_panel(group,'中央首层深黑门洞',0,y-.034,.008,.087,.037,.074,shadow)
    arch_panel(group,'主门与高窗之间的石墙填块',0,y-.028,.008,.087,.037,.074,stone,stop=.237)
    arch_ring(group,'中央入口的厚石尖拱券',0,y-.038,.087,.037,.074,.013,cut)
    for x in (-.079,.079):
        box(group,'中央门洞石柱脚',(x,y-.037,.044),(.016,.012,.084),cut)
    box(group,'中央入口内凹的双扇门',(0,y-.036,.044),(.103,.007,.069),glass)
    for x in (-.052,0,.052):
        box(group,'双扇门暗金属竖框',(x,y-.040,.045),(.0030,.004,.067),shadow)
    box(group,'嵌入式主门低石门槛',(0,y-.045,.005),(.177,.061,.010),cut)


def wing(group,windows,stone,cut,roof,shadow,glazing,lit,rng):
    for s in (-1,1):
        centers = [s*(.196+(i+.5)*(HALF-.196)/4) for i in range(4)]
        width = (HALF-.196)/4
        for i,x in enumerate(centers):
            facade = FRONT-.017 if i in (0,2,3) else FRONT
            box(group,'四段衔接的灰石校舍翼楼',(x,(facade+BACK)/2,WING_ROOF/2),
                (width,BACK-facade,WING_ROOF),stone)
            box(group,'低厚混凝土腰带',(x,facade-.005,.498),(width,.014,.010),cut)
            box(group,'翼楼首层石横线',(x,facade-.003,.091),(width,.013,.008),cut)
            box(group,'平屋面的暗灰色铺面',(x,(facade+BACK)/2,.597),
                (width-.006,BACK-facade-.010,.004),roof)
            high = .635+(i==0)*.026+(i==3)*.007
            box(group,'屋顶错落的连续实心女儿墙',(x,facade+.006,.607),
                (width-.006,.022,.027),stone)
            for dx in (-width*.259,width*.259):
                box(group,'女儿墙上缘带小凹口的两段石墙',(x+dx,facade+.006,(.618+high)/2),
                    (width*.45,.022,high-.618),stone)
            for dx in (-width/2+.0055,width/2-.0055):
                box(group,'贯通立面的浅石竖向扶壁',(x+dx,facade-.004,high*.496),
                    (.010,.021,high*.992),cut)
                box(group,'扶壁脚加厚石墩',(x+dx,facade-.002,.044),
                    (.017,.032,.087),cut)
            for y,direction in ((facade,-1),(BACK,1)):
                edge = frame((x-width/2,y),(x+width/2,y)) if direction<0 else frame(
                    (x+width/2,y),(x-width/2,y))
                for k,part in enumerate((.284,.710)):
                    section = width*part
                    face_box(group,'翼楼首层深色门洞',edge,section,.003,.045,
                             (.045,.009,.064),shadow)
                    face_box(group,'翼楼首层门口石楣',edge,section,.007,.080,
                             (.052,.012,.006),cut)
                    for j,z in enumerate((.143,.221,.299,.377,.455,.545)):
                        paint = rng.choice(lit if rng.random()<.58 else glazing)
                        stacked_window(windows,edge,section,z,paint,cut,shadow)
        xx = s*HALF
        exterior = frame((xx,FRONT-.017),(xx,BACK)) if s>0 else frame((xx,BACK),(xx,FRONT-.017))
        for i in range(5):
            along = (i+.5)*(BACK-FRONT+.017)/5
            for z in (.143,.221,.299,.377,.455,.545):
                stacked_window(windows,exterior,along,z,rng.choice(glazing+lit),cut,shadow)
        for y in (-.319,.315):
            box(group,'两端的方截面石质转角墩',(s*(HALF-.003),y,.310),(.020,.029,.620),cut)
        box(group,'翼楼后部低矮屋顶设备罩',(s*.524,.076,.620),(.212,.210,.049),stone)
        box(group,'翼楼后部设备罩薄金属顶',(s*.524,.076,.648),(.218,.215,.008),roof)
    box(group,'主塔后连接楼',(0,.198,.280),(.392,.302,.560),stone)
    box(group,'后连接楼低平屋面',(0,.198,.562),(.396,.309,.009),roof)


def building(scene):
    model = collection(scene,'军官学校')
    body = collection(scene,'01｜两翼石墙和扶壁',model)
    windows = collection(scene,'02｜两翼分格窄窗',model)
    entry = collection(scene,'03｜中央拱门和高玻璃窗',model)
    stone = fieldstone()
    cut = concrete('浅灰色切割石浮边',(.436,.465,.469))
    shadow = material('窗洞内的深炭灰',(.029,.043,.051),.65)
    roof = material('低平屋面深灰覆面',(.108,.123,.130),.76)
    glazing = [material('白天蓝灰窗格 %d'%i,base,.27,.25) for i,base in enumerate(
        ((.073,.130,.183),(.114,.189,.238),(.085,.150,.200)))]
    lit = []
    for i,colour in enumerate(((1,.728,.36),(1,.840,.60),(1,.759,.44))):
        pane = material('可亮灯玻璃 %d'%i,(.107,.167,.213),.26,.21)
        pane.node_tree.nodes['Principled BSDF'].inputs['Emission Color'].default_value = (*colour,1)
        lit.append(pane)
    tower_glass = material('高窗带微蓝反光',(.073,.159,.228),.26,.28)
    tower_glass.node_tree.nodes['Principled BSDF'].inputs['Emission Color'].default_value = (.96,.76,.46,1)
    wing(body,windows,stone,cut,roof,shadow,glazing,lit,random.Random(2028))
    gateway(entry,stone,cut,shadow,glazing[0],tower_glass)
    model['建筑名称'] = '军官学校'
    model['规划建筑槽'] = '共享建筑槽'
    model['地图布置'] = '每座对应一栋模型'
    return model,lit,tower_glass


def lighting(scene,lit,tower_glass,dusk):
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .21 if dusk else .48
    scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (
        (.39,.58,.91,1) if dusk else (.66,.76,.90,1))
    for name,night,day in (('主光',120,435),('补光',57,175),('轮廓光',105,330)):
        bpy.data.objects[name].data.energy = night if dusk else day
    for m in lit:
        m.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = .92 if dusk else 0
    tower_glass.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = .26 if dusk else 0


def build():
    renders = SOURCE/'renders'
    renders.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '军官学校｜模型预览'
    model,lit,tower_glass = building(scene)
    camera = studio(scene)
    scene.render.resolution_x,scene.render.resolution_y = 1200,930
    metrics = dimensions(model,limits=(1.93,2.05,.88))
    views = [
        ('01_灰石门楼斜视',(-2.30,-7.48,1.81),2.17,(0,0,.399),False),
        ('02_两翼夜间预览',(3.88,-6.56,3.56),2.24,(0,0,.370),True),
    ]
    _,location,scale,target,_ = views[0]
    set_view(camera,location,scale,target)
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector((0,0,.402))
                space.region_3d.view_distance = 3.3
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model,camera,metrics,SOURCE/'军官学校.blend')
    for name,location,scale,target,dusk in views:
        set_view(camera,location,scale,target)
        lighting(scene,lit,tower_glass,dusk)
        scene.render.filepath = str(renders/(name+'.png'))
        bpy.ops.render.render(write_still=True)
    (SOURCE/'model-validation.json').write_text(
        json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('OFFICER_SCHOOL_MODEL',json.dumps(metrics),flush=True)


if __name__=='__main__':
    build()
