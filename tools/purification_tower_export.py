"""Bake the approved editable tower into native mesh data without altering it."""
from pathlib import Path
import json, math, sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tools/assets/purification_tower'


def run():
    import bpy
    from mathutils import Vector
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/'art_source/purification_tower/APDC_purification_tower.blend'))
    original = bpy.data.collections['PURIFICATION_TOWER_editable']
    scene = bpy.data.scenes.new('TOWER_NATIVE_EXPORT')
    bpy.context.window.scene = scene
    scene.render.engine = 'CYCLES'; scene.cycles.samples = 1
    try:
        prefs=bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type='OPTIX';prefs.get_devices()
        for d in prefs.devices:d.use=d.type=='OPTIX'
        scene.cycles.device='GPU'
    except Exception:
        scene.cycles.device='CPU'
    objects=[]
    for source in original.all_objects:
        if source.type not in ('MESH','FONT','CURVE'):continue
        ob=source.copy();ob.data=source.data.copy();scene.collection.objects.link(ob)
        # Preserve the approved silhouette; bevels below map resolution are omitted.
        for mod in list(ob.modifiers):
            if mod.type=='BEVEL':ob.modifiers.remove(mod)
        objects.append(ob)
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objects:ob.select_set(True)
    bpy.context.view_layer.objects.active=objects[0]
    bpy.ops.object.convert(target='MESH');bpy.ops.object.join()
    ob=bpy.context.object;ob.name='APDC_purification_tower_native'
    bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
    ob.data.calc_loop_triangles();before=len(ob.data.loop_triangles)
    if before>20000:
        mod=ob.modifiers.new('Map_LOD','DECIMATE');mod.ratio=20000/before
        bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.ops.object.mode_set(mode='EDIT');bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66),island_margin=.003)
    bpy.ops.object.mode_set(mode='OBJECT')
    image=bpy.data.images.new('Tower_native_diffuse',2048,2048,alpha=True)
    image.generated_color=(.08,.08,.08,1)
    for mat in ob.data.materials:
        if not mat:continue
        mat.use_nodes=True
        bs=mat.node_tree.nodes.get('Principled BSDF')
        if bs:
            bs.inputs['Metallic'].default_value=0
            bs.inputs['Emission Strength'].default_value=0
        node=mat.node_tree.nodes.new('ShaderNodeTexImage');node.image=image;mat.node_tree.nodes.active=node
    scene.render.bake.use_pass_direct=False;scene.render.bake.use_pass_indirect=False
    scene.render.bake.use_pass_color=True;scene.render.bake.margin=8
    bpy.ops.object.bake(type='DIFFUSE')
    image.filepath_raw=str(OUT/'diffuse.png');image.file_format='PNG';image.save()
    mesh=ob.data;mesh.calc_loop_triangles();uv=mesh.uv_layers.active.data
    coords=[v.co for v in mesh.vertices]
    lo=[min(p[i] for p in coords) for i in range(3)]
    hi=[max(p[i] for p in coords) for i in range(3)]
    dims=[hi[i]-lo[i] for i in range(3)]
    scale=min(6/dims[0],6/dims[1],4/dims[2])*.995
    center=Vector(((lo[0]+hi[0])/2,(lo[1]+hi[1])/2,lo[2]))
    pos=[];normal=[];uvs=[];tri=[]
    for face in mesh.loop_triangles:
        for li in face.loops:
            v=mesh.vertices[mesh.loops[li].vertex_index];p=(v.co-center)*scale;n=face.normal
            pos.extend((p.x,p.z,p.y));normal.extend((n.x,n.z,n.y))
            uvs.extend((uv[li].uv.x,1-uv[li].uv.y));tri.append(len(tri))
    tri=[v for i in range(0,len(tri),3) for v in (tri[i],tri[i+2],tri[i+1])]
    data={'p':pos,'n':normal,'u0':uvs,'tri':tri,'coordinate_system':'clausewitz_lh_v2'}
    (OUT/'mesh.json').write_text(json.dumps(data,separators=(',',':')),'utf8')
    meta={'source_triangles':before,'triangles':len(tri)//3,'uniform_scale':scale,
          'native_dimensions':[dims[0]*scale,dims[2]*scale,dims[1]*scale],
          'source_blend_unchanged':True,'native_axis':'Y-up','authoring_source':'art_source/purification_tower/APDC_purification_tower.blend'}
    (OUT/'export.json').write_text(json.dumps(meta,indent=2)+'\n','utf8')
    print('TOWER_NATIVE_BAKED',meta,flush=True)
    # A transparent construction icon from the same native silhouette.
    world=bpy.data.worlds.new('Tower_icon_world');world.use_nodes=True
    world.node_tree.nodes['Background'].inputs['Color'].default_value=(.58,.63,.68,1)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value=.7
    scene.world=world;scene.render.film_transparent=True;scene.cycles.samples=16
    for name,loc,power,size in [('key',(70,-85,110),180000,55),('fill',(-50,-20,60),70000,45),('rim',(20,50,90),140000,40)]:
        lamp=bpy.data.lights.new(name,'AREA');lamp.energy=power;lamp.shape='DISK';lamp.size=size
        light=bpy.data.objects.new(name,lamp);scene.collection.objects.link(light);light.location=loc
        light.rotation_euler=(Vector((0,0,32))-light.location).to_track_quat('-Z','Y').to_euler()
    cam=bpy.data.cameras.new('tower_icon');camera=bpy.data.objects.new('tower_icon',cam);scene.collection.objects.link(camera)
    target=Vector(((lo[0]+hi[0])/2,(lo[1]+hi[1])/2,(lo[2]+hi[2])/2))
    camera.location=target+Vector((95,-130,75));camera.rotation_euler=(target-camera.location).to_track_quat('-Z','Y').to_euler()
    cam.type='ORTHO';cam.ortho_scale=max(dims)*1.16;scene.camera=camera
    scene.render.resolution_x=256;scene.render.resolution_y=256;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG';scene.render.image_settings.color_mode='RGBA'
    scene.render.filepath=str(OUT/'icon.png');bpy.ops.render.render(write_still=True)


if __name__=='__main__':run()
