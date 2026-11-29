"""Independent state isolation walls, receiver-side diffusion and approved models."""
from pathlib import Path
import argparse, collections, hashlib, json, math, re, shutil, sys

ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/'tools/assets/isolation_wall'
REPORT=ROOT/'docs/isolation-wall/20261123'
BUILDING='APDC_isolation_wall'
sys.path.insert(0,str(ROOT/'tools/unit_overhaul'))
from cw import parse,walk,patches


def enabled():return (ROOT/'common/buildings/APDC_isolation_wall.txt').is_file()


def put(rel,data):
    p=Path(rel)
    if p.is_absolute():rel=p.relative_to(ROOT)
    else:rel=p;p=ROOT/rel
    data=data.encode('utf-8-sig' if p.suffix=='.yml' else 'utf8') if isinstance(data,str) else data
    if p.exists() and p.read_bytes()==data:return
    backup=Path((ROOT/'tools/.isolation-wall-backup').read_text('utf8').strip())
    original=backup/'original'/rel
    if p.exists() and not original.exists():
        original.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,original)
    manifest=backup/'writes.json'
    d=json.loads(manifest.read_text('utf8')) if manifest.exists() else {}
    d[rel.as_posix()]={'before':hashlib.sha256(original.read_bytes()).hexdigest() if original.exists() else None,
                     'after':hashlib.sha256(data).hexdigest()}
    p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    manifest.write_text(json.dumps(d,indent=2)+'\n','utf8')


def replace_effect(text,name,fn):
    node=next(n for n in parse(text) if n.key==name)
    old=text[node.start:node.end];new=fn(old)
    return patches(text,[(node.start,node.end,new)]) if new!=old else text


def append_effect(text,name,statement):
    def add(old):
        if statement in old:return old
        return old.rstrip()[:-1]+'    '+statement+'\n}'
    return replace_effect(text,name,add)


def extend_land_backend(text):
    def preview(old):
        if 'APDC_wall_prepare_receiver = yes' in old:return old
        old=old.replace('    set_variable = { APDC_pollution_diffusion = 0 }','    APDC_wall_prepare_receiver = yes\n    set_variable = { APDC_pollution_diffusion = 0 }',1)
        anchor='                # Discard each source below 0.01 percentage points; never round it up.'
        assert anchor in old
        old=old.replace(anchor,'                multiply_variable = { global.APDC_pollution_contribution = PREV.APDC_wall_pass_factor }\n'+anchor,1)
        anchor='    clamp_variable = { var = APDC_pollution_diffusion min = 0 max = APDC_pollution_headroom }'
        assert anchor in old
        return old.replace(anchor,'    multiply_temp_variable = { APDC_pollution_headroom = APDC_wall_pass_factor }\n'+anchor,1)
    text=replace_effect(text,'APDC_pollution_preview',preview)
    if 'APDC_pollution_apply_weekly_state = yes' not in text:
        text=append_effect(text,'APDC_pollution_weekly_tick','APDC_wall_models_refresh_all = yes')
    text=append_effect(text,'APDC_pollution_initialize','APDC_wall_initialize = yes')
    if 'APDC_pollution_apply_weekly_state = yes' not in text:
        text=append_effect(text,'APDC_pollution_set_level','APDC_wall_models_refresh_all = yes')
    import isolation_wall_preview
    if isolation_wall_preview.enabled():
        text=isolation_wall_preview.extend_land_backend(text)
    return text


def extend_sea_backend(text):
    def preview(old):
        if 'APDC_wall_pass_factor' in old:return old
        anchor='                multiply_temp_variable = { APDC_sea_land_contribution = 0.01 }'
        assert anchor in old
        return old.replace(anchor,anchor+'\n                multiply_temp_variable = { APDC_sea_land_contribution = APDC_wall_pass_factor }',1)
    text=replace_effect(text,'APDC_sea_pollution_preview_land',preview)
    if 'APDC_sea_pollution_refresh_selected = yes' not in text:
        text=append_effect(text,'APDC_sea_pollution_set_level','APDC_wall_models_refresh_all = yes')
    import isolation_wall_preview
    if isolation_wall_preview.enabled():
        text=isolation_wall_preview.extend_sea_backend(text)
    return text


