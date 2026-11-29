"""Build the brick classroom wings and glazed entrance hall."""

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
from agricultural_research_center_model import pane
from civilian_industrial_complex_model import dimensions
from medical_complex_model import beam
from supercomputer_complex_model import box, collection, material, save_studio_model, set_view, studio

SOURCE = TOOLS.parent/'art_source'/'social_sciences_school'


def brickwork(name,dark,light):
    surface = material(name,light,.80)
    nodes,links = surface.node_tree.nodes,surface.node_tree.links
    tiles = nodes.new('ShaderNodeTexBrick')
    tiles.inputs['Scale'].default_value = 43
    tiles.inputs['Brick Width'].default_value = .49
    tiles.inputs['Row Height'].default_value = .228
    tiles.inputs['Mortar Size'].default_value = .012
    tiles.inputs['Mortar Smooth'].default_value = .012
    tiles.inputs['Color1'].default_value = (*dark,1)
    tiles.inputs['Color2'].default_value = (*light,1)
    tiles.inputs['Mortar'].default_value = (.503,.420,.338,1)
    links.new(nodes.new('ShaderNodeTexCoord').outputs['UV'],tiles.inputs['Vector'])
    shader = nodes.get('Principled BSDF')
    links.new(tiles.outputs['Color'],shader.inputs['Base Color'])
    bump = nodes.new('ShaderNodeBump')
    bump.invert = True
    bump.inputs['Strength'].default_value = .18
    bump.inputs['Distance'].default_value = .00057
    links.new(tiles.outputs['Fac'],bump.inputs['Height'])
    links.new(bump.outputs['Normal'],shader.inputs['Normal'])
    return surface


def window(group,edge,s,w,bottom,top,cols,rows,frames,glass,rng):
    h = top-bottom
    face_box(group,'窗洞内的深色钢框',edge,s,.0016,(bottom+top)/2,
             (w,.0055,h),frames)
    for j in range(rows):
        for i in range(cols):
            face_box(group,'蓝绿教室窗格',edge,s+((i+.5)/cols-.5)*w,.0054,
                     bottom+(j+.5)*h/rows,
                     (w/cols-.0026,.0027,h/rows-.0028),rng.choice(glass))
    face_box(group,'外挑深青灰窗台',edge,s,.0046,bottom-.0018,(w+.006,.010,.0039),frames)


def parapet(group,name,x0,x1,y0,y1,z,wall,roof,cover):
    cx,cy = (x0+x1)/2,(y0+y1)/2
    width,depth = x1-x0,y1-y0
    box(group,name+' 屋面', (cx,cy,z+.001),(width-.014,depth-.014,.0045),roof)
    for y in (y0+.005,y1-.005):
        box(group,name+' 长檐女儿墙',(cx,y,z+.011),(width,.011,.025),wall)
        box(group,name+' 长檐压顶',(cx,y,z+.025),(width+.003,.014,.0045),cover)
    for x in (x0+.005,x1-.005):
        box(group,name+' 侧檐女儿墙',(x,cy,z+.011),(.011,depth-.021,.025),wall)
        box(group,name+' 侧檐压顶',(x,cy,z+.025),(.014,depth-.024,.0045),cover)


