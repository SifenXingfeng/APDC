"""Run in background Blender to export native map meshes and icon renders."""
import json
import importlib
import logging
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from pollution_clouds import pdx
from shared_building_catalog import BUILDINGS, GLASS_TEXTURE, NORMAL_TEXTURE, ROOF_FLAG_SHADER, SPECULAR_TEXTURE
from supercomputer_complex_model import set_view
from xml.etree.ElementTree import Element, SubElement

ROOT = TOOLS.parent
ROOF_MAST = '07 Roof flagpole'


def render_icon(model, path):
    scene = bpy.context.scene
    points = [ob.matrix_world @ Vector(p) for ob in model.all_objects for p in ob.bound_box]
    center = Vector([(min(p[i] for p in points)+max(p[i] for p in points))/2 for i in range(3)])
    for ob in scene.objects:
        if ob not in model.all_objects.values() and ob.type == 'MESH':
            ob.hide_render = True
    camera = scene.camera
    camera['预览尺寸倍率'] = 1.0
    set_view(camera, center+Vector((5, -8, 7)), 1, target=center)
    transform = camera.rotation_euler.to_matrix().transposed()
    projected = [transform @ (p-center) for p in points]
    camera.data.ortho_scale = 2.27 * max(max(abs(p[i]) for p in projected) for i in (0, 1))
    scene.cycles.samples = 12
    scene.cycles.device = 'CPU'
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 6
    scene.render.resolution_x = scene.render.resolution_y = 144
    scene.render.resolution_percentage = 100
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.film_transparent = True
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def prepare_mesh(model, exclude=None):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 1
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 6
    copies = []
    bpy.ops.object.select_all(action='DESELECT')
    for source in list(model.all_objects):
        if source.type not in ('MESH', 'CURVE', 'FONT') or source.name == exclude:
            continue
        ob = source.copy()
        ob.data = source.data.copy()
        scene.collection.objects.link(ob)
        ob.hide_render = False
        ob.hide_viewport = False
        ob.hide_set(False)
        for modifier in list(ob.modifiers):
            if modifier.type in ('BEVEL', 'WEIGHTED_NORMAL'):
                ob.modifiers.remove(modifier)
        ob.select_set(True)
        copies.append(ob)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.convert(target='MESH')
    bpy.ops.object.join()
    ob = bpy.context.object
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    ob.data.calc_loop_triangles()
    if len(ob.data.loop_triangles) > 18000:
        modifier = ob.modifiers.new('Map detail', 'DECIMATE')
        modifier.ratio = 18000 / len(ob.data.loop_triangles)
        modifier.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=modifier.name)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=.006)
    bpy.ops.object.mode_set(mode='OBJECT')
    triangulate = ob.modifiers.new('Native triangles', 'TRIANGULATE')
    bpy.ops.object.modifier_apply(modifier=triangulate.name)
    return ob


def albedo(ob, path):
    image = bpy.data.images.new('Building diffuse', 512, 512, alpha=False)
    glass = set()
    for index, mat in enumerate(ob.data.materials):
        mat.use_nodes = True
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        if any(node.type == 'BSDF_TRANSPARENT' for node in nodes):
            glass.add(index)
        bsdf = next((node for node in nodes if node.type == 'BSDF_PRINCIPLED'), None)
        emission = nodes.new('ShaderNodeEmission')
        if bsdf and bsdf.inputs['Base Color'].is_linked:
            links.new(bsdf.inputs['Base Color'].links[0].from_socket, emission.inputs['Color'])
        else:
            emission.inputs['Color'].default_value = (bsdf.inputs['Base Color'].default_value
                                                       if bsdf else mat.diffuse_color)
        output = next((node for node in nodes if node.type == 'OUTPUT_MATERIAL' and node.is_active_output), None)
        if output is None:
            output = nodes.new('ShaderNodeOutputMaterial')
        links.new(emission.outputs[0], output.inputs['Surface'])
        texture = nodes.new('ShaderNodeTexImage')
        texture.image = image
        nodes.active = texture
    bpy.ops.object.bake(type='EMIT', margin=3)
    image.filepath_raw, image.file_format = str(path), 'PNG'
    image.save()
    return glass


def xyz(v):
    return (float(v.x), float(v.z), float(v.y))


