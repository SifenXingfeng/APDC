"""Editable CG-based purification tower and real Blender renders; never installs."""
from pathlib import Path
import argparse,hashlib,json,math,random,shutil,subprocess,sys

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'art_source/purification_tower'
MODEL=SOURCE/'APDC_purification_tower.blend'
OUTPUT=Path('D:/Desktop/APDC 净化塔箱体与支架修订预览')
SPHERE_R=6.05
SPHERE_Y=.6
CRADLE_Y=SPHERE_Y+1.8
CRADLE_X=6.3
AUX_SHIFT_X=5.85
HOUSING_ORIGINAL_DEPTH=11.9
HOUSING_REAR_EXTENSION=4.0
HOUSING_DEPTH=HOUSING_ORIGINAL_DEPTH+HOUSING_REAR_EXTENSION
HOUSING_FRONT_Y=-HOUSING_ORIGINAL_DEPTH/2
HOUSING_REAR_Y=HOUSING_ORIGINAL_DEPTH/2+HOUSING_REAR_EXTENSION
HOUSING_AXIS_Y=(HOUSING_FRONT_Y+HOUSING_REAR_Y)/2
AUX_CENTER_Y=3.8+HOUSING_REAR_EXTENSION
AUX_SHIFT_Y=AUX_CENTER_Y-8.15
REAR_SUPPORT_Y=15.0
FRONT_SUPPORT_Y=2*HOUSING_AXIS_Y-REAR_SUPPORT_Y
FRONT_APEX_Z=16.2
FRONT_DECK_EDGE_Y=FRONT_SUPPORT_Y-1.2
FRONT_DECK_EXTENSION=-8.0-FRONT_DECK_EDGE_Y
GREY_BASE_Z=3.02
GREY_BASE_TOP_Z=22.0-SPHERE_R
GREY_REAR_FRONT_Y=SPHERE_Y+SPHERE_R+.25
SIZE=(1600,1800)
VIEWS=[
 ('01_front_three_quarter','01_正面斜视',(145,-95,49),(0,-1,33),61),
 ('02_front','02_正面正视',(0,-160,47),(0,0,33),61),
 ('03_side','03_侧面',(160,0,47),(0,-1,33),61),
 ('04_rear','04_背面斜视',(-100,135,76),(0,0,33),63),
 ('05_vessel_base_detail','05_球形舱与支架细节',(105,-65,36),(0,-6,15),44),
 ('06_upper_housing_detail','06_塔体管线细节',(100,-75,63),(0,-1,49),37),
]


