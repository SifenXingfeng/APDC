"""Editable isolation-wall art from the user's CG; renders only, never installs."""
from pathlib import Path
import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'art_source/isolation_wall'
MODEL = SOURCE / 'APDC_isolation_wall.blend'
OUTPUT = Path('D:/Desktop/APDC 隔离墙模型预览')
SIZE = (1800, 1200)
PITCH = 44.0
bpy = None
COL = None
M = {}
FONT = None

VIEWS = [
    ('01_front_perspective', '01_正面斜视', '01_Assembly', (108, -155, 87), (0, 0, 25), 136),
    ('02_front_orthographic', '02_正面正视', '01_Assembly', (0, -190, 26), (0, 0, 26), 115),
    ('03_pillar_side', '03_柱体侧视', '02_Pillar_Asset', (100, -5, 28), (0, -1, 26), 88),
    ('04_rear_perspective', '04_背面斜视', '01_Assembly', (-100, 145, 78), (0, 0, 24), 137),
    ('05_roof_perspective', '05_顶部俯视', '01_Assembly', (75, -90, 155), (0, 0, 20), 136),
    ('06_separate_parts', '06_独立柱体与墙段', '04_Separate_Parts', (78, -145, 76), (0, 0, 24), 112),
    ('07_pillar_detail', '07_柱头与斜撑细节', '02_Pillar_Asset', (28, -48, 54), (0, -2, 39), 43),
    ('08_wall_detail', '08_墙段与顶部设施', '03_Wall_Asset', (37, -73, 56), (0, 0, 24), 78),
]


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', 'utf8')


def concrete(name, dark, light):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*light, 1)
    mat.use_nodes = True
    n, links = mat.node_tree.nodes, mat.node_tree.links
    bs = n.get('Principled BSDF')
    bs.inputs['Roughness'].default_value = .87
    geo = n.new('ShaderNodeNewGeometry')
    noise = n.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = .24
    noise.inputs['Detail'].default_value = 4
    links.new(geo.outputs['Position'], noise.inputs['Vector'])
    ramp = n.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = .18
    ramp.color_ramp.elements[0].color = (*dark, 1)
    ramp.color_ramp.elements[1].position = .85
    ramp.color_ramp.elements[1].color = (*light, 1)
    links.new(noise.outputs['Fac'], ramp.inputs[0])
    mapping = n.new('ShaderNodeVectorMath')
    mapping.operation = 'MULTIPLY'
    mapping.inputs[1].default_value = (1.2, 1.2, .025)
    links.new(geo.outputs['Position'], mapping.inputs[0])
    streaks = n.new('ShaderNodeTexNoise')
    streaks.inputs['Scale'].default_value = 2.8
    streaks.inputs['Detail'].default_value = 2.5
    links.new(mapping.outputs[0], streaks.inputs['Vector'])
    sr = n.new('ShaderNodeValToRGB')
    sr.color_ramp.elements[0].position = .25
    sr.color_ramp.elements[0].color = (.30, .32, .29, 1)
    sr.color_ramp.elements[1].position = .7
    sr.color_ramp.elements[1].color = (.94, .94, .89, 1)
    links.new(streaks.outputs['Fac'], sr.inputs[0])
    mix = n.new('ShaderNodeMixRGB')
    mix.blend_type = 'MULTIPLY'
    mix.inputs[0].default_value = .50
    links.new(ramp.outputs[0], mix.inputs[1])
    links.new(sr.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], bs.inputs['Base Color'])
    fine = n.new('ShaderNodeTexNoise')
    fine.inputs['Scale'].default_value = 12
    fine.inputs['Detail'].default_value = 2
    links.new(geo.outputs['Position'], fine.inputs['Vector'])
    bump = n.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = .22
    bump.inputs['Distance'].default_value = .045
    links.new(fine.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs[0], bs.inputs['Normal'])
    return mat


