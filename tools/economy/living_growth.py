"""Population-scaled welfare settlement and its display-only sources."""
from decimal import Decimal
import re

from common import block, cond, setv
from economy_progress import PROGRESS_SCALE, scale_rate
from number_format import UNITS, compare, normalize

TRACKS = {'food': '温饱水平', 'education': '教育水平', 'medical': '医疗水平'}
P = 'APDC_eco_'
POPULATION = 'APDCEconomyLivingPopulation'
POPULATION_TEXT = f'（§Y[{POPULATION}]§!）'
SCALE = P + 'living_population_scale'
BASE = P + 'living_population_base'
SHORTAGE = P + 'living_food_shortage'
REFRESH = P + 'update_living_growth = yes\n'
ENSURE = P + 'ensure_living_population = yes\n'
REFERENCE_POPULATION_M = 100


def rate_id(amount):
    value = Decimal(str(amount))
    return ('Gain' if value > 0 else 'Loss') + str(round(abs(value) * 100000))


def coefficients(data):
    modifiers = {P + track + '_weekly' for track in TRACKS}
    return sorted({Decimal(str(value)) for group in data.values() for entry in group['entries']
                   for key, value in entry['custom'].items() if key in modifiers and value})


def rate_field(amount):
    return P + 'living_rate_' + rate_id(amount).lower()


def rate_line(track, field, positive):
    colour = 'G' if positive else 'R'
    sign = '+' if positive else ''
    return f'每周人口{TRACKS[track]}{POPULATION_TEXT}：§{colour}{sign}[?{field}|2]§!\\n'


def dynamic_source_line(track, source, field, positive):
    return f'{source}\\n  {rate_line(track, field, positive)}'


def replace_fixed_tooltip_rates(text):
    indexed = {label: track for track, label in TRACKS.items()}
    # An optional row owns its trailing newline so hiding it never leaves an
    # empty effect label or an empty row between visible effects.
    pattern = r'每周(温饱水平|教育水平|医疗水平)增长：§[GR]([+-]?\d+(?:\.\d+)?)§!(?:\\n|$)'
    return re.sub(pattern, lambda m: f'[APDCEconomyLiving{indexed[m[1]].title()}{rate_id(m[2])}]', text)


def tooltip_definitions(data, loc, defined):
    number, unit = (P + 'living_population_display' + tail for tail in ('', '_unit'))
    rows = []
    for index, suffix in enumerate(UNITS):
        key = f'APDC_ECO_LIVING_POPULATION_{index}'
        loc[key] = f'[?{number}|2]{suffix}'
        rows.append((compare(number, '>', 0) + ' ' + compare(unit, '=', index), key))
    empty = 'APDC_ECO_EMPTY'
    script = defined(POPULATION, rows, empty)
    base_key = 'APDC_ECO_LIVING_BASE_OCCUPANCY'
    loc[base_key] = f'基础人口占用{POPULATION_TEXT}：§R-[?{BASE}|2]§!\\n'
    script += defined('APDCEconomyLivingBaseOccupancy', [(compare(BASE, '>', 0), base_key)], empty)
    amounts = coefficients(data)
    for track in TRACKS:
        for amount in amounts:
            identifier = rate_id(amount)
            field = rate_field(amount)
            key = f'APDC_ECO_LIVING_{track.upper()}_{identifier.upper()}'
            loc[key] = rate_line(track, field, amount > 0)
            script += defined('APDCEconomyLiving' + track.title() + identifier,
                              [(compare(field, '>' if amount > 0 else '<', 0), key)], empty)
    return script


def runtime(data):
    def multiply(variable, operand):
        return f'multiply_variable = {{ {P}{variable} = {operand} }}\n'

    body = setv('living_population_reference_m', REFERENCE_POPULATION_M)
    body += setv('living_cached_population', P + 'population_m')
    body += setv('living_population_scale', P + 'population_m')
    body += multiply('living_population_scale', Decimal(1) / REFERENCE_POPULATION_M)
    body += setv('living_population_base', SCALE) + multiply('living_population_base', scale_rate('0.05'))
    body += setv('living_population_display', P + 'population_m') + setv('living_population_display_unit', 2)
    body += normalize(P + 'living_population_display', P + 'living_population_display_unit')
    for amount in coefficients(data):
        variable = 'living_rate_' + rate_id(amount).lower()
        body += setv(variable, SCALE) + multiply(variable, scale_rate(amount))
    changed = ('OR = { NOT = { has_variable = ' + P + 'living_cached_population } '
               'NOT = { ' + compare(P+'living_cached_population', '=', P+'population_m') + ' } '
               'NOT = { ' + compare(P+'living_population_reference_m', '=', REFERENCE_POPULATION_M) + ' } }')
    result = block(P+'ensure_living_population', cond(changed, body))

    # The supply snapshot stores the shortage penalty in its original units.
    # Convert that input before applying the live population ratio.
    body = ENSURE + setv('living_food_shortage', P + 'food_penalty')
    body += multiply('living_food_shortage', PROGRESS_SCALE) + multiply('living_food_shortage', SCALE)
    for track in TRACKS:
        change = track + '_change'
        body += setv(change, 'modifier@' + P + track + '_weekly') + multiply(change, SCALE)
        if track == 'food':
            body += f'add_to_variable = {{ {P}{change} = {SHORTAGE} }}\n'
        body += f'subtract_from_variable = {{ {P}{change} = {BASE} }}\n'
        body += f'add_to_variable = {{ {P}{change} = {P}{track}_building_gain }}\n'
    result += block(P+'update_living_growth', body)
    return '# Population is measured in millions. Welfare effects add progress points.\n' + result
