"""Update only the opening red pollution band and its derived population values."""
from datetime import datetime
import argparse
import json
from pathlib import Path
import shutil

from opening_population import allocate
import pollution
from cw import parse, patches

ROOT = pollution.ROOT
LAND = pollution.ASSETS / 'initial_states.json'
SEA = pollution.ASSETS / 'sea/initial_seas.json'
MANIFEST = pollution.ASSETS / 'manifest.json'
SEA_SCRIPT = ROOT / 'common/scripted_effects/APDC_sea_pollution.txt'
CHECKPOINT = ROOT / 'tools/map_maintenance/baseline/latest_checkpoint.json'
REPORT = ROOT / 'docs/pollution/20261123-red-gradient'
RED_RULE = {'inner_anchor': 'black_zone', 'outer_anchor': 'red_touching_yellow',
            'outer_anchor_takes_priority': True, 'mixed_land_sea': True}


def read_json(path):
    return json.loads(path.read_text('utf-8'))


def encode_json(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def update_archives(land, seas, manifest, graph):
    black = {int(sid) for sid, row in land.items() if row['black']}
    red_land = {int(sid) for sid, row in land.items() if row['marked_as'] == 'ZZZ'}
    red_sea = {'sea_' + rid for rid, row in seas['sea_regions'].items() if row['status'] == 4}
    yellow = {int(sid) for sid, row in land.items() if row['marked_as'] == 'D11'}
    yellow.update('sea_' + rid for rid, row in seas['sea_regions'].items() if row['status'] == 3)
    assert not (black & red_land) and all(land[str(sid)]['level'] == 100 for sid in black)
    values, distances = pollution.interpolate_opening_red(red_land | red_sea, black, yellow, graph)
    for node, level in values.items():
        assert 45 <= level < 100
        row = land[str(node)] if isinstance(node, int) else seas['sea_regions'][node[4:]]
        row['level'] = level
        row['gradient'] = distances[node]
    manifest['gradient_endpoints']['red'] = list(pollution.RED_ENDPOINTS)
    manifest['red_gradient'] = RED_RULE
    seas['red_gradient'] = {**RED_RULE, 'endpoints': list(pollution.RED_ENDPOINTS)}
    return black, red_land, red_sea


def replace_fields(path, edit):
    raw = path.read_bytes()
    bom = b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b''
    text = raw[len(bom):].decode('utf-8')
    updated = patches(text, edit(parse(text)))
    parse(updated)
    return bom + updated.encode('utf-8')


def field_edit(node, value):
    assert node is not None
    return node.value_start, node.value_end, str(value)


def field_named(container, key):
    matches = [node.get(key) for node in container.children
               if node.key == 'set_variable' and node.get(key) is not None]
    assert len(matches) == 1, (container.key, key, len(matches))
    return matches[0]


def plan():
    land, seas, manifest = map(read_json, (LAND, SEA, MANIFEST))
    opening_land = {sid: row['level'] for sid, row in land.items()}
    opening_seas = {rid: row['level'] for rid, row in seas['sea_regions'].items()}
    states, graph, ocean, _ = pollution.build_topology()
    assert {str(sid) for sid in states} == set(land)
    assert {node[4:] for node in ocean} == set(seas['sea_regions'])
    for rid, row in seas['sea_regions'].items():
        adjacent = graph['sea_' + rid]
        assert set(row['land_neighbors']) == {node for node in adjacent if isinstance(node, int)}
        assert set(row['sea_neighbors']) == {int(node[4:]) for node in adjacent if isinstance(node, str)}
    provinces = {sid: state['pids'] for sid, state in states.items()}
    before_population, _ = allocate(provinces, land)
    black, red_land, red_sea = update_archives(land, seas, manifest, graph)
    opening_population, _ = allocate(provinces, land)
    changes = {LAND: encode_json(land), SEA: encode_json(seas), MANIFEST: encode_json(manifest)}
    rows = []
    for sid, item in sorted(states.items()):
        key = str(sid)
        path = item['path']
        level = land[key]['level']

        def state_fields(nodes):
            state = nodes[0]
            history_level = field_named(state.get('history'), 'APDC_pollution')
            assert float(history_level.value) == opening_land[key], path
            assert int(state.val('manpower')) == before_population[sid]['opening'], (path, 'opening population')
            edits = [field_edit(history_level, f'{level:.2f}')] if sid in red_land else []
            if opening_population[sid]['opening'] != before_population[sid]['opening']:
                edits.append(field_edit(state.get('manpower'), opening_population[sid]['opening']))
            return edits

        changes[path] = replace_fields(path, state_fields)
        if sid in red_land:
            rows.append({'type': 'land', 'id': sid, 'before': opening_land[key], 'after': level,
                         'opening_population': opening_population[sid]['opening'], **land[key]['gradient']})

    sea_updates = {node[4:]: seas['sea_regions'][node[4:]] for node in red_sea}

    def sea_fields(nodes):
        init = next(node for node in nodes if node.key == 'APDC_sea_pollution_initialize')
        caps = next((node for node in nodes if node.key == 'APDC_sea_pollution_load_caps'), None)
        edits = []
        for rid, row in sorted(sea_updates.items(), key=lambda item: int(item[0])):
            field = field_named(init.get('if'), 'global.APDC_sea_pollution^' + rid)
            assert float(field.value) == opening_seas[rid], rid
            edits.append(field_edit(field, f'{row["level"]:.2f}'))
            if caps is not None:
                cap = field_named(caps, 'global.APDC_sea_pollution_cap^' + rid)
                assert float(cap.value) == opening_seas[rid], rid
                edits.append(field_edit(cap, f'{row["level"]:.2f}'))
        return edits

    changes[SEA_SCRIPT] = replace_fields(SEA_SCRIPT, sea_fields)
    from pollution_cap import LAND_CAPS, install_defaults
    if LAND_CAPS.exists():
        install_defaults(land, lambda path, text: changes.update({path: text.encode('utf-8')}))
    rows.extend({'type': 'sea', 'id': int(rid), 'before': opening_seas[rid], 'after': row['level'],
                 **row['gradient']} for rid, row in sorted(sea_updates.items(), key=lambda item: int(item[0])))
    summary = {'black_100': len(black), 'red_land': len(red_land), 'red_sea': len(red_sea),
               'land_border_at_45': sum(land[str(s)]['gradient']['distance_to_red_yellow_border'] == 0 for s in red_land),
               'sea_border_at_45': sum(row['gradient']['distance_to_red_yellow_border'] == 0 for row in sea_updates.values()),
               'red_min': min(row['after'] for row in rows), 'red_max': max(row['after'] for row in rows)}
    return changes, summary, rows


def apply(changes, summary, rows):
    checkpoint = read_json(CHECKPOINT)
    checkpoint['red_pollution_gradient'] = {'date': '2026-11-23', 'report': REPORT.relative_to(ROOT).as_posix(),
                                           'endpoints': list(pollution.RED_ENDPOINTS), **summary}
    changes[CHECKPOINT] = encode_json(checkpoint)
    changed = {path: data for path, data in changes.items() if path.read_bytes() != data}
    if not changed:
        return
    backup = ROOT.parent / '.codex_backups/APDC' / (datetime.now().strftime('%Y%m%d-%H%M%S') + '-red-gradient')
    backup.mkdir(parents=True)
    ledger = {}
    for path, data in changed.items():
        relative = path.relative_to(ROOT)
        original = backup / 'original' / relative
        original.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, original)
        ledger[relative.as_posix()] = {'before': pollution.sha(original.read_bytes()), 'after': pollution.sha(data)}
    for path, data in changed.items():
        relative = path.relative_to(ROOT).as_posix()
        assert pollution.sha(path.read_bytes()) == ledger[relative]['before'], relative
        path.write_bytes(data)
        assert pollution.sha(path.read_bytes()) == ledger[relative]['after'], relative
    pollution.write_json(REPORT / 'changes.json', {'backup': str(backup), 'files': ledger,
                                                  'red_regions': rows, 'summary': summary})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    changes, summary, rows = plan()
    if args.apply:
        apply(changes, summary, rows)
    assert all(path.read_bytes() == data for path, data in changes.items())
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
