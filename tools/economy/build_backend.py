"""Generate the deterministic economy backend; UI actions call this same API."""
import json,re
from common import *
from build_data import TRACKS, LAWS, build as build_data
from law_rules import CENTRAL_PLANNING, PLANNED_DISTRIBUTION, eligible as law_eligible, start_cooldown, calendar_effect, install_native_cooldowns
from living_growth import ENSURE as ENSURE_LIVING_POPULATION, REFRESH as REFRESH_LIVING_GROWTH, TRACKS as LIVING_TRACKS, runtime as living_growth_runtime
from economy_progress import POLITICAL_TRACKS, PROGRESS_SCALE

sys.path.insert(0, str(ROOT / 'tools'))
from shared_building_catalog import PRIVATE_ICON_FRAMES
from state_category_modifiers import DEVELOPMENT_TIERS

P='APDC_eco_'
POLITICAL_LEVELS = tuple(level * PROGRESS_SCALE for level in (0, 4, 6, 8, 12))
ECONOMIC_LEVELS = tuple(level * PROGRESS_SCALE for level in (0, 2, 4, 6, 8))
DEVELOPMENT_SCALE_FLAG = P + 'development_scale_v4'
OPENING_DATE = 'date > 2059.12.31 date < 2060.1.2'
PRC_OPENING_SUPPLY = (OPENING_DATE +
                      ' tag = PRC has_idea = APDC_economic_system_decentralized_planning_idea')
COG_OPENING_SUPPLY = OPENING_DATE + ' tag = COG'


def effect(name,s): return block(P+name,s)
def var(name): return P+name
def mod(name): return 'modifier@'+P+name
def lim(n,minimum=0,maximum=None):
 return 'clamp_variable = { var = '+var(n)+f' min = {minimum}'+(f' max = {maximum}' if maximum is not None else '')+' }\n'
def add(n,v): return f'add_to_variable = {{ {var(n)} = {v} }}\n'
def mcalc(n,base,m): return calc(n,base,('multiply','{ value = '+mod(m)+' add = 1 max = 0 }'))

def reuse_calculation(name, inputs, body):
 cached=[(name+'_input_'+str(i), value) for i,value in enumerate(inputs)]
 snapshot=''.join(setv(key,value) for key,value in cached)
 changes=' '.join(check(key,'!=',value) for key,value in cached)
 ready=P+name+'_ready'
 return cond('OR = { NOT = { has_country_flag = '+ready+' } '+changes+' }',
             body+snapshot+'set_country_flag = '+ready+'\n')


def development_scale_upgrade():
 progress = ''
 for key,*_ in TRACKS:
  progress += f'multiply_variable = {{ {var(key)} = {PROGRESS_SCALE} }}\n'
  gain = var(key + '_building_gain')
  progress += cond('has_variable = ' + gain, f'multiply_variable = {{ {gain} = {PROGRESS_SCALE} }}\n')
 progress += 'clear_variable = APDC_eco_living_cached_population\n'
 progress += 'set_country_flag = ' + DEVELOPMENT_SCALE_FLAG + '\n'
 return cond('NOT = { has_country_flag = ' + DEVELOPMENT_SCALE_FLAG + ' }', progress)


def ensure_development_scale():
 return cond('NOT = { has_country_flag = ' + DEVELOPMENT_SCALE_FLAG + ' }',
             'APDC_eco_migrate_development_scale = yes\n')

