"""Build the editable masonry rotunda and attached teaching wing."""

import json
import math
from pathlib import Path
import random
import sys

import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from civilian_industrial_complex_model import dimensions
from medical_complex_model import mesh_object, prism
from supercomputer_complex_model import (
    align_to_ground, box, collection, material, save_studio_model, set_view, studio,
)

SOURCE = TOOLS.parent / 'art_source' / 'basic_education_research_center'
CENTER = (-.219,-.035)


def point(center, r, angle):
    return center[0]+r*math.cos(angle), center[1]+r*math.sin(angle)


def radial_box(group,name,center,r,angle,z,size,surface):
    x,y = point(center,r,angle)
    ob = box(group,name,(x,y,z),size,surface)
    ob.rotation_euler.z = angle-math.pi/2
    return ob


def masonry():
    surface = material('暖灰褐色石砖及浅灰砂浆',(.316,.269,.217),.83)
    nodes,links = surface.node_tree.nodes,surface.node_tree.links
    brick = nodes.new('ShaderNodeTexBrick')
    brick.offset = .5
    brick.inputs['Scale'].default_value = 30
    brick.inputs['Brick Width'].default_value = .54
    brick.inputs['Row Height'].default_value = .295
    brick.inputs['Mortar Size'].default_value = .017
    brick.inputs['Mortar Smooth'].default_value = .018
    brick.inputs['Color1'].default_value = (.289,.245,.197,1)
    brick.inputs['Color2'].default_value = (.378,.330,.266,1)
    brick.inputs['Mortar'].default_value = (.255,.232,.191,1)
    links.new(nodes.new('ShaderNodeTexCoord').outputs['UV'],brick.inputs['Vector'])
    shader = nodes.get('Principled BSDF')
    links.new(brick.outputs['Color'],shader.inputs['Base Color'])
    bump = nodes.new('ShaderNodeBump')
    bump.invert = True
    bump.inputs['Distance'].default_value = .00085
    bump.inputs['Strength'].default_value = .27
    links.new(brick.outputs['Fac'],bump.inputs['Height'])
    links.new(bump.outputs['Normal'],shader.inputs['Normal'])
    return surface


def round_profile(group,name,center,profile,surface,segments=80,caps=True):
    """Revolve an ascending radius / height profile and unwrap its side faces."""
    n = segments
    ring_count = len(profile)
    vertices = [(*point(center,r,i*math.tau/n),z) for r,z in profile for i in range(n)]
    faces = [(j*n+i,j*n+(i+1)%n,(j+1)*n+(i+1)%n,(j+1)*n+i)
             for j in range(ring_count-1) for i in range(n)]
    if caps:
        faces += [tuple(reversed(range(n))),tuple(range((ring_count-1)*n,ring_count*n))]
    ob = mesh_object(group,name,vertices,faces,[surface])
    uv = ob.data.uv_layers.new(name='圆形墙面展开')
    pitch = math.tau*profile[0][0]/n
    for face in ob.data.polygons[:(ring_count-1)*n]:
        row,column = divmod(face.index,n)
        z1,z2 = profile[row][1],profile[row+1][1]
        face.use_smooth = True
        for loop,coord in zip(face.loop_indices,((column*pitch,z1),((column+1)*pitch,z1),
                                                 ((column+1)*pitch,z2),(column*pitch,z2))):
            uv.data[loop].uv = coord
    return ob


def ring(group,name,center,r,bottom,top,surface,segments=80):
    return round_profile(group,name,center,[(r,bottom),(r,top)],surface,segments)


def sector(group,name,a,b,inner,outer,z0,z1,surface):
    angles = [a+(b-a)*i/36 for i in range(37)]
    outline = [point(CENTER,outer,angle) for angle in angles]
    outline.extend(point(CENTER,inner,angle) for angle in reversed(angles))
    return prism(group,name,outline,z0,z1,surface)


