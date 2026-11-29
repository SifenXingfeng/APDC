"""The four factory-market transactions share the procurement window."""
from common import calc, check, cond, effective_files, parse, setv, write


TRANSACTIONS = (
    (1, 'civ', True, 'industrial_complex', 75),
    (2, 'civ', False, 'industrial_complex', 75),
    (3, 'mil', True, 'arms_factory', 50),
    (4, 'mil', False, 'arms_factory', 50),
)
P = 'APDC_eco_'


def trade_permission(acquire):
    if acquire:
        return P + 'can_acquire_private = yes'
    return P + 'disallows_private = no'


def can_pay():
    return (check('cash_m', '>=', 0) + ' OR = { '
            + check('cash_m', '>', P + 'purchase_cost_m') + ' AND = { '
            + check('cash_m', '=', P + 'purchase_cost_m') + ' '
            + check('cash_k', '>=', P + 'purchase_cost_k') + ' } }')


def _effect(name, body):
    return P + name + ' = {\n' + body + '\n}\n'


def _state_caps():
    wanted = {'industrial_complex', 'arms_factory', P + 'private_civ', P + 'private_mil'}
    caps = {}
    for file in effective_files('common/buildings'):
        text = file.read_text('utf-8-sig')
        if not any(key in text for key in wanted):
            continue
        for root in parse(text):
            if root.key != 'buildings':
                continue
            for building in root.children:
                if building.key in wanted:
                    cap = building.get('level_cap')
                    assert cap.val('shares_slots') == 'yes', building.key
                    caps[building.key] = int(cap.val('state_max'))
    assert wanted == caps.keys(), caps
    return caps


def _state_room(source, destination, cap):
    return (f'check_variable = {{ building_level@{source} > 0 }} '
            f'check_variable = {{ building_level@{destination} < {cap} }}')


def _split_total(quantity):
    return (
        calc('purchase_total_m', P + quantity, ('multiply', P + 'factory_unit_m'))
        + calc('purchase_cost_m', P + 'purchase_total_m', ('round', 'down'))
        + calc('purchase_cost_k', P + 'purchase_total_m', ('subtract', P + 'purchase_cost_m'), ('multiply', 1000))
    )


def _quote(kind, acquire, source, destination, cap, base):
    room = _state_room(source, destination, cap)
    quote = (
        f'every_owned_state = {{ limit = {{ is_controlled_by = PREV {room} }}\n'
        f'set_temp_variable = {{ {P}factory_room = {{ value = {cap} subtract = building_level@{destination}'
        f' min = building_level@{source} }} }}\n'
        f'add_to_variable = {{ PREV.{P}purchase_stock = {P}factory_room }}\n}}\n'
    )
    if kind == 'civ' and not acquire:
        quote += calc('purchase_stock', P + 'purchase_stock', ('min', P + 'public_civ'))
    price = setv('purchase_base_k', base * 1000)
    price += cond(check(kind + '_capacity', '>', 0),
                  calc('factory_speed_adjustment', P + kind + '_capacity',
                         ('clamp', '{ min = 0 max = 50 }'), ('multiply', 0.02)))
    price += cond(check(kind + '_capacity', '<', 0),
                  calc('factory_speed_adjustment', P + kind + '_capacity', ('max', -50), ('multiply', 0.01)))
    # These are the same factors the purchase window shows in the quote.
    price += calc('factory_unit_m', base,
                  ('multiply', '{ value = ' + P + 'purchase_system_adjustment add = 1 }'),
                  ('multiply', '{ value = ' + P + 'factory_speed_adjustment add = 1 }'))
    return price + cond(trade_permission(acquire), quote)


def _damage(target):
    return ''.join(
        f'if = {{ limit = {{ NOT = {{ check_variable = {{ {P}factory_damage < {step} }} }} }}\n'
        f'damage_building = {{ type = {target} damage = {step} }}\n'
        f'subtract_from_temp_variable = {{ {P}factory_damage = {step} }}\n}}\n'
        for step in (f'{2**bit / 100000:.5f}' for bit in reversed(range(18)))
    )


