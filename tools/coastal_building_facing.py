"""Face coastal map models toward the ocean edge used by their spawn point."""

from collections import defaultdict
import csv
import math

import numpy as np
from PIL import Image


def coast_types(buildings):
    return {'floating_harbor'} | {
        node.val('spawn_point', kind) for kind, node in buildings.items()
        if node.val('only_costal') == 'yes' or node.val('is_port') == 'yes'
    }


def province_raster(root):
    lookup = np.zeros(1 << 24, dtype=np.int32)
    sea = set()
    with (root/'map/definition.csv').open(encoding='utf-8-sig') as file:
        for row in csv.reader(file, delimiter=';'):
            if not row or not row[0].isdecimal():
                continue
            pid, r, g, b = map(int, row[:4])
            if row[4] == 'sea':
                sea.add(pid)
            lookup[r | g << 8 | b << 16] = pid if row[4] == 'sea' else -pid if row[4] == 'land' else 0
    with Image.open(root/'map/provinces.bmp') as image:
        width, height = image.size
        raster = np.empty((height, width), dtype=np.int32)
        for top in range(0, height, 256):
            bottom = min(height, top+256)
            rgb = np.asarray(image.crop((0, top, width, bottom)).convert('RGB'), dtype=np.int32)
            raster[top:bottom] = lookup[rgb[:,:,0] | rgb[:,:,1] << 8 | rgb[:,:,2] << 16]
    return raster, sea


def edge_index(raster, provinces):
    height, width = raster.shape
    by_province, by_state, by_sea = defaultdict(list), defaultdict(list), defaultdict(list)
    by_tile = defaultdict(list)
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        # Cardinal coastline segments connect specific land and ocean provinces.
        water = np.roll(raster, shift=(dz, -dx), axis=(0, 1))
        contact = (raster < 0) & (water > 0)
        if dz:
            contact[0 if dz > 0 else -1] = False
        yy, xx = np.nonzero(contact)
        for x, y, land, sea in zip(xx, yy, -raster[yy,xx], water[yy,xx]):
            state = provinces.get(int(land))
            if state is None:
                continue
            edge = ((x+.5+dx*.5) % width, height-y-.5+dz*.5, dx, dz)
            by_province[int(land)].append(edge)
            by_state[state].append(edge)
            by_sea[state,int(sea)].append(edge)
            by_tile[int(edge[0])//32,int(edge[1])//32].append(edge)
    return tuple({key: np.asarray(edges, dtype=float) for key, edges in index.items()}
                 for index in (by_province, by_state, by_sea, by_tile))


def edge_distances(edges, x, z, width):
    delta = edges[:,:2] - (x, z)
    delta[:,0] = (delta[:,0]+width/2) % width-width/2
    dist2 = (delta**2).sum(axis=1)
    nearest = int(dist2.argmin())
    return delta, dist2, nearest, math.sqrt(dist2[nearest])


def sea_facing_rows(root, original, provinces, only_states=None):
    from state_category_modifiers import GAME, effective_buildings
    from cw import parse, walk

    kinds = coast_types(effective_buildings(GAME))
    raster, seas = province_raster(root)
    height, width = raster.shape
    by_province, by_state, by_sea, by_tile = edge_index(raster, provinces)
    with Image.open(root/'map/heightmap.bmp') as image:
        relief = np.array(image)
    retained, checked, relocated, unused_inland = [], defaultdict(int), [], []
    for line in original.decode('utf-8-sig').splitlines():
        if not line.strip():
            continue
        row = line.split(';')
        state, kind, x, old_height, z, yaw, binding = row
        sid = int(state)
        if kind not in kinds or (only_states is not None and sid not in only_states):
            retained.append(line)
            continue
        checked[kind] += 1
        binding = int(binding)
        x, z = float(x), float(z)
        edges = by_sea.get((sid, binding)) if binding in seas else by_province.get(binding)
        if edges is None:
            edges = by_state.get(sid)
        if edges is None:
            # A state split can leave an unbound dockyard slot on the inland
            # side. Discard only an unused model slot, never a built site.
            if binding == 0 and kind in {'dockyard', 'APDC_dockyard_industrial_complex'}:
                path, = (root/'history/states').glob(f'{sid}-*.txt')
                history = parse(path.read_text('utf-8-sig'))[0].get('history')
                if not any(node.key == kind and node.value and float(node.value) > 0
                           for node in walk(history.children)):
                    unused_inland.append((sid, kind))
                    continue
            raise ValueError(f'State {sid} has a coastal {kind} point but no ocean coastline')
        delta, dist2, nearest, distance = edge_distances(edges, x, z, width)
        if distance > 32:
            # Some floating points sit near an adjacent province's coastline,
            # far from the land province recorded in the last column. Their
            # visible seaward heading follows the water at the model's anchor.
            tile_x, tile_z = int(x)//32, int(z)//32
            columns = (width+31)//32
            neighbours = [((tile_x+i) % columns, tile_z+j)
                          for i in range(-1,2) for j in range(-1,2)]
            local = [by_tile[tile] for tile in neighbours if tile in by_tile]
            if local:
                local_edges = np.concatenate(local)
                local_direction = edge_distances(local_edges, x, z, width)
                if local_direction[3] <= 32:
                    edges = local_edges
                    delta, dist2, nearest, distance = local_direction
        ex, ez, nx, nz = edges[nearest]
        if distance > 32:
            # A few imported points are inland or on another continent. Snap
            # only those outliers to the same bound province/state coastline.
            offset = .5 if kind == 'floating_harbor' else -.5
            x, z = (ex+nx*offset) % width, ez+nz*offset
            row[2], row[4] = f'{x:.5f}', f'{z:.5f}'
            if kind != 'floating_harbor':
                row[3] = f'{.1*int(relief[int(height-z),int(x)]):.2f}'
            relocated.append((sid, kind, round(distance, 2)))
            delta, dist2, nearest, distance = edge_distances(edges, x, z, width)
        forward = edges[:,2:] @ edges[nearest,2:]
        nearby = (dist2 <= (distance+2.25)**2) & (forward >= 0)
        weights = np.exp(-(dist2[nearby]-dist2[nearest]) / max(3.0, 2.5*distance))
        direction = (edges[nearby,2:] * weights[:,None]).sum(axis=0)
        # From a land point, aim through the bounded ocean pixel itself.
        # Floating models already sit seaward and use the outside normal.
        in_water = raster[min(height-1,max(0,int(height-z))),int(x)%width] > 0
        if not in_water and kind != 'floating_harbor':
            to_sea = delta[nearest] + edges[nearest,2:]*.5
            if to_sea @ edges[nearest,2:] > 0:
                direction = to_sea
        dx, dz = direction
        assert dx or dz, (sid, kind)
        # The floating-harbor asset has its seaward side on local +Z. The
        # ordinary port and dock meshes have it on local -Z.
        angle = math.atan2(-dx, dz) if kind == 'floating_harbor' else math.atan2(dx, -dz)
        difference = (angle-float(yaw) + math.pi) % math.tau-math.pi
        if abs(difference) > .000005:
            row[5] = f'{angle:.6f}'
        retained.append(';'.join(row))
    separator = '\r\n' if b'\r\n' in original else '\n'
    data = separator.join(retained).encode('utf-8')
    return data, {'points': dict(checked), 'relocated': relocated, 'unused_inland': unused_inland}