def dump(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n','utf8')


def fit_camera(scene,camera,collection):
    from mathutils import Vector
    from bpy_extras.object_utils import world_to_camera_view
    scene.view_layers[0].update()
    points=[ob.matrix_world@Vector(p) for ob in collection.objects if ob.type in ('MESH','CURVE') for p in ob.bound_box]
    right=camera.rotation_euler.to_quaternion()@Vector((1,0,0))
    up=camera.rotation_euler.to_quaternion()@Vector((0,1,0))
    r=[p.dot(right) for p in points];u=[p.dot(up) for p in points]
    centre=right*((min(r)+max(r))/2-camera.location.dot(right))+up*((min(u)+max(u))/2-camera.location.dot(up))
    camera.location+=centre
    scene.view_layers[0].update()
    projected=[world_to_camera_view(scene,camera,p) for p in points]
    camera.data.ortho_scale*=max((max(p.x for p in projected)-min(p.x for p in projected))/.84,(max(p.y for p in projected)-min(p.y for p in projected))/.88)


def frame_camera(scene,camera,key,collection):
    # Keep the annotated side camera unless a later footprint needs more room.
    calibration=SOURCE/'annotated-side-camera.json'
    if key=='03_side' and calibration.exists():
        data=json.loads(calibration.read_text())
        camera.location=data['location'];camera.rotation_euler=data['rotation_euler']
        camera.data.ortho_scale=data['ortho_scale']
    elif key in [v[0] for v in VIEWS[:4]]:
        fit_camera(scene,camera,collection)


def build():
    import bpy
    from mathutils import Vector
    sys.path.insert(0,str(ROOT/'tools'))
    import isolation_wall_model as g
    for ob in list(bpy.data.objects):bpy.data.objects.remove(ob,do_unlink=True)
    g.bpy=bpy;g.COL=bpy.data.collections.new('PURIFICATION_TOWER_editable')
    scene=bpy.context.scene;scene.name='Purification_Tower_Preview';scene.collection.children.link(g.COL)
    box,beam,rod,cylinder=g.box,g.beam,g.rod,g.cylinder
    # Broad, worn plates and exposed dark framing follow the supplied CG.
    mat={
      'orange':g.concrete('CG_faded_burnt_orange',(.13,.028,.012),(.40,.115,.042)),
      'orange2':g.concrete('CG_copper_side_panels',(.11,.026,.012),(.34,.088,.028)),
      'steel':g.concrete('Worn_graphite_structural_steel',(.025,.030,.030),(.085,.098,.094)),
      'black':g.simple('Deep_recesses_and_pipe_rubber',(.012,.018,.018),.79,.15),
      'edge':g.simple('Exposed_weathered_steel_edges',(.17,.19,.18),.56,.65),
      'vessel':g.concrete('Pressure_vessel_off_white',(.29,.34,.32),(.64,.69,.65)),
      'grey':g.concrete('Light_grey_side_equipment',(.11,.13,.125),(.32,.35,.32)),
      'basegrey':g.concrete('CG_weathered_grey_box_support',(.115,.135,.132),(.255,.285,.27)),
      'basepanel':g.concrete('CG_inset_grey_support_panels',(.075,.092,.09),(.165,.195,.18)),
      'paint':g.concrete('Faded_white_cross_markings',(.27,.29,.255),(.66,.69,.61)),
      'yellow':g.simple('Muted_safety_ochre',(.48,.32,.065),.8,.1),
      'light':g.simple('Narrow_pale_green_status_strips',(.32,.63,.46),.5,0,.5),
      'red':g.simple('Small_red_obstruction_lights',(.55,.018,.009),.45,0,2.5),
      'lens':g.simple('Dark_teal_optical_glass',(.012,.055,.050),.23,.45),
    }
    for m in mat.values():
        for n in m.node_tree.nodes:
            if n.type=='BUMP':n.inputs['Distance'].default_value=.018;n.inputs['Strength'].default_value=.15
    mat['steel'].node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value=.65
    mat['steel'].node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value=.57
    for name in ('orange','orange2'):
        for n in mat[name].node_tree.nodes:
            if n.type=='MIX_RGB':n.inputs[0].default_value=.22
    steel,edge,black=mat['steel'],mat['edge'],mat['black']
    def sphere(name,loc,scale,material):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=64,ring_count=32,location=loc)
        ob=bpy.context.object;ob.name=name;ob.scale=scale
        for c in list(ob.users_collection):c.objects.unlink(ob)
        g.COL.objects.link(ob);ob.data.materials.append(material)
        for p in ob.data.polygons:p.use_smooth=True
        return ob
    def tube(name,points,radius,material):
        curve=bpy.data.curves.new(name,'CURVE');curve.dimensions='3D';curve.resolution_u=12
        curve.bevel_depth=radius;curve.bevel_resolution=2
        s=curve.splines.new('BEZIER');s.bezier_points.add(len(points)-1)
        for p,co in zip(s.bezier_points,points):p.co=co;p.handle_left_type='AUTO';p.handle_right_type='AUTO'
        ob=bpy.data.objects.new(name,curve);g.COL.objects.link(ob);curve.materials.append(material)
        return ob
    def torus(name,loc,major,minor,material,rotation=(0,0,0),scale=(1,1,1)):
        bpy.ops.mesh.primitive_torus_add(major_segments=64,minor_segments=10,location=loc,major_radius=major,minor_radius=minor,rotation=rotation)
        ob=bpy.context.object;ob.name=name;ob.scale=scale
        for c in list(ob.users_collection):c.objects.unlink(ob)
        g.COL.objects.link(ob);ob.data.materials.append(material)
        for p in ob.data.polygons:p.use_smooth=True
        return ob
    def bolts_front(name,x,z,width,height,y=-4.33,number=4):
        for xx in (-width/2+.18,width/2-.18):
            for zz in (-height/2+.18,height/2-.18):
                cylinder(name,(x+xx,y,z+zz),.065,.055,edge,(math.pi/2,0,0),sides=8)
    def ladder(name,x,y,z0,z1,width=.85):
        for dx in (-width/2,width/2):rod(name+'_rail',(x+dx,y,z0),(x+dx,y,z1),.065,edge)
        for i in range(int((z1-z0)/.44)+1):rod(name+'_rung',(x-width/2,y,z0+i*.44),(x+width/2,y,z0+i*.44),.045,edge)
    # Foundation, plinth feet and a raised industrial service deck.
    for x in (-8.4,8.4):
        for y in (-7.2,6.):
            box('Concrete_spread_footing',(x,y,.38),(4.0,4.2,.76),mat['grey'],.09)
            box('Steel_foot_plate',(x,y,.87),(3.8,4.,.25),steel,.035)
            box('Deck_load_bearing_pedestal',(x,y,1.48),(2.45,2.6,1.15),steel,.055)
            for dx in (-1.3,1.3):
                for dy in (-1.4,1.4):cylinder('Foundation_anchor_bolt',(x+dx,y+dy,1.08),.11,.25,edge,sides=8)
    for x in (-8.4,8.4):beam('Longitudinal_deck_I_beam',(x,-7.6,2.25),(x,7.6,2.25),.48,.68,steel)
    for y in (-7.0,-3.5,0,3.5,7.0):beam('Deck_cross_girder',(-10.5,y,2.4),(10.5,y,2.4),.52,.68,steel)
    box('Main_walkway_deck',(0,0,2.85),(22,16,.34),steel,.045)
    # Narrow open slots suggest metal grating without pretending solid walls.
    for y in (-7.3,7.3):
        for x in [i*.38 for i in range(-27,28)]:box('Deck_grating_rib',(x,y,3.08),(.065,1.1,.07),edge,.005)
    for x in (-10.85,10.85):box('Deck_yellow_edge',(x,0,3.08),(.08,15.8,.045),mat['yellow'],.005)
    for y in (-7.85,7.85):box('Deck_yellow_edge',(0,y,3.08),(21.6,.08,.045),mat['yellow'],.005)
    # Retain the rear pair; replace the old steep front legs with the CG wedge.
    for x in (-1,1):
        for y in (1,):
            low=(x*8.5,-7.2 if y<0 else 5.9,3.1);high=(x*CRADLE_X,CRADLE_Y,22.7)
            beam('Splayed_primary_trestle',low,high,.82,1.12,steel)
            beam('Trestle_outer_flange',(low[0]+x*.4,low[1],low[2]),(high[0]+x*.4,high[1],high[2]),.13,1.25,edge)
            if y>0:box('Support_head_joint',high,(1.5,1.5,.95),steel,.07)
    for sign in (1,):
        y=-7.2 if sign<0 else 5.9
        upper_y=CRADLE_Y
        def leg_point(z):
            t=(z-3.1)/(22.7-3.1)
            return 8.5+(CRADLE_X-8.5)*t,y+(upper_y-y)*t
        lx,ly=leg_point(5.0)
        beam('Front_back_lower_crossbeam',(-lx,ly,5.),(lx,ly,5.),.55,.7,steel)
        lx,ly=leg_point(4.2)
        beam('Front_back_diagonal_A',(-lx,ly,4.2),(CRADLE_X,upper_y,16.1),.42,.55,edge)
        beam('Front_back_diagonal_B',(lx,ly,4.2),(-CRADLE_X,upper_y,16.1),.42,.55,edge)
        mx,my=leg_point(12.2)
        beam('Intermediate_tie',(-mx,my,12.2),(mx,my,12.2),.35,.5,steel)
    for x in (-7.4,7.4):
        beam('Lateral_trestle_brace',(x,5.7,5),(x*.75,SPHERE_Y-2.4,15.5),.4,.5,steel)
    # The reference has long, low open triangular frames in front of the vessel.
    # Each upper chord runs from an extended toe to the lower vessel cradle.
    # Webs terminate on the chords themselves, leaving large readable openings.
    front_before=set(g.COL.objects)
    for sign in (-1,1):
        def truss_node(t,upper=False):
            return (sign*(8.5+(CRADLE_X-8.5)*t),
                    FRONT_SUPPORT_Y+(CRADLE_Y-FRONT_SUPPORT_Y)*t,
                    3.1+(FRONT_APEX_Z-3.1)*t if upper else 3.1)
        toe=truss_node(0);heel=truss_node(1);apex=truss_node(1,True)
        beam('Front_CG_raking_upper_chord',toe,apex,1.0,1.20,steel)
        beam('Front_CG_lower_chord',toe,heel,1.0,1.15,steel)
        beam('Front_CG_heel_upright',heel,apex,.95,1.15,steel)
        beam('Front_CG_cradle_load_post',apex,(sign*CRADLE_X,CRADLE_Y,22.7),.85,1.05,steel)
        for t in (.32,.66):
            beam('Front_CG_vertical_web',truss_node(t),truss_node(t,True),.44,.64,steel)
        beam('Front_CG_diagonal_web',truss_node(.32),truss_node(.66,True),.58,.78,edge)
        beam('Front_CG_diagonal_web',truss_node(.66,True),heel,.58,.78,edge)
        # The exposed front edge is a broad channel, rather than a thin pole.
        for dx in (-.45,.45):
            beam('Front_CG_upper_chord_flange',
                 (toe[0]+dx,toe[1],toe[2]),(apex[0]+dx,apex[1],apex[2]),.14,1.35,edge)
        box('Front_CG_cradle_seat',apex,(1.5,1.9,.65),steel,.07)
        for t in (.32,.66,1.0):
            node=truss_node(t,True)
            box('Front_CG_web_connection_plate',node,(1.25,1.45,.58),steel,.045)
        x=sign*8.5
        box('Front_CG_concrete_foot',(x,FRONT_SUPPORT_Y,.38),(4.0,4.6,.76),mat['grey'],.09)
        box('Front_CG_steel_foot_plate',(x,FRONT_SUPPORT_Y,.87),(3.8,4.1,.25),steel,.035)
        box('Front_CG_load_bearing_pedestal',(x,FRONT_SUPPORT_Y,1.48),(2.45,2.6,1.15),steel,.055)
        for dx in (-1.3,1.3):
            for dy in (-1.4,1.4):cylinder('Front_CG_foundation_anchor',(x+dx,FRONT_SUPPORT_Y+dy,1.08),.11,.25,edge,sides=8)
    beam('Front_CG_toe_crossmember',(-8.5,FRONT_SUPPORT_Y,3.1),(8.5,FRONT_SUPPORT_Y,3.1),.80,1.0,steel)
    # Extend the low foundation deck to carry the new forward frame feet.
    for x in (-8.4,8.4):
        beam('Front_CG_foundation_girder',(x,FRONT_DECK_EDGE_Y+.4,2.25),(x,-7.6,2.25),.65,.85,steel)
    for t in (.2,.65,.95):
        y=-8.0-FRONT_DECK_EXTENSION*t
        beam('Front_CG_deck_cross_girder',(-10.5,y,2.4),(10.5,y,2.4),.52,.68,steel)
    deck_y=(-8.0+FRONT_DECK_EDGE_Y)/2
    box('Front_CG_deck_extension',(0,deck_y,2.85),(22.,FRONT_DECK_EXTENSION,.34),steel,.045)
    for x in (-10.85,10.85):
        box('Front_CG_deck_edge',(x,deck_y,3.08),(.08,FRONT_DECK_EXTENSION-.2,.045),mat['yellow'],.005)
    box('Front_CG_deck_front_edge',(0,FRONT_DECK_EDGE_Y+.15,3.08),(21.6,.08,.045),mat['yellow'],.005)
    for ob in list(g.COL.objects):
        if ob.name.startswith('Deck_yellow_edge') and abs(ob.location.y+7.85)<.01:
            bpy.data.objects.remove(ob,do_unlink=True)
    front_objects=set(g.COL.objects)-front_before
    # The off-white lower sphere is a dominant, separate readable mass.
    vessel_before=set(g.COL.objects)
    sphere('Pressure_vessel_spherical_shell',(0,0,22.0),(SPHERE_R,SPHERE_R,SPHERE_R),mat['vessel'])
    for x in (-CRADLE_X,CRADLE_X):
        box('Sphere_armoured_side_cradle',(x,1.8,22),(1.0,1.8,12.4),steel,.13)
        for z in (17,20,23,26):box('Cradle_cross_strap',(x,.8,z),(1.25,.55,.35),edge,.03)
    for z in (17.4,26.5):
        r=math.sqrt(SPHERE_R**2-(z-22)**2)+.08
        torus('Vessel_circumferential_clamp',(0,0,z),r,.12,steel)
    cylinder('Vessel_top_throat',(0,0,29.1),2.7,3.5,steel,sides=32)
    torus('Top_throat_flange',(0,0,28.2),2.8,.18,edge)
    cylinder('Vessel_bottom_outlet',(0,0,14.9),1.8,2.2,steel,sides=32)
    torus('Lower_outlet_bolted_flange',(0,0,14.25),1.95,.17,edge)
    # A restrained circular access port; the CG remains mostly unbroken pale metal.
    cylinder('Vessel_front_inspection_cover',(0,-(SPHERE_R-.08),22),1.18,.18,mat['vessel'],(math.pi/2,0,0),32)
    torus('Inspection_port_rim',(0,-(SPHERE_R+.06),22),1.15,.07,edge,(math.pi/2,0,0))
    for a in range(0,360,45):
        angle=math.radians(a);cylinder('Vessel_port_bolt',(1.02*math.cos(angle),-(SPHERE_R+.16),22+1.02*math.sin(angle)),.065,.07,steel,(math.pi/2,0,0),8)
    vessel_objects=set(g.COL.objects)-vessel_before
    # Tall orange cabinet: dark core, individually editable front and side plates.
    upper_before=set(g.COL.objects)
    box('Upper_tower_structural_core',(0,0,47.5),(11.9,7.4,35.5),steel,.16)
    for x in (-5.9,5.9):
        box('Continuous_corner_upright',(x,-3.75,47.5),(.42,.42,36.5),edge,.035)
        box('Orange_corner_armour',(x+.18,-3.98,47.5),(.40,.28,36.2),mat['orange'],.055)
    # Main broad face to the right of the recessed service spine.
    for z,h in ((57.5,15.3),(46.2,6.5),(37.4,10.2)):
        box('Large_burnt_orange_face_panel',(0,-3.94,z),(11.0,.28,h),mat['orange'],.06)
        bolts_front('Face_panel_fastener',0,z,11.0,h)
    for z in (31.3,35.5,42.0,49.5,65.25):box('Face_horizontal_join',(0,-4.12,z),(11.2,.08,.13),black,.01)
    # Recessed left vertical run with bright muted strips and hard rectangular ribs.
    box('Tall_dark_service_channel',(-4.45,-4.03,47.6),(2.2,.38,35.9),black,.045)
    for x in (-5.32,-3.55):box('Orange_service_channel_frame',(x,-4.32,47.6),(.17,.3,35.6),mat['orange'],.025)
    for x in (-4.88,-4.48,-4.08):
        box('Vertical_service_spine', (x,-4.36,49.1),(.15,.13,30.7),edge,.015)
        for z,h in ((58.9,8.8),(42.8,10.4)):
            box('Pale_green_recessed_strip',(x,-4.445,z),(.085,.025,h),mat['light'],.008)
    for z in (34.4,39.0,45.8,51.2,63.0):box('Spine_cross_bracket',(-4.43,-4.54,z),(2.55,.35,.22),steel,.025)
    # Cross-shaped white markings are visible in the original CG.
    for x in (-3.75,-1.25,1.25,3.75):
        beam('White_cross_marking',(x-.65,-4.15,47.1),(x+.65,-4.15,50.0),.14,.018,mat['paint'])
        beam('White_cross_marking',(x+.65,-4.15,47.1),(x-.65,-4.15,50.0),.14,.018,mat['paint'])
    box('Upper_optical_recess',(2.9,-4.17,60.5),(.88,.16,1.18),black,.07)
    box('Optical_dark_glass',(2.9,-4.28,60.5),(.54,.07,.76),mat['lens'],.04)
    for x,z in ((-.6,38.2),(3.5,34.7)):
        box('Inset_service_hatch',(x,-4.17,z),(2.15,.18,2.8),mat['orange2'],.05)
        bolts_front('Hatch_corner_bolt',x,z,2.15,2.8,y=-4.31)
        rod('Hatch_handle',(x+.6,-4.36,z-.24),(x+.6,-4.36,z+.24),.065,edge)
    # Orange side casing, seams and inset access equipment.
    for x in (-6.08,6.08):
        for z,h in ((56.8,15.5),(43.0,11.4),(32.9,7.9)):
            box('Side_orange_armour_plate',(x,.2,z),(.24,7.7,h),mat['orange2'] if x<0 else mat['orange'],.05)
        for z in (36.8,49.0,64.7):box('Side_steel_seam',(x*1.015,.2,z),(.12,7.6,.12),black,.01)
    box('Top_overhanging_cap',(0,0,65.8),(13.2,8.7,.65),steel,.09)
    box('Cap_orange_lip',(0,-4.5,65.58),(13.35,.35,.45),mat['orange'],.04)
    for x in (-5.5,5.5):
        cylinder('Roof_red_beacon_base',(x,-3.0,66.3),.20,.22,steel)
        cylinder('Roof_red_beacon',(x,-3.0,66.58),.12,.38,mat['red'])
    # External elbows and service conduits, shaped as actual tubes.
    tube('Large_left_service_pipe',[(-6.4,-1.3,58),(-6.9,-1.3,57.5),(-6.9,-1.3,44),(-7.4,-1.3,43.5),(-7.4,-1.3,34.8),(-5.6,-1.3,33.8)],.26,edge)
    tube('Lower_front_dogleg',[(-2.65,-4.4,43),(-2.65,-4.7,40),(-1.7,-4.7,39.6),(-1.7,-4.7,33),(0,-4.7,32.4)],.20,steel)
    for z in (36.0,43.2,51.0,57.0):box('Pipe_clamp',(-6.9,-1.3,z),(.78,.83,.18),steel,.03)
    for x in (-2.5,-1.7,1.7,2.5):
        tube('Sphere_rear_feed_hose',[(x,2.2,32),(x,3.9,29),(x*1.5,4.7,24),(x*1.5,4.7,16),(x*.7,2.1,12.4)],.22,black)
    # Side equipment spine: grey vented head above six circular cartridge ends.
    box('Right_auxiliary_column',(8.15,.15,43.0),(2.8,3.0,24.0),steel,.1)
    for z in (33,39,45,51):beam('Auxiliary_standoff',(5.9,0,z),(8.1,0,z),.55,.6,steel)
    g.prism('Grey_vented_auxiliary_head',3.2,[(-1.8,51.5),(1.5,51.5),(1.1,58.0),(-.9,58.8),(-1.8,55.0)],mat['grey'],.07,x=8.15)
    for x in (7.05,7.6,8.15,8.7,9.25):box('Head_vertical_vent',(x,-1.85,55.2),(.21,.09,3.0),black,.015)
    for x in (7.45,8.85):
        for z in (38.1,40.55,43.0):
            cylinder('Auxiliary_filter_canister',(x,-1.1,z),.59,2.1,steel,(math.pi/2,0,0),24)
            cylinder('Pale_round_cartridge_end',(x,-2.2,z),.49,.10,mat['vessel'],(math.pi/2,0,0),24)
    for z in (34.7,46.3,50.5):box('Auxiliary_tie_plate',(8.15,-1.65,z),(3.1,.4,.32),edge,.025)
    tube('Auxiliary_return_pipe',[(9.85,1.,49),(10.45,1.,48.5),(10.45,1.,32.6),(7.4,1.,30.4),(5.8,1.,26)],.22,edge)
    # Side maintenance landing at the lower housing and a continuous rear ladder.
    box('Side_inspection_landing',(-7.9,-1.4,36.4),(3.8,4.7,.25),steel,.04)
    for y in (-3.5,.7):
        rod('Landing_rail',(-9.5,y,37.7),(-6.2,y,37.7),.075,edge)
        for x in (-9.5,-7.9,-6.3):rod('Landing_rail_post',(x,y,36.5),(x,y,37.7),.07,edge)
    beam('Landing_lower_brace',(-9.3,-.3,36.2),(-6.1,-.3,32.8),.20,.23,steel)
    ladder('Rear_maintenance_ladder',-3.7,4.55,29.0,65.3)
    for z in (31,38,45,52,59,64):
        for x in (-4.15,-3.25):rod('Ladder_spacer',(x,3.8,z),(x,4.55,z),.06,steel)
    # Rear structural completion is deliberately restrained where the CG is occluded.
    for z in (32.7,41.5,50.3,59.1):
        box('Rear_service_panel',(1.6,3.9,z),(6.8,.22,7.9),mat['orange2'],.05)
        for i in range(7):box('Rear_cooling_louvre',(1.6,4.09,z-2.3+i*.65),(5.1,.18,.16),steel,.02)
    for x in (-5.8,5.8):box('Rear_attachment_spine',(x,4.1,47),(.45,.6,35),steel,.04)
    for z in (31.2,45.6,62.4):
        for x in (-5.0,5.0):box('Rear_wall_attachment_lug',(x,5.1,z),(1.6,2.4,1.2),steel,.07)
    upper_objects=set(g.COL.objects)-upper_before
    # The CG has a box pedestal below the vessel and a taller box behind it.
    # Their weathered panel skin belongs to the tower, not to the open trestle.
    height=GREY_BASE_TOP_Z-GREY_BASE_Z
    box('Grey_full_footprint_lower_box',(0,HOUSING_AXIS_Y,(GREY_BASE_Z+GREY_BASE_TOP_Z)/2),
        (7.4,HOUSING_DEPTH,height),mat['basegrey'],.065)
    rear_depth=HOUSING_REAR_Y-GREY_REAR_FRONT_Y
    rear_y=(HOUSING_REAR_Y+GREY_REAR_FRONT_Y)/2
    box('Grey_vessel_background_box',(0,rear_y,(GREY_BASE_TOP_Z+29.75)/2),
        (7.4,rear_depth,29.75-GREY_BASE_TOP_Z),mat['basegrey'],.065)
    for z in (3.35,GREY_BASE_TOP_Z-.2):
        box('Grey_lower_box_horizontal_frame',(0,HOUSING_AXIS_Y,z),(7.65,HOUSING_DEPTH+.20,.4),steel,.035)
    # Large inset panels, broad edge uprights and restrained conduit details.
    for x in (-3.76,3.76):
        for y in (HOUSING_FRONT_Y+.65,HOUSING_AXIS_Y,HOUSING_REAR_Y-.65):
            box('Grey_lower_box_side_upright',(x,y,9.5),(.16,.28,11.6),edge,.025)
        for ya,yb in ((HOUSING_FRONT_Y+.9,HOUSING_AXIS_Y-.3),(HOUSING_AXIS_Y+.3,HOUSING_REAR_Y-.9)):
            box('Grey_lower_box_inset_panel',(x,(ya+yb)/2,9.4),(.055,yb-ya,10.2),mat['basepanel'],.025)
        box('Grey_rear_box_inset_panel',(x,rear_y,22.65),(.055,rear_depth-.65,11.8),mat['basepanel'],.025)
        for y in (GREY_REAR_FRONT_Y+.15,HOUSING_REAR_Y-.15):
            box('Grey_rear_box_corner_upright',(x,y,22.85),(.20,.28,13.1),edge,.025)
        for z in (17.0,23.0,29.3):
            box('Grey_rear_box_transverse_band',(x,rear_y,z),(.16,rear_depth,.32),steel,.025)
        tube('Grey_rear_box_side_conduit',[(x*1.035,HOUSING_REAR_Y-.5,28.4),
             (x*1.075,HOUSING_REAR_Y-.65,26.7),(x*1.075,HOUSING_REAR_Y-.65,18.0),
             (x*1.035,HOUSING_REAR_Y-.5,16.3)],.12,edge)
    front_y=HOUSING_FRONT_Y-.06
    box('Grey_lower_box_front_inset',(0,front_y,9.0),(5.9,.08,9.8),mat['basepanel'],.03)
    for x in (-3.05,3.05):box('Grey_lower_box_front_rail',(x,front_y-.1,9.55),(.24,.2,11.4),edge,.025)
    for z in (4.0,13.5):box('Grey_lower_box_front_band',(0,front_y-.15,z),(6.2,.23,.30),steel,.025)
    box('Grey_lower_box_panel_divider',(0,front_y-.1,9.0),(.12,.14,9.4),steel,.015)
    for x in (-2.8,2.8):
        for z in (4.8,12.8):cylinder('Grey_lower_box_panel_fastener',(x,front_y-.18,z),.075,.07,edge,(math.pi/2,0,0),8)
    ladder('Lower_access_ladder',-3.2,HOUSING_FRONT_Y-.45,3.2,16.8,1.05)
    box('Forward_ladder_foot_bridge',(-3.2,HOUSING_FRONT_Y-.45,3.03),(1.6,1.3,.15),steel,.025)
    # Short steps onto the front deck, keeping the full tower readable in isolation.
    for i in range(7):box('Deck_access_stair',(-8.,-11.0+i*.48,.27+i*.43),(2.3,.56,.16),edge,.025)
    for x in (-9.3,-6.7):
        rod('Stair_sloped_handrail',(x,-11.1,1.8),(x,-7.8,4.45),.065,steel)
        rod('Stair_rail_post',(x,-11.1,.4),(x,-11.1,1.8),.065,steel)
    for ob in g.COL.objects:
        if ob.name.startswith(('Deck_access_stair','Stair_sloped_handrail','Stair_rail_post')):
            ob.location.y-=FRONT_DECK_EXTENSION
    # Subtle scuffs on orange panels, arranged deterministically instead of labels.
    chips_before=set(g.COL.objects)
    rng=random.Random(24)
    for i in range(74):
        x=rng.uniform(-2.7,5.1);z=rng.uniform(31.3,64.8)
        if 46.5<z<50.6:continue
        box('Chipped_paint_edge',(x,-4.112,z),(rng.uniform(.07,.42),.015,rng.uniform(.018,.06)),edge,.002)
    upper_objects.update(set(g.COL.objects)-chips_before)
    # CG refinement: the service face is narrow; the X-marked broad face is its side.
    # Rotate the housing only. Vessel, foundation and trestle retain a -Y front.
    from mathutils import Matrix
    bpy.context.view_layer.update()
    turn=Matrix.Rotation(math.pi/2,4,'Z')
    discarded={'Top_overhanging_cap','Cap_orange_lip','Roof_red_beacon_base','Roof_red_beacon','Auxiliary_return_pipe','Auxiliary_standoff',
               'Tall_dark_service_channel','Orange_service_channel_frame','Vertical_service_spine','Pale_green_recessed_strip','Spine_cross_bracket'}
    exempt={'Right_auxiliary_column','Auxiliary_standoff','Grey_vented_auxiliary_head','Head_vertical_vent','Auxiliary_filter_canister','Pale_round_cartridge_end','Auxiliary_tie_plate'}
    def roof_underside(y):return 64.4-y*(4.0/13.2)
    for ob in list(upper_objects):
        name=ob.name.split('.')[0]
        if name in discarded:
            upper_objects.remove(ob);bpy.data.objects.remove(ob,do_unlink=True);continue
        if name=='Sphere_rear_feed_hose':
            upper_objects.remove(ob);bpy.data.objects.remove(ob,do_unlink=True);continue
        ob.matrix_world=turn@ob.matrix_world
        if name in exempt:
            ob.location.x+=AUX_SHIFT_X
            ob.location.y+=AUX_SHIFT_Y
    bpy.context.view_layer.update()
    for ob in upper_objects:
        if ob.name.split('.')[0] in exempt:continue
        inverse=ob.matrix_world.inverted()
        def shape(co):
            p=ob.matrix_world@co
            # Preserve the orange panel's front edge as well as the vessel.
            if p.y>-5.5:
                p.y=-5.5+(p.y+5.5)*(HOUSING_REAR_Y+5.5)/(HOUSING_ORIGINAL_DEPTH/2+5.5)
            weight=min(1,max(0,(p.z-52.0)/(65.25-52.0)))
            p.z+=weight*(roof_underside(p.y)-65.25)
            return inverse@p
        if ob.type=='MESH':
            for vertex in ob.data.vertices:vertex.co=shape(vertex.co)
            ob.data.update()
        elif ob.type=='CURVE':
            for spline in ob.data.splines:
                for p in spline.bezier_points:p.co=shape(p.co)
    # Slope is real geometry from front (-Y, high) to rear (+Y, low).
    roof_rear=6.6+HOUSING_REAR_EXTENSION
    roof_rear_low=roof_underside(roof_rear)
    g.prism('Sloped_roof_structural_cap',9.3,[(-6.6,66.4),(roof_rear,roof_rear_low),(roof_rear,roof_rear_low+.65),(-6.6,67.05)],steel,.07)
    for y0,y1 in ((-6.5,-2.4),(-2.25,2.1),(2.25,6.5)):
        y0=-6.5+(y0+6.5)*(13.0+HOUSING_REAR_EXTENSION)/13.0
        y1=-6.5+(y1+6.5)*(13.0+HOUSING_REAR_EXTENSION)/13.0
        g.prism('Individual_sloped_roof_plate',9.05,[(y0,roof_underside(y0)+.65),(y1,roof_underside(y1)+.65),(y1,roof_underside(y1)+.82),(y0,roof_underside(y0)+.82)],steel,.035)
    box('High_front_orange_roof_lip',(0,-6.73,66.63),(9.05,.30,.43),mat['orange'],.035)
    for x in (-4.73,4.73):
        g.prism('Angled_orange_roof_side_edge',.22,[(-6.6,66.23),(roof_rear,roof_rear_low-.17),(roof_rear,roof_rear_low+.20),(-6.6,66.60)],mat['orange2'],.025,x=x)
    for x in (-3.0,3.0):
        y=-5.9;z=roof_underside(y)+.85
        cylinder('Refined_roof_beacon_base',(x,y,z),.20,.20,steel)
        cylinder('Refined_roof_red_beacon',(x,y,z+.25),.12,.33,mat['red'])
    # CG's recessed, stepped narrow front wraps into the broad side's corner spine.
    box('Narrow_front_dark_recess',(0,-6.27,47.8),(5.9,.19,36.0),black,.045)
    for x in (-3.05,3.05):box('Narrow_front_orange_rail',(x,-6.4,47.7),(.28,.3,36.0),mat['orange'],.035)
    for z,height in ((58.3,12.5),(43.8,10.8),(33.5,5.9)):
        box('Narrow_front_equipment_panel',(0,-6.42,z),(4.9,.16,height),steel,.045)
        for x in (-1.6,-.55,.55,1.6):
            box('Front_recessed_vertical_equipment',(x,-6.56,z),(.24,.13,height-.75),edge,.018)
    for x in (-1.12,1.12):
        for z,height in ((58.2,11.0),(44.0,6.8)):
            box('Front_faint_green_indicator',(x,-6.65,z),(.10,.028,height),mat['light'],.008)
    for z in (31.0,38.2,50.3,65.5):box('Stepped_front_transverse_collar',(0,-6.71,z),(6.65,.60,.42),steel,.05)
    for x in (-3.0,):
        tube('Front_elbow_conduit',[(x,-6.6,51.8),(x,-7.05,50.9),(x,-7.05,48.5),(x*.8,-7.05,47.8),(x*.8,-6.8,40.2)],.16,mat['orange2'])
    # Keep the complete spherical assembly aligned, including neck and outlet.
    for ob in vessel_objects:
        ob.location.y+=SPHERE_Y
        name=ob.name.split('.')[0]
        if name in {'Vessel_front_inspection_cover','Inspection_port_rim','Vessel_port_bolt'}:
            ob.location.y=SPHERE_Y-ob.location.y+SPHERE_Y
            ob.rotation_euler.x=-math.pi/2
            if name=='Vessel_front_inspection_cover':ob.name='Vessel_rear_inspection_cover'
    for x in (-CRADLE_X,CRADLE_X):
        beam('Forward_vessel_upper_saddle',(x,CRADLE_Y,28.0),(math.copysign(3.4,x),CRADLE_Y,30.2),.45,.65,steel)
        beam('Offset_cradle_rear_tie',(x,CRADLE_Y,23.7),(math.copysign(3.1,x),2.0,29.8),.43,.63,steel)
    for x in (-2.5,-1.7,1.7,2.5):
        rear_surface=SPHERE_Y+math.sqrt(SPHERE_R**2-(x*1.5)**2-2**2)
        tube('Refined_vessel_rear_feed',[(x,3.6,31.5),(x,SPHERE_Y+5.2,28.7),(x*1.5,rear_surface+.35,24),(x*1.5,SPHERE_Y+2.6,16),(x*.7,2.1,12.4)],.22,black)
    cylinder('Vessel_feed_header',(0,2.1,12.4),.30,4.35,steel,(0,math.pi/2,0),24)
    tube('Header_outlet_connection',[(0,2.1,12.4),(0,1.4,12.8),(0,SPHERE_Y,13.8)],.25,steel)
    for z in (33,39,45,51):
        beam('Side_mounted_equipment_bracket',(4.05,AUX_CENTER_Y,z),(5.7,AUX_CENTER_Y,z),.55,.60,steel)
    for z in (33,51):box('Equipment_side_mounting_plate',(4.13,AUX_CENTER_Y,z),(.20,3.3,1.25),steel,.035)
    return_y=SPHERE_Y+math.sqrt(SPHERE_R**2-2**2-4**2)
    tube('Side_equipment_return_pipe',[(7.05,5.35+HOUSING_REAR_EXTENSION,49),(7.55,5.65+HOUSING_REAR_EXTENSION,48.5),
         (7.55,5.65+HOUSING_REAR_EXTENSION,32.6),(5.2,5.1+HOUSING_REAR_EXTENSION,30.4),(2.,return_y,26)],.22,edge)
    # User's red outline: a pair of substantial full-height rear buttresses.
    # They carry the rear underside of the orange cabinet down to extended feet.
    beam('Rear_housing_load_spreader',(-5.8,HOUSING_REAR_Y,29.4),(5.8,HOUSING_REAR_Y,29.4),1.35,1.5,steel)
    for x in (-5.8,5.8):
        box('Rear_buttress_concrete_foot',(x,REAR_SUPPORT_Y,.38),(4.2,4.6,.76),mat['grey'],.10)
        box('Rear_buttress_foot_plate',(x,REAR_SUPPORT_Y,.90),(3.9,4.1,.30),steel,.045)
        box('Rear_buttress_bearing',(x,REAR_SUPPORT_Y,1.24),(2.8,2.9,.65),steel,.05)
        for dx in (-1.4,1.4):
            for dy in (-1.5,1.5):cylinder('Rear_foot_anchor_bolt',(x+dx,REAR_SUPPORT_Y+dy,1.10),.12,.30,edge,sides=8)
        high=(x,HOUSING_REAR_Y,29.4);low=(x,REAR_SUPPORT_Y,1.5)
        beam('Heavy_rear_raking_buttress',low,high,1.35,1.75,steel)
        for dx in (-.57,.57):beam('Rear_buttress_outer_flange',(x+dx,REAR_SUPPORT_Y,1.5),(x+dx,HOUSING_REAR_Y,29.4),.16,1.9,edge)
        beam('Rear_buttress_inner_upright',(x,HOUSING_REAR_Y,2.0),high,.95,1.3,steel)
        beam('Rear_buttress_base_girder',(x,HOUSING_REAR_Y,1.5),low,1.35,1.75,steel)
        box('Rear_housing_mounting_block',high,(1.8,2.0,1.5),steel,.07)
        def outer_y(z):return REAR_SUPPORT_Y-(z-1.5)/(29.4-1.5)*(REAR_SUPPORT_Y-HOUSING_REAR_Y)
        for z in (8.,15.,22.):beam('Rear_frame_horizontal_web',(x,HOUSING_REAR_Y,z),(x,outer_y(z),z),.60,.78,steel)
        for z0,z1 in ((2.0,8.0),(8.0,15.0),(15.0,22.0)):
            beam('Rear_frame_diagonal_web',(x,HOUSING_REAR_Y,z0),(x,outer_y(z1),z1),.48,.65,edge)
        g.prism('Rear_top_gusset',.24,[(5.80+HOUSING_REAR_EXTENSION,29.0),(5.80+HOUSING_REAR_EXTENSION,25.5),
            (7.1+HOUSING_REAR_EXTENSION,25.5),(6.35+HOUSING_REAR_EXTENSION,29.0)],steel,.025,x=x)
        g.prism('Rear_foot_gusset',.24,[(12.8,1.6),(15.2,1.6),(14.0,5.1)],steel,.025,x=x)
    beam('Rear_extended_foot_crossmember',(-5.8,REAR_SUPPORT_Y,1.5),(5.8,REAR_SUPPORT_Y,1.5),1.20,1.5,steel)
    beam('Rear_slope_lateral_diagonal_A',(-5.8,outer_y(7.4),7.4),(5.8,outer_y(22.8),22.8),.50,.65,steel)
    beam('Rear_slope_lateral_diagonal_B',(5.8,outer_y(7.4),7.4),(-5.8,outer_y(22.8),22.8),.50,.65,steel)
    model_col=g.COL
    # Root marker and explicit authoring boundaries, never used as game registration.
    g.socket('ORIGIN_ground_center',(0,0,0))
    scene['APDC_art_only']=True;scene['game_runtime_installed']=False
    scene['reference_visible_front']='Orange housing / recessed left conduits / lower pale sphere / splayed steel trestle / grey right equipment spine'
    # Neutral studio: no image-plane fakery and no CG backdrop hiding the back.
    studio=bpy.data.collections.new('PREVIEW_STUDIO_not_part_of_asset');scene.collection.children.link(studio);g.COL=studio
    floor=g.simple('Neutral_studio_floor',(.49,.515,.52),.9)
    ground=g.geometry('Studio_floor',[(-1200,-1200,0),(1200,-1200,0),(1200,1200,0),(-1200,1200,0)],[(0,1,2,3)],floor,0);ground.location.z=-.025
    world=bpy.data.worlds.new('Purification_Studio_World');world.use_nodes=True
    world.node_tree.nodes['Background'].inputs['Color'].default_value=(.73,.77,.79,1)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value=.28;scene.world=world
    for name,loc,energy,size in [('Key',(30,-65,105),130000,65),('Fill',(-65,-35,65),55000,70),('Rim',(25,60,95),140000,55)]:
        light=bpy.data.lights.new(name,'AREA');light.energy=energy;light.shape='DISK';light.size=size
        ob=bpy.data.objects.new(name,light);studio.objects.link(ob);ob.location=loc;ob.rotation_euler=(Vector((0,0,32))-ob.location).to_track_quat('-Z','Y').to_euler()
    scene.render.engine='CYCLES';scene.cycles.device='GPU';scene.cycles.samples=48;scene.cycles.use_denoising=True
    scene.render.resolution_x,scene.render.resolution_y=SIZE;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG';scene.render.image_settings.color_mode='RGBA'
    scene.view_settings.view_transform='AgX';scene.view_settings.look='AgX - Medium High Contrast'
    for key,label,loc,target,ortho in VIEWS:
        cam=bpy.data.cameras.new(key);cam.type='ORTHO';cam.ortho_scale=ortho;cam.clip_end=2000
        ob=bpy.data.objects.new(key,cam);studio.objects.link(ob);ob.location=loc;ob.rotation_euler=(Vector(target)-ob.location).to_track_quat('-Z','Y').to_euler()
        frame_camera(scene,ob,key,model_col)
    scene.camera=bpy.data.objects[VIEWS[0][0]]
    ref=bpy.data.images.load(str(SOURCE/'reference.jpeg'));ref.pack();ref.use_fake_user=True
    roof=bpy.data.objects['Sloped_roof_structural_cap']
    front=[(roof.matrix_world@v.co).z for v in roof.data.vertices if v.co.y<0]
    rear=[(roof.matrix_world@v.co).z for v in roof.data.vertices if v.co.y>0]
    vessel=bpy.data.objects['Pressure_vessel_spherical_shell']
    assert abs(min(front)-66.4)<.0001 and abs(min(rear)-roof_rear_low)<.0001 and abs(vessel.location.y-SPHERE_Y)<.0001
    for name in ('Vessel_top_throat','Vessel_bottom_outlet'):
        assert abs(bpy.data.objects[name].location.y-SPHERE_Y)<.0001
    sphere_points=[vessel.matrix_world@v.co for v in vessel.data.vertices]
    radii=[(p-vessel.location).length for p in sphere_points]
    orange=[ob for ob in model_col.objects if ob.name.startswith('Large_burnt_orange_face_panel')]
    orange_front=min((ob.matrix_world@v.co).y for ob in orange for v in ob.data.vertices)
    sphere_front=min(p.y for p in sphere_points)
    assert max(abs(r-SPHERE_R) for r in radii)<.0001
    assert sphere_front>=orange_front-.0001
    auxiliary=bpy.data.objects['Right_auxiliary_column']
    aux_points=[auxiliary.matrix_world@Vector(v) for v in auxiliary.bound_box]
    assert min(p.x for p in aux_points)>4.08
    assert min(p.y for p in aux_points)>HOUSING_FRONT_Y and max(p.y for p in aux_points)<HOUSING_REAR_Y
    rear_frames=[ob for ob in model_col.objects if ob.name.startswith('Heavy_rear_raking_buttress')]
    assert len(rear_frames)==2
    for ob in rear_frames:
        z0=min(v.co.z for v in ob.data.vertices);z1=max(v.co.z for v in ob.data.vertices)
        ends=sorted([ob.matrix_world@Vector((0,0,z)) for z in (z0,z1)],key=lambda p:p.z)
        assert abs(ends[0].y-REAR_SUPPORT_Y)<.0001 and abs(ends[1].y-HOUSING_REAR_Y)<.0001
    front_chords=[ob for ob in model_col.objects if ob.name.startswith('Front_CG_raking_upper_chord')]
    assert len(front_chords)==2
    for ob in front_chords:
        z0=min(v.co.z for v in ob.data.vertices);z1=max(v.co.z for v in ob.data.vertices)
        ends=sorted([ob.matrix_world@Vector((0,0,z)) for z in (z0,z1)],key=lambda p:p.z)
        assert (ends[0]-Vector((math.copysign(8.5,ob.location.x),FRONT_SUPPORT_Y,3.1))).length<.0001
        assert (ends[1]-Vector((math.copysign(CRADLE_X,ob.location.x),CRADLE_Y,FRONT_APEX_Z))).length<.0001
    def world_bounds(name):
        ob=bpy.data.objects[name];pts=[ob.matrix_world@v.co for v in ob.data.vertices]
        return [[min(p[i] for p in pts),max(p[i] for p in pts)] for i in range(3)]
    housing_bounds=world_bounds('Upper_tower_structural_core')
    lower_bounds=world_bounds('Grey_full_footprint_lower_box')
    background_bounds=world_bounds('Grey_vessel_background_box')
    for i in (0,1):
        assert max(abs(a-b) for a,b in zip(housing_bounds[i],lower_bounds[i]))<.0001
    actual_axis=sum(housing_bounds[1])/2
    assert abs(actual_axis-HOUSING_AXIS_Y)<.0001
    assert abs((actual_axis-FRONT_SUPPORT_Y)-(REAR_SUPPORT_Y-actual_axis))<.0001
    assert background_bounds[1][0]>SPHERE_Y+SPHERE_R and abs(background_bounds[2][1]-housing_bounds[2][0])<.0001
    assert abs(lower_bounds[2][1]-(22.-SPHERE_R))<.0001
    dump(SOURCE/'refinement-geometry-check.json',{'passed':True,'refinement_version':5,'front_direction':'-Y','roof_front_low_z':min(front),'roof_rear_low_z':min(rear),
         'roof_drop':min(front)-min(rear),'roof_pitch_degrees':math.degrees(math.atan2(4.,13.2)),
         'sphere_center':list(vessel.location),'sphere_radius_xyz':[SPHERE_R]*3,'sphere_front_y':sphere_front,'orange_panel_front_y':orange_front,'sphere_within_orange_front':True,
         'sphere_neck_and_outlet_aligned':True,'housing_front_width':7.4,'housing_depth':HOUSING_DEPTH,'housing_axis_y':actual_axis,'auxiliary_center':list(auxiliary.location),'auxiliary_outside_side_face':True,
         'rear_full_height_frames':len(rear_frames),'rear_support_foot_y':REAR_SUPPORT_Y,
         'front_triangular_frames':len(front_chords),'front_toe_y':FRONT_SUPPORT_Y,'front_apex_yz':[CRADLE_Y,FRONT_APEX_Z],
         'front_triangle_span':CRADLE_Y-FRONT_SUPPORT_Y,'front_triangle_rise':FRONT_APEX_Z-3.1,
         'front_and_rear_equal_about_housing_axis':True,'front_reach':actual_axis-FRONT_SUPPORT_Y,'rear_reach':REAR_SUPPORT_Y-actual_axis,
         'lower_box_matches_housing_footprint':True,'lower_box_bounds':lower_bounds,'vessel_background_box_bounds':background_bounds,
         'reference_packed':bool(ref.packed_file),'runtime_installed':False})
    bpy.ops.file.pack_all();bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(MODEL))
    stats={'art_only':True,'game_installed':False,'front':'-Y','up':'Z','preview_units':'metres; final game scale undecided',
           'refinement_version':5,'height':67.4,'roof_front_underside':66.4,'roof_rear_underside':roof_rear_low,'roof_depth':13.2+HOUSING_REAR_EXTENSION,'sphere_center':[0,SPHERE_Y,22.0],'sphere_radius':SPHERE_R,'rear_support_depth':REAR_SUPPORT_Y,
           'housing_depth':HOUSING_DEPTH,'housing_axis_y':actual_axis,'grey_lower_box_matches_housing':True,'grey_background_box':True,
           'front_support_toe_y':FRONT_SUPPORT_Y,'front_support_apex_z':FRONT_APEX_Z,'front_support_pitch_degrees':math.degrees(math.atan2(FRONT_APEX_Z-3.1,CRADLE_Y-FRONT_SUPPORT_Y)),
           'housing_orientation':'Narrow service face -Y; broad orange X-marked side +X','objects':len(model_col.objects),'mesh_objects':sum(o.type=='MESH' for o in model_col.objects),
           'reference_sha256':hashlib.sha256((SOURCE/'reference.jpeg').read_bytes()).hexdigest(),
           'occluded_rear':'Service panels, ladders and mounting lugs completed structurally; not claimed as visible canon details.'}
    dump(SOURCE/'model-metadata.json',stats)


