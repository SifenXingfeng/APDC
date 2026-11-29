"""Prepare and audit the genuinely independent state-decision lifecycle."""
from pathlib import Path
import json,hashlib,sys,re
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from pollution import write_json,parse,walk
from state_decisions_independent import REPORT,ASSETS,definitions,arr,status

def expect(name,condition):return f'if = {{ limit = {{ {condition} }} log = "QA_SD2 PASS {name}" }} else = {{ log = "QA_SD2 FAIL {name}" }}\n'

def check():
    data=json.loads((ASSETS/'runtime.json').read_text('utf-8'));assert data['independent'] and data['version']==2
    for folder in ('common/scripted_effects','common/scripted_triggers','common/scripted_guis','common/scripted_localisation','common/on_actions','common/dynamic_modifiers','events','interface'):
        for p in (ROOT/folder).glob('*state_decisions*'):
            text=p.read_text('utf-8-sig');parse(text)
            assert not re.search(r'\bactivate_(?:decision|mission)\s*=',text),p
    native=parse((ROOT/'common/decisions/APDC_state_development.txt').read_text('utf-8'))[0]
    assert all(n.get('allowed').val('always')=='no' and not n.get('modifier') and not n.get('complete_effect') for n in native.children)
    gui=(ROOT/'interface/APDC_state_decisions.gui').read_text('utf-8')
    assert not re.search(r'pdx_tooltip\s*=\s*"APDC_sd_\d+_TOOLTIP"',gui), 'Callback tooltips must be direct, not behind defined_text'
    local=(ROOT/'localisation/simp_chinese/APDC_state_decisions_l_simp_chinese.yml').read_text('utf-8-sig')
    assert not re.search(r'\$[A-Za-z_0-9.]+\$',local), 'Resolve normal localisation keys before GUI callback expansion'
    named={n.val('name'):n for n in walk(parse(gui)) if n.val('name')}
    for d in definitions():
        p='APDC_sd_'+str(d['id'])
        ready=named[p+'_row']
        assert not any('progress_' in (n.val('name') or '') for n in walk([ready])), 'Unselected rows must contain no progress controls'
        active=named[p+'_active_row']
        assert any(n.val('name')==p+'_running_clock' for n in active.children)
        for suffix in ('requirements','cancel_conditions','remove_conditions','complete_info','remove_info','timeout_info'):
            assert any(n.val('name')==p+'_'+suffix for n in ready.children)
    from reconstruction_qa import audit_layout
    audit_layout()
    result={'passed':True,'independent_runtime':True,'native_decision_activation_calls':0,'compatibility_ids_cannot_execute':len(native.children),'development_days':60,'factory_reservation':5,'pp_cost':0,'ready_rows_contain_no_progress':True,'tooltip_callbacks_bound_directly':True,'unresolved_localisation_macros':0,'visual_checked':False}
    write_json(REPORT/'static-validation.json',result);print(json.dumps(result))

