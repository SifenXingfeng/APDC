"""Paint paved streets into the native urban terrain atlas slot."""

from hashlib import file_digest
from io import BytesIO
from pathlib import Path
import re
import struct

import numpy as np
from PIL import Image
from scipy import ndimage


GAME = Path("D:/SteamLibrary/steamapps/common/Hearts of Iron IV")
TERRAIN_SHADER = "gfx/FX/pdxmap.shader"
ATLAS_FILES = tuple(f"map/terrain/atlas{normal}{level}.dds"
                    for normal in ("", "_normal") for level in range(3))
SLOT_X, SLOT_Y = 2, 2
TILE_WORLD_SIZE = 16
MAIN_HALF = .054
BRANCH_HALF = .034


def road_tile():
    # Supersample the street markings before preparing the stock mip chain.
    size = 1024
    coord = (np.arange(size, dtype=np.float32) + .5) * TILE_WORLD_SIZE / size
    x, y = np.meshgrid(coord, coord)
    local_x = np.minimum(x % 2, 2 - x % 2)
    local_y = np.minimum(y % 2, 2 - y % 2)
    main = np.minimum(local_x, local_y)
    side = np.minimum(abs(x % 2 - 1), abs(y % 2 - 1))
    main_road = main < MAIN_HALF
    side_road = side < BRANCH_HALF
    road = main_road | side_road
    curbs = ((main < MAIN_HALF + .008) | (side < BRANCH_HALF + .007)) & ~road
    rng = np.random.default_rng(206001)
    fine = rng.normal(0, 1.6, (size, size))
    broad = ndimage.gaussian_filter(rng.standard_normal((size, size)), 9, mode="wrap") * 50
    noise = fine + broad
    color = np.empty((size, size, 4), dtype=np.float32)
    color[:] = (128, 119, 108, 39)
    # Parks are small insets. Every block retains a paved edge for its buildings.
    lots = rng.random((TILE_WORLD_SIZE, TILE_WORLD_SIZE)) < .24
    margin_x = np.minimum(x % 1, 1 - x % 1)
    margin_y = np.minimum(y % 1, 1 - y % 1)
    green = lots[y.astype(int), x.astype(int)] & (margin_x > .13) & (margin_y > .13)
    green &= ~((abs(x % 1 - .5) < .018) | (abs(y % 1 - .5) < .018))
    color[green] = (106, 113, 83, 24)
    color[curbs] = (146, 140, 130, 43)
    color[side_road] = (78, 78, 73, 54)
    color[main_road] = (63, 66, 66, 66)
    divider = ((local_x < .010) & (side > BRANCH_HALF + .023) & ((y + .05) % .25 < .086))
    divider |= (local_y < .010) & (side > BRANCH_HALF + .023) & ((x + .05) % .25 < .086)
    divider &= np.maximum(local_x, local_y) > MAIN_HALF + .014
    color[divider] = (168, 166, 149, 52)
    color[..., :3] += noise[..., None]
    normal = np.full((size, size, 4), (128, 128, 255, 27), dtype=np.uint8)
    normal[..., 3][green] = 44
    normal[..., 3][road] = 52
    return Image.fromarray(np.clip(color, 0, 255).astype(np.uint8)), Image.fromarray(normal)


def patch_dds(original, tile):
    raw = bytearray(original)
    if raw[:4] != b"DDS " or raw[84:88] != b"DXT5":
        raise ValueError("Expected the native BC3 terrain atlas")
    height, width = struct.unpack_from("<II", raw, 12)
    mips, = struct.unpack_from("<I", raw, 28)
    offset = 128
    for _ in range(max(1, mips)):
        cell = width // 4
        if cell < 4:
            break  # The atlas slots share compression blocks in these tiny mips.
        assert height == width and cell % 4 == 0
        encoded = BytesIO()
        tile.resize((cell, cell), Image.Resampling.LANCZOS).save(encoded, "DDS", pixel_format="DXT5")
        payload = encoded.getbuffer()[128:]
        assert len(payload) == cell * cell
        start = offset + ((SLOT_Y * cell // 4) * (width // 4) + SLOT_X * cell // 4) * 16
        for row in range(cell // 4):
            dst = start + row * width * 4
            raw[dst:dst + 4 * cell] = payload[row * 4 * cell:(row + 1) * 4 * cell]
        offset += width * height
        width, height = width // 2, height // 2
    return raw


def write_atlas(stage):
    diffuse, normal = road_tile()
    references = {}
    for key in ATLAS_FILES:
        source = GAME / key
        with source.open("rb") as handle:
            references[key] = file_digest(handle, "sha256").hexdigest()
        target = stage / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(patch_dds(source.read_bytes(), normal if "_normal" in key else diffuse))
    image = Image.open(stage / ATLAS_FILES[0])
    cell = image.width // 4
    box = (SLOT_X * cell, SLOT_Y * cell, (SLOT_X + 1) * cell, (SLOT_Y + 1) * cell)
    image.crop(box).convert("RGB").save(stage / "street-atlas.png")
    return references


def write_shader(stage, source):
    # The native atlas remains the source of terrain color and normal data.
    # Sampling in world units aligns the urban slot to both adjacent city cells.
    shader = source.decode("utf-8")
    begin = "# APDC_CITY_TERRAIN_UV_BEGIN"
    end = "# APDC_CITY_TERRAIN_UV_END"
    shader = re.sub(re.escape(begin) + r".*?" + re.escape(end) + r"(?:\r?\n){2}", "", shader, flags=re.S)
    shader = re.sub(r"APDCSampleUrbanTerrain\((IndexU\.\w), (IndexV\.\w), "
                    r"vTileRepeat, vMipTexels, lod, Input\.prepos\.xyz\)",
                    r"sample_terrain( \1, \2, vTileRepeat, vMipTexels, lod )", shader)
    original = shader
    pattern = r"sample_terrain\( (IndexU\.\w), (IndexV\.\w), vTileRepeat, vMipTexels, lod \)"
    shader, count = re.subn(pattern, lambda m:
                            f"APDCSampleUrbanTerrain({m[1]}, {m[2]}, vTileRepeat, vMipTexels, lod, Input.prepos.xyz)",
                            shader)
    if count == 0:
        raise ValueError("Native urban terrain sample locations were not found")
    helper = f"""{begin}
PixelShader = {{
Code [[
float4 APDCSampleUrbanTerrain(float tileX, float tileY, float2 repeatUV,
                             float texels, float lod, float3 worldPosition)
{{
    if (tileX == {SLOT_X}.0f && tileY == {SLOT_Y}.0f)
        repeatUV = (float2(worldPosition.x, -worldPosition.z) + 0.5f) / {TILE_WORLD_SIZE}.0f;
    return sample_terrain(tileX, tileY, repeatUV, texels, lod);
}}
]]
}}
{end}
"""
    # Put the helper before the pixel entry points. Preserve the file's line endings.
    newline = "\r\n" if "\r\n" in original else "\n"
    location = shader.index("PixelShader")
    shader = shader[:location] + helper.replace("\n", newline) + newline + shader[location:]
    target = stage / TERRAIN_SHADER
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(shader.encode("utf-8"))
