"""Build an unbranded bucket-wheel excavator for the mining hub."""

import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0,str(TOOLS))
from basic_education_research_center_model import ring
from civilian_industrial_complex_model import dimensions
from medical_complex_model import beam, mesh_object
from supercomputer_complex_model import (
    align_to_ground, box, collection, material, save_studio_model, set_view, studio,
)

SOURCE = TOOLS.parent/'art_source'/'mining_hub'
WHEEL = (-.917,-.004,.352)


def painted_steel(name, light, dark, metallic=.37):
    surface = material(name,light,.59,metallic)
    nodes,links = surface.node_tree.nodes,surface.node_tree.links
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 30
    noise.inputs['Detail'].default_value = 3
    links.new(nodes.new('ShaderNodeNewGeometry').outputs['Position'],noise.inputs['Vector'])
    mix = nodes.new('ShaderNodeMixRGB')
    mix.inputs[1].default_value = (*light,1)
    mix.inputs[2].default_value = (*dark,1)
    links.new(noise.outputs['Fac'],mix.inputs[0])
    links.new(mix.outputs[0],nodes.get('Principled BSDF').inputs['Base Color'])
    return surface


def axle_profile(group,name,center,profile,surface,segments=36,caps=True,loop=False):
    cx,cy,cz = center
    n = segments
    vertices = [(cx+radius*math.cos(math.tau*i/n),cy+depth,cz+radius*math.sin(math.tau*i/n))
                for depth,radius in profile for i in range(n)]
    rows = range(len(profile) if loop else len(profile)-1)
    faces = []
    for j in rows:
        above = (j+1)%len(profile)
        faces.extend((j*n+i,above*n+i,above*n+(i+1)%n,j*n+(i+1)%n) for i in range(n))
    if caps:
        faces += [tuple(range(n)),tuple(reversed(range(len(vertices)-n,len(vertices))))]
    ob = mesh_object(group,name,vertices,faces,[surface])
    for face in ob.data.polygons[:len(rows)*n]:
        face.use_smooth = True


def bucket_wheel(group,steel,pressed,liner,wear,scrape):
    cx,cy,cz = WHEEL
    axle_profile(group,'斗轮两侧内凹轮盘',WHEEL,
                 [(-.077,.067),(-.073,.161),(-.046,.259),(.047,.259),(.073,.161),(.077,.067)],
                 pressed,48)
    axle_profile(group,'斗轮连续外圈',WHEEL,[(-.076,.284),(.076,.284),(.076,.253),(-.076,.253)],
                 steel,48,caps=False,loop=True)
    axle_profile(group,'回转轮毂',WHEEL,[(-.109,.063),(-.092,.076),(.092,.076),(.111,.062)],steel)
    for side in (-1,1):
        axle_profile(group,'轮毂外罩',(cx,cy+side*.110,cz),[(-.010,.031),(.010,.032)],wear,24)
        for i in range(10):
            angle = math.tau*i/10
            u = Vector((math.cos(angle),0,math.sin(angle)))
            a = Vector((cx,cy+side*.076,cz))+u*.070
            b = Vector((cx,cy+side*.060,cz))+u*.250
            beam(group,'轮盘的放射形加强肋',a,b,.011,.008,steel)

    for k in range(13):
        angle = math.tau*k/13+.051
        outward = Vector((math.cos(angle),0,math.sin(angle)))
        tangent = Vector((-math.sin(angle),0,math.cos(angle)))

        def point(t,r,y):
            p = Vector(WHEEL)+outward*r+tangent*t
            p.y += y
            return tuple(p)

        outline = [(-.045,.269),(-.041,.293),(-.018,.321),(.026,.328),(.044,.320)]
        n = len(outline)
        vertices = [point(t,r,y) for y in (-.073,.073) for t,r in outline]
        faces = [(i,i+1,i+1+n,i+n) for i in range(n-1)]
        faces += [tuple(range(n)),tuple(reversed(range(n,2*n)))]
        bucket = mesh_object(group,'外缘开口式铲斗',vertices,faces,[wear,liner])
        for face in bucket.data.polygons[:-2]:
            face.material_index = 1
        body = bucket.modifiers.new('铲斗钢板厚度','SOLIDIFY')
        body.thickness = .004
        beam(group,'斗口厚切边',point(.045,.319,-.074),point(.045,.319,.074),.007,.007,scrape)
        for y in (-.055,-.018,.018,.055):
            beam(group,'斗口突出切齿',point(.042,.319,y),point(.058,.324,y),.0085,.008,scrape)