def build_migration():
 """Only replace modifier keys, leaving country-specific scripts and values intact."""
 # Preserve native fall-through definitions and change only their consumer
 # modifier keys. A folder replacement would import unrelated gameplay.
 replaces=re.findall(r'replace_path\s*=\s*"([^"]+)"',(ROOT/'descriptor.mod').read_text('utf-8-sig'))
 native_manifest=WORK/'native_modifier_overrides.json'
 native_overrides=json.loads(native_manifest.read_text('utf-8')) if native_manifest.exists() else []
 for native in (GAME/'common').rglob('*.txt'):
  rel=native.relative_to(GAME);target=ROOT/rel
  if target.exists() or any(rel.as_posix().startswith(x+'/') for x in replaces):continue
  source=native.read_text('utf-8-sig')
  if not re.search(r'\bconsumer_goods_(factor|expected_value)\s*=',source):continue
  write(rel,source);native_overrides.append(rel.as_posix())
 native_manifest.write_text(json.dumps(sorted(set(native_overrides)),indent=2),'utf-8')
 focus_ids=set()
 for p in (ROOT/'common/national_focus').rglob('*.txt'):
  focus_ids.update(re.findall(r'\bid\s*=\s*([A-Za-z0-9_]+)',p.read_text('utf-8-sig')))
 decision_ids=set()
 for p in (ROOT/'common/decisions').glob('*.txt'):
  decision_ids.update(re.findall(r'\b([A-Za-z0-9_]+)\s*=\s*\{',p.read_text('utf-8-sig')))
 effect_ids=set()
 for p in effective_files('common/scripted_effects'):
  effect_ids.update(re.findall(r'^\s*([A-Za-z0-9_]+)\s*=\s*\{',p.read_text('utf-8-sig'),re.M))
 compatibility_file=WORK/'native_law_compatibility.json'
 compatibility=json.loads(compatibility_file.read_text('utf-8')) if compatibility_file.exists() else []
 changed=[]
 for folder in ['common','events']:
  for p in (ROOT/folder).rglob('*.txt'):
   if p.name.startswith('APDC_economy_'): continue
   s=p.read_text('utf-8-sig'); t=re.sub(r'\bconsumer_goods_factor(?=\s*=)',P+'population_factor',s)
   if p.name=='_economic.txt':
    nodes=parse(t); econ=nodes[0].get('economy'); edits=[]
    values={'undisturbed_isolation':1,'isolation':1,'civilian_economy':1,
      'low_economic_mobilisation':.85,'partial_economic_mobilisation':.7,'war_economy':.55,'tot_economic_mobilisation':.4}
    for idea in econ.children:
     m=idea.get('modifier')
     if m and idea.key in values:
      x=m.get('consumer_goods_expected_value')
      if x: edits.append((x.start,x.end,P+'population_base = '+str(values[idea.key])))
    t=patches(t,edits)
   t=re.sub(r'\bconsumer_goods_expected_value(?=\s*=)',P+'population_factor',t)
   if p.name in ['_trade.txt','_economic.txt']:
    nodes=parse(t);edits=[]
    for category in nodes[0].children:
     for idea in category.children:
      if idea.key not in ['free_trade','export_focus','limited_exports','closed_economy']:continue
      m=idea.get('modifier')
      if m and not m.get(P+'consumer_trade_freedom'):
       freedom={'free_trade':.8,'export_focus':.5,'limited_exports':.25,'closed_economy':0}[idea.key]
       tariff={'free_trade':0,'export_focus':1,'limited_exports':2.5,'closed_economy':0}[idea.key]
       edits.append((m.value_end-1,m.value_end-1,f'\n{P}consumer_trade_freedom = {freedom}\n{P}consumer_tariff = {tariff}\n'))
    t=patches(t,edits)
   if p.name=='_economic.txt':
    edits=[]
    for n in walk(parse(t)):
     if n.key=='has_completed_focus' and n.value and n.value.strip('"') not in focus_ids:
      edits.append((n.start,n.end,'always = no'))
      compatibility.append({'kind':'absent_focus_condition','original':t[n.start:n.end],'replacement':'always = no'})
     if n.key=='has_active_mission' and n.value and n.value.strip('"') not in decision_ids:
      edits.append((n.start,n.end,'always = no'))
      compatibility.append({'kind':'absent_mission_condition','original':t[n.start:n.end],'replacement':'always = no'})
     if n.key in ['SIA_increase_civilian_approval','SIA_decrease_civilian_approval','SIA_increase_military_approval','SIA_decrease_military_approval'] and n.key not in effect_ids:
      edits.append((n.start,n.end,'hidden_effect = { }'))
      compatibility.append({'kind':'absent_legacy_approval_hook','original':t[n.start:n.end],'replacement':'hidden_effect = { }'})
    t=patches(t,edits)
   if t!=s:
    # Preserve BOM of any exceptional existing file; new scripts have no BOM.
    p.write_text(t,encoding='utf-8-sig' if p.read_bytes().startswith(b'\xef\xbb\xbf') else 'utf-8',newline='\n'); changed.append(str(p.relative_to(ROOT)))
 # Native laws already migrate base demand; all native automatic reservation is disabled.
 write('common/defines/zzzz_APDC_economy.lua',
  'NDefines.NProduction.MINIMUM_NUMBER_OF_FACTORIES_TAKEN_BY_CONSUMER_GOODS_VALUE = 0\n'
  'NDefines.NProduction.MINIMUM_NUMBER_OF_FACTORIES_TAKEN_BY_CONSUMER_GOODS_PERCENT = 0\n')
 write('common/buildings/APDC_economy_buildings.txt',block('buildings',
  ''.join(block(P+'private_'+k,f'base_cost = {cost}\nicon_frame = {PRIVATE_ICON_FRAMES[k]}\nvalue = {val}\nis_buildable = no\nhide_if_missing_tech = yes\nlevel_cap = {{ shares_slots = yes state_max = 50 }}')
  for k,cost,val in [('civ',10800,5),('mil',7200,8)])))
 from native_allocation import build as build_native_allocation
 build_native_allocation()
 (WORK/'modifier_migration.json').write_text(json.dumps(changed,ensure_ascii=False,indent=2),encoding='utf-8')
 compatibility_file.write_text(json.dumps(compatibility,ensure_ascii=False,indent=2),'utf-8')

def build_laws(data):
 s=''
 s+=effect('is_planned_placeholder','') if False else ''
 triggers=block(P+'is_planned',PLANNED_DISTRIBUTION)
 triggers+=block(P+'disallows_private',CENTRAL_PLANNING)
 triggers+=block(P+'can_acquire_private','NOT = { has_country_flag = APDC_eco_private_acquisition_forbidden }')
 triggers+=block(P+'can_plunder_private','has_country_flag = APDC_eco_private_plunder_allowed')
 s+=calendar_effect()
 s+=effect('change_law',cond('has_country_flag = APDC_eco_initialized '+check('selected_group','>','0')+' NOT = { has_political_power < 150 }',
  ''.join(cond(check('selected_group','=',i),
   ''.join(cond(check('requested_law','=',j)+' NOT = { has_idea = '+P+key+'_'+str(j)+' } '+
     law_eligible(key,j),
    'add_political_power = -150\n'+''.join('remove_ideas = '+P+key+'_'+str(k)+'\n' for k in range(1,6))+
    'add_ideas = '+P+key+'_'+str(j)+'\n'+start_cooldown(key)+'APDC_eco_refresh_policies = yes\nAPDC_eco_refresh_current_supply = yes\nAPDC_eco_calculate_budget = yes\n') for j in range(1,6)))
   for i,(key,*_) in enumerate(LAWS,1))))
 # Derived values read the *aggregate* modifier, so ideas, focuses and events stack.
 # Formulas already read the aggregate modifier directly. Do not also copy
 # forty unused modifier values to persistent country variables every day.
 body=setv('population_base','modifier@APDC_eco_population_base')
 body+=cond(check('population_base','<=',0),setv('population_base',1))
 body+=setv('trade_freedom',mod('consumer_trade_freedom'))+lim('trade_freedom',0,1)+setv('tariff',mod('consumer_tariff'))+lim('tariff',0)
 body+=setv('research_slot_target','modifier@APDC_eco_research_slots')
 body+=calc('research_slot_change',var('research_slot_target'),('subtract',var('research_slot_applied')))
 body+=cond(check('research_slot_change','!=',0),'add_research_slot = '+var('research_slot_change')+'\n'+setv('research_slot_applied',var('research_slot_target')))
 s+=effect('refresh_policies',
           reuse_calculation('policy', (mod('population_base'),mod('consumer_trade_freedom'),
                                        mod('consumer_tariff'),mod('research_slots'),var('research_slot_applied')),body))
 s+=effect('bankruptcy',cond(check('cash_m','<',0),
  ''.join(cond('OR = { '+ ' '.join('has_idea = '+P+key+'_'+str(j) for j in range(first,6))+' }',
   ''.join('remove_ideas = '+P+key+'_'+str(j)+'\n' for j in range(1,6))+'add_ideas = '+P+key+'_1\n')
   for key,first in [('food_spending',2),('education_spending',2),('medical_spending',2),('development',2),('research',2),('military',2),('investment',2)])+
  cond('OR = { has_idea = APDC_eco_distribution_2 has_idea = APDC_eco_distribution_3 has_idea = APDC_eco_distribution_4 }',
   'remove_ideas = APDC_eco_distribution_2\nremove_ideas = APDC_eco_distribution_3\nremove_ideas = APDC_eco_distribution_4\nadd_ideas = APDC_eco_distribution_1\n')+
  cond('OR = { has_idea = APDC_eco_consumption_4 has_idea = APDC_eco_consumption_5 }',
   'remove_ideas = APDC_eco_consumption_4\nremove_ideas = APDC_eco_consumption_5\nadd_ideas = APDC_eco_consumption_3\n')+
  'APDC_eco_refresh_policies = yes\n'))
 # Each automatic track replaces the former political-law slot; lower welfare
 # tiers have the same authoritative native/custom modifier path as all other laws.
 conversion=''
 for key in POLITICAL_TRACKS:
  conversion+=cond(check(key,'<',2),calc(key,var(key),('subtract',1),('multiply',2)),
                   cond(check(key,'>',4),calc(key,var(key),('subtract',4),('multiply',2),('add',4))))
 migration=cond('NOT = { has_country_flag = APDC_eco_development_scale_v2 }',
  conversion+'set_country_flag = APDC_eco_development_scale_v2\n')
 # Keep each saved tier, fractional progress and reserve when widening the
 # scale. Welfare's former first-tier origin was 1; the new origin is 0.
 conversion=''
 for key,*_ in TRACKS:
  operations=[] if key in POLITICAL_TRACKS else [('subtract',1)]
  conversion+=calc(key,var(key),*operations,('multiply',2))
 migration+=cond('NOT = { has_country_flag = APDC_eco_development_scale_v3 }',
  conversion+'set_country_flag = APDC_eco_development_scale_v3\n')
 s+=effect('migrate_development_scale',migration+development_scale_upgrade())
 trackbody='APDC_eco_migrate_development_scale = yes\n'
 for key,*_ in TRACKS:
  political=key in POLITICAL_TRACKS
  levels=POLITICAL_LEVELS if political else ECONOMIC_LEVELS
  reserve=(4 if political else 2)*PROGRESS_SCALE
  trackbody+=lim(key,levels[0],levels[-1]+reserve)
  for j, level in enumerate(levels,1):
   trackbody+=cond(check(key,'>=',level)+((' '+check(key,'<',levels[j])) if j<5 else '')+' NOT = { has_idea = '+P+key+'_'+str(j)+' }',
    ''.join('remove_ideas = '+P+key+'_'+str(k)+'\n' for k in range(1,6))+'add_ideas = '+P+key+'_'+str(j)+'\n')
 s+=effect('sync_development',trackbody)
 write('common/scripted_triggers/APDC_economy_triggers.txt',triggers)
 return s