def internal(stage,samples,view=None):
    import bpy
    from mathutils import Vector
    prefs=bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type='OPTIX';prefs.get_devices()
    for d in prefs.devices:d.use=d.type=='OPTIX'
    if stage=='build':build()
    else:bpy.ops.wm.open_mainfile(filepath=str(MODEL))
    scene=bpy.context.scene;scene.cycles.samples=samples
    (SOURCE/'renders').mkdir(exist_ok=True)
    choices=VIEWS[:1] if stage=='build' else VIEWS
    if view:choices=[v for v in choices if v[0]==view]
    for key,label,loc,target,ortho in choices:
        scene.camera=bpy.data.objects[key]
        scene.camera.location=loc;scene.camera.rotation_euler=(Vector(target)-scene.camera.location).to_track_quat('-Z','Y').to_euler();scene.camera.data.ortho_scale=ortho
        frame_camera(scene,scene.camera,key,bpy.data.collections['PURIFICATION_TOWER_editable'])
        scene.render.filepath=str(SOURCE/'renders'/(key+'.png'))
        bpy.ops.render.render(write_still=True);print('TOWER_RENDER_DONE',key,flush=True)
    if stage=='render':
        scene.camera=bpy.data.objects[VIEWS[0][0]];bpy.context.preferences.filepaths.save_version=0
        bpy.ops.wm.save_as_mainfile(filepath=str(MODEL))


