"""Pack narrow sectors while retaining their native center and alpha hit area."""

from PIL import Image, ImageDraw


PIE_SIZE = 256
PIE_WIDTH = 16
PIE_LEFT = (PIE_SIZE - PIE_WIDTH) // 2
PIE_GROUP = 32


def crop_sector(tile):
    assert tile.size == (PIE_SIZE, PIE_SIZE)
    left, _, right, _ = tile.getchannel('A').getbbox()
    assert PIE_LEFT + 2 <= left < right <= PIE_LEFT + PIE_WIDTH - 2
    return tile.crop((PIE_LEFT, 0, PIE_LEFT + PIE_WIDTH, PIE_SIZE))


def sector_mask():
    alpha = Image.new('L', (2048, 2048))
    ImageDraw.Draw(alpha).pieslice((0, 0, 2047, 2047), start=-90, end=-89, fill=255)
    tile = Image.new('RGBA', (PIE_SIZE, PIE_SIZE))
    tile.putalpha(alpha.resize(tile.size, Image.Resampling.LANCZOS))
    return crop_sector(tile).getchannel('A')


def palette_atlas(colors, alpha):
    atlas = Image.new('RGBA', (PIE_WIDTH * len(colors), PIE_SIZE))
    for index, color in enumerate(colors):
        tile = Image.new('RGBA', alpha.size, (*color, 255))
        tile.putalpha(alpha)
        atlas.paste(tile, (index * PIE_WIDTH, 0))
    return atlas


def compact_atlas(atlas, frames):
    assert atlas.size == (PIE_SIZE * frames, PIE_SIZE)
    packed = Image.new('RGBA', (PIE_WIDTH * frames, PIE_SIZE))
    for index in range(frames):
        start = index * PIE_SIZE
        tile = atlas.crop((start, 0, start + PIE_SIZE, PIE_SIZE))
        packed.paste(crop_sector(tile), (index * PIE_WIDTH, 0))
    return packed