def definitions(writer=put):
    put=writer
    put('common/synchronized_dynamic_tokens/APDC_isolation_wall.txt','APDC_isolation_wall\nAPDC_pollution_diffusion_factor\n')
    put('common/buildings/APDC_isolation_wall.txt','''buildings = {
 APDC_isolation_wall = {
  base_cost = 3000
  icon_frame = 33
  show_on_map = 0
  always_shown = yes
  hide_if_missing_tech = yes
  show_modifier = yes
  infrastructure_construction_effect = yes
  value = 0
  level_cap = { state_max = 10 }
  state_modifiers = {
   APDC_pollution_diffusion_factor = -0.1
  }
 }
}
''')
    put('common/modifier_definitions/APDC_isolation_wall.txt','''APDC_pollution_diffusion_factor = {
 color_type = bad
 value_type = percentage
 precision = 0
 category = state
}
''')
    put('common/technologies/APDC_isolation_wall.txt','''technologies = {
 APDC_isolation_wall_unlock = {
  allow = { always = no }
  research_cost = 1
  start_year = 2060
  enable_building = { building = APDC_isolation_wall level = 10 }
  ai_will_do = { factor = 0 }
 }
}
''')
    body='''# State scope. Only incoming diffusion is mitigated, not other weekly sources.
APDC_wall_prepare_receiver = {
 set_variable = { APDC_wall_pass_factor = building_level@APDC_isolation_wall }
 multiply_variable = { APDC_wall_pass_factor = -0.1 }
 add_to_variable = { APDC_wall_pass_factor = 1 }
 clamp_variable = { var = APDC_wall_pass_factor min = 0 max = 1 }
}
APDC_wall_unlock = {
 every_country = { limit = { APDC_country_is_active = yes NOT = { has_tech = APDC_isolation_wall_unlock } }
  set_technology = { APDC_isolation_wall_unlock = 1 popup = no }
 }
}
APDC_wall_initialize = {
 if = { limit = { has_global_flag = APDC_pollution_ready_v1 NOT = { has_global_flag = APDC_wall_ready_v1 } }
  APDC_wall_unlock = yes
  set_global_flag = APDC_wall_ready_v1
  APDC_wall_models_refresh_all = yes
  if = { limit = { NOT = { has_global_flag = APDC_pollution_caps_ready_v1 } }
   every_state = { APDC_pollution_preview = yes }
  }
  add_to_variable = { global.APDC_pollution_revision = 1 }
 }
}
APDC_wall_daily = {
 APDC_wall_unlock = yes
 if = { limit = { has_global_flag = APDC_pollution_ready_v1 }
  APDC_wall_initialize = yes
  # Old saves retain cached wall edges. Re-evaluate once with frontier rules
  # before reasserting display entities; no pollution/economy tick is replayed.
  if = { limit = { OR = { NOT = { has_global_flag = APDC_wall_frontier_ready_v1 } NOT = { has_global_flag = APDC_wall_facing_ready_v2 } } }
   APDC_wall_models_refresh_all = yes
  }
  set_temp_variable = { APDC_wall_changed = 0 }
  every_state = {
   if = { limit = { NOT = { check_variable = { APDC_wall_cached_level = building_level@APDC_isolation_wall } } }
    APDC_pollution_preview = yes
    set_variable = { global.APDC_wall_dirty = 1 }
   }
  }
  if = { limit = { check_variable = { global.APDC_wall_dirty > 0 } }
   APDC_wall_models_refresh_all = yes
   set_variable = { global.APDC_wall_dirty = 0 }
   add_to_variable = { global.APDC_pollution_revision = 1 }
  }
  # Display entities are not saved by the engine; cached native commands restore them.
  APDC_wall_models_reassert = yes
 }
}
'''
    import isolation_wall_preview
    if isolation_wall_preview.enabled():
        body=isolation_wall_preview.extend_wall_backend(body)
    import isolation_wall_province
    if isolation_wall_province.enabled():
        body=isolation_wall_province.extend_wall_backend(body)
    import isolation_wall_lakes
    if isolation_wall_lakes.enabled():
        body=isolation_wall_lakes.extend_wall_backend(body)
    from regional_weekly import wall_daily
    body=wall_daily(body)
    put('common/scripted_effects/APDC_isolation_wall.txt',body)
    actions = '''on_actions = {
 on_startup = { effect = { GER = { APDC_wall_unlock = yes APDC_wall_initialize = yes } } }
 on_daily_GER = { effect = { APDC_wall_daily = yes } }
}
'''
    put('common/on_actions/APDC_isolation_wall.txt',actions)
    for language in ('simp_chinese','english','french','german','spanish','braz_por','polish','russian','japanese','korean'):
        zh=language=='simp_chinese'
        strings={'APDC_isolation_wall':'隔离墙' if zh else 'Isolation Wall',
                 'APDC_isolation_wall_desc':'阻隔外部污染扩散的州级防护设施。' if zh else 'State defences against incoming pollution diffusion.',
                 'APDC_isolation_wall_unlock':'隔离墙建造许可' if zh else 'Isolation Wall Construction',
                 'APDC_pollution_diffusion_factor':'每周污染度扩散' if zh else 'Weekly pollution diffusion'}
        put(f'localisation/{language}/APDC_isolation_wall_l_{language}.yml',f'l_{language}:\n'+''.join(f' {k}:0 "{v}"\n' for k,v in strings.items()))


