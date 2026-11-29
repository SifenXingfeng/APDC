"""Bake the approved cloud, build outward-feathered state surfaces and native lifecycle."""
from pathlib import Path
import argparse, csv, hashlib, importlib, json, math, re, shutil, subprocess, sys, types
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'tools/assets/pollution_clouds'
STAGE = ASSETS / 'staged'
REPORT = ROOT / 'docs/pollution/20261123-clouds'
FADE = 8
CLOUD_SCHEMA = 4
OPACITY_LEVELS = list(range(1, 101))
OPACITY_RULE = 'nearest whole percent; positive values rounding to 0% use 1%'
sys.path.insert(0, 'D:/APDC_ArtTools/python_libs')
sys.path.insert(0, str(ROOT / 'tools/unit_overhaul'))
from cw import parse, patches


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', 'utf8')


def text(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, 'utf8')


def pdx():
    p = types.ModuleType('io_pdx_mesh')
    p.__path__ = ['D:/APDC_ArtTools/io_pdx_mesh']
    sys.modules[p.__name__] = p
    return importlib.import_module('io_pdx_mesh.pdx_data')


def state_map():
    import numpy as np
    from PIL import Image
    index = json.loads((ROOT / 'tools/map_maintenance/baseline/current_state_files.json').read_text('utf8'))
    province_state = {}
    for sid, file in index.items():
        node = parse((ROOT / 'history/states' / file).read_text('utf-8-sig'))[0]
        for n in node.get('provinces').children:
            province_state[int(n.key)] = int(sid)
    lut = np.zeros(1 << 24, dtype=np.uint16)
    with (ROOT / 'map/definition.csv').open(encoding='utf-8-sig') as f:
        for row in csv.reader(f, delimiter=';'):
            if row and row[0].isdigit() and int(row[0]) in province_state:
                r, g, b = map(int, row[1:4])
                lut[r | (g << 8) | (b << 16)] = province_state[int(row[0])]
    rgb = np.asarray(Image.open(ROOT / 'map/provinces.bmp'), dtype=np.uint32)
    result = lut[rgb[:, :, 0] | (rgb[:, :, 1] << 8) | (rgb[:, :, 2] << 16)]
    return result, np.asarray(Image.open(ROOT / 'map/heightmap.bmp'))


