"""Native 2060 pollution system: approved artwork, labelled-save import and checks."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict, deque
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import struct
import sys
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).resolve().parents[1]
GAME = Path('D:/SteamLibrary/steamapps/common/Hearts of Iron IV')
ASSETS = ROOT / 'tools/assets/pollution'
REPORT = ROOT / 'docs/pollution/20261121'
DIFFUSION_FRACTION = Decimal('0.02')
RED_ENDPOINTS = (100.0, 45.0)
YELLOW_ENDPOINTS = (37.5, 12.5)
GREEN_RINGS = {1: 7.5, 2: 5.0, 3: 2.5}
sys.path.insert(0, str(ROOT / 'tools/unit_overhaul'))
from cw import parse, walk, patches
from state_icons import STATUS, STATUS_FRAME, STATUS_SPRITE, STATUS_TEXTURE, show_status_above_black_art


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


_BACKUP = None
_ORIGINAL_FILES = {}
def backup_path():
    global _BACKUP
    if _BACKUP is None:
        marker = ROOT / 'tools/.pollution-backup-path'
        if marker.exists():
            _BACKUP = Path(marker.read_text('utf-8').strip())
        else:
            name = datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%d-%H%M%S')
            _BACKUP = ROOT.parent / '.codex_backups/APDC' / (name + '-pollution')
            _BACKUP.mkdir(parents=True, exist_ok=True)
    return _BACKUP


def put(path, data):
    if isinstance(data, str):
        data = data.encode('utf-8')
    if path.exists() and path.read_bytes() == data:
        return
    b = backup_path()
    rel = path.relative_to(ROOT)
    snapshot = b / 'before-sha256.json'
    if str(b) not in _ORIGINAL_FILES:
        _ORIGINAL_FILES[str(b)] = json.loads(snapshot.read_text('utf-8')) if snapshot.exists() else None
    original_files = _ORIGINAL_FILES[str(b)]
    original = original_files is None or rel.as_posix() in original_files
    dst = b / ('before' if original else 'working-versions') / rel
    if path.exists() and not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dst)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def labelled_owners(path):
    """Read direct state-owner fields, not country history, from HOI4bin.

    Clausewitz binary scalar layout: jomini binary::LexemeId. Field IDs are
    verified against this labelled 1.20 save and the complete current state set.
    No token dictionary, save conversion, executable injection or save writes.
    """
    data = path.read_bytes()
    assert data.startswith(b'HOI4bin'), 'Expected the supplied binary labelled save'
    pos = 7
    stack = []
    previous = before = None
    owners = {}
    while pos < len(data):
        token = struct.unpack_from('<H', data, pos)[0]
        pos += 2
        if token in (15, 23):
            length = struct.unpack_from('<H', data, pos)[0]
            pos += 2
            value = data[pos:pos + length].decode('utf-8', errors='replace')
            pos += length
        elif token in (12, 20):
            value = struct.unpack_from('<i' if token == 12 else '<I', data, pos)[0]
            pos += 4
        elif token == 14:
            value = bool(data[pos]); pos += 1
        elif token in (13, 359, 668, 791):
            size = 4 if token == 13 else 8
            value = ('number', data[pos:pos + size])
            pos += size
        else:
            value = ('token', token)
        if token == 3:
            stack.append(before if previous == ('token', 1) else None)
        elif token == 4:
            assert stack, ('Binary nesting underflow', pos)
            stack.pop()
        elif (len(stack) == 2 and stack[0] == ('token', 0x2e3b)
              and isinstance(stack[1], int) and previous == ('token', 1)
              and before == ('token', 0x283e)):
            assert re.fullmatch('[A-Z0-9]{3}', value), value
            assert stack[1] not in owners
            owners[stack[1]] = value
        before, previous = previous, value
        if owners and not stack:
            break  # The complete state section has ended; other save data is irrelevant.
    assert owners
    return owners


def distances(graph, sources, allowed):
    result = {s: 0 for s in sources}
    queue = deque(sources)
    while queue:
        s = queue.popleft()
        for other in graph[s]:
            if other in allowed and other not in result:
                result[other] = result[s] + 1
                queue.append(other)
    return result


def build_topology():
    from strategic_regions import load_map, load_regions, load_states
    definitions, raster, centers, area, border, neighbors = load_map()
    states, state_of = load_states()
    regions, region_of = load_regions()
    graph = defaultdict(set)
    sea = {f'sea_{region_of[p]}' for p in definitions
           if p and definitions[p]['type'] == 'sea'}
    def node(p):
        if p in state_of:
            return state_of[p]
        if p in region_of and definitions[p]['type'] == 'sea':
            return f'sea_{region_of[p]}'
        return None
    for a, b in border:
        na, nb = node(a), node(b)
        if na is not None and nb is not None and na != nb:
            graph[na].add(nb); graph[nb].add(na)
    # Native scripted neighbours include traversable straits but not impassable edges.
    straits = set()
    for line in (ROOT / 'map/adjacencies.csv').read_text('utf-8-sig').splitlines()[1:]:
        row = line.split(';')
        if len(row) < 3 or not row[0].lstrip('-').isdigit() or int(row[0]) < 0:
            continue
        a, b = map(int, row[:2]); na, nb = node(a), node(b)
        if na is None or nb is None or na == nb:
            continue
        if row[2] == 'sea' and isinstance(na, int) and isinstance(nb, int):
            straits.add((na, nb))
        elif row[2] == 'land':
            graph[na].add(nb); graph[nb].add(na)
    # Pollution is physical and can diffuse across an impassable land boundary.
    # The generated neighbour arrays deliberately use pixel adjacency, not the
    # engine's movement-filtered every_neighbor_state iterator.
    physical = defaultdict(set)
    for a, b in border:
        if a in state_of and b in state_of and state_of[a] != state_of[b]:
            physical[state_of[a]].add(state_of[b]); physical[state_of[b]].add(state_of[a])
    for s in states:
        physical[s].update(n for n in graph[s] if isinstance(n, int))
    for a, b in straits:
        physical[a].add(b); physical[b].add(a)
    return states, graph, sea, physical


def interpolate_band(members, high, low, graph, sea, high_value, low_value):
    dh = distances(graph, high, members | high | sea)
    dl = distances(graph, low, members | low | sea)
    return interpolate_distances(members, dh, dl, high_value, low_value)


def opening_sea_zones(black, red, graph, sea):
    sea_red = {node for node in sea if graph[node] & black}
    sea_yellow = {node for node in sea - sea_red if graph[node] & (red | sea_red)}
    return sea_red, sea_yellow


def interpolate_opening_red(members, black, yellow, graph):
    """Count red land states and red strategic sea regions as one step each."""
    outer = {node for node in members if graph[node] & yellow}
    assert outer, 'No red regions touch a yellow region'
    to_black = distances(graph, black, members | black)
    to_outer = distances(graph, outer, members)
    high, low = (Decimal(str(value)) for value in RED_ENDPOINTS)
    values, details, pending = {}, {}, []
    for node in sorted(members, key=str):
        inner_steps, outer_steps = to_black.get(node), to_outer.get(node)
        details[node] = {'distance_to_black': inner_steps,
                         'distance_to_red_yellow_border': outer_steps}
        if node in outer:
            values[node] = low
        elif inner_steps is not None and outer_steps is not None:
            values[node] = high - (high - low) * inner_steps / (inner_steps + outer_steps)
        else:
            pending.append(node)
    resolved = tuple(values)
    for node in pending:
        field = 'distance_to_black' if node in to_black else 'distance_to_red_yellow_border'
        target = details[node][field]
        assert target is not None, ('Red region lacks both gradient endpoints', node)
        peers = [peer for peer in resolved if details[peer][field] is not None]
        assert peers, ('Red region lacks comparable gradient peers', node)
        gap = min(abs(details[peer][field] - target) for peer in peers)
        candidates = [peer for peer in peers if abs(details[peer][field] - target) == gap]
        values[node] = sum(values[peer] for peer in candidates) / len(candidates)
        details[node]['same_gradient_peers'] = candidates
    return {node: float(value.quantize(Decimal('.01'), rounding=ROUND_HALF_UP))
            for node, value in values.items()}, details


def interpolate_distances(members, dh, dl, high_value, low_value):
    values = {}
    details = {}
    pending = []
    for s in sorted(members):
        h, l = dh.get(s), dl.get(s)
        details[s] = {'high_distance': h, 'low_distance': l}
        if h is not None and l is not None:
            a, b = max(0, h - 1), max(0, l - 1)
            values[s] = ((high_value + low_value) / 2 if a + b == 0 else
                         (high_value * b + low_value * a) / (a + b))
        else:
            pending.append(s)
    for s in pending:
        h, l = dh.get(s), dl.get(s)
        # User: a missing endpoint uses other states in the same gradient.
        field, distance = ('high_distance', h) if h is not None else ('low_distance', l)
        peers = [k for k in values if details[k][field] == distance]
        if not peers and distance is not None:
            nearest = min((abs(details[k][field] - distance) for k in values
                           if details[k][field] is not None), default=None)
            peers = [k for k in values if details[k][field] is not None
                     and abs(details[k][field] - distance) == nearest]
        assert peers, ('No comparable same-gradient states', s, h, l)
        values[s] = sum(values[k] for k in peers) / len(peers)
        details[s]['same_gradient_peers'] = peers
    return values, details


def import_inputs(save, art, background):
    from PIL import Image
    states, graph, sea, physical = build_topology()
    owners = labelled_owners(save)
    assert set(owners) == set(states), ('State IDs changed', set(owners) ^ set(states))
    base = json.loads((ROOT / 'tools/map_maintenance/baseline/initial_territories.json').read_text('utf-8'))
    changes = {s: v for s, v in owners.items() if v != base[str(s)]['owner']}
    assert all(v in ('D10', 'D11') for v in changes.values()), changes
    black = {s for s, v in owners.items() if v == 'D10'}
    red = {s for s, v in owners.items() if v == 'ZZZ'}
    yellow = {s for s, v in owners.items() if v == 'D11'}
    rest = set(states) - black - red - yellow
    values = {s: 100.0 for s in black}
    sea_red, sea_yellow = opening_sea_zones(black, red, graph, sea)
    red_values, red_distances = interpolate_opening_red(red | sea_red, black, yellow | sea_yellow, graph)
    rv = {s: red_values[s] for s in red}
    rd = {s: red_distances[s] for s in red}
    yv, yd = interpolate_band(yellow, red | black, rest, graph, sea, *YELLOW_ENDPOINTS)
    values.update(rv); values.update(yv)
    rings = distances(graph, yellow, rest | yellow | sea)
    for s in rest:
        values[s] = GREEN_RINGS.get(rings.get(s), 0.0)
    dist = {str(s): {'level': float(Decimal(str(values[s])).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)),
                    'black': s in black, 'marked_as': owners[s] if s in black | red | yellow else None,
                    'owner': 'ZZZ' if s in black | red else base[str(s)]['owner'],
                    'neighbors': sorted(physical[s]),
                    'gradient': rd.get(s, yd.get(s, {'yellow_distance': rings.get(s)}))}
            for s in sorted(states)}
    # Coreless islands must also be able to find a nearby receiving country.
    # These maritime links are for restitution only; weekly diffusion is still
    # between physically neighbouring land states, as requested.
    coastal = {n: {x for x in graph[n] if isinstance(x, int)} for n in sea}
    for s in states:
        recipients = set(physical[s])
        frontier = {n for n in graph[s] if n in sea}
        seen = set(frontier)
        while frontier:
            choices = set().union(*(coastal[n] for n in frontier)) - {s}
            if choices:
                recipients.update(choices)
                break
            frontier = {x for n in frontier for x in graph[n] if x in sea and x not in seen}
            seen.update(frontier)
        dist[str(s)]['return_neighbors'] = sorted(recipients)
    assert all(dist[str(s)]['owner'] != 'ZZZ' for s in yellow)
    ASSETS.mkdir(parents=True, exist_ok=True)
    for name in ('污染条.png', '污染条卡扣.png', '向左移动.png', '向右移动.png', '黑区污染条.png'):
        put(ASSETS / name, (art / name).read_bytes())
    put(ASSETS / 'state_background.png', background.read_bytes())
    with Image.open(background) as im:
        import reconstruction
        assert im.size == ((616, 889) if reconstruction.enabled() else (524, 889))
    put(ASSETS / 'initial_states.json', json.dumps(dist, ensure_ascii=False, indent=2) + '\n')
    config = {'save_sha256': sha(save.read_bytes()), 'save_name': save.name,
              'state_count': len(states), 'sea_steps': 'strategic_region',
              'same_state_both_endpoints': 'arithmetic_mean',
              'red_gradient': {'inner_anchor': 'black_zone', 'outer_anchor': 'red_touching_yellow',
                               'outer_anchor_takes_priority': True, 'mixed_land_sea': True},
              'missing_endpoint': 'same_gradient_peers',
              'diffusion_fraction': float(DIFFUSION_FRACTION),
              'gradient_endpoints': {'red': list(RED_ENDPOINTS), 'yellow': list(YELLOW_ENDPOINTS),
                                     'green_rings': GREEN_RINGS, 'white_from_ring': 4},
              'max_neighbors': max(len(physical[s]) for s in states),
              'inputs': {p: sha((ROOT / p).read_bytes()) for p in
                         ('map/provinces.bmp', 'map/definition.csv', 'map/adjacencies.csv')},
              'art_sha256': {p.name: sha(p.read_bytes()) for p in ASSETS.glob('*.png')},
              'counts': dict(Counter('black' if s in black else 'red' if s in red else
                                    'yellow' if s in yellow else 'green' if values[s] else 'white' for s in states))}
    put(ASSETS / 'manifest.json', json.dumps(config, ensure_ascii=False, indent=2) + '\n')
    write_json(REPORT / 'initial-distribution.json', {'summary': config, 'states': dist})
    print(json.dumps(config, ensure_ascii=False))


def recalculate_initial():
    """Reuse archived zone identities and exact topology distances, not a live save.

    Rebuild/import topology explicitly if the map changes. This operation only
    changes approved pollution levels, preserving owners and neighbour lists.
    """
    dist = json.loads((ASSETS / 'initial_states.json').read_text('utf-8'))
    manifest = json.loads((ASSETS / 'manifest.json').read_text('utf-8'))
    for name, digest in manifest['inputs'].items():
        assert sha((ROOT / name).read_bytes()) == digest, ('Topology changed', name)
    from pollution_red_gradient import update_archives
    sea_path = ASSETS / 'sea/initial_seas.json'
    sea_config = json.loads(sea_path.read_text('utf-8'))
    update_archives(dist, sea_config, manifest, build_topology()[1])
    put(sea_path, json.dumps(sea_config, ensure_ascii=False, indent=2) + '\n')
    yellow = {int(s) for s, d in dist.items() if d['marked_as'] == 'D11'}
    dh = {s: dist[str(s)]['gradient']['high_distance'] for s in yellow}
    dl = {s: dist[str(s)]['gradient']['low_distance'] for s in yellow}
    values, details = interpolate_distances(yellow, dh, dl, *YELLOW_ENDPOINTS)
    for s, value in values.items():
        dist[str(s)]['level'] = float(Decimal(str(value)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))
        dist[str(s)]['gradient'] = details[s]
    for data in dist.values():
        if data['marked_as'] is None:
            data['level'] = GREEN_RINGS.get(data['gradient']['yellow_distance'], 0.0)
    manifest['diffusion_fraction'] = float(DIFFUSION_FRACTION)
    manifest['gradient_endpoints'] = {'red': list(RED_ENDPOINTS), 'yellow': list(YELLOW_ENDPOINTS),
                                      'green_rings': GREEN_RINGS, 'white_from_ring': 4}
    manifest['counts'] = dict(Counter('black' if d['black'] else 'red' if d['level'] > 40 else
                                     'yellow' if d['level'] > 10 else 'green' if d['level'] > 0 else
                                     'white' for d in dist.values()))
    put(ASSETS / 'initial_states.json', json.dumps(dist, ensure_ascii=False, indent=2) + '\n')
    put(ASSETS / 'manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    write_json(REPORT / 'initial-distribution.json', {'summary': manifest, 'states': dist})


def adapt_state_panel(text):
    """Move existing native controls exactly once; leave their descendants intact."""
    nodes = parse(text)
    root = next(n for n in walk(nodes) if n.val('name') == 'countrystateview')
    info = next(n for n in walk(nodes) if n.val('name') == 'state_info_window')
    edits = []
    changes = []
    def change(node, field, value):
        child = node.get(field)
        assert child, (node.val('name'), field)
        edits.append((child.value_start, child.value_end, value))
        changes.append({'control': node.val('name'), 'field': field, 'after': value})
    def shift(node, field, amount):
        child = node.get(field)
        if child:
            value = text[child.value_start:child.value_end]
            value = re.sub(r'\by\s*=\s*(-?\d+)\b',
                           lambda m: 'y = ' + str(int(m[1]) + amount), value)
            change(node, field, value)
    shift(root, 'position', -86); shift(root, 'show_position', -86)
    for n in (root, info):
        child = n.get('size')
        value = re.sub(r'height\s*=\s*(\d+)', lambda m: 'height = ' + str(int(m[1]) + 86),
                       text[child.value_start:child.value_end])
        change(n, 'size', value)
    for n in info.children:
        if n.val('name') != 'Background' and n.val('name') not in (
                'state_owners_size_when_owner_is_controller', 'state_owners_size_when_owner_is_not_controller'):
            shift(n, 'position', 86)
    for n in root.children:
        if n.val('name') in ('province_info_window', 'close_button', 'scorched_earth_state_button'):
            shift(n, 'position', 86)
    # Native code applies this position inside province_info_window, which has
    # already moved down by 86. Shifting the shared icon anchor would do it twice.
    result = patches(text, edits)
    import reconstruction
    if reconstruction.enabled():
        result, extra = reconstruction.adapt_state_panel(result)
        changes.extend(extra)
    return result, changes


def install_art():
    from PIL import Image
    gfx = ['spriteTypes = {']
    names = [('污染条.png', 'bar', 1), ('污染条卡扣.png', 'marker', 4),
             ('向左移动.png', 'left', 1), ('向右移动.png', 'right', 1),
             ('黑区污染条.png', 'black', 1)]
    for source, name, frames in names:
        with Image.open(ASSETS / source) as im:
            rgba = im.convert('RGBA')
        buf = io.BytesIO(); rgba.save(buf, format='DDS')
        target = f'gfx/interface/APDC_pollution/{name}.dds'
        put(ROOT / target, buf.getvalue())
        gfx.append(f'spriteType = {{ name = "GFX_APDC_pollution_{name}" texturefile = "{target}" noOfFrames = {frames} }}')
    gfx.append(STATUS_SPRITE)
    transparent = Image.new('RGBA', (356, 36))
    buf = io.BytesIO(); transparent.save(buf, format='DDS')
    put(ROOT / 'gfx/interface/APDC_pollution/hitbox.dds', buf.getvalue())
    gfx.append('spriteType = { name = "GFX_APDC_pollution_hitbox" texturefile = "gfx/interface/APDC_pollution/hitbox.dds" }')
    # Reuse the vanilla resistance-map button frame from the native 18-frame strip.
    for state in ('selected', 'deselected'):
        archived = ASSETS / f'mapmode_{state}.png'
        if not archived.exists():
            with Image.open(GAME / f'gfx/interface/mapmode/mapmode_buttons_{state}_small.dds') as im:
                w = im.width // 18
                button = im.convert('RGBA').crop((5 * w, 0, 6 * w, im.height))
            png = io.BytesIO(); button.save(png, format='PNG'); put(archived, png.getvalue())
        with Image.open(archived) as im:
            button = im.convert('RGBA')
        buf = io.BytesIO(); button.save(buf, format='DDS')
        target = f'gfx/interface/APDC_pollution/mapmode_{state}.dds'
        put(ROOT / target, buf.getvalue())
        gfx.append(f'spriteType = {{ name = "GFX_mapmode_buttons_{state}_small_APDC_pollution_map_mode" texturefile = "{target}" }}')
    gfx.append('}')
    gfx_text = '\n'.join(gfx) + '\n'
    import pollution_cap
    if pollution_cap.ART.exists():
        pollution_cap.install_texture(put, pollution_cap.ART.read_bytes())
        gfx_text = pollution_cap.extend_gfx(gfx_text)
    put(ROOT / 'interface/APDC_pollution.gfx', gfx_text)
    source_manifest = json.loads((ASSETS / 'manifest.json').read_text('utf-8'))
    source_manifest['vanilla_placeholders'] = {
        'mapmode_selected.png': 'base-game selected-small mapmode strip, resistance frame',
        'mapmode_deselected.png': 'base-game deselected-small mapmode strip, resistance frame'}
    source_manifest['art_sha256'].update({p.name: sha(p.read_bytes()) for p in ASSETS.glob('*.png')})
    put(ASSETS / 'manifest.json', json.dumps(source_manifest, ensure_ascii=False, indent=2) + '\n')
    # Keep the existing state-panel importer as the single owner of its shared background.
    manifest_path = ROOT / 'tools/assets/state_panel/manifest.json'
    manifest = json.loads(manifest_path.read_text('utf-8'))
    entry = next(a for a in manifest['assets'] if a['target'].endswith('/ww_stateview_bg.dds'))
    data = (ASSETS / 'state_background.png').read_bytes()
    with Image.open(io.BytesIO(data)) as background:
        background_size = list(background.size)
    entry.update(size=background_size, png_sha256=sha(data), source_png='pollution/state_background.png')
    manifest['background_size'] = background_size
    put(ROOT / 'tools/assets/state_panel' / entry['archived_png'], data)
    put(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    from state_panel import apply as apply_panel
    apply_panel(backup_path())


def install_history(dist):
    from strategic_regions import load_states
    states, _ = load_states()
    before = json.loads((ROOT / 'tools/map_maintenance/baseline/initial_territories.json').read_text('utf-8'))
    saved = backup_path() / 'before/tools/map_maintenance/baseline/initial_territories.json'
    original = json.loads(saved.read_text('utf-8')) if saved.exists() else before
    geographic = []
    for sid, data in dist.items():
        path = states[int(sid)]['path']; text = path.read_text('utf-8-sig')
        text = re.sub(r'\n\s*# APDC_POLLUTION_BEGIN.*?# APDC_POLLUTION_END\n?', '\n', text, flags=re.S)
        state = parse(text)[0]; history = state.get('history'); edits = []
        assert history
        old = before[sid]
        if data['owner'] == 'ZZZ':
            owner = history.get('owner')
            assert owner
            if owner.value != 'ZZZ':
                edits.append((owner.value_start, owner.value_end, 'ZZZ'))
            controller = history.get('controller')
            if controller and controller.value != 'ZZZ':
                edits.append((controller.value_start, controller.value_end, 'ZZZ'))
            if not any(n.key == 'add_core_of' and n.value == 'ZZZ' for n in history.children):
                edits.append((history.value_end - 1, history.value_end - 1, '\n        add_core_of = ZZZ\n'))
        if data['black']:
            population = state.get('manpower')
            assert population
            if population.value != '0':
                edits.append((population.value_start, population.value_end, '0'))
            for n in state.children:
                if n.key == 'impassable':
                    edits.append((n.start, n.end, ''))
            for n in walk(history.children):
                if n.key in ('set_demilitarized_zone', 'demilitarized'):
                    edits.append((n.start, n.end, ''))
        level = f'{data["level"]:.2f}'
        block = f'\n        # APDC_POLLUTION_BEGIN\n        set_variable = {{ APDC_pollution = {level} }}\n'
        if data['black']:
            block += '        set_state_flag = APDC_pollution_black\n        set_demilitarized_zone = yes\n'
        block += '        # APDC_POLLUTION_END\n'
        # Same insertion offset is combined to avoid overlapping replacements.
        at = history.value_end - 1
        insert = ''.join(v for a, b, v in edits if a == b == at) + block
        edits = [(a, b, v) for a, b, v in edits if not a == b == at] + [(at, at, insert)]
        put(path, patches(text, edits))
        if data['owner'] == 'ZZZ':
            new = dict(old, owner='ZZZ', controller='ZZZ', cores=list(dict.fromkeys(old['cores'] + ['ZZZ'])))
            before[sid] = new
        if original[sid] != before[sid] or data['black']:
            geographic.append({'id': int(sid), 'before': original[sid], 'after': before[sid],
                               'impassable': False if data['black'] else 'unchanged', 'dmz': data['black']})
    put(ROOT / 'tools/map_maintenance/baseline/initial_territories.json',
        json.dumps(before, ensure_ascii=False, indent=2) + '\n')
    index = {str(s): data['path'].name for s, data in sorted(states.items())}
    put(ROOT / 'tools/map_maintenance/baseline/current_state_files.json', json.dumps(index, ensure_ascii=False, indent=2) + '\n')
    # Preserve historical provenance lists; append a current authoritative exception.
    path = ROOT / 'tools/map_maintenance/baseline/impassable_conversion.json'
    imp = json.loads(path.read_text('utf-8'))
    imp['pollution_20261121_override'] = {'black_states_demilitarized_not_impassable':
                                         [int(s) for s, d in dist.items() if d['black']],
                                         'current_demilitarized_states': [int(s) for s,d in dist.items() if d['black']],
                                         'current_impassable_states': sorted(s for s, d in states.items()
                                             if parse(d['path'].read_text('utf-8-sig'))[0].val('impassable') == 'yes')}
    put(path, json.dumps(imp, ensure_ascii=False, indent=2) + '\n')
    write_json(REPORT / 'geographic-changes.json', geographic)


def neighbor_script(dist):
    # Scope-typed neighbour references are installed once per new game/load migration.
    neighbors = ['APDC_pollution_install_neighbors = {']
    for sid, data in dist.items():
        neighbors += [f'{sid} = {{ clear_array = APDC_pollution_neighbors clear_array = APDC_pollution_return_neighbors']
        neighbors += [f'{n} = {{ add_to_array = {{ array = PREV.APDC_pollution_neighbors value = THIS }} }}'
                      for n in data['neighbors']]
        neighbors += [f'{n} = {{ add_to_array = {{ array = PREV.APDC_pollution_return_neighbors value = THIS }} }}'
                      for n in data.get('return_neighbors', data['neighbors'])]
        neighbors.append('}')
    neighbors.append('}')
    return '\n'.join(neighbors) + '\n'


def backend(dist):
    import sea_diffusion
    sea_enabled = sea_diffusion.enabled()
    put(ROOT / 'common/scripted_effects/APDC_pollution_neighbors.txt', neighbor_script(dist))
    legacy_ids = ASSETS / 'legacy_modifier_ids.json'
    if not legacy_ids.exists():
        legacy_path = backup_path() / 'before/common/dynamic_modifiers/GFCC_area_dynamic_modifiers.txt'
        put(legacy_ids, json.dumps([n.key for n in parse(legacy_path.read_text('utf-8-sig'))], indent=2) + '\n')
    legacy = json.loads(legacy_ids.read_text('utf-8'))
    # Disabled zero-effect tombstones let old saves drop their former modifiers cleanly.
    tombstones = '\n'.join(f'{key} = {{ enable = {{ always = no }} remove_trigger = {{ always = yes }} }}' for key in legacy)
    put(ROOT / 'common/dynamic_modifiers/APDC_pollution_legacy.txt',
        '# Compatibility identifiers only. No modifiers, icons or active legacy systems.\n' + tombstones + '\n')
    cleanup = '\n'.join(f'if = {{ limit = {{ has_dynamic_modifier = {{ modifier = {key} }} }} remove_dynamic_modifier = {{ modifier = {key} }} }}' for key in legacy)
    body = r'''
# State variables use percentage points, 0..100. Black is a separate script-only flag.
# All state loops intentionally include ZZZ. National isolation is a separate system.
APDC_pollution_preview = {
    set_variable = { APDC_pollution_diffusion = 0 }
    set_variable = { APDC_pollution_ceiling = APDC_pollution }
    clear_array = APDC_pollution_sources
    clear_array = APDC_pollution_amounts
    if = { limit = { NOT = { has_state_flag = APDC_pollution_black } }
        for_each_scope_loop = { array = APDC_pollution_neighbors
            if = { limit = { check_variable = { APDC_pollution > PREV.APDC_pollution } }
                set_variable = { global.APDC_pollution_contribution = APDC_pollution }
                subtract_from_variable = { global.APDC_pollution_contribution = PREV.APDC_pollution }
                multiply_variable = { global.APDC_pollution_contribution = __DIFFUSION_FRACTION__ }
                # Discard each source below 0.01 percentage points; never round it up.
                if = { limit = { NOT = { check_variable = { global.APDC_pollution_contribution < 0.01 } } }
                    PREV = {
                        add_to_array = { array = APDC_pollution_sources value = PREV }
                        add_to_array = { array = APDC_pollution_amounts value = global.APDC_pollution_contribution }
                        add_to_variable = { APDC_pollution_diffusion = global.APDC_pollution_contribution }
                        if = { limit = { check_variable = { APDC_pollution_ceiling < PREV.APDC_pollution } }
                            set_variable = { APDC_pollution_ceiling = PREV.APDC_pollution }
                        }
                    }
                }
            }
        }
    }
    set_temp_variable = { APDC_pollution_headroom = APDC_pollution_ceiling }
    subtract_from_temp_variable = { APDC_pollution_headroom = APDC_pollution }
    clamp_variable = { var = APDC_pollution_diffusion min = 0 max = APDC_pollution_headroom }
    set_variable = { APDC_pollution_weekly = APDC_pollution_diffusion }
    APDC_pollution_add_weekly_sources = yes
    if = { limit = { has_state_flag = APDC_pollution_black }
        set_variable = { APDC_pollution_weekly = 0 }
    }
}

# Gather cores from every_possible_country, so dormant registered countries can return.
APDC_pollution_return_state = {
    clear_array = APDC_pollution_live_cores
    clear_array = APDC_pollution_dormant_cores
    every_possible_country = {
        limit = { APDC_country_is_active = yes PREV = { is_core_of = PREV } }
        if = { limit = { check_variable = { num_owned_states > 0 } }
            add_to_array = { array = PREV.APDC_pollution_live_cores value = THIS }
        }
        else = { add_to_array = { array = PREV.APDC_pollution_dormant_cores value = THIS } }
    }
    if = { limit = { check_variable = { APDC_pollution_live_cores^num > 0 } }
        random_scope_in_array = { array = APDC_pollution_live_cores
            transfer_state = PREV
        }
    }
    else_if = { limit = { check_variable = { APDC_pollution_dormant_cores^num > 0 } }
        random_scope_in_array = { array = APDC_pollution_dormant_cores
            transfer_state = PREV
        }
    }
    else = { APDC_pollution_find_nearby_country = yes }
    if = { limit = { NOT = { is_owned_by = ZZZ } }
        remove_core_of = ZZZ
        clr_state_flag = APDC_pollution_no_receiver
    }
}

# Breadth-first search only when a coreless state is decontaminated. Countries
# at the nearest populated frontier are deduplicated, then chosen uniformly.
APDC_pollution_find_nearby_country = {
    add_to_variable = { global.APDC_pollution_search_serial = 1 }
    clear_array = global.APDC_pollution_frontier
    clear_array = global.APDC_pollution_candidates
    add_to_array = { array = global.APDC_pollution_frontier value = THIS }
    while_loop_effect = {
        limit = {
            check_variable = { global.APDC_pollution_frontier^num > 0 }
            check_variable = { global.APDC_pollution_candidates^num = 0 }
        }
        clear_array = global.APDC_pollution_next_frontier
        for_each_scope_loop = { array = global.APDC_pollution_frontier
            if = { limit = { NOT = { check_variable = { APDC_pollution_visited = global.APDC_pollution_search_serial } } }
                set_variable = { APDC_pollution_visited = global.APDC_pollution_search_serial }
                if = { limit = { NOT = { is_owned_by = ZZZ } }
                    owner = {
                        if = { limit = { NOT = { is_in_array = { array = global.APDC_pollution_candidates value = THIS } } }
                            add_to_array = { array = global.APDC_pollution_candidates value = THIS }
                        }
                    }
                }
                else = {
                    for_each_scope_loop = { array = APDC_pollution_return_neighbors
                        if = { limit = { NOT = { check_variable = { APDC_pollution_visited = global.APDC_pollution_search_serial } } }
                            add_to_array = { array = global.APDC_pollution_next_frontier value = THIS }
                        }
                    }
                }
            }
        }
        clear_array = global.APDC_pollution_frontier
        for_each_scope_loop = { array = global.APDC_pollution_next_frontier
            add_to_array = { array = global.APDC_pollution_frontier value = THIS }
        }
    }
    if = { limit = { check_variable = { global.APDC_pollution_candidates^num > 0 } }
        random_scope_in_array = { array = global.APDC_pollution_candidates
            PREV = { add_core_of = PREV }
            transfer_state = PREV
        }
    }
    else = { set_state_flag = APDC_pollution_no_receiver }
}

APDC_pollution_refresh_status = {
    clamp_variable = { var = APDC_pollution min = 0 max = 100 }
    if = { limit = { has_state_flag = APDC_pollution_black }
        set_variable = { APDC_pollution = 100 }
        set_variable = { APDC_pollution_status = 5 }
    }
    else_if = { limit = { check_variable = { APDC_pollution > 40 } }
        set_variable = { APDC_pollution_status = 4 }
    }
    else_if = { limit = { check_variable = { APDC_pollution > 10 } }
        set_variable = { APDC_pollution_status = 3 }
    }
    else_if = { limit = { check_variable = { APDC_pollution > 0 } }
        set_variable = { APDC_pollution_status = 2 }
    }
    else = { set_variable = { APDC_pollution_status = 1 } }
    if = { limit = { check_variable = { APDC_pollution_status = 2 } }
        if = { limit = { NOT = { has_dynamic_modifier = { modifier = APDC_pollution_green } } }
            add_dynamic_modifier = { modifier = APDC_pollution_green }
        }
    }
    else = { if = { limit = { has_dynamic_modifier = { modifier = APDC_pollution_green } }
        remove_dynamic_modifier = { modifier = APDC_pollution_green }
    } }
    if = { limit = { check_variable = { APDC_pollution_status = 3 } }
        if = { limit = { NOT = { has_dynamic_modifier = { modifier = APDC_pollution_yellow } } }
            add_dynamic_modifier = { modifier = APDC_pollution_yellow }
        }
    }
    else = { if = { limit = { has_dynamic_modifier = { modifier = APDC_pollution_yellow } }
        remove_dynamic_modifier = { modifier = APDC_pollution_yellow }
    } }
    if = { limit = { check_variable = { APDC_pollution_status > 3 } }
        add_core_of = ZZZ
        if = { limit = { NOT = { is_owned_by = ZZZ } } transfer_state_to = ZZZ }
    }
    else = {
        if = { limit = { is_owned_by = ZZZ } APDC_pollution_return_state = yes }
        else = { remove_core_of = ZZZ }
    }
    APDC_population_update_zone = yes
    set_variable = { APDC_pollution_marker_frame = APDC_pollution_status }
    clamp_variable = { var = APDC_pollution_marker_frame min = 1 max = 4 }
    set_variable = { APDC_pollution_marker_x = APDC_pollution }
    multiply_variable = { APDC_pollution_marker_x = 3.49 }
    add_to_variable = { APDC_pollution_marker_x = 82 }
    round_variable = APDC_pollution_marker_x
    set_variable = { APDC_pollution_left_x = APDC_pollution_marker_x }
    add_to_variable = { APDC_pollution_left_x = -9 }
    set_variable = { APDC_pollution_right_x = APDC_pollution_marker_x }
    add_to_variable = { APDC_pollution_right_x = 11 }
    APDC_pollution_update_color = yes
}

# Change levels through this state-scoped API, then refresh all affected previews.
APDC_pollution_set_level = {
    set_variable = { APDC_pollution = APDC_pollution_requested_level }
    APDC_pollution_refresh_status = yes
    APDC_pollution_preview = yes
    for_each_scope_loop = { array = APDC_pollution_neighbors APDC_pollution_preview = yes }
    add_to_variable = { global.APDC_pollution_revision = 1 }
    force_update_map_mode = { mapmode = APDC_pollution_map_mode }
}
APDC_pollution_make_black = {
    set_state_flag = APDC_pollution_black
    set_variable = { APDC_pollution_requested_level = 100 }
    APDC_pollution_set_level = yes
}
APDC_pollution_clear_black = {
    clr_state_flag = APDC_pollution_black
    APDC_pollution_set_level = yes
}

APDC_pollution_weekly_tick = {
    # Pass 1 observes a common pre-tick snapshot. Do not combine these passes.
    every_state = { APDC_pollution_preview = yes }
    every_state = {
        add_to_variable = { APDC_pollution = APDC_pollution_weekly }
        APDC_pollution_refresh_status = yes
    }
    every_state = { APDC_population_weekly_state = yes }
    set_global_flag = APDC_population_ready_v1
    # Show the next week's sources, not stale contributions from the previous week.
    every_state = { APDC_pollution_preview = yes }
    add_to_variable = { global.APDC_pollution_revision = 1 }
    force_update_map_mode = { mapmode = APDC_pollution_map_mode }
}

APDC_pollution_initialize = {
    if = { limit = { NOT = { has_global_flag = APDC_pollution_ready_v1 } 64 = { has_variable = APDC_pollution } }
        APDC_pollution_install_neighbors = yes
        every_state = {
            __CLEANUP__
            clear_variable = GFCC_area_Pollution_var
            clear_variable = GFCC_area_security_var
            clear_variable = GFCC_area_reconstruction_var
            clr_state_flag = GFCC_area_Pollution_flag
            clr_state_flag = GFCC_area_security_flag
            clr_state_flag = GFCC_area_reconstruction_flag
            APDC_pollution_refresh_status = yes
        }
        every_state = { APDC_pollution_preview = yes }
        set_global_flag = APDC_pollution_ready_v1
        set_global_flag = APDC_population_ready_v1
        add_to_variable = { global.APDC_pollution_revision = 1 }
    }
}
'''.replace('__CLEANUP__', cleanup).replace('__DIFFUSION_FRACTION__', str(DIFFUSION_FRACTION))
    if sea_enabled:
        sea_diffusion.install_backend(dist, put)
        body = sea_diffusion.extend_land_backend(body)
    import reconstruction
    if reconstruction.enabled():
        body = reconstruction.extend_backend(body)
    import pollution_clouds
    if pollution_clouds.enabled():
        body = pollution_clouds.extend_backend(body)
    import isolation_wall
    if isolation_wall.enabled():
        body = isolation_wall.extend_land_backend(body)
    import pollution_cap
    if sea_enabled:
        pollution_cap.install_defaults(dist, put)
        body = pollution_cap.extend_land_backend(body)
    put(ROOT / 'common/scripted_effects/APDC_pollution.txt', body.lstrip())
    hook = ROOT / 'common/scripted_effects/APDC_pollution_sources.txt'
    if not hook.exists():
        put(hook, '# State scope. Add future weekly sources to APDC_pollution_weekly here.\nAPDC_pollution_add_weekly_sources = { }\n')
    actions = '''on_actions = {
    on_startup = { effect = { GER = { APDC_pollution_initialize = yes APDC_population_initialize = yes } } }
    on_daily = { effect = {
        if = { limit = { has_global_flag = APDC_pollution_ready_v1 NOT = { has_global_flag = APDC_population_ready_v1 } }
            APDC_population_initialize = yes
        }
    } }
    on_weekly = { effect = {
        if = { limit = { has_global_flag = APDC_pollution_ready_v1 NOT = { has_global_flag = APDC_pollution_weekly_lock } }
            set_global_flag = { flag = APDC_pollution_weekly_lock value = 1 days = 6 }
            APDC_pollution_weekly_tick = yes
        }
    } }
}
'''
    if sea_enabled:
        actions = sea_diffusion.extend_on_actions(actions)
        actions = pollution_cap.extend_actions(actions)
    if reconstruction.enabled():
        actions = reconstruction.extend_actions(actions)
    put(ROOT / 'common/on_actions/APDC_pollution.txt', actions)
    modifiers = '''APDC_pollution_green = {
    enable = { always = yes }
    # No icon: hide the native state-modifier entry; effects still apply.
    local_manpower = -0.10
    local_supplies = -0.10
    state_production_speed_buildings_factor = -0.25
    APDC_local_population_cap_factor = -0.05
}
APDC_pollution_yellow = {
    enable = { always = yes }
    # No icon: hide the native state-modifier entry; effects still apply.
    local_manpower = -0.50
    local_supplies = -0.60
    supply_factor = -0.20
    army_speed_factor_for_controller = -0.20
    attrition = 0.10
    local_org_regain = -0.20
    dig_in_speed_factor = -0.20
    state_production_speed_buildings_factor = -0.50
    APDC_local_population_cap_factor = -0.25
}
APDC_pollution_red = {
    enable = { always = yes }
    # No icon: keep the native state-modifier entry hidden.
    APDC_weekly_population_change = -0.10
}
'''
    if reconstruction.enabled():
        modifiers = reconstruction.extend_modifiers(modifiers)
    put(ROOT / 'common/dynamic_modifiers/APDC_pollution.txt', modifiers)


def colors():
    # Pure color anchors in the supplied 350-pixel interior; ignore separator pixels.
    anchors = [(0.0, (255, 255, 255)), (17 / 349 * 100, (0, 255, 0)),
               (53 / 349 * 100, (255, 255, 0)), (227 / 349 * 100, (255, 0, 0)),
               (100.0, (52, 0, 0))]
    body = ['APDC_pollution_update_color = {']
    for i, ((lo, a), (hi, b)) in enumerate(zip(anchors, anchors[1:])):
        # Match the engine's five fractional digits; longer script literals
        # silently yielded incorrect thresholds/divisors in the native probe.
        body.append(('if' if i == 0 else 'else_if') + f' = {{ limit = {{ NOT = {{ check_variable = {{ APDC_pollution > {hi:.5f} }} }} }}')
        for ch, x, y in zip(('r', 'g', 'b'), a, b):
            body += [f'set_variable = {{ APDC_pollution_{ch} = APDC_pollution }}',
                     f'subtract_from_variable = {{ APDC_pollution_{ch} = {lo:.5f} }}',
                     f'divide_variable = {{ APDC_pollution_{ch} = {hi - lo:.5f} }}',
                     f'multiply_variable = {{ APDC_pollution_{ch} = {y - x} }}',
                     f'add_to_variable = {{ APDC_pollution_{ch} = {x} }}',
                     f'divide_variable = {{ APDC_pollution_{ch} = 255 }}']
        body.append('}')
    body += ['if = { limit = { has_state_flag = APDC_pollution_black }',
             'set_variable = { APDC_pollution_r = 0 } set_variable = { APDC_pollution_g = 0 } set_variable = { APDC_pollution_b = 0 }', '}', '}']
    put(ROOT / 'common/scripted_effects/APDC_pollution_colors.txt', '\n'.join(body) + '\n')
    put(ROOT / 'common/map_modes/APDC_pollution.txt', '''scripted_map_modes = {
    APDC_pollution_map_mode = {
        top = { type = none }
        bottom = { type = state color = {
            set_temp_variable = { red = 1 }
            set_temp_variable = { green = 1 }
            set_temp_variable = { blue = 1 }
            if = { limit = { FROM = { has_variable = APDC_pollution } }
                set_temp_variable = { red = FROM.APDC_pollution_r }
                set_temp_variable = { green = FROM.APDC_pollution_g }
                set_temp_variable = { blue = FROM.APDC_pollution_b }
            }
            set_temp_variable = { alpha = 1 }
        } }
        far_text = state
        near_text = state
        update_daily = yes
    }
}
''')


def ui():
    gui = '''guiTypes = {
containerWindowType = {
    name = "APDC_pollution_window"
    position = { x = 5 y = 5 }
    size = { width = 524 height = 86 }
    clipping = no
    instantTextboxType = { name = "pollution_title" position = { x = 84 y = 7 } font = "hoi_20mbs" text = "APDC_POLLUTION_TITLE" maxWidth = 356 maxHeight = 25 format = center }
    iconType = { name = "pollution_status" position = { x = 12 y = 24 } spriteType = "GFX_APDC_pollution_status" pdx_tooltip = "APDC_POLLUTION_STATUS_TOOLTIP" }
    iconType = { name = "pollution_bar" position = { x = 84 y = 38 } spriteType = "GFX_APDC_pollution_bar" pdx_tooltip = "APDC_POLLUTION_LEVEL_TOOLTIP" }
    instantTextboxType = { name = "pollution_weekly_title" position = { x = 449 y = 34 } font = "hoi_14mbs" text = "APDC_POLLUTION_WEEKLY_LABEL" maxWidth = 69 maxHeight = 20 format = center }
    instantTextboxType = { name = "pollution_weekly_value" position = { x = 449 y = 54 } font = "hoi_14mbs" text = "APDC_POLLUTION_WEEKLY_VALUE" maxWidth = 69 maxHeight = 20 format = center pdx_tooltip = "APDC_POLLUTION_WEEKLY_TOOLTIP" }
    iconType = { name = "pollution_marker" position = { x = 82 y = 30 } spriteType = "GFX_APDC_pollution_marker" frame = 1 alwaystransparent = yes }
    iconType = { name = "pollution_left" position = { x = 73 y = 51 } spriteType = "GFX_APDC_pollution_left" alwaystransparent = yes }
    iconType = { name = "pollution_right" position = { x = 93 y = 51 } spriteType = "GFX_APDC_pollution_right" alwaystransparent = yes }
    # The black artwork covers the normal bar and labels.
    iconType = { name = "pollution_black_art" position = { x = -19 y = -57 } spriteType = "GFX_APDC_pollution_black" alwaystransparent = yes }
    # The artwork's full 561x212 alpha silhouette is NOT its mouse recognition region.
    iconType = { name = "pollution_black_hitbox" position = { x = 84 y = 38 } spriteType = "GFX_APDC_pollution_hitbox" pdx_tooltip = "APDC_POLLUTION_BLACK_TOOLTIP" }
}
}
'''
    gui = gui.replace('hoi_20mbs', 'hoi_20bs').replace('hoi_14mbs', 'hoi_16mbs')
    gui = show_status_above_black_art(gui)
    import pollution_cap
    has_cap_art = pollution_cap.ART.exists()
    if has_cap_art:
        gui = pollution_cap.extend_gui(gui)
    put(ROOT / 'interface/APDC_pollution.gui', gui)
    scripted_gui = '''scripted_gui = {
APDC_pollution_window = {
    context_type = selected_state_context
    window_name = "APDC_pollution_window"
    parent_window_token = selected_state_view
    dirty = global.APDC_pollution_revision
    visible = { has_variable = APDC_pollution }
    properties = {
        pollution_marker = { x = APDC_pollution_marker_x frame = APDC_pollution_marker_frame }
        pollution_left = { x = APDC_pollution_left_x }
        pollution_right = { x = APDC_pollution_right_x }
    }
    triggers = {
        pollution_bar_visible = { NOT = { has_state_flag = APDC_pollution_black } }
        pollution_marker_visible = { NOT = { has_state_flag = APDC_pollution_black } }
        pollution_left_visible = { NOT = { has_state_flag = APDC_pollution_black } check_variable = { APDC_pollution_weekly < 0 } }
        pollution_right_visible = { NOT = { has_state_flag = APDC_pollution_black } check_variable = { APDC_pollution_weekly > 0 } }
        pollution_black_art_visible = { has_state_flag = APDC_pollution_black }
        pollution_black_hitbox_visible = { has_state_flag = APDC_pollution_black }
    }
}
}
'''
    if has_cap_art:
        scripted_gui = pollution_cap.extend_scripted_gui(scripted_gui)
    scripted_gui = scripted_gui.replace('    properties = {\n', f'    properties = {{\n{STATUS_FRAME}\n', 1)
    put(ROOT / 'common/scripted_guis/APDC_pollution.txt', scripted_gui)
    max_neighbors = json.loads((ASSETS / 'manifest.json').read_text('utf-8'))['max_neighbors']
    locdefs = []
    def defined(name, choices):
        parts = [f'defined_text = {{ name = {name}']
        for trigger, key in choices:
            parts.append('text = { ' + (f'trigger = {{ {trigger} }} ' if trigger else '') + f'localization_key = {key} }}')
        parts.append('}')
        locdefs.append('\n'.join(parts))
    defined('APDC_pollution_status_tooltip', [(f'check_variable = {{ APDC_pollution_status = {i} }}', f'APDC_POLLUTION_STATUS_{i}') for i in range(1, 6)])
    defined('APDC_pollution_weekly_value', [('check_variable = { APDC_pollution_weekly > 0 }', 'APDC_POLLUTION_WEEKLY_POSITIVE'),
                                           ('check_variable = { APDC_pollution_weekly < 0 }', 'APDC_POLLUTION_WEEKLY_NEGATIVE'),
                                           (None, 'APDC_POLLUTION_WEEKLY_ZERO')])
    for i in range(max_neighbors):
        defined(f'APDC_pollution_source_{i}', [(f'check_variable = {{ APDC_pollution_sources^num > {i} }}', f'APDC_POLLUTION_SOURCE_{i}'), (None, 'APDC_POLLUTION_EMPTY')])
    import sea_diffusion
    sea_zh, sea_en, sea_suffix = {}, {}, ''
    if sea_diffusion.enabled():
        sea_defs, sea_zh, sea_en, sea_suffix = sea_diffusion.localisation()
        locdefs.extend(sea_defs)
    put(ROOT / 'common/scripted_localisation/APDC_pollution.txt', '\n\n'.join(locdefs) + '\n')
    zh = {
        'APDC_POLLUTION_TITLE': '污染度', 'APDC_POLLUTION_WEEKLY_LABEL': '每周变化',
        'APDC_POLLUTION_WEEKLY_VALUE': '[APDC_pollution_weekly_value]',
        'APDC_POLLUTION_STATUS_TOOLTIP': '[APDC_pollution_status_tooltip]',
        'APDC_POLLUTION_LEVEL_TOOLTIP': '§Y污染度水平§!\\n[?APDC_pollution|2]%',
        'APDC_POLLUTION_BLACK_TOOLTIP': '§Y污染度水平§!\\n§R100.00%§!',
        'APDC_POLLUTION_WEEKLY_POSITIVE': '§R+[?APDC_pollution_weekly|2]%§!',
        'APDC_POLLUTION_WEEKLY_NEGATIVE': '§G[?APDC_pollution_weekly|2]%§!',
        'APDC_POLLUTION_WEEKLY_ZERO': '§Y0.00%§!', 'APDC_POLLUTION_EMPTY': '',
        'APDC_POLLUTION_WEEKLY_TOOLTIP': '§Y每周污染度变化§!' + ''.join(f'[APDC_pollution_source_{i}]' for i in range(max_neighbors)),
        'APDC_POLLUTION_STATUS_1': '§Y白区§!',
        'APDC_POLLUTION_STATUS_2': '§Y绿区§!\\n\\n当地人力：§R-10%§!\\n当地补给能力：§R-10%§!\\n当地建设速度：§R-25%§!\\n当地人口上限：§R-5%§!',
        'APDC_POLLUTION_STATUS_3': '§Y黄区§!\\n\\n当地人力：§R-50%§!\\n当地补给能力：§R-60%§!\\n补给效率：§R-20%§!\\n部队速度：§R-20%§!\\n陆军师损耗：§R+10%§!\\n组织度恢复：§R-20%§!\\n堑壕速度：§R-20%§!\\n当地建设速度：§R-50%§!\\n当地人口上限：§R-25%§!',
        'APDC_POLLUTION_STATUS_4': '§Y红区§!\\n\\n每周人口变化：§R-10%§!', 'APDC_POLLUTION_STATUS_5': '§Y黑区§!',
        'APDC_weekly_population_change': '每周人口变化',
        'APDC_pollution_red': '红区',
        'APDC_pollution_green': '绿区', 'APDC_pollution_yellow': '黄区',
        'APDC_pollution_map_mode': '污染度', 'APDC_pollution_map_mode_name': '污染度',
        'APDC_pollution_map_mode_tooltip': '[FROM.APDCMapPollutionTooltip]',
        'APDC_pollution_map_mode_tooltip_delayed': '',
        'MAPMODE_APDC_POLLUTION_MAP_MODE': '§Y污染度§!',
        'MAPMODE_APDC_POLLUTION_MAP_MODE_NAME': '污染度',
        'MAPMODE_APDC_POLLUTION_MAP_MODE_DESCRIPTION': '显示各地区的污染度水平。',
    }
    for i in range(max_neighbors):
        zh[f'APDC_POLLUTION_SOURCE_{i}'] = f'\\n§Y[?APDC_pollution_sources^{i}.GetName]§!扩散：§R+[?APDC_pollution_amounts^{i}|2]%§!'
    # Values resolve directly: no nested dollar substitution, duplicate parent keys,
    # text mangling, or token enum persistence.
    en = dict(zh)
    en.update(APDC_POLLUTION_TITLE='Pollution', APDC_POLLUTION_WEEKLY_LABEL='Weekly change',
              APDC_POLLUTION_LEVEL_TOOLTIP='§YPollution level§!\\n[?APDC_pollution|2]%',
              APDC_POLLUTION_BLACK_TOOLTIP='§YPollution level§!\\n§R100.00%§!',
              APDC_POLLUTION_WEEKLY_TOOLTIP='§YWeekly pollution change§!' + ''.join(f'[APDC_pollution_source_{i}]' for i in range(max_neighbors)),
              APDC_pollution_green='Green zone', APDC_pollution_yellow='Yellow zone',
              APDC_pollution_map_mode='Pollution', APDC_pollution_map_mode_name='Pollution',
              APDC_pollution_map_mode_tooltip='[FROM.APDCMapPollutionTooltip]')
    en['APDC_POLLUTION_STATUS_1'] = '§YWhite zone§!'
    en['APDC_POLLUTION_STATUS_2'] = '§YGreen zone§!\\n\\nLocal manpower: §R-10%§!\\nLocal supplies: §R-10%§!\\nLocal construction speed: §R-25%§!\\nLocal population cap: §R-5%§!'
    en['APDC_POLLUTION_STATUS_3'] = '§YYellow zone§!\\n\\nLocal manpower: §R-50%§!\\nLocal supplies: §R-60%§!\\nSupply efficiency: §R-20%§!\\nArmy speed: §R-20%§!\\nArmy attrition: §R+10%§!\\nOrganization regain: §R-20%§!\\nEntrenchment speed: §R-20%§!\\nLocal construction speed: §R-50%§!\\nLocal population cap: §R-25%§!'
    en['APDC_POLLUTION_STATUS_4'] = '§YRed zone§!\\n\\nWeekly population change: §R-10%§!'; en['APDC_POLLUTION_STATUS_5'] = '§YBlack zone§!'
    en['APDC_weekly_population_change'] = 'Weekly population change'; en['APDC_pollution_red'] = 'Red zone'
    en.update(MAPMODE_APDC_POLLUTION_MAP_MODE='§YPollution§!', MAPMODE_APDC_POLLUTION_MAP_MODE_NAME='Pollution',
              MAPMODE_APDC_POLLUTION_MAP_MODE_DESCRIPTION='Show pollution levels in each state.',
              APDC_pollution_map_mode_tooltip_delayed='')
    for i in range(max_neighbors):
        en[f'APDC_POLLUTION_SOURCE_{i}'] = f'\\n§Y[?APDC_pollution_sources^{i}.GetName]§! diffusion: §R+[?APDC_pollution_amounts^{i}|2]%§!'
    zh.update(sea_zh); en.update(sea_en)
    zh['APDC_POLLUTION_WEEKLY_TOOLTIP'] += sea_suffix
    en['APDC_POLLUTION_WEEKLY_TOOLTIP'] += sea_suffix
    import reconstruction
    if reconstruction.enabled():
        reconstruction.extend_pollution_text(zh, en)
    for language in ('simp_chinese', 'english', 'french', 'german', 'spanish', 'braz_por', 'polish', 'russian', 'japanese', 'korean'):
        strings = zh if language == 'simp_chinese' else en
        text = f'l_{language}:\n' + ''.join(f' {k}:0 "{v}"\n' for k, v in strings.items())
        if has_cap_art:
            text += pollution_cap.tooltip_line(language)
        put(ROOT / f'localisation/{language}/APDC_pollution_l_{language}.yml', b'\xef\xbb\xbf' + text.encode('utf-8'))
    import isolation_wall
    if isolation_wall.enabled():
        isolation_wall.tooltip_wrappers(put)


def retire_legacy():
    retired = [
        'common/on_actions/GFCC_area_se_up.txt',
        'common/scripted_effects/GFCC_area_se.txt',
        'common/dynamic_modifiers/GFCC_area_dynamic_modifiers.txt',
        'common/scripted_guis/00_GFCC_area_gui.txt',
        'common/scripted_localisation/GFCC_area_text.txt',
        'common/map_modes/GFCC_map_modes.txt',
        'common/decisions/GFCC_area.txt', 'common/decisions/categories/GFCC_area.txt',
        'interface/GFCC_area_gui.gui', 'interface/GFCC_area_gui.gfx',
        # User retired the old tower on 2026-11-23; the replacement is separate.
        'common/buildings/GFCC_area_buildings.txt', 'common/technologies/GFCC_tech.txt',
        'gfx/entities/GFCC_area_building.gfx', 'gfx/entities/GFCC_area_building.asset',
    ]
    for rel in retired:
        p = ROOT / rel
        if p.exists():
            # Also support retiring a legacy file restored by a later source update.
            saved = backup_path() / 'before' / rel
            if not saved.exists():
                saved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, saved)
            p.unlink()
    write_json(REPORT / 'retired-runtime-files.json', retired)


def apply():
    dist = json.loads((ASSETS / 'initial_states.json').read_text('utf-8'))
    manifest = json.loads((ASSETS / 'manifest.json').read_text('utf-8'))
    for name, digest in manifest['inputs'].items():
        assert sha((ROOT / name).read_bytes()) == digest, ('Topology changed', name)
    install_art()
    install_history(dist)
    import reconstruction
    if reconstruction.enabled():
        reconstruction.population_history(write=put)
    backend(dist)
    colors()
    ui()
    retire_legacy()
    write_json(REPORT / 'backup.json', {'path': str(backup_path())})
    print('Pollution system installed.')


def check():
    from PIL import Image
    from strategic_regions import load_states
    from state_panel import check as check_panel
    import reconstruction
    dist = json.loads((ASSETS / 'initial_states.json').read_text('utf-8'))
    manifest = json.loads((ASSETS / 'manifest.json').read_text('utf-8'))
    for rel, digest in manifest['inputs'].items():
        assert sha((ROOT / rel).read_bytes()) == digest, rel
    states, _ = load_states()
    assert {int(s) for s in dist} == set(states)
    from opening_population import allocate
    population, _ = allocate({sid: item['pids'] for sid, item in states.items()}, dist)
    import isolation_wall
    has_walls = isolation_wall.enabled()
    opening_walls = (
        json.loads((isolation_wall.ASSETS / 'topology.json').read_text('utf-8'))['opening_states']
        if has_walls else {}
    )
    def signature(node, sid):
        data = dist[str(sid)]
        if node.key == 'APDC_isolation_wall' and str(sid) in opening_walls:
            assert node.value == str(opening_walls[str(sid)])
            return None  # Separately approved opening wall, added after the pollution backup.
        if node.key == 'set_variable' and node.get('APDC_pollution'):
            assert len(node.children) == 1
            return None
        if node.key == 'set_state_flag' and node.value == 'APDC_pollution_black':
            return None
        if data['owner'] == 'ZZZ' and node.key == 'add_core_of' and node.value == 'ZZZ':
            return None
        if data['black'] and node.key in ('impassable', 'set_demilitarized_zone', 'demilitarized'):
            return None
        children = [v for child in node.children
                    if (node.key, child.key) != ('state', 'manpower')
                    and (v := signature(child, sid)) is not None]
        return node.key, node.value, node.op, children
    backup = Path(json.loads((REPORT / 'backup.json').read_text('utf-8'))['path'])
    compared_histories = 0
    for sid, item in states.items():
        data = dist[str(sid)]; text = item['path'].read_text('utf-8-sig'); state = parse(text)[0]
        assert int(state.val('manpower')) == population[sid]['opening'], ('Opening population', sid)
        history = state.get('history')
        level_nodes = [n for n in history.children if n.key == 'set_variable' and n.get('APDC_pollution')]
        assert len(level_nodes) == 1
        assert float(level_nodes[0].val('APDC_pollution')) == data['level']
        assert history.val('owner') == data['owner']
        if data['owner'] == 'ZZZ':
            assert any(n.key == 'add_core_of' and n.value == 'ZZZ' for n in history.children)
        if data['black']:
            assert state.val('manpower') == '0'
            assert state.val('impassable') != 'yes'
            assert history.val('set_demilitarized_zone') == 'yes'
        original = backup / 'before' / item['path'].relative_to(ROOT)
        if original.exists():
            assert signature(parse(original.read_text('utf-8-sig'))[0], sid) == signature(state, sid), ('Unrequested state change', sid)
            compared_histories += 1
        for n in data['neighbors']:
            assert sid in dist[str(n)]['neighbors'], ('Asymmetric physical adjacency', sid, n)
    for source, target in [('污染条.png', 'bar'), ('污染条卡扣.png', 'marker'), ('黑区污染条.png', 'black'),
                           ('向左移动.png', 'left'), ('向右移动.png', 'right')]:
        with Image.open(ASSETS / source) as a, Image.open(ROOT / f'gfx/interface/APDC_pollution/{target}.dds') as b:
            assert a.convert('RGBA').tobytes() == b.convert('RGBA').tobytes()
    with Image.open(ROOT / STATUS_TEXTURE) as im:
        assert im.size == (64 * len(STATUS), 64)
    actual = check_panel()
    assert actual['background_size'] == ([616, 889] if reconstruction.enabled() else [524, 889]) and actual['shared_slot_cap'] == 48
    mods = parse((ROOT / 'common/dynamic_modifiers/APDC_pollution.txt').read_text())
    runtime = parse((ROOT / 'common/scripted_effects/APDC_pollution.txt').read_text('utf-8'))
    diffusion = [n.val('global.APDC_pollution_contribution') for n in walk(runtime)
                 if n.key == 'multiply_variable' and n.get('global.APDC_pollution_contribution')]
    expected_diffusion = [str(DIFFUSION_FRACTION)]
    if has_walls:
        expected_diffusion.append('PREV.APDC_wall_pass_factor')
    assert diffusion == expected_diffusion, diffusion
    for data in dist.values():
        if data['marked_as'] is None:
            assert data['level'] == GREEN_RINGS.get(data['gradient']['yellow_distance'], 0.0)
        elif data['marked_as'] == 'D11':
            assert YELLOW_ENDPOINTS[1] <= data['level'] <= YELLOW_ENDPOINTS[0]
    assert len(mods) == 3
    assert all(n.get('icon') is None for n in mods), 'Pollution modifiers must be hidden in the native state list'
    assert all('local_factories' not in n.key for n in walk(mods))
    red = next(n for n in mods if n.key == 'APDC_pollution_red')
    assert float(red.val('APDC_weekly_population_change')) == -0.10
    definition = parse((ROOT / 'common/modifier_definitions/APDC_population.txt').read_text('utf-8'))[0]
    assert definition.key == 'APDC_weekly_population_change'
    assert definition.val('category') == 'state' and definition.val('value_type') == 'percentage'
    assert definition.val('color_type') == 'good'
    tokens = (ROOT / 'common/synchronized_dynamic_tokens/APDC_population.txt').read_text('utf-8').split()
    assert tokens.count('APDC_weekly_population_change') == 1
    population = ROOT / 'common/scripted_effects/APDC_population.txt'
    parse(population.read_text('utf-8'))
    assert not population.read_bytes().startswith(b'\xef\xbb\xbf')
    for language in ('simp_chinese', 'english', 'french', 'german', 'spanish', 'braz_por', 'polish', 'russian', 'japanese', 'korean'):
        p = ROOT / f'localisation/{language}/APDC_pollution_l_{language}.yml'
        assert p.read_bytes().startswith(b'\xef\xbb\xbf')
        text = p.read_text('utf-8-sig')
        keys = re.findall(r'^\s+(\w+):0 ', text, re.M)
        assert len(keys) == len(set(keys))
        assert '$' not in text
        if language == 'simp_chinese':
            assert 'APDC_POLLUTION_STATUS_4:0 "§Y红区§!\\n\\n每周人口变化：§R-10%§!' in text
            assert 'APDC_POLLUTION_STATUS_5:0 "§Y黑区§!"' in text
    for folder in ('common/scripted_effects', 'common/on_actions', 'common/scripted_guis',
                   'common/dynamic_modifiers', 'common/map_modes', 'common/scripted_localisation'):
        for p in (ROOT / folder).glob('APDC_pollution*.txt'):
            parse(p.read_text('utf-8'))
            assert not p.read_bytes().startswith(b'\xef\xbb\xbf')
    for rel in json.loads((REPORT / 'retired-runtime-files.json').read_text()):
        assert not (ROOT / rel).exists()
    result = {'passed': True, 'states': len(states), 'initial_zones': manifest['counts'],
              'physical_adjacency_symmetric': True, 'sea_gradient_unit': 'strategic_region',
              'state_history_preserved_except_requested_pollution_core_and_dmz_fields': True,
              'original_state_histories_compared': compared_histories,
              'native_pollution_modifier_entries_hidden': True,
              'red_weekly_population_change': -0.1,
              'diffusion_fraction': float(DIFFUSION_FRACTION),
              'yellow_gradient_endpoints': list(YELLOW_ENDPOINTS),
              'green_rings': GREEN_RINGS,
              'black_opening_population': 0,
              'assets_lossless': True, 'status_icon_pixels': [64, 64],
              'normal_bar_pixels': [356, 36], 'marker_frame_pixels': [11, 52],
              'bar_endpoint_centers_local': [87, 436], 'marker_left_endpoints': [82, 431],
              'black_art_position': [-19, -57], 'black_internal_rectangle': [103, 95, 459, 131],
              'shared_building_slots': 48, 'background_size': actual['background_size'], 'legacy_runtime_files_retired': 10}
    write_json(REPORT / 'static-validation.json', result)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--import-save', type=Path)
    p.add_argument('--art', type=Path, default=Path('D:/Desktop/污染度素材'))
    p.add_argument('--background', type=Path, default=Path('D:/Desktop/APDC 地区面板美术素材/01_面板背景按钮与边框/主面板背景_ww_stateview_bg.png'))
    p.add_argument('--apply', action='store_true')
    p.add_argument('--recalculate-initial', action='store_true', help='Recalculate archived initial gradient distances; combine with --apply')
    args = p.parse_args()
    if args.import_save:
        import_inputs(args.import_save, args.art, args.background)
    if args.recalculate_initial:
        assert args.apply, '--recalculate-initial requires --apply'
        recalculate_initial()
    if args.apply:
        apply()
    if args.apply or not args.import_save:
        print(json.dumps(check(), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