def crawler(group,x,y,frame,skin,shoes,pin):
    r = .068
    center_z = .074
    half_run = .135
    width = .131
    center = (x,y,center_z)
    outline = []
    for side,first in ((1,90),(-1,-90)):
        for deg in range(first,first-181,-15):
            rad = math.radians(deg)
            outline.append((side*half_run+r*math.cos(rad),r*math.sin(rad)))
    n = len(outline)
    vertices = [(x+dx,y+side*width/2,center_z+dz) for side in (-1,1) for dx,dz in outline]
    faces = [(j,(j+1)%n,(j+1)%n+n,j+n) for j in range(n)]
    faces += [tuple(reversed(range(n))),tuple(range(n,2*n))]
    mesh_object(group,'履带闭合钢带',vertices,faces,[skin])
    box(group,'履带外侧的承重梁',center,(.286,.143,.058),frame,bevel=.003)
    for i in range(5):
        xx = x+(i-2)*.063
        axle_profile(group,'行走机构可见承重轮',(xx,y,.065),
                     [(-.077,.023),(.077,.023)],pin,16)
    total = 4*half_run+math.tau*r
    for i in range(43):
        s = (i+.15)*total/43
        run = 2*half_run
        curve = math.pi*r
        if s<run:
            xx,zz,theta = -half_run+s,r,0
        elif s<run+curve:
            t = math.pi/2-(s-run)/r
            xx,zz,theta = half_run+r*math.cos(t),r*math.sin(t),t-math.pi/2
        elif s<2*run+curve:
            xx,zz,theta = half_run-(s-run-curve),-r,-math.pi
        else:
            t = -math.pi/2-(s-2*run-curve)/r
            xx,zz,theta = -half_run+r*math.cos(t),r*math.sin(t),t-math.pi/2
        ob = box(group,'履带分节钢质踏板',(x+xx,y,center_z+zz),
                 (total/43*.87,.154,.011),shoes)
        ob.rotation_euler.y = -theta


def truss(group,name,start,end,widths,heights,count,steel,brace):
    a,b = Vector(start),Vector(end)
    axis = (b-a).normalized()
    across = Vector((0,0,1)).cross(axis).normalized()
    upright = axis.cross(across)
    sections = []
    for i in range(count+1):
        t = i/count
        w = (widths[0]+(widths[1]-widths[0])*t)/2
        h = (heights[0]+(heights[1]-heights[0])*t)/2
        center = a.lerp(b,t)
        sections.append([center+across*(u*w)+upright*(v*h)
                         for u,v in ((-1,-1),(1,-1),(1,1),(-1,1))])
    for k in range(4):
        beam(group,name+' 主弦杆',sections[0][k],sections[-1][k],.012,.012,steel)
    for i,section in enumerate(sections):
        for k in range(4):
            j = (k+1)%4
            beam(group,name+' 横框',section[k],section[j],.0085,.0085,steel)
            if i:
                beam(group,name+' 交错撑杆',section[k],sections[i-1][j],.0062,.0062,brace)


def conveyor(group,name,start,end,widths,heights,bays,steel,brace,belt):
    truss(group,name,start,end,widths,heights,bays,steel,brace)
    a,b = Vector(start),Vector(end)
    offset = sum(heights)*.245
    a.z += offset
    b.z += offset
    ob = box(group,name+' 深色连续传送带',(a+b)/2,
             ((widths[0]+widths[1])*.327,.012,(a-b).length),belt)
    ob.rotation_euler = (b-a).to_track_quat('Z','Y').to_euler()
    across = Vector((0,0,1)).cross(b-a).normalized()
    for side in (-1,1):
        for i in range(bays+1):
            p = a.lerp(b,i/bays)+across*(side*widths[1]*.45)
            beam(group,name+' 边缘立杆',p,p+Vector((0,0,.037)),.0027,.0027,brace)
        v = across*(side*widths[1]*.45)+Vector((0,0,.036))
        beam(group,name+' 检修道栏杆',a+v,b+v,.0030,.0030,steel)


