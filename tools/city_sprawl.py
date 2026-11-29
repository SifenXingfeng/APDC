"""Build, check and install the decorative APDC city geography."""

import argparse
from collections import Counter
from datetime import datetime
import csv
from hashlib import file_digest
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd

from city_block_models import BLENDER, BLOCKS
from city_terrain_atlas import (ATLAS_FILES, BRANCH_HALF, MAIN_HALF, TERRAIN_SHADER, TILE_WORLD_SIZE,
                                write_atlas, write_shader as write_terrain_shader)
from city_sprawl_geography import (
    CATEGORY, INDEX, ROOT, RADIUS, TO_PAT, assign_layouts, projected_cells,
    resize_footprints, study_inputs,
)


TERRAIN = "map/terrain.bmp"
CITIES = "map/cities.bmp"
TREES = "map/trees.bmp"
LIGHTS = "map/terrain/colormap_rgb_cityemissivemask_a.dds"
BASE_FILES = (TERRAIN, CITIES, TREES, LIGHTS)
GEOGRAPHY_FILES = (TERRAIN, CITIES, TREES, LIGHTS, "map/cities.txt")
MODELS = "gfx/models/apdc_city_blocks"
ENTITIES = ("gfx/entities/APDC_city_blocks.gfx", "gfx/entities/APDC_city_blocks.asset")
MESH_SHADER = "gfx/FX/pdxmesh.shader"
GRID_MARKER = "# APDC_CITY_STREET_GRID_BEGIN"
REPORT = ROOT / "docs/map-maintenance/20261128-city-sprawl"
WATCHED = (
    "map/definition.csv", "map/provinces.bmp", "map/heightmap.bmp", "map/unitstacks.txt",
    "map/buildings.txt", "map/railways.txt", "map/supply_nodes.txt",
    "common/terrain/00_terrain.txt",
    "tools/assets/pollution/initial_states.json",
    "tools/map_maintenance/baseline/current_state_files.json",
    "docs/map-maintenance/20261127-state-categories/state-development.csv",
    "docs/map-maintenance/20261127-state-categories/projection.json",
)
SITES = (
    ("London", -.1276, 51.5072), ("Paris", 2.3522, 48.8566),
    ("Berlin", 13.405, 52.52), ("Warsaw", 21.0122, 52.2297),
    ("New York", -74.006, 40.7128), ("Los Angeles", -118.2437, 34.0522),
    ("São Paulo", -46.6333, -23.5505), ("Mexico City", -99.1332, 19.4326),
    ("Cairo", 31.2357, 30.0444), ("Istanbul", 28.9784, 41.0082),
    ("Lagos", 3.3792, 6.5244), ("Johannesburg", 28.0473, -26.2041),
    ("Dubai", 55.2708, 25.2048), ("Delphi", 22.501, 38.482),
    ("Moscow", 37.6173, 55.7558), ("Yekaterinburg", 60.6057, 56.8389),
    ("Mumbai", 72.8777, 19.076), ("Delhi", 77.209, 28.6139),
    ("Bangkok", 100.5018, 13.7563), ("Jakarta", 106.8456, -6.2088),
    ("Beijing", 116.4074, 39.9042), ("Shanghai", 121.4737, 31.2304),
    ("Shenzhen", 114.0579, 22.5431), ("Tokyo", 139.6917, 35.6895),
    ("Sapporo", 141.3545, 43.0621), ("Sydney", 151.2093, -33.8688),
)