def opening_development():
 tracks = tuple(key for key, *_ in TRACKS)
 source = Path(__file__).with_name('opening_progress.json')
 data = json.loads(source.read_text('utf-8'))
 if tuple(data['tracks']) != tracks:
  raise ValueError(f'Opening progress track order must be {tracks}')
 branches = []
 for tag, values in sorted(data['countries'].items()):
  if not re.fullmatch(r'[A-Z0-9]{3}', tag) or len(values) != len(tracks):
   raise ValueError(f'Invalid opening development profile for {tag}')
  for key, value in zip(tracks, values):
   highest = POLITICAL_LEVELS[-1] if key in POLITICAL_TRACKS else ECONOMIC_LEVELS[-1]
   if type(value) not in (int, float) or not 0 <= value < highest:
    raise ValueError(f'{tag} {key} must start below the highest level, got {value}')
  branch = 'if' if not branches else 'else_if'
  assignments = ''.join(setv(key, value) for key, value in zip(tracks, values))
  branches.append(block(branch, f'limit = {{ tag = {tag} }}\n' + assignments.rstrip()))
 return cond(OPENING_DATE, ''.join(branches))


def build_initialize():
 old=[]
 for fn in ['APDC_scientific_development_laws.txt','APDC_society_development_laws.txt','APDC_poverty_laws.txt']:
  p=ROOT/'common/ideas'/fn; t=p.read_text('utf-8-sig')
  for category in parse(t)[0].children:
   for idea in category.children:
    if idea.value is None: old.append(idea.key)
 b=cond('NOT = { APDC_has_economic_system = yes }','APDC_assign_initial_economic_system = yes\n')+''.join('remove_ideas = '+x+'\n' for x in old)
 initial=lambda tier: ''.join(setv(k,(POLITICAL_LEVELS if k in POLITICAL_TRACKS else ECONOMIC_LEVELS)[tier-1]) for k,*_ in TRACKS)
 b+=initial(3)
 b+=cond('OR = { tag = GER tag = SOV tag = USA tag = JAP tag = ENG tag = FRA tag = LLU tag = CAN tag = AST tag = KOR tag = SWE tag = NOR tag = FIN tag = SWI }',
  initial(4))
 b+=cond('OR = { tag = AFG tag = SOM tag = CHA tag = NGR tag = CAR tag = SSD tag = MRT }',
  initial(2))
 b+=opening_development()
 b+= ''.join('add_ideas = '+P+k+'_'+str(3 if k in ['tax','food_spending','education_spending','medical_spending','development','research','military','consumption'] else 1)+'\n' for k,*_ in LAWS)
 # Balanced Market offsets the opening supply loss in the ordinary formula.
 b+=cond(PRC_OPENING_SUPPLY,
          'remove_ideas = APDC_eco_distribution_1\nadd_ideas = APDC_eco_distribution_3\n')
 b+=cond(COG_OPENING_SUPPLY,
          'remove_ideas = APDC_eco_distribution_1\nadd_ideas = APDC_eco_distribution_3\n'
          'remove_ideas = APDC_eco_investment_1\nadd_ideas = APDC_eco_investment_3\n')
 b+=setv('cash_m',0)+setv('cash_k',0)+setv('public_civ',0)+setv('research_slot_applied',0)+setv('last_civ_capacity',0)
 for k in ['extra_input','extra_output','civ_progress','mil_progress','day_ticks','week_ticks']: b+=setv(k,0)
 b+='set_country_flag = APDC_eco_initialized\nset_country_flag = APDC_eco_development_scale_v2\nset_country_flag = APDC_eco_development_scale_v3\nset_country_flag = '+DEVELOPMENT_SCALE_FLAG+'\nadd_dynamic_modifier = { modifier = APDC_eco_allocation }\n'
 b+='APDC_eco_sync_development = yes\nAPDC_eco_refresh_policies = yes\n'
 # The 2060 stock is fully defined in state history.
 b+='APDC_eco_calculate_country = yes\n'+cond(check('goods_per_civ_m','>',0),calc('public_civ',var('demand_m'),('divide',var('goods_per_civ_m')),('subtract',var('private_civ')),('max',0),('min',var('public_available')),('round','down')))
 # Budget for 78% of opening demand after the ordinary 60% floor and China's
 # +10 points from Balanced Market. The native reservation stays editable.
 b+=cond(PRC_OPENING_SUPPLY+' '+check('goods_per_civ_m','>',0),
          'set_temp_variable = { APDC_eco_opening_prc_consumer = APDC_eco_demand_m }\n'
          'multiply_temp_variable = { APDC_eco_opening_prc_consumer = 0.78 }\n'
          'divide_temp_variable = { APDC_eco_opening_prc_consumer = 0.70 }\n'
          'divide_temp_variable = { APDC_eco_opening_prc_consumer = APDC_eco_goods_per_civ_m }\n'
          'subtract_from_temp_variable = { APDC_eco_opening_prc_consumer = APDC_eco_private_civ }\n'
          'clamp_temp_variable = { var = APDC_eco_opening_prc_consumer min = APDC_eco_public_civ }\n'
          'round_temp_variable = APDC_eco_opening_prc_consumer\n'
          'clamp_temp_variable = { var = APDC_eco_opening_prc_consumer max = APDC_eco_public_available }\n'
          'set_variable = { APDC_eco_public_civ = APDC_eco_opening_prc_consumer }\n')
 b+='APDC_eco_calculate_country = yes\nAPDC_eco_calculate_budget = yes\n'
 b+=calc('cash_m',var('population_m'),('multiply',10),('add',100),('round','down'))
 b+='APDC_eco_assign_validation_cohort = yes\nAPDC_eco_refresh_equipment = yes\n'
 b+=cond('OR = { date > 2060.1.1 has_global_flag = apdc_parl_bootstrapped }',
         'APDC_eco_reconcile_planned = yes\n')
 return effect('initialize_country',cond('NOT = { has_country_flag = APDC_eco_initialized }',b))

