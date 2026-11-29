"""Build a compact, unbranded shipyard model and two Blender previews."""

import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from civilian_industrial_complex_model import dimensions
from medical_complex_model import beam, mesh_object, prism
from supercomputer_complex_model import (
    box, collection, material, save_studio_model, set_view, studio,
)

SOURCE = TOOLS.parent / 'art_source' / 'dockyard_industrial_complex'


def barrel_shed(group, x, y, width, length, walls, roof, rib, doors):
    front, back = y-length/2, y+length/2
    eaves = .384
    outline = [(x-width/2*math.cos(math.pi*i/16), eaves+.121*math.sin(math.pi*i/16))
               for i in range(17)]
    count = len(outline)
    vertices = [(u,v,z) for v in (front,back) for u,z in outline]
    faces = [(i,i+1,i+count+1,i+count) for i in range(count-1)]
    shell = mesh_object(group,'浅灰拱形钢屋盖',vertices,faces,[roof])
    for face in shell.data.polygons:
        face.use_smooth = True
    roof_edge = shell.modifiers.new('拱顶外壳厚度','SOLIDIFY')
    roof_edge.thickness = .005
    for i in range(5):
        v = front+(back-front)*i/4
        for a,b in zip(outline[::2], outline[2::2]):
            beam(group,'拱棚外露加劲肋',(a[0],v,a[1]+.002),(b[0],v,b[1]+.002),
                 .005,.005,rib)
    for side in (-1,1):
        box(group,'拱棚侧墙',(x+side*(width/2-.007),y,.269),(.014,length,.228),walls)
    box(group,'向内退进的拱棚门',(x,front+.021,.275),(width-.023,.008,.228),doors)
    box(group,'拱棚背墙',(x,back-.009,.275),(width-.012,.017,.232),walls)
    for dx in (-.29,0,.29):
        box(group,'拱形工棚门框立梃',(x+dx*width,front+.016,.273),(.005,.007,.220),rib)


def assembly_hall(group, name, x,y,w,d,height, wall, roof, frame, glass, door):
    base = .158
    top = base+height
    box(group,name,(x,y,(base+top)/2),(w,d,height),wall,bevel=.0025)
    box(group,name+' 连续白色帽边',(x,y,top+.006),(w+.016,d+.014,.014),roof,bevel=.001)
    n = max(2,round(w/.14))
    for i in range(n):
        bx = x+((i+.5)/n-.5)*(w-.04)
        box(group,'船段出入口钢大门',(bx,y-d/2-.002,base+.069),(.079,.006,.125),door)
        box(group,'厂房高侧窗带',(bx,y-d/2-.003,top-.040),(.104,.004,.024),glass)
        box(group,'厂房外侧墙肋',(bx+.058,y-d/2-.002,base+height/2),
            (.006,.006,height-.014),frame)
    for j in range(7):
        yy = y+(j-3)*d/8
        box(group,'装配厂房屋面板缝',(x,yy,top+.0134),(w-.016,.002,.0008),frame)
    for bx in (x-w*.31,x+w*.24):
        box(group,'屋盖检修采光带',(bx,y,top+.017),(.025,d*.54,.011),glass,bevel=.001)
    for j in range(4):
        yy = y+((j+.5)/4-.5)*d*.91
        box(group,'厂房临海侧高窗',(x+w/2+.002,yy,top-.043),
            (.004,d*.154,.023),glass)


def gantry(group, yellow, bright, dark, glass):
    y = -.464
    height = 1.361
    for side,x in ((-1,-.700),(1,.524)):
        box(group,'龙门吊轨道行走台车',(x+side*.055,y,.190),(.133,.302,.065),dark)
        for dy in (-.106,.106):
            beam(group,'龙门吊承重钢柱',(x+side*.052,y+dy,.214),(x,y+dy*.65,height-.035),
                 .064,.052,yellow)
        beam(group,'龙门吊腿横向连接梁',(x+side*.052,y-.106,.311),(x+side*.052,y+.106,.311),
             .028,.027,bright)
        beam(group,'龙门吊支腿斜撑',(x+side*.035,y-.103,.354),(x+side*.006,y+.071,1.178),
             .022,.021,yellow)
    xmid = -.078
    box(group,'黄色龙门吊连续主梁',(xmid,y,height),(1.456,.115,.111),yellow,bevel=.004)
    box(group,'主梁顶盖',(xmid,y,height+.059),(1.448,.108,.008),bright)
    box(group,'主梁下轨与行走轮',(xmid,y,height-.060),(1.448,.060,.013),dark)
    for j in range(13):
        x = -.775+j*.114
        box(group,'主梁底缘加劲板',(x,y-.058,height-.039),(.006,.004,.024),bright)
    box(group,'龙门吊司机室',(.400,y-.076,height-.075),(.083,.058,.079),yellow,bevel=.003)
    box(group,'设备操作室玻璃',(.400,y-.107,height-.070),(.067,.005,.042),glass)
    box(group,'横梁起重小车',(-.162,y,height-.085),(.089,.071,.045),bright)
    for dy in (-.016,.016):
        beam(group,'主起重机钢索',(-.162,y+dy,height-.104),(-.162,y+dy,.857),.004,.004,dark)
    box(group,'起重吊钩滑轮组',(-.162,y,.844),(.041,.030,.033),yellow,bevel=.003)
    beam(group,'钩尖',(-.162,y,.834),(-.158,y+.013,.815),.007,.007,dark)


