"""Maintain the approved native law conditions and document summaries only."""
import argparse
import json
import re

from common import ROOT, block, parse, patches, walk, write
from law_rules import cooldown_ready
from native_law_art import KEEP

EXTRA_GOVERNMENTS = ('authoritarianism', 'dictatorship', 'fundamentalism')
GOVERNMENT_ORDER = ('communism', 'authoritarianism', 'dictatorship', 'fascism', 'fundamentalism')
CIVIL_GOVERNMENTS = ('socialism', 'social_democracy', 'liberalism', 'conservatism')
TRADE_MODIFIERS = {
    'uncontrolled_exports': {
        'production_speed_buildings_factor': -0.1, 'research_speed_factor': -0.05,
        'industrial_capacity_factory': -0.1, 'industrial_capacity_dockyard': -0.1,
        'min_export': 0, 'lend_lease_tension': 1, 'cic_construction_boost': -0.2,
        'agency_upgrade_time': 0.25, 'APDC_eco_population_factor': 0.2,
    },
    'autarkic_economy_improved': {
        'production_speed_buildings_factor': 0.05, 'research_speed_factor': 0.01,
        'industrial_capacity_factory': 0.05, 'industrial_capacity_dockyard': 0.05,
        'min_export': 0, 'lend_lease_tension': 0.4, 'cic_construction_boost': -0.1,
    },
}
REQUIREMENTS = {
    'undisturbed_isolation': '',
    'isolation': 'has_war_support > 0.15',
    'civilian_economy': 'has_war_support > 0.25',
    'low_economic_mobilisation': 'has_war_support > 0.5\nthreat > 0.25',
    'partial_economic_mobilisation': 'has_war_support > 0.5\nthreat > 0.5',
    'uncontrolled_exports': 'custom_trigger_tooltip = { tooltip = APDC_NATIVE_LAW_FULL_BLOCKADE APDC_is_fully_blockaded = yes }',
    'autarkic_economy_improved': ('custom_trigger_tooltip = { tooltip = APDC_NATIVE_LAW_FULL_BLOCKADE APDC_is_fully_blockaded = yes }\n'
                                'custom_trigger_tooltip = { tooltip = APDC_NATIVE_LAW_GOODS_SUFFICIENT APDC_consumer_goods_sufficient = yes }'),
}


def eligibility(idea_id, group):
    ready = 'OR = { has_idea = ' + idea_id + ' ' + cooldown_ready('native_' + group) + ' }'
    return '{\n' + REQUIREMENTS[idea_id] + '\nhidden_trigger = { ' + ready + ' }\n}'


def modify_availability(text, idea_id):
    nodes = parse(text)
    edits = []
    if idea_id in ('war_economy', 'tot_economic_mobilisation'):
        support = next(n for n in nodes if n.key == 'has_war_support')
        edits.append((support.value_start, support.value_end, '0.75' if idea_id == 'war_economy' else '0.9'))
        if idea_id == 'war_economy':
            tension = next((n for n in nodes if n.key == 'threat'), None)
            if tension:
                edits.append((tension.value_start, tension.value_end, '0.75'))
            else:
                edits.append((support.end, support.end, '\nthreat > 0.75'))
    if idea_id in ('war_economy', 'extensive_conscription', 'service_by_requirement', 'closed_economy'):
        count = 0
        for node in walk(nodes):
            governments = {n.value for n in node.children if n.key == 'has_government'}
            if node.key == 'OR' and {'fascism', 'communism'} <= governments:
                count += 1
                items = [c for c in node.children if c.key == 'has_government' and c.value in GOVERNMENT_ORDER]
                if [c.value for c in items] != list(GOVERNMENT_ORDER):
                    replacement = '\n'.join('has_government = ' + gov for gov in GOVERNMENT_ORDER)
                    edits.append((items[0].start, items[0].end, replacement))
                    edits.extend((c.start, c.end, '') for c in items[1:])
        assert count, ('Missing original ideology condition', idea_id)
    if idea_id == 'volunteer_only':
        for node in nodes:
            if node.key == 'NOT' and len(node.children) == 1 and node.val('has_idea') == 'isolation':
                edits.append((node.start, node.end, ''))
    if idea_id == 'limited_exports':
        covered = {child.start for node in walk(nodes)
                   if node.key == 'OR' and set(CIVIL_GOVERNMENTS) <=
                   {c.value for c in node.children if c.key == 'has_government'}
                   for child in node.children}
        for node in walk(nodes):
            if node.key == 'has_government' and node.value == 'liberalism' and node.start not in covered:
                replacement = 'OR = { ' + ' '.join('has_government = ' + gov for gov in CIVIL_GOVERNMENTS) + ' }'
                edits.append((node.start, node.end, replacement))
    if idea_id == 'closed_economy':
        for node in nodes:
            if node.key == 'OR' and any(c.key == 'NOT' and c.val('has_opinion_modifier') == 'MR_pact' for c in node.children):
                edits.append((node.start, node.end, ''))
    return patches(text, edits)