def window(group,name,center,r,angle,z,w,h,stone,shade,glass):
    radial_box(group,name+' 石框',center,r,angle,z,(w+.013,.009,h+.012),stone)
    radial_box(group,name+' 深色凹口',center,r+.004,angle,z,(w,.005,h),shade)
    radial_box(group,name+' 窗玻璃',center,r+.007,angle,z,(w-.004,.002,h-.004),glass)
    radial_box(group,name+' 竖梃',center,r+.009,angle,z,(.0022,.0026,h),stone)
    for dy in (-.22,.17):
        radial_box(group,name+' 横梃',center,r+.009,angle,z+dy*h,(w,.0026,.0021),stone)
    radial_box(group,name+' 外挑窗台',center,r+.003,angle,z-h/2-.006,
               (w+.020,.014,.005),stone)


def arched_trim(group,name,center,r,angle,z,minor,major,surface):
    offset = Vector(point(center,r,angle))
    tangent = Vector((math.sin(angle),-math.cos(angle)))
    coords = []
    for i in range(17):
        t = math.pi*i/16
        for radius in (minor,major):
            xy = offset+tangent*(radius*math.cos(t))
            coords.append((xy.x,xy.y,z+radius*math.sin(t)))
    ob = mesh_object(group,name,coords,[(2*i,2*i+1,2*i+3,2*i+2) for i in range(16)],[surface])
    thickness = ob.modifiers.new('浅石雕拱的厚度','SOLIDIFY')
    thickness.thickness = .005


def entrance(group,center,r,angle,zbase,width,stone,accent,oak,glass,ornate):
    h = .087
    zz = zbase+h/2
    radial_box(group,'门洞侧框基座',center,r+.001,angle,zz,
               (width+.020,.015,h+.016),stone)
    radial_box(group,'暖棕双扇实木门',center,r+.011,angle,zz,
               (width,.007,h),oak)
    radial_box(group,'双扇木门分隔',center,r+.015,angle,zz,
               (.0018,.0029,h),accent)
    for dx in (-.22,.22):
        x,y = point(center,r+.015,angle)
        q = (x+dx*width*math.sin(angle),y-dx*width*math.cos(angle))
        radial_box(group,'门扇上部小玻璃',q,0,angle,zz+.023,(width*.35,.003,.020),glass)
    radial_box(group,'古典门楣',center,r+.006,angle,zz+h/2+.006,
               (width+.023,.018,.010),stone)
    if ornate:
        arched_trim(group,'门上浅石曲线山花',center,r+.013,angle,
                    zbase+h+.011,width*.50,width*.73,stone)


def column(group,center,base,stone,accent):
    box(group,'石柱方底座',(*center,base+.008),(.053,.053,.016),stone)
    round_profile(group,'石柱层叠柱础',center,
                  [(.025,base+.013),(.023,base+.025),(.020,base+.034)],stone,24)
    round_profile(group,'微微收分的石柱柱身',center,
                  [(.020,base+.032),(.019,.190),(.0168,.354)],stone,24)
    round_profile(group,'石柱柱头线脚',center,
                  [(.017,.350),(.022,.366),(.024,.378)],accent,24)
    box(group,'方形柱头顶板',(*center,.381),(.047,.048,.012),stone)
    for a in range(0,360,90):
        angle = math.radians(a)
        radial_box(group,'柱头石雕涡卷',center,.022,angle,.367,(.029,.007,.009),stone)


def drum_relief(group,angle,stone,accent,shadow):
    r = .427
    radial_box(group,'鼓座长方形石框',CENTER,r,angle,.472,(.058,.010,.052),stone)
    radial_box(group,'鼓座深色浮雕底',CENTER,r+.008,angle,.472,(.048,.004,.042),shadow)
    center = Vector(point(CENTER,r+.013,angle))
    tangent = Vector((math.sin(angle),-math.cos(angle)))
    for i in range(10):
        t = math.tau*i/10
        xy = center+tangent*(.0155*math.cos(t))
        ob = radial_box(group,'橄榄叶纹石浮雕',tuple(xy),0,angle,.472+.0145*math.sin(t),
                        (.007,.0038,.006),accent)
        ob.rotation_euler.rotate_axis('Y',t+math.pi/2)
    radial_box(group,'鼓座徽饰中心浅石',CENTER,r+.016,angle,.472,(.013,.0035,.015),stone)