def prepare(profile):
    from sea_pollution import private_profile
    import state_decisions_independent as builder
    private_profile(profile);d=profile/'driver'
    for folder in ('common/scripted_effects','common/scripted_triggers','common/dynamic_modifiers','common/decisions/categories','common/bop'):(d/folder).mkdir(parents=True,exist_ok=True)
    (profile/'settings.txt').write_text((profile/'settings.txt').read_text('utf-8').replace('x=1280 y=720','x=1920 y=1080'),'utf-8')
    base=(ASSETS/'definitions.txt').read_text('utf-8')
    extra='''
QA_instant = { id = 2 icon = generic_construction name = QA_SD2_INSTANT cost = 15 days_re_enable = 2 visible = { has_state_flag = QA_sd2_fixture } complete_effect = { add_to_variable = { QA_sd2_instant = 1 } } }
QA_once = { id = 3 icon = generic_construction name = QA_SD2_ONCE fire_only_once = yes visible = { has_state_flag = QA_sd2_fixture } complete_effect = { add_to_variable = { QA_sd2_once = 1 } } }
QA_mission = { id = 4 icon = generic_construction name = QA_SD2_MISSION days_mission_timeout = 3 fire_only_once = yes visible = { has_state_flag = QA_sd2_fixture } available = { has_state_flag = QA_sd2_success } timeout_effect = { add_to_variable = { QA_sd2_timeout = 1 } } complete_effect = { add_to_variable = { QA_sd2_successes = 1 } } }
QA_select = { id = 5 icon = generic_construction name = QA_SD2_SELECT days_mission_timeout = 5 selectable_mission = yes fire_only_once = yes visible = { has_state_flag = QA_sd2_fixture } available = { always = yes } complete_effect = { add_to_variable = { QA_sd2_selected = 1 } } }
QA_cancel = { id = 6 icon = generic_construction name = QA_SD2_CANCEL days_remove = 10 modifier = { civilian_factory_use = 2 } visible = { has_state_flag = QA_sd2_fixture } cancel_trigger = { has_state_flag = QA_sd2_cancel } cancel_effect = { add_to_variable = { QA_sd2_cancels = 1 } } remove_effect = { add_to_variable = { QA_sd2_removes = 1 } } }
QA_remove = { id = 7 icon = generic_construction name = QA_SD2_REMOVE days_remove = 10 visible = { has_state_flag = QA_sd2_fixture } remove_trigger = { has_state_flag = QA_sd2_remove } remove_effect = { add_to_variable = { QA_sd2_early_remove = 1 } } }
QA_unaffordable = { id = 8 icon = generic_construction name = QA_SD2_POOR cost = 999999 visible = { has_state_flag = QA_sd2_fixture } }
'''
    (profile/'definitions.txt').write_text(base+extra,'utf-8');items=definitions(profile/'definitions.txt')
    def write(path,data):
        path=d/path.relative_to(ROOT);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data.encode('utf-8') if isinstance(data,str) else data)
    builder.put=write;builder.runtime(items)
    loc={'QA_SD2_INSTANT':'QA 即时及冷却','QA_SD2_ONCE':'QA 一次性','QA_SD2_MISSION':'QA 紧急任务','QA_SD2_SELECT':'QA 可选择任务','QA_SD2_CANCEL':'QA 取消','QA_SD2_REMOVE':'QA 提前结束','QA_SD2_POOR':'QA 政治点不足'}
    (d/'localisation/simp_chinese/QA_sd2_l_simp_chinese.yml').write_text('l_simp_chinese:\n'+''.join(f' {k}:0 "{v}"\n' for k,v in loc.items()),'utf-8-sig')
    # Other languages reuse these fixture-only labels; production strings are
    # independently resolved in all ten project languages.
    for lang in ('english','french','german','spanish','braz_por','polish','russian','japanese','korean'):
        (d/('localisation/simp_chinese/QA_sd2_l_'+lang+'.yml')).write_text('l_'+lang+':\n'+''.join(f' {k}:0 "{v}"\n' for k,v in loc.items()),'utf-8-sig')
    builder.presentation(items,d/'localisation')
    b1='add_offsite_building = { type = industrial_complex level = 100 } set_political_power = 200 country_event = { id = QA_sd2.2 hours = 1 }'
    b2='log = "QA_SD2 BEGIN" set_variable = { QA_sd2_pp_before = political_power }\n'
    for sid in (64,65):b2+=f'{sid} = {{ add_building_construction = {{ type = infrastructure level = 2 instant_build = yes }} set_variable = {{ QA_sd2_infra_before = building_level@infrastructure }} APDC_sd_1_take = yes }}\n'
    b2+='64 = { APDC_sd_1_take = yes }\n'+expect('two_independent_projects','64 = { '+status(1,1)+' } 65 = { '+status(1,1)+' }')+expect('no_pp_for_development','check_variable = { political_power = QA_sd2_pp_before }')
    b2+='64 = { set_state_flag = QA_sd2_fixture APDC_sd_refresh_state = yes APDC_sd_2_take = yes APDC_sd_2_take = yes APDC_sd_3_take = yes APDC_sd_3_take = yes APDC_sd_4_activate_mission = yes APDC_sd_5_activate_mission = yes APDC_sd_5_take = yes APDC_sd_6_take = yes APDC_sd_7_take = yes APDC_sd_8_take = yes }\n'
    b2+=expect('instant_once_and_cooldown','64 = { check_variable = { QA_sd2_instant = 1 } check_variable = { QA_sd2_once = 1 } '+status(2,3)+' '+status(3,4)+' }')
    b2+=expect('selectable_mission','64 = { check_variable = { QA_sd2_selected = 1 } '+status(5,4)+' }')
    b2+='country_event = { id = QA_sd2.3 hours = 2 } country_event = { id = QA_sd2.4 days = 4 } country_event = { id = QA_sd2.5 days = 61 }\n'
    b3=expect('independent_native_factory_reservation','check_variable = { modifier@civilian_factory_use = 12 }')
    b3+='log = "QA_SD2 USE=[?modifier@civilian_factory_use]" 64 = { log = "QA_SD2 TIMER=[?APDC_sd_remaining] ACTOR=[?APDC_sd_actor^1] ROOT=[ROOT.GetName]" set_state_flag = QA_sd2_cancel set_state_flag = QA_sd2_remove }\n'
    b4=expect('automatic_mission_timeout','64 = { check_variable = { QA_sd2_timeout = 1 } '+status(4,4)+' }')
    b4+=expect('cancel_and_early_remove','64 = { check_variable = { QA_sd2_cancels = 1 } NOT = { has_variable = QA_sd2_removes } check_variable = { QA_sd2_early_remove = 1 } }')
    b4+=expect('cooldown_finished','64 = { '+status(2,0)+' }')+expect('cancel_releases_factories','check_variable = { modifier@civilian_factory_use = 10 }')
    b5=''
    for sid in (64,65):
        b5+=f'{sid} = {{ set_variable = {{ QA_sd2_delta = building_level@infrastructure }} subtract_from_variable = {{ QA_sd2_delta = QA_sd2_infra_before }} }}\n'
        b5+=expect(f'completed_and_infrastructure_{sid}',f'{sid} = {{ check_variable = {{ APDC_sd_development_completed = 1 }} check_variable = {{ QA_sd2_delta = -1 }} {status(1,0)} }}')
    b5+=expect('all_factory_reservation_released','check_variable = { modifier@civilian_factory_use = 0 }')
    b5+='64 = { APDC_sd_1_take = yes }\n'+expect('repeatable_development','64 = { '+status(1,1)+' }')+'log = "QA_SD2 COMPLETE"\n'
    events='add_namespace = QA_sd2\n'+''.join('country_event = { id = QA_sd2.'+str(i)+' hidden = yes is_triggered_only = yes immediate = {\n'+b+'\n} }\n' for i,b in enumerate((b1,b2,b3,b4,b5),1))
    (d/'events/QA_sd2.txt').write_text(events,'utf-8')
    (d/'common/on_actions/zzzzzz_QA_sd2.txt').write_text('on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_country_flag = QA_sd2_started } } set_country_flag = QA_sd2_started country_event = { id = QA_sd2.1 hours = 1 } } } } }\n','utf-8')
    write_json(profile/'fixture.json',{'independent':True,'extra_definitions':7,'native_runtime_changed':False});print(profile)

