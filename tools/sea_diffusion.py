"""Internal sea diffusion only; no sea UI, status modifiers or engine extensions."""
from pathlib import Path
import argparse
import io
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'tools/assets/pollution/sea'
REPORT = ROOT / 'docs/pollution/20261122-diffusion-threshold'
READY = 'APDC_sea_pollution_ready_v1'


def enabled():
    return (ASSETS / 'runtime.json').is_file()


def config():
    data = json.loads((ASSETS / 'initial_seas.json').read_text('utf-8'))
    assert data['diffusion_only'] and not data.get('status_effects')
    return data['sea_regions']


def install_backend(dist, put, *, seas=None, caps=None):
    """Generate cached graph and numeric sea arrays, never strategic-region scopes."""
    seas = config() if seas is None else seas
    caps = caps or {}
    from population_density import SEA_DISPATCH, sea_dispatch
    put(ROOT / SEA_DISPATCH, sea_dispatch(seas))
    coast = {int(s): [] for s in dist}
    body = ['# Internal percentage-point arrays indexed by strategic-region ID.',
            '# No sea status, modifiers, territorial effects, population or map UI.',
            'APDC_sea_pollution_install_neighbors = {',
            'clear_array = global.APDC_sea_pollution_ids']
    for rid, d in seas.items():
        body += [f'add_to_array = {{ array = global.APDC_sea_pollution_ids value = {rid} }}',
                 f'clear_array = global.APDC_sea_land_neighbors_{rid}',
                 f'clear_array = global.APDC_sea_sea_neighbors_{rid}']
        for sid in d['land_neighbors']:
            coast[sid].append(int(rid))
            body.append(f'{sid} = {{ add_to_array = {{ array = global.APDC_sea_land_neighbors_{rid} value = THIS }} }}')
        body += [f'add_to_array = {{ array = global.APDC_sea_sea_neighbors_{rid} value = {n} }}'
                 for n in d['sea_neighbors']]
    for sid, ids in coast.items():
        body.append(f'{sid} = {{ clear_array = APDC_pollution_sea_neighbors')
        body += [f'add_to_array = {{ array = APDC_pollution_sea_neighbors value = {n} }}' for n in ids]
        body.append('}')
    body.append('}')
    body.append(r'''
# State scope. Called before the shared land+sea highest-neighbour cap.
APDC_sea_pollution_preview_land = {
    clear_array = APDC_pollution_sea_sources
    clear_array = APDC_pollution_sea_amounts
    if = { limit = { has_global_flag = APDC_sea_pollution_ready_v1 NOT = { has_state_flag = APDC_pollution_black } }
        for_each_loop = { array = APDC_pollution_sea_neighbors
            set_variable = { global.APDC_sea_source_index = v }
            if = { limit = { check_variable = { global.APDC_sea_pollution^global.APDC_sea_source_index > APDC_pollution } }
                # Temp names must not shadow the global sea-receiver scratch.
                set_temp_variable = { APDC_sea_land_contribution = global.APDC_sea_pollution^global.APDC_sea_source_index }
                subtract_from_temp_variable = { APDC_sea_land_contribution = APDC_pollution }
                multiply_temp_variable = { APDC_sea_land_contribution = 0.01 }
                if = { limit = { NOT = { check_variable = { APDC_sea_land_contribution < 0.01 } } }
                    add_to_variable = { APDC_pollution_diffusion = APDC_sea_land_contribution }
                    add_to_array = { array = APDC_pollution_sea_sources value = global.APDC_sea_source_index }
                    add_to_array = { array = APDC_pollution_sea_amounts value = APDC_sea_land_contribution }
                    if = { limit = { check_variable = { APDC_pollution_ceiling < global.APDC_sea_pollution^global.APDC_sea_source_index } }
                        set_variable = { APDC_pollution_ceiling = global.APDC_sea_pollution^global.APDC_sea_source_index }
                    }
                }
            }
        }
    }
}

# Caller has prepared global source/target values. Results use the common old snapshot.
APDC_sea_pollution_add_source = {
    if = { limit = { check_variable = { global.APDC_sea_source > global.APDC_sea_target } }
        set_variable = { global.APDC_sea_contribution = global.APDC_sea_source }
        subtract_from_variable = { global.APDC_sea_contribution = global.APDC_sea_target }
        multiply_variable = { global.APDC_sea_contribution = 0.01 }
        if = { limit = { NOT = { check_variable = { global.APDC_sea_contribution < 0.01 } } }
            add_to_variable = { global.APDC_sea_sum = global.APDC_sea_contribution }
            if = { limit = { check_variable = { global.APDC_sea_ceiling < global.APDC_sea_source } }
                set_variable = { global.APDC_sea_ceiling = global.APDC_sea_source }
            }
        }
    }
}
APDC_sea_pollution_preview_all = {
    # Saved forecasts predating sea decay are stale even if every source is unchanged.
    if = { limit = { has_global_flag = APDC_pollution_caps_ready_v1
            NOT = { has_global_flag = APDC_sea_pollution_decay_forecasts_v1 } }
        for_each_loop = { array = global.APDC_sea_pollution_ids
            set_variable = { global.APDC_sea_decay_forecast_index = v }
            set_variable = { global.APDC_sea_pollution_dirty^global.APDC_sea_decay_forecast_index = 1 }
        }
        set_global_flag = APDC_sea_pollution_decay_forecasts_v1
    }
''')
    for rid in seas:
        body.append(f'''
    if = {{ limit = {{ check_variable = {{ global.APDC_sea_pollution_dirty^{rid} = 1 }} }}
        set_variable = {{ global.APDC_sea_pollution_dirty^{rid} = 0 }}
        set_variable = {{ global.APDC_sea_sum = 0 }}
        set_variable = {{ global.APDC_sea_target = global.APDC_sea_pollution^{rid} }}
        set_variable = {{ global.APDC_sea_ceiling = global.APDC_sea_target }}
        for_each_scope_loop = {{ array = global.APDC_sea_land_neighbors_{rid}
            set_variable = {{ global.APDC_sea_source = APDC_pollution }}
            APDC_sea_pollution_add_source = yes
        }}
        for_each_loop = {{ array = global.APDC_sea_sea_neighbors_{rid}
            set_variable = {{ global.APDC_sea_neighbor_index = v }}
            set_variable = {{ global.APDC_sea_source = global.APDC_sea_pollution^global.APDC_sea_neighbor_index }}
            APDC_sea_pollution_add_source = yes
        }}
        subtract_from_variable = {{ global.APDC_sea_ceiling = global.APDC_sea_target }}
        clamp_variable = {{ var = global.APDC_sea_sum min = 0 max = global.APDC_sea_ceiling }}
        subtract_from_variable = {{ global.APDC_sea_sum = 0.02 }}
        set_variable = {{ global.APDC_sea_pollution_weekly^{rid} = global.APDC_sea_sum }}
    }}
''')
    body += ['}', 'APDC_sea_pollution_write_all = {']
    for rid in seas:
        body += [f'''    if = {{ limit = {{
            OR = {{
                AND = {{
                    check_variable = {{ global.APDC_sea_pollution_weekly^{rid} > 0 }}
                    check_variable = {{ global.APDC_sea_pollution^{rid} < global.APDC_sea_pollution_cap^{rid} }}
                }}
                AND = {{
                    check_variable = {{ global.APDC_sea_pollution_weekly^{rid} < 0 }}
                    check_variable = {{ global.APDC_sea_pollution^{rid} > 0 }}
                }}
            }}
        }}
        add_to_variable = {{ global.APDC_sea_pollution^{rid} = global.APDC_sea_pollution_weekly^{rid} }}
        clamp_variable = {{ var = global.APDC_sea_pollution^{rid} min = 0 max = global.APDC_sea_pollution_cap^{rid} }}
        APDC_sea_pollution_mark_changed_{rid} = yes
    }}''']
    body += ['}', 'APDC_sea_pollution_load_caps = {']
    for rid, data in seas.items():
        body += [f'    set_variable = {{ global.APDC_sea_pollution_cap^{rid} = {caps.get(rid, data["level"]):.2f} }}',
                 f'    clamp_variable = {{ var = global.APDC_sea_pollution^{rid} min = 0 max = global.APDC_sea_pollution_cap^{rid} }}',
                 f'    set_variable = {{ global.APDC_sea_pollution_dirty^{rid} = 1 }}']
    body += ['}', 'APDC_sea_pollution_initialize = {',
             f'if = {{ limit = {{ has_global_flag = APDC_pollution_ready_v1 NOT = {{ has_global_flag = {READY} }} }}',
             'APDC_sea_pollution_install_neighbors = yes',
             'clear_array = global.APDC_sea_pollution', 'clear_array = global.APDC_sea_pollution_weekly']
    body += [f'set_variable = {{ global.APDC_sea_pollution^{rid} = {d["level"]:.2f} }}' for rid, d in seas.items()]
    body += [f'set_global_flag = {READY}', 'set_variable = { global.APDC_sea_pollution_weeks = 0 }', '}', '}']
    for rid, data in seas.items():
        body += [f'APDC_sea_pollution_mark_changed_{rid} = {{',
                 f'    for_each_scope_loop = {{ array = global.APDC_sea_land_neighbors_{rid} set_state_flag = APDC_pollution_preview_dirty }}']
        body += [f'    set_variable = {{ global.APDC_sea_pollution_dirty^{neighbor} = 1 }}' for neighbor in (rid, *data['sea_neighbors'])]
        body += ['    set_global_flag = APDC_pollution_changed_map', '}']
    body += ['APDC_sea_pollution_mark_selected_changed = {']
    body += [f'    {"if" if index == 0 else "else_if"} = {{ limit = {{ check_variable = {{ global.APDC_sea_set_index = {rid} }} }} APDC_sea_pollution_mark_changed_{rid} = yes }}'
             for index, rid in enumerate(seas)]
    body += ['}']
    body.append(r'''
# Country scope; provide APDC_sea_pollution_region and APDC_sea_pollution_requested_cap.
APDC_sea_pollution_set_cap = {
    if = { limit = { has_global_flag = APDC_pollution_caps_ready_v1 has_variable = APDC_sea_pollution_requested_cap
        is_in_array = { array = global.APDC_sea_pollution_ids value = APDC_sea_pollution_region } }
        set_variable = { global.APDC_sea_set_index = APDC_sea_pollution_region }
        set_variable = { global.APDC_sea_pollution_cap^global.APDC_sea_set_index = APDC_sea_pollution_requested_cap }
        clamp_variable = { var = global.APDC_sea_pollution_cap^global.APDC_sea_set_index min = 0 max = 100 }
        if = { limit = { check_variable = { global.APDC_sea_pollution^global.APDC_sea_set_index > global.APDC_sea_pollution_cap^global.APDC_sea_set_index } }
            APDC_sea_pollution_clamp_selected = yes
            APDC_sea_pollution_refresh_selected = yes
        }
    }
}

# Script API: caller supplies APDC_sea_pollution_region and requested_level.
APDC_sea_pollution_set_level = {
    if = { limit = { has_global_flag = APDC_pollution_caps_ready_v1
        is_in_array = { array = global.APDC_sea_pollution_ids value = APDC_sea_pollution_region } }
        set_variable = { global.APDC_sea_set_index = APDC_sea_pollution_region }
        set_variable = { global.APDC_sea_pollution^global.APDC_sea_set_index = APDC_sea_pollution_requested_level }
        APDC_sea_pollution_clamp_selected = yes
        APDC_sea_pollution_refresh_selected = yes
    }
}
APDC_sea_pollution_clamp_selected = {
    set_temp_variable = { APDC_sea_selected_cap = global.APDC_sea_pollution_cap^global.APDC_sea_set_index }
    clamp_variable = { var = global.APDC_sea_pollution^global.APDC_sea_set_index min = 0 max = APDC_sea_selected_cap }
}
APDC_sea_pollution_refresh_selected = {
    APDC_sea_pollution_mark_selected_changed = yes
    APDC_pollution_preview_dirty_regions = yes
    APDC_pollution_refresh_changed_map = yes
}
''')
    source = '\n'.join(body) + '\n'
    import isolation_wall
    if isolation_wall.enabled():
        source = isolation_wall.extend_sea_backend(source)
    put(ROOT / 'common/scripted_effects/APDC_sea_pollution.txt', source)