def update_idea(chunk, group):
    idea = parse(chunk)[0]
    idea_id = idea.key
    fields = {}
    if idea_id in REQUIREMENTS:
        fields['available'] = eligibility(idea_id, group)
    else:
        available = idea.get('available')
        if available:
            body = chunk[available.value_start + 1:available.value_end - 1]
            fields['available'] = '{' + modify_availability(body, idea_id) + '}'
    if idea_id in ('undisturbed_isolation', 'isolation', 'uncontrolled_exports', 'autarkic_economy_improved'):
        fields.update(allowed='{ always = yes }', visible='{ always = yes }',
                      allowed_to_remove='{ always = yes }', cost='150')
    if idea_id in TRADE_MODIFIERS:
        lines = [key + ' = ' + str(value) for key, value in TRADE_MODIFIERS[idea_id].items()]
        lines.append('custom_modifier_tooltip = APDC_ECO_NATIVE_' + idea_id + '_COOLDOWN')
        lines.append('custom_modifier_tooltip = APDC_NATIVE_TRADE_RESTRICTION_RULES')
        fields['modifier'] = '{\n' + '\n'.join(lines) + '\n}'
    edits = []
    tail = ''
    for key, value in fields.items():
        old = idea.get(key)
        if old:
            edits.append((old.value_start, old.value_end, value))
        else:
            tail += '\n' + key + ' = ' + value + '\n'
    if tail:
        edits.append((idea.value_end - 1, idea.value_end - 1, tail))
    if idea_id in TRADE_MODIFIERS:
        # The native flag is owned by a hidden carrier; render both restrictions
        # together in the effects area, without a second native rules heading.
        rules = idea.get('rule')
        if rules and rules.get('can_access_market'):
            old = rules.get('can_access_market')
            edits.append((rules.start, rules.end, '') if len(rules.children) == 1
                         else (old.start, old.end, ''))
    if group == 'trade_laws':
        # Deferred sync observes the final law after add/remove callbacks.
        # The incoming law updates the market rule synchronously. A restricted
        # law's on_remove block would create a native removal heading.
        callback = idea.get('on_add')
        market_gate = 'APDC_native_trade_market_gate_' + ('enable' if idea_id in TRADE_MODIFIERS else 'disable')
        calls = ('APDC_resource_blockade_request_sync', market_gate)
        if callback:
            missing = ''.join(key + ' = yes\n' for key in calls if not callback.get(key))
            if missing:
                edits.append((callback.value_end - 1, callback.value_end - 1, '\n' + missing))
        else:
            edits.append((idea.value_end - 1, idea.value_end - 1,
                          '\non_add = { ' + ' '.join(key + ' = yes' for key in calls) + ' }\n'))
        if idea_id in TRADE_MODIFIERS:
            if callback:
                for node in callback.children:
                    if node.key == 'custom_effect_tooltip' and node.value == 'APDC_NATIVE_RULE_NO_RESOURCE_IMPORT':
                        edits.append((node.start, node.end, ''))
            remove_hook = 'APDC_native_trade_market_gate_remove_' + idea_id
            removal = idea.get('on_remove')
            if removal and ('international_city' in chunk[removal.start:removal.end]
                            or [node.key for node in removal.children] == [remove_hook]):
                edits.append((removal.start, removal.end, ''))
    if idea_id in ('undisturbed_isolation', 'isolation'):
        coefficient = idea.get('modifier').get('APDC_eco_population_base')
        edits.append((coefficient.value_start, coefficient.value_end,
                      '1.40' if idea_id == 'undisturbed_isolation' else '1.15'))
    return patches(chunk, edits)


