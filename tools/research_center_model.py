"""Build the research center's angled stone hall and stepped glass wings."""

import json
import math
from pathlib import Path
import random
import sys

import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0,str(TOOLS))
from academy_of_social_sciences_model import concrete, loft
from agricultural_research_center_model import panel_mesh, pane
from civilian_industrial_complex_model import dimensions
from medical_complex_model import beam, prism
from supercomputer_complex_model import aim, box, collection, material, save_studio_model, set_view, studio

SOURCE = TOOLS.parent/'art_source'/'research_center'


def rect(x0,x1,y0,y1):
    return [(x0,y0),(x1,y0),(x1,y1),(x0,y1)]


def xyz(a,b,f,g,z0,z1):
    return (a[0]+f*(b[0]-a[0]),a[1]+f*(b[1]-a[1]),z0+g*(z1-z0))


def wing(group,name,low,high,z0,z1,panel,trim,slab,roof,rng):
    """Cell divisions follow each of the gently leaning curtain-wall elevations."""
    quads = []
    for edge in range(4):
        nxt = (edge+1)%4
        a,b,c,d = low[edge],low[nxt],high[edge],high[nxt]
        cols = max(2,round(math.dist(c,d)/.059))
        rows = max(2,round((z1-z0)/.026))
        for j in range(rows+1):
            v = j/rows
            left,right = xyz(a,c,v,v,z0,z1),xyz(b,d,v,v,z0,z1)
            if j==0:
                left,right = (*left[:2],z0+.002),(*right[:2],z0+.002)
            beam(group,name+' 银灰长横梁',left,right,
                 .0033 if j in (0,rows) else .0021,.0032,trim)
            if j==rows:
                continue
            for i in range(cols):
                points = []
                for u,t in ((i/cols,v),((i+1)/cols,v),((i+1)/cols,(j+1)/rows),(i/cols,(j+1)/rows)):
                    x1,y1,z = xyz(a,c,t,t,z0,z1)
                    x2,y2,_ = xyz(b,d,t,t,z0,z1)
                    points.append((x1+u*(x2-x1),y1+u*(y2-y1),z))
                quads.append((points,rng.randrange(len(panel))))
        for i in range(cols):
            u = i/cols
            beam(group,name+' 细灰色竖梃',xyz(a,b,u,0,z0+.001,z1),xyz(c,d,u,1,z0,z1),
                 .0018,.0028,trim)
    panel_mesh(group,name+' 分色玻璃幕墙',quads,panel)
    prism(group,name+' 玻璃带下沿薄楼板',low,z0,z0+.005,slab)
    prism(group,name+' 连续浅银屋面或楼板',high,z1-.004,z1+.007,slab,roof)


def entrance(group,wall,roof,frame,glass,oak,rail,trim,emitter):
    lo = rect(-.466,.035,-.602,.029)
    hi = rect(-.418,.082,-.632,.044)
    height = .495
    lintel = .432
    shoulder = [tuple(a+(b-a)*lintel/height for a,b in zip(low,high))
                for low,high in zip(lo,hi)]
    thickness = .050
    def side_strip(outline,left):
        x0,y0 = outline[0]
        x1,y1 = outline[2]
        return rect(x0,x0+thickness,y0,y1) if left else rect(x1-thickness,x1,y0,y1)
    for left in (True,False):
        loft(group,'斜框入口的浅石实体侧墙',
             [(0,side_strip(lo,left)),(lintel,side_strip(shoulder,left))],wall)
    loft(group,'入口上方厚浅石斜梁',
         [(lintel,shoulder),(height,hi)],wall,roof)
    prism(group,'斜框门厅首层贴地地面',rect(-.418,-.015,-.589,.023),0,.014,wall)
    box(group,'玻璃门厅深处的暖灰色衬墙',(-.181,.004,.222),(.421,.030,.416),oak)
    box(group,'玻璃门厅后侧转向楼梯墙',(-.057,-.108,.196),(.043,.211,.369),oak)
    x0,x1 = -.417,-.015
    show = []
    # A glass wall set back from the sloping stone portal.
    def p(u,v):
        return (x0+(x1-x0)*u+.046*v,-.565-.025*v,.016+.416*v)
    for j in range(5):
        for i in range(9):
            u,v = i/9,j/5
            show.append(([p(u,v),p((i+1)/9,v),p((i+1)/9,(j+1)/5),p(u,(j+1)/5)],
                         (i+3*j)%len(glass)))
    panel_mesh(group,'凹入斜框内的双层通高玻璃',show,glass)
    for i in range(10):
        beam(group,'入口玻璃长竖格',p(i/9,0),p(i/9,1),.0034,.0038,frame)
    for j in range(6):
        beam(group,'入口玻璃横向钢框',p(0,j/5),p(1,j/5),.0032,.0034,frame)
    for k in range(2):
        a,b = (-.381,-.061) if k==0 else (-.066,-.369)
        yy = -.355+k*.116
        low = .047+k*.157
        for i in range(11):
            t = i/10
            box(group,'室内可见的木色楼梯踏步',(a+(b-a)*t,yy,low+.135*t),
                (.036,.105,.010),oak)
        beam(group,'楼梯一侧的短扶手',(a,yy-.052,low+.048),(b,yy-.052,low+.181),
             .0040,.0040,rail)
    for yy in (-.464,-.255,-.093):
        box(group,'入口室内暖色连续照明条',(-.174,yy,.424),(.339,.009,.004),emitter)
    for j in range(4):
        x = -.215+(j-1.5)*.042
        box(group,'斜框内的入口玻璃门扇',(x,-.574,.055),(.039,.004,.073),glass[0])
    box(group,'薄浅色门槛',(-.216,-.573,.005),(.209,.042,.010),trim)