def install_history(topo):
    index=json.loads((ROOT/'tools/map_maintenance/baseline/current_state_files.json').read_text('utf8'))
    changes=[]
    for sid,level in topo['opening_states'].items():
        p=ROOT/'history/states'/index[sid];data=p.read_bytes();text=data.decode('utf8');state=parse(text)[0]
        hist=state.get('history');assert hist
        buildings=hist.get('buildings')
        if buildings:
            entry=buildings.get(BUILDING)
            if entry:
                assert int(entry.value)==level
                changes.append({'state':int(sid),'level':level,'category':state.val('state_category'),'file':p.relative_to(ROOT).as_posix()})
                continue
            at=buildings.value_end-1;addition='\t\t'+BUILDING+' = '+str(level)+'\n\t'
        else:
            at=hist.value_end-1;addition='\tbuildings = { '+BUILDING+' = '+str(level)+' }\n'
        new=text[:at]+addition+text[at:]
        assert new[:at]+new[at+len(addition):]==text
        put(p,new)
        changes.append({'state':int(sid),'level':level,'category':state.val('state_category'),'file':p.relative_to(ROOT).as_posix()})
    (REPORT/'opening-states.json').write_text(json.dumps(changes,ensure_ascii=False,indent=2)+'\n','utf8')


def tooltip_wrappers(writer=put):
    for language in ('simp_chinese','english','french','german','spanish','braz_por','polish','russian','japanese','korean'):
        p=ROOT/f'localisation/{language}/APDC_pollution_l_{language}.yml'
        text=p.read_text('utf-8-sig')
        pattern=r'(?m)^(\s*APDC_POLLUTION_WEEKLY_TOOLTIP:0 ")([^"\n]*)("\s*)$'
        m=re.search(pattern,text);assert m,p
        if m.group(2) not in ('[APDCWallWeeklyTooltip]','[APDCWallLiveWeeklyTooltip]'):
            text=text[:m.start(2)]+'[APDCWallWeeklyTooltip]'+text[m.end(2):]
            body=' APDC_POLLUTION_WEEKLY_BODY:0 "'+m.group(2)+'"\n'
            text=re.sub(r'(?m)^\s*APDC_POLLUTION_WEEKLY_BODY:0[^\n]*\n?','',text)
            text=text.rstrip()+'\n'+body
            writer(p,b'\xef\xbb\xbf'+text.encode('utf8'))
    writer(ROOT/'common/scripted_localisation/APDC_isolation_wall.txt','''defined_text = {
 name = APDCWallWeeklyTooltip
 text = {
  trigger = { OR = {
   check_variable = { APDC_pollution_weekly > 0 }
   check_variable = { APDC_pollution_weekly < 0 }
   check_variable = { APDC_pollution_sources^num > 0 }
   check_variable = { APDC_pollution_sea_sources^num > 0 }
  } }
  localization_key = APDC_POLLUTION_WEEKLY_BODY
 }
 text = { localization_key = APDC_POLLUTION_EMPTY }
}
''')
    import isolation_wall_preview
    if isolation_wall_preview.enabled():
        isolation_wall_preview.presentation(writer)