def extend_land_backend(body):
    body = body.replace('APDC_pollution_weekly_tick = {',
                        'APDC_pollution_weekly_tick = {\n    APDC_sea_pollution_initialize = yes\n    add_to_variable = { global.APDC_sea_pollution_weeks = 1 }', 1)
    body = body.replace('    set_temp_variable = { APDC_pollution_headroom = APDC_pollution_ceiling }',
                        '    APDC_sea_pollution_preview_land = yes\n    set_temp_variable = { APDC_pollution_headroom = APDC_pollution_ceiling }', 1)
    body = body.replace('    # Pass 1 observes a common pre-tick snapshot. Do not combine these passes.\n    every_state = { APDC_pollution_preview = yes }',
                        '    # Pass 1 observes a common pre-tick snapshot. Do not combine these passes.\n    every_state = { APDC_pollution_preview = yes }\n    APDC_sea_pollution_preview_all = yes', 1)
    body = body.replace('    every_state = { APDC_population_weekly_state = yes }',
                        '    APDC_sea_pollution_write_all = yes\n    every_state = { APDC_population_weekly_state = yes }', 1)
    body = body.replace('    # Show the next week\'s sources, not stale contributions from the previous week.\n    every_state = { APDC_pollution_preview = yes }',
                        '    # Show the next week\'s sources, not stale contributions from the previous week.\n    every_state = { APDC_pollution_preview = yes }\n    APDC_sea_pollution_preview_all = yes', 1)
    body = body.replace('    for_each_scope_loop = { array = APDC_pollution_neighbors APDC_pollution_preview = yes }',
                        '    for_each_scope_loop = { array = APDC_pollution_neighbors APDC_pollution_preview = yes }\n    if = { limit = { has_global_flag = '+READY+' } APDC_sea_pollution_preview_all = yes }', 1)
    # Outside the original new-game guard: old new-pollution saves gain seas once,
    # without replaying any land values, ownership or population initialization.
    assert body.rstrip().endswith('}')
    body = body.rstrip()[:-1] + '    APDC_sea_pollution_initialize = yes\n}\n'
    return body