def _convert(source, destination, cap):
    room = _state_room(source, destination, cap)
    # Remove the source first to release its shared building slot. Verify
    # both native changes before counting a factory or moving any money.
    return (
        f'every_owned_state = {{ limit = {{ is_controlled_by = PREV {room} }}\n'
        f'set_temp_variable = {{ {P}factory_continue = 1 }}\n'
        'while_loop_effect = { limit = { '
        f'check_variable = {{ PREV.{P}factory_remaining > 0 }} '
        f'check_variable = {{ {P}factory_continue = 1 }} {room} }}\n'
        f'set_temp_variable = {{ {P}factory_source_before = building_level@{source} }}\n'
        f'set_temp_variable = {{ {P}factory_destination_before = building_level@{destination} }}\n'
        f'set_temp_variable = {{ {P}factory_damage = damaged_building_level@{source} }}\n'
        f'remove_building = {{ type = {source} level = 1 }}\n'
        f'if = {{ limit = {{ check_variable = {{ building_level@{source} < {P}factory_source_before }} }}\n'
        f'subtract_from_temp_variable = {{ {P}factory_damage = damaged_building_level@{source} }}\n'
        f'add_building_construction = {{ type = {destination} level = 1 instant_build = yes }}\n'
        f'if = {{ limit = {{ check_variable = {{ building_level@{destination} > {P}factory_destination_before }} }}\n'
        + _damage(destination)
        + f'subtract_from_variable = {{ PREV.{P}factory_remaining = 1 }}\n'
        f'add_to_variable = {{ PREV.{P}factory_completed = 1 }}\n}}\n'
        'else = {\n'
        f'add_building_construction = {{ type = {source} level = 1 instant_build = yes }}\n'
        + _damage(source)
        + f'set_temp_variable = {{ {P}factory_continue = 0 }}\n}}\n}}\n'
        f'else = {{ set_temp_variable = {{ {P}factory_continue = 0 }} }}\n}}\n}}\n'
    )


def build():
    caps = _state_caps()
    quotes, transactions = [], []
    for mode, kind, acquire, public, base in TRANSACTIONS:
        private = P + 'private_' + kind
        source, destination = (private, public) if acquire else (public, private)
        condition = check('purchase_mode', '=', mode)
        quotes.append(cond(condition, _quote(kind, acquire, source, destination, caps[destination], base)))
        payment = 'subtract_from_variable' if acquire else 'add_to_variable'
        settle = _split_total('factory_completed') + ''.join(
            f'{payment} = {{ {P}cash_{unit} = {P}purchase_cost_{unit} }}\n' for unit in ('m', 'k')
        )
        if kind == 'civ':
            allocation = 'add_to_variable' if acquire else 'subtract_from_variable'
            settle += f'{allocation} = {{ {P}public_civ = {P}factory_completed }}\n'
        settle += ('APDC_eco_normalize_cash = yes\nclr_country_flag = APDC_eco_statistics_today\nset_country_flag = APDC_eco_native_allocation_dirty\n'
                   'APDC_eco_refresh_current_supply = yes\nAPDC_eco_calculate_budget = yes\n')
        if acquire:
            condition += ' ' + can_pay()
        transactions.append(cond(
            condition, _convert(source, destination, caps[destination])
            + cond(check('factory_completed', '>', 0), settle)
        ))

    out = _effect('prepare_factory_trade',
                  setv('purchase_stock', 0) + setv('factory_unit_m', 0) + setv('purchase_base_k', 0)
                  + setv('factory_speed_adjustment', 0)
                  + calc('purchase_system_adjustment', 'modifier@' + P + 'private_acquisition_factor', ('max', -1))
                  + ''.join(quotes)
                  + 'clamp_variable = { var = APDC_eco_purchase_quantity min = 0 max = APDC_eco_purchase_stock }\n'
                  + _split_total('purchase_quantity'))
    out += _effect('prepare_transaction',
                   cond(check('purchase_mode', '>', 0), 'APDC_eco_prepare_factory_trade = yes\n',
                        'APDC_eco_prepare_purchase = yes\n'))
    out += _effect('execute_factory_trade',
                   'APDC_eco_prepare_factory_trade = yes\n' + setv('factory_completed', 0)
                   + cond(check('purchase_quantity', '>', 0),
                          setv('factory_remaining', P + 'purchase_quantity') + ''.join(transactions))
                   + 'APDC_eco_prepare_factory_trade = yes\n')
    out += _effect('execute_transaction',
                   cond(check('purchase_mode', '>', 0), 'APDC_eco_execute_factory_trade = yes\n',
                        'APDC_eco_purchase_equipment = yes\n'))
    write('common/scripted_effects/APDC_economy_factory_market.txt', out)
