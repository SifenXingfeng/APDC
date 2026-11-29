"""Shared economic-law requirements and calendar-month cooldowns."""
import re
from common import GAME, block, calc, check, cond, setv, effective_files, parse, patches, write


P = 'APDC_eco_'
CENTRAL_PLANNING = 'has_idea = APDC_economic_system_central_planning_idea'
PLANNED_DISTRIBUTION = 'has_idea = APDC_eco_distribution_5'
MONTH_STARTS = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
MONTH_LENGTHS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
NATIVE_GROUPS = ('mobilization_laws', 'trade_laws', 'economy')


def requirements(group, level):
    """Each condition supplies both the eligibility check and its tooltip line."""
    if group != 'distribution':
        return ()
    if level == 5:
        return ((CENTRAL_PLANNING, '经济体制为§Y中央计划经济§!'),)
    return (('NOT = { ' + CENTRAL_PLANNING + ' }', '经济体制不为§Y中央计划经济§!'),)


def cooldown_ready(group):
    date = P + 'law_' + group + '_next_date'
    return ('OR = { NOT = { has_variable = ' + date + ' } '
            'NOT = { check_variable = { global.date < ' + date + ' } } }')


def eligible(group, level):
    return ' '.join((check('cash_m', '>=', 0), cooldown_ready(group),
                     *(condition for condition, _ in requirements(group, level))))


def start_cooldown(group):
    body = P + 'calculate_law_cooldown = yes\n'
    for field in ('next_date', 'year', 'month', 'day'):
        body += setv('law_' + group + '_' + field, P + 'law_calendar_' + field)
    return body


def calendar_effect():
    # Use the native 365-day packed calendar already verified by parliament.
    # One native hour is 0.00001, and the year epoch has a 5000-year offset.
    stem = 'law_calendar_'
    body = calc(stem + 'encoded_year', 'global.date', ('divide', 0.0876), ('round', 'down'))
    body += calc(stem + 'year_start', P + stem + 'encoded_year', ('multiply', 0.0876))
    body += calc(stem + 'day_of_year', 'global.date', ('subtract', P + stem + 'year_start'),
                 ('divide', 0.00024), ('round', 'down'))
    body += calc(stem + 'time', P + stem + 'day_of_year', ('multiply', -0.00024),
                 ('subtract', P + stem + 'year_start'), ('add', 'global.date'))
    for month, start in enumerate(MONTH_STARTS, 1):
        body += cond(check(stem + 'day_of_year', '>=', start),
                     setv(stem + 'month', month)
                     + calc(stem + 'day', P + stem + 'day_of_year', ('subtract', start), ('add', 1)))
    body += calc(stem + 'month', P + stem + 'month', ('add', 6))
    body += cond(check(stem + 'month', '>', 12),
                 calc(stem + 'month', P + stem + 'month', ('subtract', 12))
                 + calc(stem + 'encoded_year', P + stem + 'encoded_year', ('add', 1)))
    for month, (start, length) in enumerate(zip(MONTH_STARTS, MONTH_LENGTHS), 1):
        body += cond(check(stem + 'month', '=', month),
                     setv(stem + 'month_start', start)
                     + calc(stem + 'day', P + stem + 'day', ('min', length)))
    body += calc(stem + 'next_date', P + stem + 'month_start', ('add', P + stem + 'day'),
                 ('subtract', 1), ('multiply', 0.00024), ('add', P + stem + 'time'),
                 ('add', '{ value = ' + P + stem + 'encoded_year multiply = 0.0876 }'))
    body += calc(stem + 'year', P + stem + 'encoded_year', ('subtract', 5000))
    return block(P + 'calculate_law_cooldown', body)


def native_law_files():
    for file in effective_files('common/ideas'):
        text = file.read_text('utf-8-sig')
        if not re.search(r'\b(?:mobilization_laws|trade_laws|economy)\s*=\s*\{', text):
            continue
        groups = [group for top in parse(text) if top.key == 'ideas'
                  for group in top.children if group.key in NATIVE_GROUPS]
        if groups:
            yield file, text, groups


def install_native_cooldowns():
    """Extend native law entry points while retaining their existing scripts."""
    for file, text, groups in native_law_files():
        edits = []
        def append_block(node, addition):
            closing = node.value_end - 1
            line_start = text.rfind('\n', node.value_start, closing) + 1
            if text[line_start:closing].strip():
                return closing, closing, '\n' + addition
            return line_start, line_start, addition
        for category in groups:
            group = 'native_' + category.key
            for idea in category.children:
                if idea.value is not None:
                    continue
                ready = 'OR = { has_idea = ' + idea.key + ' ' + cooldown_ready(group) + ' }'
                hook = cond('has_country_flag = APDC_eco_initialized', start_cooldown(group))
                tooltip = 'APDC_ECO_NATIVE_' + idea.key + '_COOLDOWN'
                additions = (
                    ('available', block('hidden_trigger', ready), P + 'law_' + group + '_next_date'),
                    ('on_add', hook, P + 'law_' + group + '_next_date'),
                    ('modifier', 'custom_modifier_tooltip = ' + tooltip + '\n', tooltip),
                )
                tail = ''
                for key, addition, marker in additions:
                    nodes = [node for node in idea.children if node.key == key]
                    if not nodes:
                        tail += block(key, addition)
                    for node in nodes:
                        if marker not in text[node.start:node.end]:
                            edits.append(append_block(node, addition))
                if tail:
                    edits.append(append_block(idea, tail))
        if edits:
            # All effective native law files currently have project overrides.
            # Match by filename when retaining those overrides.
            write('common/ideas/' + file.name, patches(text, edits))


