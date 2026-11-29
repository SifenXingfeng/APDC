"""Prepare/audit a private political-setup QA profile; never launch a game."""
from pathlib import Path
import argparse
import datetime
import hashlib
import json
import re
import shutil
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from import_political_setup import ROOT, BACKUP, REPORT, Writer, sha

PROFILE=Path('D:/APDC_PoliticalQA_20261111')
USER=Path('C:/Users/ASUS/Documents/Paradox Interactive/Hearts of Iron IV')


def protected():
    paths=[USER/p for p in ['settings.txt','pdx_settings.txt','dlc_load.json','continue_game.json','continue_game_data.json']]
    paths+=list((USER/'save games').glob('*autosave*'))
    return {str(p):sha(p.read_bytes()) for p in paths if p.is_file()}


def prepare():
    assert not (PROFILE/'silent-process.json').exists(),'Use a new QA path or audit the existing run first'
    PROFILE.mkdir(parents=True,exist_ok=True);(PROFILE/'mod').mkdir(exist_ok=True)
    for p in (USER/'logs').glob('*'):
        if p.is_file():
            dst=BACKUP/'logs-before'/p.name;dst.parent.mkdir(parents=True,exist_ok=True)
            if not dst.exists():shutil.copy2(p,dst)
    descriptor=(ROOT/'descriptor.mod').read_text('utf8')
    descriptor=re.sub(r'^path=.*$',lambda m:'path="'+ROOT.as_posix()+'"',descriptor,flags=re.M)
    (PROFILE/'mod/APDC.mod').write_text(descriptor,'utf8')
    driver=PROFILE/'driver'
    for d in ['common/on_actions','common/defines']:(driver/d).mkdir(parents=True,exist_ok=True)
    (PROFILE/'mod/political_diagnostics.mod').write_text('name="APDC political diagnostics"\npath="'+driver.as_posix()+'"\ndependencies={ "少女前线-APDC" }\nsupported_version="1.19.*"\n','utf8')
    original=json.loads((USER/'dlc_load.json').read_text('utf-8-sig'))
    (PROFILE/'dlc_load.json').write_text(json.dumps({'enabled_mods':['mod/APDC.mod','mod/political_diagnostics.mod'],'disabled_dlcs':original.get('disabled_dlcs',[])}),'utf8')
    (PROFILE/'settings.txt').write_text('language="l_simp_chinese"\ngraphics={ size={ x=1280 y=720 } min_gui={ x=1280 y=720 } gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 maxanisotropy=0 vsync=no }\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="MONTHLY"\n','utf8')
    # Diagnostic logs do not rewrite countries, leaders or political data.
    (driver/'common/on_actions/zzzzzz_political_diagnostics.txt').write_text('on_actions = {\non_startup = { effect = { log = "APDC_POLITICAL_QA START date=[GetDateText]" } }\non_daily_GER = { effect = { log = "APDC_POLITICAL_QA DAY date=[GetDateText]" } }\n}\n','utf8')
    evidence={'profile':str(PROFILE),'project':str(ROOT),'prepared_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'user_files_before':protected(),'user_dlc_load':original,'test_dlc_load':json.loads((PROFILE/'dlc_load.json').read_text('utf8')),
        'purpose':'isolated GER 2060 validation of the current project, without modifying normal user settings or saves'}
    (REPORT/'runtime-preparation.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n','utf8')
    print(json.dumps({'profile':str(PROFILE),'status':'prepared','user_settings_written':False}))


