"""Independent state decision runtime and native-layout presentation compiler."""
from pathlib import Path
import json
import re
import sys
import io
ROOT=Path(__file__).resolve().parents[1]
GAME=Path('D:/SteamLibrary/steamapps/common/Hearts of Iron IV')
ASSETS=ROOT/'tools/assets/state_decisions'
REPORT=ROOT/'docs/state-decisions/20261122-independent'
sys.path.insert(0,str(ROOT/'tools'))
from pollution import parse,walk,patches,write_json
from state_decisions import put

def block(key,body):return key+' = {\n'+body+'\n}\n'
def ck(key,value,op='='):
    comparisons={'>=':'greater_than_or_equals','<=':'less_than_or_equals','!=':'not_equals'}
    if op in comparisons:return f'check_variable = {{ var = {key} value = {value} compare = {comparisons[op]} }}'
    return f'check_variable = {{ {key} {op} {value} }}'
def sv(key,value):return f'set_variable = {{ {key} = {value} }}\n'
def add(key,value):return f'add_to_variable = {{ {key} = {value} }}\n'
def iff(cond,yes,no=''):return block('if',block('limit',cond)+yes)+(block('else',no) if no else '')
def raw(text,node,key,default=''):
    n=node.get(key)
    return text[n.value_start+1:n.value_end-1].strip() if n and n.children else (n.value.strip('"') if n and n.value is not None else default)

def definitions(path=None):
    p=Path(path or ASSETS/'definitions.txt');text=p.read_text('utf-8-sig');items=[]
    fields={'id','icon','name','desc','priority','cost','days_remove','days_re_enable','fire_only_once','allowed','visible','available','modifier','complete_effect','remove_effect','cancel_trigger','cancel_effect','remove_trigger','finish_available','cancel_if_not_visible','days_mission_timeout','activation','timeout_effect','is_good','selectable_mission','custom_cost_trigger','custom_cost_text','ai_will_do','ai_hint_pp_cost','target_root_trigger','target_trigger','targeted_modifier','targets','target_array','targets_dynamic','state_target','highlight_states','on_map_mode','fixed_random_seed','cosmetic_tag','cosmetic_ideology','war_with_on_remove','war_with_target_on_remove','war_with_target_on_timeout','war_with_on_complete'}
    for n in parse(text):
        unknown={c.key for c in n.children}-fields
        if unknown:raise ValueError((n.key,'Unsupported fields',unknown))
        d={k:raw(text,n,k) for k in fields if n.get(k)};d['key']=n.key;d['id']=int(d['id'])
        for k in ('cost','days_remove','days_re_enable','days_mission_timeout','priority'):d[k]=float(d.get(k,'0'))
        d['mods']={m.key:m.value for m in n.get('modifier').children} if n.get('modifier') else {}
        d['civs']=float(d['mods'].get('civilian_factory_use',0));d['mission']=d['days_mission_timeout']>0
        restricted={'highlight_states','on_map_mode','targeted_modifier','fixed_random_seed','cosmetic_tag','cosmetic_ideology','war_with_on_remove','war_with_target_on_remove','war_with_target_on_timeout','war_with_on_complete'}
        if restricted.intersection(d):raise ValueError((n.key,'This independent renderer cannot silently emulate these engine-bound fields',sorted(restricted.intersection(d))))
        items.append(d)
    assert len({d['id'] for d in items})==len(items),'Duplicate permanent state-decision IDs'
    return sorted(items,key=lambda d:(-d['priority'],d['id']))

def arr(name,i):return f'APDC_sd_{name}^{i}'
def status(i,v):return ck(arr('status',i),v)
def current(i):return f'var:{arr("actor",i)}'

