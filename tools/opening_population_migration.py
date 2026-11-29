"""Project the opening population with monthly in-country migration and fixed opening conditions."""

import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile

from opening_population import LAND, allocate, projection_signature, update_history
from sea_diffusion import config as load_seas
from strategic_regions import ROOT, load_states, names
from cw import parse


def routes(land, seas, owners):
    coastal_seas = defaultdict(list)
    for rid, sea in seas.items():
        for sid in sea['land_neighbors']:
            coastal_seas[sid].append(rid)

    result = {}
    for sid, owner in owners.items():
        adjacent = {other for other in land[str(sid)]['neighbors'] if owners.get(other) == owner}
        for start in coastal_seas[sid]:
            frontier, seen = {start}, {start}
            while frontier:
                shores = {other for rid in frontier for other in seas[rid]['land_neighbors']
                          if other != sid and owners.get(other) == owner}
                if shores:
                    adjacent.update(shores)
                    break
                frontier = {str(other) for rid in frontier for other in seas[rid]['sea_neighbors']} - seen
                seen.update(frontier)
        result[sid] = sorted(adjacent)
    return result


def monthly_rates():
    path = ROOT / 'common/dynamic_modifiers/APDC_population_density.txt'
    modifiers = {node.key: node for node in parse(path.read_text(encoding='utf-8-sig'))}
    siphon = tuple(Fraction(modifiers[f'APDC_density_{tier}'].val('APDC_monthly_population_siphon'))
                   for tier in ('sparse', 'tight'))
    outward = tuple(Fraction(modifiers[f'APDC_density_{tier}'].val('APDC_monthly_population_outmigration'))
                    for tier in ('expanded', 'crowded'))
    return siphon, outward


def settle(population, capacities, neighbors, enabled, rates):
    ratios = {sid: Fraction(people, capacities[sid]) if capacities[sid] else Fraction(bool(people))
              for sid, people in population.items()}
    room = {sid: max(0, cap - population[sid]) for sid, cap in capacities.items()}
    pull_rates, push_rates = rates
    planned = defaultdict(Fraction)
    for sid in enabled:
        ratio = ratios[sid]
        half_cap = Fraction(capacities[sid], 2)
        if ratio < Fraction(3, 10) and room[sid]:
            budget = (half_cap - population[sid]) * pull_rates[ratio >= Fraction(1, 10)]
            peers = [(other, ratios[other] - ratio) for other in neighbors[sid]
                     if population[other] and ratios[other] > ratio]
            total = sum(gap for _, gap in peers)
            for other, gap in peers:
                planned[other, sid] += budget * gap / total
        elif ratio >= Fraction(7, 10) and population[sid]:
            budget = (population[sid] - half_cap) * push_rates[ratio >= Fraction(9, 10)]
            peers = [(other, ratio - ratios[other]) for other in neighbors[sid]
                     if room[other] and ratio > ratios[other]]
            total = sum(gap for _, gap in peers)
            for other, gap in peers:
                planned[sid, other] += budget * gap / total

    requested_out, requested_in = defaultdict(Fraction), defaultdict(Fraction)
    for (source, target), amount in planned.items():
        requested_out[source] += amount
        requested_in[target] += amount
    send_scale = {sid: min(1, population[sid] / total) for sid, total in requested_out.items()}
    receive_scale = {sid: min(1, room[sid] / total) for sid, total in requested_in.items()}
    net = Counter()
    moved = 0
    for (source, target), amount in planned.items():
        people = int(amount * min(send_scale[source], receive_scale[target]))
        net[source] -= people
        net[target] += people
        moved += people
    return {sid: people + net[sid] for sid, people in population.items()}, moved


def native_capacities(previous):
    runtime = json.loads((previous / 'runtime.json').read_bytes())
    path = previous / 'runtime-evidence.zip'
    if hashlib.sha256(path.read_bytes()).hexdigest() != runtime['evidence_archive_sha256'] or not runtime['passed']:
        raise ValueError('The native capacity capture does not match the verified opening run.')
    with ZipFile(path) as archive:
        text = archive.read('first-day-state-population.log').decode('utf-8')
    values = re.findall(r'APDC_OPENPOP (\d+) \S+ (\d+\.\d+)', text)
    capacities = {int(sid): int(Fraction(cap) * 1000) for sid, cap in values}
    if len(capacities) != len(values) or len(capacities) != runtime['states_checked']:
        raise ValueError('The opening capture does not cover each state once.')
    return capacities, runtime['evidence_archive_sha256']


