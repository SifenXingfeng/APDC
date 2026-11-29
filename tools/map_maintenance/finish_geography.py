"""Finish the geographic adaptations after state histories and strategic regions are ready."""
from argparse import ArgumentParser
from collections import Counter
from contextlib import redirect_stdout
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import opening_population
import pollution
import pollution_cap
import sea_diffusion
from cw import parse, patches, walk
from strategic_regions import load_regions

STATE_DIR = 'history/states'
MAP_INPUTS = ('map/provinces.bmp', 'map/definition.csv', 'map/adjacencies.csv')
MAP_BASE = 'tools/map_maintenance/baseline'
POLLUTION_ASSETS = 'tools/assets/pollution'
LAND = f'{POLLUTION_ASSETS}/initial_states.json'
SEA = f'{POLLUTION_ASSETS}/sea/initial_seas.json'
MANIFEST = f'{POLLUTION_ASSETS}/manifest.json'
LAND_CAPS = pollution_cap.LAND_CAPS.relative_to(ROOT).as_posix()
SEA_EFFECT = 'common/scripted_effects/APDC_sea_pollution.txt'
TERRITORIES = f'{MAP_BASE}/initial_territories.json'
STATE_INDEX = f'{MAP_BASE}/current_state_files.json'
IMPASSABLE = f'{MAP_BASE}/impassable_conversion.json'
POLLUTION_BLOCK = re.compile(
    r'^[ \t]*# APDC_POLLUTION_BEGIN[^\S\r\n]*\r?\n.*?^[ \t]*# APDC_POLLUTION_END[^\S\r\n]*(?:\r?\n|$)',
    re.M | re.S,
)
MARKERS = {'black': 'D10', 'red': 'ZZZ', 'yellow': 'D11', 'ordinary': None}


