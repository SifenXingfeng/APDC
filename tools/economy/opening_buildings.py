"""Assign the opening industrial and public-service stock in 2060 state history."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from fractions import Fraction
import json
import math
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile

from common import ROOT, parse, patches, walk
from shared_building_catalog import BUILDINGS, OUTPUTS, POLITICAL_POWER_PER_HUB, SPECIAL_KEYS
from state_category_modifiers import DEVELOPMENT_TIERS
from state_specialization import ALLOWED, INDUSTRY, SERVICES, URBAN, URBAN_SPECIAL, URBAN_SPLIT


CIV, MIL, NAV = 'industrial_complex', 'arms_factory', 'dockyard'
PRIVATE = {CIV: 'APDC_eco_private_civ', MIL: 'APDC_eco_private_mil'}
FACTORIES = (CIV, MIL, NAV)
GRIDS = ('energy_infrastructure', 'industrial_infrastructure')
TOWER = 'APDC_purification_tower'
GOVERNMENT = 'APDC_government_building'
ADMINISTRATION = 'APDC_administrative_hub'
OFFICE = OUTPUTS['finance'].key
CATALOGUE = {building.key: building for building in BUILDINGS}
FOOD = OUTPUTS['food'].key
MANAGED = set(FACTORIES + GRIDS + (TOWER,)) | set(PRIVATE.values()) | set(CATALOGUE) | set(SPECIAL_KEYS)
CATEGORIES = {category: (tier, cap) for tier, (cap, names) in enumerate(DEVELOPMENT_TIERS, 1)
              for category in names}
PRIVATE_RATES = {
    'central_planning': 0, 'decentralized_planning': 10, 'market_socialism': 20,
    'state_capitalism': 20, 'state_guided': 30, 'mixed_market': 50, 'free_market': 75,
    'traditional_agriculture': 25, 'bandit_economy': 40,
}
FOOD_FLOORS = {
    'SOV': 184, 'USA': 231, 'PRC': 374, 'GER': 30, 'SPR': 22,
    'ENG': 36, 'FRA': 58, 'BRA': 203,
}
SERVICE_FLOORS = {
    'SOV': (0, 82), 'USA': (90, 90), 'PRC': (278, 272),
}

# Explicit story anchors where inherited industry differs markedly from the six indicators.
# Values are civilian factories, military factories, dockyards, specialist sites.
ANCHORS = {
    'SOV': (180, 128, 40, 25), 'USA': (159, 103, 35, 20), 'PRC': (154, 98, 24, 21),
    'GER': (70, 52, 16, 9), 'SPR': (72, 43, 18, 9), 'ENG': (57, 42, 23, 8),
    'FRA': (57, 34, 17, 7), 'ITA': (44, 27, 13, 5), 'LLU': (25, 16, 6, 2),
    'NOR': (22, 11, 8, 1), 'POL': (25, 19, 0, 2), 'ALS': (5, 4, 1, 0),
    'GDB': (1, 1, 0, 0), 'JAP': (7, 2, 1, 2), 'OJP': (3, 1, 1, 0),
    'KOR': (17, 12, 4, 1), 'RAJ': (32, 19, 0, 2), 'IPL': (8, 11, 0, 0),
    'BRA': (41, 25, 10, 4), 'ARG': (24, 17, 4, 2), 'CHL': (14, 9, 5, 1),
    'URG': (5, 2, 1, 0), 'PTG': (4, 4, 0, 0), 'MEX': (21, 12, 4, 1),
    'COL': (17, 9, 4, 1), 'CMT': (9, 3, 2, 0), 'AGM': (4, 2, 1, 0),
    'AMZ': (4, 3, 1, 0), 'VFR': (11, 7, 3, 1), 'VEN': (5, 4, 0, 0),
    'COG': (13, 13, 1, 0), 'EGY': (17, 13, 4, 1), 'ETH': (9, 7, 0, 0),
    'PER': (17, 13, 3, 1), 'IRQ': (23, 19, 3, 2), 'ISR': (25, 24, 5, 3),
    'AND': (1, 0, 0, 0), 'MCO': (1, 0, 0, 0), 'SMR': (1, 0, 0, 0),
    'VAT': (0, 0, 0, 0),
}


def load_json(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8-sig'))


def scalar_buildings(root):
    return {node.key: node for node in root.children
            if node.value is not None and not node.key.isdecimal()}


@dataclass
class State:
    id: int
    path: Path
    text: str
    history: object
    buildings: object
    category: str
    population: int
    core: bool
    pollution: float
    band: str
    capital: bool
    victory_points: int
    coastal: bool
    original_slots: int
    stock: Counter
    reserved: int
    planned: Counter = field(default_factory=Counter)
    role: str = ''
    assigned_slots: int = 0

    @property
    def tier(self):
        return CATEGORIES[self.category][0]

    @property
    def cap(self):
        return CATEGORIES[self.category][1]

    @property
    def used(self):
        return self.reserved + sum(value for key, value in self.planned.items() if key != TOWER)

    @property
    def order(self):
        return (self.tier, self.core, self.victory_points, self.population, -self.pollution, -self.id)

    @property
    def slots(self):
        if self.assigned_slots:
            return self.assigned_slots
        if self.used < self.original_slots or not self.planned:
            return self.original_slots
        return max(self.original_slots, min(self.cap, self.used + (3 if self.used >= 12 else 2)))


def definitions():
    result = {}
    for path in sorted((ROOT / 'common/buildings').glob('*.txt')):
        for root in parse(path.read_text('utf-8-sig')):
            if root.key == 'buildings':
                result.update((node.key, node) for node in root.children)
    return result


def country_rules():
    effects = {node.key: node for node in parse(
        (ROOT / 'common/scripted_effects/apdc_parliament_backend.txt').read_text('utf-8-sig'))}
    laws = {node.key: node for node in parse(
        (ROOT / 'common/scripted_effects/apdc_parliament_laws.txt').read_text('utf-8-sig'))}
    caps, modes, overlords = {}, {}, {}
    for path in (ROOT / 'history/countries').glob('*.txt'):
        tag = path.name[:3]
        nodes = parse(path.read_text('utf-8-sig'))
        opening = [node for node in nodes if not re.fullmatch(r'\d+\.\d+\.\d+', node.key)]
        for node in nodes:
            if re.fullmatch(r'\d+\.\d+\.\d+', node.key) and tuple(map(int, node.key.split('.'))) <= (2060, 1, 1):
                opening.extend(node.children)
        for node in opening:
            if node.key == 'capital':
                caps[tag] = int(node.value)
            if node.key.startswith('APDC_set_economic_system_'):
                modes[tag] = node.key.removeprefix('APDC_set_economic_system_')
            if node.key == 'set_autonomy':
                overlords[node.val('target')] = tag
            if node.key == 'puppet' and node.value:
                overlords[node.value] = tag
        profile = effects.get('apdc_parl_opening_' + tag)
        if profile:
            enact = next(node.key for node in walk(profile.children) if node.key.startswith('apdc_parl_enact_economic_system_'))
            mode = next(node.key for node in walk(laws[enact].children) if node.key.startswith('APDC_set_economic_system_'))
            modes[tag] = mode.removeprefix('APDC_set_economic_system_')
    return caps, modes, overlords


def private_rate(tag, modes, overlords):
    visited = set()
    country = tag
    while modes[country] == 'dependent_economy':
        if country in visited:
            raise ValueError(f'Cyclic opening subject relationship for {tag}')
        visited.add(country)
        if country not in overlords:
            # An independent dependent economy has no foreign percentage to inherit.
            return 0, None
        country = overlords[country]
    return PRIVATE_RATES[modes[country]], country


def read_states(building_types, capitals, baseline):
    land = load_json('tools/assets/pollution/initial_states.json')
    ownership = load_json('tools/map_maintenance/baseline/initial_territories.json')
    coast = set()
    with (ROOT / 'map/buildings.txt').open(encoding='utf-8-sig') as stream:
        for line in stream:
            row = line.split(';', 2)
            if len(row) == 3 and row[1] == 'APDC_dockyard_industrial_complex':
                coast.add(int(row[0]))
    countries = defaultdict(list)
    for path in sorted((ROOT / 'history/states').glob('*.txt')):
        rel = path.relative_to(ROOT).as_posix()
        text = baseline.get(rel, path.read_bytes()).decode('utf-8')
        node = parse(text)[0]
        key = node.val('id')
        sid = int(key)
        history = node.get('history')
        owner = history.val('owner')
        assert owner == ownership[key]['owner'], (sid, owner)
        buildings = history.get('buildings')
        stock = Counter({key: int(value.value) for key, value in scalar_buildings(buildings).items()}) if buildings else Counter()
        reserved = sum(value for name, value in stock.items() if name not in MANAGED
                       and building_types[name].get('level_cap').val('shares_slots') == 'yes')
        slot_nodes = [entry for entry in history.children if entry.key == 'add_extra_state_shared_building_slots']
        assert len(slot_nodes) <= 1, (sid, 'repeated opening slot effect')
        vp = max((int(entry.children[1].value) for entry in history.children
                  if entry.key == 'victory_points'), default=0)
        region = land[key]
        state = State(sid, path, text, history, buildings, node.val('state_category'),
                      int(node.val('manpower')), owner in ownership[key]['cores'], region['level'],
                      region['marked_as'] or ('green' if region['level'] > 0 else 'white'),
                      capitals.get(owner) == sid, vp, sid in coast,
                      int(slot_nodes[0].value) if slot_nodes else 0, stock, reserved)
        countries[owner].append(state)
    return countries


def roles(states):
    downtown = [state for state in states if not state.capital and state.category in ALLOWED['downtown']]
    downtown_count = max(1, round(len(downtown) * 0.42))
    centres = {state.id for state in downtown[:downtown_count]}
    for state in states:
        if state.capital:
            state.role = 'capital'
        elif state.id in centres or state.category in ('metropolis', 'megalopolis'):
            state.role = 'downtown'
        elif state.category in ALLOWED['industrial']:
            state.role = 'industrial'
        else:
            state.role = 'suburb'


def targets(tag, states, profile):
    society, science, defense, food, education, medical = profile
    population = sum(state.population for state in states) / 1_000_000
    quality = (society + science + defense) / 3
    viable = sum(state.tier >= 3 and state.population > 0 for state in states)
    old = Counter()
    for state in states:
        old.update(state.stock)
    civ = max(1 if society >= 25 else 0, round(old[CIV] * (0.75 + society / 125)),
              round(0.44 * population ** 0.71 * (society / 49) ** 1.55 + 0.35 * viable))
    mil = max(round(old[MIL] * (0.68 + defense / 120)),
              round(0.23 * population ** 0.66 * (defense / 43) ** 1.65 + viable * defense / 240))
    naval = max(round(old[NAV] * (0.65 + defense / 125)),
                round(sum(state.coastal for state in states) * max(0, defense - 35) / 100))
    specialist = (min(2 if quality < 66 else 7, max(1, round(viable ** .55 * (quality - 49) / 19)))
                  if quality >= 57 and science >= 55 else 0)
    civ, mil, naval, specialist = ANCHORS.get(tag, (civ, mil, naval, specialist))
    infrastructure_network = (max(1, math.ceil(viable * min(.77, .09 + (quality - 44) * .014)))
                              if quality >= 44 else 0)
    if tag in ('JAP', 'OJP'):
        infrastructure_network = 2 if tag == 'JAP' else 0
    if tag in ('AND', 'MCO', 'SMR', 'VAT'):
        infrastructure_network = 0
    towers = min(18, max(1, round(viable ** .53 * (quality - 55) / 20))) if quality >= 62 else 0
    standards = {}
    for track, score in zip(('society', 'science', 'defense', 'food', 'education', 'medical'),
                            (society, science, defense, food, education, medical)):
        lower, upper = (22, 62) if track in ('food', 'education', 'medical') else (30, 88)
        strength = min(1.15, max(0, (score - lower) / (upper - lower)))
        # The three public-service tracks carry a weekly population-scaled occupancy cost.
        scale = (population * (.09 if track == 'food' else .061) if track in ('food', 'education', 'medical')
                 else population ** .67 * .55)
        reach = viable * (.39 if track == 'food' else .27)
        standards[OUTPUTS[track].key] = round(strength ** 1.28 * (reach + scale + 1.25))
    standards[OUTPUTS['finance'].key] = round(max(0, (society - 27) / 57) * (viable * .29 + civ * .21))
    if tag == 'JAP':
        standards[OUTPUTS['science'].key] = max(5, standards[OUTPUTS['science'].key])
    if tag == 'OJP':
        standards = {key: min(1, value) for key, value in standards.items()}
    if tag == 'VAT':
        standards = dict.fromkeys(standards, 0)
    standards[FOOD] = max(standards[FOOD], FOOD_FLOORS.get(tag, 0))
    for track, minimum in zip(('education', 'medical'), SERVICE_FLOORS.get(tag, (0, 0))):
        key = OUTPUTS[track].key
        standards[key] = max(standards[key], minimum)
    return {CIV: civ, MIL: mil, NAV: naval, **standards}, specialist, infrastructure_network, towers


def eligible(state, building, caps):
    if building in (NAV, 'APDC_dockyard_industrial_complex') and not state.coastal:
        return False
    if building == FOOD and (state.tier == 1 or not state.population):
        return False
    return state.planned[building] < caps[building] and state.used + 1 < state.cap


def priority(state, building):
    if building == FOOD:
        zone = 3 if state.role == 'suburb' else 1 if state.role == 'industrial' else 0
        return (zone, state.stock['infrastructure'], state.tier, state.population, -state.id)
    if building in FACTORIES:
        zone = {'industrial': 3, 'suburb': 2, 'capital': 1, 'downtown': 0}[state.role]
        # An isolated country can fall back to its less developed localities.
        tier = state.tier if state.role == 'industrial' else -state.tier
    else:
        zone = 3 if state.role == 'downtown' else 2 if state.role == 'capital' else 0
        tier = state.tier
    return (zone, tier, state.victory_points, state.population, -state.id)


def put_levels(states, building, target, caps):
    while (count := sum(state.planned[building] for state in states)) < target:
        candidates = [state for state in states if eligible(state, building, caps)]
        if not candidates:
            return count
        best = max(candidates, key=lambda state: (
            priority(state, building)[0], state.core, state.band != 'yellow',
            state.used < max(0, state.original_slots - 1), -max(0, state.planned[building] - 1),
            priority(state, building)[1:]))
        best.planned[building] += 1
    return count


def grid(state):
    industrial_load = sum(state.planned[key] for key in FACTORIES)
    return GRIDS[1] if state.role == 'industrial' and (industrial_load >= 3 or state.stock['infrastructure'] >= 4) else GRIDS[0]


def install_specialists(tag, states, quota, totals, caps):
    urban = [key for key in SPECIAL_KEYS if key in CATALOGUE and CATALOGUE[key].boosts
             and key != GOVERNMENT and CATALOGUE[key].boosts != 'agricultural_park']
    industry = [key for key in SPECIAL_KEYS if key in CATALOGUE and CATALOGUE[key].factory]
    country_mix = (urban[0], *industry[:2], *urban[1:3], industry[2], *urban[3:],
                   'APDC_agricultural_research_center', 'APDC_mining_hub', 'stronghold_network')
    if tag == 'JAP':
        country_mix = (urban[0], 'APDC_special_economic_zone')
    for index in range(quota):
        key = country_mix[index % len(country_mix)]
        definition = CATALOGUE.get(key)
        base = definition.factory or ('APDC_' + definition.boosts if definition.boosts else '') if definition else ''
        zone = 'industrial' if base in FACTORIES or key == 'APDC_mining_hub' else (
            'suburb' if base == FOOD or key == 'stronghold_network' else 'downtown')
        # Low-capacity states can host a modest legacy installation, but not a specialist cluster.
        candidates = [state for state in states if state.tier >= 3 and state.stock['infrastructure'] > 0
                      and eligible(state, key, caps)
                      and state.used + (5 if base in FACTORIES else 4 if base else 2) < state.cap
                      and not any(state.planned[special] for special in SPECIAL_KEYS)
                      and (base != NAV or state.coastal)]
        if not candidates:
            continue
        state = max(candidates, key=lambda state: (state.role == zone, state.core,
                    state.band != 'yellow', state.tier, state.victory_points, state.population, -state.id))
        state.planned[key] = 1
        if base:
            state.planned[base] += 3 if zone == 'industrial' else 2
            totals[base] = max(totals[base], sum(item.planned[base] for item in states))
        state.planned[grid(state)] = 1


def complete_specialization(states, caps):
    # Keep Automatic as the opening selection. Industrial and downtown layouts drive its result.
    for state in states:
        if state.role not in ('downtown', 'industrial'):
            continue
        if state.category not in ('city', 'large_city', 'large_island', 'town'):
            continue
        industrial = sum(state.planned[key] for key in FACTORIES)
        service = sum(state.planned[key] for key in SERVICES)
        if state.category in ('city', 'large_city'):
            key, needed = (('APDC_office_park', industrial + 1 - service) if state.role == 'downtown'
                           else (CIV, service - industrial))
        else:
            key, needed = CIV, state.planned[FOOD] + 1 - industrial
        if (industrial or state.role == 'downtown') and needed > 0:
            state.planned[key] += max(0, min(needed, caps[key] - state.planned[key], state.cap - state.used - 1))


def split_factories(states, rate):
    for factory, private in PRIVATE.items():
        portions = [(state, Fraction(state.planned[factory] * rate, 100)) for state in states]
        target = math.floor(sum((share for _, share in portions), Fraction()) + Fraction(1, 2))
        amounts = {state.id: math.floor(share) for state, share in portions}
        remainder = target - sum(amounts.values())
        ordered = sorted(portions, key=lambda item: (item[1] % 1, item[0].role == 'industrial', item[0].order), reverse=True)
        for state, _ in ordered[:remainder]:
            amounts[state.id] += 1
        for state in states:
            state.planned[factory] -= amounts[state.id]
            state.planned[private] = amounts[state.id]
        assert sum(state.planned[private] for state in states) == target


def urban_layout(state, stock):
    if state.category in URBAN or any(stock[key] for key in URBAN_SPECIAL):
        return state.category in ALLOWED['downtown']
    factories = FACTORIES + tuple(PRIVATE.values())
    return (state.category in URBAN_SPLIT and not any(stock[key] for key in INDUSTRY)
            and sum(stock[key] for key in SERVICES) > sum(stock[key] for key in factories))


def capital_rank(state):
    return (
        state.used,
        sum(state.planned[key] for key in SERVICES),
        sum(state.planned.values()) + sum(level for key, level in state.stock.items() if key not in MANAGED),
    )


def rebalance_capital(tag, states, caps):
    capital, = (s for s in states if s.capital)
    centres = [s for s in states if s is not capital and urban_layout(s, s.planned)]
    if not centres:
        return None
    for state in [capital, *centres]:
        state.assigned_slots = state.slots
    starting_rank = capital_rank(capital)
    opening_centre_rank = tuple(map(max, zip(*(capital_rank(s) for s in centres))))
    moves = defaultdict(Counter)

    def move(source, buildings):
        source.planned.subtract(buildings)
        capital.planned.update(buildings)
        moves[source.id].update(buildings)

    def movable(source, buildings, keep_centre=True):
        return (capital.used + sum(buildings.values()) <= capital.slots - 4
                and all(source.planned[key] >= count and capital.planned[key] + count <= caps[key]
                        for key, count in buildings.items())
                and (NAV not in buildings or capital.coastal)
                and (not keep_centre or urban_layout(source, source.planned - buildings)))

    def strongest_centres():
        return tuple(map(max, zip(*(capital_rank(source) for source in centres))))

    ranked = sorted(centres, key=lambda s: (s.core, capital_rank(s), s.order), reverse=True)
    if capital.tier >= 3 and capital.stock['infrastructure'] > 0 and not any(capital.planned[k] for k in SPECIAL_KEYS):
        for source in ranked:
            site = next((key for key in URBAN_SPECIAL if source.planned[key]), None)
            if not site:
                continue
            support = 'APDC_' + CATALOGUE[site].boosts
            buildings = Counter({site: 1})
            if capital.planned[support] < 2:
                buildings[support] = 2 - capital.planned[support]
            if not any(capital.planned[key] for key in GRIDS):
                source_grid = next(key for key in GRIDS if source.planned[key])
                buildings[source_grid] = 1
            if movable(source, buildings):
                move(source, buildings)
                break
    if not any(capital.planned[key] for key in GRIDS):
        for source in ranked:
            key = next((key for key in GRIDS if source.planned[key]), None)
            if key and not any(source.planned[k] for k in SPECIAL_KEYS) and movable(source, Counter({key: 1})):
                move(source, Counter({key: 1}))
                break

    def service_choices(keep_centre=True):
        for source in centres:
            supported = {'APDC_' + CATALOGUE[key].boosts for key in URBAN_SPECIAL if source.planned[key]}
            for key in SERVICES:
                if source.planned[key] > (2 if key in supported else 0) and movable(
                        source, Counter({key: 1}), keep_centre):
                    yield source, key

    while not all(c > peak for c, peak in zip(capital_rank(capital), strongest_centres())):
        choices = list(service_choices())
        if not choices and capital_rank(capital)[0] <= strongest_centres()[0]:
            choices = list(service_choices(keep_centre=False))
            if not choices:
                choices = [(source, key) for source in centres for key in (*FACTORIES, *PRIVATE.values(), FOOD)
                           if movable(source, Counter({key: 1}))]
            if not choices:
                choices = [(source, key) for source in states if source is not capital
                           and not any(source.planned[k] for k in SPECIAL_KEYS)
                           for key in (CIV, PRIVATE[CIV])
                           if movable(source, Counter({key: 1}), keep_centre=False)]
            if not choices:
                raise ValueError(f'{tag}: insufficient transferable city buildings or spare capital slots')
        if not choices:
            break
        source, key = max(choices, key=lambda choice: (
            -sum(moves[choice[0].id].values()), choice[0].core, -capital.planned[choice[1]],
            capital_rank(choice[0]), choice[0].planned[choice[1]], choice[0].order))
        move(source, Counter({key: 1}))
    reclassified = []
    for state in centres:
        if not urban_layout(state, state.planned):
            state.role = 'industrial'
            reclassified.append(state.id)
    return {'state': capital.id, 'centres': sorted(s.id for s in centres),
            'opening_rank': starting_rank, 'initial_centre_max': opening_centre_rank,
            'final_rank': capital_rank(capital), 'final_centre_max': strongest_centres(),
            'free_slots': capital.slots - capital.used,
            'reclassified_centres': sorted(reclassified),
            'transfers': {sid: dict(buildings) for sid, buildings in sorted(moves.items()) if buildings}}


def extend_administration(states, profile, caps):
    capital, = (state for state in states if state.capital)
    for building in SPECIAL_KEYS:
        if building != GOVERNMENT and capital.planned[building]:
            capital.planned[GOVERNMENT] = 1
            capital.planned[building] = 0
    cities = [state for state in states if state.core and state.band in ('white', 'green')
              and (state.capital or urban_layout(state, state.planned))]
    if capital.planned[GOVERNMENT] and capital not in cities:
        cities.append(capital)
    society, science, _, _, education, medical = profile
    readiness = (2 * society + science + education + medical) / 5
    offices = sum(state.planned[OFFICE] for state in states)
    target = round(offices * max(0, min(.67, (readiness - 29) / 80)))
    if readiness >= 48 and sum(state.planned[OFFICE] for state in cities):
        target = max(target, 1)

    def room(state):
        used_limit = state.cap - (4 if state.capital else 3)
        if not state.capital:
            used_limit = min(used_limit, capital.used - 1)
        return max(0, min(caps[ADMINISTRATION] - state.planned[ADMINISTRATION], used_limit - state.used))

    # Existing capital specialists keep their plot, grid and slot. Strong
    # administrative centres use a few hubs before spreading into other cities.
    if capital.planned[GOVERNMENT]:
        support = 2 + int(readiness >= 59) + int(readiness >= 74)
        capital.planned[ADMINISTRATION] += max(0, min(room(capital), support - capital.planned[ADMINISTRATION]))
    while sum(state.planned[ADMINISTRATION] for state in states) < target:
        sites = [state for state in cities if room(state) and (state.planned[OFFICE] or state.planned[GOVERNMENT])]
        if not sites:
            break
        site = max(sites, key=lambda state: (
            state.planned[GOVERNMENT] and state.planned[ADMINISTRATION] < 4,
            state.planned[OFFICE] - state.planned[ADMINISTRATION] * 2,
            state.capital, state.order,
        ))
        site.planned[ADMINISTRATION] += 1

    # A second government building is warranted in a large, already served
    # city with sufficient administrative infrastructure to use its bonus.
    specialist_sites = sum(bool(any(state.planned[key] for key in SPECIAL_KEYS)) for state in states)
    extra = max(0, specialist_sites // 8 - sum(state.planned[GOVERNMENT] for state in cities if not state.capital))
    candidates = [state for state in cities if not state.capital and readiness >= 62
                  and state.planned['APDC_special_economic_zone'] and state.planned[ADMINISTRATION] >= 2]
    for state in sorted(candidates, key=lambda site: (site.planned[ADMINISTRATION], site.order), reverse=True)[:extra]:
        state.planned['APDC_special_economic_zone'] = 0
        state.planned[GOVERNMENT] = 1
        state.planned[ADMINISTRATION] += min(room(state), 2)

    for state in states:
        if state.planned[ADMINISTRATION]:
            margin = 4 if state.capital else 3
            state.assigned_slots = max(state.slots, state.used + margin)
    centres = [state for state in states if not state.capital and urban_layout(state, state.planned)]
    assert all(state.used < capital.used for state in centres), capital.id
    return {
        'capital': capital.id, 'readiness': round(readiness, 2), 'office_parks': offices,
        'administrative_target': target, 'administrative_hubs': sum(state.planned[ADMINISTRATION] for state in states),
        'government_buildings': sorted(state.id for state in states if state.planned[GOVERNMENT]),
        'capital_slots_free': capital.slots - capital.used,
        'daily_political_power_at_full_efficiency': round(sum(
            state.planned[ADMINISTRATION] * POLITICAL_POWER_PER_HUB
            * (1.25 if state.planned[GOVERNMENT] else 1) for state in states), 4),
    }


def plan_country(tag, states, profile, caps, rate):
    states.sort(key=lambda state: state.order, reverse=True)
    roles(states)
    totals, specialist, network, towers = targets(tag, states, profile)
    install_specialists(tag, states, specialist, totals, caps)
    for key, target in totals.items():
        put_levels(states, key, target, caps)
    complete_specialization(states, caps)
    served = sum(any(state.planned[key] for key in GRIDS) for state in states)
    grid_sites = sorted(states, key=lambda state: (state.core, state.band != 'yellow',
                        sum(state.planned[key] for key in FACTORIES + SERVICES), state.order), reverse=True)
    for state in grid_sites:
        if served >= network:
            break
        if state.tier < 2 or not state.population or state.used + 1 >= state.cap or any(state.planned[key] for key in GRIDS):
            continue
        state.planned[grid(state)] = 1
        served += 1
    polluted = sorted((state for state in states if state.pollution > 0 and state.band not in ('red', 'black')),
                      key=lambda state: (state.pollution * state.tier, state.order), reverse=True)
    for state in polluted[:towers]:
        state.planned[TOWER] = min(3, 1 + int(state.pollution >= 12.5) + int(state.pollution >= 27.5))
    split_factories(states, rate)
    capital_report = rebalance_capital(tag, states, caps)
    return totals, capital_report


def render(state):
    text = state.text
    eol = '\r\n' if '\r\n' in text else '\n'
    edits = []
    if state.slots != state.original_slots:
        slot = state.history.get('add_extra_state_shared_building_slots')
        if slot:
            edits.append((slot.value_start, slot.value_end, str(state.slots)))
        else:
            offset = state.history.value_start + 1
            edits.append((offset, offset, eol + f'\t\tadd_extra_state_shared_building_slots = {state.slots}'))
    previous = scalar_buildings(state.buildings) if state.buildings else {}
    expected = {key: level for key, level in state.planned.items() if level}
    for key in previous.keys() & MANAGED:
        entry = previous[key]
        if key in expected:
            if int(entry.value) != expected[key]:
                edits.append((entry.value_start, entry.value_end, str(expected[key])))
        else:
            line_start = text.rfind('\n', 0, entry.start) + 1
            line_end = text.find('\n', entry.end)
            if not text[line_start:entry.start].strip() and not text[entry.end:line_end].strip():
                edits.append((line_start, line_end + 1, ''))
            else:
                edits.append((entry.start, entry.end, ''))
    missing = sorted(expected.keys() - previous.keys(), key=lambda key: (key not in GRIDS, key))
    rows = eol.join(f'\t\t\t{key} = {expected[key]}' for key in missing)
    if missing and state.buildings:
        offset = state.buildings.value_start + 1
        edits.append((offset, offset, eol + rows))
    elif missing:
        offset = state.history.value_start + 1
        edits.append((offset, offset, eol + '\t\tbuildings = {' + eol + rows + eol + '\t\t}'))
    return patches(text, edits)


def audit(state, text, caps):
    history = parse(text)[0].get('history')
    building_block = history.get('buildings')
    stock = Counter({key: int(node.value) for key, node in scalar_buildings(building_block).items()}) if building_block else Counter()
    assert all(stock[key] == state.planned[key] for key in MANAGED), state.id
    assert all(stock[key] == state.stock[key] for key in state.stock.keys() - MANAGED), state.id
    assert state.used <= state.slots <= state.cap, (state.id, state.used, state.slots)
    assert sum(stock[key] for key in GRIDS) <= 1, state.id
    special = sum(stock[key] for key in SPECIAL_KEYS)
    assert special <= 1 and (not special or any(stock[key] for key in GRIDS)), state.id
    assert not stock[NAV] or state.coastal, state.id
    assert all(stock[key] <= caps[key] for key in MANAGED), state.id


def protected_state(text):
    history = parse(text)[0].get('history')
    edits = [(entry.start, entry.end, '') for entry in history.children
             if entry.key == 'add_extra_state_shared_building_slots']
    buildings = history.get('buildings')
    if buildings:
        managed = scalar_buildings(buildings).keys() & MANAGED
        if all(entry.key in managed and entry.value is not None for entry in buildings.children):
            edits.append((buildings.start, buildings.end, ''))
        else:
            edits.extend((entry.start, entry.end, '') for entry in buildings.children
                         if entry.key in managed and entry.value is not None)
    return [(node.key, node.value, node.op) for node in walk(parse(patches(text, edits)))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', required=True, type=Path)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--backup', type=Path)
    parser.add_argument('--baseline', type=Path, help='Use the pre-assignment state archive for a revised layout')
    parser.add_argument('--opening-stock', type=Path, help='Extend the current building stock using the preceding opening assignment roles')
    args = parser.parse_args()
    if args.apply and not args.backup:
        parser.error('--apply requires --backup')
    definitions_by_key = definitions()
    caps = {key: int(definitions_by_key[key].get('level_cap').val('state_max')) for key in MANAGED}
    # The scenario loader clamps native factory levels before technologies initialize.
    for key in FACTORIES:
        caps[key] = min(caps[key], 15)
    capitals, modes, overlords = country_rules()
    baseline = {}
    if args.baseline:
        with ZipFile(args.baseline) as archive:
            baseline = {name: archive.read(name) for name in archive.namelist()}
    countries = read_states(definitions_by_key, capitals, baseline)
    prior = json.loads(args.opening_stock.read_text('utf-8')) if args.opening_stock else None
    profiles = load_json('tools/economy/opening_progress.json')['countries']
    assert countries.keys() == profiles.keys() | {'ZZZ'}
    assert ANCHORS.keys() <= profiles.keys()
    edits, states, summaries, capitals_report = {}, {}, {}, {}
    for tag, owned in sorted(countries.items()):
        if tag == 'ZZZ':
            continue  # Preserve the existing reclaimable ruins.
        rate, policy = private_rate(tag, modes, overlords)
        if prior:
            for state in owned:
                previous = prior['states'][str(state.id)]
                assert previous['country'] == tag
                state.role = previous['role']
                state.planned = Counter({key: state.stock[key] for key in MANAGED if state.stock[key]})
                state.assigned_slots = state.original_slots
            targets_by_type, capital_report = {}, prior['capital_redistributions'].get(tag)
        else:
            targets_by_type, capital_report = plan_country(tag, owned, profiles[tag], caps, rate)
        administration = extend_administration(owned, profiles[tag], caps)
        if capital_report:
            capitals_report[tag] = capital_report
        combined = Counter()
        for state in owned:
            revised = render(state)
            audit(state, revised, caps)
            current = state.path.read_bytes().decode('utf-8')
            assert protected_state(revised) == protected_state(current), state.path
            if revised != current:
                edits[state.path] = revised.encode('utf-8')
            combined.update(state.planned)
            states[state.id] = {'country': tag, 'role': state.role, 'category': state.category,
                                'previous_slots': state.original_slots, 'slots': state.slots,
                                'buildings': {key: count for key, count in sorted(state.planned.items()) if count}}
        unmet = {key: target - combined[key] - combined[PRIVATE[key]] if key in PRIVATE else target - combined[key]
                 for key, target in targets_by_type.items()}
        summaries[tag] = {'states': len(owned), 'economic_system': modes[tag], 'private_percent': rate,
                          'policy_country': policy, 'buildings': {key: count for key, count in sorted(combined.items()) if count},
                          'slot_increase': sum(state.slots - state.original_slots for state in owned),
                          'unmet_building_target': (prior['countries'][tag]['unmet_building_target'] if prior else
                                                    {key: level for key, level in unmet.items() if level > 0}),
                          'administration': administration}
    payload = {'countries': summaries, 'states': dict(sorted(states.items())),
               'capital_redistributions': capitals_report,
               'preserved_uninhabited_states': sorted(state.id for state in countries['ZZZ']),
               'edited_from_baseline': sum(render(state) != state.text for owned in countries.values()
                                           for state in owned if state.id in states)}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if args.apply:
        args.backup.mkdir(parents=True, exist_ok=True)
        with ZipFile(args.backup / 'states-before.zip', 'x', compression=ZIP_DEFLATED) as archive:
            for path in edits:
                archive.write(path, path.relative_to(ROOT).as_posix())
        for path, revised in edits.items():
            path.write_bytes(revised)
    print(f'{len(summaries)} countries, {len(states)} planned states, {len(edits)} state files to update')


if __name__ == '__main__':
    main()