def runtime(items):
    effects=[];triggers=[];mods=sorted({m for d in items for m in d['mods']})
    day='''set_variable = { global.APDC_sd_today = global.date }
divide_variable = { global.APDC_sd_today = 0.00024 }
set_variable = { global.APDC_sd_day_raw = global.APDC_sd_today }
round_variable = global.APDC_sd_today
if = { limit = { check_variable = { global.APDC_sd_today > global.APDC_sd_day_raw } } subtract_from_variable = { global.APDC_sd_today = 1 } }
'''
    effects.append(block('APDC_sd_refresh_day',day))
    owner='is_owned_by = ROOT is_controlled_by = ROOT hidden_trigger = { ROOT = { APDC_country_is_active = yes } }'
    for d in items:
        i=d['id'];prefix=f'APDC_sd_{i}';ready=status(i,0);ongoing=f'OR = {{ {status(i,1)} {status(i,2)} }}'
        condition=d.get('available','always = yes')
        target_filter=''
        if d.get('targets'):
            targets=d['targets'].split()
            if not targets or not all(t.isdigit() for t in targets):raise ValueError((d['key'],'State targets must be numeric state IDs',targets))
            target_filter+='OR = { '+''.join('state = '+t+' ' for t in targets)+' }\n'
        if d.get('target_array'):target_filter+='is_in_array = { array = '+d['target_array']+' value = THIS }\n'
        if d.get('target_root_trigger'):target_filter+='ROOT = { '+d['target_root_trigger']+' }\n'
        target_filter+=d.get('target_trigger','')
        if d.get('state_target') not in (None,'yes','any','any_owned_state','any_controlled_state'):target_filter+='\nis_on_continent = '+d['state_target']
        triggers.extend([
            block(prefix+'_allowed',d.get('allowed','always = yes')+'\n'+target_filter),
            block(prefix+'_visible',d.get('visible','always = yes')+'\nNOT = { '+status(i,4)+' }'),
            block(prefix+'_requirements',owner+'\n'+condition+'\n'+d.get('custom_cost_trigger','always = yes')),
            block(prefix+'_can_take',owner+'\n'+prefix+'_allowed = yes\n'+prefix+'_visible = yes\n'+prefix+'_requirements = yes\n'+(f'OR = {{ {ready} {status(i,2)} }}' if d.get('selectable_mission')=='yes' else ready)+'\n'+(f'ROOT = {{ {ck("political_power",d["cost"],">=")} }}' if d['cost']>0 else '')+'\n'+(f'ROOT = {{ {ck("num_of_civilian_factories_available_for_projects",d["civs"],">=")} }}' if d['civs']>0 else ''))
        ])
        for key in ('complete_effect','remove_effect','timeout_effect','cancel_effect'):
            effects.append(block(prefix+'_'+key,d.get(key,'')))
        end=(sv(arr('end',i),'global.APDC_sd_today')+add(arr('end',i),d['days_remove'])) if d['days_remove']>0 else sv(arr('end',i),-1)
        enlist=iff('NOT = { is_in_array = { array = global.APDC_sd_active_states value = THIS } }','add_to_array = { array = global.APDC_sd_active_states value = THIS }\n')
        finish_status=sv(arr('status',i),4 if d.get('fire_only_once')=='yes' else 3 if d['days_re_enable']>0 else 0)
        if d['days_re_enable']>0:finish_status+=sv(arr('cooldown_end',i),'global.APDC_sd_today')+add(arr('cooldown_end',i),d['days_re_enable'])+enlist
        leave=finish_status+add(arr('completions',i),1)+'APDC_sd_refresh_country_modifiers = yes\nAPDC_sd_refresh_state = yes\n'
        completion = prefix+'_remove_effect = yes\n'+leave
        if finish_available := d.get('finish_available'):
            completion = iff(finish_available, completion, prefix+'_cancel = yes\n')
        effects.append(block(prefix+'_finish', completion))
        effects.append(block(prefix+'_timeout',prefix+'_timeout_effect = yes\n'+finish_status+'APDC_sd_refresh_country_modifiers = yes\nAPDC_sd_refresh_state = yes\n'))
        effects.append(block(prefix+'_cancel',prefix+'_cancel_effect = yes\n'+sv(arr('status',i),4 if d.get('fire_only_once')=='yes' else 0)+'APDC_sd_refresh_country_modifiers = yes\nAPDC_sd_refresh_state = yes\n'))
        start='APDC_sd_refresh_day = yes\n'+sv(arr('actor',i),'ROOT')+sv(arr('started',i),'global.APDC_sd_today')
        if d['cost']>0:start+=f'ROOT = {{ add_political_power = {-d["cost"]} }}\n'
        start+=prefix+'_complete_effect = yes\n'+add(arr('times_taken',i),1)
        if d['days_remove']!=0:start+=sv(arr('status',i),1)+end+enlist
        else:start+=finish_status
        start+='APDC_sd_refresh_country_modifiers = yes\nAPDC_sd_refresh_state = yes\n'
        if d['mission']:
            # A selectable mission completes by taking it; an automatic mission
            # is never click-enabled. It may then enter its days_remove period.
            mission_start='APDC_sd_refresh_day = yes\n'+sv(arr('actor',i),'ROOT')+sv(arr('status',i),2)+sv(arr('started',i),'global.APDC_sd_today')+sv(arr('end',i),'global.APDC_sd_today')+add(arr('end',i),d['days_mission_timeout'])+enlist+'APDC_sd_refresh_country_modifiers = yes\nAPDC_sd_refresh_state = yes\n'
            effects.append(block(prefix+'_activate_mission',iff(prefix+'_allowed = yes '+ready,mission_start)))
        if d['mission'] and d.get('selectable_mission')!='yes':triggers[-1]=block(prefix+'_can_take','always = no')
        effects.append(block(prefix+'_take','ROOT = { APDC_sd_initialize_country = yes }\nAPDC_sd_initialize_state = yes\n'+iff(prefix+'_can_take = yes',start)))
        cancels=d.get('cancel_trigger','always = no')
        if d.get('cancel_if_not_visible')=='yes':cancels='OR = { '+cancels+' NOT = { '+d.get('visible','always = yes')+' } }'
        active_tick=iff('OR = { NOT = { is_owned_by = ROOT } '+cancels+' }',prefix+'_cancel = yes\n',iff(status(i,1),iff('OR = { '+(ck(arr('end',i),'global.APDC_sd_today','<=') if d['days_remove']>0 else 'always = no')+' '+d.get('remove_trigger','always = no')+' }',prefix+'_finish = yes\n')))
        if d['mission']:
            mission_tick=iff(condition,start if d['days_remove']>0 else prefix+'_complete_effect = yes\n'+leave,iff(ck(arr('end',i),'global.APDC_sd_today','<='),prefix+'_timeout = yes\n')) if d.get('selectable_mission')!='yes' else iff(ck(arr('end',i),'global.APDC_sd_today','<='),prefix+'_timeout = yes\n')
            active_tick+=iff(status(i,2),mission_tick)
        tick=iff(ongoing,active_tick)+iff(status(i,3)+' '+ck(arr('cooldown_end',i),'global.APDC_sd_today','<='),sv(arr('status',i),0))
        effects.append(block(prefix+'_tick',tick))
    aggregate=sv('global.APDC_sd_aggregate_actor','ROOT')+''.join(sv('global.APDC_sd_total_'+m,0) for m in mods)
    inner=''
    for d in items:
        i=d['id'];cond=f'OR = {{ {status(i,1)} {status(i,2)} }} '+current(i)+' = { tag = var:global.APDC_sd_aggregate_actor }'
        inner+=iff(cond,''.join(add('global.APDC_sd_total_'+m,v) for m,v in d['mods'].items()))
    effects.append(block('APDC_sd_accumulate_state_modifiers',inner))
    effects.append(block('APDC_sd_apply_country_modifiers',''.join(sv('APDC_sd_total_'+m,'global.APDC_sd_total_'+m) for m in mods)+'remove_dynamic_modifier = { modifier = APDC_sd_ongoing } add_dynamic_modifier = { modifier = APDC_sd_ongoing }'))
    aggregate+=block('for_each_scope_loop','array = global.APDC_sd_active_states\nAPDC_sd_accumulate_state_modifiers = yes')
    aggregate+='var:global.APDC_sd_aggregate_actor = { APDC_sd_apply_country_modifiers = yes }\n'
    effects.append(block('APDC_sd_refresh_country_modifiers',aggregate))
    rows='clear_array = APDC_sd_list\n'
    for d in items:
        i=d['id'];p=f'APDC_sd_{i}'
        rows+=iff(f'{p}_allowed = yes {p}_visible = yes NOT = {{ {status(i,3)} }}','add_to_array = { array = APDC_sd_list value = '+str(i)+' }\n')
        active=f'OR = {{ {status(i,1)} {status(i,2)} }}'
        duration=d['days_mission_timeout'] if d['mission'] else d['days_remove'] or 1
        rows+=iff(active,sv(arr('remaining',i),arr('end',i))+f'subtract_from_variable = {{ {arr("remaining",i)} = global.APDC_sd_today }}\n'+f'clamp_variable = {{ var = {arr("remaining",i)} min = 0 max = 99999 }}\n'+sv('APDC_sd_progress_calc',arr('remaining',i))+f'divide_variable = {{ APDC_sd_progress_calc = {duration:g} }}\n'+'multiply_variable = { APDC_sd_progress_calc = -502 }\nclamp_variable = { var = APDC_sd_progress_calc min = -502 max = 0 }\n'+sv(arr('progress_x',i),'APDC_sd_progress_calc'))
        rows+=sv(arr('progress_inverse',i),arr('progress_x',i))+f'multiply_variable = {{ {arr("progress_inverse",i)} = -1 }}\n'
        rows+=sv(arr('progress_fill_x',i),arr('progress_x',i))+add(arr('progress_fill_x',i),9)
        rows+=sv(arr('progress_mask_x',i),arr('progress_x',i))+add(arr('progress_mask_x',i),502)
        rows+=iff(ck(arr('track_frame',i),0),sv(arr('track_frame',i),2))
        rows+=sv(arr('timer_frame',i),1)+iff(ck(arr('remaining',i),30,'<='),sv(arr('timer_frame',i),2))
    rows+=iff(status(1,1),'set_state_flag = APDC_sd_development_active\n'+sv('APDC_sd_remaining',arr('remaining',1)),'clr_state_flag = APDC_sd_development_active\n') if any(d['id']==1 for d in items) else ''
    rows+=add('APDC_sd_dirty',1)
    effects.append(block('APDC_sd_refresh_state',rows))
    effects.append(block('APDC_sd_take_development','APDC_sd_1_take = yes'))
    development_close = 'clear_variable = APDC_upgrade_open\n' if (ROOT/'tools/assets/state_upgrades/runtime.json').exists() else ''
    if (ROOT/'common/scripted_effects/APDC_state_specialization.txt').is_file():
        development_close += 'clear_variable = APDC_spec_open\n'
    effects.append(block('APDC_sd_toggle_drawer','APDC_sd_refresh_day = yes\nROOT = { APDC_sd_initialize_country = yes }\nAPDC_sd_initialize_state = yes\n'+iff('APDC_sd_entry_available = yes',iff('has_variable = APDC_sd_open','clear_variable = APDC_sd_open\n',development_close+sv('APDC_sd_open',1))+'APDC_sd_refresh_state = yes\n')))
    entry=owner+'\nOR = { '+''.join(f'AND = {{ APDC_sd_{d["id"]}_allowed = yes APDC_sd_{d["id"]}_visible = yes NOT = {{ {status(d["id"],3)} }} }} ' for d in items)+' }'
    triggers.append(block('APDC_sd_entry_available',entry))
    effects.append(block('APDC_sd_initialize_world','if = { limit = { NOT = { has_global_flag = APDC_sd_independent_world_v2 } } clear_array = global.APDC_sd_active_states set_global_flag = APDC_sd_independent_world_v2 }'))
    migrate='''APDC_sd_initialize_world = yes
if = { limit = { has_state_flag = APDC_sd_development_active NOT = { has_state_flag = APDC_sd_independent_state_v2 } }
 set_variable = { global.APDC_sd_legacy_id = APDC_sd_state_id }
 var:APDC_sd_actor = { meta_effect = { text = { remove_decision = APDC_sd_develop_[ID] } ID = "[?global.APDC_sd_legacy_id|0..]" } }
 if = { limit = { is_owned_by = var:APDC_sd_actor }
  set_variable = { APDC_sd_status^1 = 1 }
  set_variable = { APDC_sd_actor^1 = APDC_sd_actor }
  set_variable = { APDC_sd_end^1 = APDC_sd_end_day }
  if = { limit = { NOT = { is_in_array = { array = global.APDC_sd_active_states value = THIS } } } add_to_array = { array = global.APDC_sd_active_states value = THIS } }
 }
}
set_state_flag = APDC_sd_independent_state_v2
APDC_sd_refresh_state = yes
'''
    effects.append(block('APDC_sd_initialize_state',migrate))
    effects.append(block('APDC_sd_initialize_country','APDC_sd_initialize_world = yes\n'+iff('NOT = { has_country_flag = APDC_sd_independent_v2 }','APDC_sd_refresh_day = yes\n'+block('every_owned_state','APDC_sd_initialize_state = yes')+'set_country_flag = APDC_sd_independent_v2\nAPDC_sd_refresh_country_modifiers = yes\n')))
    # Daily events establish ROOT as the actual actor, even when called from a
    # global on_action. Only active/cooldown states are ticked, not the whole map.
    actor_test=lambda d:'OR = { '+status(d['id'],1)+' '+status(d['id'],2)+' '+status(d['id'],3)+' } '+current(d['id'])+' = { tag = var:global.APDC_sd_daily_actor }'
    active_work=''.join(iff(actor_test(d),f'APDC_sd_{d["id"]}_tick = yes\n') for d in items)+'APDC_sd_refresh_state = yes\n'
    dispatch=iff('OR = { '+''.join('AND = { '+actor_test(d)+' }' for d in items)+' }',sv('global.APDC_sd_tick_target','THIS')+'var:global.APDC_sd_daily_actor = { country_event = { id = APDC_sd.2 } }\n')
    effects.append(block('APDC_sd_dispatch_state_tick',dispatch))
    effects.append(block('APDC_sd_tick_selected_state',active_work))
    tick='APDC_sd_initialize_country = yes\nAPDC_sd_refresh_day = yes\n'+sv('global.APDC_sd_daily_actor','THIS')+block('for_each_scope_loop','array = global.APDC_sd_active_states\nAPDC_sd_dispatch_state_tick = yes')
    # Optional mission activations and AI are authored per definition.
    auto=''
    for d in items:
        i=d['id']
        if d.get('activation'):auto+=block('every_owned_state',iff(status(i,0)+' '+d['activation'],f'APDC_sd_{i}_activate_mission = yes\n'))
    tick+=auto
    ai_body=''
    for d in items:
        s=d.get('ai_will_do','factor = 0');nodes=parse(s)
        if len(nodes)==1 and nodes[0].key=='factor' and float(nodes[0].value)==0:continue
        weight=next((n.value for n in nodes if n.key in ('factor','base')),'1')
        calculate=sv('APDC_sd_ai_weight',weight)
        for n in nodes:
            if n.key!='modifier':continue
            cond='\n'.join(s[c.start:c.end] for c in n.children if c.key not in ('factor','add'))
            adjustment=''.join((f'multiply_variable = {{ APDC_sd_ai_weight = {c.value} }}\n' if c.key=='factor' else add('APDC_sd_ai_weight',c.value)) for c in n.children if c.key in ('factor','add'))
            calculate+=iff(cond or 'always = yes',adjustment)
        calculate+='clamp_variable = { var = APDC_sd_ai_weight min = 0 max = 100 }\n'+block('random',f'chance = APDC_sd_ai_weight\nAPDC_sd_{d["id"]}_take = yes')
        ai_body+=iff(f'APDC_sd_{d["id"]}_can_take = yes',calculate)
    if ai_body:
        effects.append(block('APDC_sd_ai_state',ai_body))
        tick+=iff('is_ai = yes',block('every_owned_state','APDC_sd_ai_state = yes'))
    effects.append(block('APDC_sd_country_daily',tick))
    keep='OR = { '+''.join(status(d['id'],v)+' ' for d in items for v in (1,2,3))+' }'
    effects.append(block('APDC_sd_keep_active_state',iff(keep,'add_to_array = { array = global.APDC_sd_next_active_states value = THIS }\n')))
    prune='clear_array = global.APDC_sd_next_active_states\n'+block('for_each_scope_loop','array = global.APDC_sd_active_states\nAPDC_sd_keep_active_state = yes')+'clear_array = global.APDC_sd_active_states\n'+block('for_each_scope_loop','array = global.APDC_sd_next_active_states\nadd_to_array = { array = global.APDC_sd_active_states value = THIS }')
    effects.append(block('APDC_sd_prune_states',prune))
    # Public equivalents of activate/remove/cancel and day-change operations.
    for name,suffix in [('take','take'),('activate_mission','activate_mission'),('cancel','cancel'),('finish','finish')]:
        eligible=[d for d in items if name!='activate_mission' or d['mission']]
        body=''.join(iff(ck('APDC_sd_requested_id',d['id'])+(' OR = { '+status(d['id'],1)+' '+status(d['id'],2)+' }' if name in ('cancel','finish') else ''),f'APDC_sd_{d["id"]}_{suffix} = yes\n') for d in eligible)
        effects.append(block('APDC_sd_'+name,body))
    effects.append(block('APDC_sd_change_days',''.join(iff(ck('APDC_sd_requested_id',d['id'])+' OR = { '+status(d['id'],1)+' '+status(d['id'],2)+' }',add(arr('end',d['id']),'APDC_sd_requested_days')+f'APDC_sd_{d["id"]}_tick = yes\nAPDC_sd_refresh_state = yes\n') for d in items)))
    put(ROOT/'common/scripted_effects/APDC_state_decisions.txt','\n'.join(effects))
    put(ROOT/'common/scripted_triggers/APDC_state_decisions.txt','\n'.join(triggers))
    put(ROOT/'common/dynamic_modifiers/APDC_state_decisions.txt',block('APDC_sd_ongoing','enable = { always = yes }\n'+''.join(m+' = APDC_sd_total_'+m+'\n' for m in mods)))
    events='add_namespace = APDC_sd\n'+block('country_event','id = APDC_sd.1 hidden = yes is_triggered_only = yes immediate = { APDC_sd_country_daily = yes }')+block('country_event','id = APDC_sd.2 hidden = yes is_triggered_only = yes immediate = { var:global.APDC_sd_tick_target = { APDC_sd_tick_selected_state = yes } }')
    put(ROOT/'events/APDC_state_decisions.txt',events)
    put(ROOT/'common/on_actions/APDC_state_decisions.txt','''on_actions = {
 on_startup = { effect = { if = { limit = { NOT = { has_global_flag = APDC_sd_independent_world_v2 } } clear_array = global.APDC_sd_active_states set_global_flag = APDC_sd_independent_world_v2 } every_country = { country_event = { id = APDC_sd.1 } } } }
 on_daily_GER = { effect = { if = { limit = { NOT = { has_global_flag = APDC_sd_independent_world_v2 } } clear_array = global.APDC_sd_active_states set_global_flag = APDC_sd_independent_world_v2 } every_country = { country_event = { id = APDC_sd.1 } } APDC_sd_prune_states = yes } }
}
''')
    return mods