def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def input_fingerprint():
    files = [ROOT / rel for rel in (*MAP_INPUTS, LAND, SEA, MANIFEST,
                                    LAND_CAPS, SEA_EFFECT, TERRITORIES, STATE_INDEX, IMPASSABLE)]
    population_source = json.loads(opening_population.SOURCE.read_bytes())
    files.extend([opening_population.SOURCE, ROOT / population_source['state_table']])
    if opening_population.MIGRATION_PROJECTION.is_file():
        files.extend([opening_population.MIGRATION_PROJECTION,
                      opening_population.MIGRATION_PROJECTION.with_name('state-population.csv')])
    for folder in (STATE_DIR, 'map/strategicregions'):
        files.extend((ROOT / folder).glob('*.txt'))
    digest = sha256()
    for path in sorted(files):
        digest.update(path.relative_to(ROOT).as_posix().encode('utf-8') + b'\0')
        digest.update(sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def state_records(entries):
    states, state_of = {}, {}
    for path, raw in entries:
        state, = parse(raw.decode('utf-8-sig'))
        sid = int(state.val('id'))
        provinces = [int(node.key) for node in state.get('provinces').children]
        if sid in states or not provinces:
            raise ValueError(f'Duplicate ID or empty province list in {path}')
        for pid in provinces:
            if pid in state_of:
                raise ValueError(f'Province {pid} occurs in states {state_of[pid]} and {sid}')
            state_of[pid] = sid
        states[sid] = {'path': path, 'raw': raw, 'node': state, 'provinces': set(provinces)}
    return states, state_of


def resolve_bands(states, old_states, old_state_of, old_land, overrides):
    prior = {sid: next(band for band, marker in MARKERS.items()
                       if marker == row['marked_as'] and (band == 'black') == row['black'])
             for sid, row in old_land.items()}
    bands, conflicts, sources = {}, {}, {}
    for sid, state in states.items():
        key = str(sid)
        origins = Counter(old_state_of[pid] for pid in state['provinces'])
        sources[key] = dict(sorted(origins.items()))
        inherited = {prior[str(source)] for source in origins}
        if key in overrides:
            bands[sid] = overrides[key]
        elif len(inherited) == 1:
            bands[sid], = inherited
        else:
            conflicts[key] = {
                'previous_band': prior.get(key),
                'sources': {source: {'band': prior[str(source)],
                                     'provinces': sorted(state['provinces'] & old_states[source]['provinces'])}
                            for source in sorted(origins)},
            }
    return bands, conflicts, sources


def opening_distribution(states, graph, ocean, physical, bands, owners):
    black = {sid for sid, band in bands.items() if band == 'black'}
    red = {sid for sid, band in bands.items() if band == 'red'}
    yellow = {sid for sid, band in bands.items() if band == 'yellow'}
    ordinary = set(states) - black - red - yellow
    sea_red, sea_yellow = pollution.opening_sea_zones(black, red, graph, ocean)
    red_values, red_distances = {}, {}
    if red or sea_red:
        red_values, red_distances = pollution.interpolate_opening_red(
            red | sea_red, black, yellow | sea_yellow, graph)
    yellow_values, yellow_distances = pollution.interpolate_band(
        yellow, red | black, ordinary, graph, ocean, *pollution.YELLOW_ENDPOINTS)
    sea_ordinary = ocean - sea_red - sea_yellow
    sea_values, sea_distances = pollution.interpolate_band(
        sea_yellow, black | red | sea_red, ordinary | sea_ordinary, graph, ocean,
        *pollution.YELLOW_ENDPOINTS)
    rings = pollution.distances(graph, yellow, ordinary | yellow | ocean)
    sea_rings = pollution.distances(
        graph, yellow | sea_yellow, (set(states) - black - red) | sea_ordinary | sea_yellow)
    levels = {**{sid: 100.0 for sid in black}, **red_values, **yellow_values, **sea_values}
    levels.update((sid, pollution.GREEN_RINGS.get(rings.get(sid), 0.0)) for sid in ordinary)
    levels.update((sid, pollution.GREEN_RINGS.get(sea_rings.get(sid), 0.0)) for sid in sea_ordinary)
    gradient = {**{sid: {'yellow_distance': rings.get(sid)} for sid in states},
                **{sid: {'yellow_distance': sea_rings.get(sid)} for sid in ocean},
                **red_distances, **yellow_distances, **sea_distances}
    coast = {region: graph[region] & states.keys() for region in ocean}
    land = {}
    for sid in sorted(states):
        recipients = set(physical[sid])
        frontier = graph[sid] & ocean
        seen = set(frontier)
        while frontier:
            choices = set().union(*(coast[region] for region in frontier)) - {sid}
            if choices:
                recipients.update(choices)
                break
            frontier = ({n for region in frontier for n in graph[region]} & ocean) - seen
            seen.update(frontier)
        land[str(sid)] = {
            'level': percentage(levels[sid]), 'black': sid in black,
            'marked_as': MARKERS[bands[sid]], 'owner': owners[sid],
            'neighbors': sorted(physical[sid]), 'gradient': gradient[sid],
            'return_neighbors': sorted(recipients),
        }
    seas = {}
    for region in sorted(ocean, key=lambda region: int(region[4:])):
        level = percentage(levels[region])
        seas[region[4:]] = {
            'level': level, 'status': 4 if level > 40 else 3 if level > 10 else 2 if level > 0 else 1,
            'land_neighbors': sorted(coast[region]),
            'sea_neighbors': sorted(int(n[4:]) for n in graph[region] & ocean),
            'gradient': gradient[region],
        }
    return land, seas


def percentage(value):
    return float(Decimal(str(value)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))


def opening_history(record, row, population):
    raw = record['raw']
    text = raw.decode('utf-8-sig')
    state = record['node']
    history = state.get('history')
    path = record['path']
    if history is None or state.get('manpower') is None:
        raise ValueError(f'Complete the state history before adapting {path}')
    eol = '\r\n' if '\r\n' in text else '\n'
    existing = list(POLLUTION_BLOCK.finditer(text))
    if len(existing) > 1 or text.count('# APDC_POLLUTION_BEGIN') != len(existing) or text.count('# APDC_POLLUTION_END') != len(existing):
        raise ValueError(f'Invalid pollution history markers in {path}')
    without_block = POLLUTION_BLOCK.sub('', text)
    existing_history = parse(without_block)[0].get('history')
    if any((n.key == 'set_variable' and n.get('APDC_pollution')) or
           (n.key in {'set_state_flag', 'clr_state_flag'} and n.value == 'APDC_pollution_black')
           for n in walk(existing_history.children)):
        raise ValueError(f'Opening pollution outside its generated block in {path}')
    edits = []
    if int(state.val('manpower')) != population:
        field = state.get('manpower')
        edits.append((field.value_start, field.value_end, str(population)))
    extra = []
    if row['black'] or row['marked_as'] == 'ZZZ':
        for key in ('owner', 'controller'):
            field = history.get(key)
            if field is None:
                extra.append(f'{key} = ZZZ')
            elif field.value != 'ZZZ':
                edits.append((field.value_start, field.value_end, 'ZZZ'))
        if not any(n.key == 'add_core_of' and n.value == 'ZZZ' for n in history.children):
            extra.append('add_core_of = ZZZ')
        for node in walk(n for child in existing_history.children for n in child.children):
            if node.key in {'owner', 'controller', 'set_state_owner', 'set_state_controller',
                            'transfer_state', 'transfer_state_to'} and node.value != 'ZZZ':
                raise ValueError(f'Review the nested political history in {path} before applying the ZZZ zone')
        if any(n.key == 'remove_core_of' and n.value == 'ZZZ' for n in walk(existing_history.children)):
            raise ValueError(f'Review the removal of the ZZZ core in {path}')
    block = [*extra, '# APDC_POLLUTION_BEGIN', f'set_variable = {{ APDC_pollution = {row["level"]:.2f} }}']
    if row['black']:
        if any(n.key in {'set_demilitarized_zone', 'demilitarized'} for n in walk(existing_history.children)):
            raise ValueError(f'Review existing demilitarized-zone effects in {path}')
        block += ['set_state_flag = APDC_pollution_black', 'set_demilitarized_zone = yes']
        field = state.get('impassable')
        if field is not None and field.value == 'yes':
            edits.append((field.value_start, field.value_end, 'no'))
    block.append('# APDC_POLLUTION_END')
    generated = ''.join('        ' + line + eol for line in block)
    closing = history.value_end - 1
    if existing:
        begin, end = existing[0].span()
        if not history.value_start < begin < end <= closing:
            raise ValueError(f'Pollution history block outside the state history in {path}')
        edits.append((begin, end, generated))
    else:
        at = text.rfind('\n', 0, closing) + 1
        if text[at:closing].strip():
            at = closing
            generated = eol + generated
        edits.append((at, at, generated))
    updated = patches(text, edits)
    parse(updated)
    bom = b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b''
    return bom + updated.encode('utf-8')


def cap_overrides(archive, land, seas):
    land_source = parse(archive.read(LAND_CAPS).decode('utf-8-sig'))[0]
    land_caps = {n.key: float(n.get('set_variable').val('APDC_pollution_cap')) for n in land_source.children}
    sea_source = next(n for n in parse(archive.read(SEA_EFFECT).decode('utf-8-sig'))
                      if n.key == 'APDC_sea_pollution_load_caps')
    sea_caps = {field.key.split('^')[1]: float(field.value)
                for n in sea_source.children if n.key == 'set_variable'
                for field in n.children if field.key.startswith('global.APDC_sea_pollution_cap^')}
    if land_caps.keys() != land.keys() or sea_caps.keys() != seas.keys():
        raise ValueError('The pre-edit cap files do not match the archived state and sea IDs')
    return ({sid: level for sid, level in land_caps.items() if level != land[sid]['level']},
            {rid: level for rid, level in sea_caps.items() if level != seas[rid]['level']})


def numeric_overrides(name, fixed, provided, eligible, changed_ids):
    fixed = {key: value for key, value in fixed.items() if key in eligible}
    unconfirmed = set(fixed) & (changed_ids - provided.keys())
    if unconfirmed:
        raise ValueError(f'Confirm {name} for IDs whose geographic identity changed: {sorted(unconfirmed)}')
    values = {**fixed, **provided}
    for key, value in values.items():
        if value is not None and (key not in eligible or not 0 <= value <= 100):
            raise ValueError(f'Invalid {name} override for {key}: {value}')
    return {key: percentage(value) for key, value in values.items() if value is not None}


def plan(archive, options):
    fingerprint = input_fingerprint()
    old_states, old_state_of = state_records(
        (name, archive.read(name)) for name in archive.namelist()
        if PurePosixPath(name).parent.as_posix() == STATE_DIR and name.endswith('.txt'))
    old_land, sea_archive, manifest = (
        json.loads(archive.read(path)) for path in (LAND, SEA, MANIFEST))
    if set(old_land) != {str(sid) for sid in old_states}:
        raise ValueError('Use the current pre-edit project snapshot with matching histories and archives')
    states, state_of = state_records(
        (path.relative_to(ROOT).as_posix(), path.read_bytes()) for path in (ROOT / STATE_DIR).glob('*.txt'))
    if old_state_of.keys() != state_of.keys():
        raise ValueError(f'Confirm fixed sources for added or retired province IDs: {sorted(old_state_of.keys() ^ state_of.keys())}')
    if set(options) - {'bands', 'land_levels', 'sea_levels', 'land_caps', 'sea_caps'}:
        raise ValueError(f'Unknown override fields: {sorted(options)}')
    overrides = options.get('bands', {})
    if set(overrides) - {str(sid) for sid in states} or set(overrides.values()) - MARKERS.keys():
        raise ValueError('Band overrides must name current states and use black, red, yellow or ordinary')
    changed = {sid for sid, state in states.items()
               if sid not in old_states or state['provinces'] != old_states[sid]['provinces']}
    retired = old_states.keys() - states.keys()
    bands, conflicts, sources = resolve_bands(states, old_states, old_state_of, old_land, overrides)
    report = {'changed_state_extents': sorted(changed), 'retired_states': sorted(retired),
              'province_sources': {str(sid): sources[str(sid)] for sid in sorted(changed)},
              'band_conflicts': conflicts, 'confirmed_band_overrides': overrides,
              'input_fingerprint': fingerprint}
    if conflicts:
        return {}, report

    topology_states, graph, ocean, physical = pollution.build_topology()
    if {sid: row['pids'] for sid, row in topology_states.items()} != {sid: row['provinces'] for sid, row in states.items()}:
        raise ValueError('State files changed during the topology scan')
    _, region_of = load_regions()
    for sid, row in states.items():
        if len({region_of[pid] for pid in row['provinces']}) != 1:
            raise ValueError(f'State {sid} crosses strategic regions')
    for neighbors in (graph, physical):
        if any(node == other or node not in neighbors.get(other, ()) for node, linked in neighbors.items() for other in linked):
            raise ValueError('Asymmetric or self-linked state/sea adjacency')

    territories = json.loads((ROOT / TERRITORIES).read_bytes())
    if territories.keys() != {str(sid) for sid in states}:
        raise ValueError('Synchronize the current political baseline in the state-history step first')
    owners = {sid: 'ZZZ' if bands[sid] in {'red', 'black'} else territories[str(sid)]['owner'] for sid in states}
    land, seas = opening_distribution(states, graph, ocean, physical, bands, owners)
    old_seas = sea_archive['sea_regions']
    pixels_changed = any(pollution.sha((ROOT / name).read_bytes()) != pollution.sha(archive.read(name))
                         for name in MAP_INPUTS[:2])
    sea_ids_changed = old_seas.keys() ^ seas.keys()
    reused_keys = {str(sid) for sid in changed & old_states.keys()
                   if not states[sid]['provinces'] & old_states[sid]['provinces']}
    inferred_land_caps, inferred_sea_caps = cap_overrides(archive, old_land, old_seas)
    fixed = manifest.get('opening_overrides', {})
    old_land_caps = {**inferred_land_caps, **fixed.get('land_caps', {})}
    old_sea_caps = {**inferred_sea_caps, **fixed.get('sea_caps', {})}
    land_levels = numeric_overrides('land_levels', fixed.get('land_levels', {}),
                                    options.get('land_levels', {}), land, reused_keys)
    sea_levels = numeric_overrides('sea_levels', fixed.get('sea_levels', {}),
                                   options.get('sea_levels', {}), seas, sea_ids_changed)
    land_caps = numeric_overrides('land_caps', old_land_caps, options.get('land_caps', {}), land, reused_keys)
    sea_caps = numeric_overrides('sea_caps', old_sea_caps, options.get('sea_caps', {}), seas, sea_ids_changed)
    pending = {}
    history_changes = {}
    for sid, record in sorted(states.items()):
        key = str(sid)
        row = land[key]
        level = land_levels.get(key, row['level'])
        row['level'] = level = min(level, land_caps.get(key, level))
        band = bands[sid]
        if (band == 'black' and level != 100 or band == 'red' and level <= 40
                or band == 'yellow' and not 10 < level <= 40 or band == 'ordinary' and level > 10):
            raise ValueError(f'Opening value {level} conflicts with band {band} of state {sid}')
        if row['black'] and land_caps.get(key, 100) != 100:
            raise ValueError(f'Black state {sid} must keep a cap of 100')
        if band in {'red', 'black'}:
            entry = territories[key]
            entry.update(owner='ZZZ', controller='ZZZ', cores=list(dict.fromkeys([*entry['cores'], 'ZZZ'])))
        elif owners[sid] == 'ZZZ':
            raise ValueError(f'Confirm the opening owner for non-red/non-black state {sid}')
        elif record['node'].get('history') and record['node'].get('history').val('owner') == 'ZZZ':
            raise ValueError(f'Apply the confirmed non-ZZZ opening owner in {record["path"]}')

    population_rows, population_summary = opening_population.allocate(
        {sid: record['provinces'] for sid, record in states.items()}, land)
    for sid, record in sorted(states.items()):
        key = str(sid)
        row = land[key]
        band, level = bands[sid], row['level']
        population = population_rows[sid]['opening']
        updated = opening_history(record, row, population)
        if updated != record['raw']:
            pending[record['path']] = updated
        if (row != old_land.get(key) or sid in changed or updated != record['raw']
                or land_caps.get(key) != old_land_caps.get(key)):
            cap = percentage(100 - Decimal(str(level)))
            history_changes[key] = {
                'band': band, 'level': level, 'cap': land_caps.get(key, level),
                'population_base': population_rows[sid]['baseline'], 'population': population,
                'reconstruction_cap': cap,
                'opening_reconstruction': percentage(Decimal(str(cap)) *
                                                      {'black': Decimal('0'), 'red': Decimal('.6'),
                                                       'yellow': Decimal('.8'), 'ordinary': Decimal('1')}[band]),
            }
    for rid, row in seas.items():
        if rid in sea_levels or rid in sea_caps:
            level = sea_levels.get(rid, row['level'])
            level = min(level, sea_caps.get(rid, level))
            row.update(level=level, status=4 if level > 40 else 3 if level > 10 else 2 if level > 0 else 1)
    sea_archive['sea_regions'] = seas
    sea_archive['counts'] = dict(Counter(row['status'] for row in seas.values()))
    manifest.update(state_count=len(land), max_neighbors=max(len(row['neighbors']) for row in land.values()),
                    inputs={name: pollution.sha((ROOT / name).read_bytes()) for name in MAP_INPUTS},
                    counts=dict(Counter(band if band != 'ordinary' else 'green' if land[str(sid)]['level'] else 'white'
                                        for sid, band in bands.items())))
    if land_levels or sea_levels or land_caps or sea_caps or 'opening_overrides' in manifest:
        manifest['opening_overrides'] = {'land_levels': land_levels, 'sea_levels': sea_levels,
                                         'land_caps': land_caps, 'sea_caps': sea_caps}
    pending.update({LAND: json_bytes(land), SEA: json_bytes(sea_archive), MANIFEST: json_bytes(manifest),
                    TERRITORIES: json_bytes(territories)})
    if changed or retired:
        pending[STATE_INDEX] = json_bytes({str(sid): Path(states[sid]['path']).name for sid in sorted(states)})
    if changed or retired or any(old_land[str(sid)]['black'] != land[str(sid)]['black'] for sid in states):
        impassable = json.loads((ROOT / IMPASSABLE).read_bytes())
        opening_black = [sid for sid in sorted(states) if land[str(sid)]['black']]
        impassable['pollution_20261121_override'] = {
            'black_states_demilitarized_not_impassable': opening_black,
            'current_demilitarized_states': opening_black,
            'current_impassable_states': [sid for sid in sorted(states) if sid not in opening_black
                                          and states[sid]['node'].val('impassable') == 'yes'],
        }
        pending[IMPASSABLE] = json_bytes(impassable)
    pending['common/scripted_effects/APDC_pollution_neighbors.txt'] = pollution.neighbor_script(land).encode('utf-8')

    def collect(path, script):
        parse(script)
        pending[path.relative_to(ROOT).as_posix()] = script.encode('utf-8')

    pollution_cap.install_defaults(land, collect, caps=land_caps)
    sea_diffusion.install_backend(land, collect, seas=seas, caps=sea_caps)
    changed_seas = sorted(int(rid) for rid, row in seas.items()
                          if row != old_seas.get(rid) or sea_caps.get(rid) != old_sea_caps.get(rid))
    report.update(cold_war_refresh=bool(changed or retired or pixels_changed),
                  states=history_changes, changed_seas=changed_seas, opening_population=population_summary,
                  retired_seas=sorted(int(rid) for rid in old_seas.keys() - seas.keys()),
                  cloud_geometry_review=sorted(changed | retired) if not pixels_changed else 'province raster or definitions changed',
                  wall_geometry_review=bool(changed or retired or pixels_changed or changed_seas or sea_ids_changed or
                                            any(old_land[key]['level'] != row['level']
                                                for key, row in land.items() if key in old_land)))
    # Preserve equivalent archived JSON and the existing newline conventions of generated scripts.
    changes = {}
    for path, data in pending.items():
        current = (ROOT / path).read_bytes()
        if path.endswith('.json') and json.loads(data) == json.loads(current):
            continue
        if path.endswith('.txt') and b'\r\n' in current and b'\r\n' not in data:
            data = data.replace(b'\n', b'\r\n')
        if current != data:
            changes[path] = (current, data)
    if input_fingerprint() != fingerprint:
        raise ValueError('Geographic or opening inputs changed during planning; run the plan again')
    report['changed_files'] = sorted(changes)
    return changes, report


def replace_file(source, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(prefix='.map-finish-', dir=dest.parent, delete=False) as temporary:
        pending = Path(temporary.name)
    try:
        shutil.copy2(source, pending)
        os.replace(pending, dest)
    finally:
        pending.unlink(missing_ok=True)


def install(backup, changes, refresh_cold_war, stage, *, expected_inputs=None):
    staged = {}
    if refresh_cold_war:
        sys.path.insert(0, str(ROOT / 'tools/cold_war'))
        from refresh_geography import run
        state_updates = {rel: data for rel, (_, data) in changes.items() if rel.startswith(STATE_DIR + '/')}
        with redirect_stdout(sys.stderr):
            cold_war_stage, outputs = run(backup, stage=stage / 'cold-war', install=False, state_updates=state_updates)
        for rel in outputs:
            source = cold_war_stage / rel
            dest = ROOT / rel
            if not dest.is_file() or dest.read_bytes() != source.read_bytes():
                staged[rel] = source
    for rel, (before, data) in changes.items():
        if (ROOT / rel).read_bytes() != before:
            raise ValueError(f'File changed during staging: {rel}')
        source = stage / 'adaptation' / rel
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(data)
        staged[rel] = source
    if not staged:
        return []
    if expected_inputs and input_fingerprint() != expected_inputs:
        raise ValueError('Geographic or opening inputs changed during staging; run the plan again')
    with NamedTemporaryFile(prefix='before-geography-install-', suffix='.zip', dir=backup, delete=False) as snapshot:
        rollback = Path(snapshot.name)
    with ZipFile(rollback, 'w', ZIP_DEFLATED) as archive:
        for rel in staged:
            dest = ROOT / rel
            if dest.is_file():
                archive.write(dest, rel)
    written = []
    try:
        for rel, source in staged.items():
            dest = ROOT / rel
            replace_file(source, dest)
            written.append(rel)
    except BaseException:
        with ZipFile(rollback) as archive:
            for rel in reversed(written):
                dest = ROOT / rel
                if rel in archive.NameToInfo:
                    dest.write_bytes(archive.read(rel))
                else:
                    dest.unlink(missing_ok=True)
        raise
    return sorted(staged)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--backup', required=True, type=Path, help='pre-edit backup containing project-before.zip')
    parser.add_argument('--overrides', type=Path, help='JSON with confirmed band, fixed level and cap overrides')
    parser.add_argument('--apply', action='store_true', help='stage and install the planned changes')
    args = parser.parse_args()
    backup = args.backup.resolve()
    options = json.loads(args.overrides.read_bytes()) if args.overrides else {}
    try:
        with ZipFile(backup / 'project-before.zip') as archive:
            changes, report = plan(archive, options)
        if args.apply and not report['band_conflicts']:
            with TemporaryDirectory(prefix='map-finish-', dir=backup) as stage:
                report['installed_files'] = install(backup, changes, report['cold_war_refresh'], Path(stage),
                                                    expected_inputs=report['input_fingerprint'])
            (backup / 'geography-finish.json').write_bytes(json_bytes(report))
    except (ValueError, KeyError, FileNotFoundError, AssertionError) as error:
        parser.exit(1, f'map-finish: {error}\n')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report['band_conflicts']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