def simple(name, color, rough=.7, metallic=0, emission=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    bs = mat.node_tree.nodes.get('Principled BSDF')
    bs.inputs['Base Color'].default_value = (*color, 1)
    bs.inputs['Metallic'].default_value = metallic
    bs.inputs['Roughness'].default_value = rough
    if emission:
        bs.inputs['Emission Color'].default_value = (*color, 1)
        bs.inputs['Emission Strength'].default_value = emission
    return mat


def geometry(name, vertices, faces, material, bevel=.02):
    mesh = bpy.data.meshes.new(name + '_mesh')
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    ob = bpy.data.objects.new(name, mesh)
    COL.objects.link(ob)
    mesh.materials.append(material)
    if bevel:
        mod = ob.modifiers.new('Small_cast_and_plate_edge_bevel', 'BEVEL')
        mod.width, mod.segments = bevel, 2
        mod.harden_normals = True
        mod = ob.modifiers.new('Weighted_hard_surface_normals', 'WEIGHTED_NORMAL')
        mod.keep_sharp = True
    return ob


def box(name, loc, size, material, bevel=.025, rotation=None):
    x, y, z = (s / 2 for s in size)
    verts = [(-x,-y,-z),(x,-y,-z),(x,y,-z),(-x,y,-z),(-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)]
    ob = geometry(name, verts, [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)], material, bevel)
    ob.location = loc
    if rotation:
        ob.rotation_euler = rotation
    return ob