def terrace(group,trim,rail,roof,stone,green):
    for a,b in (((.355,-.547,.529),(.812,-.547,.529)),
                ((.812,-.547,.529),(.812,-.217,.529))):
        beam(group,'悬挑端露台的细长扶手',a,b,.0026,.0031,rail)
        for i in range(7):
            p = Vector(a).lerp(Vector(b),i/6)
            beam(group,'露台围栏细立杆',p-Vector((0,0,.023)),p,.0025,.0025,rail)
    for x,y in ((.455,-.399),(.642,-.409),(.730,-.280)):
        box(group,'悬挑露台低矮花槽',(x,y,.514),(.075,.052,.016),stone,bevel=.0020)
        box(group,'露台槽内的绿化',(x,y,.527),(.063,.043,.013),green,bevel=.0020)
    box(group,'屋面备用低设备罩',(-.633,.366,.636),(.100,.128,.031),trim,bevel=.002)
    box(group,'后侧连廊屋顶设备口',(-.112,.354,.573),(.131,.092,.025),roof,bevel=.0018)


def building(scene):
    model = collection(scene,'科研中心')
    glass_shell = collection(scene,'01｜悬挑错层玻璃翼楼',model)
    atrium = collection(scene,'02｜浅石斜框门厅与阶梯',model)
    details = collection(scene,'03｜浅色屋面与悬挑露台',model)
    stone = concrete('浅暖灰石板及等距水平缝',(.615,.573,.512))
    roof = concrete('浅灰平屋面',(.445,.472,.478),False)
    trim = material('白银灰色横向铝型材',(.417,.478,.507),.43,.29)
    band = material('银灰楼板边梁',(.514,.548,.559),.53,.22)
    shadow = material('深蓝灰金属窗框',(.092,.120,.137),.51,.21)
    oak = material('门厅内侧暖棕色',(.397,.177,.072),.66)
    green = material('露台低矮绿色植被',(.075,.193,.090),.84)
    roof_dark = material('暗灰屋顶设备外壳',(.176,.220,.236),.67)
    metal = [material('蓝灰科研幕墙 %d'%i,c,.239,.38) for i,c in enumerate(
        ((.080,.161,.222),(.105,.211,.285),(.149,.264,.335),
         (.071,.138,.179),(.121,.222,.261),(.154,.252,.295)))]
    inner = [pane('浅石门厅通透玻璃 %d'%i,c,.62+i*.065,.18) for i,c in enumerate(
        ((.143,.172,.177),(.126,.161,.176),(.121,.156,.169)))]
    emitter = material('室内灯槽的金色灯面',(.93,.40,.111),.52)
    emitter.node_tree.nodes['Principled BSDF'].inputs['Emission Color'].default_value = (1,.33,.09,1)
    rng = random.Random(4908)

    prism(glass_shell,'西楼本体浅石首层',rect(-.836,-.432,-.263,.601),0,.120,stone)
    wing(glass_shell,'西楼首层条窗',rect(-.839,-.427,-.266,.604),
         rect(-.839,-.427,-.266,.604),.056,.111,metal,trim,band,roof,rng)
    wing(glass_shell,'西翼中部外悬玻璃盒',rect(-.838,-.410,-.282,.602),
         rect(-.861,-.402,-.303,.604),.120,.316,metal,trim,band,roof,rng)
    wing(glass_shell,'西翼上层长翼',rect(-.862,-.404,-.292,.602),
         rect(-.883,-.395,-.311,.610),.316,.545,metal,trim,band,roof,rng)
    wing(glass_shell,'西翼缩短的屋顶层',rect(-.832,-.420,-.184,.596),
         rect(-.844,-.418,-.189,.603),.549,.615,metal,trim,band,roof,rng)
    wing(glass_shell,'背后横向连廊',rect(-.431,.626,.155,.526),
         rect(-.457,.643,.162,.559),0,.481,metal,trim,band,roof,rng)
    wing(glass_shell,'后部退台的玻璃连廊',rect(-.406,.612,.215,.514),
         rect(-.421,.629,.227,.547),.488,.558,metal,trim,band,roof,rng)

    wing(glass_shell,'东楼贴地窄厅',rect(.311,.647,-.441,.529),
         rect(.302,.683,-.465,.535),0,.273,metal,trim,band,roof,rng)
    loft(glass_shell,'东楼斜面悬挑托底',
         [(.268,rect(.304,.679,-.451,.532)),(.303,rect(.281,.790,-.532,.546))],shadow)
    wing(glass_shell,'东楼宽幅悬挑层',rect(.281,.790,-.532,.546),
         rect(.262,.821,-.569,.561),.303,.505,metal,trim,band,roof,rng)
    wing(glass_shell,'东楼后移的顶层',
         rect(.288,.787,-.177,.555),rect(.271,.806,-.184,.572),
         .511,.638,metal,trim,band,roof,rng)
    wing(glass_shell,'斜框右侧入楼的连通玻璃廊',
         rect(-.009,.329,-.377,.192),rect(.018,.336,-.370,.210),
         0,.459,metal,trim,band,roof,rng)
    entrance(atrium,stone,roof,shadow,inner,oak,trim,band,emitter)
    terrace(details,trim,shadow,roof_dark,stone,green)
    model['建筑名称'] = '科研中心'
    model['规划建筑槽'] = '共享建筑槽'
    model['地图布置'] = '每座对应一栋模型'
    return model,emitter