def bake_atlas(stage):
    from PIL import Image
    out = stage / 'gfx/models/APDC_pollution_clouds/APDC_cloud_atlas.dds'
    archived = ASSETS / 'approved_atlas.dds'
    if not archived.exists():
        original = Image.new('RGBA', (4096, 2592))
        source = ROOT / 'art_source/pollution_cloud/frames'
        for i in range(288):
            frame = Image.open(source / f'{i + 1:04}.png').convert('RGBA').resize((256, 144), Image.Resampling.LANCZOS)
            original.paste(frame, ((i % 16) * 256, (i // 16) * 144))
        original.save(archived, pixel_format='DXT5')
    original = Image.open(archived).convert('RGBA')
    assert original.size == (4096, 2592), 'Approved reference atlas must stay unchanged'
    quiet = original.copy()
    for peak in (62, 173, 250):
        for frame in range(peak - 2, peak + 6):
            patch = ASSETS / 'quiet_frames' / f'{frame:04}.png'
            assert patch.exists(), 'Export quiet lightning frames with pollution-cloud-model --stage quiet'
            i = frame - 1
            quiet.paste(Image.open(patch).convert('RGBA'), ((i % 16) * 256, (i // 16) * 144))
    # Stay within HOI4's 4096 texture limit: 18 rows of quiet motion, then
    # 24 original flash-envelope frames in two extra rows at full resolution.
    im = Image.new('RGBA', (4096, 2880))
    im.paste(quiet, (0, 0))
    for event, peak in enumerate((62, 173, 250)):
        for offset, frame in enumerate(range(peak - 2, peak + 6)):
            i, target = frame - 1, event * 8 + offset
            patch = original.crop(((i % 16) * 256, (i // 16) * 144, (i % 16 + 1) * 256, (i // 16 + 1) * 144))
            im.paste(patch, ((target % 16) * 256, (18 + target // 16) * 144))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, pixel_format='DXT5')


def shader():
    return r'''Includes = { "constants.fxh" "standardfuncsgfx.fxh" }
PixelShader = { Samplers = {
 CloudAtlas = { Index = 0 MagFilter = "Linear" MinFilter = "Linear" MipFilter = "None" AddressU = "Clamp" AddressV = "Clamp" }
 StateMask = { Index = 1 MagFilter = "Linear" MinFilter = "Linear" MipFilter = "None" AddressU = "Clamp" AddressV = "Clamp" }
} }
VertexStruct VS_INPUT_APDC_CLOUD {
 float3 vPosition : POSITION;
 float3 vNormal : TEXCOORD0;
 float4 vTangent : TEXCOORD1;
 float2 vUV0 : TEXCOORD2;
}
VertexStruct VS_OUTPUT_APDC_CLOUD {
 float4 vPosition : PDX_POSITION;
 float2 vUV0 : TEXCOORD0;
 float3 vWorld : TEXCOORD1;
 float vOpacity : TEXCOORD2;
}
ConstantBuffer( 1, 28 ) { float4x4 WorldMatrix; }
VertexShader = { MainCode VertexAPDCCloud [[
 VS_OUTPUT_APDC_CLOUD main(const VS_INPUT_APDC_CLOUD v) {
  VS_OUTPUT_APDC_CLOUD Out;
  float s = max(length(float3(WorldMatrix[0][0], WorldMatrix[1][0], WorldMatrix[2][0])), 0.00001);
  float4 world = mul(WorldMatrix, float4(v.vPosition / s, 1.0));
  Out.vPosition = mul(ViewProjectionMatrix, world);
  Out.vWorld = world.xyz / world.w;
  Out.vUV0 = v.vUV0;
  Out.vOpacity = saturate(s);
  return Out;
 }
]] }
PixelShader = {
 MainCode PixelAPDCCloud [[
 float4 sampleCloud(float frame, float2 uv, float bank) {
  float2 tile = float2(fmod(frame, 16.0), floor(frame / 16.0));
  if (bank > 0.5) {
   float compactFrame = frame - 59.0;
   if (frame >= 170.0) { compactFrame = 8.0 + frame - 170.0; }
   if (frame >= 247.0) { compactFrame = 16.0 + frame - 247.0; }
   tile = float2(fmod(compactFrame, 16.0), 18.0 + floor(compactFrame / 16.0));
  }
  // Remove only the transparent top/bottom padding: rows 24 through 107.
  uv = lerp(float2(0.5 / 256.0, 24.5 / 144.0), float2(255.5 / 256.0, 107.5 / 144.0), uv);
  return tex2D(CloudAtlas, (tile + uv) / float2(16.0, 20.0));
 }
 float4 sampleCloudAnimation(float frame, float2 uv, float bank) {
  float base = floor(frame);
  return lerp(sampleCloud(base, uv, bank), sampleCloud(fmod(base + 1.0, 288.0), uv, bank), frac(frame));
 }
 float4 sampleCloudPlacement(float2 cell, float2 tileUV) {
  float phase = frac(sin(dot(cell, float2(127.1, 311.7))) * 43758.5453);
  float frame = frac(vGlobalTime / 12.0 + phase) * 288.0;
  float2 uv = tileUV - cell * 0.5;
  float4 cloud = sampleCloudAnimation(frame, uv, 0.0);
  // Stretch event spacing twentyfold, keeping smoke speed and strike duration.
  float lightningTime = fmod(vGlobalTime + phase * 240.0, 240.0);
  float3 ages = lightningTime - float3(61.0, 172.0, 249.0) * (20.0 / 24.0);
  float age = ages.x;
  float flashFrame = 61.0;
  if (abs(ages.y) < abs(age)) { age = ages.y; flashFrame = 172.0; }
  if (abs(ages.z) < abs(age)) { age = ages.z; flashFrame = 249.0; }
  if (age > -2.0 / 24.0 && age < 5.0 / 24.0) {
   float sourceFrame = flashFrame + age * 24.0;
   float4 lit = sampleCloudAnimation(sourceFrame, uv, 1.0);
   float4 unlit = sampleCloudAnimation(sourceFrame, uv, 0.0);
   cloud.rgb += max(lit.rgb - unlit.rgb, 0.0);
   cloud.a = saturate(cloud.a + max(lit.a - unlit.a, 0.0));
  }
  return cloud;
 }
 float4 addCloudPlacement(float4 accumulated, float4 cloud) {
  // Accumulate premultiplied color without altering each cloud's opacity.
  accumulated.rgb += cloud.rgb * cloud.a * (1.0 - accumulated.a);
  accumulated.a += cloud.a * (1.0 - accumulated.a);
  return accumulated;
 }
 float4 main(const VS_OUTPUT_APDC_CLOUD In) : PDX_COLOR {
  float mask = tex2D(StateMask, In.vUV0).a;
  clip(mask - 0.001);
  // Trim transparent padding without stretching the visible cloud. Long
  // edges now meet at a 17.5 pitch; the already-tight 45 pitch stays intact.
  float2 tileUV = In.vWorld.xz / float2(90.0, 35.0);
  float2 cell = floor(tileUV * 2.0);
  float4 cloud = float4(0.0, 0.0, 0.0, 0.0);
  cloud = addCloudPlacement(cloud, sampleCloudPlacement(cell, tileUV));
  cloud = addCloudPlacement(cloud, sampleCloudPlacement(cell - float2(1.0, 0.0), tileUV));
  cloud = addCloudPlacement(cloud, sampleCloudPlacement(cell - float2(0.0, 1.0), tileUV));
  cloud = addCloudPlacement(cloud, sampleCloudPlacement(cell - float2(1.0, 1.0), tileUV));
  cloud.rgb /= max(cloud.a, 0.00001);
  cloud.a *= mask * In.vOpacity;
  clip(cloud.a - 0.0005);
  cloud.rgb = max(cloud.rgb, 0.0);
  return cloud;
 }
 ]]
 MainCode PixelAPDCCloudDebug [[
 float4 main(const VS_OUTPUT_APDC_CLOUD In) : PDX_COLOR { return float4(1.0, 0.0, 0.5, In.vOpacity * 0.8); }
 ]]
 MainCode PixelAPDCCloudNoShadow [[
 float4 main(const VS_OUTPUT_APDC_CLOUD In) : PDX_COLOR { clip(-1.0); return float4(0.0, 0.0, 0.0, 0.0); }
 ]]
}
BlendState APDCCloudBlend { BlendEnable = yes SourceBlend = "SRC_ALPHA" DestBlend = "INV_SRC_ALPHA" WriteMask = "RED|GREEN|BLUE" }
DepthStencilState APDCCloudDepth { DepthEnable = yes DepthWriteMask = "DEPTH_WRITE_ZERO" }
RasterizerState APDCCloudRaster { FillMode = "FILL_SOLID" CullMode = "CULL_NONE" FrontCCW = no }
Effect APDC_PollutionCloud {
 VertexShader = "VertexAPDCCloud" PixelShader = "PixelAPDCCloud"
 BlendState = "APDCCloudBlend" DepthStencilState = "APDCCloudDepth" RasterizerState = "APDCCloudRaster"
}
Effect APDC_PollutionCloudDebug {
 VertexShader = "VertexAPDCCloud" PixelShader = "PixelAPDCCloudDebug"
 BlendState = "APDCCloudBlend" DepthStencilState = "APDCCloudDepth" RasterizerState = "APDCCloudRaster"
}
Effect APDC_PollutionCloudShadow { VertexShader = "VertexAPDCCloud" PixelShader = "PixelAPDCCloudNoShadow" }
Effect APDC_PollutionCloudDebugShadow { VertexShader = "VertexAPDCCloud" PixelShader = "PixelAPDCCloudNoShadow" }
'''


def build_surface(stage, sid, ids, height, bounds=None):
    import numpy as np
    from scipy.ndimage import distance_transform_edt, label, find_objects
    from PIL import Image
    if bounds is None:
        yy, xx = np.nonzero(ids == sid)
    else:
        sy, sx = bounds
        yy, xx = np.nonzero(ids[bounds] == sid)
        yy, xx = yy + sy.start, xx + sx.start
    assert len(xx), sid
    x0, x1, y0, y1 = max(0, int(xx.min()) - FADE - 2), min(ids.shape[1], int(xx.max()) + FADE + 3), max(0, int(yy.min()) - FADE - 2), min(ids.shape[0], int(yy.max()) + FADE + 3)
    mask = ids[y0:y1, x0:x1] == sid
    distance = distance_transform_edt(~mask)
    t = np.clip((distance - .5) / FADE, 0, 1)
    alpha = 1 - t * t * (3 - 2 * t)
    labels, count = label(alpha > 0)
    boxes = find_objects(labels)
    crops = []
    for component, box in enumerate(boxes, 1):
        sy, sx = box
        a = alpha[box].copy()
        a[labels[box] != component] = 0
        image = Image.fromarray((a * 255).astype('uint8'))
        # At least four texture samples across the outward feather.
        factor = min(2, max(1, max(image.size) / 1020))
        w, h = max(1, math.ceil(image.width / factor)), max(1, math.ceil(image.height / factor))
        image = image.resize((w, h), Image.Resampling.LANCZOS)
        crops.append({'image': image, 'world': (x0 + sx.start, y0 + sy.start, x0 + sx.stop, y0 + sy.stop)})
    width = 1 << max(4, math.ceil(math.log2(max(max(c['image'].width + 4 for c in crops), math.sqrt(sum((c['image'].width + 4) * (c['image'].height + 4) for c in crops))))))
    x = y = row = 0
    for c in sorted(crops, key=lambda c: -c['image'].height):
        w, h = c['image'].size
        if x + w + 4 > width:
            x, y, row = 0, y + row, 0
        c['packed'] = (x + 2, y + 2)
        x += w + 4
        row = max(row, h + 4)
    ah = 1 << max(4, math.ceil(math.log2(y + row)))
    atlas = Image.new('RGBA', (width, ah), (255, 255, 255, 0))
    for c in crops:
        tile = Image.new('RGBA', c['image'].size, 'white')
        tile.putalpha(c['image'])
        atlas.paste(tile, c['packed'])
    model = stage / 'gfx/models/APDC_pollution_clouds'
    model.mkdir(parents=True, exist_ok=True)
    atlas.save(model / f'APDC_cloud_mask_{sid}.dds', pixel_format='DXT5')
    cx, cz = (float(xx.min()) + float(xx.max()) + 1) / 2, ids.shape[0] - (float(yy.min()) + float(yy.max()) + 1) / 2
    base_height = float(height[y0:y1, x0:x1][alpha > 0].max()) * .1 + 4
    pos, normals, tangents, uvs, tris = [], [], [], [], []
    for c in crops:
        left, top, right, bottom = c['world']
        px, py = c['packed']
        w, h = c['image'].size
        n = len(pos) // 3
        for (wx, wy), (u, v) in zip(((left, top), (right, top), (right, bottom), (left, bottom)), ((px / width, py / ah), ((px + w) / width, py / ah), ((px + w) / width, (py + h) / ah), (px / width, (py + h) / ah))):
            pos.extend((float(wx - cx), 0.0, float(ids.shape[0] - wy - cz)))
            normals.extend((0.0, 1.0, 0.0))
            tangents.extend((1.0, 0.0, 0.0, 1.0))
            uvs.extend((float(u), float(v)))
        tris.extend((n, n + 1, n + 2, n, n + 2, n + 3))
    root = ET.Element('File', {'pdxasset': [1, 0]})
    ob = ET.SubElement(root, 'object')
    shape = ET.SubElement(ob, f'APDC_cloud_{sid}Shape')
    mesh = ET.SubElement(shape, 'mesh', {'p': pos, 'n': normals, 'ta': tangents, 'u0': uvs, 'tri': tris})
    pp = np.array(pos).reshape(-1, 3)
    radius = float(np.linalg.norm(pp, axis=1).max())
    mesh.set('boundingsphere', [0.0, 0.0, 0.0, radius])
    ET.SubElement(mesh, 'aabb', {'min': [float(v) for v in pp.min(axis=0)], 'max': [float(v) for v in pp.max(axis=0)]})
    ET.SubElement(mesh, 'material', {'shader': ['APDC_PollutionCloud'], 'diff': ['APDC_cloud_atlas.dds'], 'spec': [f'APDC_cloud_mask_{sid}.dds']})
    writer = pdx()
    path = model / f'APDC_cloud_{sid}.mesh'
    writer.write_meshfile(str(path), root)
    readback = writer.read_meshfile(str(path)).find('object')[0].find('mesh')
    assert len(readback.get('tri')) == len(tris)
    return {'x': cx, 'y': cz, 'z': round(base_height, 2), 'radius': radius, 'components': len(crops), 'mask_size': [width, ah], 'vertices': len(pos) // 3}


def build(states=None):
    import numpy as np
    from scipy.ndimage import find_objects
    bake_atlas(STAGE)
    install_shader(STAGE)
    ids, height = state_map()
    chosen = states or [int(v) for v in np.unique(ids) if v]
    bounds = find_objects(ids)
    records, gfx, assets = {}, [], []
    for sid in chosen:
        r = records[str(sid)] = build_surface(STAGE, sid, ids, height, bounds[sid - 1])
        gfx.append(f'pdxmesh = {{ name = "APDC_cloud_{sid}_mesh" file = "gfx/models/APDC_pollution_clouds/APDC_cloud_{sid}.mesh" scale = 1 }}')
        assets.append(f'entity = {{ name = "APDC_cloud_{sid}_entity" pdxmesh = "APDC_cloud_{sid}_mesh" cull_radius = {max(100, math.ceil(r["radius"] * 110))} default_state = "idle" state = {{ name = "idle" }} }}')
    text(STAGE / 'gfx/entities/APDC_pollution_clouds.gfx', 'objectTypes = {\n' + '\n'.join(gfx) + '\n}\n')
    text(STAGE / 'gfx/entities/APDC_pollution_clouds.asset', '\n'.join(assets) + '\n')
    dump(ASSETS / 'surfaces.json', records)
    build_runtime(STAGE, records)
    if states is None:
        from pollution_cloud_atlas import pack_stage
        pack_stage(STAGE, set(records))
    print('CLOUD_SURFACES_BUILT', len(records), flush=True)


def build_runtime(stage, records):
    from map_model_refresh import CLOUD_EFFECT, batch_restore_effect, opening_cloud_states

    body = '''# State scope. Visual-only; cloud opacity follows local pollution in whole percentages.
APDC_cloud_create = {
 meta_effect = {
  text = { APDC_cloud_spawn_[SID] = yes }
  SID = "[?APDC_cloud_state_id|0..]"
 }
 set_state_flag = APDC_cloud_spawned
}
APDC_cloud_destroy = {
 meta_effect = { text = { destroy_entity = [ID] } ID = "[?APDC_cloud_entity_id|0..]" }
 clr_state_flag = APDC_cloud_spawned
}
APDC_pollution_cloud_refresh = {
 if = { limit = { has_global_flag = APDC_cloud_ready_v1 has_variable = APDC_cloud_state_id }
  set_temp_variable = { APDC_cloud_target = APDC_pollution }
  round_temp_variable = APDC_cloud_target
  if = { limit = { check_variable = { APDC_pollution > 0 } check_variable = { APDC_cloud_target < 1 } }
   set_temp_variable = { APDC_cloud_target = 1 }
  }
  clamp_temp_variable = { var = APDC_cloud_target min = 0 max = 100 }
  if = { limit = { check_variable = { APDC_cloud_target > 0 } }
   if = { limit = { OR = {
    NOT = { has_state_flag = APDC_cloud_spawned }
    NOT = { check_variable = { APDC_cloud_drawn_level = APDC_cloud_target } }
   } }
    set_variable = { APDC_cloud_alpha = APDC_cloud_target }
    divide_variable = { APDC_cloud_alpha = 100 }
    APDC_cloud_create = yes
    set_variable = { APDC_cloud_drawn_level = APDC_cloud_target }
   }
  }
  else_if = { limit = { has_state_flag = APDC_cloud_spawned }
   APDC_cloud_destroy = yes
   set_variable = { APDC_cloud_alpha = 0 }
   set_variable = { APDC_cloud_drawn_level = 0 }
  }
 }
}
APDC_cloud_restore = {
 APDC_cloud_index_states = yes
 set_global_flag = APDC_cloud_ready_v1
 set_variable = { global.APDC_cloud_schema = @CLOUD_SCHEMA@ }
 every_state = {
  if = { limit = { has_variable = APDC_cloud_state_id }
   if = { limit = { check_variable = { APDC_pollution > 0 } } clr_state_flag = APDC_cloud_spawned }
   APDC_pollution_cloud_refresh = yes
  }
 }
 log = "APDC_CLOUD restore complete"
}
APDC_cloud_index_states = {
'''.replace('@CLOUD_SCHEMA@', str(CLOUD_SCHEMA))
    for sid, r in records.items():
        body += f'{sid} = {{ set_variable = {{ APDC_cloud_state_id = {sid} }} set_variable = {{ APDC_cloud_entity_id = {7100000 + int(sid)} }} set_variable = {{ APDC_cloud_x = {r["x"]} }} set_variable = {{ APDC_cloud_y = {r["y"]} }} set_variable = {{ APDC_cloud_z = {r["z"]} }} }}\n'
    body += '}\n'
    for sid, r in records.items():
        body += f'APDC_cloud_spawn_{sid} = {{ create_entity = {{ entity = APDC_cloud_{sid}_entity id = {7100000 + int(sid)} x = {r["x"]} y = {r["y"]} z = {r["z"]} scale = APDC_cloud_alpha min_zoom = 4000 }} }}\n'
    body += 'APDC_cloud_reassert_cached = {\n'
    for sid in records:
        body += f'{sid} = {{ if = {{ limit = {{ has_state_flag = APDC_cloud_spawned }} APDC_cloud_spawn_{sid} = yes }} }}\n'
    body += '}\n'
    text(stage / 'common/scripted_effects/APDC_pollution_clouds.txt',
         batch_restore_effect(body, CLOUD_EFFECT, opening_cloud_states()))
    text(stage / 'common/scripted_effects/APDC_pollution.txt', extend_backend((ROOT / 'common/scripted_effects/APDC_pollution.txt').read_text('utf-8-sig')))
    actions = '''on_actions = {
 on_startup = { effect = { GER = { APDC_pollution_initialize = yes APDC_cloud_restore = yes } } }
 on_daily_GER = { effect = {
  if = { limit = { has_global_flag = APDC_pollution_ready_v1 }
   if = { limit = { NOT = { check_variable = { global.APDC_cloud_schema = @CLOUD_SCHEMA@ } } } APDC_cloud_restore = yes }
   else = { APDC_cloud_reassert_cached = yes }
  }
 } }
}
'''.replace('@CLOUD_SCHEMA@', str(CLOUD_SCHEMA))
    text(stage / 'common/on_actions/zzzz_APDC_pollution_clouds.txt', actions)


def extend_backend(source):
    nodes = parse(source)
    effect = next(n for n in nodes if n.key == 'APDC_pollution_refresh_status')
    if 'APDC_pollution_cloud_refresh = yes' not in source[effect.start:effect.end]:
        source = patches(source, [(effect.value_end - 1, effect.value_end - 1, '    APDC_pollution_cloud_refresh = yes\n')])
    return source


def enabled():
    return (ROOT / 'common/scripted_effects/APDC_pollution_clouds.txt').is_file()


def install():
    from pollution_cloud_atlas import pack_stage
    records = json.loads((ASSETS / 'surfaces.json').read_text('utf8'))
    pack_stage(STAGE, set(records))
    build_runtime(STAGE, records)
    backup = Path((ROOT / 'tools/.cloud-runtime-backup').read_text('utf8').strip())
    prior = backup / 'installed-files.json'
    absent = set(json.loads(prior.read_text('utf8')).get('new_files', [])) if prior.exists() else set()
    installed = {}
    for source in STAGE.rglob('*'):
        if not source.is_file():
            continue
        rel = source.relative_to(STAGE)
        dest = ROOT / rel
        data = source.read_bytes()
        if rel.as_posix() == 'common/scripted_effects/APDC_pollution.txt':
            data = extend_backend(dest.read_text('utf-8-sig')).encode('utf8')
        if rel.as_posix() == 'gfx/FX/pdxmesh.shader':
            # Re-merge against today's file, preserving independent user edits.
            install_shader(STAGE)
            data = source.read_bytes()
        if dest.exists():
            old = backup / 'before-install' / rel
            if not old.exists():
                old.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dest, old)
        else:
            absent.add(rel.as_posix())
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        installed[rel.as_posix()] = hashlib.sha256(data).hexdigest()
    # A full cloud rebuild may repack a changed map into a different number of
    # pages. Retire both obsolete pages and pre-atlas masks after backing up.
    directory = (ROOT / 'gfx/models/APDC_pollution_clouds').resolve()
    for pattern in ('APDC_cloud_mask_[0-9]*.dds', 'APDC_cloud_masks_*.dds'):
        for path in directory.glob(pattern):
            relative = path.relative_to(ROOT).as_posix()
            if relative in installed:
                continue
            assert path.resolve().parent == directory
            original = backup / 'before-install' / relative
            if not original.is_file():
                original.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, original)
            path.unlink()
    dump(backup / 'installed-files.json', {'new_files': sorted(absent), 'sha256': installed})
    dump(ASSETS / 'runtime.json', {'installed': True, 'levels': OPACITY_LEVELS, 'zero_has_no_entity': True,
                                  'quantization': OPACITY_RULE, 'schema': CLOUD_SCHEMA,
                                  'feather_direction': 'outside', 'feather_world_pixels': FADE,
                                  'animation': {'frames': 288, 'duration_seconds': 12, 'atlas': [4096, 2880],
                                                'lightning_spacing_multiplier': 20, 'lightning_cycle_seconds': 240,
                                                'lightning_duration_unchanged': True},
                                  'placement': {'frame_crop_y': [24, 108], 'world_size': [90, 35], 'pitch': [45, 17.5]},
                                  'entity_id_base': 7100000, 'opacity_transport': 'quantized uniform entity scale, inverse-compensated in vertex shader',
                                  'phase_clock': 'world time and world tile; stable across entity replacement'})
    print('CLOUD_RUNTIME_INSTALLED', len(installed))


def check():
    from PIL import Image
    records = json.loads((ASSETS / 'surfaces.json').read_text('utf8'))
    expected = set(json.loads((ROOT / 'tools/map_maintenance/baseline/current_state_files.json').read_text('utf8')))
    live = [parse(p.read_text('utf-8-sig'))[0].val('id') for p in (ROOT / 'history/states').glob('*.txt')]
    assert len(live) == len(set(live)) and set(live) == expected, 'Current state files and maintenance index differ'
    assert set(records) == expected, 'Rebuild state clouds after changing the state map'
    for sid, r in records.items():
        assert r['vertices'] >= 4 and r['components'] >= 1 and r['z'] >= 0
    root = ROOT if enabled() else STAGE
    layout = root / 'tools/assets/pollution_clouds/mask_atlas.json'
    if layout.is_file():
        from pollution_cloud_atlas import check as check_mask_atlas
        atlas_layout = json.loads(layout.read_text('utf8'))
        assert set(atlas_layout['states']) == expected
        check_mask_atlas(root / 'gfx/models/APDC_pollution_clouds', atlas_layout)
    with Image.open(root / 'gfx/models/APDC_pollution_clouds/APDC_cloud_atlas.dds') as atlas:
        assert atlas.size == (4096, 2880), 'Cloud atlas banks must fit the engine 4096 texture limit'
    body = (root / 'common/scripted_effects/APDC_pollution_clouds.txt').read_text('utf8')
    parse(body)
    assert 'set_entity_scale' not in body and 'round_temp_variable = APDC_cloud_target' in body
    assert 'APDC_cloud_target = APDC_pollution }' in body
    assert 'set_temp_variable = { APDC_cloud_target = 1 }' in body
    assert f'global.APDC_cloud_schema = {CLOUD_SCHEMA}' in body
    actions = (root / 'common/on_actions/zzzz_APDC_pollution_clouds.txt').read_text('utf8')
    parse(actions)
    assert f'global.APDC_cloud_schema = {CLOUD_SCHEMA}' in actions
    assert 'APDC_cloud_reassert_cached' in body and 'scale = APDC_cloud_alpha' in body
    land = (root / 'common/scripted_effects/APDC_pollution.txt').read_text('utf8')
    assert extend_backend(land) == land and land.count('APDC_pollution_cloud_refresh = yes') == 1
    fx = (root / 'gfx/FX/pdxmesh.shader').read_text('utf8')
    assert fx.count('# APDC_POLLUTION_CLOUD_BEGIN') == 1 and 'APDC_PollutionCloudShadow' in fx
    assert 'v.vPosition / s' in fx and 'cloud.a *= mask * In.vOpacity' in fx
    result = {'state_surfaces': len(records), 'surface_quads': sum(r['components'] for r in records.values()),
              'levels': len(OPACITY_LEVELS), 'opacity_quantization': OPACITY_RULE,
              'feather_direction': 'outside', 'installed': enabled(), 'backend_hook_idempotent': True}
    dump(REPORT / 'static-validation.json', result)
    print(json.dumps(result))


def install_shader(stage):
    # HOI4 registers mesh materials through this native shader entry point.
    # Preserve every existing technique; only replace our marked appendix.
    path = ROOT / 'gfx/FX/pdxmesh.shader'
    base = (path if path.exists() else Path('D:/SteamLibrary/steamapps/common/Hearts of Iron IV/gfx/FX/pdxmesh.shader')).read_text('utf-8-sig')
    base = re.sub(r'(?ms)^# APDC_POLLUTION_CLOUD_BEGIN\n.*?^# APDC_POLLUTION_CLOUD_END[^\n]*\n?', '', base).rstrip()
    extra = shader().split('VertexStruct VS_INPUT_APDC_CLOUD', 1)[1]
    extra = 'VertexStruct VS_INPUT_APDC_CLOUD' + extra
    extra = extra.replace('ConstantBuffer( 1, 28 ) { float4x4 WorldMatrix; }', '')
    extra = extra.replace('CloudAtlas', 'DiffuseMap').replace('StateMask', 'SpecularMap')
    text(stage / 'gfx/FX/pdxmesh.shader', base + '\n\n# APDC_POLLUTION_CLOUD_BEGIN\n' + extra + '\n# APDC_POLLUTION_CLOUD_END\n')
    stale = stage / 'gfx/FX/APDC_pollution_cloud.shader'
    if stale.exists():
        stale.unlink()


def prepare(profile, probe=False):
    from sea_pollution import private_profile
    from pollution_cloud_atlas import pack_stage
    pack_stage(STAGE, set(json.loads((ASSETS / 'surfaces.json').read_text('utf8'))))
    private_profile(profile)
    settings = profile / 'settings.txt'
    settings.write_text(settings.read_text('utf8').replace('x=1280 y=720', 'x=1920 y=1080'), 'utf8')
    driver = profile / 'driver'
    shutil.copytree(STAGE, driver, dirs_exist_ok=True)
    if not probe:
        text(driver / 'common/on_actions/zzzz_QA_cloud_runtime.txt', 'on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_country_flag = QA_cloud_runtime_started } } set_country_flag = QA_cloud_runtime_started log = "APDC_CLOUD_RUNTIME READY" } } } }')
        print(profile)
        return
    r = json.loads((ASSETS / 'surfaces.json').read_text('utf8'))['64']
    text(driver / 'gfx/entities/APDC_cloud_debug.gfx', 'objectTypes = { pdxmesh = { name = "APDC_cloud_debug_mesh" file = "gfx/models/APDC_pollution_clouds/APDC_cloud_64.mesh" meshsettings = { name = "APDC_cloud_64Shape" index = 0 shader = "APDC_PollutionCloudDebug" } } }')
    text(driver / 'gfx/entities/APDC_cloud_debug.asset', 'entity = { name = "APDC_cloud_debug_entity" pdxmesh = "APDC_cloud_debug_mesh" cull_radius = 50000 default_state = "idle" state = { name = "idle" } }')
    setup = f'create_entity = {{ entity = APDC_cloud_64_entity id = 9810064 x = {r["x"]} y = {r["y"]} z = {r["z"]} scale = 1 min_zoom = 4000 }} create_entity = {{ entity = APDC_cloud_debug_entity id = 9820064 x = {r["x"] - 200} y = {r["y"]} z = {r["z"]} scale = 1 min_zoom = 4000 }}'
    text(driver / 'events/QA_cloud_mesh.txt', 'add_namespace = QA_cloud_mesh\ncountry_event = { id = QA_cloud_mesh.1 hidden = yes is_triggered_only = yes immediate = { ' + setup + ' log = "APDC_CLOUD_MESH_PROBE READY" } }')
    text(driver / 'common/on_actions/zzzz_QA_cloud_mesh.txt', 'on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_country_flag = QA_cloud_mesh_started } } set_country_flag = QA_cloud_mesh_started country_event = { id = QA_cloud_mesh.1 hours = 1 } } } } }')
    print(profile)


def console(profile, command, async_enter=False):
    if not async_enter:
        from pollution_cloud_probe import console as send
        send(profile, command)
        return
    import ctypes as C, time
    from ctypes import wintypes as W
    assert len(command) <= 240 and '\n' not in command and '\r' not in command
    sys.path.insert(0, str(ROOT / 'tools/parliament'))
    from private_messages import PrivateWindow
    w = PrivateWindow(profile)
    try:
        w.send(0x7, 0, 0)
        w.send(0x100, 0xC0, 0x290001)
        w.send(0x101, 0xC0, 0xc0290001)
        time.sleep(.2)
        for c in command:
            w.send(0x102, ord(c), 0)
        w.u.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
        for message, key, flags in ((0x100, 13, 0x1c0001), (0x101, 13, 0xc01c0001), (0x100, 0xC0, 0x290001), (0x101, 0xC0, 0xc0290001)):
            assert w.u.PostMessageW(w.hwnd, message, key, flags)
    finally:
        w.close()
    path = profile / 'cloud-async-actions.json'
    rows = json.loads(path.read_text('utf8')) if path.exists() else []
    rows.append({'command': command, 'async_enter': True, 'input_desktop_switched': False})
    dump(path, rows)


def capture(profile, label):
    subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'tools/cold_war/capture_private.py'), str(profile)], check=True)
    REPORT.mkdir(parents=True, exist_ok=True)
    shutil.copy2(profile / 'private-window.png', REPORT / f'{label}.png')


def zoom(profile, steps):
    import ctypes as C, time
    from ctypes import wintypes as W
    sys.path.insert(0, str(ROOT / 'tools/parliament'))
    from private_messages import PrivateWindow
    w = PrivateWindow(profile)
    u = w.u
    u.GetCursorPos.argtypes = [C.POINTER(W.POINT)]
    u.ClientToScreen.argtypes = [W.HWND, C.POINTER(W.POINT)]
    u.GetWindowRect.argtypes = [W.HWND, C.POINTER(W.RECT)]
    u.SetWindowPos.argtypes = [W.HWND, W.HWND, C.c_int, C.c_int, C.c_int, C.c_int, W.UINT]
    r, o, c = W.RECT(), W.POINT(), W.POINT()
    u.GetWindowRect(w.hwnd, C.byref(r))
    u.ClientToScreen(w.hwnd, C.byref(o))
    u.GetCursorPos(C.byref(c))
    try:
        u.SetWindowPos(w.hwnd, None, r.left + c.x - o.x - 960, r.top + c.y - o.y - 540, 0, 0, 0x15)
        w.move(960, 540)
        time.sleep(.2)
        for _ in range(abs(steps)):
            w.send(0x20a, ((120 if steps > 0 else -120) & 0xffff) << 16, 0)
            time.sleep(.3)
    finally:
        u.SetWindowPos(w.hwnd, None, r.left, r.top, 0, 0, 0x15)
        w.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--build', action='store_true')
    p.add_argument('--apply', action='store_true')
    p.add_argument('--states', nargs='+', type=int)
    p.add_argument('--prepare', type=Path)
    p.add_argument('--probe', action='store_true')
    p.add_argument('--profile', type=Path)
    p.add_argument('--console')
    p.add_argument('--async-enter', action='store_true')
    p.add_argument('--capture')
    p.add_argument('--zoom', type=int)
    a = p.parse_args()
    if a.build:
        build(a.states)
    elif a.apply:
        check()
        install()
        check()
    elif a.prepare:
        prepare(a.prepare, a.probe)
    elif a.profile:
        if a.console:
            console(a.profile, a.console, a.async_enter)
        if a.zoom:
            zoom(a.profile, a.zoom)
        if a.capture:
            capture(a.profile, a.capture)
    else:
        check()


if __name__ == '__main__':
    main()