def adapt_system_api():
 p=ROOT/'common/scripted_effects/APDC_economic_system_scripted_effects.txt'
 text=p.read_text('utf-8-sig');edits=[]
 for n in parse(text):
  if not n.key.startswith('APDC_set_economic_system_'):continue
  if 'APDC_eco_reconcile_planned' in text[n.start:n.end]:continue
  edits.append((n.value_end-1,n.value_end-1,'\nif = { limit = { has_country_flag = APDC_eco_initialized } APDC_eco_reconcile_planned = yes APDC_eco_refresh_policies = yes APDC_eco_refresh_current_supply = yes APDC_eco_calculate_budget = yes }\n'))
 if edits:write(p.relative_to(ROOT),patches(text,edits))

def build_country():
 b=setv('population_m',0)+setv('private_civ',0)+setv('private_mil',0)+setv('private_civ_raw',0)+setv('private_mil_raw',0)
 b+='every_controlled_state = {\nset_temp_variable = { APDC_eco_state_pop = state_population_k }\ndivide_temp_variable = { APDC_eco_state_pop = 1000 }\n'
 b+='add_to_variable = { PREV.APDC_eco_population_m = APDC_eco_state_pop }\n'
 b+='set_temp_variable = { APDC_eco_local_multiplier = { value = modifier@local_factories add = 1 max = 0 } }\n'
 for k in ['civ','mil']:
  b+=f'add_to_variable = {{ PREV.APDC_eco_private_{k}_raw = building_level@APDC_eco_private_{k} }}\n'
  b+=f'set_temp_variable = {{ APDC_eco_state_private = {{ value = non_damaged_building_level@APDC_eco_private_{k} multiply = APDC_eco_local_multiplier }} }}\n'
  b+=f'add_to_variable = {{ PREV.APDC_eco_private_{k} = APDC_eco_state_private }}\n'
 b+='}\nset_country_flag = { flag = APDC_eco_statistics_today value = 1 days = 1 }\n'
 statistics=effect('collect_country_statistics',b)
 statistics+=effect('ensure_country_statistics',cond('NOT = { has_country_flag = APDC_eco_statistics_today }','APDC_eco_collect_country_statistics = yes\n')+ENSURE_LIVING_POPULATION)
 # Daily totals remain exact, including damage and population changes; local
 # UI actions reuse today's rollup. Construction/control changes invalidate it.
 b='APDC_eco_ensure_country_statistics = yes\nAPDC_eco_sync_public_allocation = yes\n'
 b+=reuse_calculation('demand', (mod('population_factor'),var('population_base'),var('population_m')),
                     calc('demand_m',mod('population_factor'),('add',1),('max',0),
                          ('multiply',var('population_base')),('multiply',var('population_m'))))
 b+=reuse_calculation('goods_output', (mod('civ_goods'),'modifier@industrial_capacity_factory',mod('goods_output_factor')),
                     calc('goods_per_civ_m',mod('civ_goods'),
                          ('multiply','{ value = modifier@industrial_capacity_factory add = 1 max = 0 }'),
                          ('multiply','{ value = '+mod('goods_output_factor')+' add = 1 max = 0 }')))
 b+=reuse_calculation('domestic_output',(var('public_civ'),var('private_civ'),var('goods_per_civ_m')),
                     calc('domestic_m',var('public_civ'),('add',var('private_civ')),('multiply',var('goods_per_civ_m'))))
 # The subsequent gap calculation replaces last_civ_capacity. Preserve the
 # operand consumed here for the UI; this snapshot never feeds settlement.
 b+=setv('distribution_capacity_input',var('last_civ_capacity'))
 b+=cond(P+'is_planned = yes',
         reuse_calculation('planned_distribution',('political_power_daily',),
                           calc('distribution','political_power_daily',('multiply',.15),('add',.6),
                                ('clamp','{ min = 0 max = 1 }'))
                           +'clr_country_flag = APDC_eco_market_distribution_ready\n'),
         reuse_calculation('market_distribution',(var('last_civ_capacity'),mod('distribution_bonus')),
                           calc('distribution',var('last_civ_capacity'),('max',0),('min',50),('multiply',-.004),
                                ('add',.8),('add',mod('distribution_bonus')),('clamp','{ min = 0 max = 1 }'))
                           +'clr_country_flag = APDC_eco_planned_distribution_ready\n'))
 b+=calc('supply_m',var('domestic_m'),('add',var('extra_input')),('subtract',var('extra_output')),('max',0),('multiply',var('distribution')))
 b+=setv('import_target_m',0)+setv('export_target_m',0)
 b+=cond(check('demand_m','>',var('supply_m')),calc('import_target_m',var('demand_m'),('subtract',var('supply_m')),('multiply',var('trade_freedom'))),
  calc('export_target_m',var('supply_m'),('subtract',var('demand_m')),('multiply',var('trade_freedom'))))
 # Local actions reuse the active trade plan. Only a completed weekly plan
 # changes partners; daily validation can reduce or cancel existing flows.
 refresh='APDC_eco_calculate_country = yes\nAPDC_eco_apply_current_trade = yes\n'
 return statistics+effect('calculate_country',b)+effect('refresh_current_supply',refresh)

