"""Build the concrete research tower, glass wing and forecourt pavilion."""

import json
import math
from pathlib import Path
import random
import sys

import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0,str(TOOLS))
from civilian_industrial_complex_model import dimensions
from medical_complex_model import mesh_object, prism, resized
from supercomputer_complex_model import (
    align_to_ground, box, collection, material, save_studio_model, set_view, studio,
)

SOURCE = TOOLS.parent/'art_source'/'academy_of_social_sciences'


def concrete(name, color, joints=True):
    m = material(name,color,.79)
    nodes,links = m.node_tree.nodes,m.node_tree.links
    position = nodes.new('ShaderNodeNewGeometry').outputs['Position']
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 17
    noise.inputs['Detail'].default_value = 3
    links.new(position,noise.inputs['Vector'])
    base = nodes.new('ShaderNodeMixRGB')
    base.inputs[1].default_value = tuple(v*.88 for v in color)+(1,)
    base.inputs[2].default_value = tuple(v*1.04 for v in color)+(1,)
    links.new(noise.outputs['Fac'],base.inputs[0])
    finish = base.outputs[0]
    if joints:
        split = nodes.new('ShaderNodeSeparateXYZ')
        links.new(position,split.inputs[0])
        coordinate = split.outputs['Z']
        for op, operand in (('MULTIPLY',42),('FRACT',0),('LESS_THAN',.036)):
            node = nodes.new('ShaderNodeMath')
            node.operation = op
            node.inputs[1].default_value = operand
            links.new(coordinate,node.inputs[0])
            coordinate = node.outputs[0]
        score = nodes.new('ShaderNodeMixRGB')
        links.new(coordinate,score.inputs[0])
        links.new(finish,score.inputs[1])
        score.inputs[2].default_value = tuple(v*.57 for v in color)+(1,)
        finish = score.outputs[0]
    links.new(finish,nodes.get('Principled BSDF').inputs['Base Color'])
    return m


def loft(group,name,sections,side,crown=None):
    n = len(sections[0][1])
    vertices = [(x,y,z) for z,outline in sections for x,y in outline]
    faces = [(j*n+i,j*n+(i+1)%n,(j+1)*n+(i+1)%n,(j+1)*n+i)
             for j in range(len(sections)-1) for i in range(n)]
    faces += [tuple(reversed(range(n))),tuple(range(len(vertices)-n,len(vertices)))]
    ob = mesh_object(group,name,vertices,faces,[side,crown] if crown else [side])
    if crown:
        ob.data.polygons[-1].material_index = 1
    return ob


def frame(a,b):
    start = Vector(a)
    x_axis = (Vector(b)-start).normalized()
    outward = Vector((x_axis.y,-x_axis.x))
    return start,x_axis,outward,math.atan2(x_axis.y,x_axis.x)


def at(edge, along, offset):
    start,x_axis,outward,_ = edge
    return start+x_axis*along+outward*offset


def face_box(group,name,edge,along,offset,z,size,surface):
    p = at(edge,along,offset)
    ob = box(group,name,(p.x,p.y,z),size,surface)
    ob.rotation_euler.z = edge[-1]
    return ob


def face_loft(group,name,edge,along,profile,surface):
    sections = []
    for z,width,inner,outer in profile:
        corners = [at(edge,along+dx*width/2,depth)
                   for dx,depth in ((-1,outer),(1,outer),(1,inner),(-1,inner))]
        sections.append((z,corners))
    loft(group,name,sections,surface)


