"""Isolated tests of reusing the native balance-of-power decision list."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import sys
ROOT=Path(__file__).resolve().parents[1]
GAME=Path('D:/SteamLibrary/steamapps/common/Hearts of Iron IV')
REPORT=ROOT/'docs/state-decisions/20261122-bop-probe'
sys.path.insert(0,str(ROOT/'tools'))
from pollution import parse,walk,patches,write_json

def prepare(profile):
    from sea_pollution import private_profile
    private_profile(profile);d=profile/'driver'
    for folder in ('common/bop','common/decisions/categories','common/synchronized_dynamic_tokens'):(d/folder).mkdir(parents=True,exist_ok=True)
    settings=(profile/'settings.txt').read_text('utf-8').replace('x=1280 y=720','x=1920 y=1080')
    (profile/'settings.txt').write_text(settings,'utf-8')
    (d/'common/bop/QA_bop.txt').write_text('''QA_bop = {
 initial_value = 0 left_side = QA_bop_left right_side = QA_bop_right decision_category = QA_bop_category
 range = { id = QA_bop_middle min = -0.1 max = 0.1 modifier = { } }
 side = { id = QA_bop_left icon = GFX_idea_generic_agrarian_society range = { id = QA_bop_left_range min = -1 max = -0.1 modifier = { } } }
 side = { id = QA_bop_right icon = GFX_idea_generic_degauss_ship_hulls range = { id = QA_bop_right_range min = 0.1 max = 1 modifier = { } } }
}
''','utf-8')
    (d/'common/decisions/categories/QA_bop.txt').write_text('QA_bop_category = { icon = GFX_decision_category_power_struggle allowed = { tag = GER } visible = { always = yes } priority = 999 }\n','utf-8')
    (d/'common/decisions/QA_bop.txt').write_text('''QA_bop_category = {
 QA_bop_click = { icon = generic_construction allowed = { tag = GER } visible = { always = yes } available = { always = yes } cost = 0 complete_effect = { log = "QA_BOP NATIVE_CLICK" add_to_variable = { QA_bop_clicked = 1 } } }
 QA_bop_running = { icon = generic_construction allowed = { tag = GER } visible = { always = yes } available = { always = yes } cost = 0 days_remove = 300 modifier = { civilian_factory_use = 5 } complete_effect = { log = "QA_BOP NATIVE_START" } remove_effect = { log = "QA_BOP NATIVE_FINISH" } }
 QA_bop_mission = { icon = generic_construction allowed = { tag = GER } visible = { always = yes } available = { always = no } days_mission_timeout = 300 is_good = no timeout_effect = { log = "QA_BOP MISSION_FAIL" } }
 QA_bop_64 = { icon = generic_construction allowed = { tag = GER } visible = { check_variable = { QA_bop_selected_state = 64 } } available = { always = yes } cost = 0 complete_effect = { log = "QA_BOP STATE64_CLICK" } }
 QA_bop_65 = { icon = generic_construction allowed = { tag = GER } visible = { check_variable = { QA_bop_selected_state = 65 } } available = { always = yes } cost = 0 complete_effect = { log = "QA_BOP STATE65_CLICK" } }
}
''','utf-8')
    (d/'common/on_actions/zzzzzz_QA_bop.txt').write_text('''on_actions = {
 on_startup = { effect = { GER = { set_power_balance = { id = QA_bop set_default = yes } set_variable = { QA_bop_selected_state = 64 } } } }
 on_daily_GER = { effect = { if = { limit = { NOT = { has_country_flag = QA_bop_started } } set_country_flag = QA_bop_started activate_decision = QA_bop_running activate_mission = QA_bop_mission log = "QA_BOP READY country=[ROOT.GetName]" } } }
}
''','utf-8')
    # This is the unchanged native GUI template, instantiated by an SGUILayout
    # controller under a different parent. It keeps the exact window name and
    # every child name: the test does not assume renaming native controls works.
    source=(GAME/'interface/powerbalanceview.gui').read_text('utf-8-sig')
    assert 'name = "powerbalanceview"' in source
    (d/'interface/QA_bop_probe.gui').write_text('''guiTypes = {
 containerWindowType = { name = "QA_bop_host" position = { x = 600 y = 78 } size = { width = 0 height = 0 } clipping = no
  containerWindowType = { name = "QA_bop_player_hook" position = { x = 0 y = 0 } size = { width = 0 height = 0 } clipping = no }
 }
 containerWindowType = { name = "QA_bop_controls" position = { x = 1120 y = 700 } size = { width = 550 height = 120 }
  buttonType = { name = "QA_bop_switch" position = { x = 0 y = 0 } spriteType = "GFX_standard_button_88" buttonText = "QA_BOP_SWITCH" buttonFont = "hoi_16mbs" }
  buttonType = { name = "QA_bop_scope" position = { x = 100 y = 0 } spriteType = "GFX_standard_button_88" buttonText = "QA_BOP_SCOPE" buttonFont = "hoi_16mbs" }
  instantTextboxType = { name = "QA_bop_legend" position = { x = 0 y = 40 } font = "hoi_18mbs" text = "QA_BOP_LEGEND" maxWidth = 550 maxHeight = 60 }
 }
}
''','utf-8')
    # Empty parent first, then two copies of the exact native layout. Neither
    # duplicate registers a C++ power-balance controller by script alone.
    (d/'common/scripted_guis/QA_bop_probe.txt').write_text('''scripted_gui = {
 QA_bop_host = { context_type = player_context window_name = "QA_bop_host" visible = { always = yes } }
 QA_bop_clone_player = { context_type = player_context window_name = "powerbalanceview" parent_window_name = "QA_bop_player_hook" visible = { NOT = { has_global_flag = QA_bop_selected_test } } }
 QA_bop_clone_selected = { context_type = selected_state_context window_name = "powerbalanceview" parent_window_name = "QA_bop_selected_hook" visible = { has_global_flag = QA_bop_selected_test } }
 QA_bop_controls = { context_type = player_context window_name = "QA_bop_controls" visible = { always = yes }
  effects = {
   QA_bop_switch_click = { if = { limit = { check_variable = { QA_bop_selected_state = 64 } } set_variable = { QA_bop_selected_state = 65 } } else = { set_variable = { QA_bop_selected_state = 64 } } log = "QA_BOP SWITCH state=[?QA_bop_selected_state]" }
   QA_bop_scope_click = { if = { limit = { has_global_flag = QA_bop_selected_test } clr_global_flag = QA_bop_selected_test } else = { set_global_flag = QA_bop_selected_test } log = "QA_BOP SCOPE_SWITCH" }
  }
 }
}
''','utf-8')
    panel=(ROOT/'interface/countrystateview.gui').read_text('utf-8')
    root=next(n for n in walk(parse(panel)) if n.val('name')=='countrystateview')
    info=next(n for n in root.children if n.val('name')=='state_info_window')
    hook='containerWindowType = { name = "QA_bop_selected_hook" position = { x = 600 y = -100 } size = { width = 0 height = 0 } clipping = no }\n'
    (d/'interface/countrystateview.gui').write_text(patches(panel,[(info.start,info.start,hook)]),'utf-8')
    (d/'common/scripted_guis/APDC_state_decisions.txt').write_text('scripted_gui = {}\n','utf-8')
    loc={'QA_bop':'Native power balance test','QA_bop_category':'BOP only decision category','QA_bop_left':'Left','QA_bop_right':'Right','QA_bop_middle':'Middle','QA_bop_click':'NATIVE CLICK TEST','QA_bop_running':'NATIVE RUNNING 300 DAYS','QA_bop_mission':'NATIVE MISSION 300 DAYS','QA_bop_64':'STATE 64 DECISION','QA_bop_65':'STATE 65 DECISION','QA_BOP_SWITCH':'64 / 65','QA_BOP_SCOPE':'Scope','QA_BOP_LEGEND':'RIGHT: exact powerbalanceview template via scripted GUI. LEFT: native political BOP window.'}
    (d/'localisation/simp_chinese/QA_bop_l_simp_chinese.yml').write_text('l_simp_chinese:\n'+''.join(f' {k}:0 "{v}"\n' for k,v in loc.items()),'utf-8-sig')
    (d/'common/synchronized_dynamic_tokens/QA_bop.txt').write_text('\n'.join(('QA_bop_click','QA_bop_running','QA_bop_mission','QA_bop_64','QA_bop_65'))+'\n','utf-8')
    REPORT.mkdir(parents=True,exist_ok=True)
    write_json(REPORT/'fixture.json',{'profile':str(profile),'production_runtime_changed':False,'native_layout_sha256':hashlib.sha256(source.encode('utf-8')).hexdigest(),'tests':['native BOP category: active project and mission outside national decision tab','exact powerbalanceview via player_context scripted GUI','exact powerbalanceview via selected_state_context scripted GUI','country variable filters native rows for state 64 versus 65']})
    print(profile)

def click(profile,x,y):
    """Exercise only the owned private window, never the input desktop.

    On a non-input desktop GetCursorPos fails. The game's hit test falls back
    to (0,0); moving this QA window makes that point map to the intended client
    coordinate. No system cursor movement or desktop input injection is used.
    """
    import ctypes as C
    from ctypes import wintypes as W
    import time
    sys.path.insert(0,str(ROOT/'tools/parliament'))
    from private_messages import PrivateWindow
    w=PrivateWindow(profile);u=w.u
    u.GetCursorPos.argtypes=[C.POINTER(W.POINT)]
    u.ClientToScreen.argtypes=[W.HWND,C.POINTER(W.POINT)]
    u.GetWindowRect.argtypes=[W.HWND,C.POINTER(W.RECT)]
    u.SetWindowPos.argtypes=[W.HWND,W.HWND,C.c_int,C.c_int,C.c_int,C.c_int,W.UINT]
    old=W.RECT();assert u.GetWindowRect(w.hwnd,C.byref(old))
    pos=W.POINT();origin=W.POINT();cursor_ok=u.GetCursorPos(C.byref(pos));assert u.ClientToScreen(w.hwnd,C.byref(origin))
    try:
        assert u.SetWindowPos(w.hwnd,None,old.left+pos.x-origin.x-x,old.top+pos.y-origin.y-y,0,0,0x1|0x4|0x10)
        w.send(0x1c,1,0);w.send(0x6,1,0);w.send(0x7,0,0)
        time.sleep(.5);w.click(x,y);time.sleep(1)
    finally:
        assert u.SetWindowPos(w.hwnd,None,old.left,old.top,0,0,0x1|0x4|0x10)
        w.close()
    listing=profile/'bop-actions.json';rows=json.loads(listing.read_text('utf-8')) if listing.exists() else []
    rows.append({'click':[x,y],'input_desktop_switched':False,'cursor_moved':False,'cursor_read_succeeded':bool(cursor_ok),'only_owned_private_window_moved':True})
    write_json(listing,rows);print(json.dumps(rows[-1]))

def capture(profile,label):
    sys.path.insert(0,str(ROOT/'tools/cold_war'))
    from capture_private import run
    run(profile);REPORT.mkdir(parents=True,exist_ok=True)
    shutil.copy2(profile/'private-window.png',REPORT/(label+'.png'))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--prepare',type=Path);p.add_argument('--profile',type=Path);p.add_argument('--click',nargs=2,type=int);p.add_argument('--capture');a=p.parse_args()
    if a.prepare:prepare(a.prepare)
    elif a.profile:
        if a.click:click(a.profile,*a.click)
        if a.capture:capture(a.profile,a.capture)
    else:p.error('Specify --prepare or --profile')
