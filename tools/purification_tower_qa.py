"""Private native fixtures for tower construction, live forecasts and weekly use."""
from pathlib import Path
import argparse,json,re,sys,shutil
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import purification_tower as t


def expect(name,condition):
    return f'if = {{ limit = {{ {condition} }} log = "QA_TOWER PASS {name}" }} else = {{ log = "QA_TOWER FAIL {name}" }}'


def prepare(profile):
    from sea_pollution import private_profile
    private_profile(profile)
    lines=['log = "QA_TOWER BEGIN"',
      expect('no_opening_towers',f'NOT = {{ any_state = {{ check_variable = {{ building_level@{t.BUILDING} > 0 }} }} }}'),
      'set_variable = { global.QA_tower_weeks_before = global.APDC_sea_pollution_weeks }','65 = {',
      f'set_variable = {{ QA_tower_original_level = building_level@{t.BUILDING} }}',
      'set_variable = { QA_tower_original_wall = building_level@APDC_isolation_wall }',
      'set_variable = { QA_tower_original_pollution = APDC_pollution }',
      'set_variable = { QA_tower_original_reconstruction = APDC_reconstruction }',
      f'set_building_level = {{ type = {t.BUILDING} level = 0 }}',
      'set_building_level = { type = APDC_isolation_wall level = 0 }',
      'APDC_pollution_preview = yes APDC_reconstruction_refresh = yes',
      'set_variable = { QA_tower_repair_base = APDC_reconstruction_repair }']
    for w in range(11):lines += [f'set_variable = {{ QA_tower_wall_base_{w} = APDC_wall_weekly_{w} }}']
    lines += [f'clr_global_flag = {t.READY}',
              'set_variable = { APDC_tower_weekly_0_5 = 999 }',
              'set_variable = { APDC_tower_repair_5 = 999 }',
              'APDC_pollution_preview_dirty_regions = yes',
              expect('saved_forecasts_rebuilt_before_settlement',f'has_global_flag = {t.READY} check_variable = {{ APDC_tower_weekly_0_5 < 999 }} check_variable = {{ APDC_tower_repair_5 < 999 }}')]
    for level in range(6):
        if level:lines += [f'add_building_construction = {{ type = {t.BUILDING} level = 1 instant_build = yes }}']
        lines += [expect(f'construction_level_{level}',f'check_variable = {{ building_level@{t.BUILDING} = {level} }}'),
          f'set_variable = {{ QA_tower_expected_repair = QA_tower_repair_base }} multiply_variable = {{ QA_tower_expected_repair = {1+t.REPAIR_PER_LEVEL*level:.1f} }}',
          expect(f'immediate_repair_cache_{level}',f'check_variable = {{ APDC_tower_repair_{level} = QA_tower_expected_repair }}'),
          f'log = "QA_TOWER LIVE{level} pollution=[APDCTowerPollutionWeekly] repairs=[APDCTowerPopulationRepair] [QATowerRepairTooltip] [QATowerPollutionTooltip]"']
        for w in range(11):
            lines += [f'set_variable = {{ QA_tower_expected_pollution = QA_tower_wall_base_{w} }} add_to_variable = {{ QA_tower_expected_pollution = {t.POLLUTION_PER_LEVEL*level:.2f} }}',
              expect(f'immediate_wall_{w}_tower_{level}',f'check_variable = {{ APDC_tower_weekly_{w}_{level} = QA_tower_expected_pollution }}')]
        lines += ['APDC_pollution_preview = yes APDC_reconstruction_preview = yes',
          f'set_variable = {{ QA_tower_expected_pollution = QA_tower_wall_base_0 }} add_to_variable = {{ QA_tower_expected_pollution = {t.POLLUTION_PER_LEVEL*level:.2f} }}',
          expect(f'actual_pollution_rate_{level}','check_variable = { APDC_pollution_weekly = QA_tower_expected_pollution }'),
          expect(f'actual_repair_rate_{level}','check_variable = { APDC_reconstruction_repair = QA_tower_expected_repair }')]
    lines += ['set_building_level = { type = APDC_isolation_wall level = 10 }',
      'set_variable = { APDC_pollution = 0.1 } APDC_pollution_preview = yes',
      expect('wall_does_not_reduce_purification',f'check_variable = {{ APDC_pollution_weekly = {t.POLLUTION_PER_LEVEL*5:.2f} }}'),
      'add_to_variable = { APDC_pollution = APDC_pollution_weekly } APDC_pollution_refresh_status = yes',
      expect('pollution_floor_zero','check_variable = { APDC_pollution = 0 }'),
      f'set_building_level = {{ type = {t.BUILDING} level = 0 }}',
      'APDC_pollution_preview = yes APDC_reconstruction_preview = yes',
      expect('demolition_removes_repair_bonus','check_variable = { APDC_tower_repair_bonus = 0 } check_variable = { APDC_reconstruction_repair = APDC_tower_repair_base }'),
      'set_variable = { APDC_pollution = QA_tower_original_pollution }',
      'set_variable = { APDC_reconstruction = QA_tower_original_reconstruction }',
      'set_building_level = { type = APDC_isolation_wall level = 0 }',
      'set_building_level = { type = APDC_isolation_wall level = QA_tower_original_wall }',
      'APDC_pollution_refresh_status = yes APDC_pollution_preview = yes APDC_reconstruction_refresh = yes','}',
      expect('no_extra_weekly_tick','check_variable = { global.APDC_sea_pollution_weeks = global.QA_tower_weeks_before }'),
      'log = "QA_TOWER DONE"']
    script='add_namespace = QA_tower\ncountry_event = { id = QA_tower.1 hidden = yes is_triggered_only = yes immediate = {\n'+'\n'.join(lines)+'\n} }\n'
    from cw import parse
    parse(script)
    (profile/'driver/events/QA_tower.txt').write_text(script,'utf8')
    (profile/'driver/common/on_actions/QA_tower.txt').write_text('on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_global_flag = QA_tower_started } } set_global_flag = QA_tower_started country_event = { id = QA_tower.1 hours = 1 } } } } }\n','utf8')
    defs=[]
    for name,key in [('QATowerRepairTooltip','APDC_RECONSTRUCTION_WEEKLY_TOOLTIP'),('QATowerPollutionTooltip','APDC_POLLUTION_WEEKLY_BODY')]:
        defs.append(f'defined_text = {{ name = {name} text = {{ trigger = {{ always = yes }} localization_key = {key} }} }}')
    (profile/'driver/common/scripted_localisation/QA_tower.txt').write_text('\n'.join(defs)+'\n','utf8')
    print(profile)


