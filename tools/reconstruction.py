"""Native state reconstruction and archived artwork."""
from pathlib import Path
import argparse
import io
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'tools/assets/reconstruction'
REPORT = ROOT / 'docs/reconstruction/20261122'
POPULATION_REPAIR_PER_THOUSAND = '0.00025'
sys.path.insert(0, str(ROOT/'tools/unit_overhaul'))
from cw import parse, walk, patches

CATEGORIES = {'wasteland':-.98, 'enclave':-.98, 'tiny_island':-.98,
              'pastoral':-.90, 'small_island':-.90, 'large_island':-.85,
              'rural':-.60, 'town':0, 'large_town':0, 'city':.50,
              'large_city':2, 'metropolis':2, 'megalopolis':7}

def enabled():
    return (ASSETS/'config.json').exists()

def put(path, data):
    import pollution
    import purification_tower
    if Path(path)==ROOT/'common/scripted_effects/APDC_reconstruction.txt':
        from regional_weekly import reconstruction
        data=purification_tower.extend_reconstruction(data) if purification_tower.enabled() else reconstruction(data)
    pollution._BACKUP = Path((ROOT/'tools/.reconstruction-backup-path').read_text('utf-8').strip())
    pollution.put(path, data)

def import_assets(folder, background):
    from PIL import Image
    from pollution import sha
    records={}
    for source, name, size in [(folder/'重建进度条.png','fill.png',(150,460)),
                               (folder/'重建指示针.png','needle.png',(120,9)),
                               (folder/'重建上限.png','limit.png',(60,9)),
                               (background,'background.png',(616,889))]:
        with Image.open(source) as im: assert im.size==size,(source,im.size)
        put(ASSETS/name,source.read_bytes())
        records[name]={'source':str(source),'sha256':sha(source.read_bytes()),'size':list(size)}
    put(ASSETS/'config.json',json.dumps({'version':1,'assets':records,'categories':CATEGORIES,
         'bar_rectangle':[537,372,587,832],'opening_white_green':'full_cap',
         'opening_yellow_cap_fraction':.8,'opening_red_cap_fraction':.6},ensure_ascii=False,indent=2)+'\n')

def adapt_state_panel(text):
    """Widen the root without moving children anchored to its right or center."""
    root=next(n for n in walk(parse(text)) if n.val('name')=='countrystateview')
    edits=[]
    size=root.get('size');pos=root.get('position')
    import re
    added_width = 589 - int(size.val('width'))
    edits.append((size.value_start,size.value_end,re.sub(r'width\s*=\s*\d+','width = 589',text[size.value_start:size.value_end])))
    edits.append((pos.value_start,pos.value_end,re.sub(r'\bx\s*=\s*-?\d+','x = -569',text[pos.value_start:pos.value_end])))
    changes=[{'control':'countrystateview','hidden_x':-569,'width':589,'bottom_anchor':'unchanged'}]
    # Orientation is relative to the immediate parent's dimensions. Only these
    # direct children gain an offset from widening the root; descendants retain
    # their original parent sizes. Use the actual width delta so this is idempotent.
    for child in root.children:
        orientation=(child.val('orientation') or child.val('Orientation') or '').lower()
        fraction=1 if orientation.endswith('_right') else .5 if orientation in ('center','upper_center','lower_center') else 0
        position=child.get('position')
        if fraction and added_width and position:
            x=position.get('x');before=float(x.value);after=before-added_width*fraction
            edits.append((x.value_start,x.value_end,f'{after:g}'))
            changes.append({'control':child.val('name'),'orientation':orientation,'before_x':before,'after_x':after,'expanded_position':'preserved'})
    result=patches(text,edits)
    import state_decisions
    if state_decisions.enabled():
        result,extra=state_decisions.adapt_state_panel(result)
        changes.extend(extra)
    return result,changes

