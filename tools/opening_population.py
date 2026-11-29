"""Allocate APDC's opening population from people living within the current state boundaries."""

import argparse
from collections import defaultdict
import csv
from datetime import datetime
from fractions import Fraction
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from strategic_regions import ROOT, load_states
from cw import parse, patches


SOURCE = ROOT / 'tools/assets/reconstruction/real_population_source.json'
LAND = ROOT / 'tools/assets/pollution/initial_states.json'
MIGRATION_PROJECTION = ROOT / 'docs/map-maintenance/20261128-opening-migration-yellow-isolation/projection.json'
WORLD_POPULATION = 5_000_000_000
ZONE_POPULATION = {'yellow': 100_000_000, 'red': 30_000}
RETENTION = {'yellow': (Fraction(2, 5), Fraction(1, 10)),
             'red': (Fraction(1, 10), Fraction(1, 100))}


def read_baseline(provinces):
    source = json.loads(SOURCE.read_bytes())
    for relative in ('map/provinces.bmp', 'map/definition.csv'):
        if hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() != source['map_sha256'][relative]:
            raise ValueError(f'{relative} changed. Refresh the resident population table against the current map.')
    table = ROOT / source['state_table']
    if hashlib.sha256(table.read_bytes()).hexdigest() != source['state_table_sha256']:
        raise ValueError(f'Population table digest differs from {SOURCE.name}: {table}')
    baseline = {}
    stale = set()
    with table.open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            sid = int(row['state_id'])
            population = int(row['pop_2025'])
            if sid in baseline or population < 0:
                raise ValueError(f'Duplicate state or negative population in {table}: {sid}')
            if set(map(int, row['provinces'].split())) != provinces.get(sid):
                stale.add(sid)
            baseline[sid] = population
    stale.update(provinces.keys() - baseline.keys())
    if stale:
        raise ValueError(f'Refresh the resident population table for changed state boundaries: {sorted(stale)}')
    transferred = defaultdict(int)
    for key, adjustment in source['adjustments'].items():
        sid = int(key)
        population = adjustment['population']
        recipient = adjustment.get('reassign_excess_to')
        if recipient is not None:
            excess = baseline[sid] - population
            if excess < 0 or recipient == sid or recipient not in baseline:
                raise ValueError(f'Invalid redistribution in {SOURCE.name}: {sid} -> {recipient}')
            transferred[recipient] += excess
        baseline[sid] = population
    for sid, people in transferred.items():
        baseline[sid] += people
    return baseline


def apportion(rows, state_ids, target):
    weight = sum(rows[sid]['after_pollution'] for sid in state_ids)
    if target and not weight:
        raise ValueError(f'No resident population to allocate a target of {target:,}')
    scale = Fraction(target) / weight if weight else Fraction(0)
    for sid in state_ids:
        row = rows[sid]
        row['proportional'] = row['after_pollution'] * scale
        row['opening'] = int(row['proportional'])
    # Give remaining whole persons to the largest remainders, with lower state IDs first on ties.
    remainder = target - sum(rows[sid]['opening'] for sid in state_ids)
    largest = sorted(state_ids, key=lambda sid: (rows[sid]['opening'] - rows[sid]['proportional'], sid))
    for sid in largest[:remainder]:
        rows[sid]['opening'] += 1
    return scale


def projection_signature(provinces, rows):
    data = [(sid, sorted(provinces[sid]), row['band'], str(row['level']), row['opening'])
            for sid, row in sorted(rows.items())]
    return hashlib.sha256(json.dumps(data, separators=(',', ':')).encode('utf-8')).hexdigest()


def apply_migration_projection(provinces, rows):
    if not MIGRATION_PROJECTION.is_file():
        return 0
    manifest = json.loads(MIGRATION_PROJECTION.read_bytes())
    if manifest['province_and_population_signature'] != projection_signature(provinces, rows):
        return 0
    table = MIGRATION_PROJECTION.with_name('state-population.csv')
    if hashlib.sha256(table.read_bytes()).hexdigest() != manifest['state_table_sha256']:
        raise ValueError('Opening migration population table digest differs from the projection.')
    projected = {}
    isolated_bands = set(manifest.get('isolated_bands', ()))
    with table.open(encoding='utf-8-sig', newline='') as stream:
        for record in csv.DictReader(stream):
            sid = int(record['state_id'])
            value = int(record['opening'])
            if sid in projected or int(record['initial']) != rows[sid]['opening'] or value < 0:
                raise ValueError(f'Invalid opening population projection in state {sid}.')
            if rows[sid]['band'] in isolated_bands and value != rows[sid]['opening']:
                raise ValueError(f'Opening projection changes the population of isolated state {sid}.')
            projected[sid] = value
    if projected.keys() != rows.keys() or sum(projected.values()) != WORLD_POPULATION:
        raise ValueError('The opening migration projection must cover every state and conserve global population.')
    for sid, value in projected.items():
        rows[sid]['opening'] = value
    return manifest['months']