def jib(group, x,y, tip, scale, yellow, bright, steel, glass):
    base = .156
    for ox in (-.075,.075):
        for oy in (-.071,.071):
            box(group,'码头起重机底脚',(x+ox,y+oy,base+.012),(.052,.053,.023),steel)
            beam(group,'起重机四足塔座',(x+ox,y+oy,base+.022),(x,y,.402*scale+.071),
                 .028,.027,yellow)
    pivot = Vector((x,y,.585*scale+.078))
    box(group,'旋转塔节',(x,y,(pivot.z+.23)/2),(.047,.047,pivot.z-.23),yellow,bevel=.002)
    box(group,'旋转起重机座舱',pivot,(.158,.110,.084),yellow,bevel=.004)
    box(group,'旋转起重机座舱窗',(x,y-.056,pivot.z+.010),(.114,.006,.030),glass)
    tip = Vector(tip)
    axis = tip-pivot
    side = axis.cross(Vector((0,0,1))).normalized()
    upper = side.cross(axis).normalized()
    levels = []
    for i in range(9):
        t = i/8
        point = pivot+axis*t
        radius = (.034-.024*t)*scale
        levels.append((point-side*radius,point+side*radius,point+upper*radius))
    for i in range(3):
        beam(group,'吊臂纵向桁架',levels[0][i],levels[-1][i],.009,.009,yellow)
    for lower,higher in zip(levels,levels[1:]):
        for i in range(3):
            j = (i+1)%3
            beam(group,'吊臂节间斜撑',lower[i],higher[j],.0051,.0051,bright)
            beam(group,'吊臂三角横撑',higher[i],higher[j],.0048,.0048,yellow)
    hanger = Vector((x,y,pivot.z+.197))
    beam(group,'吊臂后支架',pivot-side*.045,hanger,.013,.013,yellow)
    beam(group,'吊臂后支架',pivot+side*.045,hanger,.013,.013,yellow)
    beam(group,'起重机拉索',hanger,tip,.0042,.0042,steel)
    scoop = (tip.x,tip.y,tip.z-.205)
    beam(group,'垂挂吊索',tip,scoop,.0033,.0033,steel)
    box(group,'垂挂配重滑轮',scoop,(.027,.020,.024),yellow,bevel=.002)