def install_art():
    from PIL import Image
    from pollution import sha
    gfx=['spriteTypes = {']
    for name,frames in [('fill',3),('needle',2),('limit',1)]:
        with Image.open(ASSETS/(name+'.png')) as im: rgba=im.convert('RGBA')
        out=io.BytesIO();rgba.save(out,format='DDS')
        path=f'gfx/interface/APDC_reconstruction/{name}.dds';put(ROOT/path,out.getvalue())
        gfx.append(f'spriteType = {{ name = "GFX_APDC_reconstruction_{name}" texturefile = "{path}" noOfFrames = {frames} }}')
    rgba=Image.new('RGBA',(50,460),(255,255,255,1));out=io.BytesIO();rgba.save(out,format='DDS')
    put(ROOT/'gfx/interface/APDC_reconstruction/hitbox.dds',out.getvalue())
    gfx.append('spriteType = { name = "GFX_APDC_reconstruction_hitbox" texturefile = "gfx/interface/APDC_reconstruction/hitbox.dds" }')
    put(ROOT/'interface/APDC_reconstruction.gfx','\n'.join(gfx)+'\n}\n')
    data=(ASSETS/'background.png').read_bytes()
    put(ROOT/'tools/assets/pollution/state_background.png',data)
    p=ROOT/'tools/assets/pollution/manifest.json';m=json.loads(p.read_text('utf-8'))
    m['art_sha256']['state_background.png']=sha(data);put(p,json.dumps(m,ensure_ascii=False,indent=2)+'\n')
    p=ROOT/'tools/assets/state_panel/manifest.json';m=json.loads(p.read_text('utf-8'))
    entry=next(a for a in m['assets'] if a['target'].endswith('/ww_stateview_bg.dds'))
    entry.update(size=[616,889],png_sha256=sha(data),source_png='reconstruction/background.png')
    m['background_size']=[616,889];put(ROOT/'tools/assets/state_panel'/entry['archived_png'],data)
    put(p,json.dumps(m,ensure_ascii=False,indent=2)+'\n')
    with Image.open(ASSETS/'background.png') as im:
        out=io.BytesIO();im.convert('RGBA').save(out,format='DDS')
    put(ROOT/'gfx/interface/stateview/ww_stateview_bg.dds',out.getvalue())
    from state_panel import build_gui
    gui,_=build_gui();put(ROOT/'interface/countrystateview.gui',gui)

def population_history(write=put):
    """Rebuild the global allocation from the fixed real-world input."""
    from opening_population import LAND, allocate, update_history
    from strategic_regions import load_states
    states, _ = load_states()
    allocation, _ = allocate({sid: record['pids'] for sid, record in states.items()},
                             json.loads(LAND.read_bytes()))
    for sid, record in states.items():
        path = record['path']
        original = path.read_bytes()
        updated = update_history(original, allocation[sid]['opening'])
        if updated != original:
            write(path, updated)

def extend_backend(body):
    body=body.replace('    APDC_pollution_update_color = yes\n}',
        '    APDC_pollution_update_color = yes\n    if = { limit = { has_global_flag = APDC_reconstruction_ready_v1 } APDC_reconstruction_refresh = yes }\n}',1)
    body=body.replace('    set_global_flag = APDC_population_ready_v1\n    # Show',
        '    set_global_flag = APDC_population_ready_v1\n    if = { limit = { has_global_flag = APDC_reconstruction_ready_v1 } every_state = { APDC_reconstruction_weekly_state = yes } add_to_variable = { global.APDC_reconstruction_revision = 1 } }\n    # Show',1)
    return body

def extend_actions(text):
    text=text.replace('APDC_population_initialize = yes } } }','APDC_population_initialize = yes APDC_reconstruction_initialize = yes } } }',1)
    text=text.replace('    on_daily = { effect = {','    on_daily = { effect = {\n        if = { limit = { has_global_flag = APDC_pollution_ready_v1 NOT = { has_global_flag = APDC_reconstruction_ready_v1 } } APDC_reconstruction_initialize = yes }',1)
    return text

def extend_modifiers(text):
    text=text.replace('    local_manpower = -0.50','    APDC_weekly_reconstruction_change = -0.005\n    local_manpower = -0.50',1)
    text=text.replace('    APDC_weekly_population_change = -0.10','    APDC_weekly_population_change = -0.10\n    APDC_weekly_reconstruction_change = -0.01',1)
    return text