def sha(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf8")


def bitmap(path, reference, values, palette=None):
    original = Image.open(reference)
    if original.mode != "P":
        raise ValueError(f"Expected an indexed native bitmap: {reference}")
    image = Image.frombytes("P", original.size, values.astype(np.uint8).tobytes())
    image.putpalette(original.getpalette() if palette is None else palette)
    image.save(path)
    assert np.array_equal(np.asarray(Image.open(path)), values), path


def replace_art(stage, before, ids, final, layouts, data, state_info):
    (stage / "map/terrain").mkdir(parents=True, exist_ok=True)
    raw = np.asarray(Image.open(before / TERRAIN))
    terrain = raw.copy()
    vacated = (terrain == 13) & ~final
    if np.any(vacated):
        stable = (ids > 0) & ~np.isin(terrain, (13, 14, 15))
        _, near = nd.distance_transform_edt(~stable, return_indices=True)
        y, x = np.nonzero(vacated)
        terrain[y, x] = raw[near[0, y, x], near[1, y, x]]
        # Prefer the same state's local terrain on narrow coasts and borders.
        state_bounds = nd.find_objects(ids)
        for sid in np.unique(ids[vacated & (ids > 0)]):
            bounds = state_bounds[sid - 1]
            sy, sx = np.nonzero(vacated[bounds] & (ids[bounds] == sid))
            sy += bounds[0].start
            sx += bounds[1].start
            roi = (slice(max(0, sy.min() - 12), sy.max() + 13),
                   slice(max(0, sx.min() - 12), sx.max() + 13))
            eligible = stable[roi] & (ids[roi] == sid)
            if not eligible.any():
                continue
            distance, local = nd.distance_transform_edt(~eligible, return_indices=True)
            ry, rx = sy - roi[0].start, sx - roi[1].start
            valid = distance[ry, rx] <= 12
            terrain[sy[valid], sx[valid]] = raw[roi][local[0, ry[valid], rx[valid]],
                                                    local[1, ry[valid], rx[valid]]
                                                   ]
    terrain[final] = 13
    assert np.array_equal(terrain == 13, final)
    assert np.array_equal(raw[~(vacated | final)], terrain[~(vacated | final)])
    bitmap(stage / TERRAIN, before / TERRAIN, terrain)
    palette = [component for i in range(256) for component in
               (i, (53 * i) % 256, (103 * i) % 256)]
    bitmap(stage / CITIES, before / CITIES, layouts, palette)
    assert np.array_equal(layouts != 0, final)

    original = np.asarray(Image.open(before / TREES))
    trees = original.copy()
    y, x = np.nonzero(final)
    h, w = final.shape
    th, tw = trees.shape
    # A tree sample covers an area in the lower-resolution tree map.
    y0, y1 = y * th // h, ((y + 1) * th - 1) // h
    x0, x1 = x * tw // w, ((x + 1) * tw - 1) // w
    for ty in (y0, y1):
        for tx in (x0, x1):
            trees[ty, tx] = 0
    bitmap(stage / TREES, before / TREES, trees)

    payload = (before / LIGHTS).read_bytes()
    if payload[:4] != b"DDS ":
        raise ValueError("The effective terrain night mask must be a DDS")
    header = struct.unpack("<31I", payload[4:128])
    lh, lw = header[2:4]
    if (header[18:26] != (32, 0x41, 0, 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000)
            or len(payload) != 128 + lh * lw * 4 or h != 2 * lh or w != 2 * lw):
        raise ValueError("Unexpected terrain night-mask layout")
    original_color = np.frombuffer(payload, dtype=np.uint8, offset=128).reshape(lh, lw, 4)
    color = original_color.copy()
    night = np.zeros(final.shape, dtype=np.float32)
    band_scale = {"white": 1., "green": .94, "yellow": .72, "red": .40, "black": 0.}
    scales = np.zeros(int(ids.max()) + 1)
    for sid, state in state_info.items():
        scales[sid] = band_scale[state["band"]]
    night[y, x] = np.clip(27 + 56 * np.log1p(data["built"][y, x]) +
                          5 * data["core"][y, x], 30, 180) * scales[ids[y, x]]
    glow = night.reshape(lh, 2, lw, 2).mean((1, 3))
    dry_land = ((ids > 0) & (scales[ids] > 0)).reshape(lh, 2, lw, 2).mean((1, 3))
    color[:, :, 3] = np.rint(glow * dry_land).astype(np.uint8)
    assert np.array_equal(color[:, :, :3], original_color[:, :, :3])
    (stage / LIGHTS).write_bytes(payload[:128] + color.tobytes())
    assert np.array_equal(np.asarray(Image.open(stage / LIGHTS))[:, :, 3], color[:, :, 3])
    return {"legacy_urban_pixels": int((raw == 13).sum()), "tree_samples_cleared": int((trees != original).sum()),
            "night_samples": int((color[:, :, 3] > 0).sum()), "terrain_rgb_byte_identical": True}


def city_rules(stage, used):
    rules = ['types_source = "map/cities.bmp"', 'pixel_step_x = 1', 'pixel_step_y = 1', '']
    rules.append('# Palette index zero is outside the scenario footprint.')
    empty_group_model = next(iter(used))
    rules.append('city_group = { color_index = 0 density = 0 '
                 f'building = {{ distance = 1 mesh = {{ "{empty_group_model}_entity" }} }} }}')
    for model, index in INDEX.items():
        if model in used:
            rules.extend(('', 'city_group = {', f'\tcolor_index = {index}', '\tdensity = 1.0',
                          f'\tbuilding = {{ distance = 1 mesh = {{ "{model}_entity" }} }}', '}'))
    (stage / "map/cities.txt").write_text("\n".join(rules) + "\n", "utf8")


def site_report(baseline, final, ids, opening):
    a, b, c, d = json.loads((CATEGORY / "projection.json").read_bytes())["model"]
    report = []
    for name, lon, lat in SITES:
        east, north = TO_PAT.transform(lon, lat)
        x, y = int(a * east / RADIUS + b), int(c * north / RADIUS + d)
        roi = (slice(y - 4, y + 5), slice(x - 4, x + 5))
        counts = Counter(map(int, ids[roi][baseline[roi]]))
        report.append({"name": name, "longitude": lon, "latitude": lat, "x": x, "y": y,
                       "real_pixels_9x9": int(baseline[roi].sum()),
                       "opening_pixels_9x9": int(final[roi].sum()),
                       "states": {sid: opening[sid]["band"] for sid, _ in counts.most_common()}})
    return report


def preview(stage, ids, baseline, final):
    ground = np.empty((*ids.shape, 3), dtype=np.uint8)
    ground[:, :, :] = (13, 22, 30)
    ground[ids != 0] = (56, 69, 73)
    ground[baseline] = (227, 173, 91)
    ground[final] = (133, 204, 204)
    ground[final & ~baseline] = (125, 212, 131)
    Image.fromarray(ground).resize((2560, 1280), Image.Resampling.BOX).save(stage / "coverage.png")


def product_files(stage):
    shaders = (MESH_SHADER,) if (stage / MESH_SHADER).is_file() else ()
    terrain = (*ATLAS_FILES, TERRAIN_SHADER) if (stage / TERRAIN_SHADER).is_file() else ()
    return sorted((*GEOGRAPHY_FILES, *ENTITIES, *shaders, *terrain,
                   *(str(p.relative_to(stage).as_posix()) for p in (stage / MODELS).glob("*"))))


def model_stage(stage, blender):
    command = [str(blender), "-b", "-t", "4", "--python-exit-code", "4",
               "--python", str(ROOT / "tools/city_sprawl_export.py"), "--", str(stage)]
    subprocess.run(command, check=True)


def height_atlas_layout():
    with Image.open(ROOT / "map/heightmap.bmp") as source:
        width, height = source.size
    atlas_width, atlas_height = 512, 1024
    page_size = 10
    page_columns, page_rows = (width + page_size - 1) // page_size, (height + page_size - 1) // page_size
    index_texels = (page_columns * page_rows + 1) // 2
    spec_row = atlas_height - 128
    return atlas_width, atlas_height, page_size, page_columns, page_rows, index_texels, spec_row


def street_shader(stage):
    path = stage / MESH_SHADER
    path.parent.mkdir(parents=True, exist_ok=True)
    source = (ROOT / MESH_SHADER).read_bytes().split(GRID_MARKER.encode("ascii"), 1)[0]
    original = source.decode("utf-8-sig")
    # Keep the native instance position and zoom scale, using every building's
    # own ground anchor for its vertical translation.
    width, height, page_size, page_cols, _, index_texels, spec_row = height_atlas_layout()
    leaf_width = (page_size + 2) // 2
    transform = """
    float4 origin = mul(WorldMatrix, float4(0.0f, 0.0f, 0.0f, 1.0f));
    float scale = length(float3(WorldMatrix[0][1], WorldMatrix[1][1], WorldMatrix[2][1]));
    Out.vPosition = origin + float4(scale * v.vPosition.xyz, 0.0f);
    float altitude = APDCCityBuildingAltitude(origin.xz + scale * v.vUV1);
    if (altitude > 0.01f && abs(altitude - origin.y) <= 3.0f)
        Out.vPosition.y = altitude + scale * v.vPosition.y;
"""
    elevation = f"""
float4 APDCCityHeightTexel(float address)
{{
    float row = floor(address / {width}.0f);
    float2 texel = float2(address - row * {width}.0f, row);
    return tex2Dlod(CityTerrainAndSpec, float4((texel + 0.5f) / float2({width}.0f, {height}.0f), 0.0f, 0.0f));
}}

float APDCCityHeightPixel(float pageStart, float2 localPos)
{{
    float2 texel = floor(localPos * 0.5f);
    float2 parity = localPos - texel * 2.0f;
    float4 packed = APDCCityHeightTexel(pageStart + texel.y * {leaf_width}.0f + texel.x);
    return lerp(lerp(packed.r, packed.g, parity.x), lerp(packed.b, packed.a, parity.x), parity.y);
}}

float APDCCityBuildingAltitude(float2 anchor)
{{
    float2 gridPos = float2(anchor.x - floor(anchor.x / MAP_SIZE_X) * MAP_SIZE_X,
                           clamp(MAP_SIZE_Y - anchor.y - 1.0f, 0.0f, MAP_SIZE_Y - 1.0f));
    float2 base = floor(gridPos);
    float2 blend = frac(gridPos);
    float2 page = floor(base / {page_size}.0f);
    float ordinal = page.y * {page_cols}.0f + page.x;
    float address = floor(ordinal * 0.5f);
    float4 indexColor = floor(APDCCityHeightTexel(address) * 255.0f + 0.5f);
    float pageNumber = lerp(dot(indexColor.rg, float2(1.0f, 256.0f)),
                            dot(indexColor.ba, float2(1.0f, 256.0f)), ordinal - 2.0f * address);
    if (pageNumber < 1.0f)
        return -1.0f;
    float pageStart = {index_texels}.0f + (pageNumber - 1.0f) * {leaf_width ** 2}.0f;
    float2 localPos = base - page * {page_size}.0f + 1.0f;
    float nw = APDCCityHeightPixel(pageStart, localPos);
    float ne = APDCCityHeightPixel(pageStart, localPos + float2(1.0f, 0.0f));
    float sw = APDCCityHeightPixel(pageStart, localPos + float2(0.0f, 1.0f));
    float se = APDCCityHeightPixel(pageStart, localPos + float2(1.0f, 1.0f));
    return lerp(lerp(nw, ne, blend.x), lerp(sw, se, blend.x), blend.y) * 25.5f;
}}
"""
    vertices = {}
    for native, output in (("VertexPdxMeshStandard", "VertexAPDCCityBuildings"),
                           ("VertexPdxMeshStandardShadow", "VertexAPDCCityBuildingsShadow")):
        code = re.search(r"MainCode\s+" + native + r"\s*\[\[(.*?)\]\]", original, re.S)[1]
        assert code.count("mul( WorldMatrix, vPosition )") == 1, native
        code = code.replace("Out.vPosition = mul( WorldMatrix, vPosition );", transform)
        code = code.replace("mul( CastTo3x3( WorldMatrix ), v.vNormal )", "v.vNormal")
        code = code.replace("mul( CastTo3x3( WorldMatrix ), v.vTangent.xyz )", "v.vTangent.xyz")
        code = re.sub(r"\n\s*float4 vPosition = float4\( v\.vPosition\.xyz, 1\.0f? \);", "", code)
        vertices[output] = code
    shaders = "\n".join(f"MainCode {name} [[{code}]]" for name, code in vertices.items())
    pixel = re.search(r"MainCode\s+PixelPdxMeshStandard\s*\[\[(.*?)\]\]", original, re.S)[1]
    assert pixel.count("tex2D( SpecularMap, vUV0 )") == 1
    pixel = pixel.replace("tex2D( SpecularMap, vUV0 )", f"""tex2D( SpecularMap,
        (128.0f * vUV0 + float2(0.0f, {spec_row}.0f)) / float2({width}.0f, {height}.0f) )""")
    extra = f"""{GRID_MARKER}
VertexShader = {{
Samplers = {{
    CityTerrainAndSpec = {{
        Index = 1
        MagFilter = "Point"
        MinFilter = "Point"
        MipFilter = "None"
        AddressU = "Wrap"
        AddressV = "Clamp"
    }}
}}
Code [[
#ifdef APDC_CITY_HEIGHT_ANCHORS
{elevation}
#endif
]]
{shaders}
}}
PixelShader = {{ MainCode PixelAPDCCityBuildings [[{pixel}]] }}
Effect APDC_CityBuildings {{
    VertexShader = "VertexAPDCCityBuildings"
    PixelShader = "PixelAPDCCityBuildings"
    DepthStencilState = "DepthStencilStateTransparencyPassthrough"
    Defines = {{ "EMISSIVE" "PDX_IMPROVED_BLINN_PHONG" "RIM_LIGHT" "PDX_SNOW" "PDX_MESH_UV1" "APDC_CITY_HEIGHT_ANCHORS" }}
}}
Effect APDC_CityBuildingsShadow {{
    VertexShader = "VertexAPDCCityBuildingsShadow"
    PixelShader = "PixelPdxMeshStandardShadow"
    Defines = {{ "PDX_SNOW" "PDX_MESH_UV1" "APDC_CITY_HEIGHT_ANCHORS" }}
}}
# APDC_CITY_STREET_GRID_END
"""
    if not source.endswith(b"\n"):
        source += b"\n"
    path.write_bytes(source + extra.encode("utf-8"))


def street_height(stage):
    height = np.asarray(Image.open(ROOT / "map/heightmap.bmp"))
    width, height_texels, size, page_cols, _, index_texels, spec_row = height_atlas_layout()
    rows, cols = height.shape
    city = np.asarray(Image.open(stage / CITIES)) != 0
    contact = nd.maximum_filter(city, size=5, mode=("constant", "wrap"))
    y, x = np.nonzero(contact)
    active = np.unique((y // size) * page_cols + x // size)
    lane_width = (size + 2) // 2
    leaf_texels = lane_width ** 2
    if index_texels + len(active) * leaf_texels > spec_row * width:
        raise ValueError("The elevation pages exceed the city material texture")
    atlas = np.zeros((height_texels, width, 4), dtype=np.uint8)
    flat = atlas.reshape(-1, 4)
    index = np.zeros((index_texels * 2, 2), dtype=np.uint8)
    page_numbers = np.arange(1, len(active) + 1)
    index[active, 0] = page_numbers % 256
    index[active, 1] = page_numbers // 256
    flat[:index_texels] = index.reshape(-1, 4)
    offsets = np.arange(-1, size + 1)
    for k, ordinal in enumerate(active):
        py, px = divmod(ordinal, page_cols)
        tile = height[np.ix_(np.clip(py * size + offsets, 0, rows - 1), (px * size + offsets) % cols)]
        texels = np.stack((tile[::2, ::2], tile[::2, 1::2], tile[1::2, ::2], tile[1::2, 1::2]), axis=-1)
        start = index_texels + k * leaf_texels
        flat[start:start + leaf_texels] = texels.reshape(-1, 4)
    standalone = stage / MODELS / "APDC_city_spec.dds"
    path = stage / MODELS / "APDC_city_terrain_and_spec.dds"
    if standalone.is_file():
        original = np.asarray(Image.open(standalone))
        standalone.unlink()
    else:
        original = np.asarray(Image.open(path))[-128:, :128]
    atlas[spec_row:spec_row + 128, :128] = original
    payload = np.ascontiguousarray(atlas[..., [2, 1, 0, 3]])
    fields = [124, 0x100F, height_texels, width, width * 4, 0, 0] + [0] * 11
    fields += [32, 0x41, 0, 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000]
    fields += [0x1000, 0, 0, 0, 0]
    with path.open("wb") as target:
        target.write(b"DDS " + struct.pack("<31I", *fields))
        target.write(memoryview(payload))
    assert np.array_equal(np.asarray(Image.open(path)), atlas)


def audit_streets(stage):
    details = json.loads((stage / "mesh-audit.json").read_bytes())
    assert all(value["ground_geometry"] is False for value in details.values())
    low_rise = {block.layout for block in BLOCKS[:7]}
    tile = [index for name, index in INDEX.items() if name.split("_", 3)[3] in low_rise]
    city = np.asarray(Image.open(stage / CITIES))
    suburban = np.isin(city, tile)
    east = suburban & np.roll(suburban, -1, axis=1)
    south = suburban[:-1, :] & suburban[1:, :]
    # Every neighboring pair shares both the central connector and the perimeter street.
    # Crossings between different block layouts and climates use the same geometry.
    data = {"low_rise_model_variants": len(tile), "models_without_terrain_base": len(details),
            "low_rise_cells": int(suburban.sum()),
            "east_west_joins": int(east.sum()), "north_south_joins": int(south.sum()),
            "mixed_layout_joins": int((east & (city != np.roll(city, -1, axis=1))).sum() +
                                      (south & (city[:-1, :] != city[1:, :])).sum()),
            "street_profile": {"major_road_spacing": 2.0, "parcel_spacing": 1.0,
                               "urban_tile_world_size": TILE_WORLD_SIZE,
                               "major_road_width": 2 * MAIN_HALF, "branch_road_width": 2 * BRANCH_HALF,
                               "native_urban_texture_slot": 10}}
    data["native_terrain_atlas_sources"] = write_atlas(stage)
    write_terrain_shader(stage, (ROOT / TERRAIN_SHADER).read_bytes())
    dump(stage / "street-grid.json", data)
    return data


def build_streets(args):
    stage = args.stage
    installed = json.loads((REPORT / "manifest.json").read_bytes())
    check_hashes(ROOT, installed["files"])
    check_hashes(ROOT, installed["geography"])
    stage.mkdir(parents=True, exist_ok=True)
    for key in installed["files"]:
        target = stage / key
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / key, target)
    for name in ("audit.json", "state-coverage.csv", "coverage.png", "mesh-audit.json"):
        shutil.copyfile(REPORT / name, stage / name)
    model_stage(stage, args.blender)
    street_shader(stage)
    street_height(stage)
    joins = audit_streets(stage)
    audit = json.loads((stage / "audit.json").read_bytes())
    audit["native_triangle_instances"] = validate_bindings(stage, audit["used_models"])
    dump(stage / "audit.json", audit)
    for shader in (MESH_SHADER, TERRAIN_SHADER):
        installed["geography"].pop(shader, None)
    installed["files"] = {key: sha(stage / key) for key in product_files(stage)}
    dump(stage / "manifest.json", installed)
    print(json.dumps(joins, ensure_ascii=False), flush=True)


def validate_bindings(stage, used):
    model_audit = json.loads((stage / "mesh-audit.json").read_bytes())
    assert set(model_audit) == INDEX.keys()
    assert len({name.split("_", 3)[3] for name in used}) == len(BLOCKS), "Unused city block layout"
    script = (stage / "map/cities.txt").read_text("utf8")
    nodes = (stage / ENTITIES[1]).read_text("utf8")
    names = set(re.findall(r'"(APDC_city_\w+)_entity"', script))
    assert names == used.keys()
    assert set(re.findall(r'name = "(APDC_city_\w+)_entity"', nodes)) == INDEX.keys()
    assert all((stage / MODELS / f"{key}.mesh").is_file() for key in INDEX)
    indices = set(np.unique(np.asarray(Image.open(stage / CITIES)))) - {0}
    assert indices == {INDEX[k] for k in used}
    return sum(used[name] * model_audit[name]["triangles"] for name in used)


def build(args):
    stage = args.stage
    record = REPORT / "installation.json"
    prior_basemap = json.loads(record.read_bytes()).get("terrain_basemap") if record.is_file() else None
    before = args.base or (Path(prior_basemap) if prior_basemap else ROOT)
    stage.mkdir(parents=True, exist_ok=True)
    watched = {key: sha(ROOT / key) for key in WATCHED}
    if not args.reuse_meshes:
        model_stage(stage, args.blender)
    sources = {"built": args.built, "smod": args.smod, "nonres": args.nonres}
    if args.built_2020:
        sources["built_2020"] = args.built_2020
    provenance = {k: {"name": path.name, "sha256": sha(path)}
                  for k, path in {**sources, "climate": args.climate, "countries": args.countries}.items()}
    ids, states = study_inputs()
    print(f"Projecting settlement evidence for {len(states)} states", flush=True)
    data, offsets = projected_cells(ids, sources)
    terrain = np.asarray(Image.open(before / TERRAIN))
    height = np.asarray(Image.open(ROOT / "map/heightmap.bmp"))
    baseline, final, score = resize_footprints(ids, states, data, terrain, height)
    layouts, used, cultures, climate_missing, zoning = assign_layouts(
        ids, final, baseline, score, data, states, args.countries, args.climate)
    art = replace_art(stage, before, ids, final, layouts, data, states)
    city_rules(stage, used)
    street_shader(stage)
    street_height(stage)
    audit_streets(stage)
    triangle_instances = validate_bindings(stage, used)
    preview(stage, ids, baseline, final)
    sites = site_report(baseline, final, ids, states)
    bands = {}
    for band in ("black", "red", "yellow", "green", "white"):
        rows = [row for row in states.values() if row["band"] == band]
        bands[band] = {k: sum(row[k] for row in rows)
                       for k in ("reality_pixels", "opening_pixels", "opening_added")}
        bands[band]["states"] = len(rows)
        bands[band]["vanished_states"] = sum(
            row["reality_pixels"] > 0 and row["opening_pixels"] == 0 for row in rows)
    audit = {"size": list(reversed(ids.shape)), "data": provenance, "projection_offsets": offsets,
             "actual_built_km2": round(float(data["built"].sum()), 3), "bands": bands,
             "placements": sum(used.values()), "native_triangle_instances": triangle_instances,
             "used_models": used, "cultural_profiles": cultures, "climate_fallbacks": climate_missing,
             "zoning": zoning,
             "coverage": art, "landmarks": sites, "states": states}
    if args.built_2020:
        audit["observed_2020_built_km2"] = round(float(data["built_2020"].sum()), 3)
    dump(stage / "audit.json", audit)
    with (stage / "state-coverage.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        rows = [dict(state_id=sid, **row) for sid, row in sorted(states.items())]
        output = csv.DictWriter(handle, fieldnames=list(rows[0]))
        output.writeheader()
        output.writerows(rows)
    files = {key: sha(stage / key) for key in product_files(stage)}
    origin = {key: sha(before / key) for key in BASE_FILES}
    dump(stage / "manifest.json", {"files": files, "geography": watched, "legacy": origin,
                                   "base_directory": str(before.resolve())})
    print(json.dumps({"used_models": len(used), "placements": sum(used.values()),
                      "bands": bands, "coverage": art}, ensure_ascii=False), flush=True)


def check_hashes(base, rows):
    for key, checksum in rows.items():
        path = base / key
        if not path.is_file() or sha(path) != checksum:
            raise ValueError(f"File differs from the verified build: {path}")


def install(stage):
    manifest = json.loads((stage / "manifest.json").read_bytes())
    files = manifest["files"]
    assert set(files) == set(product_files(stage))
    check_hashes(ROOT, manifest["geography"])
    check_hashes(stage, files)
    try:
        check_hashes(ROOT, files)
        print("Installed city art matches the staged build.")
        return
    except ValueError:
        pass
    previous = REPORT / "manifest.json"
    record = REPORT / "installation.json"
    prior = json.loads(record.read_bytes()) if record.is_file() else {}
    if previous.is_file():
        old = json.loads(previous.read_bytes())
        check_hashes(ROOT, old["files"])
        check_hashes(ROOT, old["geography"])
    else:
        old = {"files": {}}
        check_hashes(ROOT, manifest["legacy"])
    base = Path(manifest["base_directory"]) if "base_directory" in manifest else ROOT
    if base == ROOT and prior:
        base = Path(prior.get("terrain_basemap") or (Path(prior["backup"]) / "before"))
    backup = (ROOT.parent / ".codex_backups/APDC" /
              (datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "-city-sprawl"))
    backup.mkdir(parents=True)
    modified = {key: checksum for key, checksum in files.items()
                if not (ROOT / key).is_file() or sha(ROOT / key) != checksum}
    retired = sorted(set(old["files"]) - set(files))
    assert all(key.startswith(MODELS + "/") for key in retired), retired
    original = {}
    backup_keys = dict.fromkeys((*modified, *retired, *(BASE_FILES if base == ROOT else ())))
    for key in backup_keys:
        target = ROOT / key
        if target.is_file():
            copy = backup / "before" / key
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, copy)
            original[key] = sha(copy)
        else:
            original[key] = None
    logs = ROOT.parent.parent / "logs"
    for name in ("error.log", "game.log", "system.log"):
        if (logs / name).is_file():
            (backup / "logs").mkdir(exist_ok=True)
            shutil.copy2(logs / name, backup / "logs" / name)
    dump(backup / "before.json", original)
    dump(backup / "inputs.json", json.loads((stage / "audit.json").read_bytes())["data"])
    basemap = backup / "before" if base == ROOT else base
    check_hashes(basemap, manifest["legacy"])
    changed = []
    try:
        for key in modified:
            target = ROOT / key
            target.parent.mkdir(parents=True, exist_ok=True)
            pending = target.with_name(target.name + ".city-install")
            try:
                shutil.copyfile(stage / key, pending)
                pending.replace(target)
                changed.append(key)
            finally:
                pending.unlink(missing_ok=True)
        for key in retired:
            (ROOT / key).unlink()
            changed.append(key)
        check_hashes(ROOT, files)
        check_hashes(ROOT, manifest["geography"])
    except Exception:
        for key in reversed(changed):
            target = ROOT / key
            if original[key] is None:
                target.unlink()
            else:
                shutil.copy2(backup / "before" / key, target)
        raise
    REPORT.mkdir(parents=True, exist_ok=True)
    for name in ("audit.json", "state-coverage.csv", "manifest.json", "coverage.png", "mesh-audit.json",
                 "street-grid.json", "street-atlas.png"):
        if name in ("street-grid.json", "street-atlas.png") and not (stage / name).exists():
            continue
        shutil.copy2(stage / name, REPORT / name)
    dump(record, {"backup": str(backup), "terrain_basemap": str(basemap), "installed_files": len(files),
                  "changed_files": len(changed)})
    print(f"Installed {len(changed)} changes and checked {len(files)} files. Backup: {backup}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stage", type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--build", action="store_true")
    mode.add_argument("--build-streets", action="store_true")
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--check", action="store_true")
    p.add_argument("--base", type=Path, help="legacy map files directory when rebuilding")
    p.add_argument("--blender", type=Path, default=BLENDER)
    p.add_argument("--reuse-meshes", action="store_true")
    for name in ("built", "built-2020", "smod", "nonres", "climate", "countries"):
        p.add_argument("--" + name, type=Path)
    args = p.parse_args()
    if args.build:
        if not all((args.stage, args.built, args.smod, args.nonres, args.climate, args.countries)):
            p.error("building needs a stage and all five coverage, climate and culture inputs")
        build(args)
    elif args.build_streets:
        if not args.stage:
            p.error("building street assets needs a stage")
        build_streets(args)
    elif args.apply:
        if not args.stage:
            p.error("installing needs a verified build stage")
        install(args.stage)
    else:
        manifest = json.loads(((args.stage or REPORT) / "manifest.json").read_bytes())
        check_hashes(ROOT, manifest["files"])
        check_hashes(ROOT, manifest["geography"])
        print(f"Verified {len(manifest['files'])} city art files and {len(manifest['geography'])} input hashes.")


if __name__ == "__main__":
    main()
