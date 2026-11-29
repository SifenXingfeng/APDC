"""Bake the approved wall art into portable low-overhead native mesh inputs."""
from pathlib import Path
import sys, json, math

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tools/assets/isolation_wall'


def run():
    import bpy
    from mathutils import Matrix
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/'art_source/isolation_wall/APDC_isolation_wall.blend'))
    scene=bpy.data.scenes.new('NATIVE_EXPORT')
    bpy.context.window.scene=scene
    scene.render.engine='CYCLES';scene.cycles.samples=1
    prefs=bpy.context.preferences.addons['cycles'].preferences;prefs.compute_device_type='OPTIX';prefs.get_devices()
    for d in prefs.devices:d.use=d.type=='OPTIX'
    scene.cycles.device='GPU'
    # Bake actual source base colours; no artificial studio light or emission.
    for mat in bpy.data.materials:
        if not mat.use_nodes:continue
        bs=mat.node_tree.nodes.get('Principled BSDF')
        if bs:
            bs.inputs['Metallic'].default_value=0
            bs.inputs['Emission Strength'].default_value=0
    record={}
    for kind,colname in [('pillar','PILLAR_19_editable'),('wall','WALL_SEGMENT_editable')]:
        bpy.ops.object.select_all(action='DESELECT')
        objects=[]
        for original in bpy.data.collections[colname].objects:
            if original.type not in ('MESH','FONT'):continue
            ob=original.copy();ob.data=original.data.copy();scene.collection.objects.link(ob)
            for mod in list(ob.modifiers):ob.modifiers.remove(mod)
            objects.append(ob)
        for ob in objects:ob.select_set(True)
        bpy.context.view_layer.objects.active=objects[0]
        bpy.ops.object.convert(target='MESH')
        bpy.ops.object.join();ob=bpy.context.object;ob.name='Native_'+kind
        bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
        bpy.ops.object.mode_set(mode='EDIT');bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.uv.smart_project(angle_limit=math.radians(66),island_margin=.003)
        bpy.ops.object.mode_set(mode='OBJECT')
        image=bpy.data.images.new('Native_'+kind+'_colour',2048,2048,alpha=True)
        image.generated_color=(.08,.08,.08,1)
        for mat in ob.data.materials:
            mat.use_nodes=True
            n=mat.node_tree.nodes.new('ShaderNodeTexImage');n.image=image;mat.node_tree.nodes.active=n
        scene.render.bake.use_pass_direct=False;scene.render.bake.use_pass_indirect=False;scene.render.bake.use_pass_color=True
        scene.render.bake.margin=6
        bpy.ops.object.bake(type='DIFFUSE')
        image.filepath_raw=str(OUT/f'{kind}_diffuse.png');image.file_format='PNG';image.save()
        mesh=ob.data;mesh.calc_loop_triangles();uv=mesh.uv_layers.active.data
        # Blender RH Z-up -> Clausewitz LH Y-up: (x,z,y), reversed winding.
        scale=.12
        pos=[];norm=[];uvs=[];tri=[]
        for face in mesh.loop_triangles:
            for li in face.loops:
                v=mesh.vertices[mesh.loops[li].vertex_index]
                p=v.co;n=face.normal
                pos.extend([p.x*scale,p.z*scale,p.y*scale])
                norm.extend([n.x,n.z,n.y])
                uvs.extend([uv[li].uv.x,1-uv[li].uv.y]);tri.append(len(tri))
        tri=[v for i in range(0,len(tri),3) for v in (tri[i],tri[i+2],tri[i+1])]
        data={'p':pos,'n':norm,'u0':uvs,'tri':tri,'coordinate_system':'clausewitz_lh_v2','scale':scale,'width':36.2*scale if kind=='wall' else 11.6*scale}
        (OUT/f'{kind}_mesh.json').write_text(json.dumps(data,separators=(',',':')),'utf8')
        record[kind]={'triangles':len(tri)//3,'map_scale':scale}
        bpy.data.objects.remove(ob,do_unlink=True)
        print('NATIVE_WALL_BAKED',kind,record[kind],flush=True)
    (OUT/'export.json').write_text(json.dumps(record,indent=2)+'\n','utf8')
    # Construction icon is rendered from the same approved source geometry.
    icon=bpy.data.scenes.new('WALL_ICON');icon.render.engine='CYCLES';icon.cycles.device='GPU';icon.cycles.samples=32
    icon.world=bpy.data.worlds['Wall_Studio_World'];icon.render.film_transparent=True
    for collection,x in [(bpy.data.collections['PILLAR_19_editable'],-13),(bpy.data.collections['WALL_SEGMENT_editable'],14)]:
        ob=bpy.data.objects.new('Icon_part',None);ob.instance_type='COLLECTION';ob.instance_collection=collection;ob.location.x=x;icon.collection.objects.link(ob)
    for original in bpy.data.collections['PREVIEW_STUDIO_not_part_of_assets'].objects:
        if original.type=='LIGHT':icon.collection.objects.link(original)
    from mathutils import Vector
    cam=bpy.data.cameras.new('Icon');ob=bpy.data.objects.new('Icon',cam);icon.collection.objects.link(ob)
    ob.location=(70,-110,75);ob.rotation_euler=(Vector((6,0,25))-ob.location).to_track_quat('-Z','Y').to_euler()
    cam.type='ORTHO';cam.ortho_scale=78;icon.camera=ob
    icon.render.resolution_x=256;icon.render.resolution_y=256;icon.render.resolution_percentage=100
    icon.render.image_settings.file_format='PNG';icon.render.image_settings.color_mode='RGBA';icon.render.filepath=str(OUT/'icon.png')
    bpy.ops.render.render(write_still=True,scene=icon.name)


if __name__=='__main__':run()