def expand_localisation_macros(loc,lang,extra=None):
    """Flatten normal $KEY$ references before GUI callback expansion.

    Direct scripted-GUI tooltips expand [!callbacks], whereas a defined_text
    wrapper loses that GUI context. Normal $KEY$ indirection is not expanded
    in the direct callback path, so resolve it from effective source strings.
    Never rewrite runtime [?...], [!...], or scripted-localisation expressions.
    """
    table={};line=re.compile(r'^\s*([^\s:#]+):(?:\d+)?\s*"((?:[^"\\]|\\.)*)"',re.M)
    for root in (GAME/'localisation',ROOT/'localisation',extra):
        if not root:continue
        paths=sorted(Path(root).rglob('*_l_'+lang+'.yml'),key=lambda p:('replace' in p.parts,p.as_posix()))
        for path in paths:
            if path.name=='APDC_state_decisions_l_'+lang+'.yml':continue
            table.update(line.findall(path.read_text('utf-8-sig',errors='replace')))
    table.update(loc)
    def resolve(value,trail=()):
        def sub(m):
            key=m[1]
            if key in trail:raise ValueError(('Cyclic localisation',trail,key))
            if key not in table:raise ValueError(('Missing tooltip localisation',lang,key))
            return resolve(table[key],trail+(key,))
        return re.sub(r'\$([A-Za-z_0-9.]+)\$',sub,value)
    return {k:resolve(v,(k,)) for k,v in loc.items()}


