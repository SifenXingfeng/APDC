"""Build the red-brick school reference as one editable Blender asset."""

import json
import math
from pathlib import Path
import random
import sys

import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0,str(TOOLS))
from academy_of_social_sciences_model import concrete, face_box, frame, loft
from civilian_industrial_complex_model import dimensions
from supercomputer_complex_model import box, collection, material, save_studio_model, set_view, studio

SOURCE = TOOLS.parent/'art_source'/'basic_education_school'
W, D = 1.497, .889


def brickwork():
    surface = material('红褐色砖墙与砂浆',(.337,.108,.069),.83)
    nodes,links = surface.node_tree.nodes,surface.node_tree.links
    brick = nodes.new('ShaderNodeTexBrick')
    brick.inputs['Scale'].default_value = 34.0
    brick.inputs['Brick Width'].default_value = .54
    brick.inputs['Row Height'].default_value = .219
    brick.inputs['Mortar Size'].default_value = .013
    brick.inputs['Mortar Smooth'].default_value = .013
    brick.inputs['Color1'].default_value = (.29,.069,.043,1)
    brick.inputs['Color2'].default_value = (.435,.122,.075,1)
    brick.inputs['Mortar'].default_value = (.224,.124,.088,1)
    links.new(nodes.new('ShaderNodeTexCoord').outputs['UV'],brick.inputs['Vector'])
    shader = nodes.get('Principled BSDF')
    links.new(brick.outputs['Color'],shader.inputs['Base Color'])
    bump = nodes.new('ShaderNodeBump')
    bump.invert = True
    bump.inputs['Distance'].default_value = .00083
    bump.inputs['Strength'].default_value = .28
    links.new(brick.outputs['Fac'],bump.inputs['Height'])
    links.new(bump.outputs['Normal'],shader.inputs['Normal'])
    return surface


def window(group, edge, s, z, w, h, cols, surround, glass, sill, rng):
    face_box(group,'通高窗口暗色框与窗洞',edge,s,.002,z,(w+.006,.006,h+.006),surround)
    for i in range(cols):
        x = s+((i+.5)/cols-.5)*w
        face_box(group,'蓝灰窗玻璃',edge,x,.006,z,(w/cols-.0028,.003,h-.006),rng.choice(glass))
    for frac in (-.37,.18):
        face_box(group,'细黑窗梃',edge,s,.008,z+h*frac,(w,.0022,.0028),surround)
    face_box(group,'微微外挑的窗台',edge,s,.004,z-h/2-.004,(w+.011,.011,.004),sill)


def lattice(group, edge, s, z, stone, shadow, brick):
    face_box(group,'方形砖雕格栅浅色外框',edge,s,.004,z,(.066,.012,.090),stone)
    face_box(group,'方形格栅的内凹底',edge,s,.011,z,(.057,.004,.080),shadow)
    for radius in (.007,.016,.025):
        for u in (-1,1):
            face_box(group,'装饰格栅方折线',edge,s+u*radius,.014,z,(.0024,.0028,2*radius),brick)
            face_box(group,'装饰格栅方折线',edge,s,.014,z+u*radius,(2*radius,.0028,.0024),brick)
    for u in (-1,1):
        face_box(group,'格栅外侧竖线',edge,s+u*.023,.014,z,(.003,.0028,.073),stone)
    face_box(group,'花格横向搭接',edge,s,.014,z,(.056,.003,.003),stone)


def front_entry(group, glass, trim, rock, dark):
    x = -.626
    y = -D/2
    box(group,'门厅入口的深色玻璃门框',(x,y-.003,.071),(.125,.013,.136),dark)
    for i in range(4):
        px = x+(i-1.5)*.028
        box(group,'首层入口的玻璃门扇',(px,y-.011,.068),(.025,.005,.119),glass[i%len(glass)])
    box(group,'首层入口扇上横梃',(x,y-.014,.093),(.115,.003,.004),dark)
    box(group,'门厅入口矮台阶',(x,y-.021,.006),(.156,.053,.012),rock)
    box(group,'门厅入口侧向墙柱',(x-.069,y-.005,.073),(.012,.015,.127),trim)
    edge = [(x-.099,y-.092),(x+.099,y-.092),(x+.099,y+.015),(x-.099,y+.015)]
    high = [(x-.088,y-.075),(x+.088,y-.075),(x+.088,y+.011),(x-.088,y+.011)]
    loft(group,'深灰色低坡入口雨棚',[(.158,edge),(.174,high)],dark)
    loft(group,'入口雨棚银灰压边',[(.154,edge),(.158,edge)],trim)


