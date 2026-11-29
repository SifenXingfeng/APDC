"""Build an editable full-density pollution cloud and render a white-background preview.

This is an art source/preview generator. It never installs game runtime content.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'art_source/pollution_cloud'
FPS = 24
FRAMES = 288
SIZE = (1600, 900)
FLASH_FRAMES = (62, 173, 250)


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--stage', choices=('build', 'still', 'render', 'quiet', 'encode', 'verify'), default='build')
    p.add_argument('--output', type=Path, default=Path('D:/Desktop/APDC 污染云模型预览'))
    p.add_argument('--blender', type=Path)
    p.add_argument('--frame', type=int, default=31)
    p.add_argument('--engine', choices=('eevee', 'cycles'), default='eevee')
    p.add_argument('--internal', action='store_true')
    return p.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--internal' in sys.argv and '--' in sys.argv else None)


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', 'utf8')


def build_scene():
    import bpy
    from mathutils import Vector
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.eevee.taa_render_samples = 32
    scene.eevee.volumetric_samples = 128
    scene.eevee.volumetric_tile_size = '4'
    scene.eevee.use_volumetric_shadows = True
    scene.eevee.volumetric_shadow_samples = 32
    scene.eevee.volumetric_start = 12
    scene.eevee.volumetric_end = 34
    scene.render.resolution_x, scene.render.resolution_y = SIZE
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = 1, FRAMES
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.image_settings.color_depth = '8'
    scene.render.image_settings.compression = 25
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = 0
    scene.world.use_nodes = True
    scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (1, 1, 1, 1)
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .55
    scene['APDC_art_only'] = True
    scene['APDC_full_density'] = 1.0
    scene['APDC_game_runtime_installed'] = False
    scene['description'] = 'Dark green pollution smoke, full-density state, soft wisps, internal lightning.'

    def node(nt, kind, name=None):
        n = nt.nodes.new(kind)
        if name:
            n.label = n.name = name
        return n

    def volume_material(index, density, phase):
        mat = bpy.data.materials.new(f'Pollution_Volume_{index:02}')
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        link = nt.links.new
        out = node(nt, 'ShaderNodeOutputMaterial')
        vol = node(nt, 'ShaderNodeVolumePrincipled')
        vol.inputs['Color'].default_value = (.10, .25, .13, 1)
        vol.inputs['Anisotropy'].default_value = .20
        vol.inputs['Density Attribute'].default_value = ''
        link(vol.outputs['Volume'], out.inputs['Volume'])
        coords = node(nt, 'ShaderNodeTexCoord')
        animated = node(nt, 'ShaderNodeVectorMath', 'Rolling_cloud_domain')
        animated.operation = 'ADD'
        link(coords.outputs['Object'], animated.inputs[0])
        coarse = node(nt, 'ShaderNodeTexNoise', 'Billow_deformation')
        coarse.noise_dimensions = '4D'
        coarse.inputs['Scale'].default_value = 1.9
        coarse.inputs['Detail'].default_value = 3.7
        coarse.inputs['Roughness'].default_value = .68
        coarse.inputs['Distortion'].default_value = .28
        link(animated.outputs['Vector'], coarse.inputs['Vector'])
        cent = node(nt, 'ShaderNodeVectorMath')
        cent.operation = 'SUBTRACT'
        cent.inputs[1].default_value = (.5, .5, .5)
        link(coarse.outputs['Color'], cent.inputs[0])
        warp = node(nt, 'ShaderNodeVectorMath')
        warp.operation = 'SCALE'
        warp.inputs['Scale'].default_value = .65
        link(cent.outputs[0], warp.inputs[0])
        warped = node(nt, 'ShaderNodeVectorMath')
        warped.operation = 'ADD'
        link(coords.outputs['Object'], warped.inputs[0])
        link(warp.outputs[0], warped.inputs[1])
        length = node(nt, 'ShaderNodeVectorMath')
        length.operation = 'LENGTH'
        link(warped.outputs[0], length.inputs[0])
        feather = node(nt, 'ShaderNodeMapRange', 'Feathered_volume_boundary')
        feather.interpolation_type = 'SMOOTHERSTEP'
        feather.clamp = True
        feather.inputs['From Min'].default_value = .42
        feather.inputs['From Max'].default_value = .99
        feather.inputs['To Min'].default_value = 1
        feather.inputs['To Max'].default_value = 0
        link(length.outputs['Value'], feather.inputs['Value'])
        fine = node(nt, 'ShaderNodeTexNoise', 'Turbulent_density')
        fine.noise_dimensions = '4D'
        fine.inputs['Scale'].default_value = 3.1
        fine.inputs['Detail'].default_value = 4
        fine.inputs['Roughness'].default_value = .70
        link(animated.outputs[0], fine.inputs['Vector'])
        remap = node(nt, 'ShaderNodeMapRange')
        remap.clamp = True
        remap.interpolation_type = 'SMOOTHSTEP'
        remap.inputs['From Min'].default_value = .37
        remap.inputs['From Max'].default_value = .69
        link(fine.outputs['Fac'], remap.inputs['Value'])
        product = node(nt, 'ShaderNodeMath')
        product.operation = 'MULTIPLY'
        link(feather.outputs[0], product.inputs[0])
        link(remap.outputs[0], product.inputs[1])
        strength = node(nt, 'ShaderNodeMath', 'Full_density_state')
        strength.operation = 'MULTIPLY'
        strength.inputs[1].default_value = density
        link(product.outputs[0], strength.inputs[0])
        link(strength.outputs[0], vol.inputs['Density'])
        for f in range(1, FRAMES + 2, 12):
            t = 2 * math.pi * (f - 1) / FRAMES
            animated.inputs[1].default_value = (.27 * math.cos(t + phase), .27 * math.sin(t + phase), .11 * math.sin(t - phase))
            animated.inputs[1].keyframe_insert('default_value', frame=f)
            for noise, offset in ((coarse, .28), (fine, .47)):
                noise.inputs['W'].default_value = index * 2.17 + offset * math.sin(t + phase)
                noise.inputs['W'].keyframe_insert('default_value', frame=f)
        return mat

    specifications = [
        ((-4.3, -.8, 1.20), (2.35, 1.9, .98), 3.1),
        ((-1.6, -1.0, 1.42), (2.55, 2.1, 1.12), 3.5),
        ((1.25, -.65, 1.35), (2.50, 1.9, 1.05), 3.4),
        ((4.1, .0, 1.25), (2.20, 1.65, .94), 3.0),
        ((-2.5, 2.10, 1.45), (2.50, 1.8, 1.05), 3.0),
        ((.40, 2.05, 1.65), (2.45, 1.95, 1.08), 3.2),
        ((3.0, 2.20, 1.50), (2.20, 1.7, .92), 2.8),
        ((-5.3, .6, 1.02), (1.2, 1.5, .43), .9),
        ((-.8, -2.45, .95), (2.1, .9, .35), .7),
        ((5.0, 1.5, 1.05), (1.4, 1.3, .4), .85),
        ((1.2, 3.15, 1.15), (2.2, .8, .4), .8),
    ]
    for index, (center, scale, density) in enumerate(specifications):
        bpy.ops.mesh.primitive_cube_add(size=2, location=center)
        ob = bpy.context.object
        ob.name = f'Pollution_cloud_volume_{index:02}'
        ob.scale = scale
        phase = index * 1.617
        ob.data.materials.append(volume_material(index, density, phase))
        for f in range(1, FRAMES + 2, 12):
            t = 2 * math.pi * (f - 1) / FRAMES
            ob.location = (center[0] + .17 * math.sin(t + phase), center[1] + .14 * math.cos(t + phase), center[2] + .075 * math.sin(t + phase * .7))
            ob.rotation_euler[2] = .045 * math.sin(t + phase)
            ob.keyframe_insert('location', frame=f)
            ob.keyframe_insert('rotation_euler', frame=f)

    def aim(obj, target):
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()

    for name, pos, energy, size in (
        ('Large_soft_key', (-5, -7, 11), 2200, 8),
        ('Soft_rim', (4, 5, 9), 1800, 7),
        ('Gentle_front_fill', (0, -10, 5), 600, 7),
    ):
        data = bpy.data.lights.new(name, 'AREA')
        data.energy, data.shape, data.size = energy, 'DISK', size
        ob = bpy.data.objects.new(name, data)
        scene.collection.objects.link(ob)
        ob.location = pos
        aim(ob, (0, 0, 1))

    flash_specs = [((-2.0, -.95, 1.3), 62), ((2.7, .5, 1.5), 173), ((.1, 1.0, 1.65), 250)]
    for i, (center, frame) in enumerate(flash_specs):
        data = bpy.data.lights.new(f'Internal_flash_{i}', 'POINT')
        data.color = (.64, 1.0, .76)
        data.shadow_soft_size = .38
        ob = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(ob)
        ob.location = center
        emit = bpy.data.materials.new(f'Lightning_emission_{i}')
        emit.use_nodes = True
        nt = emit.node_tree
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        shader = nt.nodes.new('ShaderNodeEmission')
        shader.inputs['Color'].default_value = (.75, 1.0, .84, 1)
        nt.links.new(shader.outputs[0], out.inputs[0])
        positions = [(-.48, -.04, .20), (-.18, .03, .13), (-.05, -.06, -.03), (.14, .04, .02), (.39, -.04, -.24)]
        bolts = []
        for branch, points in enumerate((positions, [positions[2], (-.15, .09, -.14), (-.24, .02, -.36)])):
            curve = bpy.data.curves.new(f'Lightning_branch_{i}_{branch}', 'CURVE')
            curve.dimensions = '3D'
            curve.bevel_depth = .012 if branch == 0 else .007
            curve.bevel_resolution = 2
            spline = curve.splines.new('POLY')
            spline.points.add(len(points) - 1)
            for p, co in zip(spline.points, points):
                p.co = (*co, 1)
            bolt = bpy.data.objects.new(curve.name, curve)
            scene.collection.objects.link(bolt)
            bolt.location = center
            curve.materials.append(emit)
            bolts.append(bolt)
        keys = [(1, 0), (frame - 2, 0), (frame, 1), (frame + 1, .05), (frame + 3, .65), (frame + 5, 0), (FRAMES + 1, 0)]
        for f, value in keys:
            data.energy = value * 2600
            data.keyframe_insert('energy', frame=f)
            shader.inputs['Strength'].default_value = value * 18
            shader.inputs['Strength'].keyframe_insert('default_value', frame=f)
            for bolt in bolts:
                bolt.hide_render = value == 0
                bolt.keyframe_insert('hide_render', frame=f)

    camera = bpy.data.cameras.new('White_background_preview')
    ob = bpy.data.objects.new(camera.name, camera)
    scene.collection.objects.link(ob)
    ob.location = (10.5, -17.5, 12.5)
    aim(ob, (0, .30, 1.15))
    camera.type = 'ORTHO'
    camera.ortho_scale = 17.2
    camera.lens = 50
    camera.clip_end = 100
    scene.camera = ob
    for action in bpy.data.actions:
        for fc in action.fcurves:
            for key in fc.keyframe_points:
                key.interpolation = 'LINEAR'
    scene.frame_set(31)
    bpy.context.preferences.filepaths.save_version = 0
    SOURCE.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(SOURCE / 'APDC_pollution_cloud_full.blend'))
    return scene


def internal(a):
    import bpy
    if a.stage == 'build':
        scene = build_scene()
    else:
        bpy.ops.wm.open_mainfile(filepath=str(SOURCE / 'APDC_pollution_cloud_full.blend'))
        scene = bpy.context.scene
    if a.engine == 'cycles':
        scene.render.engine = 'CYCLES'
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'OPTIX'
        prefs.get_devices()
        for device in prefs.devices:
            device.use = device.type == 'OPTIX'
        scene.cycles.device = 'GPU'
        scene.cycles.samples = 48
        scene.cycles.use_denoising = True
        scene.cycles.volume_bounces = 2
        scene.cycles.max_bounces = 5
        scene.cycles.volume_step_rate = .7
        if a.stage == 'build':
            bpy.ops.wm.save_as_mainfile(filepath=str(SOURCE / 'APDC_pollution_cloud_full.blend'))
    if a.stage in ('build', 'still'):
        scene.frame_set(a.frame)
        scene.render.filepath = str(SOURCE / f'preview_{a.frame:04}.png')
        bpy.ops.render.render(write_still=True)
    elif a.stage == 'render':
        (SOURCE / 'frames').mkdir(exist_ok=True)
        scene.render.filepath = str(SOURCE / 'frames' / '') + '/'
        bpy.ops.render.render(animation=True)
    elif a.stage == 'quiet':
        # Re-export only the lit frames without lightning. Never save over the
        # approved blend: its cloud motion, camera and lighting stay intact.
        for ob in scene.objects:
            if ob.name.startswith(('Internal_flash_', 'Lightning_branch_')):
                ob.animation_data_clear()
                ob.hide_render = True
                if ob.type == 'LIGHT':
                    ob.data.animation_data_clear()
                    ob.data.energy = 0
        for mat in bpy.data.materials:
            if mat.name.startswith('Lightning_emission_'):
                mat.node_tree.animation_data_clear()
                for n in mat.node_tree.nodes:
                    if n.type == 'EMISSION':
                        n.inputs['Strength'].default_value = 0
        (SOURCE / 'quiet_frames').mkdir(exist_ok=True)
        for peak in FLASH_FRAMES:
            for frame in range(peak - 2, peak + 6):
                scene.frame_set(frame)
                scene.render.filepath = str(SOURCE / 'quiet_frames' / f'{frame:04}.png')
                bpy.ops.render.render(write_still=True)
    print('CLOUD_STAGE_DONE', a.stage, flush=True)


def ffmpeg():
    return shutil.which('ffmpeg') or 'E:/Open-LLM-VTuber-Deploy/tools/ffmpeg/bin/ffmpeg.exe'


def white_still(frame, output):
    from PIL import Image
    im = Image.open(SOURCE / f'preview_{frame:04}.png').convert('RGBA')
    bg = Image.new('RGBA', im.size, 'white')
    bg.alpha_composite(im)
    bg.convert('RGB').save(output / f'污染云_白底静帧_{frame:04}.png')


def main():
    a = arguments()
    if a.internal:
        internal(a)
        return
    a.output.mkdir(parents=True, exist_ok=True)
    if a.stage in ('build', 'still', 'render', 'quiet'):
        exe = a.blender or Path('D:/APDC_ArtTools/blender-path.txt').read_text('utf8').strip()
        cmd = [str(exe), '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(Path(__file__).resolve()), '--', '--internal', '--stage', a.stage, '--frame', str(a.frame), '--engine', a.engine]
        subprocess.run(cmd, check=True)
        if a.stage in ('build', 'still'):
            white_still(a.frame, a.output)
            shutil.copy2(SOURCE / 'APDC_pollution_cloud_full.blend', a.output / '污染云_完整实体.blend')
        elif a.stage == 'quiet':
            from PIL import Image
            target = ROOT / 'tools/assets/pollution_clouds/quiet_frames'
            target.mkdir(parents=True, exist_ok=True)
            for peak in FLASH_FRAMES:
                for frame in range(peak - 2, peak + 6):
                    Image.open(SOURCE / 'quiet_frames' / f'{frame:04}.png').convert('RGBA').resize((256, 144), Image.Resampling.LANCZOS).save(target / f'{frame:04}.png')
    elif a.stage == 'encode':
        cmd = [ffmpeg(), '-y', '-hide_banner', '-loglevel', 'warning', '-f', 'lavfi', '-i', f'color=c=white:s={SIZE[0]}x{SIZE[1]}:r={FPS}', '-framerate', str(FPS), '-i', str(SOURCE / 'frames/%04d.png'), '-filter_complex', '[0:v][1:v]overlay=shortest=1:format=auto,scale=out_color_matrix=bt709,format=yuv420p[v]', '-map', '[v]', '-frames:v', str(FRAMES), '-c:v', 'libx264', '-crf', '17', '-preset', 'medium', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-movflags', '+faststart', '-an', str(a.output / '污染云_白底动画展示.mp4')]
        subprocess.run(cmd, check=True)
        shutil.copy2(SOURCE / 'APDC_pollution_cloud_full.blend', a.output / '污染云_完整实体.blend')
        for f in (31, 62):
            shutil.copy2(SOURCE / f'frames/{f:04}.png', SOURCE / f'preview_{f:04}.png')
            white_still(f, a.output)
    elif a.stage == 'verify':
        from PIL import Image
        import numpy as np
        probe = shutil.which('ffprobe') or str(Path(ffmpeg()).with_name('ffprobe.exe'))
        video = a.output / '污染云_白底动画展示.mp4'
        result = subprocess.run([probe, '-v', 'error', '-count_frames', '-show_entries', 'stream=codec_name,width,height,r_frame_rate,nb_read_frames:format=duration', '-of', 'json', str(video)], capture_output=True, check=True, encoding='utf8')
        record = json.loads(result.stdout)
        s = record['streams'][0]
        assert (s['width'], s['height']) == SIZE and int(s['nb_read_frames']) == FRAMES, record
        assert s['codec_name'] == 'h264' and s['r_frame_rate'] == '24/1', record
        missing = [f for f in range(1, FRAMES + 1) if not (SOURCE / f'frames/{f:04}.png').is_file()]
        assert not missing, missing
        def frame(f):
            rgba = np.asarray(Image.open(SOURCE / f'frames/{f:04}.png').convert('RGBA'), dtype=np.float32) / 255
            return rgba, rgba[:, :, :3] * rgba[:, :, 3:] + 1 - rgba[:, :, 3:]
        rgba, first = frame(1)
        _, later = frame(145)
        _, base = frame(60)
        _, flash = frame(62)
        motion = float(np.abs(first - later).mean())
        flash_gain = float((flash - base).mean())
        corners_clear = bool(np.max(rgba[[0, 0, -1, -1], [0, -1, 0, -1], 3]) == 0)
        alpha_max = float(rgba[:, :, 3].max())
        feather_pixels = int(((rgba[:, :, 3] > .01) & (rgba[:, :, 3] < .99)).sum())
        assert motion > .002 and flash_gain > .002 and corners_clear and alpha_max > .9 and feather_pixels > 10000, (motion, flash_gain, corners_clear, alpha_max, feather_pixels)
        subprocess.run([ffmpeg(), '-hide_banner', '-loglevel', 'error', '-i', str(video), '-f', 'null', '-'], check=True)
        source_sha = hashlib.sha256((SOURCE / 'APDC_pollution_cloud_full.blend').read_bytes()).hexdigest()
        delivered_sha = hashlib.sha256((a.output / '污染云_完整实体.blend').read_bytes()).hexdigest()
        assert source_sha == delivered_sha
        record.update({'full_density_state': 1.0, 'game_installed': False, 'source_is_editable_blender_volume': True,
                       'visual_checks': {'animation_frame_difference': motion, 'lightning_brightness_increase': flash_gain, 'transparent_corners_white_after_compositing': corners_clear, 'maximum_cloud_alpha': alpha_max, 'feathered_alpha_pixels': feather_pixels},
                       'sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (video, a.output / '污染云_完整实体.blend')}})
        write_json(a.output / '验证记录.json', record)
        write_json(SOURCE / 'validation.json', record)
        print(json.dumps(record, ensure_ascii=False))


if __name__ == '__main__':
    main()