def build_trade():
 from build_market import build as build_market
 build_market()
 return ''


def private_factory_completion(kind):
 # The weights implement industrial status, development tier, then the matching complex.
 score = P+'placement_score'
 best = P+'placement_best'
 ties = P+'placement_ties'
 building = P+'private_'+kind
 complex_type = 'APDC_'+{'civ':'civilian', 'mil':'military'}[kind]+'_industrial_complex'
 limit = 'free_building_slots = { building = '+building+' size > 0 }'
 assess = f'set_temp_variable = {{ {score} = 0 }}\n'
 for tier, (_, categories) in enumerate(DEVELOPMENT_TIERS, 1):
  tests = 'OR = { '+' '.join(f'has_state_category = {category}' for category in categories)+' }'
  assess += block('if' if tier == 1 else 'else_if',
                  f'limit = {{ {tests} }}\nset_temp_variable = {{ {score} = {tier * 2} }}\n')
 assess += cond('check_variable = { APDC_spec_result = 3 }',
                f'add_to_temp_variable = {{ {score} = 32 }}\n')
 assess += cond(f'check_variable = {{ building_level@{complex_type} > 0 }}',
                f'add_to_temp_variable = {{ {score} = 1 }}\n')
 assess += cond(f'check_variable = {{ {score} > {best} }}',
                f'set_temp_variable = {{ {best} = {score} }}\nclear_temp_array = {ties}\n')
 assess += cond(f'check_variable = {{ {score} = {best} }}',
                f'add_to_temp_array = {{ {ties} = THIS }}\n')
 construct = f'add_building_construction = {{ type = {building} level = 1 instant_build = yes }}\n'
 construct += 'PREV = { clr_country_flag = APDC_eco_statistics_today }\n'
 construct += 'set_variable = { PREV.APDC_eco_build_done = 1 }\n'
 return effect('complete_'+kind, setv('build_done',0)
               +f'set_temp_variable = {{ {best} = -1 }}\nclear_temp_array = {ties}\n'
               +block('every_controlled_state', f'limit = {{ {limit} }}\n'+assess)
               +cond(f'check_variable = {{ {best} > -1 }}',
                     block('random_scope_in_array', f'array = {ties}\n'+construct)))