def building(scene):
    model = collection(scene,'基础教育学校')
    main = collection(scene,'01｜红砖校舍和深灰顶层',model)
    windows = collection(scene,'02｜立面高窗与砖格栅',model)
    top = collection(scene,'03｜深灰四坡屋面',model)
    arrival = collection(scene,'04｜首层玻璃入口',model)
    brick = brickwork()
    charcoal = concrete('深灰色顶层外墙与水平拼缝',(.089,.113,.124))
    limestone = material('浅白色水平腰线与檐口',(.772,.775,.736),.66)
    concrete_step = material('浅灰色混凝土台阶',(.404,.425,.418),.83)
    slate = concrete('深蓝灰色坡屋面',(.068,.107,.129),False)
    roof_edge = material('斜屋面深灰金属边',(.124,.157,.165),.61,.16)
    shadow = material('黑灰色金属窗格',(.046,.064,.078),.51,.18)
    vents = material('米灰色设备板',(.583,.551,.473),.70)
    slats = material('设备百叶暗片',(.222,.230,.216),.69)
    glazing = [material('学校冷蓝高窗 %d'%i,c,.26,.28) for i,c in enumerate(
        ((.121,.239,.311),(.178,.317,.393),(.209,.355,.423),(.142,.269,.358),(.099,.192,.246)))]
    rng = random.Random(62384)

    box(main,'低层整体红砖墙体',(0,0,.171),(W,D,.342),brick)
    box(main,'首层与二层之间的浅线脚',(0,0,.164),(W+.010,D+.010,.009),limestone)
    box(main,'红砖与顶楼之间的浅石色腰线',(0,0,.343),(W+.019,D+.019,.020),limestone)
    box(main,'第三层深灰外墙',(0,0,.420),(W,D,.151),charcoal)
    box(main,'深灰楼层下部的窗台浅线',(0,0,.367),(W+.006,D+.006,.008),limestone)
    box(main,'最上沿连续白色檐板',(0,0,.496),(W+.069,D+.072,.015),limestone)
    outer = [(-W/2-.053,-D/2-.054),(W/2+.053,-D/2-.054),
             (W/2+.053,D/2+.054),(-W/2-.053,D/2+.054)]
    peak = [(-.487,-.011),(.487,-.011),(.487,.011),(-.487,.011)]
    loft(top,'挑出的浅白色屋檐底边',[(.497,outer),(.506,outer)],limestone)
    loft(top,'四坡屋顶的薄深灰外边',[(.506,outer),(.514,outer)],roof_edge)
    loft(top,'长屋脊的深灰四坡屋顶',[(.514,outer),(.644,peak)],slate)
    box(top,'与坡面齐平的窄屋脊盖板',(0,0,.645),(.981,.027,.007),roof_edge,bevel=.0012)

    outline = [(-W/2,-D/2),(W/2,-D/2),(W/2,D/2),(-W/2,D/2)]
    for j,(a,b) in enumerate(zip(outline,outline[1:]+outline[:1])):
        elevation = frame(a,b)
        span = math.dist(a,b)
        count = 12 if j%2 == 0 else 6
        for i in range(count):
            s = (i+.5)*span/count
            num_columns = 3 if (i+j)%3 else 2
            if j != 0 or i != 0:
                window(windows,elevation,s,.090,.083 if j%2==0 else .087,.115,
                       num_columns,shadow,glazing,limestone,rng)
            has_lattice = j==0 and i in (0,count-1)
            if has_lattice:
                lattice(windows,elevation,s,.250,limestone,shadow,brick)
            else:
                window(windows,elevation,s,.251,.072,.120,num_columns,
                       shadow,glazing,limestone,rng)
            window(windows,elevation,s,.426,.085,.107,3,shadow,glazing,limestone,rng)
            if j in (0,2) and i%3!=2:
                face_box(windows,'窗边小型浅灰设备罩',elevation,s+.050,.007,.368,
                         (.022,.017,.022),vents)
                for k in range(3):
                    face_box(windows,'设备罩横向通风缝',elevation,s+.050,.016,.362+k*.0045,
                             (.014,.0017,.0016),slats)

    front_entry(arrival,glazing,limestone,concrete_step,shadow)
    model['建筑名称'] = '基础教育学校'
    model['规划建筑槽'] = '共享建筑槽'
    model['地图布置'] = '每座对应一栋模型'
    return model


def build():
    renders = SOURCE/'renders'
    renders.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '基础教育学校｜模型预览'
    model = building(scene)
    camera = studio(scene)
    scene.render.resolution_x,scene.render.resolution_y = 1200,910
    metrics = dimensions(model,limits=(1.65,2.05,1.06))
    views = [
        ('01_校舍入口斜视',(-3.1,-6.35,1.87),1.96,(0,0,.309)),
        ('02_四坡屋面俯视',(3.7,-5.34,4.35),2.05,(0,0,.309)),
    ]
    set_view(camera,*views[0][1:])
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector((0,0,.33))
                space.region_3d.view_distance = 3.05
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model,camera,metrics,SOURCE/'基础教育学校.blend')
    for name,location,scale,target in views:
        set_view(camera,location,scale,target)
        scene.render.filepath = str(renders/(name+'.png'))
        bpy.ops.render.render(write_still=True)
    (SOURCE/'model-validation.json').write_text(
        json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('BASIC_EDUCATION_SCHOOL_MODEL',json.dumps(metrics),flush=True)


if __name__ == '__main__':
    build()