def totals(values, keys):
    result = Counter()
    for sid, value in values.items():
        result[keys[sid]] += value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--months', required=True, type=int)
    parser.add_argument('--isolate-yellow', action='store_true', help='Keep each yellow-zone population fixed')
    parser.add_argument('--baseline', required=True, type=Path, help='Verified opening checkpoint with native capacity capture')
    parser.add_argument('--output', required=True, type=Path, help='Directory for the projection manifest and per-state results')
    args = parser.parse_args()
    if args.months < 1:
        parser.error('--months must be positive')
    states, _ = load_states()
    provinces = {sid: state['pids'] for sid, state in states.items()}
    land = json.loads(LAND.read_bytes())
    rows, _ = allocate(provinces, land, apply_projection=False)
    owners, names_by_state, initial = {}, {}, {}
    labels = names()
    territories = json.loads((ROOT / 'tools/map_maintenance/baseline/initial_territories.json').read_bytes())
    with ZipFile(args.baseline / 'states-checkpoint.zip') as opening:
        history_paths = {state['path'].relative_to(ROOT).as_posix() for state in states.values()}
        if set(opening.namelist()) != history_paths:
            raise ValueError('The opening checkpoint and current map cover different state files.')
        for sid, state in states.items():
            path = state['path']
            raw = opening.read(path.relative_to(ROOT).as_posix())
            node, = parse(raw.decode('utf-8-sig'))
            initial[sid] = int(node.val('manpower'))
            if initial[sid] != rows[sid]['opening'] or update_history(path.read_bytes(), initial[sid]) != raw:
                raise ValueError(f'Opening inputs differ from the verified census in state {sid}.')
            owners[sid] = node.get('history').val('owner')
            if owners[sid] != territories[str(sid)]['owner']:
                raise ValueError(f'Opening ownership differs in state {sid}.')
            names_by_state[sid] = labels.get(node.val('name'), node.val('name'))

    capacities, capture_digest = native_capacities(args.baseline)
    if set(capacities) != set(initial):
        raise ValueError('Opening capacity and history cover different states.')
    bands = {sid: row['band'] for sid, row in rows.items()}
    isolated = {sid for sid, band in bands.items() if band == 'yellow'} if args.isolate_yellow else set()
    route_owners = {sid: owner for sid, owner in owners.items() if owner and sid not in isolated}
    neighbors = routes(land, load_seas(), route_owners)
    enabled = sorted(sid for sid in route_owners if bands[sid] not in ('red', 'black'))
    rates = monthly_rates()
    population = initial
    country_population = totals(initial, owners)
    first_month, last_month, cumulative = 0, 0, 0
    for month in range(1, args.months + 1):
        updated, moved = settle(population, capacities, neighbors, enabled, rates)
        if any(value < 0 or value > max(capacities[sid], population[sid]) for sid, value in updated.items()):
            raise ValueError(f'Migration violates population bounds in month {month}.')
        if any(updated[sid] != initial[sid] for sid in isolated):
            raise ValueError(f'Migration changes an isolated state’s population in month {month}.')
        if totals(updated, owners) != country_population:
            raise ValueError(f'Migration changes an opening country’s population in month {month}.')
        population = updated
        if month == 1:
            first_month = moved
        last_month = moved
        cumulative += moved

    args.output.mkdir(parents=True, exist_ok=True)
    table = args.output / 'state-population.csv'
    with table.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(('state_id', 'name', 'owner', 'band', 'capacity', 'initial', 'opening', 'net_change'))
        for sid in sorted(initial):
            writer.writerow((sid, names_by_state[sid], owners[sid], bands[sid], capacities[sid],
                             initial[sid], population[sid], population[sid] - initial[sid]))
    result = {
        'months': args.months,
        'isolated_bands': ['yellow'] if args.isolate_yellow else [],
        'isolated_states': len(isolated),
        'states': len(initial),
        'changed_states': sum(population[sid] != count for sid, count in initial.items()),
        'world_opening_population': sum(population.values()),
        'world_capacity': sum(capacities.values()),
        'before_by_band': dict(totals(initial, bands)),
        'after_by_band': dict(totals(population, bands)),
        'net_redistributed': sum(max(0, population[sid] - count) for sid, count in initial.items()),
        'gross_moved': cumulative,
        'first_month_moved': first_month,
        'last_month_moved': last_month,
        'same_owner_population_preserved_each_month': True,
        'province_and_population_signature': projection_signature(provinces, rows),
        'native_capacity_source_sha256': capture_digest,
        'state_table_sha256': hashlib.sha256(table.read_bytes()).hexdigest(),
    }
    text = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    (args.output / 'projection.json').write_text(text, encoding='utf-8')
    print(text, end='')


if __name__ == '__main__':
    main()
