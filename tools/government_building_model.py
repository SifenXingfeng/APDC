"""Build the editable APDC government building and its animated roof flag in Blender."""

import argparse
import json
from math import cos, floor, pi, sin
from pathlib import Path
import sys

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'art_source/government_building'
SCENE_FRAMES = 72
FLAG_COLUMNS = 8
FLAG_ROWS = 3
FLAG_WIDTH = 0.51
FLAG_HEIGHT = FLAG_WIDTH * 52 / 82
FLAG_ANCHOR = (0.009, -0.24, 3.335)


def collection(name):
    group = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(group)
    return group


def material(name, colour, roughness, metallic=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*colour, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*colour, 1)
    shader.inputs['Roughness'].default_value = roughness
    shader.inputs['Metallic'].default_value = metallic
    return mat, shader


def stone(name, colour, courses=False):
    mat, shader = material(name, colour, .74)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    position = nodes.new('ShaderNodeNewGeometry')
    position.location = (-840, 160)
    noise = nodes.new('ShaderNodeTexNoise')
    noise.location = (-650, -180)
    noise.inputs['Scale'].default_value = 83
    noise.inputs['Detail'].default_value = 2
    links.new(position.outputs['Position'], noise.inputs['Vector'])
    bump = nodes.new('ShaderNodeBump')
    bump.location = (30, -170)
    bump.inputs['Strength'].default_value = .19
    bump.inputs['Distance'].default_value = .005
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], shader.inputs['Normal'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.location = (-400, -210)
    ramp.color_ramp.elements[0].color = tuple(c * .78 for c in colour) + (1,)
    ramp.color_ramp.elements[1].color = tuple(min(c * 1.13, 1) for c in colour) + (1,)
    links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    if not courses:
        links.new(ramp.outputs['Color'], shader.inputs['Base Color'])
        return mat

    coords, normal = (nodes.new('ShaderNodeSeparateXYZ') for _ in range(2))
    coords.location = (-670, 200)
    normal.location = (-670, 410)
    links.new(position.outputs['Position'], coords.inputs[0])
    links.new(position.outputs['Normal'], normal.inputs[0])
    dominant = nodes.new('ShaderNodeMath')
    dominant.operation = 'ABSOLUTE'
    dominant.location = (-475, 440)
    links.new(normal.outputs['Y'], dominant.inputs[0])
    axis = nodes.new('ShaderNodeMixRGB')
    axis.location = (-270, 440)
    links.new(dominant.outputs[0], axis.inputs[0])
    links.new(coords.outputs['Y'], axis.inputs[1])
    links.new(coords.outputs['X'], axis.inputs[2])
    tile = nodes.new('ShaderNodeCombineXYZ')
    tile.location = (-50, 415)
    links.new(axis.outputs[0], tile.inputs['X'])
    links.new(coords.outputs['Z'], tile.inputs['Y'])
    brick = nodes.new('ShaderNodeTexBrick')
    brick.location = (145, 360)
    brick.offset = 0
    brick.inputs['Scale'].default_value = 1
    brick.inputs['Brick Width'].default_value = .246
    brick.inputs['Row Height'].default_value = .154
    brick.inputs['Mortar Size'].default_value = .0018
    brick.inputs['Mortar Smooth'].default_value = .001
    brick.inputs['Color1'].default_value = (*tuple(c * 1.025 for c in colour), 1)
    brick.inputs['Color2'].default_value = (*tuple(c * .91 for c in colour), 1)
    brick.inputs['Mortar'].default_value = (*tuple(c * .62 for c in colour), 1)
    links.new(tile.outputs[0], brick.inputs['Vector'])
    mix = nodes.new('ShaderNodeMixRGB')
    mix.location = (360, 130)
    mix.blend_type = 'MULTIPLY'
    mix.inputs[0].default_value = .24
    links.new(brick.outputs['Color'], mix.inputs[1])
    links.new(ramp.outputs['Color'], mix.inputs[2])
    links.new(mix.outputs[0], shader.inputs['Base Color'])
    shader.location = (560, 110)
    nodes.get('Material Output').location = (850, 110)
    return mat


class Geometry:
    """Collect related architectural pieces into editable, named mesh objects."""

    def __init__(self, name, group, materials):
        self.name = name
        self.group = group
        self.materials = materials
        self.vertices = []
        self.faces = []
        self.assigned = []
        self.smooth = []

    def add(self, vertices, faces, style, smooth=()):
        start = len(self.vertices)
        self.vertices.extend(vertices)
        self.faces.extend(tuple(start + index for index in face) for face in faces)
        self.assigned.extend([style] * len(faces))
        self.smooth.extend(index in smooth for index in range(len(faces)))

    def box(self, x1, x2, y1, y2, z1, z2, style):
        self.add(
            [(x1, y1, z1), (x2, y1, z1), (x2, y2, z1), (x1, y2, z1),
             (x1, y1, z2), (x2, y1, z2), (x2, y2, z2), (x1, y2, z2)],
            [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
            style,
        )

    def centred(self, x, y, z, width, depth, height, style):
        self.box(x-width/2, x+width/2, y-depth/2, y+depth/2, z-height/2, z+height/2, style)

    def column(self, x, y, profile, style, sides=20):
        vertices = [(x + r*cos(2*pi*j/sides), y + r*sin(2*pi*j/sides), z)
                    for z, r in profile for j in range(sides)]
        faces = [tuple(reversed(range(sides)))]
        for row in range(len(profile)-1):
            a, b = row*sides, (row+1)*sides
            for j in range(sides):
                k = (j+1) % sides
                faces.append((a+j, a+k, b+k, b+j))
        faces.append(tuple(range(len(vertices)-sides, len(vertices))))
        self.add(vertices, faces, style, range(1, len(faces)-1))

    def section(self, x1, x2, profile, style):
        vertices = [(x, y, z) for x in (x1, x2) for y, z in profile]
        count = len(profile)
        # The section is clockwise in the Y/Z plane.
        faces = [tuple(range(count)), tuple(reversed(range(count, 2*count)))]
        for i in range(count):
            j = (i + 1) % count
            faces.append((i, i+count, j+count, j))
        self.add(vertices, faces, style)

    def finish(self, bevel=0):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.update()
        obj = bpy.data.objects.new(self.name, mesh)
        self.group.objects.link(obj)
        slots = {name: index for index, name in enumerate(dict.fromkeys(self.assigned))}
        for name in slots:
            mesh.materials.append(self.materials[name])
        for face, style, smooth in zip(mesh.polygons, self.assigned, self.smooth, strict=True):
            face.material_index = slots[style]
            face.use_smooth = smooth
        if bevel:
            edges = obj.modifiers.new('Soft stone edges', 'BEVEL')
            edges.width = bevel
            edges.segments = 2
            edges.harden_normals = True
        return obj


def facade_window(frames, glazing, u, wall, bottom, width, height, *,
                  face='front', columns=2, rows=3, glass='glass', surround=True):
    """A recessed pane, metal mullions and a separate dressed stone surround."""
    top = bottom + height

    def part(builder, a, b, inset1, inset2, z1, z2, style):
        if face == 'front':
            builder.box(a, b, wall-inset2, wall-inset1, z1, z2, style)
        elif face == 'back':
            builder.box(a, b, wall+inset1, wall+inset2, z1, z2, style)
        elif face == 'right':
            builder.box(wall+inset1, wall+inset2, a, b, z1, z2, style)
        else:
            builder.box(wall-inset2, wall-inset1, a, b, z1, z2, style)

    left, right = u-width/2, u+width/2
    part(glazing, left, right, .007, .014, bottom, top, glass)
    edge = .013 if width < .3 else .017
    for a, b in ((left, left+edge), (right-edge, right)):
        part(frames, a, b, .016, .027, bottom, top, 'metal')
    for z in (bottom, top-edge):
        part(frames, left, right, .016, .027, z, z+edge, 'metal')
    for j in range(1, columns):
        step = left + j*width/columns
        part(frames, step-.0045, step+.0045, .016, .027, bottom, top, 'metal')
    for j in range(1, rows):
        step = bottom + j*height/rows
        part(frames, left, right, .016, .026, step-.0045, step+.0045, 'metal')
    if surround:
        part(frames, left-.026, right+.026, .010, .052, bottom-.022, bottom+.008, 'sill')
        part(frames, left-.017, right+.017, .009, .037, top, top+.021, 'sill')
        for a, b in ((left-.016, left), (right, right+.016)):
            part(frames, a, b, .008, .035, bottom, top, 'sill')


def perimeter(builder, half_width, front, back, base, height, width, style):
    builder.box(-half_width, half_width, front, front+width, base, base+height, style)
    builder.box(-half_width, half_width, back-width, back, base, base+height, style)
    builder.box(-half_width, -half_width+width, front+width, back-width, base, base+height, style)
    builder.box(half_width-width, half_width, front+width, back-width, base, base+height, style)


def building(group, mats):
    body = Geometry('01 Masonry and roof', group, mats)
    detail = Geometry('02 Windows and doors', group, mats)
    glass = Geometry('03 Glazing', group, mats)
    columns = Geometry('04 Colonnade — eight limestone columns', group, mats)
    steps = Geometry('05 Steps and balustrades', group, mats)
    crown = Geometry('06 Cornices and carved details', group, mats)
    pole = Geometry('07 Roof flagpole', group, mats)

    body.box(-2.94, 2.94, -1.12, 1.34, 0, .125, 'base')
    body.box(-2.91, 2.91, -1.10, 1.31, .125, .205, 'wall')
    body.box(-2.105, 2.105, -.972, 1.21, .205, 2.279, 'wall')
    body.box(-2.110, 2.110, -.983, 1.220, .205, .283, 'sill')

    for side in (-1, 1):
        x1, x2 = sorted((side*2.038, side*2.866))
        body.box(x1, x2, -1.04, 1.25, .205, 2.051, 'wall')
        for z, depth, h in ((.301, .025, .044), (.819, .017, .030), (1.366, .021, .038),
                            (1.896, .030, .070), (2.039, .061, .065), (2.109, .084, .042)):
            body.box(x1-depth, x2+depth, -1.04-depth, 1.25+depth, z-h/2, z+h/2, 'sill')
        body.box(x1-.012, x2+.012, -1.023, 1.23, 2.097, 2.116, 'roof')
        edge = side*2.866
        for y in (-.72, -.29, .14, .57, 1.0):
            for z, h in ((.329, .441), (.883, .428), (1.436, .401)):
                facade_window(detail, glass, y, edge, z, .231, h,
                              face='left' if side<0 else 'right', columns=2, rows=3)
        for x in (side*2.202, side*2.483, side*2.741):
            for z, h in ((.329, .447), (.883, .428), (1.436, .402)):
                facade_window(detail, glass, x, -1.04, z, .185, h, glass='glass_side')
                facade_window(detail, glass, x, 1.25, z, .186, h, face='back')
        for x in (side*2.070, side*2.873):
            body.centred(x, -1.064, 1.095, .077, .050, 1.586, 'column')

    # Ground-level terrace and continuous stone stair flight.
    body.box(-2.137, 2.137, -1.727, -.859, 0, .350, 'base')
    body.box(-2.138, 2.138, -1.731, -.858, .330, .350, 'sill')
    front, runs, rise, run = -2.34, 14, .025, .0435
    profile = [(front, 0)]
    for i in range(1, runs+1):
        tread = front + (i-1)*run
        profile.extend([(tread, i*rise), (tread+run, i*rise)])
    profile.append((front+runs*run, 0))
    steps.section(-2.041, 2.041, profile, 'step')
    for side in (-1, 1):
        lo, hi = sorted((side*2.007, side*2.143))
        steps.section(lo, hi, [(-2.364, 0), (-2.364, .091), (-1.725, .450),
                                (-1.610, .450), (-1.610, 0)], 'wall')
        steps.section(lo-.016, hi+.016, [(-2.369, .082), (-2.369, .110),
                                           (-1.730, .476), (-1.612, .476),
                                           (-1.612, .447), (-1.725, .447)], 'sill')
        steps.box(lo-.012, hi+.012, -2.387, -2.247, 0, .102, 'sill')

    shafts = [-1.632 + index*(3.264/7) for index in range(8)]
    for x in shafts:
        columns.centred(x, -1.51, .387, .246, .243, .074, 'sill')
        columns.centred(x, -1.51, .418, .228, .222, .025, 'column')
        profile = [(.428,.106), (.439,.108), (.449,.103), (.458,.103),
                   (.468,.096), (.510,.093), (.780,.093), (1.180,.087),
                   (1.575,.080), (1.788,.079), (1.799,.086), (1.808,.088),
                   (1.819,.079), (1.832,.084), (1.866,.102), (1.885,.113),
                   (1.892,.113), (1.902,.108)]
        columns.column(x, -1.51, profile, 'column', sides=28)
        columns.centred(x, -1.51, 1.909, .244, .244, .040, 'sill')
        for notch in range(18):
            angle = 2*pi*notch/18
            crown.centred(x+.094*cos(angle), -1.51+.094*sin(angle), 1.869,
                          .017, .017, .022, 'column')

    # Engaged square piers close the sides of the deep portico.
    for x in (-1.967, 1.967):
        body.centred(x, -1.163, 1.072, .341, .537, 1.444, 'wall')
        crown.centred(x, -1.183, .376, .369, .568, .053, 'sill')
        crown.centred(x, -1.184, 1.831, .362, .556, .081, 'sill')

    # Seven recessed glazed bays and three paired entrance doors.
    for i, (left, right) in enumerate(zip(shafts, shafts[1:])):
        x = (left + right)/2
        for z, h in ((.702, .395), (1.123, .465)):
            facade_window(detail, glass, x, -.971, z, .340, h,
                          columns=4, rows=4, glass='glass_portico')
        facade_window(detail, glass, x, -.974, .355, .295 if i in (1, 3, 5) else .249,
                      .312, columns=2, rows=2, glass='door', surround=False)
        if i in (1, 3, 5):
            for off in (-.016, .016):
                detail.centred(x+off, -1.007, .457, .006, .010, .036, 'bronze')
        crown.centred(x, -.996, .678, .407, .080, .024, 'sill')
        crown.centred(x, -.992, 1.104, .411, .073, .022, 'sill')
    for x in shafts:
        body.centred(x, -.997, 1.067, .083, .067, 1.434, 'wall')

    for x in (-1.74, -1.31, -.88, -.44, 0, .44, .88, 1.31, 1.74):
        for z, h in ((.331,.413), (.812,.414), (1.297,.405)):
            facade_window(detail, glass, x, 1.210, z, .258, h, face='back', columns=3, rows=3)
    for side in (-1, 1):
        for y in (-.74, -.31, .12, .55, .97):
            facade_window(detail, glass, y, side*2.106, 1.455, .234, .294,
                          face='left' if side < 0 else 'right', columns=2, rows=2)

    # The stepped entablature projects over the eight columns.
    for width, front_y, back_y, z1, z2, style in (
        (2.148, -1.712, 1.248, 1.919, 2.015, 'column'),
        (2.192, -1.754, 1.275, 2.015, 2.046, 'sill'),
        (2.158, -1.721, 1.261, 2.046, 2.128, 'wall'),
        (2.209, -1.774, 1.292, 2.128, 2.155, 'sill'),
        (2.251, -1.816, 1.319, 2.155, 2.186, 'column'),
        (2.290, -1.855, 1.355, 2.186, 2.218, 'sill'),
        (2.275, -1.840, 1.341, 2.218, 2.241, 'wall'),
    ):
        crown.box(-width, width, front_y, back_y, z1, z2, style)
    for i in range(64):
        x = -2.164 + i*(4.328/63)
        crown.centred(x, -1.741, 2.104, .032, .049, .045, 'column')
    for side in (-1, 1):
        for i in range(42):
            crown.centred(side*2.158, -1.635+i*.069, 2.104, .051, .033, .044, 'column')
    for i in range(13):
        crown.centred(-2.036+i*.337, -1.508, 1.915, .205, .207, .011, 'soffit')

    # Set-back attic with low ribbon windows, high parapet and flat roof.
    body.box(-2.007, 2.007, -1.335, 1.086, 2.241, 2.661, 'wall')
    for i in range(9):
        x = -1.615 + .404*i
        facade_window(detail, glass, x, -1.335, 2.285, .272, .070, columns=3, rows=1, glass='glass_side')
        facade_window(detail, glass, x, 1.086, 2.285, .272, .070, face='back', columns=3, rows=1)
    body.box(-1.987, 1.987, -1.316, 1.067, 2.656, 2.672, 'roof')
    for width, f, b, z, height in (
        (2.009,-1.338,1.088,2.589,.025), (2.048,-1.378,1.128,2.614,.029),
        (2.074,-1.400,1.153,2.643,.025), (2.101,-1.426,1.178,2.668,.034),
        (2.095,-1.420,1.170,2.702,.030),
    ):
        perimeter(crown, width, f, b, z, height, .091, 'sill')
    for i in range(56):
        crown.centred(-1.970 + i*(3.94/55), -1.345, 2.590, .038, .040, .036, 'column')
    for side in (-1, 1):
        for i in range(32):
            crown.centred(side*2.012, -1.285+i*.074, 2.590, .037, .035, .035, 'column')

    for x in (-.92, .92):
        body.centred(x, .49, 2.697, .479, .303, .079, 'roof')
        crown.centred(x, .49, 2.741, .515, .332, .015, 'sill')
        for i in range(5):
            crown.centred(x-.16+i*.08, .323, 2.705, .043, .012, .036, 'metal')
    pole.column(0, FLAG_ANCHOR[1], [(2.670,.044), (2.690,.041), (2.718,.032),
                                    (2.729,.016), (2.755,.012), (3.381,.007)],
                'pole', sides=18)
    pole.column(0, FLAG_ANCHOR[1], [(3.377,.006), (3.386,.012), (3.393,.013),
                                    (3.402,.009), (3.408,.001)], 'bronze', sides=16)
    for z in (FLAG_ANCHOR[2], FLAG_ANCHOR[2]-FLAG_HEIGHT):
        pole.centred(.005, FLAG_ANCHOR[1], z, .020, .014, .013, 'bronze')

    for geo, bevel in ((body,.006), (detail,.0017), (glass,0), (columns,.002),
                       (steps,.002), (crown,.003), (pole,0)):
        geo.finish(bevel)


def flag_material():
    cloth, shader = material('Flag | Country Flag Diffuse', (.43, .011, .019), .61)
    nodes, links = cloth.node_tree.nodes, cloth.node_tree.links
    uv = nodes.new('ShaderNodeUVMap')
    uv.uv_map = 'CountryFlagUV'
    uv.location = (-560, 110)
    image = bpy.data.images.new('Flag_Preview_Placeholder', width=128, height=96, alpha=True)
    image.generated_color = (.49, .012, .023, 1)
    image.use_fake_user = True
    texture = nodes.new('ShaderNodeTexImage')
    texture.name = 'APDC_Country_Flag'
    texture.label = 'Country Flag Texture • replace this image'
    texture.image = image
    texture.extension = 'EXTEND'
    texture.location = (-310, 130)
    links.new(uv.outputs[0], texture.inputs['Vector'])
    links.new(texture.outputs['Color'], shader.inputs['Base Color'])
    shader.inputs['Sheen Weight'].default_value = .23
    cloth['APDC_texture_binding'] = 'Replace the preview image with the state owner flag DDS on the shared UV.'
    return cloth


def flag_displacement(u, v, phase):
    envelope = u**.88
    wave = 2*pi*(1.45*u - .26*v) - phase
    secondary = 2*pi*(2.36*u + .31*v) + phase
    y = envelope*(.074*sin(wave) + .024*sin(secondary) + .018*sin(phase+.9*u))
    x = envelope*(-.020 + .013*sin(wave+.85))
    z = envelope*(-.043 + .038*sin(phase-2.9*u) + .017*sin(wave+.43)*(v-.2))
    return Vector((x, y, z))


def animated_flag(group):
    rig_data = bpy.data.armatures.new('Roof Flag Skeleton')
    rig = bpy.data.objects.new('Flag.Rig', rig_data)
    group.objects.link(rig)
    rig.location = FLAG_ANCHOR
    rig.show_in_front = False
    rig_data.display_type = 'STICK'
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    root = rig_data.edit_bones.new('flag_root')
    root.head, root.tail = (0, 0, 0), (0, 0, .055)
    for row in range(FLAG_ROWS):
        for col in range(FLAG_COLUMNS):
            bone = rig_data.edit_bones.new(f'cloth_{row}_{col}')
            bone.head = (col*FLAG_WIDTH/(FLAG_COLUMNS-1), 0, -row*FLAG_HEIGHT/(FLAG_ROWS-1))
            bone.tail = bone.head + Vector((0, 0, .027))
            bone.parent = root
    bpy.ops.object.mode_set(mode='OBJECT')
    rig.select_set(False)

    nu, nv = 35, 15
    vertices = [(u*FLAG_WIDTH/nu, 0, -v*FLAG_HEIGHT/nv) for v in range(nv+1) for u in range(nu+1)]
    faces = []
    for v in range(nv):
        for u in range(nu):
            i = v*(nu+1)+u
            faces.append((i, i+1, i+nu+2, i+nu+1))
    mesh = bpy.data.meshes.new('Country Flag Fabric')
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    uv = mesh.uv_layers.new(name='CountryFlagUV')
    for polygon in mesh.polygons:
        polygon.use_smooth = True
        for li in polygon.loop_indices:
            vi = mesh.loops[li].vertex_index
            v, u = divmod(vi, nu+1)
            uv.data[li].uv = (u/nu, 1-v/nv)
    obj = bpy.data.objects.new('Flag.Cloth', mesh)
    group.objects.link(obj)
    obj.parent = rig
    obj.data.materials.append(flag_material())
    groups = {(row, col): obj.vertex_groups.new(name=f'cloth_{row}_{col}')
              for row in range(FLAG_ROWS) for col in range(FLAG_COLUMNS)}
    for vi in range(len(vertices)):
        v, u = divmod(vi, nu+1)
        gy, gx = v*(FLAG_ROWS-1)/nv, u*(FLAG_COLUMNS-1)/nu
        j, i = min(floor(gy), FLAG_ROWS-2), min(floor(gx), FLAG_COLUMNS-2)
        for row, wy in ((j, 1-(gy-j)), (j+1, gy-j)):
            for col, wx in ((i, 1-(gx-i)), (i+1, gx-i)):
                if wx*wy > 1e-9:
                    groups[(row, col)].add([vi], wx*wy, 'REPLACE')
    skin = obj.modifiers.new('Flag wind armature', 'ARMATURE')
    skin.object = rig
    skin.use_vertex_groups = True
    obj['APDC_flag_anchor'] = FLAG_ANCHOR
    obj['APDC_flag_uv'] = 'Full image, u=0 is the fixed hoist and v=1 is the upper edge.'
    obj['APDC_flag_source'] = 'gfx/flags, resolved by the building owner when integrated.'
    for row in range(FLAG_ROWS):
        for col in range(1, FLAG_COLUMNS):
            bone = rig.pose.bones[f'cloth_{row}_{col}']
            inverse = bone.bone.matrix_local.to_3x3().inverted()
            for frame in range(1, SCENE_FRAMES+2, 2):
                phase = 2*pi*((frame-1) % SCENE_FRAMES)/SCENE_FRAMES
                bone.location = inverse @ flag_displacement(col/(FLAG_COLUMNS-1), row/(FLAG_ROWS-1), phase)
                bone.keyframe_insert(data_path='location', frame=frame, group=bone.name)
    action = rig.animation_data.action
    action.name = 'APDC Roof Flag — Wind Loop'
    action.use_fake_user = True
    for curve in action.fcurves:
        for point in curve.keyframe_points:
            point.interpolation = 'LINEAR'
        curve.modifiers.new('CYCLES')
    return obj


def aim(obj, point):
    obj.rotation_euler = (Vector(point) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def stage(group):
    scene = bpy.context.scene
    world = bpy.data.worlds.new('Clear overcast sky')
    world.use_nodes = True
    sky = (.30, .56, .92)
    sky_strength = .56
    world.node_tree.nodes.get('Background').inputs[0].default_value = (*sky, 1)
    world.node_tree.nodes.get('Background').inputs[1].default_value = sky_strength
    scene.world = world
    paving, shader = material('Preview limestone court', (.34,.351,.346), .84)
    nodes, links = paving.node_tree.nodes, paving.node_tree.links
    tex = nodes.new('ShaderNodeTexCoord')
    tile = nodes.new('ShaderNodeTexBrick')
    tile.inputs['Scale'].default_value = 1
    tile.inputs['Mortar Size'].default_value = .0026
    tile.inputs['Brick Width'].default_value = .47
    tile.inputs['Row Height'].default_value = .46
    tile.inputs['Color1'].default_value = (.345,.361,.355,1)
    tile.inputs['Color2'].default_value = (.301,.316,.321,1)
    tile.inputs['Mortar'].default_value = (.233,.247,.258,1)
    tile.offset = 0
    links.new(tex.outputs['Object'], tile.inputs['Vector'])
    links.new(tile.outputs['Color'], shader.inputs['Base Color'])
    # Fade the distant preview court into the sky, leaving the building geometry clean.
    axis = nodes.new('ShaderNodeSeparateXYZ')
    links.new(tex.outputs['Object'], axis.inputs[0])
    distance = nodes.new('ShaderNodeMapRange')
    distance.interpolation_type = 'SMOOTHSTEP'
    distance.inputs['From Min'].default_value = 2.45
    distance.inputs['From Max'].default_value = 12
    links.new(axis.outputs['Y'], distance.inputs[0])
    haze = nodes.new('ShaderNodeEmission')
    haze.inputs[0].default_value = (*tuple(c*sky_strength for c in sky), 1)
    mix = nodes.new('ShaderNodeMixShader')
    links.new(distance.outputs[0], mix.inputs[0])
    links.new(shader.outputs[0], mix.inputs[1])
    links.new(haze.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], nodes.get('Material Output').inputs['Surface'])
    geo = Geometry('Preview court | separate from building', group, {'paving':paving})
    geo.box(-200, 200, -200, 200, -.036, -.003, 'paving')
    geo.finish()

    def light(name, kind, location, point, colour, energy, radius):
        data = bpy.data.lights.new(name, kind)
        data.color = colour
        data.energy = energy
        if kind == 'SUN':
            data.angle = radius
        else:
            data.shape = 'DISK'
            data.size = radius
        obj = bpy.data.objects.new(name, data)
        group.objects.link(obj)
        obj.location = location
        aim(obj, point)

    light('Sunlight', 'SUN', (-4.8, -4, 7), (0, 0, 0), (1,.882,.741), 2.20, .075)
    light('Sky reflection', 'AREA', (1.0,-5.5,4.9), (0,0,1.5), (.72,.82,1), 240, 5.0)
    light('Roof fill', 'AREA', (2.4,3,6), (0,0,1.4), (.60,.76,1), 200, 4.5)

    def camera(name, location, point, focal_length, ortho=None):
        data = bpy.data.cameras.new(name)
        data.lens = focal_length
        if ortho:
            data.type = 'ORTHO'
            data.ortho_scale = ortho
        obj = bpy.data.objects.new(name, data)
        group.objects.link(obj)
        obj.location = location
        aim(obj, point)
        return obj

    hero = camera('Camera | Front', (.38,-11.95,2.86), (0,-.16,1.56), 59)
    camera('Camera | Three-quarter', (7.7,-10.5,6.6), (0,-.27,1.41), 54, 7.14)
    camera('Camera | Roof Flag', (.91,-4.1,3.32), (.168,-.25,3.029), 108)
    scene.camera = hero
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = .15
    scene.view_settings.gamma = 1
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.eevee.taa_render_samples = 32
    scene.eevee.use_raytracing = True
    scene.render.resolution_x = 1320
    scene.render.resolution_y = 924
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.film_transparent = False


def verify_bounds(model, cloth):
    scene = bpy.context.scene
    low = [float('inf')] * 3
    high = [-float('inf')] * 3

    def measure(obj, depsgraph):
        evaluated = obj.evaluated_get(depsgraph)
        vertices = [evaluated.matrix_world @ vertex.co for vertex in evaluated.data.vertices]
        for axis in range(3):
            low[axis] = min(low[axis], min(p[axis] for p in vertices))
            high[axis] = max(high[axis], max(p[axis] for p in vertices))
        return vertices

    depsgraph = bpy.context.evaluated_depsgraph_get()
    triangle_count = 0
    for obj in model.objects:
        measure(obj, depsgraph)
        obj.data.calc_loop_triangles()
        triangle_count += len(obj.data.loop_triangles)
    keys = {}
    hoist = list(range(0, len(cloth.data.vertices), 36))
    hoist_rest = [cloth.matrix_world @ cloth.data.vertices[index].co for index in hoist]
    max_slip = 0
    for frame in range(1, SCENE_FRAMES+2):
        scene.frame_set(frame)
        vertices = measure(cloth, bpy.context.evaluated_depsgraph_get())
        if frame in (1, 19, 37, SCENE_FRAMES+1):
            keys[frame] = vertices
        max_slip = max(max_slip, max((vertices[index]-rest).length
                                    for index, rest in zip(hoist, hoist_rest, strict=True)))
    frame_match = max((a-b).length for a,b in zip(keys[1],keys[SCENE_FRAMES+1],strict=True))
    motion = max((a-b).length for a,b in zip(keys[1],keys[37],strict=True))
    dimensions = [high[0]-low[0], high[2]-low[2], high[1]-low[1]]
    assert all(d <= bound for d,bound in zip(dimensions,(6,4,6),strict=True)), dimensions
    assert max_slip < 1e-6 and frame_match < 1e-6 and motion > .06
    return {'native_dimensions_x_y_z': [round(x,5) for x in dimensions],
            'native_dimensions_include_animated_flag': True, 'front_axis_blender': '-Y',
            'ground_level_blender_z': 0, 'static_source_triangles_before_bevel': triangle_count,
            'flag_source_triangles': len(cloth.data.polygons)*2, 'flag_animation_source_frames': [1, SCENE_FRAMES+1],
            'playback_frames': SCENE_FRAMES, 'fps': 24, 'loop_endpoint_error': frame_match,
            'hoist_max_displacement': max_slip, 'flag_motion_between_opposite_frames': motion,
            'flag_anchor_blender_x_y_z': list(FLAG_ANCHOR), 'flag_texture_uv': 'CountryFlagUV',
            'flag_texture_aspect_width_to_height': [82, 52]}


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    model = collection('01 Government Building')
    flag = collection('02 Animated Roof Flag')
    preview = collection('03 Preview Only')
    mats = {
        'wall': stone('Ashlar limestone', (.590,.565,.516), courses=True),
        'column': stone('Cut ivory limestone', (.700,.673,.616)),
        'sill': stone('Dressed limestone moulding', (.575,.549,.501)),
        'step': stone('Granite entry treads', (.392,.390,.364)),
        'base': stone('Granite plinth', (.452,.442,.409)),
        'roof': material('Slate roof membrane', (.165,.183,.187), .87)[0],
        'soffit': stone('Portico coffers', (.418,.400,.365)),
        'glass': material('Blue architectural glass', (.029,.074,.103), .23, .35)[0],
        'glass_side': material('Slightly reflective window glass', (.028,.080,.118), .25, .32)[0],
        'glass_portico': material('Glazed portico window', (.022,.053,.071), .29, .30)[0],
        'door': material('Shaded glass doors', (.041,.060,.057), .28, .21)[0],
        'metal': material('Dark bronze window frames', (.033,.038,.038), .37, .57)[0],
        'pole': material('Satin steel flagpole', (.594,.634,.655), .29, .68)[0],
        'bronze': material('Bronze fastenings', (.359,.229,.088), .31, .68)[0],
    }
    building(model, mats)
    cloth = animated_flag(flag)
    stage(preview)
    scene = bpy.context.scene
    scene.name = 'APDC | 政府大楼'
    scene.frame_start, scene.frame_end = 1, SCENE_FRAMES
    scene.timeline_markers.new('WIND LOOP START', frame=1)
    scene.timeline_markers.new('72 playback frames · frame 73 repeats frame 1', frame=SCENE_FRAMES+1)
    report = verify_bounds(model, cloth)
    scene.frame_set(13)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.region_3d.view_perspective = 'CAMERA'
                space.overlay.show_overlays = False
                space.shading.color_type = 'MATERIAL'
    scene['APDC_asset'] = 'Government Building'
    scene['APDC_export'] = 'Use model and flag collections. The preview collection is a render stage.'
    scene['APDC_coordinates'] = 'Blender X width, Y depth, Z up; export as native X, Z, Y with normal/winding conversion.'
    scene['APDC_flag'] = 'Separate rig and one image material. Export the loop reusing the country-independent flag mesh and UV.'
    OUTPUT.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT/'APDC_government_building.blend'), compress=True)
    (OUTPUT/'model-validation.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print('APDC_GOVERNMENT_BUILDING', report, flush=True)


def render(args):
    scene = bpy.context.scene
    scene.camera = bpy.data.objects[args.camera]
    if args.flag_image:
        flag = bpy.data.objects['Flag.Cloth'].active_material
        flag.node_tree.nodes['APDC_Country_Flag'].image = bpy.data.images.load(
            str(Path(args.flag_image).resolve()), check_existing=True)
    scene.render.resolution_x = args.width
    scene.render.resolution_y = args.height
    scene.render.image_settings.file_format = 'PNG'
    scene.eevee.taa_render_samples = args.samples
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(target)
    if args.sequence:
        scene.eevee.use_raytracing = False
        scene.frame_start, scene.frame_end = 1, SCENE_FRAMES
        bpy.ops.render.render(animation=True)
    else:
        scene.frame_set(args.frame)
        bpy.ops.render.render(write_still=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--render', action='store_true')
    parser.add_argument('--sequence', action='store_true')
    parser.add_argument('--camera', default='Camera | Front')
    parser.add_argument('--output')
    parser.add_argument('--flag-image', type=Path)
    parser.add_argument('--frame', type=int, default=13)
    parser.add_argument('--width', type=int, default=1320)
    parser.add_argument('--height', type=int, default=924)
    parser.add_argument('--samples', type=int, default=32)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    if args.render:
        render(args)
    else:
        build()


if __name__ == '__main__':
    main()