def build_growth():
 s=''
 gap=setv('shortage',0)+setv('surplus',0)
 gap+=cond(check('demand_m','>',0),calc('shortage',var('demand_m'),('subtract',var('supply_m')),('divide',var('demand_m')),('max',0))+calc('surplus',var('supply_m'),('subtract',var('demand_m')),('divide',var('demand_m')),('max',0)))
 b=reuse_calculation('market_gap',(var('demand_m'),var('supply_m')),gap)
 b+=calc('food_penalty',var('shortage'),('min',1),('multiply',-.1))
 for kind in ['civ','mil']:
  capacity=kind+'_capacity_from_market'
  factory='industrial_complex' if kind=='civ' else 'arms_factory'
  speed='modifier@production_speed_'+factory+'_factor'
  b+=f'set_temp_variable = {{ APDC_eco_{kind}_space_checked = 0 }}\n'
  s+=effect('check_'+kind+'_factory_space',
            f'set_temp_variable = {{ APDC_eco_{kind}_space_checked = 1 }}\n'
            f'set_temp_variable = {{ APDC_eco_{kind}_space = 0 }}\n'
            +cond('any_controlled_state = { free_building_slots = { building = '+P+'private_'+kind+' size > 0 } }',
                  f'set_temp_variable = {{ APDC_eco_{kind}_space = 1 }}\n'))
  c=calc(capacity,mod(kind+'_expansion_base'),('multiply','{ value = modifier@production_speed_buildings_factor add = '+speed+' add = 1 max = 0 }'),
   ('multiply','{ value = '+mod('private_'+kind+'_expansion_factor')+' add = 1 max = 0 }'),
   ('multiply','{ value = APDC_eco_shortage add = 1 }'),('multiply',var('private_civ')),
   ('add',5),('multiply',.5))
  c+=cond(check('shortage','<=',.1)+' '+check('surplus','<=',.1),setv(capacity,0))
  c+=cond(check('surplus','>',.1),
          calc(capacity,var('surplus'),('multiply',var('private_civ')),('multiply',-2.5)))
  b+=reuse_calculation(capacity,(mod(kind+'_expansion_base'),'modifier@production_speed_buildings_factor',
                                  speed,mod('private_'+kind+'_expansion_factor'),var('shortage'),
                                  var('surplus'),var('private_civ')),c)
  b+=setv(kind+'_capacity_target',var(capacity))
  b+=cond(P+'disallows_private = yes',setv(kind+'_capacity_target',0))
  b+=cond(check(kind+'_capacity_target','>',0),
          f'APDC_eco_check_{kind}_factory_space = yes\n'
          +cond(check(kind+'_space','=',0),setv(kind+'_capacity_target',0)))
 s+=effect('calculate_gap',b)
 # Supply entering this effect already includes trade, but never the last
 # plunder. Normal construction is determined before deducting the new haul.
 b=setv('plunder_input_m',0)+setv('plunder_velocity_malus',0)
 b+=setv('civ_capacity_before_plunder',var('civ_capacity_target'))
 b+=cond('has_country_flag = APDC_eco_plunder_active APDC_eco_can_plunder_private = no',
         'clr_country_flag = APDC_eco_plunder_active\n')
 b+=cond('has_country_flag = APDC_eco_plunder_active APDC_eco_can_plunder_private = yes '
         +check('private_civ_raw','>',0)+' '+check('distribution','>',0)+' '+check('demand_m','>',var('supply_m')),
         calc('plunder_input_m',var('demand_m'),('subtract',var('supply_m')),('divide',var('distribution')))
         +calc('plunder_velocity_malus',var('plunder_input_m'),('multiply',-5))
         +cond(check('plunder_input_m','>',0),add('civ_capacity_target',var('plunder_velocity_malus'))
               +setv('supply_m',var('demand_m'))+setv('food_penalty',0)))
 # Preserve existing saves' actual daily progress when migrating from the
 # former per-factory parameter to total capacity. New countries start at
 # their initial total target; subsequent refreshes update only the target.
 migration=''
 for kind in ['civ','mil']:
  legacy=cond('has_variable = '+var(kind+'_capacity'),
              cond(check(kind+'_capacity','>',0),
                   calc(kind+'_capacity',var(kind+'_capacity'),('multiply',var('private_civ')),('add',5),('multiply',.5))),
              setv(kind+'_capacity',var(kind+'_capacity_target')))
  migration+=cond('has_variable = '+var(kind+'_velocity'),
                  setv(kind+'_capacity',var(kind+'_velocity')),legacy)
 b+=cond('NOT = { has_country_flag = APDC_eco_total_capacity_v1 }',
         migration+'set_country_flag = APDC_eco_total_capacity_v1\n')
 b+='APDC_eco_sync_construction_velocity = yes\n'
 s+=effect('apply_plunder',b)
 # Both signs are total daily progress. Multipliers belong to the target
 # calculation, so they cannot amplify the weekly 1-point adjustment.
 velocity=''
 for kind in ['civ','mil']:
  velocity+=setv(kind+'_velocity',var(kind+'_capacity'))
  velocity+=cond(P+'disallows_private = yes',setv(kind+'_velocity',0))
  velocity+=cond(check(kind+'_velocity','>',0),
                 cond(check(kind+'_space_checked','!=',1),f'APDC_eco_check_{kind}_factory_space = yes\n')
                 +cond(check(kind+'_space','=',0),setv(kind+'_velocity',0)))
 velocity+=setv('last_civ_capacity',var('civ_capacity'))
 s+=effect('sync_construction_velocity',velocity)
 step=''
 for kind in ['civ','mil']:
  step+=calc('capacity_step',var(kind+'_capacity_target'),('subtract',var(kind+'_capacity')),
             ('clamp','{ min = -1 max = 1 }'))
  step+=add(kind+'_capacity',var('capacity_step'))
 step+=setv('last_civ_capacity',var('civ_capacity'))+'APDC_eco_refresh_current_supply = yes\n'
 changed='OR = { '+ ' '.join(check(kind+'_capacity','!=',var(kind+'_capacity_target')) for kind in ['civ','mil'])+' }'
 s+=effect('step_construction_capacity',
           cond('NOT = { has_country_flag = APDC_eco_capacity_updated_this_week }',
                'set_country_flag = { flag = APDC_eco_capacity_updated_this_week value = 1 days = 7 }\n'
                +cond(changed,step)))
 for kind,cost in [('civ',10800),('mil',7200)]:
  s+=private_factory_completion(kind)
  state_remove=(
   # These hidden buildings have no construction-unlocking technology. The
   # native setter clamps positive levels to the tech cap (zero), so preserve
   # N-1 levels through the verified instant-construction path after clearing.
   'set_temp_variable = { APDC_eco_saved_damage = damaged_building_level@'+P+'private_'+kind+' }\n'
   +''.join(cond('check_variable = { building_level@'+P+'private_'+kind+' = '+str(level)+' }',
    'set_building_level = { type = '+P+'private_'+kind+' level = 0 }\n'+
    (('add_building_construction = { type = '+P+'private_'+kind+' level = '+str(level-1)+' instant_build = yes }\n') if level>1 else '')+
    'clamp_temp_variable = { var = APDC_eco_saved_damage min = 0 max = '+str(level-1)+' }\n'
    'PREV = { clr_country_flag = APDC_eco_statistics_today }\nset_variable = { PREV.APDC_eco_demolish_done = 1 }\n') for level in range(1,51)))
  # damage_building accepts literal numbers only. Restore the saved damage
  # with binary-denominated literal amounts at the engine's 5-decimal precision.
  for bit in reversed(range(23)):
   damage=format((2**bit)/100000,'.5f')
   state_remove+=cond('NOT = { check_variable = { APDC_eco_saved_damage < '+damage+' } }',
    'damage_building = { type = '+P+'private_'+kind+' damage = '+damage+' }\nsubtract_from_temp_variable = { APDC_eco_saved_damage = '+damage+' }\n')
  s+=effect('demolish_'+kind+'_in_state',state_remove)
  s+=effect('demolish_'+kind,setv('demolish_done',0)+'random_controlled_state = { limit = { check_variable = { building_level@'+P+'private_'+kind+' > 0 } } APDC_eco_demolish_'+kind+'_in_state = yes }\n')
  b=add(kind+'_progress',var(kind+'_velocity'))
  b+=cond(check(kind+'_progress','>=',cost),
          setv('construction_continue',1)+'while_loop_effect = { limit = { '+check('construction_continue','=',1)+' '+check(kind+'_progress','>=',cost)+' }\nAPDC_eco_complete_'+kind+' = yes\n'+cond(check('build_done','=',1),add(kind+'_progress',-cost),setv(kind+'_progress',cost)+setv('construction_continue',0))+'}\n')
  # A zero crossing removes one factory immediately, then carries a reverse
  # construction-cost remainder until the following removal, as specified.
  b+=cond(check(kind+'_velocity','<',0)+' '+check(kind+'_progress','<=',0),
   setv('construction_continue',1)+'while_loop_effect = { limit = { '+check('construction_continue','=',1)+' '+check(kind+'_progress','<=',0)+' }\nAPDC_eco_demolish_'+kind+' = yes\n'+cond(check('demolish_done','=',1),add(kind+'_progress',cost),setv(kind+'_progress',0)+setv('construction_continue',0))+'}\n')
  s+=effect('advance_'+kind,b)
 return s