def export_geometry(data, glass, path, key):
    data.calc_loop_triangles()
    data.calc_tangents()
    coords = [v.co for v in data.vertices]
    lower = Vector([min(p[i] for p in coords) for i in range(3)])
    upper = Vector([max(p[i] for p in coords) for i in range(3)])
    center = Vector(((lower.x+upper.x)/2, (lower.y+upper.y)/2, lower.z))
    dimensions = xyz(upper-lower)
    factor = min(1.0, *(limit/size for limit, size in zip((5.998, 3.998, 5.998), dimensions)))
    xml = Element('File', {'pdxasset': [1, 0]})
    root = SubElement(xml, 'object')
    shape = SubElement(root, key+'Shape')
    shaders = []
    count = 0
    for transparent in (False, True):
        p, n, ta, u0, triangles = [], [], [], [], []
        vertices = {}
        for face in data.loop_triangles:
            if (face.material_index in glass) != transparent or face.area < 1e-12:
                continue
            for li in (face.loops[0], face.loops[2], face.loops[1]):
                loop = data.loops[li]
                uv = data.uv_layers.active.data[li].uv
                a = xyz((data.vertices[loop.vertex_index].co-center)*factor)
                b = xyz(loop.normal)
                c = (*xyz(loop.tangent), float(loop.bitangent_sign))
                d = (float(uv.x), float(1-uv.y))
                token = (a, b, c, d)
                if token not in vertices:
                    vertices[token] = len(vertices)
                    p.extend(a)
                    n.extend(b)
                    ta.extend(c)
                    u0.extend(d)
                triangles.append(vertices[token])
        if not triangles:
            continue
        assert len(vertices) < 65536, (key, len(vertices))
        shader = 'PdxMeshAlphaBlend' if transparent else 'PdxMeshAdvancedSnow'
        texture = GLASS_TEXTURE if transparent else key+'_diffuse.dds'
        shaders.append((shader, texture))
        radius = max(math.sqrt(sum(x*x for x in p[i:i+3])) for i in range(0, len(p), 3))
        mesh = SubElement(shape, 'mesh', {'p':p,'n':n,'ta':ta,'u0':u0,'tri':triangles,
                                          'boundingsphere':[0.,0.,0.,radius]})
        SubElement(mesh, 'aabb', {'min':[min(p[i::3]) for i in range(3)],
                                 'max':[max(p[i::3]) for i in range(3)]})
        SubElement(mesh, 'material', {'shader':[shader],'diff':[texture],
                                     'n':[NORMAL_TEXTURE],'spec':[SPECULAR_TEXTURE]})
        count += len(triangles)//3
    writer = pdx()
    writer.write_meshfile(str(path), xml)
    assert len(list(writer.read_meshfile(str(path)).find('object').iter('mesh'))) == len(shaders)
    return {'dimensions':[round(x*factor, 6) for x in dimensions], 'triangles':count,
            'material_slots':shaders, 'scale':factor, 'origin':list(center)}