def cabin(group,gray,glass,trim,rust):
    box(group,'侧面司机室整体钢罩',(.117,-.226,.504),(.171,.106,.132),gray,bevel=.002)
    box(group,'司机室上方细薄检修顶',(.116,-.226,.576),(.180,.117,.014),rust)
    for i in range(3):
        x = .065+i*.052
        box(group,'司机室浅灰窗框',(x,-.280,.522),(.045,.006,.051),trim)
        box(group,'司机室深蓝反光窗',(x,-.284,.522),(.037,.003,.044),glass)
    box(group,'司机室外挑踏台',(.117,-.275,.437),(.195,.094,.012),gray)
    for x in (.030,.204):
        beam(group,'司机室钢栏杆立杆',(x,-.316,.441),(x,-.316,.483),.0038,.0038,trim)
    beam(group,'司机室钢栏杆横线',(.030,-.316,.483),(.204,-.316,.483),.0038,.0038,trim)
    for i in range(11):
        p = Vector((.013,-.305,.433)).lerp(Vector((.257,-.309,.235)),i/10)
        box(group,'侧面斜行钢梯踏板',p,(.022,.047,.0044),trim)
    for y in (-.330,-.280):
        beam(group,'检修钢梯侧梁',(.013,y,.431),(.257,y,.231),.0055,.007,gray)