def adapt_state_panel(text):
    node=next(n for n in walk(parse(text)) if n.val('name')=='state_building_entries')
    changes=[]
    # The widened state-panel artwork fits six full 62px entry backgrounds.
    # Their opaque bounds are 60px wide; 61px pitch leaves a one-pixel gap.
    for field,value in [('max_slots_horizontal','6'),('slotsize','{ width = 61 height = 52 }')]:
        item=node.get(field);assert item
        changes.append((item.value_start,item.value_end,value))
    return patches(text,changes)


def icon_strip(writer=put):
    import io
    from PIL import Image
    base=Image.open(ROOT/'gfx/interface/buildings/APDC_building_icon_strip.dds').convert('RGBA')
    width=base.width//32;assert base.size==(width*32,width)
    im=Image.new('RGBA',(width*33,width))
    im.paste(base,(0,0));im.paste(Image.open(ASSETS/'icon.png').convert('RGBA').resize((width,width),Image.Resampling.LANCZOS),(width*32,0))
    stream=io.BytesIO();im.save(stream,format='DDS')
    writer(ROOT/'gfx/interface/buildings/APDC_wall_building_icon_strip.dds',stream.getvalue())
    icon=io.BytesIO();im.crop((width*32,0,width*33,width)).save(icon,format='DDS')
    writer(ROOT/'gfx/interface/buildings/APDC_isolation_wall_icon.dds',icon.getvalue())
    writer(ROOT/'interface/zzzz_APDC_isolation_wall.gfx','''spriteTypes = {
 spriteType = { name = "GFX_buildings_strip" textureFile = "gfx/interface/buildings/APDC_wall_building_icon_strip.dds" noOfFrames = 33 }
 spriteType = { name = "GFX_APDC_isolation_wall" textureFile = "gfx/interface/buildings/APDC_isolation_wall_icon.dds" }
}
''')


def spawn(entity,identity,x,z,y,rotation=0,scale=1,compact=False):
    # Engine z is an offset above its own terrain lookup, not map/buildings.txt Y.
    if compact:
        def number(value, precision=5):
            return value if isinstance(value,str) else f'{value:.{precision}f}'.rstrip('0').rstrip('.')
        offset = f' z = {number(y)}' if y else ''
        return (f'create_entity = {{ entity = {entity} id = {identity} x = {number(x)} y = {number(z)}{offset}'
                f' rotation = {number(rotation)} scale = {number(scale)} min_zoom = 700 }}\n')
    return f'create_entity = {{ entity = {entity} id = {identity} x = {x:.5f} y = {z:.5f} z = {y:.5f} rotation = {rotation:.5f} scale = {scale:.5f} min_zoom = 700 }}\n'