def export_roof_flag(directory, building):
    import bmesh
    import io_pdx_mesh
    import types

    io_pdx_mesh.IO_PDX_LOG = logging.getLogger('pdx')
    submodule = types.ModuleType('io_pdx_mesh.pdx_blender')
    submodule.__path__ = [str(Path(io_pdx_mesh.__path__[0])/'pdx_blender')]
    sys.modules[submodule.__name__] = submodule
    exporter = importlib.import_module('io_pdx_mesh.pdx_blender.blender_import_export')
    cloth = bpy.data.objects['Flag.Cloth']
    rig = bpy.data.objects['Flag.Rig']
    rig.location = (rig.location - Vector(building['origin'])) * building['scale']
    rig.scale = (building['scale'],) * 3
    material = cloth.active_material
    # Country flag DDS textures are sampled directly with the cloth UVs.
    material[exporter.PDX_SHADER] = ROOF_FLAG_SHADER
    material.node_tree.nodes['APDC_Country_Flag'].image.filepath = '//APDC_roof_flag_default.dds'

    # Include both sides of the fabric because the native opaque shader culls back faces.
    mesh = bmesh.new()
    mesh.from_mesh(cloth.data)
    back = bmesh.ops.duplicate(mesh, geom=list(mesh.verts) + list(mesh.edges) + list(mesh.faces))
    bmesh.ops.reverse_faces(mesh, faces=[face for face in back['geom'] if isinstance(face, bmesh.types.BMFace)])
    mesh.to_mesh(cloth.data)
    mesh.free()

    # Map buildings and scripted entities use different yaw transforms.
    # Export the mast with the fabric so the hoist shares the same transform.
    source = bpy.data.objects[ROOF_MAST]
    mast = source.copy()
    mast.data = source.data.copy()
    bpy.context.scene.collection.objects.link(mast)
    mast.matrix_world = (Matrix.Scale(building['scale'], 4)
                         @ Matrix.Translation(-Vector(building['origin'])) @ source.matrix_world)
    pole_y = cloth['APDC_flag_anchor'][1]
    for vertex in mast.data.vertices:
        vertex.co.x *= 1.7
        vertex.co.y = pole_y + 1.7*(vertex.co.y - pole_y)
    paint = material.copy()
    paint.name = 'Native roof mast'
    paint[exporter.PDX_SHADER] = 'PdxMeshAdvanced'
    paint.node_tree.nodes['APDC_Country_Flag'].image = bpy.data.images.new('APDC roof mast', 8, 8)
    paint.node_tree.nodes['APDC_Country_Flag'].image.filepath = '//APDC_roof_mast_diffuse.dds'
    mast.data.materials.clear()
    mast.data.materials.append(paint)
    for polygon in mast.data.polygons:
        polygon.material_index = 0
    pole_uv = mast.data.uv_layers.new(name=cloth.data.uv_layers.active.name)
    for loop in mast.data.loops:
        co = mast.data.vertices[loop.vertex_index].co
        pole_uv.data[loop.index].uv = ((co.x + co.y - pole_y)*4 + .5, co.z*.25)
    mast_mesh = bmesh.new()
    mast_mesh.from_mesh(mast.data)
    bmesh.ops.triangulate(mast_mesh, faces=list(mast_mesh.faces))
    mast_mesh.to_mesh(mast.data)
    mast_mesh.free()
    root_group = mast.vertex_groups.new(name='flag_root')
    root_group.add(list(range(len(mast.data.vertices))), 1, 'REPLACE')

    bpy.ops.object.select_all(action='DESELECT')
    mast.select_set(True)
    cloth.select_set(True)
    bpy.context.view_layer.objects.active = cloth
    bpy.ops.object.join()
    rig.select_set(True)
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()
    path = directory/'roof_flag.mesh'
    exporter.export_meshfile(str(path), exp_mesh=True, exp_skel=True, exp_locs=False, exp_selected=True)
    writer = pdx()
    native = writer.read_meshfile(str(path))
    for shape in native.find('object'):
        shape.tag = 'APDC_roof_flagShape'
    for mesh in native.iter('mesh'):
        bounds = mesh.find('aabb')
        bounds.attrib['min'] = [value - .16 for value in bounds.attrib['min']]
        bounds.attrib['max'] = [value + .16 for value in bounds.attrib['max']]
        mesh.attrib['boundingsphere'][3] += .25
    for material in native.iter('material'):
        material.attrib.update(n=[NORMAL_TEXTURE], spec=[SPECULAR_TEXTURE])
    writer.write_meshfile(str(path), native)
    bpy.context.view_layer.objects.active = rig
    animation_path = directory/'roof_flag.anim'
    exporter.export_animfile(str(animation_path), frame_start=1, frame_end=72)
    animation = writer.read_meshfile(str(animation_path))
    # The animator exports root poses in armature space. The inverse bind
    # matrices above include the armature's translation to the roof.
    root = animation.find('info').find('flag_root')
    assert root.attrib['sa'] == ['']
    root.attrib['t'] = list(xyz(rig.location))
    root.attrib['s'] = [building['scale']]
    writer.write_animfile(str(animation_path), animation)


def main():
    output = Path(os.environ['APDC_SHARED_ART_STAGE'])
    output.mkdir(parents=True, exist_ok=True)
    supplied = {
        'government_building': '01 Government Building',
        'administrative_hub': '01 Administrative Hub',
    }
    requested = set(sys.argv[sys.argv.index('--')+1:]) if '--' in sys.argv else set()
    assert requested <= {building.source for building in BUILDINGS}, requested
    for b in BUILDINGS:
        if requested and b.source not in requested:
            continue
        directory = output / b.key
        directory.mkdir(exist_ok=True)
        if (directory/'export.json').is_file():
            continue
        filename = b.key if b.source in supplied else b.name
        bpy.ops.wm.open_mainfile(filepath=str(ROOT/'art_source'/b.source/(filename+'.blend')))
        model = bpy.data.collections[supplied.get(b.source, b.name)]
        if b.source not in supplied:
            render_icon(model, directory/'icon.png')
        ob = prepare_mesh(model, exclude=ROOF_MAST if b.source == 'government_building' else None)
        glass = albedo(ob, directory/'diffuse.png')
        data = export_geometry(ob.data, glass, directory/'building.mesh', b.key)
        if b.source == 'government_building':
            export_roof_flag(directory, data)
        (directory/'export.json').write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        print('APDC_BUILDING_EXPORTED', b.key, data, flush=True)


if __name__ == '__main__':
    main()