def allocate(provinces, land, *, apply_projection=True):
    baseline = read_baseline(provinces)
    if set(land) != {str(sid) for sid in baseline}:
        raise ValueError('Opening pollution and resident population must cover the same set of states')
    bands = {}
    levels = defaultdict(list)
    for sid in baseline:
        row = land[str(sid)]
        level = Fraction(str(row['level']))
        if not 0 <= level <= 100:
            raise ValueError(f'Invalid opening pollution in state {sid}: {level}')
        band = 'black' if row['black'] else 'red' if level > 40 else 'yellow' if level > 10 else 'green' if level else 'white'
        bands[sid] = (band, level)
        levels[band].append(level)
    bounds = {band: (min(values), max(values)) for band, values in levels.items()}

    rows = {}
    groups = defaultdict(list)
    for sid, (band, level) in bands.items():
        retained = Fraction(0 if band == 'black' else 1)
        if band in RETENTION:
            low, high = bounds[band]
            least_polluted, most_polluted = RETENTION[band]
            progress = (level - low) / (high - low) if high != low else 0
            retained = least_polluted + progress * (most_polluted - least_polluted)
        rows[sid] = {'band': band, 'level': level, 'baseline': baseline[sid], 'retained': retained,
                     'after_pollution': baseline[sid] * retained}
        groups['white_green' if band in ('white', 'green') else band].append(sid)
    targets = {**ZONE_POPULATION, 'white_green': WORLD_POPULATION - sum(ZONE_POPULATION.values()), 'black': 0}
    scales = {group: apportion(rows, groups[group], target) for group, target in targets.items()}
    projection_months = apply_migration_projection(provinces, rows) if apply_projection else 0
    summary = {
        'states': len(rows),
        'real_baseline': sum(baseline.values()),
        'after_pollution': float(sum(row['after_pollution'] for row in rows.values())),
        'scale_by_group': {group: float(scale) for group, scale in scales.items()},
        'opening_migration_months': projection_months,
        'opening': sum(row['opening'] for row in rows.values()),
        'bands': {
            band: {
                'states': len(levels[band]),
                'pollution_range': [float(value) for value in bounds[band]],
                'baseline': sum(row['baseline'] for row in rows.values() if row['band'] == band),
                'opening': sum(row['opening'] for row in rows.values() if row['band'] == band),
            } for band in sorted(levels)
        },
    }
    return rows, summary


def update_history(raw, population):
    text = raw.decode('utf-8-sig')
    state, = parse(text)
    manpower, = (node for node in state.children if node.key == 'manpower')
    if int(manpower.value) == population:
        return raw
    updated = patches(text, [(manpower.value_start, manpower.value_end, str(population))])
    return updated.encode('utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Install the current allocation into state history')
    parser.add_argument('--backup', type=Path, help='Existing backup directory for the installation archive')
    args = parser.parse_args()
    states, _ = load_states()
    rows, summary = allocate({sid: state['pids'] for sid, state in states.items()}, json.loads(LAND.read_bytes()))
    changes = {}
    for sid, state in states.items():
        path = state['path']
        before = path.read_bytes()
        after = update_history(before, rows[sid]['opening'])
        if before != after:
            changes[path.relative_to(ROOT).as_posix()] = (before, after)
    summary['histories_to_update'] = len(changes)
    if args.apply and changes:
        from map_maintenance.finish_geography import install

        backup = args.backup or ROOT.parent / '.codex_backups/APDC' / (
            datetime.now().strftime('%Y%m%d-%H%M%S') + '-opening-population')
        backup.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix='population-stage-', dir=backup) as stage:
            install(backup, changes, False, Path(stage))
        summary['backup'] = str(backup)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