def dome(group,green,seams,window_tint):
    profile = [( .422,.525),(.421,.544),(.401,.563),(.375,.586),
               (.342,.609),(.300,.631),(.254,.651),(.202,.666),
               (.146,.678),(.092,.684)]
    count = 80
    obs = round_profile(group,'铜绿浅穹顶',CENTER,profile,green[0],count)
    for mat in green[1:]:
        obs.data.materials.append(mat)
    rng = random.Random(82)
    panel_tone = [rng.randrange(len(green)) for i in range(count)]
    for face in obs.data.polygons[:count*(len(profile)-1)]:
        face.material_index = panel_tone[face.index%count]
    vertices,faces = [],[]
    for i in range(count):
        angle = i*math.tau/count
        index = len(vertices)
        for r,z in profile:
            vertices.extend([(*point(CENTER,r,angle-.0024),z+.0010),
                             (*point(CENTER,r,angle+.0024),z+.0010)])
        faces.extend((index+2*j,index+2*j+1,index+2*j+3,index+2*j+2)
                     for j in range(len(profile)-1))
    mesh_object(group,'穹顶细密放射形铜板立缝',vertices,faces,[seams])
    ring(group,'穹顶厚重的铜质底环',CENTER,.429,.514,.529,seams)
    ring(group,'顶端铜质八角采光冠座',CENTER,.101,.680,.693,seams,12)
    skylight = round_profile(group,'顶部低矮采光冠',CENTER,
                            [(.094,.692),(.071,.703),(.019,.721)],window_tint,12)
    skylight.data.materials.append(seams)
    for face in skylight.data.polygons[:-2]:
        face.material_index = int(face.index%3 == 1)
    ring(group,'采光冠顶盖',CENTER,.021,.719,.724,seams,12)


def wing(group,bricks,stone,base,roof,glass,oak,shade):
    box(group,'与主楼相连的两层教学侧翼',(.454,.355,.188),(.740,.385,.346),bricks)
    box(group,'教学翼砌石地脚',(.454,.355,.038),(.754,.399,.049),base)
    box(group,'教学翼层间浅石线脚',(.454,.355,.154),(.747,.395,.008),base)
    for z,edge,height in ((.344,.013,.014),(.360,.024,.017),(.373,.035,.011)):
        box(group,'教学翼水平檐带',(.454,.355,z),(.740+edge,.385+edge,height),stone)
    bx,by = .454,.355
    footprint = [(-.389,-.208),(.389,-.208),(.389,.208),(-.389,.208)]
    ridge = [(-.344,-.159),(.344,-.159),(.344,.159),(-.344,.159)]
    mesh_object(group,'侧翼低矮灰铜色屋面',
                [(bx+x,by+y,z) for poly,z in ((footprint,.377),(ridge,.424)) for x,y in poly],
                [(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7),(4,5,6,7),(3,2,1,0)],[roof])
    for x in (.156,.237,.318,.399,.480,.561,.657,.743):
        if x != .657:
            window(group,'教学翼底层长窗',(x,.159),0,-math.pi/2,.108,.038,.073,stone,shade,glass)
        window(group,'教学翼二层长窗',(x,.159),0,-math.pi/2,.260,.037,.066,stone,shade,glass)
        window(group,'教学翼背面长窗',(x,.551),0,math.pi/2,.252,.037,.067,stone,shade,glass)
    center = (.658,.146)
    entrance(group,center,0,-math.pi/2,.025,.063,stone,shade,oak,glass,True)
    for x in (.595,.721):
        box(group,'教学翼入口浅石壁柱',(x,.142,.152),(.020,.023,.232),stone)
        box(group,'壁柱足座',(x,.139,.048),(.026,.030,.021),base)
    box(group,'教学翼门廊横梁',(.658,.136,.272),(.158,.039,.023),stone)
    vertices = [(x,y,z) for y in (.116,.145) for x,z in
                ((.577,.278),(.739,.278),(.658,.326))]
    mesh_object(group,'侧翼主入口三角山花',vertices,
                [(0,1,2),(5,4,3),(0,3,4,1),(1,4,5,2),(2,5,3,0)],[stone])
    box(group,'侧翼入口浅踏步',(.658,.117,.031),(.164,.067,.022),base)
    box(group,'教学翼背角短砖烟囱',(.601,.493,.447),(.043,.045,.100),bricks)
    box(group,'短烟囱浅石顶边',(.601,.493,.499),(.050,.052,.011),stone)