def hull_rings(group, name, x,y,width,length, levels, material_list):
    stations = [(-1,.073),(-.88,.46),(-.68,.76),(-.33,.98),(.52,1),(.97,.86)]
    outline = [(side*width*.5*w,position*length*.5)
               for side,seq in ((1,stations),(-1,list(reversed(stations)))) for position,w in seq]
    n = len(outline)
    vertices = [(x+px*beam_scale,y+py*length_scale,z)
                for z,beam_scale,length_scale in levels for px,py in outline]
    faces = [(j*n+i,j*n+(i+1)%n,(j+1)*n+(i+1)%n,(j+1)*n+i)
             for j in range(len(levels)-1) for i in range(n)]
    faces += [tuple(reversed(range(n)))]
    ob = mesh_object(group,name,vertices,faces,material_list)
    for face in ob.data.polygons:
        face.material_index = min(face.index//n,len(material_list)-1)
    return [(x+px*levels[-1][1], y+py*levels[-1][2]) for px,py in outline]


def ships(group, harbor, hull, keel, deck, frames, glass):
    x,y = -.094,-.684
    outline = hull_rings(group,'干船坞内未完工的灰色船壳',x,y,.448,1.475,
                         [(.047,.65,.921),(.107,.89,.981),(.251,1,1),
                          (.260,.938,.989),(.154,.843,.956)],
                         [keel,hull,frames,hull])
    prism(group,'未完工船舱底板',outline,.150,.155,deck)
    for bx in (-.058,.058):
        beam(group,'船壳内的纵桁',(x+bx,-1.203,.165),(x+bx,-.007,.165),
             .011,.013,frames)
    for j,wide in enumerate((.183,.245,.299,.333,.351,.373,.365,.347,.329)):
        yy = -1.205+j*.131
        box(group,'船段横向肋骨',(x,yy,.173),(wide,.013,.025),frames)
    for yy,ww,depth in ((-.211,.392,.215),(-.990,.285,.168)):
        box(group,'已装配的部分甲板',(x,yy,.260),(ww,depth,.013),deck)
    for yy in (-1.137,-.635,-.149):
        box(group,'干船坞托船墩',(x,yy,.034),(.225,.044,.032),harbor)

    qx,qy = 1.223,-.744
    outline = hull_rings(group,'码头停靠的通用灰色船体',qx,qy,.208,1.212,
                         [(.009,.69,.932),(.053,.85,.973),(.144,1,1)],[keel,hull])
    prism(group,'停泊船体上甲板',outline,.142,.147,deck)
    box(group,'船上低矮甲板室',(qx,qy+.177,.186),(.109,.208,.080),hull,bevel=.004)
    box(group,'船上前部玻璃舷窗',(qx,qy+.070,.191),(.094,.005,.023),glass)
    box(group,'甲板室浅灰色设施顶',(qx,qy+.177,.226),(.115,.213,.010),frames,bevel=.004)
    for yy in (qy-.398,qy+.361):
        beam(group,'停泊船舶缆绳',(qx-.063,yy,.149),(1.087,yy-.10,.179),
             .0031,.0031,keel)


def building(scene):
    model = collection(scene,'船坞工业复合体')
    harbor = collection(scene,'01｜码头与干船坞',model)
    factories = collection(scene,'02｜装配厂房与拱顶工棚',model)
    cranes = collection(scene,'03｜门式和桁架吊机',model)
    vessels = collection(scene,'04｜船体与码头设备',model)
    concrete = material('码头灰浅混凝土',(.311,.334,.330),.83)
    retaining = material('码头下部深灰护岸',(.153,.170,.181),.82)
    asphalt = material('船厂作业区深灰铺面',(.112,.135,.147),.82)
    deck = material('湿灰船体甲板与坞底',(.230,.270,.280),.74,.18)
    walls = material('船厂灰白金属面板',(.62,.66,.67),.61,.14)
    white_roof = material('浅灰厂房屋盖',(.72,.727,.706),.52,.16)
    truss = material('烟灰色结构钢及轨道',(.242,.287,.302),.59,.24)
    dark_steel = material('起重机与泊位深蓝灰钢',(.069,.097,.114),.53,.28)
    window = material('蓝灰工业玻璃',(.061,.145,.184),.28,.25)
    door = material('船段装配门',(.126,.178,.194),.61,.18)
    yellow = material('工业吊机安全黄',(.82,.495,.034),.46,.18)
    bright = material('吊机金黄色钢材压边',(.92,.627,.078),.47,.16)
    hull = material('船壳中性蓝灰底漆',(.338,.395,.408),.60,.22)
    blued = material('船体水线下深蓝灰色',(.084,.127,.155),.65,.19)
    sheeting = material('工场标线浅灰黄',(.64,.59,.39),.68)

    pier = [(-1.302,-1.373),(-.470,-1.373),(-.470,.229),(.282,.229),
            (.282,-1.373),(1.100,-1.373),(1.100,.964),(1.288,1.112),
            (1.288,1.438),(-1.266,1.438),(-1.302,1.203)]
    prism(harbor,'码头连地护岸和下缘',pier,0,.131,retaining)
    prism(harbor,'码头混凝土铺面',pier,.131,.156,concrete,asphalt)
    box(harbor,'干船坞内的混凝土坞底',(-.094,-.578,.014),(.754,1.616,.028),deck)
    for x in (-.472,.284):
        box(harbor,'上下阶梯式的干船坞墙压边',(x,-.574,.160),(.037,1.596,.015),concrete)
        box(harbor,'坞壁下层护栏',(x,-.570,.099),(.024,1.568,.010),retaining)
        for j in range(7):
            yy = -1.272+j*.226
            box(harbor,'坞墙混凝土竖向支撑',(x,yy,.089),(.051,.028,.111),concrete)
    for j in range(5):
        box(harbor,'干船坞尽端检修台阶',(-.088,.131+j*.021,.039+j*.014),
            (.227,.028,.023),concrete)
    for x in (-.756,.576):
        for shift in (-.041,.041):
            box(harbor,'龙门吊地面行走钢轨',(x+shift,-.519,.162),(.008,1.543,.009),truss)
        for i in range(11):
            box(harbor,'地面机械作业标识',(x-.11,-1.227+i*.127,.157),(.007,.051,.002),sheeting)
    for y in (-1.302,-1.079,-.804,-.530,-.254,.030,.329,.61,.859):
        box(harbor,'码头外缘浅石护舷端',(1.103,y,.104),(.018,.037,.071),truss)
        box(harbor,'带顶帽的系船柱',(1.079,y,.174),(.023,.022,.038),dark_steel,bevel=.002)
        box(harbor,'系船柱帽',(1.079,y,.196),(.029,.032,.010),dark_steel,bevel=.002)
    for x in (-1.241,-.994,-.728,.370,.583,.824,1.064):
        box(harbor,'坞口边缘防撞桩',(x,-1.375,.090),(.036,.019,.113),truss)

    assembly_hall(factories,'东部白色总装厂房',.543,.859,1.064,1.025,.397,
                  walls,white_roof,truss,window,door)
    assembly_hall(factories,'后部船段加工车间',-.602,.989,1.135,.776,.274,
                  walls,white_roof,truss,window,door)
    for x in (-.967,-.640):
        barrel_shed(factories,x,.226,.287,.703,walls,white_roof,truss,door)
    box(factories,'东侧附建低跨车间',(.797,-.795,.245),(.310,.492,.174),walls,bevel=.003)
    box(factories,'低跨车间白色平屋面',(.797,-.795,.337),(.322,.511,.016),white_roof,bevel=.003)
    box(factories,'低跨车间卷门',(.795,-1.045,.211),(.133,.007,.105),door)
    box(factories,'港旁小型厂务附房',(-1.110,-.532,.230),(.237,.253,.145),walls,bevel=.002)
    box(factories,'港旁附房深灰压边',(-1.110,-.532,.307),(.244,.260,.014),white_roof)
    for x in (-.735,-.657):
        box(factories,'小屋面换气箱',(x,.893,.450),(.050,.085,.024),truss)

    gantry(cranes,yellow,bright,dark_steel,window)
    jib(cranes,-1.081,-.925,(-.672,-1.278,1.269),.98,yellow,bright,dark_steel,window)
    jib(cranes,.925,-.262,(1.272,-.492,1.479),1.0,yellow,bright,dark_steel,window)
    jib(cranes,-1.149,.554,(-1.268,.080,1.170),.83,yellow,bright,dark_steel,window)
    ships(vessels,concrete,hull,blued,deck,truss,window)
    for x,y,surface in ((-.660,-1.114,walls),(-.652,-.914,truss),(-1.157,-1.171,door),
                        (-1.142,-.282,truss),(.431,-1.239,yellow),(.559,-1.243,door),
                        (.783,-1.160,window),(.898,.212,truss),(1.027,-.099,yellow)):
        box(vessels,'成组码放的船段零件和托盘',(x,y,.182),(.066,.120,.046),surface,bevel=.002)
        box(vessels,'托盘底座',(x,y,.160),(.071,.128,.007),dark_steel)

    model['建筑名称'] = '船坞工业复合体'
    model['规划建筑槽'] = '共享建筑槽'
    model['地图布置'] = '每座对应一个船坞模型'
    return model


def water_preview():
    water = material('摄影棚蓝灰色港面',(.049,.122,.183),.29,.19)
    nodes,links = water.node_tree.nodes,water.node_tree.links
    coords = nodes.new('ShaderNodeNewGeometry').outputs['Position']
    stretched = nodes.new('ShaderNodeVectorMath')
    stretched.operation = 'MULTIPLY'
    stretched.inputs[1].default_value = (18,50,2)
    links.new(coords,stretched.inputs[0])
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 1
    noise.inputs['Detail'].default_value = 1.4
    links.new(stretched.outputs[0],noise.inputs['Vector'])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = .245
    bump.inputs['Distance'].default_value = .0024
    links.new(noise.outputs['Fac'],bump.inputs['Height'])
    links.new(bump.outputs['Normal'],nodes.get('Principled BSDF').inputs['Normal'])
    ground = bpy.data.objects['预览地面']
    ground.data.materials[0] = water
    ground.location.z += .010


def build():
    renders = SOURCE/'renders'
    renders.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '船坞工业复合体｜模型预览'
    model = building(scene)
    camera = studio(scene)
    water_preview()
    scene.render.resolution_x,scene.render.resolution_y = 1240,1000
    scene.cycles.samples = 32
    metrics = dimensions(model,limits=(2.728,1.593,3.220))
    views = [
        ('01_临海斜视', (4.50,-7.4,4.10), 4.24, (0,0,.48)),
        ('02_船坞俯视', (-2.8,-4.8,8.00), 4.72, (0,0,.44)),
    ]
    set_view(camera,*views[0][1:])
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .002
                space.region_3d.view_location = Vector((0,0,.51))
                space.region_3d.view_distance = 7.5
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model, camera, metrics, SOURCE/'船坞工业复合体.blend')
    for name,location,scale,target in views:
        set_view(camera,location,scale,target)
        scene.render.filepath = str(renders/(name+'.png'))
        bpy.ops.render.render(write_still=True)
    (SOURCE/'model-validation.json').write_text(
        json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('DOCKYARD_MODEL',json.dumps(metrics),flush=True)


if __name__ == '__main__':
    build()