def acknowledged_previous_change(rel, digest):
    """An older sea checkpoint must allow only these exact authorized new edits."""
    from pollution import sha
    backup=Path((ROOT/'tools/.reconstruction-backup-path').read_text('utf-8').strip())
    original=backup/'before'/rel
    if not original.exists() or sha(original.read_bytes())!=digest:return False
    text=original.read_text('utf-8')
    if rel=='common/dynamic_modifiers/APDC_pollution.txt':
        return (ROOT/rel).read_text('utf-8')==extend_modifiers(text)
    if rel.startswith('history/states/'):
        changes=json.loads((REPORT/'opening-population.json').read_text('utf-8'))['states']
        entry=next((d for d in changes if d['path']==rel),None)
        if entry:
            population=parse(text)[0].get('manpower')
            expected=patches(text,[(population.value_start,population.value_end,str(entry['population']))])
            return (ROOT/rel).read_text('utf-8')==expected
    return False

def extend_pollution_text(zh,en):
    for lang in (zh,en):
        lang['APDC_POLLUTION_LEVEL_TOOLTIP']+='[APDC_reconstruction_pollution_effect]'
        lang['APDC_POLLUTION_BLACK_TOOLTIP']+='[APDC_reconstruction_pollution_effect]'
    zh['APDC_POLLUTION_STATUS_3']+='\\n每周重建度变化：§R-0.50%§!'
    zh['APDC_POLLUTION_STATUS_4']+='\\n每周重建度变化：§R-1.00%§!'
    en['APDC_POLLUTION_STATUS_3']+='\\nWeekly reconstruction change: §R-0.50%§!'
    en['APDC_POLLUTION_STATUS_4']+='\\nWeekly reconstruction change: §R-1.00%§!'