def lighting(camera,emitter,dusk):
    scene = bpy.context.scene
    background = scene.world.node_tree.nodes['Background']
    background.inputs['Strength'].default_value = .27 if dusk else .48
    background.inputs['Color'].default_value = (.41,.57,.92,1) if dusk else (.66,.76,.90,1)
    for name,night,day in (('主光',158,435),('补光',77,175),('轮廓光',139,330)):
        bpy.data.objects[name].data.energy = night if dusk else day
    emitter.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = (
        3.3 if dusk else .22)
    ob = bpy.data.objects.get('门厅暖光预览灯')
    if ob is None:
        data = bpy.data.lights.new('门厅暖光预览灯','AREA')
        data.shape = 'RECTANGLE'
        data.size,data.size_y,data.color = .291,.301,(1,.41,.118)
        ob = bpy.data.objects.new('门厅暖光预览灯',data)
        camera.users_collection[0].objects.link(ob)
        ob.location = (-.198,-.467,.329)
        aim(ob,(-.170,-.19,.177))
        ob.hide_set(True)
    ob.data.energy = 3.8 if dusk else .0


def build():
    renders = SOURCE/'renders'
    renders.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '科研中心｜模型预览'
    model,emitter = building(scene)
    camera = studio(scene)
    scene.render.resolution_x,scene.render.resolution_y = 1200,934
    scene.cycles.transparent_max_bounces = 8
    metrics = dimensions(model,limits=(1.77,2.05,1.30))
    views = [
        ('01_斜框入口暮色斜视',(-3.90,-6.70,1.95),2.15,(-.022,0,.317),True),
        ('02_悬挑翼楼俯视',(4.03,-5.43,4.51),2.17,(-.024,0,.317),False),
    ]
    _,location,scale,target,dusk = views[0]
    set_view(camera,location,scale,target)
    lighting(camera,emitter,dusk)
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector((0,0,.32))
                space.region_3d.view_distance = 3.5
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model,camera,metrics,SOURCE/'科研中心.blend')
    for name,location,scale,target,dusk in views:
        set_view(camera,location,scale,target)
        lighting(camera,emitter,dusk)
        scene.render.filepath = str(renders/(name+'.png'))
        bpy.ops.render.render(write_still=True)
    (SOURCE/'model-validation.json').write_text(
        json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('RESEARCH_CENTER_MODEL',json.dumps(metrics),flush=True)


if __name__ == '__main__':
    build()