def building(scene):
    model = collection(scene,'基础教育研究中心')
    masonry_group = collection(scene,'01｜圆形砖石主楼',model)
    porch = collection(scene,'02｜弧形柱廊与古典门窗',model)
    copper = collection(scene,'03｜铜绿穹顶与石雕鼓座',model)
    side_wing = collection(scene,'04｜教学侧翼',model)
    brick = masonry()
    stone = material('暖象牙色石灰岩柱身',(.643,.547,.414),.72)
    trim = material('淡暖色雕刻石材和檐带',(.717,.620,.469),.67)
    plinth = material('石灰岩墙脚座和踏步',(.468,.402,.322),.81)
    shadow = material('门窗内口深灰石材',(.120,.115,.100),.77)
    glass = material('蓝灰色木框窗玻璃',(.079,.147,.178),.29,.22)
    oak = material('古铜褐双开木门',(.248,.137,.063),.64,.07)
    copper_green = [material('铜绿金属屋面 %d'%i,rgb,.46,.31) for i,rgb in enumerate(
        ((.092,.263,.187),(.101,.279,.192),(.066,.217,.153),(.082,.240,.168),
         (.113,.282,.206),(.079,.247,.176)))]
    seam = material('铜板立缝与深绿压边',(.059,.176,.133),.48,.34)
    slate = material('教学翼低灰绿色金属屋面',(.170,.207,.189),.67,.19)
    ring(masonry_group,'圆形主楼基座',CENTER,.463,.014,.043,plinth)
    ring(masonry_group,'主楼圆形砖石外墙',CENTER,.425,.040,.424,brick)
    for r,z0,z1 in ((.440,.038,.050),(.436,.059,.070),(.433,.087,.095),(.429,.106,.114),
                    (.431,.140,.147),(.438,.337,.347),(.435,.355,.363)):
        ring(masonry_group,'主楼连续带状石材线脚',CENTER,r,z0,z1,plinth)
    for r,z0,z1,mat in ((.437,.421,.436,trim),(.429,.436,.508,brick),
                        (.437,.505,.515,stone),(.447,.513,.528,trim)):
        ring(copper,'圆形鼓座和厚石檐带',CENTER,r,z0,z1,mat)
    dome(copper,copper_green,seam,glass)

    boundaries = [-145,-55,35]
    for a,b in zip(boundaries,boundaries[1:]):
        lo,hi = math.radians(a),math.radians(b)
        for inner,outer,z0,z1,material_ in (
                (.411,.588,.015,.027,plinth),(.412,.576,.027,.038,trim),
                (.414,.554,.038,.048,stone),(.416,.554,.385,.409,stone),
                (.417,.561,.405,.422,plinth),(.417,.571,.421,.432,trim),
                (.417,.567,.431,.439,stone)):
            sector(porch,'弧形柱廊踏步和外挑石檐',lo,hi,inner,outer,z0,z1,material_)
        for i in range(6):
            theta = lo+(hi-lo)*(i+.5)/6
            column(porch,point(CENTER,.523,theta),.043,stone,trim)
        for i in range(5):
            theta = lo+(hi-lo)*(i+1)/6
            entrance(porch,CENTER,.428,theta,.045,.056,stone,shadow,oak,glass,1<=i<=3)
            window(porch,'柱廊内二层窗',CENTER,.427,theta,.234,.039,.073,stone,shadow,glass)
        for i in range(6):
            theta = lo+(hi-lo)*(i+.5)/6
            drum_relief(copper,theta,trim,stone,shadow)

    for a in boundaries:
        theta = math.radians(a)
        turret = point(CENTER,.466,theta)
        ring(masonry_group,'柱廊交接处的半圆凸窗塔',turret,.087,.026,.434,brick,48)
        for major,lo,hi,surface in (
                (.101,.017,.031,plinth),(.094,.031,.041,stone),(.092,.063,.075,plinth),
                (.092,.104,.117,plinth),(.094,.134,.142,trim),(.094,.374,.387,plinth),
                (.104,.412,.426,trim),(.102,.426,.437,stone),(.098,.437,.450,trim)):
            ring(masonry_group,'凸窗塔石材线脚',turret,major,lo,hi,surface,48)
        for z,w,h in ((.218,.050,.079),(.325,.040,.052)):
            window(porch,'凸窗塔木框窗',turret,.087,theta,z,w,h,trim,shadow,glass)
        for u in (-.085,.085):
            x,y = point(CENTER,.441,theta)
            corner = (x+u*math.sin(theta),y-u*math.cos(theta))
            radial_box(masonry_group,'凸窗塔相连的方壁柱',corner,0,theta,.225,
                       (.039,.106,.381),brick)
            for n in range(12):
                radial_box(porch,'方壁柱侧角石',corner,.055,theta,.056+n*.030,
                           (.044,.006,.018),plinth)
        radial_box(copper,'凸窗塔后方鼓座方形凸部',CENTER,.447,theta,.471,
                   (.228,.148,.076),brick)
        radial_box(copper,'方形凸部叠层石檐顶板',CENTER,.450,theta,.514,
                   (.248,.166,.015),trim)
        for u in (-.071,.071):
            x,y = point(CENTER,.523,theta)
            detail = (x+u*math.sin(theta),y-u*math.cos(theta))
            radial_box(copper,'上段浅石雕刻饰板',detail,0,theta,.474,(.023,.005,.044),stone)
    for a in (60,86,112,138,164,190):
        theta = math.radians(a)
        window(masonry_group,'主楼背侧长窗',CENTER,.424,theta,.247,.040,.086,stone,shadow,glass)
        window(masonry_group,'主楼背侧下层窗',CENTER,.426,theta,.111,.039,.059,stone,shadow,glass)
    wing(side_wing,brick,trim,plinth,slate,glass,oak,shadow)

    model['建筑名称'] = '基础教育研究中心'
    model['规划建筑槽'] = '共享建筑槽'
    model['地图布置'] = '每座对应一栋模型'
    return model