def classroom_wing(group,facade,outline,h,brick,stone,roof,metal,glass,rng,left):
    x0,x1,y0,y1 = outline
    w,d = x1-x0,y1-y0
    label = '西侧三层砖楼' if left else '东侧低层砖楼'
    box(group,label,((x0+x1)/2,(y0+y1)/2,h/2),(w,d,h),brick)
    parapet(group,label,x0,x1,y0,y1,h,brick,roof,stone)
    edges = [(x0,y0),(x1,y0),(x1,y1),(x0,y1)]
    for edge_id,(a,b) in enumerate(zip(edges,edges[1:]+edges[:1])):
        elevation = frame(a,b)
        span = math.dist(a,b)
        count = (5 if left else 7) if edge_id%2==0 else (7 if left else 6)
        for i in range(count+1):
            s = .008+(span-.016)*i/count
            face_box(facade,'明露的竖向砖壁柱',elevation,s,.003,(h-.011)/2,
                     (.014,.011,h-.011),brick)
        for i in range(count):
            s = span*(i+.5)/count
            # West-facing end walls are mostly brick above the entrance level.
            if edge_id==3:
                if i==count-2:
                    window(facade,elevation,s,.058,.027,.134,2,2,metal,glass,rng)
                continue
            if left:
                if edge_id==0 and i==0:
                    face_box(facade,'砖楼正面盲墙竖纹',elevation,s,.003,.289,
                             (.065,.004,.369),stone)
                else:
                    window(facade,elevation,s,span/count*.69,.203,h-.043,2,5,metal,glass,rng)
                window(facade,elevation,s,span/count*.71,.026,.161,2,2,metal,glass,rng)
            elif edge_id==1 or edge_id==0 or i%3!=0:
                window(facade,elevation,s,span/count*.60,.034,h-.035,2,5,metal,glass,rng)
        if left:
            face_box(facade,'西翼首层和上层之间的细压条',elevation,span/2,.004,.181,
                     (span,.009,.007),stone)
    for i in range(2):
        x = x0+w*(.37+i*.25)
        box(group,'屋面设备小方箱',(x,y1-.135,h+.022),
            (.072,.100,.040),metal,bevel=.0018)
        box(group,'屋面设备盖板',(x,y1-.135,h+.044),(.077,.105,.006),stone)


def atrium(group, roof_group, panels, frame_mat, slab, roof, tint, door_tint):
    x0,x1,y0,y1 = -.261,.308,-.202,.397
    top = .511
    width = x1-x0
    cx = (x0+x1)/2
    box(group,'中厅直接落地的内铺面',(cx,(y0+y1)/2,.007),
        (width,y1-y0,.014),slab)
    box(group,'中厅后墙',(cx,y1-.013,.257),(width,.026,.508),panels)
    box(group,'东翼屋面上方的中厅金属侧墙',(x1-.003,(y0+y1)/2,.447),
        (.012,y1-y0,.130),panels)
    box(group,'中厅后段的暗灰设备与楼梯墙',(.267,.266,.241),(.077,.233,.482),panels)
    box(group,'中庭上部的连续深灰金属带',(cx,y0+.001,.460),(width,.033,.112),panels)
    for i in range(12):
        x = x0+.013+(width-.025)*i/11
        box(group,'中厅顶带金属立缝',(x,y0-.017,.459),(.0022,.003,.106),frame_mat)
    glass_start = x0+.013
    glass_width = width-.026
    levels = (.018,.086,.149,.206,.272,.337,.407)
    for j,(low,high) in enumerate(zip(levels,levels[1:])):
        for i in range(10):
            step = glass_width/10
            x = glass_start+(i+.5)*step
            box(group,'正门青灰色玻璃幕墙面板',(x,y0-.007,(low+high)/2),
                (step-.002,.0023,high-low-.002),tint[(i+j*2)%len(tint)])
        box(group,'正门玻璃水平横梁',(cx,y0-.008,low),(glass_width,.004,.0031),frame_mat)
    for i in range(11):
        x = glass_start+glass_width*i/10
        box(group,'正门玻璃竖梃',(x,y0-.008,.212),(.0031,.004,.394),frame_mat)
    for z in (.167,.331):
        box(group,'中庭内侧的两层连廊边梁',(cx,y0+.158,z),(width-.032,.299,.012),frame_mat)
    for tier in range(2):
        start = .027+tier*.161
        first, last = ((-.135,.174) if tier==0 else (.165,-.137))
        for i in range(10):
            proportion = i/9
            x = first+(last-first)*proportion
            z = start+.125*proportion
            box(group,'透过玻璃可见的阶梯踏面',(x,y0+.109+tier*.045,z),
                (.036,.076,.008),slab)
        y = y0+.070+tier*.045
        beam(group,'中厅内的斜扶手',(first,y,start+.045),(last,y,start+.171),
             .0031,.0031,frame_mat)
    box(group,'凹入入口上方的深色门梁',(cx,y0-.015,.103),(.205,.019,.013),panels)
    for i in range(4):
        x = cx+(i-1.5)*.044
        box(group,'主要入口的玻璃门扇',(x,y0-.021,.061),(.041,.004,.070),door_tint)
    box(group,'直接接地的入口浅石门槛',(cx,y0-.034,.005),(.222,.062,.010),slab)
    parapet(roof_group,'中央门厅',x0-.010,x1+.009,y0-.019,y1+.005,top,panels,roof,frame_mat)
    box(roof_group,'中央连廊屋顶细灰方设备箱',(cx+.089,.250,.535),
        (.120,.149,.039),panels,bevel=.002)