def models(topo,writer=put):
    put=writer
    assert topo.get('frontier_connection_version')==1,'Rebuild wall topology with current frontier contacts first.'
    from isolation_wall_geometry import slope_name,grounded_tile,FOOT_OFFSET
    from isolation_wall_facing import facing_cases,selection_code,rotation
    from isolation_wall_lakes import higher
    import isolation_wall_joints as joints
    joined=joints.configuration(topo,writer) if joints.enabled() else None
    packed=joints.packed_layout(joined,topo) if joined else None
    provinces=topo['provinces'];by_state=collections.defaultdict(list);edge_states=collections.defaultdict(list)
    body=['# Native cached commands. Geometry is shared; no per-frame script evaluation.',
          '# Joints v2: packed endpoint heights and tail fraction shared across slope meshes.' if joined else '# Grounding v1: z is a native terrain-relative offset; clipped-tail actors use their visible midpoint.']
    for pid,d in provinces.items():
        by_state[d['state']].append(pid)
        body.append(f'APDC_wall_create_p{pid} = {{')
        if joined:
            body.append('set_temp_variable = { APDC_wall_actor_yaw = 4 }')
            for mask,angle in d['angles'].items():
                angle=rotation({'rotation':angle},True)
                body.append(f'if = {{ limit = {{ check_variable = {{ APDC_wall_pmask_{pid} = {mask} }} }} '
                            f'set_temp_variable = {{ APDC_wall_actor_yaw = {angle:.5f} }} }}')
            actor=spawn('APDC_wall_joint_pillar_entity',11000000+int(pid),d['x'],d['z'],0,
                        'APDC_wall_actor_yaw',joints.scale(joined['pillars'][pid]),compact=True)
            body.append('if = { limit = { check_variable = { APDC_wall_actor_yaw < 4 } } '+actor+'}')
            body.append('}')
            continue
        for mask,angle in d['angles'].items():
            body.append(f'if = {{ limit = {{ check_variable = {{ APDC_wall_pmask_{pid} = {mask} }} }} '
                        +spawn('APDC_wall_pillar_entity',11000000+int(pid),d['x'],d['z'],FOOT_OFFSET,
                               rotation({'rotation':angle},True))+'}')
        body.append('}')
    for e in topo['connections']:
        edge_states[e['state']].append(e)
        body.append(f'APDC_wall_create_e{e["id"]} = {{')
        facing=facing_cases(topo,e);directions={c['reverse'] for c in facing}
        def create(reverse):
            for tile in e['tiles']:
                if joined:
                    a,b=joined['tiles'][str(tile['id'])]
                    h0,h1=(b,a) if reverse else (a,b)
                    placement=grounded_tile(e,tile,topo['width'],reverse=reverse)
                    entity,encoded=joints.packed_wall(h0,h1,tile['fraction'],packed)
                    body.append(spawn(entity,tile['id'],placement['x'],placement['z'],0,rotation(e,reverse),encoded,compact=True))
                    continue
                slope=-tile['slope'] if reverse else tile['slope']
                name='APDC_wall_tile_'+slope_name(slope)+('_tail' if tile['fraction']<.99999 else '')+'_entity'
                placement=grounded_tile(e,tile,topo['width'],reverse=reverse)
                body.append(spawn(name,tile['id'],placement['x'],placement['z'],placement['offset'],rotation(e,reverse),tile['fraction']))
        if len(directions)>1:
            body.append(f'if = {{ limit = {{ has_state_flag = APDC_wall_rev_e{e["id"]} }}');create(True)
            body.append('} else = {');create(False);body.append('}')
        else:create(next(iter(directions),False))
        body.append('}')
        body.append(f'APDC_wall_destroy_e{e["id"]} = {{'+' '.join('destroy_entity = '+str(t['id']) for t in e['tiles'])+'}')
    body.append('APDC_wall_models_update_pillars = {')
    for sid,pids in sorted(by_state.items()):
        body.append(f'{sid} = {{ set_variable = {{ APDC_wall_cached_level = building_level@APDC_isolation_wall }}\n if = {{ limit = {{ check_variable = {{ APDC_wall_cached_level > 0 }} }} set_state_flag = APDC_wall_models_enabled')
        for pid in pids:
            d=provinces[pid];body.append('set_temp_variable = { APDC_wall_new_mask = 0 }')
            for i,key in enumerate(d['groups']):
                cond=higher(key)
                body.append(f'if = {{ limit = {{ {cond} }} add_to_temp_variable = {{ APDC_wall_new_mask = {1<<i} }} }}')
            body.append(f'''if = {{ limit = {{ NOT = {{ check_variable = {{ APDC_wall_pmask_{pid} = APDC_wall_new_mask }} }} }}
 set_variable = {{ APDC_wall_pmask_{pid} = APDC_wall_new_mask }}
 if = {{ limit = {{ check_variable = {{ APDC_wall_new_mask > 0 }} }} set_state_flag = APDC_wall_p{pid} APDC_wall_create_p{pid} = yes }}
 else = {{ destroy_entity = {11000000+int(pid)} clr_state_flag = APDC_wall_p{pid} }}
}}''')
        body.append('} else = { clr_state_flag = APDC_wall_models_enabled')
        for pid in pids:body.append(f'if = {{ limit = {{ has_state_flag = APDC_wall_p{pid} }} destroy_entity = {11000000+int(pid)} clr_state_flag = APDC_wall_p{pid} set_variable = {{ APDC_wall_pmask_{pid} = 0 }} }}')
        body.append('} }')
    body.append('}')
    body.append('APDC_wall_models_update_edges = {')
    for sid,edges in sorted(edge_states.items()):
        body.append(f'{sid} = {{')
        for e in edges:
            a,b=e['a'],e['b'];sa,sb=provinces[str(a)]['state'],provinces[str(b)]['state'];i=e['id']
            def receiver_higher(sid,source):
                test=higher(source)
                return f'{sid} = {{ {test} }}'
            cases=['AND = { '+receiver_higher(sa,g)+' '+receiver_higher(sb,h)+' }' for g,h in e['frontier_terms']]
            contact='OR = { '+' '.join(cases)+' }' if cases else 'always = no'
            directions={case['reverse'] for case in facing_cases(topo,e)}
            if len(directions)<=1:
                reverse=next(iter(directions),False)
                differs=f'NOT = {{ has_state_flag = APDC_wall_rev_e{i} }}' if reverse else f'has_state_flag = APDC_wall_rev_e{i}'
                update='set_state_flag' if reverse else 'clr_state_flag'
                body.append(f'''if = {{ limit = {{ {sa} = {{ has_state_flag = APDC_wall_p{a} }} {sb} = {{ has_state_flag = APDC_wall_p{b} }} {contact} }}
 if = {{ limit = {{ OR = {{ NOT = {{ has_state_flag = APDC_wall_e{i} }} {differs} }} }}
  {update} = APDC_wall_rev_e{i} set_state_flag = APDC_wall_e{i} APDC_wall_create_e{i} = yes
 }}
}} else = {{ if = {{ limit = {{ has_state_flag = APDC_wall_e{i} }} APDC_wall_destroy_e{i} = yes clr_state_flag = APDC_wall_e{i} }} clr_state_flag = APDC_wall_rev_e{i} }}''')
                continue
            body.append(f'''if = {{ limit = {{ {sa} = {{ has_state_flag = APDC_wall_p{a} }} {sb} = {{ has_state_flag = APDC_wall_p{b} }} {contact} }}
 {selection_code(topo,e)}
 if = {{ limit = {{ OR = {{ NOT = {{ has_state_flag = APDC_wall_e{i} }}
   AND = {{ check_variable = {{ APDC_wall_wanted_reverse > 0 }} NOT = {{ has_state_flag = APDC_wall_rev_e{i} }} }}
   AND = {{ check_variable = {{ APDC_wall_wanted_reverse = 0 }} has_state_flag = APDC_wall_rev_e{i} }}
  }} }}
  if = {{ limit = {{ check_variable = {{ APDC_wall_wanted_reverse > 0 }} }} set_state_flag = APDC_wall_rev_e{i} }}
  else = {{ clr_state_flag = APDC_wall_rev_e{i} }}
  set_state_flag = APDC_wall_e{i} APDC_wall_create_e{i} = yes
 }}
}} else = {{ if = {{ limit = {{ has_state_flag = APDC_wall_e{i} }} APDC_wall_destroy_e{i} = yes clr_state_flag = APDC_wall_e{i} }} clr_state_flag = APDC_wall_rev_e{i} }}''')
        body.append('}')
    body.append('}')
    body.append('APDC_wall_models_refresh_all = { if = { limit = { has_global_flag = APDC_pollution_ready_v1 } every_state = { set_variable = { APDC_wall_cached_level = building_level@APDC_isolation_wall } } APDC_wall_models_update_pillars = yes APDC_wall_models_update_edges = yes set_global_flag = APDC_wall_frontier_ready_v1 set_global_flag = APDC_wall_facing_ready_v2 } }')
    body.append('APDC_wall_models_reassert = {')
    for sid,pids in sorted(by_state.items()):
        body.append(f'{sid} = {{ if = {{ limit = {{ has_state_flag = APDC_wall_models_enabled }}')
        for pid in pids:body.append(f'if = {{ limit = {{ has_state_flag = APDC_wall_p{pid} }} APDC_wall_create_p{pid} = yes }}')
        for e in edge_states[sid]:body.append(f'if = {{ limit = {{ has_state_flag = APDC_wall_e{e["id"]} }} APDC_wall_create_e{e["id"]} = yes }}')
        body.append('} }')
    body.append('}')
    text='\n'.join(body)+'\n'
    import isolation_wall_province
    if isolation_wall_province.enabled():
        text=isolation_wall_province.extend_models(text)
    import isolation_wall_lakes
    if topo.get('lake_frontier_version'):
        text=isolation_wall_lakes.extend_models(text)
    from map_model_refresh import WALL_EFFECT, batch_restore_effect
    text = batch_restore_effect(text, WALL_EFFECT, {int(sid) for sid in topo['opening_states']})
    from regional_weekly import INCREMENTAL_FILE, wall_models, wall_runtime
    text = wall_models(text, topo)
    put(INCREMENTAL_FILE.as_posix(), wall_runtime(topo))
    put('common/scripted_effects/APDC_isolation_wall_models.txt',text)


