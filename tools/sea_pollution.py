"""Maintain sea pollution; private interface probes never alter game data."""
from pathlib import Path
import argparse
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
GAME=Path('D:/SteamLibrary/steamapps/common/Hearts of Iron IV')
REPORT=ROOT/'docs/pollution/20261122-sea-implementation'
ASSETS=ROOT/'tools/assets/pollution/sea'


def install_binding_probe():
    """Install reversible UI-only diagnostics for the user's manual sea clicks."""
    import hashlib
    import re
    from datetime import datetime, timezone, timedelta
    sys.path.insert(0,str(ROOT/'tools/unit_overhaul'))
    from cw import parse,walk
    marker=ROOT/'tools/.sea-binding-probe.json'
    assert not marker.exists(),'A binding probe is already installed; restore it first.'
    panel=ROOT/'interface/naval_strategic_region_view.gui'
    original=panel.read_text('utf-8')
    root=next(n for n in walk(parse(original)) if n.val('name')=='navalregionview')
    # Last child: draw above the opaque new header, rather than underneath it.
    label='''
        instantTextboxType = {
            name = "APDC_sea_binding_native_probe"
            position = { x = 8 y = -70 }
            font = "hoi_14mbs"
            text = "APDC_SEA_BINDING_NATIVE_LINE"
            maxWidth = 418 maxHeight = 22
            pdx_tooltip = "APDC_SEA_BINDING_NATIVE_TOOLTIP"
        }
'''
    patched=original[:root.value_end-1]+label+original[root.value_end-1:]
    gui='guiTypes = {\n'
    scripts='scripted_gui = {\n'
    locdefs=[]
    loc={
        'APDC_SEA_BINDING_NATIVE_LINE':'§YA 海区绑定测试（原生窗口）§!  区域=[?region_id|0] 州=[?state_id|0]',
        'APDC_SEA_BINDING_BY_NAME_LINE':'§YB 附加窗口（名称）§!  区域=[?region_id|0] 州=[?state_id|0]',
        'APDC_SEA_BINDING_BY_INSTANCE_LINE':'§YC 附加窗口（实例）§!  区域=[?region_id|0] 州=[?state_id|0]',
        'APDC_SEA_BINDING_VALUES':'ROOT=[ROOT.GetName] ID=[ROOT.GetID]\\nTHIS=[THIS.GetName] ID=[THIS.GetID]\\nFROM=[FROM.GetName] ID=[FROM.GetID]\\nregion_id=[?region_id|0] state_id=[?state_id|0]\\nFROM.region_id=[?FROM.region_id|0] FROM.state_id=[?FROM.state_id|0]',
    }
    for suffix,y,parent in (('by_name',-47,'navalregionview'),('by_instance',-24,'navalregionview_instance')):
        name='APDC_sea_binding_'+suffix
        key='APDC_SEA_BINDING_'+suffix.upper()
        gui+=f'containerWindowType = {{ name = {name} position = {{ x = 8 y = {y} }} size = {{ width = 418 height = 22 }} instantTextboxType = {{ name = text position = {{ x = 0 y = 0 }} font = hoi_14mbs text = {key}_LINE maxWidth = 418 maxHeight = 22 pdx_tooltip = {key}_TOOLTIP }} }}\n'
        scripts+=f'{name} = {{ context_type = player_context window_name = {name} parent_window_name = "{parent}" visible = {{ always = yes }} }}\n'
    gui+='}\n';scripts+='}\n'
    for suffix in ('NATIVE','BY_NAME','BY_INSTANCE'):
        function='APDCSeaBinding'+suffix.replace('_','')
        loc['APDC_SEA_BINDING_'+suffix+'_TOOLTIP']='['+function+']'
        log='APDC_SEA_BINDING source='+suffix+' root=[ROOT.GetName] this=[THIS.GetName] from=[FROM.GetName] root_id=[ROOT.GetID] this_id=[THIS.GetID] from_id=[FROM.GetID] region_id=[?region_id|0] state_id=[?state_id|0] from_region=[?FROM.region_id|0] from_state=[?FROM.state_id|0]'
        locdefs.append('defined_text = { name = '+function+' text = { trigger = { log = "'+log+'" always = yes } localization_key = APDC_SEA_BINDING_VALUES } text = { localization_key = APDC_SEA_BINDING_VALUES } }\n')
    names=(ROOT/'localisation/replace/zzzz_apdc_map_geography_l_simp_chinese.yml').read_text('utf-8-sig')
    for rid in (16,18):
        value=re.search(r'^\s*STRATEGICREGION_'+str(rid)+r':\d*\s+"([^"\r\n]*)"',names,re.M)
        assert value,rid
        key='APDC_SEA_BINDING_ORIGINAL_'+str(rid)
        loc[key]=value[1]
        fn='APDCSeaBindingRegionName'+str(rid)
        loc['STRATEGICREGION_'+str(rid)]='['+fn+']'
        # Avoid GetName here: calling it while resolving the region's name
        # would recursively request this same localisation.
        log=f'APDC_SEA_BINDING source=REGION_NAME bound_region={rid} root_id=[ROOT.GetID] this_id=[THIS.GetID] from_id=[FROM.GetID] region_id=[?region_id|0] state_id=[?state_id|0] from_region=[?FROM.region_id|0] from_state=[?FROM.state_id|0]'
        locdefs.append(f'defined_text = {{ name = {fn} text = {{ trigger = {{ log = "{log}" always = yes }} localization_key = {key} }} text = {{ localization_key = {key} }} }}\n')
    local='l_simp_chinese:\n'+''.join(' '+k+':0 "'+v+'"\n' for k,v in loc.items())
    files={panel:patched.encode('utf-8'),
           ROOT/'interface/APDC_sea_binding_probe.gui':gui.encode('utf-8'),
           ROOT/'common/scripted_guis/APDC_sea_binding_probe.txt':scripts.encode('utf-8'),
           ROOT/'common/scripted_localisation/APDC_sea_binding_probe.txt':''.join(locdefs).encode('utf-8'),
           ROOT/'localisation/replace/zzzzzzzzzzzz_APDC_sea_binding_probe_l_simp_chinese.yml':local.encode('utf-8-sig')}
    for path,data in files.items():
        if path.suffix in ('.gui','.txt'):parse(data.decode('utf-8'))
    backup=ROOT.parent/'.codex_backups/APDC'/(datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%d-%H%M%S')+'-user-sea-binding-probe')
    backup.mkdir(parents=True)
    records={}
    for path,data in files.items():
        rel=path.relative_to(ROOT).as_posix()
        records[rel]={'existed':path.is_file(),'installed_sha256':hashlib.sha256(data).hexdigest()}
        if path.is_file():
            before=path.read_bytes();q=backup/'before'/rel;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(before)
            records[rel]['before_sha256']=hashlib.sha256(before).hexdigest()
    record={'backup':str(backup),'files':records,'gameplay_changed':False,'target_regions':{'16':'北海','18':'英吉利海峡'},'requires_restart':True}
    marker.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n','utf-8')
    for path,data in files.items():path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    REPORT.mkdir(parents=True,exist_ok=True);(REPORT/'user-binding-probe-installed.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'installed':True,'files':len(files),'gameplay_changed':False,'backup':str(backup),'manual_steps':['Start APDC normally and pause','Open North Sea and hover A/B/C diagnostic rows for 2 seconds','Open English Channel and repeat','Tell the assistant when done; screenshots are helpful if rows are absent']},ensure_ascii=False))


def restore_binding_probe():
    import hashlib
    marker=ROOT/'tools/.sea-binding-probe.json'
    record=json.loads(marker.read_text('utf-8'));backup=Path(record['backup'])
    for rel,item in record['files'].items():
        p=ROOT/rel
        assert p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==item['installed_sha256'],('Probe file changed; preserve concurrent edits',rel)
    for rel,item in record['files'].items():
        p=ROOT/rel
        if item['existed']:p.write_bytes((backup/'before'/rel).read_bytes())
        else:p.unlink()
    marker.unlink()
    (REPORT/'user-binding-probe-restored.json').write_text(json.dumps({'restored':True,'backup':str(backup)},indent=2)+'\n','utf-8')
    print('Temporary sea binding diagnostics restored.')


def private_profile(profile):
    """Prepare only this system's evidence; never overwrite another QA report."""
    import re
    import hashlib
    assert not profile.exists(),profile
    for d in ('mod','driver/events','driver/common/on_actions','driver/common/modifiers','driver/interface','driver/common/scripted_guis','driver/common/scripted_localisation','driver/localisation/simp_chinese'):(profile/d).mkdir(parents=True,exist_ok=True)
    text=re.sub(r'^path=.*$','path="'+ROOT.as_posix()+'"',(ROOT/'descriptor.mod').read_text('utf-8-sig'),flags=re.M)
    (profile/'mod/APDC.mod').write_text(text,'utf-8')
    (profile/'mod/QA.mod').write_text('name="APDC sea replacement probe"\npath="'+(profile/'driver').as_posix()+'"\ndependencies={ "少女前线-APDC" }\n','utf-8')
    (profile/'dlc_load.json').write_text(json.dumps({'enabled_mods':['mod/APDC.mod','mod/QA.mod'],'disabled_dlcs':[]}), 'utf-8')
    (profile/'settings.txt').write_text('language="l_simp_chinese"\ngraphics={ size={ x=1280 y=720 } min_gui={ x=1280 y=720 } gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 vsync=no }\ncorner_scrolling=no\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="MONTHLY"\n','utf-8')
    user=Path('C:/Users/ASUS/Documents/Paradox Interactive/Hearts of Iron IV')
    files=[p for name in ('settings.txt','pdx_settings.txt','dlc_load.json','continue_game.json','gameplaysettings.txt','save games/autosave.hoi4') if (p:=user/name).is_file()]
    protection={'profile':str(profile),'user_files_before':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
    (profile/'user-file-protection.json').write_text(json.dumps(protection,indent=2)+'\n','utf-8')


def prepare_context_probe(profile):
    """Test newer contextual text in the native view, in an isolated profile."""
    private_profile(profile)
    sys.path.insert(0,str(ROOT/'tools/unit_overhaul'))
    from cw import parse,walk
    driver=profile/'driver'
    source=(ROOT/'interface/naval_strategic_region_view.gui').read_text('utf-8')
    panel=next(n for n in walk(parse(source)) if n.val('name')=='navalregionview')
    controls=[]
    for name,y,prop,expr in (
        ('native_context',-70,'context_aware_text','QA_SEA_CONTEXT_NATIVE'),
        ('explicit_country',-48,'context_aware_text','QA_SEA_CONTEXT_EXPLICIT'),
        ('bound_country',-26,'bound_text','QA_SEA_CONTEXT_BOUND')):
        controls.append(f'instantTextboxType = {{ name = "QA_{name}" position = {{ x = 8 y = {y} }} font = "hoi_18mbs" {prop} = "{expr}" maxWidth = 418 maxHeight = 20 }}\n')
    source=source[:panel.value_end-1]+''.join(controls)+source[panel.value_end-1:]
    (driver/'interface/naval_strategic_region_view.gui').write_text(source,'utf-8')
    (driver/'interface/QA_sea_context.gui').write_text('guiTypes = { containerWindowType = { name = QA_sea_context_control position = { x = 440 y = -55 } size = { width = 600 height = 60 } instantTextboxType = { name = text position = { x = 0 y = 0 } font = hoi_18mbs context_aware_text = QA_SEA_CONTEXT_CONTROL maxWidth = 600 maxHeight = 60 } } }\n','utf-8')
    (driver/'common/scripted_guis/QA_sea_context.txt').write_text('scripted_gui = { QA_sea_context_control = { context_type = player_context window_name = QA_sea_context_control parent_window_name = "navalregionview" visible = { always = yes } } }\n','utf-8')
    definitions=[]
    for name in ('Native','Explicit','Bound','Control'):
        definitions.append('defined_text = { name = QASeaContext'+name+' text = { trigger = { log = "QA_SEA_CONTEXT source='+name+' ROOT=[ROOT.GetName] THIS=[THIS.GetName] FROM=[FROM.GetName] state=[THIS.GetID] region_var=[?region_id|0]" always = yes } localization_key = QA_SEA_CONTEXT_VALUES } }\n')
    (driver/'common/scripted_localisation/QA_sea_context.txt').write_text(''.join(definitions),'utf-8')
    (driver/'localisation/simp_chinese/QA_sea_context_l_simp_chinese.yml').write_text('l_simp_chinese:\n QA_SEA_CONTEXT_NATIVE:0 "A native [QASeaContextNative]"\n QA_SEA_CONTEXT_EXPLICIT:0 "B explicit [GER.QASeaContextExplicit]"\n QA_SEA_CONTEXT_BOUND:0 "C bound [GER.QASeaContextBound]"\n QA_SEA_CONTEXT_CONTROL:0 "D control [QASeaContextControl]"\n QA_SEA_CONTEXT_VALUES:0 "ROOT=[ROOT.GetName] state=[THIS.GetID] region=[?region_id|0]"\n','utf-8-sig')
    (driver/'events/QA_sea_context.txt').write_text('add_namespace = QA_sea_context\ncountry_event = { id = QA_sea_context.1 hidden = yes is_triggered_only = yes immediate = { log = "QA_SEA_CONTEXT READY" } }\n','utf-8')
    (driver/'common/on_actions/zzzz_QA_sea_context.txt').write_text('on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_global_flag = QA_sea_context_started } } set_global_flag = QA_sea_context_started country_event = { id = QA_sea_context.1 hours = 1 } } } } }\n','utf-8')
    print(profile)


def prepare_modifier_panel_probe(profile, province_only=False):
    """Compare region-static and live province modifiers in the native UI."""
    import re
    private_profile(profile)
    driver=profile/'driver'
    for name in ('map/strategicregions','common/scripted_triggers'):
        (driver/name).mkdir(parents=True,exist_ok=True)
    panel=(ROOT/'interface/naval_strategic_region_view.gui').read_text('utf-8')
    panel=panel.replace('size = { width = 148 height = 47 }','size = { width = 296 height = 94 }').replace('position = { x = 273 y = 134 }','position = { x = 125 y = 134 }').replace('max_slots_horizontal = 1','max_slots_horizontal = 8').replace('max_slots_vertical = 4','max_slots_vertical = 2')
    (driver/'interface/naval_strategic_region_view.gui').write_text(panel,'utf-8')
    region=next((ROOT/'map/strategicregions').glob('16-*'))
    text=region.read_text('utf-8-sig')
    block='static_modifiers = {\n'+(' water_modifier_shark_infested = always\n' if province_only else ''.join(' QA_sea_fixed_'+s+' = always\n' for s in ('white','green','yellow','red'))+' QA_sea_cond_yellow = QA_sea_test_yellow\n QA_sea_cond_red = QA_sea_test_red\n')
    if re.search(r'static_modifiers\s*=\s*\{',text):text=re.sub(r'static_modifiers\s*=\s*\{',block,text,count=1)
    else:text=text.replace('weather',block+'}\nweather',1)
    (driver/'map/strategicregions'/region.name).write_text(text,'utf-8')
    target=next((ROOT/'map/strategicregions').glob('18-*')).read_text('utf-8-sig')
    provinces=[int(x) for x in re.findall(r'\d+',re.search(r'provinces\s*=\s*\{([^}]+)',target)[1])]
    yellow='naval_attrition = 0.25 naval_speed_factor = -0.25 naval_detection = -0.25 positioning = -0.25 navy_casualty_on_sink = 0.5'
    red='naval_attrition = 0.5 naval_speed_factor = -0.5 naval_detection = -0.5 positioning = -0.5 navy_casualty_on_sink = 1'
    modifiers=''.join('QA_sea_fixed_'+s+' = { '+({'white':'','green':'','yellow':yellow,'red':red}[s])+' }\n' for s in ('white','green','yellow','red'))
    for kind in ('cond','province'):
        modifiers+=f'QA_sea_{kind}_yellow = {{ {yellow} }}\nQA_sea_{kind}_red = {{ {red} }}\n'
    # The region database resolves names during map loading. Put the probe
    # definitions into the effective native static database, preserving APDC.
    database=(ROOT/'common/modifiers/00_static_modifiers.txt').read_text('utf-8-sig')
    (driver/'common/modifiers/00_static_modifiers.txt').write_text(database+'\n'+modifiers,'utf-8')
    (driver/'common/scripted_triggers/QA_sea_panel.txt').write_text('QA_sea_test_yellow = { NOT = { has_global_flag = QA_sea_panel_red } }\nQA_sea_test_red = { has_global_flag = QA_sea_panel_red }\n','utf-8')
    province_block=' '.join('id = '+str(v) for v in provinces)
    def apply_status(status):
        return '64 = { '+''.join(f'remove_province_modifier = {{ static_modifiers = {{ QA_sea_province_yellow QA_sea_province_red }} province = {v} }} add_province_modifier = {{ static_modifiers = {{ QA_sea_province_{status} }} province = {v} }}\n' for v in provinces)+'}\n'
    init=apply_status('yellow')
    if province_only:
        source=region.read_text('utf-8-sig')
        north_ids=re.findall(r'\d+',re.search(r'provinces\s*=\s*\{([^}]+)',source)[1])
        names=' '.join('QA_sea_fixed_'+s for s in ('white','green','yellow','red'))
        init+='64 = { '+''.join(f'remove_province_modifier = {{ static_modifiers = {{ {names} }} province = {v} }} add_province_modifier = {{ static_modifiers = {{ {names} }} province = {v} }}\n' for v in north_ids)+'}\n'
    init+='log = "QA_SEA_PANEL READY region=16 test_statuses=4; region=18 province_yellow"\n'
    toggle='if = { limit = { has_global_flag = QA_sea_panel_red } clr_global_flag = QA_sea_panel_red '+apply_status('yellow')+'log = "QA_SEA_PANEL TOGGLE YELLOW" } else = { set_global_flag = QA_sea_panel_red '+apply_status('red')+'log = "QA_SEA_PANEL TOGGLE RED" }'
    (driver/'events/QA_sea_panel.txt').write_text('add_namespace = QA_sea_panel\ncountry_event = { id = QA_sea_panel.1 hidden = yes is_triggered_only = yes immediate = { '+init+' } }\ncountry_event = { id = QA_sea_panel.2 hidden = yes is_triggered_only = yes immediate = { '+toggle+' } }\n','utf-8')
    (driver/'common/on_actions/zzzz_QA_sea_panel.txt').write_text('on_actions = { on_startup = { effect = { GER = { country_event = { id = QA_sea_panel.1 } } } } }\n','utf-8')
    (driver/'interface/QA_sea_panel.gui').write_text('guiTypes = { containerWindowType = { name = QA_sea_panel_test position = { x = 8 y = -63 } size = { width = 418 height = 45 } buttonType = { name = initialize position = { x = 0 y = 0 } quadTextureSprite = GFX_standard_button_88 buttonFont = hoi_18mbs buttonText = QA_SEA_PANEL_INIT } buttonType = { name = toggle position = { x = 95 y = 0 } quadTextureSprite = GFX_standard_button_88 buttonFont = hoi_18mbs buttonText = QA_SEA_PANEL_TOGGLE } instantTextboxType = { name = help position = { x = 205 y = 3 } font = hoi_18mbs text = QA_SEA_PANEL_HELP maxWidth = 210 maxHeight = 40 } } }\n','utf-8')
    (driver/'common/scripted_guis/QA_sea_panel.txt').write_text('scripted_gui = { QA_sea_panel_test = { context_type = player_context window_name = QA_sea_panel_test parent_window_name = navalregionview visible = { always = yes } effects = { initialize_click = { country_event = { id = QA_sea_panel.1 } } toggle_click = { country_event = { id = QA_sea_panel.2 } } } } }\n','utf-8')
    loc={'QA_SEA_PANEL_INIT':'Initialize','QA_SEA_PANEL_TOGGLE':'Toggle','QA_SEA_PANEL_HELP':'16 = NORTH SEA; 18 = CHANNEL'}
    for kind,label in (('fixed','固定海区'),('cond','条件海区'),('province','运行地块')):
        for status,cn,frame in (('white','白区',1),('green','绿区',3),('yellow','黄区',5),('red','红区',6)):
            if kind!='fixed' and status in ('white','green'):continue
            key='QA_sea_'+kind+'_'+status
            loc[key+'_name']=('地块显示测试' if province_only and kind=='fixed' else label+'测试')+'：'+cn
            loc[key+'_icon']='GFX_modifiers_weather_icons:'+str(frame)
            loc[key]=loc[key+'_name']
    (driver/'localisation/simp_chinese/QA_sea_panel_l_simp_chinese.yml').write_text('l_simp_chinese:\n'+''.join(' '+k+':0 "'+v+'"\n' for k,v in loc.items()),'utf-8-sig')
    record={'profile':str(profile),'fixed_region':16,'province_region':18,'province_only':province_only,'sea_provinces':provinces,'main_runtime_modified':False,'expected':'Region16: native shark positive control; Initialize adds four province statuses. Region18: province yellow then province red if native view aggregates province modifiers.' if province_only else 'Region16: four fixed statuses plus conditional yellow, then conditional red only; Region18: province yellow then province red if native view aggregates province modifiers.'}
    REPORT.mkdir(parents=True,exist_ok=True);(REPORT/'modifier-panel-preparation.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps(record,ensure_ascii=False))


def prepare_replacement_probe(profile):
    import re
    private_profile(profile)
    driver=profile/'driver'
    sea_text=next((ROOT/'map/strategicregions').glob('81-*')).read_text('utf-8-sig')
    sea_pid=int(re.findall(r'\d+',re.search(r'provinces\s*=\s*\{([^}]+)',sea_text)[1])[0])
    land_text=next((ROOT/'history/states').glob('64-*')).read_text('utf-8-sig')
    land_pid=int(re.findall(r'\d+',re.search(r'provinces\s*=\s*\{([^}]+)',land_text)[1])[0])
    modifiers='QA_sea_yellow = { naval_attrition = 0.25 naval_speed_factor = -0.25 naval_detection = -0.25 positioning = -0.25 navy_casualty_on_sink = 0.5 }\nQA_sea_red = { naval_attrition = 0.5 naval_speed_factor = -0.5 naval_detection = -0.5 positioning = -0.5 navy_casualty_on_sink = 1 }\n'
    (driver/'common/modifiers/QA_sea.txt').write_text(modifiers,'utf-8')
    body=f'''log = "QA_SEA_REPLACE BEGIN sea_pid={sea_pid} land_pid={land_pid}"
64 = {{
 add_province_modifier = {{ static_modifiers = {{ QA_sea_yellow }} province = {land_pid} }}
 add_province_modifier = {{ static_modifiers = {{ QA_sea_yellow }} province = {sea_pid} }}
 remove_province_modifier = {{ static_modifiers = {{ QA_sea_yellow }} province = {sea_pid} }}
 add_province_modifier = {{ static_modifiers = {{ QA_sea_red }} province = {sea_pid} }}
}}
log = "QA_SEA_REPLACE APPLIED"
country_event = {{ id = QA_sea_replace.2 days = 33 }}
'''
    (driver/'events/QA_sea_replace.txt').write_text('add_namespace = QA_sea_replace\ncountry_event = { id = QA_sea_replace.1 hidden = yes is_triggered_only = yes immediate = {\n'+body+'} }\ncountry_event = { id = QA_sea_replace.2 hidden = yes is_triggered_only = yes immediate = { log = "QA_SEA_REPLACE COMPLETE" } }\n','utf-8')
    (driver/'common/on_actions/zzzz_QA_sea_replace.txt').write_text('on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_global_flag = QA_sea_replace_started } } set_global_flag = QA_sea_replace_started country_event = { id = QA_sea_replace.1 hours = 1 } } } } }\n','utf-8')
    # Probe the existing native window's own text context, separately from the
    # supported player-context child attached by the correct parent field.
    source=(ROOT/'interface/naval_strategic_region_view.gui').read_text('utf-8')
    label='instantTextboxType = { name = "QA_native_bindings" position = { x = 6 y = -70 } font = hoi_14mbs text = "QA_SEA_NATIVE_BINDINGS" maxWidth = 420 maxHeight = 68 format = left pdx_tooltip = "QA_SEA_NATIVE_BINDINGS" }\n'
    source=source.replace('name = "navalregionview"','name = "navalregionview"\n'+label,1)
    (driver/'interface/naval_strategic_region_view.gui').write_text(source,'utf-8')
    (driver/'interface/QA_sea.gui').write_text('guiTypes = { containerWindowType = { name = QA_sea_parent position = { x = 6 y = -30 } size = { width = 420 height = 30 } instantTextboxType = { name = text position = { x = 0 y = 0 } font = hoi_14mbs text = "QA_SEA_SCRIPT_BINDINGS" maxWidth = 420 maxHeight = 30 } } }\n','utf-8')
    (driver/'common/scripted_guis/QA_sea.txt').write_text('scripted_gui = { QA_sea_parent = { context_type = player_context window_name = QA_sea_parent parent_window_name = "navalregionview" visible = { always = yes } } }\n','utf-8')
    (driver/'localisation/simp_chinese/QA_sea_l_simp_chinese.yml').write_text('l_simp_chinese:\n QA_SEA_NATIVE_BINDINGS:0 "Native ROOT=[ROOT.GetName] THIS=[THIS.GetName] FROM=[FROM.GetName]\\nregion_id=[?region_id|0] state_id=[?state_id|0]"\n QA_SEA_SCRIPT_BINDINGS:0 "Script ROOT=[ROOT.GetName] FROM=[FROM.GetName] region=[?region_id|0]"\n','utf-8-sig')
    REPORT.mkdir(parents=True,exist_ok=True)
    (REPORT/'replacement-probe.json').write_text(json.dumps({'profile':str(profile),'sea_province':sea_pid,'land_control_province':land_pid,'expected_final':'One QA_sea_yellow on land control; one QA_sea_red on sea; no QA_sea_yellow on sea','purpose':'Test known native add/remove static-province commands as a sea-region alternative; inspect native view binding separately'},indent=2)+'\n','utf-8')
    print(profile)


def inspect_private_window(profile):
    """Only message this task's recorded private window; never SwitchDesktop/SendInput."""
    import time
    sys.path.insert(0,str(ROOT/'tools/parliament'))
    from private_messages import PrivateWindow
    from shutil import copy2
    text=(profile/'logs/game.log').read_text('utf-8-sig',errors='replace')
    assert 'QA_SEA_REPLACE APPLIED' in text,'The fixture is not ready'
    window=PrivateWindow(profile)
    def key(vk,scan):
        window.send(0x100,vk,1|(scan<<16));time.sleep(.08)
        window.send(0x101,vk,1|(scan<<16)|(3<<30))
    try:
        window.send(0x6,1,0)
        window.send(0x7,0,0)
        key(0xc0,41);time.sleep(.35)
        for ch in 'goto_province 5364':window.send(0x102,ord(ch),1)
        key(13,28);time.sleep(.8)
        key(0xc0,41);time.sleep(.5)
        window.click(640,360);time.sleep(.8)
    finally:window.close()
    sys.path.insert(0,str(ROOT/'tools/cold_war'))
    from capture_private import run
    run(profile)
    copy2(profile/'private-window.png',REPORT/'native-view-probe.png')


def build_config():
    from pollution import build_topology, distances, interpolate_band, interpolate_opening_red, opening_sea_zones
    from decimal import Decimal, ROUND_HALF_UP
    from collections import Counter
    states,graph,sea,physical=build_topology()
    land=json.loads((ROOT/'tools/assets/pollution/initial_states.json').read_text())
    black={int(s) for s,d in land.items() if d['black']}
    red={int(s) for s,d in land.items() if not d['black'] and d['level']>40}
    yellow={int(s) for s,d in land.items() if 10<d['level']<=40}
    sea_red,sea_yellow=opening_sea_zones(black,red,graph,sea)
    rest=sea-sea_red-sea_yellow
    red_values,red_details=interpolate_opening_red(red|sea_red,black,yellow|sea_yellow,graph)
    red_values={s:red_values[s] for s in sea_red}
    red_details={s:red_details[s] for s in sea_red}
    yellow_values,yellow_details=interpolate_band(sea_yellow,black|red|sea_red,(set(states)-black-red-yellow)|rest,graph,sea,37.5,12.5)
    rings=distances(graph,yellow|sea_yellow,(set(states)-black-red)|rest|sea_yellow)
    initial={**red_values,**yellow_values,**{s:{1:7.5,2:5.,3:2.5}.get(rings.get(s),0.) for s in rest}}
    data={}
    for s in sorted(sea,key=lambda v:int(v.split('_')[1])):
        rid=int(s.split('_')[1]);level=float(Decimal(str(initial[s])).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))
        data[str(rid)]={'level':level,'status':4 if level>40 else 3 if level>10 else 2 if level>0 else 1,
                        'land_neighbors':sorted(n for n in graph[s] if isinstance(n,int)),
                        'sea_neighbors':sorted(int(n.split('_')[1]) for n in graph[s] if n in sea),
                        'gradient':red_details.get(s,yellow_details.get(s,{'yellow_distance':rings.get(s)}))}
    out={'sea_regions':data,'counts':dict(Counter(d['status'] for d in data.values())),
         'land_land_fraction':0.02,'any_sea_fraction':0.01,'minimum_contribution':0.01,'cap':'highest contributing neighbour',
         'no_sea_black_zones':True,'land_initial_values_preserved':True,
         'classification_rule':'User-confirmed: sea touching black land is red; next sea layer or sea touching red land is yellow; outer green rings 7.5/5/2.5; rest white',
         'diffusion_only':True,'sea_ui':False,'sea_modifiers':False}
    ASSETS.mkdir(parents=True,exist_ok=True);(ASSETS/'initial_seas.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n','utf-8')
    REPORT.mkdir(parents=True,exist_ok=True);(REPORT/'initial-sea-distribution.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'sea_regions':len(data),'counts':out['counts'],'configuration_generated':True},ensure_ascii=False))


def prepare_probe(profile):
    from map_tooltips import prepare
    prepare(profile)
    driver=profile/'driver'
    for d in ('map/strategicregions','common/modifiers','common/scripted_triggers','common/scripted_guis','interface'):(driver/d).mkdir(parents=True,exist_ok=True)
    source=next((ROOT/'map/strategicregions').glob('81-*'))
    text=source.read_text('utf-8-sig')
    assert 'static_modifiers={' in text
    text=text.replace('static_modifiers={','static_modifiers={\n QA_sea_conditional = QA_sea_enabled\n QA_sea_always = always\n QA_sea_never = never\n',1)
    (driver/'map/strategicregions'/source.name).write_text(text,'utf-8')
    (driver/'common/modifiers/QA_sea.txt').write_text('QA_sea_conditional = { naval_attrition = 0.25 }\nQA_sea_always = { naval_attrition = 0.5 }\nQA_sea_never = { naval_attrition = 0.125 }\n','utf-8')
    (driver/'common/scripted_triggers/QA_sea.txt').write_text('QA_sea_enabled = { has_global_flag = QA_sea_enabled }\n','utf-8')
    (driver/'common/scripted_guis/QA_sea.txt').write_text('scripted_gui = { QA_sea = { context_type = strategic_region_context window_name = QA_sea parent_window_window = "navalregionview" visible = { always = yes } } }\n','utf-8')
    (driver/'interface/QA_sea.gui').write_text('guiTypes = { containerWindowType = { name = QA_sea position = { x = 0 y = -80 } size = { width = 431 height = 76 } instantTextboxType = { name = test position = { x = 5 y = 5 } font = hoi_20mbs text = "SEA PROBE" maxWidth = 300 maxHeight = 30 } } }\n','utf-8')
    body='''log = "QA_SEA BEGIN"
strategic_region:81 = { set_variable = { QA_sea_value = 25 } log = "QA_SEA strategic_region_scope value=[?QA_sea_value] modifier=[?modifier@naval_attrition]" }
region:81 = { set_variable = { QA_sea_value = 37 } log = "QA_SEA region_scope value=[?QA_sea_value] modifier=[?modifier@naval_attrition]" }
set_global_flag = QA_sea_enabled
log = "QA_SEA COMPLETE"
'''
    (driver/'events/QA_map.txt').write_text('add_namespace = QA_map\ncountry_event = { id = QA_map.1 hidden = yes is_triggered_only = yes immediate = {\n'+body+'} }\n','utf-8')
    REPORT.mkdir(parents=True,exist_ok=True)
    (REPORT/'probe-preparation.json').write_text(json.dumps({'profile':str(profile),'purpose':'Private probes for strategic-region modifier conditions, scope and GUI context; no project runtime mutation'},indent=2)+'\n','utf-8')
    print(profile)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--prepare-probe',type=Path);p.add_argument('--prepare-replacement-probe',type=Path);p.add_argument('--prepare-context-probe',type=Path);p.add_argument('--prepare-modifier-panel-probe',type=Path);p.add_argument('--prepare-province-panel-probe',type=Path);p.add_argument('--inspect-private-window',type=Path);p.add_argument('--build-config',action='store_true');p.add_argument('--install-binding-probe',action='store_true');p.add_argument('--restore-binding-probe',action='store_true');a=p.parse_args()
    if a.prepare_probe:prepare_probe(a.prepare_probe)
    if a.build_config:build_config()
    if a.prepare_replacement_probe:prepare_replacement_probe(a.prepare_replacement_probe)
    if a.prepare_context_probe:prepare_context_probe(a.prepare_context_probe)
    if a.prepare_modifier_panel_probe:prepare_modifier_panel_probe(a.prepare_modifier_panel_probe)
    if a.prepare_province_panel_probe:prepare_modifier_panel_probe(a.prepare_province_panel_probe,province_only=True)
    if a.inspect_private_window:inspect_private_window(a.inspect_private_window)
    if a.install_binding_probe:install_binding_probe()
    if a.restore_binding_probe:restore_binding_probe()