def build_planned():
 b='APDC_eco_initialize_stock_arrays = yes\n'
 b+=cond(CENTRAL_PLANNING,
  cond('NOT = { has_idea = APDC_eco_distribution_5 }',
   ''.join('remove_ideas = APDC_eco_distribution_'+str(i)+'\n' for i in range(1,5))+'add_ideas = APDC_eco_distribution_5\n'),
  cond('has_idea = APDC_eco_distribution_5','remove_ideas = APDC_eco_distribution_5\nadd_ideas = APDC_eco_distribution_1\n'))
 conversion='every_controlled_state = {\n'+''.join(
   f'set_temp_variable = {{ APDC_eco_convert = building_level@APDC_eco_private_{k} }}\n'
   f'if = {{ limit = {{ check_variable = {{ APDC_eco_convert > 0 }} }} set_building_level = {{ type = APDC_eco_private_{k} level = 0 }} '
   f'add_building_construction = {{ type = {native} level = APDC_eco_convert instant_build = yes }} }}\n'
   for k,native in [('civ','industrial_complex'),('mil','arms_factory')])+'}\nAPDC_eco_nationalize_stock = yes\nclr_country_flag = APDC_eco_statistics_today\nset_country_flag = APDC_eco_native_allocation_dirty\nset_country_flag = APDC_eco_planned_normalized\n'+setv('civ_progress',0)+setv('mil_progress',0)
 b+=cond(P+'disallows_private = yes',cond('OR = { NOT = { has_country_flag = APDC_eco_planned_normalized } has_country_flag = APDC_eco_private_stock_dirty '+check('private_civ_raw','>',0)+' '+check('private_mil_raw','>',0)+' }',conversion),'clr_country_flag = APDC_eco_planned_normalized\n')
 return effect('reconcile_planned',b)


def build_budget():
 # The first getter excludes factories assigned to the construction queue;
 # the second includes them. Verified against a live 15-CIV construction line.
 b=calc('construction_civ','num_of_civilian_factories_available_for_projects',('subtract','num_of_available_civilian_factories'),('max',0))
 b+=calc('working_mil','num_of_military_factories',('subtract','num_of_available_military_factories'),('max',0))
 b+=calc('working_nav','num_of_naval_factories',('subtract','num_of_available_naval_factories'),('max',0))
 research=setv('research_active',0)+setv('project_active',0)
 # Enumerate actual research subjects, never total or unlocked slot capacity.
 techs=set()
 for p in effective_files('common/technologies'):
  for n in parse(p.read_text('utf-8-sig')):
   if n.key=='technologies': techs.update(x.key for x in n.children if x.value is None)
 for t in sorted(techs): research+=cond('is_researching_technology = '+t,add('research_active',1))
 for p in effective_files('common/special_projects/projects'):
  for n in parse(p.read_text('utf-8-sig')):
   if n.value is None: research+=cond('is_special_project_being_researched = sp:'+n.key,add('project_active',1))
 research+='set_country_flag = { flag = APDC_eco_research_counted_today value = 1 days = 1 }\n'
 b+=cond('NOT = { has_country_flag = APDC_eco_research_counted_today }','APDC_eco_count_research_work = yes\n')
 b+=calc('head_tax_m',var('population_m'),('multiply',mod('head_tax')))
 b+=calc('consumption_tax_m',var('supply_m'),('multiply',mod('consumption_tax')))
 b+=calc('subsidies_m',var('supply_m'),('multiply',mod('subsidy')))
 b+=calc('welfare_cost_m',mod('food_cost'),('add',mod('education_cost')),('add',mod('medical_cost')),('multiply',var('population_m')))
 b+=calc('investment_cost_m',var('public_civ'),('add',var('private_civ')),('multiply',mod('investment_cost')))
 for name,count,base,factor in [('construction','construction_civ','construction_maintenance','construction_maintenance_factor'),('production','working_mil','mil_maintenance','mil_maintenance_factor'),('naval_production','working_nav','nav_maintenance','nav_maintenance_factor'),('research','research_active','research_maintenance','research_maintenance_factor'),('projects','project_active','project_maintenance','project_maintenance_factor')]:
  b+=calc(name+'_cost_m',mod(base),('multiply',var(count)),('multiply','{ value = '+mod(factor)+' add = 1 max = 0 }'))
 for kind in ['army','navy','air']:
  manpower={'army':'deployed_army_manpower_k','navy':'deployed_navy_manpower_k','air':'deployed_airforce_manpower_k'}[kind]
  b+=calc(kind+'_personnel_m',manpower,('divide',1000))
 b+=calc('army_personnel_m',var('army_personnel_m'),('add','{ value = amount_manpower_in_deployment_queue divide = 1000000 }'))
 # User decision 2026-10-23: exclude occupation garrisons. The native getter
 # reports required establishment, not actual filled personnel.
 b+=setv('garrison_personnel_m',0)
 for kind in ['army','navy','air']:
  b+=calc(kind+'_cost_m',var(kind+'_personnel_m'),('multiply',mod(kind+'_maintenance')),('multiply','{ value = '+mod(kind+'_maintenance_factor')+' add = 1 max = 0 }'))
 b+=calc('public_civ_profit_m',var('public_civ'),('multiply',var('goods_per_civ_m')))
 b+=calc('weekly_income_m',var('head_tax_m'),('add',var('consumption_tax_m')),('add',var('tariffs_m')),('add',var('public_civ_profit_m')),('add',var('finance_building_gain')))
 expenses=['subsidies','welfare_cost','investment_cost','construction_cost','production_cost','naval_production_cost','research_cost','projects_cost','army_cost','navy_cost','air_cost']
 b+=calc('weekly_expenses_m',0,*[('add',var(n+'_m')) for n in expenses])
 b+=calc('weekly_balance_m',var('weekly_income_m'),('subtract',var('weekly_expenses_m')))
 b+=calc('cash_display_m',var('cash_k'),('divide',1000),('add',var('cash_m')))
 s=effect('count_research_work',research)+effect('calculate_budget',b)
 s+=effect('normalize_cash',calc('cash_carry',var('cash_k'),('divide',1000),('round','down'))+add('cash_m',var('cash_carry'))+calc('cash_k',var('cash_carry'),('multiply',-1000),('add',var('cash_k'))))
 b='APDC_eco_migrate_development_scale = yes\nclr_country_flag = APDC_eco_research_counted_today\nAPDC_eco_collect_shared_building_output = yes\nAPDC_eco_calculate_budget = yes\n'+calc('weekly_whole',var('weekly_balance_m'),('round','down'))+calc('weekly_fraction',var('weekly_balance_m'),('subtract',var('weekly_whole')),('multiply',1000))
 b+=add('cash_m',var('weekly_whole'))+add('cash_k',var('weekly_fraction'))+'APDC_eco_normalize_cash = yes\nAPDC_eco_bankruptcy = yes\n'
 b+='APDC_eco_ensure_country_statistics = yes\n'+REFRESH_LIVING_GROWTH
 for k,*_ in TRACKS:
  b+=add(k,var(k+'_change') if k in LIVING_TRACKS else mod(k+'_weekly'))
  if k not in LIVING_TRACKS:
   b+=add(k,var(k+'_building_gain'))
 b+='APDC_eco_sync_development = yes\nAPDC_eco_refresh_policies = yes\n'+add('week_ticks',1)
 s+=effect('settle_week',b)
 return s