def backend():
    body=r'''
# Percentage points, 0..100. All state loops include ZZZ.
APDC_reconstruction_preview = {
    set_variable = { APDC_reconstruction_cap = 100 }
    subtract_from_variable = { APDC_reconstruction_cap = APDC_pollution }
    clamp_variable = { var = APDC_reconstruction_cap min = 0 max = 100 }
    clamp_variable = { var = APDC_reconstruction min = 0 max = APDC_reconstruction_cap }
    force_update_dynamic_modifier = yes
    set_variable = { APDC_reconstruction_zone_base = modifier@APDC_weekly_reconstruction_change }
    multiply_variable = { APDC_reconstruction_zone_base = 100 }
    set_variable = { APDC_reconstruction_category_pct = 0 }
__CATEGORIES__
    set_variable = { APDC_reconstruction_category_factor = APDC_reconstruction_category_pct }
    divide_variable = { APDC_reconstruction_category_factor = 100 }
    add_to_variable = { APDC_reconstruction_category_factor = 1 }
    set_variable = { APDC_reconstruction_damage = APDC_reconstruction_zone_base }
    multiply_variable = { APDC_reconstruction_damage = APDC_reconstruction_category_factor }
    set_variable = { APDC_reconstruction_population_k = state_population_k }
    set_variable = { APDC_reconstruction_repair = APDC_reconstruction_population_k }
    # 40,000 people add 0.01 percentage points. The contribution is continuous.
    multiply_variable = { APDC_reconstruction_repair = __POPULATION_REPAIR_PER_THOUSAND__ }
    set_variable = { APDC_reconstruction_weekly = APDC_reconstruction_damage }
    add_to_variable = { APDC_reconstruction_weekly = APDC_reconstruction_repair }
    APDC_reconstruction_add_weekly_sources = yes
    set_variable = { APDC_reconstruction_population_display = APDC_reconstruction_population_k }
    if = { limit = { check_variable = { APDC_reconstruction_population_k < 1 } }
        multiply_variable = { APDC_reconstruction_population_display = 1000 }
    }
    else_if = { limit = { NOT = { check_variable = { APDC_reconstruction_population_k < 1000000 } } }
        divide_variable = { APDC_reconstruction_population_display = 1000000 }
    }
    else_if = { limit = { NOT = { check_variable = { APDC_reconstruction_population_k < 1000 } } }
        divide_variable = { APDC_reconstruction_population_display = 1000 }
    }
}
APDC_reconstruction_refresh = {
    APDC_reconstruction_preview = yes
    set_variable = { APDC_reconstruction_penalty_pct = APDC_reconstruction }
    add_to_variable = { APDC_reconstruction_penalty_pct = -100 }
    set_variable = { APDC_reconstruction_penalty = APDC_reconstruction_penalty_pct }
    divide_variable = { APDC_reconstruction_penalty = 100 }
    if = { limit = { check_variable = { APDC_reconstruction < 100 } }
        if = { limit = { NOT = { has_dynamic_modifier = { modifier = APDC_reconstruction_effect } } }
            add_dynamic_modifier = { modifier = APDC_reconstruction_effect }
        }
    }
    else = { if = { limit = { has_dynamic_modifier = { modifier = APDC_reconstruction_effect } }
        remove_dynamic_modifier = { modifier = APDC_reconstruction_effect }
    } }
    force_update_dynamic_modifier = yes
    set_variable = { APDC_reconstruction_fill_y = APDC_reconstruction }
    multiply_variable = { APDC_reconstruction_fill_y = -4.6 }
    add_to_variable = { APDC_reconstruction_fill_y = 460 }
    set_variable = { APDC_reconstruction_needle_y = APDC_reconstruction_fill_y }
    add_to_variable = { APDC_reconstruction_needle_y = 368 }
    set_variable = { APDC_reconstruction_limit_y = APDC_reconstruction_cap }
    multiply_variable = { APDC_reconstruction_limit_y = -4.6 }
    add_to_variable = { APDC_reconstruction_limit_y = 828 }
    set_variable = { APDC_reconstruction_needle_frame = 1 }
    if = { limit = { check_variable = { APDC_reconstruction = APDC_reconstruction_cap } }
        set_variable = { APDC_reconstruction_needle_frame = 2 }
    }
    set_variable = { APDC_reconstruction_fill_frame = 1 }
    if = { limit = { check_variable = { APDC_reconstruction_weekly < 0 } }
        set_variable = { APDC_reconstruction_fill_frame = 3 }
    }
    else_if = { limit = { check_variable = { APDC_reconstruction_weekly > 0 } check_variable = { APDC_reconstruction < APDC_reconstruction_cap } }
        set_variable = { APDC_reconstruction_fill_frame = 2 }
    }
    add_to_variable = { global.APDC_reconstruction_revision = 1 }
}
APDC_reconstruction_weekly_state = {
    APDC_reconstruction_preview = yes
    add_to_variable = { APDC_reconstruction = APDC_reconstruction_weekly }
    APDC_reconstruction_refresh = yes
}
# Story APIs: state scope, absolute requested_level or signed requested_delta.
APDC_reconstruction_set_level = {
    set_variable = { APDC_reconstruction = APDC_reconstruction_requested_level }
    APDC_reconstruction_refresh = yes
    add_to_variable = { global.APDC_reconstruction_revision = 1 }
}
APDC_reconstruction_change_level = {
    add_to_variable = { APDC_reconstruction = APDC_reconstruction_requested_delta }
    APDC_reconstruction_refresh = yes
    add_to_variable = { global.APDC_reconstruction_revision = 1 }
}
APDC_reconstruction_initialize = {
    if = { limit = { has_global_flag = APDC_pollution_ready_v1 NOT = { has_global_flag = APDC_reconstruction_ready_v1 } }
        every_state = {
            set_variable = { APDC_reconstruction = 100 }
            subtract_from_variable = { APDC_reconstruction = APDC_pollution }
            if = { limit = { check_variable = { APDC_pollution_status = 3 } } multiply_variable = { APDC_reconstruction = 0.8 } }
            else_if = { limit = { check_variable = { APDC_pollution_status = 4 } } multiply_variable = { APDC_reconstruction = 0.6 } }
            APDC_reconstruction_refresh = yes
        }
        set_global_flag = APDC_reconstruction_ready_v1
        add_to_variable = { global.APDC_reconstruction_revision = 1 }
    }
}
'''
    categories='\n'.join(f'    if = {{ limit = {{ has_state_category = {name} }} set_variable = {{ APDC_reconstruction_category_pct = {value*100:g} }} }}' for name,value in CATEGORIES.items())
    body = body.lstrip().replace('__CATEGORIES__', categories)
    body = body.replace('__POPULATION_REPAIR_PER_THOUSAND__', POPULATION_REPAIR_PER_THOUSAND)
    put(ROOT/'common/scripted_effects/APDC_reconstruction.txt', body)
    hook=ROOT/'common/scripted_effects/APDC_reconstruction_sources.txt'
    if not hook.exists():put(hook,'# State scope. Future sources add to APDC_reconstruction_weekly here.\nAPDC_reconstruction_add_weekly_sources = { }\n')
    put(ROOT/'common/modifier_definitions/APDC_reconstruction.txt','APDC_weekly_reconstruction_change = { color_type = good value_type = percentage category = state }\n')
    put(ROOT/'common/synchronized_dynamic_tokens/APDC_reconstruction.txt','APDC_weekly_reconstruction_change\n')
    put(ROOT/'common/dynamic_modifiers/APDC_reconstruction.txt','APDC_reconstruction_effect = {\n    enable = { always = yes }\n    # Omit icon to hide the native state-modifier entry.\n    local_factories = APDC_reconstruction_penalty\n    state_resources_factor = APDC_reconstruction_penalty\n}\n')