def presentation(items,extra_localisation=None):
    from PIL import Image
    # Keep the supplied drawer and entry. Every decision-row asset is the
    # project's effective native sprite, including all its original frames.
    gfx=''
    for name in ('entry','background'):
        with Image.open(ASSETS/(name+'.png')) as im:
            out=io.BytesIO();im.convert('RGBA').save(out,format='DDS');put(ROOT/f'gfx/interface/APDC_state_decisions/{name}.dds',out.getvalue())
        gfx+=block('spriteType',f'name = "GFX_APDC_sd_{name}" texturefile = "gfx/interface/APDC_state_decisions/{name}.dds"'+(' effectFile = "gfx/FX/buttonstate.lua"' if name=='entry' else ''))
    art=[]
    for name in ('good','bad','bg'):
        rel=f'gfx/interface/decisionview/decision_progress_{name}.dds';p=ROOT/rel if (ROOT/rel).exists() else GAME/rel
        with Image.open(p) as im:
            # This is the same normalized 502x10 projection declared by the
            # native progressbartype, rather than clipping the 40px source.
            im=im.convert('RGBA').resize((502,10),Image.Resampling.BILINEAR)
            if name=='bg':
                padded=Image.new('RGBA',(511,10));padded.paste(im,(9,0));im=padded
            out=io.BytesIO();im.save(out,format='DDS')
            dest=f'gfx/interface/APDC_state_decisions/native_progress_{name}.dds';put(ROOT/dest,out.getvalue())
        gfx+=block('spriteType',f'name = "GFX_APDC_sd_native_progress_{name}" texturefile = "{dest}"')
        art.append({'effective_source':str(p),'native_render_size':[502,10],'transparent_left_padding':9 if name=='bg' else 0,'render_adapter':dest})
    rel='gfx/interface/decisionview/decision_item_bg.dds';source=ROOT/rel if (ROOT/rel).exists() else GAME/rel
    with Image.open(source) as im:
        out=io.BytesIO();im.convert('RGBA').crop((1535,28,1536,38)).save(out,format='DDS')
        put(ROOT/'gfx/interface/APDC_state_decisions/native_progress_right_edge.dds',out.getvalue())
    gfx+=block('spriteType','name = "GFX_APDC_sd_native_progress_right_edge" texturefile = "gfx/interface/APDC_state_decisions/native_progress_right_edge.dds"')
    put(ROOT/'interface/APDC_state_decisions.gfx',block('spriteTypes',gfx))
    text=(ROOT/'interface/countrydecisionview.gui').read_text('utf-8-sig')
    templates={n.val('name'):n for n in walk(parse(text)) if n.val('name') in ('decision_item','timed_decision_item')}
    gui='''containerWindowType = { name = "APDC_sd_entry_window" position = { x = 5 y = 5 } size = { width = 616 height = 889 } clipping = no
 buttonType = { name = "APDC_sd_entry" position = { x = 539 y = 31 } spriteType = "GFX_APDC_sd_entry" pdx_tooltip = "APDC_SD_ENTRY_TOOLTIP" clicksound = click_default }
}
containerWindowType = { name = "APDC_sd_drawer_window" position = { x = 51 y = 25 } show_position = { x = 625 y = 25 } size = { width = 570 height = 614 } show_animation_type = decelerated hide_animation_type = accelerated animation_time = 300 clipping = no
 background = { name = "Background" quadTextureSprite = "GFX_APDC_sd_background" }
 containerWindowType = { name = "APDC_sd_fixed_header" position = { x = 10 y = 10 } size = { width = 512 height = 40 } clipping = yes
  instantTextboxType = { name = "APDC_sd_header_title" position = { x = 0 y = 9 } font = "hoi_20b" text = "APDC_SD_PANEL_TITLE" maxWidth = 512 maxHeight = 24 format = center alwaystransparent = yes }
 }
 containerWindowType = { name = "APDC_sd_scroll" position = { x = 10 y = 51 } size = { width = 546 height = 551 } clipping = yes verticalScrollbar = "right_vertical_slider" autohide_scrollbars = yes smooth_scrolling = yes scroll_wheel_factor = 41 margin = { top = 0 right = 22 bottom = 0 }
  gridBoxType = { name = "APDC_sd_list" position = { x = 0 y = 0 } size = { width = 524 height = 100% } slotsize = { width = 524 height = 41 } max_slots_horizontal = 1 format = "UPPER_LEFT" }
 }
}
'''
    sg_effects='APDC_sd_entry_click = { hidden_effect = { APDC_sd_toggle_drawer = yes } }\n'
    sg_triggers='APDC_sd_entry_click_enabled = { APDC_sd_entry_available = yes }\n';properties='';loc={};defined=[];containers=[]
    for d in items:
        i=d['id'];p=f'APDC_sd_{i}';n=templates['timed_decision_item' if d['mission'] else 'decision_item'];row=text[n.start:n.end]
        edits=[]
        for child in n.children:
            field=child.get('name')
            if field:edits.append((field.value_start-n.start,field.value_end-n.start,'"'+p+'_'+field.value.strip('"')+'"'))
        field=n.get('name');edits.append((field.value_start-n.start,field.value_end-n.start,'"'+p+'_row"'))
        # Match native geometry exactly; only bind names, text and sprite data.
        for child in n.children:
            name=child.val('name')
            if name in ('target_flag','target_flag_frame','btn_progress_good','btn_progress_bad'):
                edits=[e for e in edits if not (child.start-n.start<=e[0]<child.end-n.start)]
                edits.append((child.start-n.start,child.end-n.start,''));continue
            if name in ('name_text','cost_and_timer_text','timer_text'):
                t=child.get('text');key=d.get('name',d['key']) if name=='name_text' else p+'_TIMER' if name=='timer_text' else p+'_COST_TIMER'
                edits.append((t.value_start-n.start,t.value_end-n.start,'"'+key+'"'))
            if name=='icon':
                sp=child.get('spriteType');icon=d.get('icon','generic_construction');icon=icon if icon.startswith('GFX_') else 'GFX_decision_'+icon
                edits.append((sp.value_start-n.start,sp.value_end-n.start,'"'+icon+'"'))
            if name in ('btn_bg','btn_select','timer_icon','icon','name_text','cost_and_timer_text','timer_text'):
                edits.append((child.value_end-1-n.start,child.value_end-1-n.start,f' pdx_tooltip = "{p}_TOOLTIP" '))
            if name=='track_decision_checkbox':
                edits.append((child.value_end-1-n.start,child.value_end-1-n.start,f' pdx_tooltip = "{p}_TRACK_HINT" '))
        row=patches(row,edits)
        parsed=parse(row)[0];bg=next(c for c in parsed.children if c.val('name')==p+'_btn_bg')
        original=row[bg.start:bg.end];copies=''
        for f in (1,2,3):copies+=original.replace('"'+p+'_btn_bg"','"'+p+'_bg_'+str(f)+'"')[:-1]+f' frame = {f} }}\n'
        row=patches(row,[(bg.start,bg.end,copies)])
        # Native ready/unavailable selection frames change immediately with
        # conditions and budget, including while time is paused.
        nodes=parse(row)[0];select=next(c for c in nodes.children if c.val('name')==p+'_btn_select')
        src=row[select.start:select.end]
        disabled=src.replace('"'+p+'_btn_select"','"'+p+'_disabled_select"').replace('frame = 2','frame = 1')
        row=patches(row,[(select.end,select.end,'\n'+disabled)])
        progress_controls={}
        for kind in ('good','bad'):
            progress_controls[kind]=f'''iconType = {{ name = "{p}_progress_{kind}_fill" position = {{ x = 9 y = 28 }} spriteType = "GFX_APDC_sd_native_progress_{kind}" alwaystransparent = yes }}
iconType = {{ name = "{p}_progress_{kind}_mask" position = {{ x = 9 y = 28 }} spriteType = "GFX_APDC_sd_native_progress_bg" alwaystransparent = yes }}
iconType = {{ name = "{p}_progress_{kind}_right_edge" position = {{ x = 511 y = 28 }} spriteType = "GFX_APDC_sd_native_progress_right_edge" alwaystransparent = yes }}
'''
            properties+=f'{p}_progress_{kind}_mask = {{ x = {arr("progress_mask_x",i)} }}\n'
        clock=f'iconType = {{ name = "{p}_running_clock" position = {{ x = 465 y = 6 }} spriteType = "GFX_decision_select_icon_strip" frame = {3 if d["days_remove"]<0 else 4} pdx_tooltip = "{p}_TOOLTIP" }}\n'
        active=f'OR = {{ {status(i,1)} {status(i,2)} }}';can=p+'_can_take = yes'
        sg_triggers+=f'{p}_bg_1_visible = {{ NOT = {{ {active} }} NOT = {{ {can} }} }}\n{p}_bg_2_visible = {{ {can} }}\n{p}_bg_3_visible = {{ {active} NOT = {{ {can} }} }}\n'
        sg_triggers+=f'{p}_btn_select_visible = {{ NOT = {{ {status(i,1)} }} '+(f'NOT = {{ {status(i,2)} }}' if d['mission'] and d.get('selectable_mission')!='yes' else '')+' }\n'
        sg_triggers+=f'{p}_disabled_select_visible = {{ NOT = {{ {active} }} NOT = {{ {can} }} }}\n{p}_disabled_select_click_enabled = {{ always = no }}\n'
        sg_triggers=sg_triggers.replace(f'{p}_btn_select_visible = {{ NOT = {{ {status(i,1)} }} ',f'{p}_btn_select_visible = {{ {can} NOT = {{ {status(i,1)} }} ')
        sg_triggers+=f'{p}_btn_select_click_enabled = {{ {can} }}\n{p}_running_clock_visible = {{ {status(i,1)} }}\n'
        progress_conditions={
            'good':'OR = { '+(status(i,1) if d['days_remove']>0 else 'always = no')+' '+(status(i,2) if d['mission'] and d.get('is_good')=='yes' else 'always = no')+' }',
            'bad':status(i,2)+' '+('always = yes' if d['mission'] and d.get('is_good')!='yes' else 'always = no')}
        for kind,condition in progress_conditions.items():
            # The native SGUILayout visibility binding does not reliably hide
            # nested dynamic-row contents through their container alone.
            # Bind every primitive as well as both clipping containers.
            for control in (f'progress_{kind}_fill',f'progress_{kind}_mask',f'progress_{kind}_right_edge'):
                sg_triggers+=block(p+'_'+control+'_visible',condition)
        if d['mission']:sg_triggers+=f'{p}_timer_icon_visible = {{ {status(i,2)} }}\n{p}_timer_text_visible = {{ {status(i,2)} }}\n'
        # Conditions and effects are translated by the game's own scripted-GUI
        # tooltip expander, preserving native checkmarks and effect wording.
        sg_triggers+=block(p+'_requirements_click_enabled',d.get('available','always = yes')+'\n'+d.get('custom_cost_trigger','')+'\n'+(f'ROOT = {{ num_of_civilian_factories_available_for_projects > {int(d["civs"])-1} }}' if d['civs']>0 else ''))
        if d.get('cancel_trigger'):sg_triggers+=block(p+'_cancel_conditions_click_enabled',d['cancel_trigger'])
        if d.get('remove_trigger'):sg_triggers+=block(p+'_remove_conditions_click_enabled',d['remove_trigger'])
        sg_effects+=block(p+'_btn_select_click','hidden_effect = { '+p+'_take = yes }')
        sg_effects+=block(p+'_complete_info_click',d.get('complete_effect',''))+block(p+'_remove_info_click',d.get('remove_effect',''))+block(p+'_timeout_info_click',d.get('timeout_effect',''))
        # Tooltip expansion resolves real button callbacks. Named arbitrary
        # effects/triggers without a backing button produce empty sections.
        # Off-screen, invisible carriers are presentation-only and cannot run.
        tooltip_controls=''
        for control in ('requirements','cancel_conditions','remove_conditions','complete_info','remove_info','timeout_info'):
            tooltip_controls+=f'buttonType = {{ name = "{p}_{control}" position = {{ x = -9000 y = -9000 }} spriteType = "GFX_decision_select_icon_strip" }}\n'
            sg_triggers+=block(p+'_'+control+'_visible','always = no')
        # A ready decision has no progress primitives at all. A container-only
        # visibility condition can leave nested textures visible in a dynamic
        # list. Select the native-shaped ready/ongoing template structurally.
        row=row.rstrip()
        for variant,progress in (('row',''),('active_row',progress_controls['good'] if d['days_remove']>0 else ''),('mission_row',progress_controls['good' if d.get('is_good')=='yes' else 'bad'])):
            variant_row=row.replace('"'+p+'_row"','"'+p+'_'+variant+'"',1)
            if progress:
                variant_row=re.sub(r'clipping\s*=\s*no','clipping = yes',variant_row,count=1)
                variant_row=re.sub(r'width\s*=\s*100%','width = 512',variant_row,count=1)
            # Native progress is behind the decision icon/text/checkbox. Keep
            # that draw order rather than painting a strip over those controls.
            if progress:
                icon=next(n for n in parse(variant_row)[0].children if n.val('name')==p+'_icon')
                variant_row=patches(variant_row,[(icon.start,icon.start,progress)])
            variant_row=variant_row[:-1]+(clock if variant=='active_row' else '')+tooltip_controls+'}\n'
            # The [!button_callback] expansion needs the GUI tooltip context;
            # do not bury it in a defined_text indirection.
            variant_row=variant_row.replace('"'+p+'_TOOLTIP"','"'+p+('_READY' if variant=='row' else '_ACTIVE')+'"')
            gui+=variant_row
        sg_effects+=block(p+'_track_decision_checkbox_click',iff(ck(arr('muted',i),1),sv(arr('muted',i),0)+sv(arr('track_frame',i),2),sv(arr('muted',i),1)+sv(arr('track_frame',i),1)))
        properties+=f'{p}_track_decision_checkbox = {{ frame = {arr("track_frame",i)} }}\n'
        if d['mission']:properties+=f'{p}_timer_icon = {{ frame = {arr("timer_frame",i)} }}\n'
        ready='§H$'+d.get('name',d['key'])+'$§!'
        if d.get('desc'):ready+='\\n$'+d['desc']+'$'
        req=d.get('available','').strip()
        if req and req!='always = yes' or d.get('custom_cost_trigger'):ready+='\\n\\n$DECISION_PREREQUISITES_HEADER$\\n[!'+p+'_requirements_click_enabled]'
        if d.get('complete_effect'):ready+='\\n\\n$DECISION_SELECT_HEADER$\\n[!'+p+'_complete_info_click]'
        if d['mods']:
            ready+='\\n\\n§H'+('生效期间：' if d['days_remove']<0 else '持续'+str(int(d['days_remove']))+'日：')+'§!'
            for m,v in d['mods'].items():
                label='MODIFIER_'+m.upper();nval=float(v);color='R' if nval>0 and m.endswith(('use','cost','time','days')) or nval<0 and not m.endswith(('use','cost','time','days')) else 'G'
                fmt=str(int(nval)) if nval.is_integer() else f'{nval:g}';ready+='\\n$'+label+'$：§'+color+fmt+'§!'
        if d.get('remove_effect'):ready+='\\n\\n$DECISION_REMOVE_HEADER$\\n[!'+p+'_remove_info_click]'
        if d.get('cancel_trigger'):ready+='\\n\\n$DECISION_WILL_BE_CANCELLED_IF$\\n[!'+p+'_cancel_conditions_click_enabled]'
        if d.get('remove_trigger'):ready+='\\n\\n$DECISION_WILL_BE_REMOVED_IF$\\n[!'+p+'_remove_conditions_click_enabled]'
        if d['cost']>0:ready+='\\n\\n['+p+'_cost_tooltip]'
        if d.get('custom_cost_text'):ready+='\\n\\n$'+d['custom_cost_text']+'$'
        running=ready
        if d['mission']:
            header='TIMED_DECISION_TIMEOUT_EFFECT_HEADER_'+('SELECTABLE' if d.get('selectable_mission')=='yes' else 'GOOD' if d.get('is_good')=='yes' else 'BAD')
            running+='\\n\\n§H如果§H[?'+arr('remaining',i)+'|0]§!日内未能完成的效果：§!\\n[!'+p+'_timeout_info_click]'
        loc[p+'_TOOLTIP']='['+p+'_tooltip]';loc[p+'_READY']=ready;loc[p+'_ACTIVE']=running
        loc[p+'_TIMER']='§Y[?'+arr('remaining',i)+'|0]§!日'
        loc[p+'_COST_TIMER']='['+p+'_cost_timer]'
        loc[p+'_TRACK_HINT']='['+p+'_track_hint]'
        loc[p+'_PP_ENOUGH']='£pol_power §Y'+str(int(d['cost']))+'§!';loc[p+'_PP_SHORT']='£pol_power §R'+str(int(d['cost']))+'§!';loc[p+'_EMPTY']=''
        loc[p+'_COST_ENOUGH']='执行此决议需要£pol_power §H'+str(int(d['cost']))+'§!'
        loc[p+'_COST_SHORT']='执行此决议需要£pol_power §R'+str(int(d['cost']))+'§!'
        defined.append('defined_text = { name = '+p+'_cost_timer text = { trigger = { '+status(i,1)+' } localization_key = '+p+('_TIMER' if d['days_remove']>0 else '_EMPTY')+' } text = { trigger = { '+('always = yes' if d['cost']==0 else 'always = no')+' } localization_key = '+p+'_EMPTY } text = { trigger = { ROOT = { '+ck('political_power',d['cost'],'>=')+' } } localization_key = '+p+'_PP_ENOUGH } text = { localization_key = '+p+'_PP_SHORT } }')
        defined.append('defined_text = { name = '+p+'_tooltip text = { trigger = { '+active+' } localization_key = '+p+'_ACTIVE } text = { localization_key = '+p+'_READY } }')
        defined.append('defined_text = { name = '+p+'_cost_tooltip text = { trigger = { ROOT = { '+ck('political_power',d['cost'],'>=')+' } } localization_key = '+p+'_COST_ENOUGH } text = { localization_key = '+p+'_COST_SHORT } }')
        defined.append('defined_text = { name = '+p+'_track_hint text = { trigger = { '+ck(arr('muted',i),1)+' } localization_key = DECISION_NOT_KEEP_NOTIFIED } text = { localization_key = DECISION_KEEP_NOTIFIED } }')
        for variant,condition in (('ACTIVE_ROW_NAME',status(i,1)),('MISSION_ROW_NAME',status(i,2)),('ROW_NAME','always = yes')):
            containers.append('text = { trigger = { check_variable = { v = '+str(i)+' } '+condition+' } localization_key = '+p+'_'+variant+' }')
            loc[p+'_'+variant]=p+'_'+{'ACTIVE_ROW_NAME':'active_row','MISSION_ROW_NAME':'mission_row','ROW_NAME':'row'}[variant]
    defined.append('defined_text = { name = APDC_sd_row_container '+''.join(containers)+' }')
    defined.append('defined_text = { name = APDC_sd_entry_hint text = { trigger = { APDC_sd_entry_available = yes } localization_key = APDC_SD_ENTRY_AVAILABLE } text = { localization_key = APDC_SD_ENTRY_NONE } }')
    sgui='''APDC_sd_entry_window = { context_type = selected_state_context parent_window_token = selected_state_view window_name = "APDC_sd_entry_window" visible = { always = yes } effects = { APDC_sd_entry_click = { hidden_effect = { APDC_sd_toggle_drawer = yes } } } triggers = { APDC_sd_entry_click_enabled = { APDC_sd_entry_available = yes } } ai_enabled = { always = no } }
'''
    sgui+=block('APDC_sd_drawer_window','context_type = selected_state_context parent_window_name = "APDC_state_decisions_drawer_hook" window_name = "APDC_sd_drawer_window" visible = { has_variable = APDC_sd_open APDC_sd_entry_available = yes }\ndynamic_lists = { APDC_sd_list = { array = APDC_sd_list entry_container = "[APDC_sd_row_container]" } }\n'+block('effects',sg_effects)+block('triggers',sg_triggers)+block('properties',properties)+'ai_enabled = { always = no }')
    put(ROOT/'interface/APDC_state_decisions.gui',block('guiTypes',gui))
    put(ROOT/'common/scripted_guis/APDC_state_decisions.txt',block('scripted_gui',sgui))
    put(ROOT/'common/scripted_localisation/APDC_state_decisions.txt','\n'.join(defined))
    loc.update(APDC_SD_PANEL_TITLE='地区决议',APDC_SD_ENTRY_TOOLTIP='[APDC_sd_entry_hint]',APDC_SD_ENTRY_AVAILABLE='§G点击§!展开§Y地区决议§!',APDC_SD_ENTRY_NONE='§R无可用地区决议§!',APDC_SD_DEVELOPMENT='地区开发',APDC_SD_DEVELOPMENT_DESC='开发本地区，消耗基础设施以解锁通用建筑位。',APDC_sd_ongoing='地区决议')
    for lang in ('simp_chinese','english','french','german','spanish','braz_por','polish','russian','japanese','korean'):
        translated=expand_localisation_macros(loc,lang,extra_localisation)
        put(ROOT/f'localisation/{lang}/APDC_state_decisions_l_{lang}.yml',b'\xef\xbb\xbf'+('l_'+lang+':\n'+''.join(f' {k}:0 "{v}"\n' for k,v in translated.items())).encode('utf-8'))
    write_json(REPORT/'row-art.json',{'native_template_source':'interface/countrydecisionview.gui','native_gfx_referenced_directly':['GFX_decision_item_bg','GFX_decision_select_icon_strip','GFX_decision_timer_icon_strip','GFX_checkbox_small4'],'progress_projection':art})