def apply():
    for name in ('_economic.txt', '_manpower.txt'):
        path = ROOT / 'common/ideas' / name
        text = path.read_text('utf-8-sig')
        edits = []
        for group in parse(text)[0].children:
            for idea in group.children:
                if idea.key in KEEP:
                    chunk = text[idea.start:idea.end]
                    edits.append((idea.start, idea.end, update_idea(chunk, group.key)))
        text = patches(text, edits)
        if name == '_economic.txt':
            trade = parse(text)[0].get('trade_laws')
            order = [n.key for n in trade.children if n.key in KEEP]
            desired = ['free_trade', 'export_focus', 'limited_exports', 'closed_economy',
                       'uncontrolled_exports', 'autarkic_economy_improved']
            if order != desired:
                moved = [trade.get(key) for key in desired[-2:]]
                tail = '\n' + '\n'.join(text[n.start:n.end] for n in moved) + '\n'
                text = patches(text, [(n.start, n.end, '') for n in moved]
                               + [(trade.value_end - 1, trade.value_end - 1, tail)])
        write(path.relative_to(ROOT), text)

    write('common/scripted_triggers/APDC_native_laws.txt',
          '# Future blockade content sets/clears the country flag APDC_fully_blockaded.\n'
          'APDC_is_fully_blockaded = { has_country_flag = APDC_fully_blockaded }\n'
          'APDC_consumer_goods_sufficient = {\n'
          'has_country_flag = APDC_eco_initialized\n'
          'NOT = { check_variable = { APDC_eco_demand_m > APDC_eco_supply_m } }\n}\n'
          '# Resource blockade lifecycle enforces this predicate through native embargoes.\n'
          '# Ending the full blockade restores imports even if its old law is retained.\n'
          'APDC_can_import_strategic_resources = {\n'
          'NOT = { AND = { APDC_is_fully_blockaded = yes\n'
          'OR = { has_idea = uncontrolled_exports has_idea = autarkic_economy_improved } } }\n}\n')
    write('common/scripted_effects/APDC_native_laws.txt',
          'APDC_eco_enforce_native_economy = {\n'
          'if = { limit = { NOT = { has_war_support > 0.15 } NOT = { has_idea = undisturbed_isolation } }\n'
          'add_ideas = undisturbed_isolation\n}\n'
          'else_if = { limit = { has_war_support > 0.15 NOT = { has_war_support > 0.25 }\n'
          'NOT = { OR = { has_idea = undisturbed_isolation has_idea = isolation } } }\n'
          'add_ideas = isolation\n}\n}\n')
    backend = ROOT / 'common/scripted_effects/APDC_economy_backend.txt'
    text = backend.read_text('utf-8-sig')
    daily = next(n for n in parse(text) if n.key == 'APDC_eco_daily_country')
    if not daily.get('APDC_eco_enforce_native_economy'):
        initialize = daily.get('APDC_eco_initialize_country')
        text = patches(text, [(initialize.end, initialize.end, '\nAPDC_eco_enforce_native_economy = yes')])
        write(backend.relative_to(ROOT), text)

    summaries = json.loads((ROOT / 'tools/assets/native_laws/summaries.json').read_text('utf-8'))['summaries']
    assert set(summaries) == KEEP
    # The improved law shares the base law's name in the native controller.
    summaries = dict(summaries, autarkic_economy=summaries['autarkic_economy_improved'])
    for language in ('simp_chinese', 'english'):
        lines = ['l_' + language + ':',
                 ' APDC_NATIVE_LAW_FULL_BLOCKADE:0 "已被全面封锁"',
                 ' APDC_NATIVE_LAW_GOODS_SUFFICIENT:0 "消费品供给已满足需求"',
                 ' APDC_NATIVE_RULE_NO_RESOURCE_IMPORT:0 "£trigger_no 能购买战略资源"',
                 ' APDC_NATIVE_TRADE_RESTRICTION_RULES:0 "\\n设定规则：\\n£trigger_no 能进入国际市场（§Y傀儡国§!与§Y宗主国§!之间总是互有市场准入）\\n£trigger_no 能购买战略资源"',
                 ' APDC_native_trade_market_rule:0 "贸易法案限制"']
        for idea_id, summary in summaries.items():
            escaped = summary.replace('\\', '\\\\').replace('"', '\\"')
            lines.append(' ' + idea_id + '_desc:0 "§L' + escaped + '§!"')
        write('localisation/replace/zzzz_APDC_native_laws_l_' + language + '.yml', '\n'.join(lines) + '\n', True)
    apply_population_colours()