def extend_on_actions(text):
    return text.replace('    on_daily = { effect = {',
                        '    on_daily = { effect = {\n        if = { limit = { has_global_flag = APDC_pollution_ready_v1 NOT = { has_global_flag = '+READY+' } } APDC_sea_pollution_initialize = yes }', 1)


def localisation():
    from collections import Counter
    seas = config()
    counts = Counter(s for d in seas.values() for s in d['land_neighbors'])
    defs, zh, en = [], {}, {}
    suffix = ''
    for i in range(max(counts.values(), default=0)):
        fn = f'APDC_pollution_sea_source_{i}'
        name = f'APDC_pollution_sea_name_{i}'
        key = f'APDC_POLLUTION_SEA_SOURCE_{i}'
        suffix += f'[{fn}]'
        defs.append(f'defined_text = {{ name = {fn} text = {{ trigger = {{ check_variable = {{ APDC_pollution_sea_sources^num > {i} }} }} localization_key = {key} }} text = {{ localization_key = APDC_POLLUTION_EMPTY }} }}')
        defs.append(f'defined_text = {{ name = {name}\n'+''.join(f'text = {{ trigger = {{ check_variable = {{ APDC_pollution_sea_sources^{i} = {rid} }} }} localization_key = STRATEGICREGION_{rid} }}\n' for rid in seas)+'text = { localization_key = APDC_POLLUTION_EMPTY } }')
        zh[key] = f'\\n§Y[{name}]§!扩散：§R+[?APDC_pollution_sea_amounts^{i}|2]%§!'
        en[key] = f'\\n§Y[{name}]§! diffusion: §R+[?APDC_pollution_sea_amounts^{i}|2]%§!'
    return defs, zh, en, suffix