def cooldown_date(group, loc, defined):
    name = 'APDCEconomyLaw' + group.title().replace('_', '') + 'Cooldown'
    script = ''
    for field, maximum in (('month', 12), ('day', 31)):
        rows = []
        for value in range(1, maximum + 1):
            key = f'APDC_ECO_DATE_{value:02}'
            loc[key] = f'{value:02}'
            rows.append((check('law_' + group + '_' + field, '=', value), key))
        script += defined(name + field.title(), rows, 'APDC_ECO_EMPTY')
    date = ('[?' + P + 'law_' + group + '_year|0].[' + name + 'Month].[' + name + 'Day]')
    return script, name, date


def add_native_tooltips(loc, defined):
    script = ''
    dates = {}
    for _, _, groups in native_law_files():
        for category in groups:
            group = 'native_' + category.key
            if group not in dates:
                date_script, _, dates[group] = cooldown_date(group, loc, defined)
                script += date_script
            for idea in category.children:
                if idea.value is not None:
                    continue
                name = 'APDCEconomyNativeLaw' + idea.key.title().replace('_', '') + 'Cooldown'
                key = 'APDC_ECO_NATIVE_' + idea.key + '_COOLDOWN'
                loc[key] = '[' + name + ']'
                loc[key + '_BLOCKED'] = '\\n\\n£trigger_no §Y' + dates[group] + '§!后可再次变更'
                blocked = ('NOT = { has_idea = ' + idea.key + ' } NOT = { ' + cooldown_ready(group) + ' }')
                script += defined(name, [(blocked, key + '_BLOCKED')], 'APDC_ECO_EMPTY')
    return script


def add_tooltips(loc, defined, descriptions):
    """Keep conditions in normal tooltips and summaries in delayed tooltips."""
    from build_data import LAWS
    script = add_native_tooltips(loc, defined)
    # Reuse the actual installed native cost caption/icon/punctuation. These
    # custom selectors charge the fixed 150 PP used by change_law. Match the
    # native idea controller's affordability colours in both tooltip and row;
    # a standalone |-0 numeric-format probe does not emulate that controller.
    native = (GAME / 'localisation/simp_chinese/politics_l_simp_chinese.yml').read_text('utf-8-sig')
    cost = re.search(r'^\s*IDEA_COST_POLITICAL_POWER:\d*\s*"([^"]+)"', native, re.M)[1]
    assert '$VALUE|-0$' in cost
    loc['APDC_ECO_TOOLTIP_COST_ENOUGH'] = '§Y150§!'
    loc['APDC_ECO_TOOLTIP_COST_SHORT'] = '§R150§!'
    script += defined('APDCEconomyLawTooltipCostValue',
                      [('NOT = { has_political_power < 150 }', 'APDC_ECO_TOOLTIP_COST_ENOUGH')],
                      'APDC_ECO_TOOLTIP_COST_SHORT')
    line = cost.replace('$VALUE|-0$', '[APDCEconomyLawTooltipCostValue]')
    loc['APDC_ECO_TOOLTIP_COST_LINE'] = '\\n' + line
    loc['APDC_ECO_TOOLTIP_COST_SECTION'] = '\\n\\n' + line
    for group, *_ in LAWS:
        date_script, date_name, date = cooldown_date(group, loc, defined)
        script += date_script
        for level in range(1, 6):
            law = f'{group}_{level}'
            base = descriptions[P + law + '_ui_tip']
            condition_texts = []
            for number, (condition, text) in enumerate(requirements(group, level), 1):
                name = 'APDCEconomyLawRequirement' + law.title().replace('_', '') + str(number)
                good = f'APDC_ECO_REQUIREMENT_{law}_{number}_YES'
                bad = f'APDC_ECO_REQUIREMENT_{law}_{number}_NO'
                loc[good] = '£trigger_yes ' + text
                loc[bad] = '£trigger_no ' + text
                script += defined(name, [(condition, good)], bad)
                condition_texts.append('[' + name + ']')
            if condition_texts:
                base += '\\n\\n' + '\\n'.join(condition_texts)
            cooldown_name = date_name + str(level)
            cooldown_key = f'APDC_ECO_LAW_{law}_COOLDOWN'
            separator = '\\n' if condition_texts else '\\n\\n'
            loc[cooldown_key] = separator + '£trigger_no §Y' + date + '§!后可再次变更'
            blocked = ('NOT = { has_idea = ' + P + law + ' } NOT = { ' + cooldown_ready(group) + ' }')
            script += defined(cooldown_name, [(blocked, cooldown_key)], 'APDC_ECO_EMPTY')
            cost_name = 'APDCEconomyLaw' + law.title().replace('_', '') + 'TooltipCost'
            cost_rows = [('has_idea = ' + P + law, 'APDC_ECO_EMPTY')]
            if condition_texts:
                cost_default = 'APDC_ECO_TOOLTIP_COST_LINE'
            else:
                cost_rows.append(('NOT = { ' + cooldown_ready(group) + ' }', 'APDC_ECO_TOOLTIP_COST_LINE'))
                cost_default = 'APDC_ECO_TOOLTIP_COST_SECTION'
            script += defined(cost_name, cost_rows, cost_default)
            loc[f'APDC_ECO_LAW_{law}_TIP'] = base + '[' + cooldown_name + '][' + cost_name + ']'
    return script