def apply_population_colours():
    path = ROOT / 'common/modifier_definitions/APDC_economy_modifiers.txt'
    text = path.read_text('utf-8-sig')
    field = next(n for n in parse(text) if n.key == 'APDC_eco_population_factor').get('color_type')
    write(path.relative_to(ROOT), patches(text, [(field.value_start, field.value_end, 'bad')]))
    for path in (ROOT / 'localisation').rglob('*.yml'):
        raw = path.read_bytes()
        text = raw.decode('utf-8-sig')
        def literal(match):
            colour = 'R' if float(match[2].rstrip('%')) > 0 else 'G' if float(match[2].rstrip('%')) < 0 else 'Y'
            return match[1] + colour + match[2]
        updated = re.sub(r'(生活消费品人口系数[：:]\s*§)[RGY]([+-]\d+(?:\.\d+)?%?)', literal, text)
        lines = updated.splitlines(keepends=True)
        for i, line in enumerate(lines):
            if not re.match(r'\s*APDC_ECO_SOURCE_(?:demand_|DEMAND_OTHER_)', line):
                continue
            amount = re.search(r'：§[RGY]([+-]\d+(?:\.\d+)?)', line)
            positive = '_POS:' in line or bool(amount and float(amount[1]) > 0)
            negative = '_NEG:' in line or bool(amount and float(amount[1]) < 0)
            if positive or negative:
                lines[i] = re.sub(r'(：§)[RGY]', lambda m: m[1] + ('R' if positive else 'G'), line, count=1)
        updated = ''.join(lines)
        if updated != text:
            path.write_bytes((b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b'') + updated.encode('utf-8'))


