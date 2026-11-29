"""Place unconstrained map buildings around the current victory point markers."""

from collections import Counter, defaultdict
import csv
import math
import sys

import numpy as np
from PIL import Image

from cw import parse, walk


def state_raster(root, land_owner=None):
    if land_owner is None:
        land_owner, _ = state_geography(root)
    # Positive values are state IDs, -1 is sea and 0 covers lakes/unassigned land.
    lookup = np.zeros(1 << 24, dtype=np.int16)
    with (root/'map/definition.csv').open(encoding='utf-8-sig') as file:
        for row in csv.reader(file, delimiter=';'):
            if not row or not row[0].isdigit():
                continue
            province, r, g, b = map(int, row[:4])
            if row[4] in ('sea', 'land'):
                lookup[r | g << 8 | b << 16] = -1 if row[4] == 'sea' else land_owner.get(province, 0)
    with Image.open(root/'map/provinces.bmp') as image:
        width, height = image.size
        states = np.empty((height, width), dtype=np.int16)
        for top in range(0, height, 128):
            bottom = min(height, top+128)
            rgb = np.asarray(image.crop((0, top, width, bottom)).convert('RGB'), dtype=np.int32)
            states[top:bottom] = lookup[rgb[:,:,0] | (rgb[:,:,1] << 8) | (rgb[:,:,2] << 16)]
    return states


def state_geography(root):
    provinces, scores = {}, {}
    for path in (root/'history/states').glob('*.txt'):
        state = parse(path.read_text(encoding='utf-8-sig'))[0]
        sid = int(state.val('id'))
        provinces.update((int(province.key), sid) for province in state.get('provinces').children)
        for point in walk(state.get('history').children):
            if point.key == 'victory_points' and len(point.children) == 2:
                province, score = (int(node.value) for node in point.children)
                scores[province] = max(score, scores.get(province, 0))
    return provinces, scores


def pixel_groups(raster, mask):
    y, x = np.nonzero(mask)
    ids = raster[y, x]
    order = ids.argsort(kind='stable')
    ids = ids[order]
    boundaries = np.flatnonzero(np.diff(ids)) + 1
    return {int(raster[y[run[0]], x[run[0]]]): np.column_stack((x[run], y[run]))
            for run in np.split(order, boundaries) if run.size}


def victory_points(root, provinces, scores, height):
    centres = defaultdict(list)
    expected = {province for province, score in scores.items() if score > 0}
    with (root/'map/unitstacks.txt').open(encoding='utf-8-sig') as file:
        for province, kind, x, _, z, *_ in csv.reader(file, delimiter=';'):
            province = int(province)
            if kind == '38' and province in expected:
                centres[provinces[province]].append((float(x), height-float(z), scores[province]))
                expected.remove(province)
    if expected:
        raise ValueError(f'{len(expected)} active victory points are missing actual map markers: {sorted(expected)[:12]}')
    return centres


def available_sites(rng, tiles, rivers, required):
    dry = tiles[rivers[tiles[:,1], tiles[:,0]] >= 254]
    tiles = dry if len(dry) else tiles
    if len(tiles) >= required*2:
        return tiles[rng.choice(len(tiles), min(4096, len(tiles)), replace=False)] + .5
    # Small islands still need distinct locations for every eligible building.
    spacing = max(3, math.ceil(math.sqrt((required*2)/len(tiles))))
    fractions = (np.arange(spacing)+.5)/spacing
    return np.concatenate([tiles + (x, y) for x in fractions for y in fractions])


