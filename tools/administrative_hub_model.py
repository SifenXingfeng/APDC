"""Build the editable APDC Administrative Hub from the approved front reference."""

import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector


sys.path.insert(0, str(Path(__file__).resolve().parent))
from government_building_model import Geometry, ROOT, aim, collection, facade_window, material, perimeter, stage, stone


OUTPUT = ROOT / 'art_source/administrative_hub'
FRONT = -1.055
BACK = 1.245
WALL_BASE = .195
FLOORS = tuple(.500 + n*.193 for n in range(6))
ENTRY_PIERS = (-.930, -.490, .490, .930)


def tinted_glass(name, tint, roughness=.23):
    mat, shader = material(name, tint, roughness, .31)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    position = nodes.new('ShaderNodeNewGeometry')
    position.location = (-650, 130)
    stretch = nodes.new('ShaderNodeVectorMath')
    stretch.operation = 'MULTIPLY'
    stretch.inputs[1].default_value = (1.5, 1.5, 8.0)
    stretch.location = (-430, 130)
    links.new(position.outputs['Position'], stretch.inputs[0])
    clouds = nodes.new('ShaderNodeTexNoise')
    clouds.location = (-215, 130)
    clouds.inputs['Scale'].default_value = 2.1
    clouds.inputs['Detail'].default_value = 2.0
    links.new(stretch.outputs[0], clouds.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.location = (10, 120)
    ramp.color_ramp.elements[0].position = .18
    ramp.color_ramp.elements[0].color = (*tuple(c*.70 for c in tint), 1)
    ramp.color_ramp.elements[1].position = .80
    ramp.color_ramp.elements[1].color = (*tuple(min(c*1.30, 1) for c in tint), 1)
    links.new(clouds.outputs['Fac'], ramp.inputs['Fac'])
    links.new(ramp.outputs['Color'], shader.inputs['Base Color'])
    shader.inputs['Coat Weight'].default_value = .25
    shader.inputs['Coat Roughness'].default_value = .22
    shader.location = (280, 100)
    nodes.get('Material Output').location = (590, 100)
    return mat


def materials():
    result = {
        'wall': stone('Ivory limestone | ashlar', (.586, .562, .505), courses=True),
        'column': stone('Ivory limestone | dressed stone', (.638, .617, .561)),
        'sill': stone('Light granite reveals', (.520, .522, .501)),
        'step': stone('Brushed granite treads', (.407, .414, .412)),
        'base': stone('Granite foundation', (.464, .462, .435)),
        'metal': material('Graphite window frames', (.047, .061, .071), .37, .60)[0],
        'roof': material('Grey standing-seam roof', (.239, .283, .316), .65, .12)[0],
        'fascia': material('Slate blue metal fascia', (.204, .267, .326), .48, .42)[0],
        'reveal': material('Dark metal soffit', (.115, .151, .163), .51, .22)[0],
        'joint': material('Recessed metal joints', (.086, .112, .132), .58, .28)[0],
        'door': tinted_glass('Recessed entrance glazing', (.033, .101, .118), .25),
        'hardware': material('Brushed steel entrance hardware', (.43, .46, .46), .29, .73)[0],
    }
    for n, tint in enumerate(((.036, .107, .192), (.051, .145, .245),
                              (.058, .164, .264), (.042, .123, .225))):
        result[f'window_{n}'] = tinted_glass(f'Blue glazing {n+1}', tint)
    return result


def ribbon_panes(glazing, frames, x1, x2, wall_y, z1, z2, columns, rows, *, rear=False, variant=0):
    """Continuous curtain wall with individual glazed panels and external mullions."""
    direction = 1 if rear else -1

    def panel(builder, xa, xb, inset, za, zb, key, thickness=.012):
        y1, y2 = sorted((wall_y+direction*inset, wall_y+direction*(inset+thickness)))
        builder.box(xa, xb, y1, y2, za, zb, key)

    dx, dz = (x2-x1)/columns, (z2-z1)/rows
    for row in range(rows):
        for col in range(columns):
            x, z = x1 + col*dx, z1 + row*dz
            tint = (row*7 + col*3 + (row*col) % 5 + variant) % 4
            panel(glazing, x, x+dx, .008, z, z+dz, f'window_{tint}', .008)
    for column in range(columns+1):
        x = x1 + column*dx
        width = .008 if column in (0, columns) else .0045
        panel(frames, x-width, x+width, .016, z1, z2, 'metal')
    for row in range(rows+1):
        z = z1 + row*dz
        width = .0065 if row % 2 == 0 else .004
        panel(frames, x1, x2, .017, z-width, z+width, 'metal')


def steps_and_terrace(steps, body):
    body.box(-2.945, 2.945, -1.21, 1.39, 0, .102, 'base')
    body.box(-2.903, 2.903, -1.16, 1.35, .102, WALL_BASE, 'wall')
    terrace_front = -1.707
    body.box(-1.640, 1.640, terrace_front, FRONT, 0, WALL_BASE-.014, 'base')
    body.box(-1.649, 1.649, terrace_front, FRONT+.003, WALL_BASE-.014, WALL_BASE, 'sill')

    y, z = -2.397, 0
    profile = [(y, z)]
    for count, run, landing in ((6, .053, .060), (6, .052, 0)):
        for _ in range(count):
            z += WALL_BASE / 12
            profile.extend(((y, z), (y+run, z)))
            y += run
        if landing:
            y += landing
            profile.append((y, z))
    profile.append((y, 0))
    steps.section(-1.595, 1.595, profile, 'step')
    for side in (-1, 1):
        left, right = sorted((side*1.587, side*1.930))
        steps.box(left, right, -2.357, -1.215, 0, .124, 'wall')
        steps.box(left-.015, right+.015, -2.373, -1.197, .124, .149, 'sill')
        left, right = sorted((side*1.892, side*2.720))
        steps.box(left, right, -1.889, -1.172, 0, .113, 'wall')
        steps.box(left-.014, right+.014, -1.901, -1.165, .113, .138, 'sill')


def side_wings(body, frames, glazing, trims):
    for side in (-1, 1):
        near, far = sorted((side*1.022, side*2.890))
        body.box(near, far, FRONT, BACK, WALL_BASE, 1.808, 'wall')
        for a, b in ((2.268, 2.516), (2.643, 2.918)):
            x1, x2 = sorted((side*a, side*b))
            body.box(x1, x2, FRONT-.047, BACK+.013, WALL_BASE, 1.810, 'column')
        outer_x = side*2.902
        body.box(outer_x-.026, outer_x+.022, FRONT+.012, BACK+.008, WALL_BASE, 1.816, 'wall')
        for a, b, f, h, top in ((2.256, 2.931, -.030, 1.813, 1.857), (2.268, 2.920, -.019, 1.851, 1.868)):
            x1, x2 = sorted((side*a, side*b))
            trims.box(x1, x2, FRONT+f, BACK+.029, h, top, 'fascia')

        for index in range(7):
            x = side*(1.078 + index*.169)
            for floor, bottom in enumerate(FLOORS):
                finish = f'window_{(index*3+floor*7+side) % 4}'
                facade_window(frames, glazing, x, FRONT, bottom, .112, .144, columns=3, rows=2,
                              glass=finish, surround=False)
                trims.centred(x, FRONT-.016, bottom-.014, .129, .026, .014, 'sill')
                trims.centred(x, FRONT-.012, bottom-.036, .126, .018, .027, 'fascia')
                facade_window(frames, glazing, x, BACK, bottom, .112, .142, face='back', columns=2, rows=2,
                              glass=finish, surround=False)
            facade_window(frames, glazing, x, FRONT, .217, .123, .188, columns=2, rows=2,
                          glass='window_0', surround=False)
        for i in range(8):
            x = side*(.998+i*.169)
            trims.centred(x, FRONT-.010, 1.052, .053, .047, 1.177, 'column')
            trims.centred(x, BACK+.009, 1.052, .045, .038, 1.177, 'column')
        left, right = sorted((side*2.526, side*2.638))
        ribbon_panes(glazing, frames, left, right, FRONT, .487, 1.646, 2, 12, variant=side)
        ribbon_panes(glazing, frames, left, right, BACK, .234, 1.646, 2, 14, rear=True, variant=side)

        # Return elevations continue the gridded office façade.
        side_x = side*2.928
        for index, y in enumerate((-.76, -.42, -.08, .26, .60, .94)):
            for floor, z in enumerate((.220, *FLOORS)):
                facade_window(frames, glazing, y, side_x, z, .190, .145 if floor else .184,
                              face='left' if side < 0 else 'right', columns=2, rows=2,
                              glass=f'window_{(index+floor*3) % 4}', surround=False)
            trims.centred(side_x, y+.129, 1.033, .014, .056, 1.212, 'column')


def central_facade(body, frames, glazing, trims):
    body.box(-1.039, 1.039, FRONT, BACK, .865, 1.807, 'wall')
    body.box(-1.041, 1.041, FRONT+.120, BACK, WALL_BASE, .865, 'reveal')
    panels = ((-.879, -.601, 5), (-.472, .472, 16), (.601, .879, 5))
    for i, (x1, x2, columns) in enumerate(panels):
        ribbon_panes(glazing, frames, x1, x2, FRONT, .822, 1.641, columns, 10, variant=2*i)
        ribbon_panes(glazing, frames, x1, x2, BACK, .244, 1.637, columns, 15, rear=True, variant=i+1)
    for x, width in ((-.965, .113), (-.537, .105), (.537, .105), (.965, .113)):
        trims.centred(x, FRONT-.022, 1.239, width, .082, .864, 'column')
    for x in (-.284, .294):
        trims.centred(x, FRONT-.034, 1.239, .014, .055, .821, 'fascia')
    for left, right in ((-2.269, -.936), (.936, 2.269)):
        trims.box(left, right, FRONT-.036, FRONT+.009, .415, .477, 'sill')
    for x1, x2 in ((-1.0, -.731), (-.681, -.432), (-.387, .387), (.432, .681), (.731, 1.0)):
        center, width = (x1+x2)/2, x2-x1
        facade_window(frames, glazing, center, FRONT+.119, .212, width, .340, columns=4, rows=2,
                      glass='door', surround=False)
        facade_window(frames, glazing, center, FRONT+.119, .554, width, .097, columns=4, rows=1,
                      glass='window_1', surround=False)
    for pair in (-.191, .191):
        for side in (-1, 1):
            frames.centred(pair + side*.018, FRONT+.087, .342, .006, .014, .053, 'hardware')


def roof_and_entry(body, frames, glazing, trims, entry):
    # Full-width blue bands, recessed top storey and oversailing main roof.
    for left, right, f, b, low, high, key in (
        (-2.269, 2.269, FRONT-.055, BACK+.036, 1.653, 1.702, 'column'),
        (-2.289, 2.289, FRONT-.071, BACK+.051, 1.702, 1.747, 'sill'),
        (-2.309, 2.309, FRONT-.085, BACK+.063, 1.747, 1.806, 'fascia'),
    ):
        trims.box(left, right, f, b, low, high, key)
    for i in range(61):
        x = -2.239+i*.0746
        trims.centred(x, FRONT-.087, 1.776, .0028, .006, .045, 'joint')
    body.box(-2.302, 2.302, FRONT+.079, BACK-.077, 1.803, 2.032, 'wall')
    for front_y, rear in ((FRONT+.075, False), (BACK-.073, True)):
        ribbon_panes(glazing, frames, -2.260, 2.260, front_y, 1.813, 1.993, 50, 2,
                      rear=rear, variant=1 if rear else 0)
        for i in range(27):
            x = -2.259 + i*(4.518/26)
            offset = .016 if rear else -.016
            trims.centred(x, front_y+offset, 1.906, .052, .053, .187, 'column')
    for side in (-1, 1):
        for i, y in enumerate((-.77, -.50, -.23, .04, .31, .58, .85, 1.04)):
            facade_window(frames, glazing, y, side*2.306, 1.823, .135, .149, columns=2, rows=2,
                          glass=f'window_{i % 4}', face='left' if side<0 else 'right', surround=False)
    trims.box(-2.443, 2.443, FRONT-.178, BACK+.144, 1.987, 2.043, 'reveal')
    trims.box(-2.556, 2.556, FRONT-.233, BACK+.192, 2.042, 2.092, 'fascia')
    body.box(-2.517, 2.517, FRONT-.199, BACK+.165, 2.088, 2.101, 'roof')
    perimeter(trims, 2.556, FRONT-.233, BACK+.192, 2.092, .024, .032, 'fascia')
    for i in range(74):
        x = -2.525 + i*(5.05/73)
        trims.centred(x, FRONT-.235, 2.068, .003, .005, .041, 'joint')
    for i in range(17):
        x = -2.3 + i*.2875
        trims.centred(x, .18, 2.102, .0037, 2.55, .0020, 'joint')
    for x in (-.92, .92):
        body.centred(x, .66, 2.113, .434, .287, .023, 'roof')
        trims.centred(x, .66, 2.125, .455, .304, .009, 'fascia')

    # Framed steel canopy over four square limestone entrance piers.
    for x in ENTRY_PIERS:
        entry.centred(x, -1.588, .503, .142, .181, .616, 'column')
        entry.centred(x, -1.588, .208, .149, .188, .031, 'sill')
        entry.centred(x, -1.588, .796, .151, .189, .037, 'sill')
    entry.box(-1.021, 1.021, -1.685, FRONT+.071, .805, .843, 'column')
    entry.section(-1.101, 1.101, [(-1.822, .884), (-1.822, .943),
                                  (FRONT+.035, .943), (FRONT+.035, .831),
                                  (-1.733, .831)], 'reveal')
    entry.box(-1.167, 1.167, -1.827, FRONT+.040, .903, .974, 'fascia')
    entry.box(-1.176, 1.176, -1.835, FRONT+.050, .972, .986, 'sill')
    for i in range(39):
        x = -1.145 + i*(2.29/38)
        entry.centred(x, -1.831, .938, .003, .009, .057, 'joint')
    for x in (-.775, -.389, 0, .389, .775):
        for y in (-1.602, -1.323):
            entry.centred(x, y, .833, .036, .022, .004, 'sill')


def build_model(group):
    mats = materials()
    masonry = Geometry('01 Main structure and recessed wings', group, mats)
    frames = Geometry('02 Graphite window frames', group, mats)
    glazing = Geometry('03 Blue glass and entrance doors', group, mats)
    trims = Geometry('04 Stone bands, roof eaves and pilasters', group, mats)
    entry = Geometry('05 Four-pier entrance canopy', group, mats)
    steps = Geometry('06 Entrance steps and terraces', group, mats)
    steps_and_terrace(steps, masonry)
    side_wings(masonry, frames, glazing, trims)
    central_facade(masonry, frames, glazing, trims)
    roof_and_entry(masonry, frames, glazing, trims, entry)
    for part, width in ((masonry,.006), (frames,.0011), (glazing,0), (trims,.0023),
                        (entry,.003), (steps,.0018)):
        part.finish(width)


def dimensions(group):
    graph = bpy.context.evaluated_depsgraph_get()
    points = []
    faces = 0
    for original in group.objects:
        obj = original.evaluated_get(graph)
        points.extend(obj.matrix_world @ vert.co for vert in obj.data.vertices)
        original.data.calc_loop_triangles()
        faces += len(original.data.loop_triangles)
    lower = [min(v[axis] for v in points) for axis in range(3)]
    upper = [max(v[axis] for v in points) for axis in range(3)]
    measured = [upper[axis]-lower[axis] for axis in (0, 2, 1)]
    assert all(0 < axis <= bound for axis, bound in zip(measured, (6,4,6), strict=True))
    assert abs(lower[2]) < 1e-7
    return {'native_dimensions_x_y_z': [round(d, 5) for d in measured],
            'static_source_triangles_before_bevel': faces, 'entry_piers': len(ENTRY_PIERS),
            'main_office_window_rows': len(FLOORS), 'front_axis_blender': '-Y',
            'ground_level_blender_z': 0, 'objects': [item.name for item in group.objects]}


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    model = collection('01 Administrative Hub')
    preview = collection('02 Preview Only')
    build_model(model)
    stage(preview)
    bpy.data.objects.remove(bpy.data.objects['Camera | Roof Flag'], do_unlink=True)
    scene = bpy.context.scene
    scene.name = 'APDC | 行政中枢'
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 880
    scene.camera.location = (.20, -12.55, 1.97)
    scene.camera.data.lens = 65
    aim(scene.camera, (0,-.18,.98))
    angle = bpy.data.objects['Camera | Three-quarter']
    angle.location = (6.8,-11.25,5.2)
    aim(angle, (0,-.20,.91))
    angle.data.ortho_scale = 7.19
    scene['APDC_asset'] = '行政中枢 | Administrative Hub'
    scene['APDC_coordinates'] = 'Blender X width, Y depth, Z up; native axes X, Z, Y.'
    scene['APDC_export'] = 'The Administrative Hub collection contains the source geometry.'
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.region_3d.view_perspective = 'CAMERA'
                space.overlay.show_overlays = False
                space.shading.color_type = 'MATERIAL'
    result = dimensions(model)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT/'APDC_administrative_hub.blend'), compress=True)
    (OUTPUT/'model-validation.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print('APDC_ADMINISTRATIVE_HUB', result, flush=True)


def render(target):
    scene = bpy.context.scene
    target.mkdir(parents=True, exist_ok=True)
    scene.eevee.taa_render_samples = 112
    for camera, filename in (('Camera | Front', 'administrative-hub.png'),
                             ('Camera | Three-quarter', 'administrative-hub-angle.png')):
        scene.camera = bpy.data.objects[camera]
        scene.render.filepath = str(target / filename)
        bpy.ops.render.render(write_still=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--render', type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    if args.render:
        render(args.render)
    else:
        build()


if __name__ == '__main__':
    main()