def build():
    renders = SOURCE/'renders'
    renders.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '基础教育研究中心｜模型预览'
    model = building(scene)
    align_to_ground(model)
    camera = studio(scene)
    scene.render.resolution_x,scene.render.resolution_y = 1200,920
    scene.cycles.samples = 32
    metrics = dimensions(model,limits=(1.76,2.05,1.32))
    views = [
        ('01_柱廊斜视',(-1.40,-7.30,2.09),2.10,(-.015,0,.315)),
        ('02_穹顶与侧翼俯视',(3.10,-5.0,4.18),2.14,(0,0,.308)),
    ]
    set_view(camera,*views[0][1:])
    for ob in camera.users_collection[0].objects:
        ob.hide_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .001
                space.region_3d.view_location = Vector((0,0,.31))
                space.region_3d.view_distance = 3.4
                space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
                space.shading.type = 'SOLID'
                space.shading.color_type = 'MATERIAL'
    save_studio_model(model, camera, metrics, SOURCE/'基础教育研究中心.blend')
    for name,location,scale,target in views:
        set_view(camera,location,scale,target)
        scene.render.filepath = str(renders/(name+'.png'))
        bpy.ops.render.render(write_still=True)
    (SOURCE/'model-validation.json').write_text(
        json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('BASIC_EDUCATION_MODEL',json.dumps(metrics),flush=True)


if __name__ == '__main__':
    build()