def install_art(put):
    from PIL import Image
    from pollution import parse, walk, patches
    header = ASSETS / 'naval_region_header.png'
    bg = ROOT / 'gfx/interface/strategicnavy/naval_region_bg.dds'
    with Image.open(header) as im, Image.open(bg) as background:
        rgba = im.convert('RGBA'); width, height = rgba.size
        x = (background.width - width) / 2
        assert x.is_integer(), 'Half-pixel positioning would blur this artwork'
        y = 60 - height
        out = io.BytesIO(); rgba.save(out, format='DDS')
        put(ROOT / 'gfx/interface/strategicnavy/naval_region_header.dds', out.getvalue())
        layout = {'header_size':list(rgba.size), 'background_size':list(background.size),
                  'header_position':[int(x),y], 'header_center_x':x+width/2,
                  'background_center_x':background.width/2, 'header_bottom':60,
                  'sea_pollution_widgets':False}
    path = ROOT / 'interface/naval_strategic_region_view.gui'
    text = path.read_text('utf-8')
    node = next(n for n in walk(parse(text)) if n.val('name') == 'Header')
    pos = node.get('position')
    put(path, patches(text, [(pos.value_start,pos.value_end,f'{{ x = {int(x)} y = {y} }}')]))
    put(ASSETS / 'runtime_artwork.json', json.dumps(layout,indent=2)+'\n')
    return layout