def choose_positions(rng, pool, centres, fixed, required):
    if centres:
        cities = np.asarray(centres)
        distances = ((pool[:,None,:] - cities[None,:,:2])**2).sum(axis=2)
        rank = cities[:,2]
        # Higher-value points pull harder and remain influential farther out.
        radius = 3.5 + 2.0*np.sqrt(rank)
        weight = .06 + (np.exp(-distances/(2*radius**2)) * (rank / rank.max())**.85).sum(axis=1)
        nearest = distances.min(axis=1)
        weight *= np.maximum(.015, np.minimum(1, nearest/3.0))
    else:
        weight = np.ones(len(pool))
    spacing = np.full(len(pool), 16.)
    # Chunk to bound memory for very large states with many province anchors.
    for start in range(0, len(fixed), 100):
        anchors = np.asarray(fixed[start:start+100])
        distance = ((pool[:,None,:] - anchors[None,:,:])**2).sum(axis=2).min(axis=1)
        spacing = np.minimum(spacing, distance)
    free = np.ones(len(pool), dtype=bool)
    for _ in range(required):
        likelihood = weight * np.maximum(1e-8, np.minimum(1, spacing/12)**2) * free
        index = int(rng.choice(len(pool), p=likelihood/likelihood.sum()))
        point = pool[index]
        free[index] = False
        spacing = np.minimum(spacing, ((pool-point)**2).sum(axis=1))
        yield point


def build_positions(root, buildings, only_states=None):
    original = (root/'map/buildings.txt').read_bytes()
    provinces, scores = state_geography(root)
    raster = state_raster(root, provinces)
    height, width = raster.shape
    centres = victory_points(root, provinces, scores, height)
    with Image.open(root/'map/heightmap.bmp') as image:
        relief = np.array(image)
    with Image.open(root/'map/rivers.bmp') as image:
        assert image.mode == 'P'
        rivers = np.array(image)
    assert relief.shape == rivers.shape == raster.shape

    capped = {b.key: b.cap for b in buildings.values() if not b.coastal}
    # These existing slots are state-level map models. Coast-facing models
    # have their own placement rule and never enter the random yaw generator.
    movable = set(capped) | {'industrial_complex', 'arms_factory', 'anti_air_building', 'fuel_silo',
                           'synthetic_refinery', 'stronghold_network', 'APDC_purification_tower',
                           'nuclear_reactor_spawn', 'rocket_site_spawn'}
    retained, fixed, counts = [], defaultdict(list), defaultdict(Counter)
    for line in original.decode('utf-8-sig').splitlines():
        if not line.strip():
            continue
        state, kind, x, _, z, _, adjacent = line.split(';')
        sid = int(state)
        if kind in movable and adjacent == '0' and (only_states is None or sid in only_states):
            if kind not in capped:
                counts[sid][kind] += 1
            continue
        retained.append(line)
        pos = (float(x), height-float(z))
        if 0 <= pos[0] < width and 0 <= pos[1] < height and raster[int(pos[1]), int(pos[0])] == sid:
            fixed[sid].append(pos)

    land = pixel_groups(raster, raster > 0)
    rows, changed = [], 0
    for sid, tiles in sorted(land.items()):
        if only_states is not None and sid not in only_states:
            continue
        rng = np.random.default_rng(sid)
        count = counts[sid] | capped
        total = sum(count.values())
        pool = available_sites(rng, tiles, rivers, total)
        points = iter(choose_positions(rng, pool, centres[sid], fixed[sid], total))
        by_type = defaultdict(list)
        # Alternate building types so their first displayed levels draw from
        # the same city distribution, independently of registry order.
        for level in range(max(count.values())):
            for kind in rng.permutation(sorted(key for key, number in count.items() if number > level)):
                x, row = next(points)
                yy, xx = int(row), int(x)
                assert raster[yy, xx] == sid
                angle = rng.uniform(0, math.tau)
                by_type[kind].append(f'{sid};{kind};{x:.5f};{.1*int(relief[yy,xx]):.2f};{height-row:.5f};{angle:.7f};0')
        rows.extend(line for kind in sorted(by_type) for line in by_type[kind])
        changed += 1
    print(f'{len(rows)} unconstrained model points in {changed} states; {sum(map(len, centres.values()))} victory-point anchors')
    separator = '\r\n' if b'\r\n' in original else '\n'
    from coastal_building_facing import sea_facing_rows
    clustered = separator.join(retained + rows).encode('utf-8')
    return sea_facing_rows(root, clustered, provinces, only_states)[0]