def install():
    import isolation_wall_geometry as geo
    import isolation_wall_joints as joints
    from startup_memory import legacy_wall_asset
    topo=json.loads((ASSETS/'topology.json').read_text('utf8'));assert topo['coastal_models']
    definitions();install_history(topo)
    for p in geo.STAGE.rglob('*'):
        if p.is_file() and not (joints.enabled() and legacy_wall_asset(p.relative_to(geo.STAGE))):
            put(p.relative_to(geo.STAGE),p.read_bytes())
    if joints.enabled():joints.build_assets(joints.configuration(topo,put),put)
    models(topo)
    import isolation_wall_lakes
    if topo.get('lake_frontier_version'):isolation_wall_lakes.install_runtime(topo,put)
    put('gfx/FX/pdxmesh.shader',geo.shader((ROOT/'gfx/FX/pdxmesh.shader').read_text('utf8')))
    for rel,fn in [('common/scripted_effects/APDC_pollution.txt',extend_land_backend),('common/scripted_effects/APDC_sea_pollution.txt',extend_sea_backend)]:put(rel,fn((ROOT/rel).read_text('utf8')))
    tooltip_wrappers();icon_strip()
    put('interface/countrystateview.gui',adapt_state_panel((ROOT/'interface/countrystateview.gui').read_text('utf8')))
    put('tools/assets/isolation_wall/runtime.json',json.dumps({'version':5 if joints.enabled() else 4,'joint_version':3 if joints.enabled() else 0,'frontier_connection_version':1,'grounding_version':1,'facing_version':2,'handedness_version':1,'per_level_diffusion_reduction':.1,'threshold_after_reduction':True,'independent_cap':10,'base_cost':3000,'coastal_models':True,'initial_land_contacts_only':True,'source_model':'art_source/isolation_wall/APDC_isolation_wall.blend'},indent=2)+'\n')
    print('ISOLATION_WALL_INSTALLED',len(topo['opening_states']),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--apply',action='store_true');p.add_argument('--topology',action='store_true');a=p.parse_args()
    if a.topology:
        from isolation_wall_geometry import topology
        topology()
    elif a.apply:install()
    else:print(json.dumps({'installed':enabled()}))


if __name__=='__main__':main()
