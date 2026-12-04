"""Exact native consumer-goods reservation, with measured cache invalidation."""
from common import block, calc, check, cond, setv, write

P = 'APDC_eco_'
ALLOCATION_READINGS = (
    ('civ_cached', 'num_of_civilian_factories'),
    ('mil_cached', 'num_of_military_factories'),
    ('projects_cached', 'modifier@civilian_factory_use'),
    ('expected_cached', 'modifier@consumer_goods_expected_value'),
    ('factor_cached', 'modifier@consumer_goods_factor'),
    ('available_cached', 'num_of_civilian_factories_available_for_projects'),
)


def v(key):
    return P + key


def effect(key, body):
    return block(v(key), body)


def build():
    write('common/dynamic_modifiers/APDC_economy_dynamic_modifiers.txt',
          block(v('allocation'),
                'enable = { has_country_flag = APDC_eco_initialized }\n'
                'consumer_goods_expected_value = APDC_eco_native_expected\n'
                'civilian_factory_use = APDC_eco_native_refresh_use\n'))

    # A zero-duration reservation change invalidates the factory manager.
    # Only this modifier's temporary contribution is changed; other projects
    # are left intact. No budget, trade or UI callbacks run inside the pulse.
    script = effect('refresh_native_factory_cache',
                    setv('native_refresh_use', 1)
                    + 'force_update_dynamic_modifier = yes\n'
                    + setv('native_refresh_use', 0)
                    + 'force_update_dynamic_modifier = yes\n')
    script += effect('measure_native_allocation',
                     calc('native_public_actual', v('native_zero_available'),
                          ('subtract', 'num_of_civilian_factories_available_for_projects'), ('max', 0)))
    script += effect('evaluate_native_allocation',
                     calc('native_expected', v('native_ratio_units'), ('divide', 100000),
                          ('subtract', v('native_other_expected')))
                     + 'APDC_eco_refresh_native_factory_cache = yes\n'
                     'APDC_eco_measure_native_allocation = yes\n')

    # Establish a genuinely zero-consumer baseline. This also migrates an old
    # saved APDC_eco_allocation, whose cached contribution was a project cost.
    sync = setv('native_expected', 0) + 'force_update_dynamic_modifier = yes\n'
    sync += setv('native_other_expected', 'modifier@consumer_goods_expected_value')
    sync += calc('native_expected', 0, ('subtract', v('native_other_expected')), ('subtract', 1))
    sync += 'APDC_eco_refresh_native_factory_cache = yes\n'
    sync += calc('native_zero_available', 'num_of_civilian_factories_available_for_projects',
                 ('min', 'num_of_civilian_factories'), ('max', 0), ('round', 'down'))
    sync += setv('public_available', v('native_zero_available'))
    sync += 'clamp_variable = { var = APDC_eco_public_civ min = 0 max = APDC_eco_public_available }\n'
    sync += calc('native_denominator', 'num_of_civilian_factories', ('add', 'num_of_military_factories'))
    sync += setv('native_ratio_units', 0)
    sync += cond(check('public_civ', '>', 0) + ' ' + check('native_denominator', '>', 0),
                 calc('native_ratio_units', v('public_civ'), ('add', .5),
                      ('divide', v('native_denominator')), ('min', 1), ('multiply', 100000), ('round', 'down')))
    sync += 'APDC_eco_evaluate_native_allocation = yes\n'

    # The common case is already exact. Native multipliers multiply their
    # individual sources, while modifier@ exposes their sum. If needed, ask
    # the engine to calibrate the five-decimal grid instead of guessing a
    # product from that sum. Bisection and range growth are strictly bounded.
    search = setv('native_low', 0) + setv('native_high', 100000) + setv('native_search_steps', 0)
    search += setv('native_ratio_units', v('native_high')) + 'APDC_eco_evaluate_native_allocation = yes\n'
    grow = (calc('native_high', v('native_high'), ('multiply', 2))
            + setv('native_ratio_units', v('native_high'))
            + 'APDC_eco_evaluate_native_allocation = yes\n'
            'add_to_variable = { APDC_eco_native_search_steps = 1 }\n')
    search += block('while_loop_effect',
                    block('limit', check('native_public_actual', '<', v('public_civ'))
                          + ' ' + check('native_search_steps', '<', 6)) + grow)
    bisect = calc('native_search_gap', v('native_high'), ('subtract', v('native_low')))
    bisect += block('while_loop_effect',
                    block('limit', check('native_search_gap', '>', 1) + ' ' + check('native_search_steps', '<', 32))
                    + calc('native_ratio_units', v('native_low'), ('add', v('native_high')),
                           ('divide', 2), ('round', 'down'))
                    + 'APDC_eco_evaluate_native_allocation = yes\n'
                    + cond(check('native_public_actual', '<', v('public_civ')),
                           setv('native_low', v('native_ratio_units')),
                           setv('native_high', v('native_ratio_units')))
                    + calc('native_search_gap', v('native_high'), ('subtract', v('native_low')))
                    + 'add_to_variable = { APDC_eco_native_search_steps = 1 }\n')
    bisect += setv('native_ratio_units', v('native_high')) + 'APDC_eco_evaluate_native_allocation = yes\n'
    search += cond(check('native_public_actual', '>=', v('public_civ')), bisect)
    # Never reserve more factories than requested if an external zero factor
    # or an unrepresentable grid point prevents an exact native reservation.
    fallback = setv('native_ratio_units', v('native_low')) + 'APDC_eco_evaluate_native_allocation = yes\n'
    fallback += cond(check('native_public_actual', '>', v('public_civ')),
                     calc('native_expected', 0, ('subtract', v('native_other_expected')), ('subtract', 1))
                     + 'APDC_eco_refresh_native_factory_cache = yes\nAPDC_eco_measure_native_allocation = yes\n')
    fallback += setv('public_civ', v('native_public_actual'))
    fallback += 'set_country_flag = APDC_eco_native_allocation_unrepresentable\n'
    search += cond(check('native_public_actual', '!=', v('public_civ')), fallback)
    sync += 'clr_country_flag = APDC_eco_native_allocation_unrepresentable\n'
    sync += cond(check('native_public_actual', '!=', v('public_civ')), search)
    sync += setv('native_request_cached', v('public_civ'))
    for key, source in ALLOCATION_READINGS:
        sync += setv('native_' + key, source)
    sync += ('set_country_flag = APDC_eco_native_allocation_v1\n'
             'clr_country_flag = APDC_eco_native_allocation_dirty\n'
             'set_country_flag = { flag = APDC_eco_native_allocation_checked_today days = 1 }\n')
    script += effect('recalculate_native_allocation', sync)

    body = cond('NOT = { has_dynamic_modifier = { modifier = APDC_eco_allocation } }',
                'add_dynamic_modifier = { modifier = APDC_eco_allocation }\n'
                'set_country_flag = APDC_eco_native_allocation_dirty\n')
    body += calc('public_civ', v('public_civ'), ('max', 0), ('round', 'down'))
    body += calc('public_available', 'num_of_civilian_factories_available_for_projects',
                 ('add', v('native_public_actual')), ('min', 'num_of_civilian_factories'), ('max', 0), ('round', 'down'))
    # The observed count catches changed native reservations even when the
    # individual modifier totals are identical. A changed request always uses
    # the synchronous solver, including several GUI clicks while paused.
    # At zero free factories the engine clamps the reading. Keep the daily
    # calibration there because the reading cannot reveal excess reservation.
    dirty = ('OR = { NOT = { has_country_flag = APDC_eco_native_allocation_v1 } '
             'NOT = { has_variable = APDC_eco_native_available_cached } '
             'has_country_flag = APDC_eco_native_allocation_dirty '
             + check('public_civ', '!=', v('native_request_cached')) + ' '
             + check('public_civ', '>', v('public_available')) + ' '
             'AND = { ' + check('public_civ', '>', 0) + ' '
             + check('native_available_cached', '=', 0) + ' '
             'NOT = { has_country_flag = APDC_eco_native_allocation_checked_today } } ')
    for key, source in ALLOCATION_READINGS:
        dirty += check('native_' + key, '!=', source) + ' '
    dirty += '}'
    body += cond(dirty, 'APDC_eco_recalculate_native_allocation = yes\n')
    script += effect('sync_public_allocation', body)
    write('common/scripted_effects/APDC_economy_native_allocation.txt', script)