def ui():
    put(ROOT/'interface/APDC_reconstruction.gui',r'''guiTypes = {
containerWindowType = {
    name = "APDC_reconstruction_window" position = { x = 5 y = 5 } size = { width = 616 height = 889 } clipping = no
    instantTextboxType = { name = "reconstruction_weekly_title" position = { x = 524 y = 306 } font = "hoi_16mbs" text = "APDC_RECONSTRUCTION_WEEKLY_LABEL" maxWidth = 80 maxHeight = 24 format = center }
    instantTextboxType = { name = "reconstruction_weekly_value" position = { x = 524 y = 333 } font = "hoi_16mbs" text = "APDC_RECONSTRUCTION_WEEKLY_VALUE" maxWidth = 80 maxHeight = 24 format = center pdx_tooltip = "APDC_RECONSTRUCTION_WEEKLY_TOOLTIP" }
    containerWindowType = { name = "reconstruction_clip" position = { x = 537 y = 372 } size = { width = 50 height = 460 } clipping = yes
        iconType = { name = "reconstruction_fill" position = { x = 0 y = 460 } spriteType = "GFX_APDC_reconstruction_fill" alwaystransparent = yes }
    }
    iconType = { name = "reconstruction_hitbox" position = { x = 537 y = 372 } spriteType = "GFX_APDC_reconstruction_hitbox" pdx_tooltip = "APDC_RECONSTRUCTION_LEVEL_TOOLTIP" }
    iconType = { name = "reconstruction_needle" position = { x = 537 y = 828 } spriteType = "GFX_APDC_reconstruction_needle" alwaystransparent = yes }
    iconType = { name = "reconstruction_limit" position = { x = 528 y = 368 } spriteType = "GFX_APDC_reconstruction_limit" pdx_tooltip = "APDC_RECONSTRUCTION_CAP_TOOLTIP" }
    instantTextboxType = { name = "reconstruction_title" position = { x = 524 y = 843 } font = "hoi_24header" text = "APDC_RECONSTRUCTION_TITLE" maxWidth = 80 maxHeight = 35 format = center }
}
}
''')
    put(ROOT/'common/scripted_guis/APDC_reconstruction.txt',r'''scripted_gui = {
APDC_reconstruction_window = {
    context_type = selected_state_context window_name = "APDC_reconstruction_window" parent_window_token = selected_state_view
    dirty = global.APDC_reconstruction_revision visible = { has_variable = APDC_reconstruction }
    properties = {
        reconstruction_fill = { y = APDC_reconstruction_fill_y frame = APDC_reconstruction_fill_frame }
        reconstruction_needle = { y = APDC_reconstruction_needle_y frame = APDC_reconstruction_needle_frame }
        reconstruction_limit = { y = APDC_reconstruction_limit_y }
    }
}
}
''')
    defs=[]
    def defined(name,choices):
        defs.append('defined_text = { name = '+name+'\n'+''.join('text = { '+('trigger = { '+condition+' } ' if condition else '')+'localization_key = '+key+' }\n' for condition,key in choices)+'}\n')
    defined('APDC_reconstruction_pollution_effect',[('check_variable = { APDC_pollution > 0 }','APDC_RECONSTRUCTION_POLLUTION_EFFECT'),(None,'APDC_RECONSTRUCTION_EMPTY')])
    defined('APDC_reconstruction_effect_tooltip',[('check_variable = { APDC_reconstruction < 100 }','APDC_RECONSTRUCTION_EFFECTS'),(None,'APDC_RECONSTRUCTION_EMPTY')])
    defined('APDC_reconstruction_cap_source',[('check_variable = { APDC_pollution > 0 }','APDC_RECONSTRUCTION_CAP_SOURCE'),(None,'APDC_RECONSTRUCTION_EMPTY')])
    defined('APDC_reconstruction_category',[(f'has_state_category = {name}',name) for name in CATEGORIES])
    defined('APDC_reconstruction_status',[(f'check_variable = {{ APDC_pollution_status = {i} }}',f'APDC_RECONSTRUCTION_ZONE_{i}') for i in range(1,6)])
    defined('APDC_reconstruction_damage_source',[('NOT = { check_variable = { APDC_reconstruction_damage = 0 } }','APDC_RECONSTRUCTION_DAMAGE'),(None,'APDC_RECONSTRUCTION_EMPTY')])
    defined('APDC_reconstruction_category_source',[('NOT = { check_variable = { APDC_reconstruction_damage = 0 } } check_variable = { APDC_reconstruction_category_pct < 0 }','APDC_RECONSTRUCTION_CATEGORY_NEGATIVE'),('NOT = { check_variable = { APDC_reconstruction_damage = 0 } } check_variable = { APDC_reconstruction_category_pct > 0 }','APDC_RECONSTRUCTION_CATEGORY_POSITIVE'),(None,'APDC_RECONSTRUCTION_EMPTY')])
    defined('APDC_reconstruction_population', [('check_variable = { APDC_reconstruction_population_k < 1 }','APDC_RECONSTRUCTION_POP_UNITS'),('check_variable = { APDC_reconstruction_population_k < 1000 }','APDC_RECONSTRUCTION_POP_K'),('check_variable = { APDC_reconstruction_population_k < 1000000 }','APDC_RECONSTRUCTION_POP_M'),(None,'APDC_RECONSTRUCTION_POP_B')])
    defined('APDC_reconstruction_weekly_value',[('check_variable = { APDC_reconstruction_weekly > 0 }','APDC_RECONSTRUCTION_POSITIVE'),('check_variable = { APDC_reconstruction_weekly < 0 }','APDC_RECONSTRUCTION_NEGATIVE'),(None,'APDC_RECONSTRUCTION_ZERO')])
    put(ROOT/'common/scripted_localisation/APDC_reconstruction.txt','\n'.join(defs))
    zh={'APDC_RECONSTRUCTION_EMPTY':'','APDC_RECONSTRUCTION_TITLE':'重建度','APDC_RECONSTRUCTION_WEEKLY_LABEL':'每周变化',
        'APDC_RECONSTRUCTION_WEEKLY_VALUE':'[APDC_reconstruction_weekly_value]',
        'APDC_RECONSTRUCTION_POSITIVE':'§G+[?APDC_reconstruction_weekly|2]%§!','APDC_RECONSTRUCTION_NEGATIVE':'§R[?APDC_reconstruction_weekly|2]%§!','APDC_RECONSTRUCTION_ZERO':'§Y0.00%§!',
        'APDC_RECONSTRUCTION_POLLUTION_EFFECT':'\\n\\n§Y当前污染度效果：§!\\n重建度上限：§R-[?APDC_pollution|2]%§!',
        'APDC_RECONSTRUCTION_WEEKLY_TOOLTIP':'§Y每周重建度变化§![APDC_reconstruction_damage_source][APDC_reconstruction_category_source]\\n人口自然维修（§Y[APDC_reconstruction_population]§!）：§G+[?APDC_reconstruction_repair|2]%§!',
        'APDC_RECONSTRUCTION_DAMAGE':'\\n§Y[APDC_reconstruction_status]§!每周损坏：§R[?APDC_reconstruction_damage|2]%§!',
        'APDC_RECONSTRUCTION_CATEGORY_NEGATIVE':'\\n  §Y[APDC_reconstruction_category]§!：§G[?APDC_reconstruction_category_pct|2]%§!',
        'APDC_RECONSTRUCTION_CATEGORY_POSITIVE':'\\n  §Y[APDC_reconstruction_category]§!：§R+[?APDC_reconstruction_category_pct|2]%§!',
        'APDC_RECONSTRUCTION_CAP_TOOLTIP':'§Y重建度上限§!\\n[?APDC_reconstruction_cap|2]%[APDC_reconstruction_cap_source]',
        'APDC_RECONSTRUCTION_CAP_SOURCE':'\\n\\n污染度贡献：§R-[?APDC_pollution|2]%§!',
        'APDC_RECONSTRUCTION_LEVEL_TOOLTIP':'§Y当前重建度§!\\n[?APDC_reconstruction|2]%[APDC_reconstruction_effect_tooltip]',
        'APDC_RECONSTRUCTION_EFFECTS':'\\n\\n§Y当前污染度效果：§!\\n当地可用工厂数：§R[?APDC_reconstruction_penalty_pct|2]%§!\\n当地可用资源：§R[?APDC_reconstruction_penalty_pct|2]%§!',
        'APDC_weekly_reconstruction_change':'每周重建度变化','APDC_reconstruction_effect':'重建度'}
    for i,name in enumerate(['白区','绿区','黄区','红区','黑区'],1):zh[f'APDC_RECONSTRUCTION_ZONE_{i}']=name
    for suffix,unit in [('UNITS',''),('K','K'),('M','M'),('B','B')]:zh[f'APDC_RECONSTRUCTION_POP_{suffix}']='[?APDC_reconstruction_population_display|2]'+unit
    en=dict(zh)
    en.update(APDC_RECONSTRUCTION_TITLE='Reconstruction',APDC_RECONSTRUCTION_WEEKLY_LABEL='Weekly change',APDC_weekly_reconstruction_change='Weekly reconstruction change',APDC_reconstruction_effect='Reconstruction')
    en.update(APDC_RECONSTRUCTION_POLLUTION_EFFECT='\\n\\n§YCurrent pollution effects:§!\\nReconstruction limit: §R-[?APDC_pollution|2]%§!',
        APDC_RECONSTRUCTION_WEEKLY_TOOLTIP='§YWeekly reconstruction change§![APDC_reconstruction_damage_source][APDC_reconstruction_category_source]\\nNatural repairs from population (§Y[APDC_reconstruction_population]§!): §G+[?APDC_reconstruction_repair|2]%§!',
        APDC_RECONSTRUCTION_DAMAGE='\\n§Y[APDC_reconstruction_status]§! weekly damage: §R[?APDC_reconstruction_damage|2]%§!',
        APDC_RECONSTRUCTION_CAP_TOOLTIP='§YReconstruction limit§!\\n[?APDC_reconstruction_cap|2]%[APDC_reconstruction_cap_source]',
        APDC_RECONSTRUCTION_CAP_SOURCE='\\n\\nPollution contribution: §R-[?APDC_pollution|2]%§!',
        APDC_RECONSTRUCTION_LEVEL_TOOLTIP='§YCurrent reconstruction§!\\n[?APDC_reconstruction|2]%[APDC_reconstruction_effect_tooltip]',
        APDC_RECONSTRUCTION_EFFECTS='\\n\\n§YCurrent pollution effects:§!\\nLocal available factories: §R[?APDC_reconstruction_penalty_pct|2]%§!\\nLocal available resources: §R[?APDC_reconstruction_penalty_pct|2]%§!')
    for i,name in enumerate(['White zone','Green zone','Yellow zone','Red zone','Black zone'],1):en[f'APDC_RECONSTRUCTION_ZONE_{i}']=name
    for language in ('simp_chinese','english','french','german','spanish','braz_por','polish','russian','japanese','korean'):
        entries=zh if language=='simp_chinese' else en
        put(ROOT/f'localisation/{language}/APDC_reconstruction_l_{language}.yml',b'\xef\xbb\xbf'+('l_'+language+':\n'+''.join(f' {key}:0 "{value}"\n' for key,value in entries.items())).encode('utf-8'))
    import purification_tower
    if purification_tower.enabled():purification_tower.presentation(put)

def apply(folder=None,background=None):
    if folder:import_assets(folder,background)
    assert enabled(),'Import artwork first'
    population_history();backend();install_art();ui()
    import pollution
    dist=json.loads((ROOT/'tools/assets/pollution/initial_states.json').read_text('utf-8'))
    pollution.backend(dist);pollution.ui()
    print(json.dumps({'installed':True,'states':len(dist),'background':[616,889]},ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--apply',action='store_true');p.add_argument('--import-art',type=Path);p.add_argument('--background',type=Path);args=p.parse_args()
    if args.apply:apply(args.import_art,args.background)
    else:print(json.dumps({'installed':enabled()}))