def apply(path=None):
    from strategic_regions import load_states
    items=definitions(path);mods=runtime(items);presentation(items)
    # Compatibility-only IDs allow removal of old saved instances without a
    # missing-ID load error. No native decision is ever activated by v2.
    ids=sorted(load_states()[0]);compat='APDC_state_projects = {\n'+''.join(f'APDC_sd_develop_{sid} = {{ allowed = {{ always = no }} visible = {{ always = no }} }}\n' for sid in ids)+'}\n'
    put(ROOT/'common/decisions/APDC_state_development.txt',compat)
    put(ROOT/'common/decisions/categories/APDC_state_decisions.txt','APDC_state_projects = { allowed = { always = no } visible = { always = no } }\n')
    put(ROOT/'common/synchronized_dynamic_tokens/APDC_state_decisions.txt','\n'.join(f'APDC_sd_develop_{sid}' for sid in ids)+'\n')
    put(ASSETS/'runtime.json',json.dumps({'version':2,'independent':True,'definition_ids':[d['id'] for d in items],'duration_days':60,'civilian_factories':5,'entry':[539,31,55,55],'drawer':[620,20,570,614]},indent=2)+'\n')
    from state_panel import build_gui
    gui,_=build_gui();put(ROOT/'interface/countrystateview.gui',gui)
    print(json.dumps({'independent_installed':True,'definitions':len(items),'ongoing_modifier_fields':mods}))