def main_facade(group, edge, length, bays, lower_offset, stone, ribs, shade, windows, rng):
    step = length/bays
    low = .668
    high = 1.465
    for i in range(bays):
        x = (i+.5)*step
        width = step*.61
        bottom = low+(.053 if i in (0,bays-1) else (i%3)*.017)
        face_box(group,'通高深凹玻璃槽',edge,x,.001,(bottom+high)/2,
                 (step*.86,.012,high-bottom+.053),shade)
        for j in (-1,1):
            sx = x+j*(width/2+.008)
            for k in range(8):
                h = (high-bottom)/8
                face_box(group,'竖缝中的深色玻璃',edge,sx,.010,bottom+(k+.5)*h,
                         (.014,.003,h-.004),rng.choice(windows))
        face_loft(group,'底部斜切的悬挑预制窗间板',edge,x,
                  [(bottom-.087,width*.70,-.025,.014),
                   (bottom,width,-.012,.058),(high,width,-.012,.058)],ribs)
        count = max(5,round(width/.008))
        for j in range(count):
            sx = x+((j+.5)/count-.5)*width
            face_box(group,'竖向细肋',edge,sx,.059,(bottom+high)/2,
                     (.0023,.0028,high-bottom),ribs)
        for k in range(1,9):
            z = bottom+k*(high-bottom)/9
            face_box(group,'预制板之间的水平浅线',edge,x,.060,z,
                     (width,.003,.0031),stone)
        face_box(group,'外侧窗框压边',edge,x,.061,bottom+.042,
                 (width*.58,.009,.097),stone)
        face_box(group,'低处伸出的深色小窗',edge,x,.067,bottom+.049,
                 (width*.43,.004,.069),windows[0])

        for z in (.151,.313,.467):
            face_box(group,'回缩底层的深窗',edge,x,lower_offset+.003,z,
                     (step*.66,.009,.122),windows[i%len(windows)])
            face_box(group,'回缩底层的横格栅',edge,x,lower_offset+.011,z-.054,
                     (step*.80,.010,.007),stone)
        face_box(group,'回缩底层承重墩',edge,i*step,lower_offset+.022,.297,(.026,.064,.521),stone)
    for i in (0,bays//2,bays):
        x = min(length-.041,max(.041,i*step))
        face_box(group,'贯穿全高的厚混凝土翼墙',edge,x,.032,.796,
                 (.074,.143,1.558),stone)
        face_box(group,'翼墙端顶部压边',edge,x,.036,1.580,(.079,.152,.010),stone)


def glass_skin(group, floor, upper, z0, z1, glasses, trim, rows, rng):
    vertices,faces,paints = [],[],[]
    for i in range(len(floor)):
        a,b = Vector(floor[i]),Vector(floor[(i+1)%len(floor)])
        c,d = Vector(upper[i]),Vector(upper[(i+1)%len(upper)])
        count = max(2,round((d-c).length/.056))
        for j in range(rows):
            h0,h1 = j/rows,(j+1)/rows
            for k in range(count):
                u0,u1 = k/count,(k+1)/count
                for u,h in ((u0,h0),(u1,h0),(u1,h1),(u0,h1)):
                    p = a.lerp(b,u).lerp(c.lerp(d,u),h)
                    vertices.append((p.x,p.y,z0+(z1-z0)*h))
                n = len(vertices)
                faces.append((n-4,n-3,n-2,n-1))
                paints.append(rng.randrange(len(glasses)))
        # Slim horizontal bands follow the taper of each individual elevation.
        for j in range(rows+1):
            h = j/rows
            a1,b1 = a.lerp(c,h),b.lerp(d,h)
            edge = frame(a1,b1)
            half = (b1-a1).length/2
            face_box(group,'玻璃侧翼浅色横梁',edge,half,.0014,z0+(z1-z0)*h,
                     (2*half,.0037,.0034),trim)
        for k in range(count+1):
            t = k/count
            p1,p2 = a.lerp(b,t),c.lerp(d,t)
            axis = Vector((p2.x-p1.x,p2.y-p1.y,z1-z0))
            ob = box(group,'玻璃侧翼倾斜竖梃',((p1.x+p2.x)/2,(p1.y+p2.y)/2,(z0+z1)/2),
                     (.0032,.0032,axis.length),trim)
            ob.rotation_euler = axis.to_track_quat('Z','Y').to_euler()
    panels = mesh_object(group,'逐块分色的青灰玻璃幕墙',vertices,faces,glasses)
    for face,index in zip(panels.data.polygons,paints):
        face.material_index = index


def pavilion(group, stone, ribs, shade, roof, glass):
    base = [(.196,-.575),(.519,-.575),(.576,-.530),(.576,-.301),
            (.525,-.254),(.208,-.254),(.169,-.297),(.169,-.523)]
    center = (.369,-.410)
    outer = resized(base,center,1.178)
    prism(group,'前厅厚重混凝土墙身',base,.015,.350,stone)
    loft(group,'前厅向外倾斜的悬挑托座',[(.349,base),(.420,outer)],stone)
    prism(group,'悬挑前厅深色窗带基底',outer,.420,.546,shade)
    prism(group,'悬挑前厅下框带',resized(outer,center,1.014),.418,.440,stone)
    prism(group,'悬挑前厅屋面与浅色压边',resized(outer,center,1.025),.544,.563,stone,roof)
    for a,b in zip(outer,outer[1:]+outer[:1]):
        length = math.dist(a,b)
        edge = frame(a,b)
        count = max(1,round(length/.029))
        for i in range(count):
            x = (i+.5)*length/count
            face_box(group,'前厅深灰竖向护墙板',edge,x,.003,.491,
                     (length/count*.71,.007,.101),ribs)
            face_box(group,'前厅狭长玻璃缝',edge,x-length/count*.40,.004,.491,
                     (length/count*.16,.005,.097),glass)
    for x in (.204,.459):
        box(group,'前厅挑檐下凹入的入口',(x,-.576,.069),(.077,.009,.101),shade)
        box(group,'浅石门口踏步',(x,-.593,.025),(.091,.047,.018),stone)
    box(group,'与主楼相连的低矮走廊',(.344,-.168,.229),(.232,.242,.349),stone)
    box(group,'连接走廊侧面深玻璃',(.462,-.171,.255),(.005,.212,.102),glass)

    cx,cy = .554,-.574
    shaft = [(cx-.045,cy-.055),(cx+.045,cy-.055),(cx+.045,cy+.055),(cx-.045,cy+.055)]
    crown = [(cx-.061,cy-.113),(cx+.083,cy-.113),(cx+.083,cy+.042),(cx-.061,cy+.042)]
    prism(group,'独立高塔混凝土竖井',shaft,.013,.844,stone)
    loft(group,'高塔头部斜切过渡',[(.796,shaft),(.924,crown)],stone)
    prism(group,'高塔开口底座',crown,.924,.950,stone)
    prism(group,'高塔开口顶板',crown,1.093,1.119,stone,roof)
    x = cx+.011
    y = cy-.0355
    for dx in (-.0615,.0615):
        box(group,'塔头内凹开口厚侧壁',(x+dx,y,1.0215),(.021,.155,.143),stone)
    box(group,'塔头内凹开口后壁',(x,cy+.027,1.0215),(.102,.030,.143),stone)
    box(group,'开口阴影内衬',(x,cy+.011,1.022),(.102,.002,.141),shade)


def building(scene):
    model = collection(scene,'社会科学院')
    core = collection(scene,'01｜粗野主义主塔与屋顶',model)
    bays = collection(scene,'02｜深窗槽、悬挑窗间板和翼墙',model)
    wing = collection(scene,'03｜玻璃扩建翼',model)
    fore = collection(scene,'04｜悬挑前厅和独立高塔',model)
    limestone = concrete('暖米灰带水平工缝的清水混凝土',(.605,.548,.465))
    gray = concrete('粗面深灰褐预制混凝土',(.329,.309,.270),False)
    dark = material('结构深处的炭灰色窗洞',(.074,.085,.089),.67)
    roof = material('平屋面深灰砾石铺面',(.233,.234,.213),.87)
    trim = material('玻璃扩建浅灰铝框',(.522,.571,.573),.43,.27)
    paving = material('暖灰混凝土铺地',(.363,.353,.330),.86)
    glass = [material('主塔蓝灰竖窗 %d'%i,c,.24,.19) for i,c in enumerate(
        ((.055,.096,.125),(.065,.104,.123),(.081,.129,.147),(.053,.084,.102)))]
    teal = [material('玻璃扩建青灰反光窗 %d'%i,c,.26,.27) for i,c in enumerate(
        ((.09,.20,.225),(.123,.247,.270),(.176,.321,.333),
         (.081,.182,.199),(.221,.367,.365),(.129,.245,.253)))]
    rng = random.Random(827)

    triangle = [(-.523,-.219),(.467,-.219),(.550,-.148),
                (.095,.547),(-.022,.557),(-.607,-.134)]
    cx,cy = -.024,.082
    smaller = resized(triangle,(cx,cy),.814)
    prism(core,'收进的下部混凝土基座',resized(smaller,(cx,cy),1.06),.014,.131,limestone)
    prism(core,'暗色塔楼下部承重结构',smaller,.130,.549,dark)
    loft(core,'上宽下收的主塔楔形过渡',[(.516,smaller),(.720,triangle)],limestone)
    prism(core,'三角平面的外架主塔',resized(triangle,(cx,cy),.973),.715,1.497,gray)
    prism(core,'厚重主塔屋檐钢筋混凝土压顶',resized(triangle,(cx,cy),1.027),1.485,1.536,limestone,roof)
    for i,num in ((0,6),(2,5),(4,5)):
        a,b = triangle[i],triangle[(i+1)%len(triangle)]
        edge = frame(a,b)
        lower_offset = (Vector((cx,cy))-edge[0]).dot(edge[2])*(1-.814)
        main_facade(bays,edge,math.dist(a,b),num,lower_offset,limestone,gray,dark,glass,rng)
    for i in (1,3,5):
        a,b = triangle[i],triangle[(i+1)%len(triangle)]
        l = math.dist(a,b)
        e = frame(a,b)
        face_loft(bays,'转角处厚重的悬挑窗尖',e,l/2,
                  [(.460,l*.68,-.060,-.020),(.685,l,.002,.065),
                   (1.489,l,.000,.065)],limestone)
        for j in range(8):
            face_box(bays,'转角处连续深玻璃条',e,l/2,.067,.741+j*.090,
                     (l*.26,.006,.065),glass[j%len(glass)])
    for x,y,w,d,h in ((-.192,.040,.313,.238,.116),(.210,-.015,.225,.226,.100),
                       (.022,.272,.234,.219,.118)):
        box(core,'屋顶退台机械间',(x,y,1.532+h/2),(w,d,h),limestone,bevel=.002)
        box(core,'机房顶部压边',(x,y,1.533+h),(w+.014,d+.014,.008),limestone)
        box(core,'屋顶设备深灰百叶',(x,y-d/2-.002,1.558),(.083,.004,.022),dark)
    for x,y in ((-.296,-.144),(.357,-.167),(-.068,.407)):
        box(core,'屋顶细小通风管帽',(x,y,1.553),(.013,.013,.036),trim)

    lower = [(-.761,-.469),(-.399,-.469),(-.358,-.415),(-.358,-.244),
             (-.416,-.193),(-.737,-.201),(-.770,-.252)]
    upper = [(-.792,-.505),(-.385,-.505),(-.353,-.414),(-.353,-.228),
             (-.422,-.180),(-.766,-.181),(-.797,-.249)]
    prism(wing,'玻璃扩建侧翼的回缩底座',resized(lower,(-.555,-.312),.87),.013,.129,dark)
    prism(wing,'侧翼外挑底板',lower,.122,.143,limestone)
    glass_skin(wing,lower,upper,.143,.679,teal,trim,7,rng)
    prism(wing,'玻璃侧翼薄屋檐',upper,.677,.698,trim,roof)
    box(wing,'连接玻璃侧翼和主体的混凝土门架',(-.395,-.179,.317),
        (.098,.149,.606),limestone)
    box(wing,'玻璃侧翼地面入口',(-.570,-.449,.070),(.155,.010,.102),glass[2])
    box(wing,'玻璃侧翼入口平台',(-.570,-.472,.021),(.215,.095,.013),paving)

    pavilion(fore,limestone,gray,dark,roof,glass[2])
    model['建筑名称'] = '社会科学院'
    model['规划建筑槽'] = '共享建筑槽'
    model['地图布置'] = '每座对应一栋模型'
    return model


def build():
    renders = SOURCE/'renders'
    renders.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '社会科学院｜模型预览'
    model = building(scene)
    align_to_ground(model)
    camera = studio(scene)
    scene.render.resolution_x,scene.render.resolution_y = 1200,1040
    scene.cycles.samples = 32
    metrics = dimensions(model,limits=(1.72,2.05,1.36))
    views = [
        ('01_前厅与主塔斜视',(-3.62,-6.20,2.38),2.38,(0,0,.779)),
        ('02_主塔与侧翼俯视',(4.05,-5.73,4.80),2.55,(0,0,.760)),
    ]
    set_view(camera,*views[0][1:])
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector((0,0,.75))
                space.region_3d.view_distance = 4.0
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model, camera, metrics, SOURCE/'社会科学院.blend')
    for name,location,scale,target in views:
        set_view(camera,location,scale,target)
        scene.render.filepath = str(renders/(name+'.png'))
        bpy.ops.render.render(write_still=True)
    (SOURCE/'model-validation.json').write_text(
        json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('SOCIAL_SCIENCES_MODEL',json.dumps(metrics),flush=True)


if __name__ == '__main__':
    build()