def apply(header_path=None):
    import pollution
    from sea_pollution import build_config
    backup = ROOT / 'tools/.sea-runtime-backup-path'
    assert backup.exists(), 'Prepare a task backup before applying'
    pollution._BACKUP = Path(backup.read_text('utf-8').strip())
    if header_path:
        pollution.put(ASSETS / 'naval_region_header.png', header_path.read_bytes())
        from PIL import Image
        meta = json.loads((ASSETS/'artwork.json').read_text('utf-8'))
        with Image.open(header_path) as im:
            rgba = im.convert('RGBA')
            meta['naval_region_header'] = {'source':str(header_path),'source_sha256':pollution.sha(header_path.read_bytes()),'size':list(im.size),'rgba_sha256':pollution.sha(rgba.tobytes())}
        meta['layout'] = {'header_x':-1,'header_y':-2,'header_height':62,'unchanged_bottom':60,'pollution_widgets':False}
        pollution.put(ASSETS/'artwork.json',json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
    build_config()
    put = pollution.put
    put(ASSETS / 'runtime.json', json.dumps({'version':1,'mode':'diffusion_only','land_land_fraction':0.02,'any_sea_fraction':0.01,'per_source_threshold':0.01,'below_threshold':'discard','sea_ui':False,'sea_modifiers':False},indent=2)+'\n')
    dist = json.loads((ROOT/'tools/assets/pollution/initial_states.json').read_text('utf-8'))
    pollution.backend(dist)
    pollution.ui()
    layout = install_art(put)
    REPORT.mkdir(parents=True,exist_ok=True)
    (REPORT/'installation.json').write_text(json.dumps({'backup':str(pollution._BACKUP),'sea_regions':len(config()),'artwork':layout},indent=2)+'\n','utf-8')
    print(json.dumps({'installed':True,'sea_regions':len(config()),'layout':layout},ensure_ascii=False))


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--apply',action='store_true');p.add_argument('--header',type=Path);a=p.parse_args()
    if a.apply:apply(a.header)
    else:print(json.dumps({'enabled':enabled(),'sea_regions':len(config()) if enabled() else 0}))
