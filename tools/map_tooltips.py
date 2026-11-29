"""Maintain map hover text and prepare/read private native localisation probes."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
GAME = Path('D:/SteamLibrary/steamapps/common/Hearts of Iron IV')
REPORT = ROOT/'docs/ui/20261121-map-tooltips'
LANGUAGES = ('simp_chinese','english','french','german','spanish','braz_por','polish','russian','japanese','korean')
CAPACITY = 512
CHUNK = 16
SCRIPT = ROOT/'common/scripted_localisation/APDC_map_tooltips.txt'
USER = Path('C:/Users/ASUS/Documents/Paradox Interactive/Hearts of Iron IV')


def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p, value):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n','utf-8')


def generated():
    definitions=[]
    def defined(name, cases):
        body='defined_text = { name = '+name+'\n'
        for condition,key in cases:
            body+='text = { '+('trigger = { '+condition+' } ' if condition else '')+'localization_key = '+key+' }\n'
        definitions.append(body+'}\n')
    loc={
        'APDC_MAP_EMPTY':'',
        'APDC_MAP_COOP_NONE':'§W无合作组织§!',
        'APDC_MAP_COOP_BODY':'§Y[APDCCooperationOrganizationName]§!'+''.join(f'[APDCMapMemberChunk{g}]' for g in range(CAPACITY//CHUNK)),
        'APDC_MAP_POLLUTION_BODY':'§Y污染度：§!§W[?APDC_pollution|2]%§!\\n[APDCMapPollutionZone]',
        'APDC_MAP_POLLUTION_BLACK':'§Y污染度：§!§W100.00%§!\\n§Y黑区§!',
        'APDC_MAP_POLLUTION_ZERO':'§Y污染度：§!§W0.00%§!\\n§Y白区§!',
    }
    for key,name in zip(('WHITE','GREEN','YELLOW','RED','BLACK'),('白区','绿区','黄区','红区','黑区')):
        loc['APDC_MAP_ZONE_'+key]='§Y'+name+'§!'
    defined('APDCMapCooperationTooltip', [('APDC_has_cooperation_organization = yes','APDC_MAP_COOP_BODY'),(None,'APDC_MAP_COOP_NONE')])
    defined('APDCMapPollutionTooltip', [('has_state_flag = APDC_pollution_black','APDC_MAP_POLLUTION_BLACK'),('has_variable = APDC_pollution','APDC_MAP_POLLUTION_BODY'),(None,'APDC_MAP_POLLUTION_ZERO')])
    defined('APDCMapPollutionZone', [('has_state_flag = APDC_pollution_black','APDC_MAP_ZONE_BLACK'),('check_variable = { APDC_pollution > 40 }','APDC_MAP_ZONE_RED'),('check_variable = { APDC_pollution > 10 }','APDC_MAP_ZONE_YELLOW'),('check_variable = { APDC_pollution > 0 }','APDC_MAP_ZONE_GREEN'),(None,'APDC_MAP_ZONE_WHITE')])
    # Generic array positions, never per-country or per-organization cases.
    # Skip whole empty chunks so small organizations do not evaluate 512 rows.
    for group in range(CAPACITY//CHUNK):
        start=group*CHUNK
        key=f'APDC_MAP_MEMBERS_{group}'
        loc[key]=''.join(f'[APDCMapMember{i}]' for i in range(start,start+CHUNK))
        defined(f'APDCMapMemberChunk{group}', [(f'check_variable = {{ APDC_cooperation_organization_display_members^num > {start} }}',key),(None,'APDC_MAP_EMPTY')])
        for i in range(start,start+CHUNK):
            key=f'APDC_MAP_MEMBER_{i}'
            array=f'APDC_cooperation_organization_display_members^{i}'
            loc[key]=f'\\n§W-§![?{array}.GetFlag]§Y[?{array}.GetName]§!'
            defined(f'APDCMapMember{i}', [(f'check_variable = {{ APDC_cooperation_organization_display_members^num > {i} }}',key),(None,'APDC_MAP_EMPTY')])
    english=dict(loc)
    english.update(APDC_MAP_COOP_NONE='§WNo cooperation organization§!',APDC_MAP_POLLUTION_BODY='§YPollution: §!§W[?APDC_pollution|2]%§!\\n[APDCMapPollutionZone]',APDC_MAP_POLLUTION_BLACK='§YPollution: §!§W100.00%§!\\n§YBlack zone§!',APDC_MAP_POLLUTION_ZERO='§YPollution: §!§W0.00%§!\\n§YWhite zone§!')
    for key,name in zip(('WHITE','GREEN','YELLOW','RED','BLACK'),('White zone','Green zone','Yellow zone','Red zone','Black zone')):english['APDC_MAP_ZONE_'+key]='§Y'+name+'§!'
    files={SCRIPT:'\n'.join(definitions).encode('utf-8')}
    for language in LANGUAGES:
        entries=loc if language=='simp_chinese' else english
        content='l_'+language+':\n'+''.join(' '+k+':0 "'+v+'"\n' for k,v in entries.items())
        files[ROOT/f'localisation/{language}/APDC_map_tooltips_l_{language}.yml']=content.encode('utf-8-sig')
    return files


def patch_entries(path, entries, write):
    text=path.read_text('utf-8-sig')
    changed=text
    for key,value in entries.items():
        changed,count=re.subn(r'(?m)^(\s*'+re.escape(key)+r':(?:\d+)?\s*)"[^"\r\n]*"',lambda m:m[1]+'"'+value+'"',changed)
        assert count==1,(path,key,count)
    if write and changed!=text:path.write_text(changed,'utf-8-sig')
    return text==changed


def install_or_check(write=False):
    tag_files={p.name:p for p in (GAME/'common/country_tags').glob('*.txt')}
    tag_files.update({p.name:p for p in (ROOT/'common/country_tags').glob('*.txt')})
    tags={tag for p in tag_files.values() for tag in re.findall(r'(?m)^\s*([A-Z0-9]{3})\s*=\s*"',p.read_text('utf-8-sig'))}
    assert len(tags)<=CAPACITY, 'Increase generic member-slot capacity for the current registered tag set'
    files=generated()
    for p,data in files.items():
        if write:p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
        assert p.is_file() and p.read_bytes()==data,p
    # Scripted map hover FROM is the hovered state, even for a country layer.
    for language in LANGUAGES:
        p=ROOT/f'localisation/{language}/APDC_pollution_l_{language}.yml'
        okay=patch_entries(p,{'APDC_pollution_map_mode_tooltip':'[FROM.APDCMapPollutionTooltip]','APDC_pollution_map_mode_tooltip_delayed':''},write)
        assert write or okay,p
    for language in ('simp_chinese','english'):
        p=ROOT/f'localisation/{language}/APDC_cooperation_map_mode_l_{language}.yml'
        okay=patch_entries(p,{'APDC_cooperation_organization_map_mode_tooltip':'[FROM.Controller.APDCMapCooperationTooltip]','APDC_cooperation_organization_map_mode_tooltip_delayed':''},write)
        assert write or okay,p
    result={'passed':True,'member_capacity':CAPACITY,'registered_tags':len(tags),'chunk_size':CHUNK,'member_source':'live synchronized member-view array','hover_scope':'FROM state; Controller for country organization','pollution_decimals':2,'delayed_text_empty':True}
    dump(REPORT/'static-validation.json',result)
    print(json.dumps(result,ensure_ascii=False))


def prepare(profile):
    assert not profile.exists(),profile
    for d in ('mod','driver/events','driver/common/on_actions','driver/common/scripted_localisation'):(profile/d).mkdir(parents=True,exist_ok=True)
    desc=re.sub(r'^path=.*$','path="'+ROOT.as_posix()+'"',(ROOT/'descriptor.mod').read_text('utf-8-sig'),flags=re.M)
    (profile/'mod/APDC.mod').write_text(desc,'utf-8')
    (profile/'mod/QA.mod').write_text('name="APDC map tooltip QA"\npath="'+(profile/'driver').as_posix()+'"\ndependencies={ "少女前线-APDC" }\n','utf-8')
    dump(profile/'dlc_load.json',{'enabled_mods':['mod/APDC.mod','mod/QA.mod'],'disabled_dlcs':[]})
    (profile/'settings.txt').write_text('language="l_simp_chinese"\ngraphics={ size={ x=1280 y=720 } min_gui={ x=1280 y=720 } gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 vsync=no }\ncorner_scrolling=no\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="MONTHLY"\n','utf-8')
    body='log = "QA_MAP BEGIN"\n'
    for tag in ('GER','ENG','PRC','USA','ZZZ'):
        body+='log = "QA_MAP '+tag+' |['+tag+'.APDCMapCooperationTooltip]|"\n'
    body+='64 = { set_variable = { QA_map_original_pollution = APDC_pollution } '
    for value in (0,7.5,10,10.01,37.5,40,42.5,100):
        body+='set_variable = { APDC_pollution = '+str(value)+' } log = "QA_MAP POLLUTION_'+str(value)+' |[64.APDCMapPollutionTooltip]|"\n'
    body+='set_state_flag = APDC_pollution_black log = "QA_MAP BLACK |[64.APDCMapPollutionTooltip]|" clr_state_flag = APDC_pollution_black set_variable = { APDC_pollution = QA_map_original_pollution } }\n'
    # Real lifecycle: remove and restore a non-chair member of GER's organization.
    body+='FRA = { if = { limit = { APDC_has_cooperation_organization = yes } set_variable = { QA_map_container = APDC_cooperation_organization_container } APDC_leave_cooperation_organization = yes log = "QA_MAP LEFT |[FRA.APDCMapCooperationTooltip]|" log = "QA_MAP GER_AFTER_LEAVE |[GER.APDCMapCooperationTooltip]|" set_variable = { APDC_cooperation_organization_join_target = QA_map_container } APDC_join_cooperation_organization = yes log = "QA_MAP REJOINED |[FRA.APDCMapCooperationTooltip]|" } }\n'
    body+='log = "QA_MAP COMPLETE"\n'
    (profile/'driver/events/QA_map.txt').write_text('add_namespace = QA_map\ncountry_event = { id = QA_map.1 hidden = yes is_triggered_only = yes immediate = {\n'+body+'} }\n','utf-8')
    (profile/'driver/common/on_actions/zzzz_QA_map.txt').write_text('on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_global_flag = QA_map_started } } set_global_flag = QA_map_started country_event = { id = QA_map.1 hours = 1 } } } } }\n','utf-8')
    files=[p for n in ('settings.txt','pdx_settings.txt','dlc_load.json','continue_game.json','gameplaysettings.txt','save games/autosave.hoi4') if (p:=USER/n).is_file()]
    dump(REPORT/'preparation.json',{'profile':str(profile),'user_files_before':{str(p):digest(p) for p in files}})
    print(profile)


def verify(profile):
    text=(profile/'logs/game.log').read_text('utf-8-sig',errors='replace').replace('\x11','§').replace('\x13','£')
    errors=(profile/'logs/error.log').read_text('utf-8-sig',errors='replace')
    samples=dict(re.findall(r'QA_MAP (\S+) \|(.*?)\|(?=\r?\n\[|\r?\n\r?\n|$)',text,re.S))
    own=[s for s in errors.splitlines() if re.search(r'APDC_map_tooltips|APDCMap|QA_map',s)]
    expected={'0':'白区','7.5':'绿区','10':'绿区','10.01':'黄区','37.5':'黄区','40':'黄区','42.5':'红区','100':'红区'}
    checks={}
    for value,zone in expected.items():
        checks['pollution_'+value]=samples.get('POLLUTION_'+value)=='§Y污染度：§!§W'+f'{float(value):.2f}'+'%§!\n§Y'+zone+'§!'
    checks['black_white_value']=samples.get('BLACK')=='§Y污染度：§!§W100.00%§!\n§Y黑区§!'
    checks['no_organization_white']=samples.get('ZZZ')=='§W无合作组织§!'
    # GetFlag emits the engine's country-flag control byte 0x12, not the
    # text-icon/currency control byte 0x13. Preserve it in the raw evidence.
    checks['member_flags']=bool(re.search(r'\n§W-§!\x12[A-Z0-9]{3}§Y[^\n]+§!',samples.get('GER','')))
    checks['member_layout']=all(re.fullmatch(r'§W-§!\x12[A-Z0-9]{3}§Y[^\n]+§!',line)
                                for tag in ('GER','ENG','PRC') for line in samples.get(tag,'').split('\n')[1:])
    checks['leaving_updates_none']=samples.get('LEFT')=='§W无合作组织§!'
    checks['rejoin_updates_members']=bool(samples.get('REJOINED') and samples.get('REJOINED')!=samples.get('LEFT'))
    checks['other_member_list_updates']=('\x12FRA' not in samples.get('GER_AFTER_LEAVE','') and '\x12FRA' in samples.get('REJOINED',''))
    checks['no_unresolved_keys']=all(not re.search(r'APDC_|APDCMap|\[|\$|GetFlag|GetName',v) for v in samples.values())
    prep=json.loads((REPORT/'preparation.json').read_text())
    unchanged=all(digest(Path(p))==h for p,h in prep['user_files_before'].items())
    result={'passed':all(checks.values()) and not own and unchanged and 'QA_MAP COMPLETE' in text,'checks':checks,'samples':samples,'parser_errors':own,'user_files_unchanged':unchanged,'actual_hover_visual_verified':False}
    dump(REPORT/'runtime-validation.json',result)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--write',action='store_true');p.add_argument('--prepare-qa',type=Path);p.add_argument('--verify-qa',type=Path);a=p.parse_args()
    if a.prepare_qa:prepare(a.prepare_qa)
    elif a.verify_qa:verify(a.verify_qa)
    else:install_or_check(a.write)