def verify(profile):
    log=(profile/'logs/game.log').read_text('utf-8-sig',errors='replace')
    passed=re.findall(r'QA_TOWER PASS ([^\r\n]+)',log);failed=re.findall(r'QA_TOWER FAIL ([^\r\n]+)',log)
    assert not failed,failed
    expected=(profile/'driver/events/QA_tower.txt').read_text('utf-8').count('QA_TOWER PASS ')
    assert len(passed)==expected and 'QA_TOWER DONE' in log,(len(passed),log[-1000:])
    for level in range(1,6):
        line=re.search(fr'QA_TOWER LIVE{level} (.*?)(?=\n\[|\Z)',log,re.S)[1]
        assert f'净化塔：\x11G{t.POLLUTION_PER_LEVEL*level:.2f}%' in line,line
        assert f'净化塔：\x11G+{100*t.REPAIR_PER_LEVEL*level:.2f}%' in line,line
        assert 'APDCTower' not in line and 'APDC_TOWER_' not in line,line
    errors=(profile/'logs/error.log').read_text('utf-8-sig',errors='replace')
    related=[l for l in errors.splitlines() if re.search(r'purification_tower|APDC_tower|APDC_local_weekly_pollution|APDC_population_natural_repair_factor|medical_center',l,re.I)]
    assert not related,related
    protection=json.loads((profile/'user-file-protection.json').read_text('utf8'))
    assert all(t.sha(Path(p))==h for p,h in protection['user_files_before'].items())
    evidence=t.REPORT/'native-a';evidence.mkdir(exist_ok=True)
    for rel in ['logs/game.log','logs/error.log','logs/system.log','silent-process.json','silent-stop.json','settings.txt','dlc_load.json','user-file-protection.json','driver/events/QA_tower.txt','driver/common/scripted_localisation/QA_tower.txt']:
        p=profile/rel
        if p.exists():
            q=evidence/rel;q.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,q)
    result={'passed':True,'native_assertions':len(passed),'actual_game_date':re.findall(r'\[(2060[^\]]+)\]',log)[-1],
      'native_live_tooltips_resolved':6,'immediate_wall_tower_combinations':66,'purification_independent_of_wall_reduction':True,'population_repairs_after_bonus':True,'user_files_unchanged':True,'related_errors':related,'front_end_visual_checked':False}
    t.dump(t.REPORT/'runtime-validation.json',result);print(json.dumps(result))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--prepare',type=Path);p.add_argument('--verify',type=Path);a=p.parse_args()
    if a.prepare:prepare(a.prepare)
    elif a.verify:verify(a.verify)