def building(scene):
    model = collection(scene,'社科学校')
    walls = collection(scene,'01｜错落的浅砖教学楼',model)
    windows = collection(scene,'02｜成排高窗和砖壁柱',model)
    connector = collection(scene,'03｜凹入的玻璃入口',model)
    roofs = collection(scene,'04｜中厅平屋顶与压边',model)
    left = brickwork('西翼的浅米黄色砖',(.406,.301,.209),(.560,.440,.323))
    right = brickwork('东翼较暖的淡赭色砖',(.386,.256,.187),(.502,.359,.267))
    cap = material('浅灰米砂檐口压顶',(.603,.546,.451),.67)
    roof = material('暖深灰平屋面',(.183,.176,.161),.77)
    side = concrete('中央门厅暗灰竖缝金属饰板',(.079,.096,.103))
    metal = material('青黑色细窗框',(.069,.107,.115),.51,.28)
    floor = material('浅灰室内水泥踏面',(.410,.423,.404),.78)
    glass = [material('高窗蓝绿色玻璃 %d'%i,c,.27,.23) for i,c in enumerate(
        ((.088,.173,.183),(.113,.227,.241),(.165,.269,.275),(.124,.188,.192)))]
    tint = [pane('中央连廊透明玻璃 %d'%i,c,.57+i*.075) for i,c in enumerate(
        ((.104,.171,.184),(.152,.234,.243),(.122,.223,.248)))]
    rng = random.Random(447)
    classroom_wing(walls,windows,(-.765,-.238,-.434,.397),.516,left,cap,roof,metal,glass,rng,True)
    classroom_wing(walls,windows,(.247,.760,-.409,.369),.384,right,cap,roof,metal,glass,rng,False)
    atrium(connector,roofs,side,metal,floor,roof,tint,glass[1])
    model['建筑名称'] = '社科学校'
    model['规划建筑槽'] = '共享建筑槽'
    model['地图布置'] = '每座对应一栋模型'
    return model


def build():
    renders = SOURCE/'renders'
    renders.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '社科学校｜模型预览'
    model = building(scene)
    camera = studio(scene)
    scene.render.resolution_x,scene.render.resolution_y = 1200,930
    metrics = dimensions(model,limits=(1.59,2.05,.91))
    views = [
        ('01_玻璃门厅斜视',(-2.87,-6.43,2.65),1.93,(0,0,.267)),
        ('02_两翼屋面俯视',(3.56,-5.83,4.11),1.99,(0,0,.264)),
    ]
    set_view(camera,*views[0][1:])
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector((0,0,.27))
                space.region_3d.view_distance = 3.02
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model,camera,metrics,SOURCE/'社科学校.blend')
    for name,location,scale,target in views:
        set_view(camera,location,scale,target)
        scene.render.filepath = str(renders/(name+'.png'))
        bpy.ops.render.render(write_still=True)
    (SOURCE/'model-validation.json').write_text(
        json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('SOCIAL_SCIENCES_SCHOOL_MODEL',json.dumps(metrics),flush=True)


if __name__ == '__main__':
    build()