def deliver(output):
    from PIL import Image,ImageDraw,ImageFont,ImageOps
    output.mkdir(parents=True,exist_ok=True);shutil.copy2(MODEL,output/'净化塔_可编辑模型.blend')
    for key,label,*_ in VIEWS:shutil.copy2(SOURCE/'renders'/(key+'.png'),output/(label+'.png'))
    board=Image.new('RGB',(2200,2640),(232,235,235));draw=ImageDraw.Draw(board)
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',34);title=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',50)
    draw.text((45,22),'净化塔 · 箱体与支架修订',font=title,fill=(30,40,40))
    draw.text((47,92),'橙色塔箱后延 / 下方与后方灰色箱体 / 前后支架等长    ·    未实装',font=font,fill=(77,89,89))
    for i,(key,label,*_) in enumerate(VIEWS[:4]):
        im=Image.open(SOURCE/'renders'/(key+'.png')).convert('RGB').resize((1040,1170),Image.Resampling.LANCZOS)
        x=40+(i%2)*1100;y=160+(i//2)*1240;board.paste(im,(x,y));draw.text((x+22,y+1177),label[3:],font=font,fill=(40,52,52))
    board.save(output/'00_多视角总览.png');shutil.copy2(output/'00_多视角总览.png',SOURCE/'contact-sheet.png')
    marker=SOURCE/'equal-support-backup-path.txt'
    if not marker.exists():marker=SOURCE/'front-truss-backup-path.txt'
    if not marker.exists():marker=SOURCE/'last-adjustment-backup-path.txt'
    if not marker.exists():marker=SOURCE/'refinement-backup-path.txt'
    if marker.exists():
        previous=Path(marker.read_text().strip())/'original/art_source/purification_tower/renders/03_side.png'
        if previous.exists():
            compare=Image.new('RGB',(2400,1840),(232,235,235));draw=ImageDraw.Draw(compare)
            draw.text((40,18),'净化塔 · 原作与结构精修对照',font=title,fill=(29,40,40))
            reference=Image.open(SOURCE/'reference.jpeg').convert('RGB').crop((70,40,270,490))
            items=[('原作 CG 局部',reference),('本轮调整前',Image.open(previous).convert('RGB')),
                   ('箱体与支架修订后',Image.open(SOURCE/'renders/03_side.png').convert('RGB'))]
            for i,(label,image) in enumerate(items):
                draw.text((i*800+40,88),label,font=font,fill=(47,59,59))
                image=ImageOps.contain(image,(750,1580),Image.Resampling.LANCZOS)
                compare.paste(image,(i*800+(800-image.width)//2,145+(1580-image.height)//2))
            draw.text((42,1766),'本轮调整：前支架缩短至前后等长，加长橙箱并补齐下方、后方灰箱',font=font,fill=(61,73,73))
            compare.save(output/'07_CG与精修侧视对照.png');shutil.copy2(output/'07_CG与精修侧视对照.png',SOURCE/'refinement-comparison.png')
    shutil.copy2(SOURCE/'refinement-geometry-check.json',output/'结构核对.json')
    (output/'说明.txt').write_text('净化塔箱体与支架修订，仅可编辑模型和真实Blender渲染，未实装。\n\n保留橙色塔箱前缘，向后加长4，主要箱体长宽变为15.9×7.4，中轴Y=2。前支架由Y=-21.2缩短到Y=-11，后侧落脚点Y=15保持，距新中轴均13。前后混凝土脚座的纵深均4.6，外缘也关于同一中轴等距。前架保留三角桁架形状，底座和入口台阶同步收短。\n\n球体下方补齐灰色箱式承重体，长宽与橙色主箱体一致，顶端与球体底部相接；球体后方另有竖向灰色箱体，上接橙色塔箱、下接承重体。按CG可见结构采用灰色镶板、边柱、横带及外露管线，原来孤立的小型泵组由完整承重箱体取代，检修梯移到箱体外侧。\n\n保留正球体、其前缘边界、前高后低斜顶及侧装黑白设备柱；斜顶、侧板、设备柱安装和后架上端跟随新塔箱适配。六视图及侧视对照已更新，之前桌面预览保留。原图遮挡的背面仍属结构补全；最终游戏比例和简化未确定。\n','utf8')
    baseline=SOURCE/'production-equal-support-runtime-baseline.json'
    if not baseline.exists():baseline=SOURCE/'production-front-truss-runtime-baseline.json'
    if not baseline.exists():baseline=SOURCE/'production-before-sha256.json'
    before=json.loads(baseline.read_text())
    assert all(hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==h for rel,h in before.items())
    result={'art_only':True,'refinement_version':5,'game_installed':False,'protected_runtime_files_unchanged':len(before),'renders':{},'blend_sha256':hashlib.sha256(MODEL.read_bytes()).hexdigest()}
    for key,label,*_ in VIEWS:
        p=output/(label+'.png')
        with Image.open(p) as im:assert im.size==SIZE
        result['renders'][label]={'size':list(SIZE),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
    dump(SOURCE/'validation.json',result);dump(output/'验证记录.json',result)
    print('PURIFICATION_TOWER_PREVIEW_DELIVERED',output,flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',choices=('build','render','deliver','all'),default='all');p.add_argument('--samples',type=int,default=48);p.add_argument('--view');p.add_argument('--internal',action='store_true');p.add_argument('--output',type=Path,default=OUTPUT)
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else None)
    if a.internal:internal(a.stage,a.samples,a.view);return
    stages=['build','render'] if a.stage=='all' else [a.stage]
    for stage in stages:
        if stage=='deliver':continue
        cmd=['D:/APDC_ArtTools/blender-4.2.23-windows-x64/blender.exe','--background','--factory-startup','--python-exit-code','1','--python',str(Path(__file__).resolve()),'--','--internal','--stage',stage,'--samples',str(a.samples)]
        if a.view:cmd+=['--view',a.view]
        log=SOURCE/(stage+'-blender.log')
        with log.open('w',encoding='utf8') as stream:subprocess.run(cmd,stdout=stream,stderr=subprocess.STDOUT,check=True)
        print('TOWER_STAGE_DONE',stage,'log:',log,flush=True)
    if a.stage in ('all','deliver'):deliver(a.output)


if __name__=='__main__':main()