def building(scene):
    model = collection(scene,'矿业中枢')
    cutter = collection(scene,'01｜大型斗轮',model)
    tracking = collection(scene,'02｜履带与回转平台',model)
    machinery = collection(scene,'03｜桁架、输送臂和吊索',model)
    housing = collection(scene,'04｜司机室和配重机房',model)
    steel = painted_steel('老化的灰绿钢结构',(.414,.455,.398),(.251,.291,.259))
    brace = painted_steel('烟灰色支撑杆',(.278,.322,.296),(.170,.206,.192))
    pressed = painted_steel('轮盘的浅灰尘封钢板',(.448,.463,.404),(.292,.312,.274))
    belt = material('煤尘色传输带',(.057,.066,.060),.88)
    liner = painted_steel('底层深灰钢和铲斗内衬',(.125,.135,.116),(.065,.070,.062))
    wear = painted_steel('灰褐色磨耗钢',(.258,.224,.162),(.103,.106,.097))
    scrape = material('刮磨发亮的切齿',(.372,.349,.288),.51,.44)
    glass = material('司机室冷蓝灰玻璃',(.075,.158,.184),.25,.25)
    trim = material('浅灰镀锌栏杆和窗套',(.550,.576,.531),.51,.30)
    rust = material('局部锈褐色机房顶盖',(.345,.229,.159),.71,.14)
    safety = material('低饱和黄色机械色标',(.569,.423,.154),.69,.15)

    bucket_wheel(cutter,steel,pressed,liner,wear,scrape)
    for x in (-.124,.419):
        for y in (-.277,.277):
            crawler(tracking,x,y,brace,liner,wear,steel)
    for y in (-.278,.278):
        box(tracking,'两组履带之间的承载车架',(.153,y,.149),(.734,.128,.047),brace,bevel=.004)
        beam(tracking,'底盘斜向支撑',(-.194,y,.169),(.304,0,.267),.043,.043,steel)
        beam(tracking,'底盘斜向支撑',(.484,y,.169),(.141,0,.265),.035,.035,steel)
    ring(tracking,'斗轮机水平回转支承',(.148,0),.203,.165,.237,brace,40)
    ring(tracking,'回转支承钢质上缘',(.148,0),.211,.218,.244,steel,40)
    box(tracking,'上车架工作平台',(.136,.000,.255),(.646,.553,.027),brace,bevel=.003)
    box(housing,'回转平台中央驱动房',(.158,.046,.336),(.277,.273,.138),steel,bevel=.003)
    for x,y in ((.183,.134),(.272,.145),(.272,-.115)):
        box(housing,'平台上的设备罩',(x,y,.409),(.062,.066,.036),pressed,bevel=.002)
    for i in range(7):
        x = -.109+i*.083
        box(housing,'平台检查走道竖栏',(x,-.271,.278),(.0034,.0034,.053),trim)
    beam(housing,'平台检查走道长栏杆',(-.109,-.271,.302),(.389,-.271,.302),.0037,.0037,trim)

    conveyor(machinery,'斗轮侧主输送臂',(-.838,.005,.365),(.153,0,.474),
             (.154,.234),(.096,.194),8,steel,brace,belt)
    conveyor(machinery,'背部卸料桁架输送臂',(.182,.031,.401),(1.042,.179,.246),
             (.181,.125),(.109,.082),7,steel,brace,belt)
    truss(machinery,'中央斜向桁架塔',(.217,.010,.272),(.015,.010,1.249),
          (.260,.125),(.219,.120),6,steel,brace)
    truss(machinery,'后部配重机房托臂',(.193,.018,.604),(.783,.033,.821),
          (.208,.204),(.131,.109),5,steel,brace)
    for i in range(5):
        y = (i-2)*.033
        beam(machinery,'高塔到前输送臂的并行钢索',(-.026,y,1.250),(-.704,y*.93,.444),
             .0026,.0026,liner)
        beam(machinery,'高塔到后配重的并行钢索',(.032,y,1.246),(.760,y+.016,.888),
             .0027,.0027,liner)
    box(machinery,'塔顶检修台',(.024,.012,1.253),(.154,.179,.017),brace)
    for y in (-.077,.103):
        beam(machinery,'高处短检修围栏',(-.024,y,1.272),(.071,y,1.272),.0028,.0028,trim)
    box(housing,'后部配重箱和机务室',(.695,.035,.858),(.235,.211,.106),steel,bevel=.003)
    box(housing,'配重机房薄顶板',(.695,.035,.918),(.244,.221,.014),pressed,bevel=.001)
    for i in range(6):
        box(housing,'配重机房灰深百叶',(.610+i*.032,-.072,.861),(.019,.005,.061),brace)
    for y in (-.131,.141):
        box(housing,'斗轮轴端冷灰色传动罩',(-.848,y,.363),(.164,.109,.096),steel,bevel=.009)
        axle_profile(housing,'传动罩端面圆盖',(-.850,y,.362),[(-.063,.037),(.063,.037)],pressed,24)
    box(housing,'输送机散料卸料溜槽',(1.050,.183,.226),(.103,.129,.074),brace,bevel=.004)
    box(housing,'卸料口磨损钢护边',(1.100,.184,.215),(.013,.129,.073),wear)
    box(housing,'配重臂边缘功能性色块',(.682,-.077,.842),(.020,.006,.035),safety)
    cabin(housing,steel,glass,trim,rust)
    align_to_ground(model)

    model['建筑名称'] = '矿业中枢'
    model['规划建筑槽'] = '共享建筑槽'
    model['地图布置'] = '每座对应一台设备模型'
    return model


def build():
    renders = SOURCE/'renders'
    renders.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '矿业中枢｜模型预览'
    model = building(scene)
    camera = studio(scene)
    scene.render.resolution_x,scene.render.resolution_y = 1200,920
    metrics = dimensions(model,limits=(2.43,2.05,.90))
    views = [
        ('01_斗轮斜视',(-3.42,-6.48,3.06),2.65,(-.008,0,.620)),
        ('02_输送臂与履带俯视',(3.31,5.41,4.42),2.65,(0,0,.612)),
    ]
    set_view(camera,*views[0][1:])
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector((0,0,.62))
                space.region_3d.view_distance = 4.3
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model, camera, metrics, SOURCE/'矿业中枢.blend')
    for name,location,scale,target in views:
        set_view(camera,location,scale,target)
        scene.render.filepath = str(renders/(name+'.png'))
        bpy.ops.render.render(write_still=True)
    (SOURCE/'model-validation.json').write_text(
        json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('MINING_HUB_MODEL',json.dumps(metrics),flush=True)


if __name__ == '__main__':
    build()