def verify(profile):
    log=(profile/'logs/game.log').read_text('utf-8-sig',errors='replace');errors=(profile/'logs/error.log').read_text('utf-8-sig',errors='replace')
    migration='QA_MIG BEGIN' in log
    result={'profile':str(profile),'kind':'migration' if migration else 'lifecycle','complete':('QA_MIG COMPLETE' if migration else 'QA_SD2 COMPLETE') in log,'passed':re.findall(r'QA_SD2 PASS [^\r\n]+',log),'failed':re.findall(r'QA_SD2 FAIL [^\r\n]+',log),'errors':[s for s in errors.splitlines() if any(t in s for t in ('APDC_state_decisions','APDC_sd.','APDC_sd_','QA_sd2'))]}
    write_json(REPORT/('migration-runtime-validation.json' if migration else 'runtime-validation.json'),result);print(json.dumps(result,ensure_ascii=False))
    assert result['complete'] and not result['failed'] and not result['errors'],result

def ui(profile,point,label,hover=False):
    import ctypes as C,time,subprocess,shutil
    from ctypes import wintypes as W
    if point is None:
        subprocess.run([sys.executable,'-X','utf8',str(ROOT/'tools/cold_war/capture_private.py'),str(profile)],check=True)
    elif not hover:
        from state_bop_probe import click
        click(profile,*point)
        subprocess.run([sys.executable,'-X','utf8',str(ROOT/'tools/cold_war/capture_private.py'),str(profile)],check=True)
    else:
        sys.path.insert(0,str(ROOT/'tools/parliament'));from private_messages import PrivateWindow
        w=PrivateWindow(profile);u=w.u
        u.GetCursorPos.argtypes=[C.POINTER(W.POINT)];u.ClientToScreen.argtypes=[W.HWND,C.POINTER(W.POINT)];u.GetWindowRect.argtypes=[W.HWND,C.POINTER(W.RECT)];u.SetWindowPos.argtypes=[W.HWND,W.HWND,C.c_int,C.c_int,C.c_int,C.c_int,W.UINT]
        old=W.RECT();u.GetWindowRect(w.hwnd,C.byref(old));pos=W.POINT();origin=W.POINT();u.GetCursorPos(C.byref(pos));u.ClientToScreen(w.hwnd,C.byref(origin));x,y=point
        try:
            u.SetWindowPos(w.hwnd,None,old.left+pos.x-origin.x-x,old.top+pos.y-origin.y-y,0,0,0x1|0x4|0x10)
            w.move(x,y);time.sleep(2)
            subprocess.run([sys.executable,'-X','utf8',str(ROOT/'tools/cold_war/capture_private.py'),str(profile)],check=True)
        finally:u.SetWindowPos(w.hwnd,None,old.left,old.top,0,0,0x1|0x4|0x10);w.close()
    REPORT.mkdir(parents=True,exist_ok=True);shutil.copy2(profile/'private-window.png',REPORT/(label+'.png'))