def build(runtime_only=True):
 if runtime_only:
  import json
  data=json.loads((WORK/'design_data.json').read_text('utf-8'))
 else:
  data=build_data();build_migration();adapt_system_api()
 install_native_cooldowns()
 from native_allocation import build as build_native_allocation
 build_native_allocation()
 s=build_laws(data)+build_initialize()+build_country()+build_trade()+build_growth()+build_planned()+build_budget()
 from factory_market import build as build_factory_market
 build_factory_market()
 s+=effect('assign_validation_cohort',cond('NOT = { has_variable = APDC_eco_validation_cohort }',setv('validation_cohort','global.APDC_eco_next_cohort')+'add_to_variable = { global.APDC_eco_next_cohort = 1 }\nmodulo_variable = { global.APDC_eco_next_cohort = 7 }\n'))
 s+=effect('daily_country','APDC_eco_initialize_country = yes\n'+ensure_development_scale()+'APDC_eco_enforce_native_economy = yes\nAPDC_eco_assign_validation_cohort = yes\nclr_country_flag = APDC_eco_statistics_today\nclr_country_flag = APDC_eco_research_counted_today\n'+cond(check('validation_cohort','=','global.APDC_eco_validation_day'),'set_country_flag = APDC_eco_equipment_dirty\nclr_country_flag = APDC_eco_planned_normalized\n')+'APDC_eco_ensure_equipment = yes\nAPDC_eco_ensure_country_statistics = yes\nAPDC_eco_reconcile_planned = yes\nAPDC_eco_refresh_policies = yes\nAPDC_eco_bankruptcy = yes\nAPDC_eco_calculate_country = yes\n')
 # Cash is settled weekly using that day's laws. Only an open human panel
 # needs a daily projection; an independent purchase popup refreshes its quote.
 daily_ui=cond('has_variable = APDC_eco_panel_open','APDC_eco_collect_shared_building_output = yes\nAPDC_eco_calculate_budget = yes\nAPDC_eco_sync_ui = yes',
               cond('has_variable = APDC_eco_purchase_open','APDC_eco_prepare_transaction = yes\n'
                    'APDC_eco_refresh_purchase_number_ui = yes\n'+add('ui_revision',1)))
 s+=effect('daily_after_market',cond('NOT = { AND = { '+OPENING_DATE+' } }',
                                  'APDC_eco_advance_civ = yes\nAPDC_eco_advance_mil = yes\n')
           +cond('has_country_flag = APDC_eco_plunder_active NOT = { has_country_flag = APDC_eco_statistics_today }',
             'APDC_eco_refresh_current_supply = yes\n')
           +'APDC_eco_produce_equipment = yes\n'+add('day_ticks',1)+cond('is_ai = no',daily_ui))
 import sys
 sys.path.insert(0, str(ROOT / 'tools'))
 from daily_simulation import economy_actions, economy_backend
 write('common/scripted_effects/APDC_economy_living_growth.txt',living_growth_runtime(data))
 write('common/scripted_effects/APDC_economy_backend.txt',economy_backend(s))
 # Generic on_daily/on_weekly fire in country scopes. A global date guard
 # runs world matching once, including when the initially selected tag changes.
 startup='every_country = { APDC_eco_initialize_country = yes APDC_eco_migrate_development_scale = yes }\nevery_country = { APDC_eco_calculate_country = yes }\nevery_country = { limit = { NOT = { has_global_flag = APDC_eco_market_v2_ready } } APDC_eco_market_bootstrap = yes }\n'
 daily=cond('NOT = { has_global_flag = APDC_eco_daily_tick_lock }',
  'set_global_flag = { flag = APDC_eco_daily_tick_lock value = 1 days = 1 }\nevery_country = { APDC_eco_daily_country = yes }\nAPDC_eco_market_bootstrap = yes\nAPDC_eco_validate_world_trade = yes\nAPDC_eco_market_daily = yes\nevery_country = { APDC_eco_daily_after_market = yes }\nadd_to_variable = { global.APDC_eco_validation_day = 1 }\nmodulo_variable = { global.APDC_eco_validation_day = 7 }\n')
 weekly=cond('NOT = { has_global_flag = APDC_eco_weekly_tick_lock }',
  'set_global_flag = { flag = APDC_eco_weekly_tick_lock value = 1 days = 7 }\nevery_country = { APDC_eco_settle_week = yes APDC_eco_step_construction_capacity = yes }\nAPDC_eco_clear_world_market = yes\n')
 control='ROOT = { clr_country_flag = APDC_eco_statistics_today clr_country_flag = APDC_eco_planned_normalized set_country_flag = APDC_eco_native_allocation_dirty }\nFROM = { clr_country_flag = APDC_eco_statistics_today clr_country_flag = APDC_eco_planned_normalized set_country_flag = APDC_eco_native_allocation_dirty }\n'
 war=cond('has_global_flag = APDC_eco_market_v2_ready','APDC_eco_validate_world_trade = yes\n')
 actions=block('on_actions',block('on_startup',block('effect',startup))+block('on_daily',block('effect',daily))+block('on_weekly',block('effect',weekly))+block('on_state_control_changed',block('effect',control))+block('on_war_relation_added',block('effect',war)))
 write('common/on_actions/zz_APDC_economy.txt',economy_actions(actions))
 print('Economy backend generated')

if __name__=='__main__':
 import sys
 build(runtime_only='--migrate' not in sys.argv)