def check():
    ideas = {}
    for filename in ('_economic.txt', '_manpower.txt'):
        for group in parse((ROOT / 'common/ideas' / filename).read_text('utf-8-sig'))[0].children:
            for idea in group.children:
                if idea.key in KEEP:
                    ideas[idea.key] = idea
    for idea_id in ('undisturbed_isolation', 'isolation', 'uncontrolled_exports', 'autarkic_economy_improved'):
        assert ideas[idea_id].get('allowed').val('always') == 'yes', idea_id
        assert ideas[idea_id].get('visible').val('always') == 'yes', idea_id
    assert float(ideas['undisturbed_isolation'].get('modifier').val('APDC_eco_population_base')) == 1.4
    assert float(ideas['isolation'].get('modifier').val('APDC_eco_population_base')) == 1.15
    for idea_id, values in TRADE_MODIFIERS.items():
        actual = {n.key: float(n.value) for n in ideas[idea_id].get('modifier').children if n.key != 'custom_modifier_tooltip'}
        assert actual == values, (idea_id, actual)
        assert not ideas[idea_id].get('rule') or not ideas[idea_id].get('rule').get('can_access_market')
        assert ideas[idea_id].get('on_add').get('APDC_native_trade_market_gate_enable')
        assert not ideas[idea_id].get('on_remove')
        assert any(n.key == 'custom_modifier_tooltip' and n.value == 'APDC_NATIVE_TRADE_RESTRICTION_RULES'
                   for n in ideas[idea_id].get('modifier').children), idea_id
        assert not any(n.key == 'custom_effect_tooltip' and n.value == 'APDC_NATIVE_RULE_NO_RESOURCE_IMPORT'
                       for n in walk([ideas[idea_id]])), idea_id
    for idea_id in ('free_trade', 'export_focus', 'limited_exports', 'closed_economy'):
        assert ideas[idea_id].get('on_add').get('APDC_native_trade_market_gate_disable')
    carrier = parse((ROOT / 'common/ideas/APDC_native_trade_rules.txt').read_text('utf-8'))[0].get('hidden_ideas').get('APDC_native_trade_market_rule')
    assert carrier.get('rule').val('can_access_market') == 'no'
    ordered_groups = 0
    for idea_id in ('war_economy', 'closed_economy', 'extensive_conscription', 'service_by_requirement'):
        for node in walk([ideas[idea_id].get('available')]):
            governments = [n.value for n in node.children if n.key == 'has_government']
            if node.key == 'OR' and {'fascism', 'communism'} <= set(governments):
                assert governments == list(GOVERNMENT_ORDER), (idea_id, governments)
                ordered_groups += 1
    assert ordered_groups == 5, ordered_groups
    for idea_id, value in [('isolation', '.15'), ('civilian_economy', '.25'),
                           ('low_economic_mobilisation', '.5'), ('partial_economic_mobilisation', '.5'),
                           ('war_economy', '.75'), ('tot_economic_mobilisation', '.9')]:
        node = ideas[idea_id].get('available').get('has_war_support')
        assert node.op == '>' and float(node.value) == float(value), idea_id
    for idea_id, value in [('low_economic_mobilisation', '.25'), ('partial_economic_mobilisation', '.5'), ('war_economy', '.75')]:
        node = ideas[idea_id].get('available').get('threat')
        assert node.op == '>' and float(node.value) == float(value), idea_id
    for language in ('simp_chinese', 'english'):
        path = ROOT / ('localisation/replace/zzzz_APDC_native_laws_l_' + language + '.yml')
        assert path.read_bytes().startswith(b'\xef\xbb\xbf')
        text = path.read_text('utf-8-sig')
        assert all(' ' + idea_id + '_desc:0 "§L' in text for idea_id in KEEP)
        assert ' APDC_NATIVE_RULE_NO_RESOURCE_IMPORT:0 "£trigger_no 能购买战略资源"' in text
        assert ' APDC_NATIVE_TRADE_RESTRICTION_RULES:0 "\\n设定规则：\\n£trigger_no 能进入国际市场（§Y傀儡国§!与§Y宗主国§!之间总是互有市场准入）\\n£trigger_no 能购买战略资源"' in text
    return dict(generic_economy_laws=7, generic_trade_laws=6, generic_conscription_laws=7,
                summaries=20, ordered_government_groups=ordered_groups, resource_rule_labels=2,
                blockade_interface='APDC_fully_blockaded', runtime_tested=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    if args.apply:
        apply()
    print(json.dumps(check(), ensure_ascii=False))


if __name__ == '__main__':
    main()