def prism(name, width, yz, material, bevel=.06, x=0):
    n = len(yz)
    verts = [(side, y, z) for side in (-width/2, width/2) for y,z in yz]
    faces = [tuple(reversed(range(n))), tuple(range(n, 2*n))]
    faces += [(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
    ob = geometry(name, verts, faces, material, bevel)
    ob.location.x = x
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(ob.data)
    bm.free()
    return ob


def cylinder(name, loc, radius, depth, material, rotation=None, sides=16):
    verts = [(radius*math.cos(2*math.pi*i/sides), radius*math.sin(2*math.pi*i/sides), z)
             for z in (-depth/2, depth/2) for i in range(sides)]
    faces = [tuple(reversed(range(sides))), tuple(range(sides, 2*sides))]
    faces += [(i,(i+1)%sides,(i+1)%sides+sides,i+sides) for i in range(sides)]
    ob = geometry(name, verts, faces, material, .012)
    ob.location = loc
    if rotation:
        ob.rotation_euler = rotation
    return ob


def beam(name, a, b, width, depth, material):
    from mathutils import Vector
    a, b = Vector(a), Vector(b)
    ob = box(name, (a+b)/2, (width, depth, (b-a).length), material, .025)
    ob.rotation_euler = (b-a).to_track_quat('Z', 'Y').to_euler()
    return ob


def rod(name, a, b, radius, material):
    from mathutils import Vector
    a, b = Vector(a), Vector(b)
    ob = cylinder(name, (a+b)/2, radius, (b-a).length, material)
    ob.rotation_euler = (b-a).to_track_quat('Z', 'Y').to_euler()
    return ob


def text(name, body, loc, size, material, rx=math.pi/2):
    curve = bpy.data.curves.new(name, 'FONT')
    curve.body, curve.size, curve.align_x = body, size, 'CENTER'
    curve.extrude = 0
    curve.font = FONT
    ob = bpy.data.objects.new(name, curve)
    COL.objects.link(ob)
    ob.location, ob.rotation_euler = loc, (rx, 0, 0)
    if hasattr(ob,'visible_shadow'):ob.visible_shadow=False
    curve.materials.append(material)
    return ob


def socket(name, loc):
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_type = 'ARROWS'
    ob.empty_display_size = 1.4
    ob.location = loc
    COL.objects.link(ob)


def crane(x):
    # Small orange maintenance manipulators visible along the CG roofline.
    y, z = .3, 43.05
    box('Roof_manipulator_mount', (x,y,z), (1.65,1.65,.38), M['steel'], .08)
    cylinder('Manipulator_slew_ring', (x,y,z+.45), .65, .55, M['steel'])
    beam('Orange_mast', (x,y,z+.45), (x+.45,y,z+2.7), .56, .75, M['orange'])
    cylinder('Manipulator_shoulder_pin', (x+.4,y,z+2.6), .44, 1.0, M['steel'], (math.pi/2,0,0))
    beam('Orange_upper_arm', (x+.4,y,z+2.8), (x+3.7,y,z+3.45), .43, .72, M['orange'])
    beam('Orange_forearm', (x+3.7,y,z+3.45), (x+6.0,y-.25,z+3.2), .32, .55, M['orange'])
    rod('Chrome_hydraulic_piston', (x+.4,y-.48,z+1.1), (x+3.1,y-.48,z+3.0), .11, M['chrome'])
    rod('Dark_hydraulic_sleeve', (x+.35,y-.48,z+1.0), (x+1.75,y-.48,z+2.03), .18, M['steel'])
    cylinder('Manipulator_elbow', (x+3.7,y,z+3.43), .30, .88, M['steel'], (math.pi/2,0,0))
    box('Manipulator_end_tool', (x+6.04,y-.25,z+2.95), (.65,.65,.72), M['steel'], .05)
    for dx in (-.22,.22):
        box('Tool_fork', (x+6.04+dx,y-.25,z+2.38), (.1,.35,.55), M['steel'], .02)


def pillar():
    global COL
    COL = bpy.data.collections.new('PILLAR_19_editable')
    profile = [(-3.2,0),(3.0,0),(3.0,47.0),(1.6,50.0),(-6.2,50.0),(-7.0,48.6),(-4.3,35),(-3.2,31)]
    prism('Massive_battered_pillar_core', 11.6, profile, M['pillar'], .13)
    box('Deep_foundation_plinth', (0,-2.8,.7), (13.5,16.2,1.4), M['concrete'], .20)
    prism('Forward_leaning_buttress',6.0,[(-10.4,1.25),(-3.0,1.25),(-3.0,32.7),(-4.1,32.7),(-9.2,4.5)],M['brace'],.11)
    prism('Overhanging_angular_pillar_cap',12.5,[(3.3,49),(1.7,51.4),(-6.5,51.4),(-7.8,49.85),(-7.65,48.65),(-6.8,49.0)],M['cap'],.11)
    face=[(-4.8,47.8),(4.8,47.8),(4.8,38.2),(3.4,35.4),(-3.4,35.4),(-4.8,38.2)]
    vertices=[(x,-4.3-(z-35)*2.7/13.6-.045,z) for x,z in face]
    geometry('Inset_dark_angular_head_panel',vertices,[tuple(range(6))],M['head'],0)
    for i in range(len(vertices)):
        beam('Head_panel_perimeter',vertices[i],vertices[(i+1)%len(vertices)],.10,.10,M['steel'])
    # Long dark ribs flank the central concrete face.
    for x in (-5.25,5.25):
        beam('Vertical_reinforcing_edge', (x,-3.37,2.0),(x,-3.37,31.0),.25,.34,M['steel'])
        for z in (5,11,17,23,29):
            box('Rib_connection_plate',(x,-3.62,z),(.7,.13,.72),M['steel'])
            for dz in (-.2,.2):
                cylinder('Exposed_anchor_bolt',(x,-3.72,z+dz),.095,.10,M['chrome'],(math.pi/2,0,0),12)
    for z in (5.5,10.5,15.5,20.5,25.5,30.0):
        y = -9.2 + (z-4.5) * 5.1/28.2
        box('Buttress_cast_segment_seam',(0,y-.035,z),(5.8,.055,.065),M['seam'],.0,(-math.atan(5.1/28.2),0,0))
    # Insets and fine slots directly under the forward-projecting forehead.
    box('Pillar_head_shadow_recess',(0,-7.05,48.35),(11.5,.13,.58),M['seam'])
    for x in [i*.32 for i in range(-17,18)]:
        box('Head_vent_fin',(x,-7.16,48.35),(.14,.24,.52),M['steel'],.01)
    angle=math.pi/2+math.atan(2.7/13.6)
    text('Sector_number','19',(0,-4.3-(40.6-35)*2.7/13.6-.05,40.6),4.6,M['paint'],angle)
    for x in (-1.8,1.8):
        box('Small_red_status_lamp_housing',(x,-4.40,31.2),(.42,.2,.9),M['steel'],.035)
        box('Small_red_status_lamp',(x,-4.54,31.2),(.21,.04,.56),M['red'],.015)
    box('Pillar_roof_warning_light',(0,1.0,51.75),(.3,.35,.4),M['red'],.04)
    # Rear service structures are inferred; the CG does not expose the rear.
    box('Rear_service_spine',(0,3.16,25),(1.6,.5,39),M['steel'],.07)
    for x in (-.76,.76):
        rod('Rear_ladder_rail',(x,3.8,3),(x,3.8,45),.065,M['steel'])
    for i in range(84):
        z=3+i*.5
        rod('Rear_ladder_rung',(-.76,3.8,z),(.76,3.8,z),.048,M['steel'])
    for z in (6,13,20,27,34,41):
        beam('Ladder_standoff',(-1.0,3.0,z),(-1.0,3.9,z),.1,.1,M['steel'])
        beam('Ladder_standoff',(1.0,3.0,z),(1.0,3.9,z),.1,.1,M['steel'])
    box('Rear_access_hatch_frame',(2.0,3.13,2.5),(1.8,.22,2.75),M['steel'],.04)
    box('Rear_access_hatch',(2.0,3.29,2.5),(1.5,.13,2.5),M['cap'],.03)
    socket('PILLAR_BASE_ORIGIN',(0,0,0))
    socket('WALL_LEFT_ATTACHMENT',(-5.8,0,0))
    socket('WALL_RIGHT_ATTACHMENT',(5.8,0,0))
    return COL


def wall():
    global COL
    COL=bpy.data.collections.new('WALL_SEGMENT_editable')
    box('Continuous_heavy_concrete_wall',(0,.1,20.8),(36.2,3.8,41.6),M['concrete'],.12)
    box('Wall_foundation_curb',(0,0,.65),(36.6,5.6,1.3),M['brace'],.12)
    # Separate cast panels, lower tall vertical panels and upper armour-like plates.
    for i in range(16):
        x=-16.875+i*2.25
        box('Lower_cast_panel',(x,-1.85,10.4),(2.17,.17,18.2),M['concrete'],.022)
        for z in (3.2,9.5,15.8):
            cylinder('Concrete_tie_recess',(x,-1.956,z),.055,.018,M['seam'],(math.pi/2,0,0),10)
    for z in (6.5,12.8):
        box('Lower_horizontal_cast_joint',(0,-1.948,z),(36.0,.018,.045),M['seam'],0)
    for i in range(8):
        x=-15.75+i*4.5
        box('Upper_concrete_facing',(x,-1.90,34.0),(4.38,.20,11.0),M['upper'],.035)
        for dx in (-1.9,1.9):
            for z in (29.0,38.9):
                cylinder('Upper_panel_fixing',(x+dx,-2.04,z),.07,.08,M['steel'],(math.pi/2,0,0),12)
    prism('Battered_wall_top_cornice',36.35,[(-2.0,36.8),(2.0,36.8),(2.0,43.0),(-3.3,43.0),(-3.95,41.4),(-2.7,37.5)],M['upper'],.07)
    for i in range(8):
        x=-15.75+i*4.5
        beam('Cornice_panel_division',(x,-3.97,41.3),(x,-2.75,37.7),.055,.04,M['seam'])
    box('Dark_recessed_service_gallery',(0,-1.97,25.5),(36.0,.17,5.0),M['seam'],.03)
    for z in (23.0,27.9):
        box('Gallery_horizontal_girder',(0,-2.28,z),(36.1,.52,.42),M['steel'],.045)
    for i in range(12):
        x=-16.5+i*3
        box('Gallery_vertical_rib',(x,-2.26,25.5),(.18,.42,4.6),M['steel'])
        if i%2==0:
            box('Gallery_service_box',(x+.9,-2.21,25.4),(1.15,.3,1.55),M['cap'],.035)
            for dz in (-.42,-.14,.14,.42):
                box('Vent_slit',(x+.9,-2.38,25.4+dz),(.89,.025,.045),M['seam'],0)
    for z in (24.2,26.4):
        rod('Horizontal_service_pipe',(-17.9,-2.42,z),(17.9,-2.42,z),.075,M['pipe'])
    box('Mid_wall_light_recess',(0,-2.04,19.95),(36.1,.22,.40),M['steel'],.025)
    box('Continuous_white_mid_wall_strip',(0,-2.18,19.95),(36.0,.05,.115),M['white'],.012)
    for i in range(8):
        x=-15.75+i*4.5
        box('Roof_light_recess',(x,-3.35,43.10),(4.25,.38,.25),M['steel'],.025)
        box('Roof_white_light_bar',(x,-3.58,43.13),(3.95,.055,.10),M['white'],.012)
    # Back face, access walkway, railing and roof mechanics.
    for i in range(9):
        x=-17.7+i*4.4
        box('Rear_concrete_rib',(x,2.15,20.7),(.35,.4,39.9),M['pillar'],.045)
    for z in (10.6,21.1,31.5):
        box('Rear_cast_joint',(0,2.025,z),(36,.05,.055),M['seam'],0)
    box('Rear_top_catwalk',(0,2.5,41.6),(36.1,2.0,.22),M['steel'],.035)
    for x in range(-18,19,3):
        rod('Catwalk_rail_post',(x,3.35,41.7),(x,3.35,43.0),.045,M['steel'])
    for z in (42.2,43.0):
        rod('Catwalk_long_rail',(-18,3.35,z),(18,3.35,z),.045,M['steel'])
    for x in (-13,-2,9):
        crane(x)
    text('Wall_sector_stencil','18',(2.1,-2.006,32.3),3.9,M['paint'])
    for x in (-14.5,14.5):
        box('Foundation_drain',(x,-2.86,.62),(1.1,.06,.3),M['seam'],.02)
    socket('LEFT_PILLAR_CENTRE',(-22,0,0))
    socket('RIGHT_PILLAR_CENTRE',(22,0,0))
    return COL


def variant(collection, number):
    result=bpy.data.collections.new(('WALL_' if collection.name.startswith('WALL') else 'PILLAR_')+number+'_assembly_variant')
    for ob in collection.objects:
        clone=ob.copy()
        if ob.type=='FONT' and ob.name.startswith(('Sector_number','Wall_sector_stencil')):
            clone.data=ob.data.copy()
            clone.data.body=number
        result.objects.link(clone)
    return result


def instance(collection, parent, name, x):
    ob=bpy.data.objects.new(name,None)
    ob.instance_type='COLLECTION'
    ob.instance_collection=collection
    ob.location.x=x
    parent.objects.link(ob)


def aim(ob, target):
    from mathutils import Vector
    ob.rotation_euler=(Vector(target)-ob.location).to_track_quat('-Z','Y').to_euler()


def configure(scene):
    scene.render.engine='CYCLES'
    scene.cycles.device='GPU'
    scene.cycles.samples=64
    scene.cycles.use_denoising=True
    scene.cycles.max_bounces=6
    scene.cycles.diffuse_bounces=3
    scene.cycles.glossy_bounces=3
    scene.cycles.sample_clamp_indirect=3
    scene.render.resolution_x,scene.render.resolution_y=SIZE
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGB'
    scene.render.image_settings.compression=25
    scene.view_settings.view_transform='AgX'
    scene.view_settings.look='AgX - Medium High Contrast'
    scene.unit_settings.system='METRIC'
    scene.world=bpy.data.worlds['Wall_Studio_World']
    scene['APDC_art_only']=True
    scene['game_runtime_installed']=False


def build():
    global COL,M,FONT
    for ob in list(bpy.data.objects):bpy.data.objects.remove(ob,do_unlink=True)
    original=list(bpy.data.scenes)
    world=bpy.data.worlds.new('Wall_Studio_World');world.use_nodes=True
    world.node_tree.nodes['Background'].inputs['Color'].default_value=(.72,.76,.80,1)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value=.38
    M={
        'concrete':concrete('Weathered_warm_grey_concrete',(.075,.085,.077),(.22,.23,.20)),
        'pillar':concrete('Dark_olive_pillar_concrete',(.020,.029,.024),(.075,.092,.073)),
        'brace':concrete('Pale_buttress_concrete',(.13,.14,.125),(.30,.31,.27)),
        'upper':concrete('Upper_battered_panels',(.055,.065,.057),(.16,.18,.155)),
        'cap':simple('Oxidised_dark_cover_plates',(.042,.050,.045),.77,.35),
        'head':concrete('Dark_green_recessed_head_panel',(.025,.038,.031),(.075,.092,.069)),
        'steel':simple('Dark_worn_structural_steel',(.045,.052,.051),.65,.65),
        'seam':simple('Deep_panel_joints',(.018,.021,.02),.95),
        'orange':concrete('Faded_ochre_orange_machinery',(.17,.060,.016),(.55,.265,.070)),
        'pipe':simple('Weathered_service_pipes',(.17,.16,.12),.7,.5),
        'chrome':simple('Muted_hydraulic_steel',(.32,.35,.34),.28,.8),
        'paint':concrete('Faded_off_white_sector_paint',(.18,.20,.175),(.40,.42,.36)),
        'white':simple('Warm_white_recessed_lighting',(.94,.95,.83),.5,0,2.0),
        'red':simple('Tiny_red_status_lights',(.65,.025,.012),.4,0,2.0),
    }
    for node in M['paint'].node_tree.nodes:
        if node.type=='BUMP':
            node.inputs['Distance'].default_value=.002
            node.inputs['Strength'].default_value=.1
    FONT=bpy.data.fonts.load('C:/Windows/Fonts/bahnschrift.ttf')
    pillar_col=pillar();wall_col=wall()
    cols=[pillar_col,variant(pillar_col,'18'),variant(pillar_col,'17')]
    assembly=bpy.data.scenes.new('01_Assembly')
    for x,col in zip((-PITCH,0,PITCH),cols):instance(col,assembly.collection,'Pillar_at_'+str(x),x)
    for x,col in zip((-PITCH/2,PITCH/2),(wall_col,variant(wall_col,'17'))):instance(col,assembly.collection,'Wall_bay_at_'+str(x),x)
    pillar_scene=bpy.data.scenes.new('02_Pillar_Asset');pillar_scene.collection.children.link(pillar_col)
    wall_scene=bpy.data.scenes.new('03_Wall_Asset');wall_scene.collection.children.link(wall_col)
    parts=bpy.data.scenes.new('04_Separate_Parts')
    instance(pillar_col,parts.collection,'Pillar_part',-28)
    instance(wall_col,parts.collection,'Wall_part',16)
    for scene in original:bpy.data.scenes.remove(scene)
    COL=bpy.data.collections.new('PREVIEW_STUDIO_not_part_of_assets')
    floor=simple('Studio_matte_floor',(.49,.515,.53),.86)
    ground=geometry('Studio_floor',[(-1500,-1500,0),(1500,-1500,0),(1500,1500,0),(-1500,1500,0)],[(0,1,2,3)],floor,0)
    ground.location.z=-.08
    for name,loc,energy,size in [('Key',(15,-65,105),460000,75),('Fill',(-85,-15,65),210000,80),('Rim',(25,65,95),400000,65)]:
        light=bpy.data.lights.new(name,'AREA');light.energy=energy;light.shape='DISK';light.size=size
        ob=bpy.data.objects.new(name,light);COL.objects.link(ob);ob.location=loc;aim(ob,(0,0,25))
    for scene in (assembly,pillar_scene,wall_scene,parts):
        scene.collection.children.link(COL);configure(scene)
    for key,label,scene_name,loc,target,scale in VIEWS:
        scene=bpy.data.scenes[scene_name]
        cam=bpy.data.cameras.new(key);cam.type='ORTHO';cam.ortho_scale=scale;cam.clip_end=1000
        ob=bpy.data.objects.new(key,cam);scene.collection.objects.link(ob);ob.location=loc;aim(ob,target)
        if scene.camera is None:scene.camera=ob
    reference=bpy.data.images.load(str(SOURCE/'reference.png'));reference.pack()
    reference.use_fake_user=True
    bpy.ops.file.pack_all()
    bpy.context.window.scene=assembly
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(MODEL))
    metadata={'game_installed':False,'reference':'reference.png','units':'metres, preview scale; not final game scale','front_direction':'-Y','wall_bay_pillar_centres':44,'pillar_height':51.4,'wall_crown_height':43,'wall_body_width':36.2,'pillar_collection':pillar_col.name,'wall_collection':wall_col.name,'scenes':[s.name for s in bpy.data.scenes],'views':[{ 'key':v[0],'label':v[1]} for v in VIEWS], 'asset_mesh_objects':{'pillar':sum(o.type=='MESH' for o in pillar_col.objects),'wall':sum(o.type=='MESH' for o in wall_col.objects)},'backside_design':'Structural completion inferred from CG; not directly visible in the reference.'}
    dump(SOURCE/'model-metadata.json',metadata)


def internal(stage, samples, selected=None):
    global bpy
    import bpy as api
    bpy=api
    prefs=bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type='OPTIX';prefs.get_devices()
    for device in prefs.devices:device.use=device.type=='OPTIX'
    if stage=='build':build()
    else:
        bpy.ops.wm.open_mainfile(filepath=str(MODEL))
        # An infinitely thin studio ground avoids a dark box-edge in level views.
        ground=bpy.data.objects['Studio_floor']
        ground.data.clear_geometry()
        ground.data.from_pydata([(-1500,-1500,0),(1500,-1500,0),(1500,1500,0),(-1500,1500,0)],[],[(0,1,2,3)])
        ground.data.update();ground.location=(0,0,-.08)
    (SOURCE/'renders').mkdir(exist_ok=True)
    views=VIEWS[:1] if stage=='build' else VIEWS
    if selected:views=[v for v in views if v[0] in selected]
    for key,label,scene_name,loc,target,scale in views:
        scene=bpy.data.scenes[scene_name]
        scene.camera=bpy.data.objects[key]
        scene.camera.location=loc
        scene.camera.data.ortho_scale=scale
        aim(scene.camera,target)
        scene.cycles.samples=samples
        scene.render.filepath=str(SOURCE/'renders'/f'{key}.png')
        bpy.ops.render.render(write_still=True,scene=scene.name)
        print('WALL_RENDER_DONE',key,flush=True)
    if stage=='render':
        seen=set()
        for key,label,scene_name,*_ in VIEWS:
            if scene_name not in seen:
                bpy.data.scenes[scene_name].camera=bpy.data.objects[key]
                seen.add(scene_name)
        bpy.context.window.scene=bpy.data.scenes['01_Assembly']
        bpy.context.preferences.filepaths.save_version=0
        bpy.ops.wm.save_as_mainfile(filepath=str(MODEL))
    resources={'fonts':{f.name:bool(getattr(f,'packed_file',None)) or f.filepath in ('','<builtin>') for f in bpy.data.fonts},
               'images':{im.name:im.source!='FILE' or bool(im.packed_file) for im in bpy.data.images}}
    assert all(resources['fonts'].values()) and all(resources['images'].values()),resources
    dump(SOURCE/'packed-resource-check.json',resources)


def deliver(output):
    from PIL import Image,ImageDraw,ImageFont
    output.mkdir(parents=True,exist_ok=True)
    shutil.copy2(MODEL,output/'隔离墙_可编辑模型.blend')
    for key,label,*_ in VIEWS:shutil.copy2(SOURCE/'renders'/f'{key}.png',output/f'{label}.png')
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',30)
    small=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',24)
    title=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',44)
    board=Image.new('RGB',(2400,1325),(235,238,238));draw=ImageDraw.Draw(board)
    draw.text((35,20),'隔离墙 · 柱体与墙段模型',font=title,fill=(29,38,38))
    draw.text((36,80),'依据参考CG左侧建模  |  独立柱体 + 可拼接墙段  |  未接入游戏',font=small,fill=(76,89,89))
    for i,(key,label,*_) in enumerate(VIEWS[:6]):
        im=Image.open(SOURCE/'renders'/f'{key}.png').convert('RGB').resize((780,520),Image.Resampling.LANCZOS)
        x=10+(i%3)*800;y=130+(i//3)*590
        board.paste(im,(x,y));draw.text((x+14,y+530),label[3:],font=font,fill=(41,53,53))
    board.save(output/'00_多视角总览.png')
    shutil.copy2(output/'00_多视角总览.png',SOURCE/'contact-sheet.png')
    note='柱体和墙体已分开建模，未实装到游戏。\n\n打开“隔离墙_可编辑模型.blend”后可切换场景：\n01_Assembly：三柱两段拼接展示；02_Pillar_Asset：可编辑柱体；03_Wall_Asset：可编辑墙段；04_Separate_Parts：分件展示。\n\n正面方向为-Y，Z向上。柱间标准距离44，墙体在柱内侧搭接；后续游戏缩放和模型简化另行适配。材质、字体和参考图均自包含。\n\nCG未清晰展示背面，背面梯子、检修结构及部分顶部细节属于合理补全，不作为原作未公开设计的断言。\n'
    (output/'说明.txt').write_text(note,'utf8')
    before=json.loads((SOURCE/'production-before-sha256.json').read_text('utf8'))
    assert all(hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==sha for rel,sha in before.items()),'Production content changed'
    verification={'art_only':True,'runtime_files_unchanged':len(before),'renders':len(VIEWS),'blend_self_contained':True,'source_sha256':hashlib.sha256(MODEL.read_bytes()).hexdigest(),'reference_sha256':hashlib.sha256((SOURCE/'reference.png').read_bytes()).hexdigest(),'images':{}}
    for key,label,*_ in VIEWS:
        with Image.open(output/f'{label}.png') as im:
            assert im.size==SIZE
            verification['images'][label]={'size':list(im.size),'sha256':hashlib.sha256((output/f'{label}.png').read_bytes()).hexdigest()}
    assert verification['source_sha256']==hashlib.sha256((output/'隔离墙_可编辑模型.blend').read_bytes()).hexdigest()
    dump(SOURCE/'validation.json',verification);dump(output/'验证记录.json',verification)
    print('WALL_ART_DELIVERED',str(output),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--stage',choices=('build','render','deliver','all'),default='all')
    p.add_argument('--samples',type=int,default=64)
    p.add_argument('--views',nargs='+',choices=[v[0] for v in VIEWS])
    p.add_argument('--output',type=Path,default=OUTPUT)
    p.add_argument('--internal',action='store_true')
    p.add_argument('--blender',type=Path,default=Path('D:/APDC_ArtTools/blender-4.2.23-windows-x64/blender.exe'))
    args=p.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv and '--internal' in sys.argv else None)
    if args.internal:
        internal(args.stage,args.samples,args.views);return
    stages=['build','render'] if args.stage=='all' else [args.stage]
    for stage in stages:
        if stage=='deliver':continue
        command=[str(args.blender),'--background','--factory-startup','--python-exit-code','1','--python',str(Path(__file__).resolve()),'--','--internal','--stage',stage,'--samples',str(args.samples)]
        if args.views:command+=['--views',*args.views]
        subprocess.run(command,check=True)
    if args.stage in ('all','deliver'):deliver(args.output)


if __name__=='__main__':main()