def audit():
    before=json.loads((REPORT/'runtime-preparation.json').read_text('utf8'))
    current=protected();unchanged=before['user_files_before']==current
    game=(PROFILE/'logs/game.log').read_text('utf-8-sig',errors='replace') if (PROFILE/'logs/game.log').exists() else ''
    errors=(PROFILE/'logs/error.log').read_text('utf-8-sig',errors='replace') if (PROFILE/'logs/error.log').exists() else ''
    relevant=[l for l in errors.splitlines() if re.search(r'APDC_2060|APDC_head_of_state|2060_reference|ceremonial|traditional_patriotism|APDC_deccan|APDC_create_(?:commonwealth|silk_road|pan_european|islamic_state|al_qaeda)|country_leader_desc|political_diagnostics',l,re.I)]
    saves=[{'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())} for p in (PROFILE/'save games').glob('*.hoi4')]
    result={'user_files_preserved':unchanged,'daily_progress':re.findall(r'APDC_POLITICAL_QA DAY[^\r\n]*',game),
        'relevant_error_lines':relevant,'save_files':saves,'note':'Actual progression and autosave evidence. See actual-save-validation.json for independent state and country checks; default ceremonial portraits are user-approved.'}
    for name in ['game.log','error.log','system.log','setup.log']:
        p=PROFILE/'logs'/name
        if p.exists():shutil.copy2(p,REPORT/('runtime-'+name))
    for name in ['silent-process.json','silent-stop.json']:
        p=PROFILE/name
        if p.exists():shutil.copy2(p,REPORT/name)
    (REPORT/'runtime-diagnostic.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')
    print(json.dumps({'user_files_preserved':unchanged,'days_advanced':len(result['daily_progress']),'last_day':result['daily_progress'][-1:] ,'relevant_error_lines':relevant,'save_files':saves},ensure_ascii=False,indent=2))


def preview():
    """Read-only native rendering fixture; never changes any country data."""
    from import_political_setup import PARTIES, native_leader_tooltip
    driver=PROFILE/'driver'
    for rel in ['interface','common/scripted_guis','localisation/simp_chinese']:(driver/rel).mkdir(parents=True,exist_ok=True)
    gui='guiTypes = { containerWindowType = { name = "APDC_political_native_preview" position = { x = 20 y = 85 } size = { width = 1240 height = 620 }\n'
    gui+='background = { name = "bg" spriteType = "GFX_tiled_bg" }\n'
    effects='';loc='l_simp_chinese:\n'
    selected=[];seen=set()
    for e in json.loads((REPORT/'ceremonial-display.json').read_text('utf8')):
        if e['tag'] not in seen:selected.append(e);seen.add(e['tag'])
    for i,e in enumerate(selected):
        x=(i%4)*305+10;y=(i//4)*220+10;name='qa_head_'+e['tag'];regime='conservatism' if e['tag']=='SWI' else 'dictatorship'
        gui+='buttonType = { name = "'+name+'" position = { x = '+str(x)+' y = '+str(y)+' } quadTextureSprite = "'+e['portrait']+'" scale = 0.65 bound_tooltip = { '+native_leader_tooltip(e['character'],regime)+' } }\n'
        gui+='instantTextBoxType = { name = "'+name+'_text" position = { x = '+str(x+110)+' y = '+str(y)+' } font = "hoi_16mbs" text = "'+name+'_text" maxWidth = 185 maxHeight = 180 }\n'
        loc+=' '+name+'_text:0 "['+e['tag']+'.GetName]\\n[!'+name+'_click]\\n\\n实际执政者：\\n['+e['tag']+'.GetLeader]"\n'
        effects+=name+'_click = { custom_effect_tooltip = { '+native_leader_tooltip(e['character'],regime)+' } }\n'
    for i,(name,g) in enumerate(PARTIES.items()):
        x=20+i*135
        gui+='iconType = { name = "qa_ideology_'+g+'" position = { x = '+str(x)+' y = 465 } spriteType = "GFX_ideology_'+g+'_group" scale = 0.8 }\n'
        gui+='instantTextBoxType = { name = "qa_label_'+g+'" position = { x = '+str(x-10)+' y = 525 } font = "hoi_16mbs" text = "'+g+'" maxWidth = 130 maxHeight = 40 }\n'
    (driver/'interface/APDC_political_native_preview.gui').write_text(gui+'} }\n','utf8')
    (driver/'common/scripted_guis/APDC_political_native_preview.txt').write_text('scripted_gui = { APDC_political_native_preview = { window_name = "APDC_political_native_preview" context_type = player_context visible = { has_global_flag = apdc_parl_bootstrapped } effects = { '+effects+' } } }\n','utf8')
    (driver/'localisation/simp_chinese/APDC_political_native_preview_l_simp_chinese.yml').write_text(loc,'utf-8-sig')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('operation',choices=['prepare','audit']);p.add_argument('--profile',type=Path);p.add_argument('--visual-preview',action='store_true');a=p.parse_args()
    if a.profile:PROFILE=a.profile
    prepare() if a.operation=='prepare' else audit()
    if a.visual_preview:preview()
