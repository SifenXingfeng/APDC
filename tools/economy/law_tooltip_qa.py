"""Prepare or verify private native-engine law tooltip resolution checks; never launches."""
from pathlib import Path
import argparse
import hashlib
import json
import re

from common import ROOT, GAME, block, setv
from build_data import LAWS
from law_rules import start_cooldown

OUT=ROOT/'docs/economy/20261119-law-tooltip-format'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(profile):
    assert not profile.exists(),profile
    driver=profile/'driver'
    for name in ['mod','driver/common/on_actions','driver/common/scripted_effects','driver/common/scripted_localisation','driver/localisation/simp_chinese']:
        (profile/name).mkdir(parents=True,exist_ok=True)
    descriptor=(ROOT/'descriptor.mod').read_text('utf-8-sig')
    descriptor=re.sub(r'^path=.*$','path="'+ROOT.as_posix()+'"',descriptor,flags=re.M)
    (profile/'mod/APDC.mod').write_text(descriptor,'utf-8')
    overlay='name="APDC law tooltip QA"\npath="'+driver.as_posix()+'"\nsupported_version="1.19.*"\ndependencies={ "少女前线-APDC" }\n'
    (profile/'mod/QA_laws.mod').write_text(overlay,'utf-8')
    (driver/'descriptor.mod').write_text(overlay,'utf-8')
    (profile/'dlc_load.json').write_text(json.dumps({'enabled_mods':['mod/APDC.mod','mod/QA_laws.mod'],'disabled_dlcs':[]}),'utf-8')
    (profile/'settings.txt').write_text('language="l_simp_chinese"\ngraphics={ size={ x=1280 y=720 } min_gui={ x=1280 y=720 } gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 vsync=no }\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="NEVER"\n','utf-8')
    fixture=''
    for group,*_ in LAWS:
        fixture+=''.join('remove_ideas = APDC_eco_'+group+'_'+str(j)+'\n' for j in range(1,6))
        fixture+='add_ideas = APDC_eco_'+group+'_3\n'
    for i,(group,*_) in enumerate(LAWS,1):
        for j in range(1,6):
            fixture+=setv('selected_group',i)+setv('law_level',j)
            fixture+='clear_variable = APDC_eco_law_'+group+'_next_date\nset_political_power = 200\n'
            fixture+='log = "QA_LAW CASE '+group+'_'+str(j)+' rich |[APDCEconomyLawTooltip]|"\n'
            fixture+='set_political_power = 0\nlog = "QA_LAW CASE '+group+'_'+str(j)+' poor |[APDCEconomyLawTooltip]|"\n'
            fixture+='set_political_power = 200\n'+start_cooldown(group)
            fixture+='log = "QA_LAW CASE '+group+'_'+str(j)+' cooldown |[APDCEconomyLawTooltip]|"\n'
    fixture+='set_variable = { QA_native_cost = 150 }\nlog = "QA_LAW NATIVE_COST |[QANativeIdeaCost]|"\n'
    for law,value in [('export_focus',0.5),('limited_exports',1.25)]:
        fixture+=''.join('remove_ideas = '+k+'\n' for k in ['free_trade','export_focus','limited_exports','closed_economy'])
        fixture+='add_ideas = '+law+'\nAPDC_eco_refresh_policies = yes\n'
        fixture+='if = { limit = { check_variable = { APDC_eco_tariff = '+str(value)+' } } log = "QA_LAW PASS tariff_'+law+'" } else = { log = "QA_LAW FAIL tariff_'+law+'" }\n'
        fixture+='log = "QA_LAW TARIFF '+law+' |[QATariff'+law+']|"\n'
    for i in range(1,6):fixture+='log = "QA_LAW SOCIETY '+str(i)+' |[QASociety'+str(i)+']|"\n'
    fixture+='log = "QA_LAW COMPLETE"\n'
    (driver/'common/scripted_effects/QA_laws.txt').write_text(block('QA_law_tooltips',fixture),'utf-8')
    (driver/'common/on_actions/zzzz_QA_laws.txt').write_text('on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_country_flag = QA_laws_done } } set_country_flag = QA_laws_done QA_law_tooltips = yes } } } }\n','utf-8')
    names={'QANativeIdeaCost':'QA_NATIVE_IDEA_COST'}
    names.update({'QATariff'+law:'APDC_eco_'+law+'_consumer_tariff_tt' for law in ['export_focus','limited_exports']})
    names.update({'QASociety'+str(i):'APDC_eco_society_'+str(i)+'_civ_goods_tt' for i in range(1,6)})
    (driver/'common/scripted_localisation/QA_laws.txt').write_text(''.join(block('defined_text','name = '+name+'\ntext = { localization_key = '+key+' }') for name,key in names.items()),'utf-8')
    native=(GAME/'localisation/simp_chinese/politics_l_simp_chinese.yml').read_text('utf-8-sig')
    caption=re.search(r'^\s*IDEA_COST_POLITICAL_POWER:\d*\s*"([^"]+)"',native,re.M)[1]
    caption=caption.replace('$VALUE|-0$','[?QA_native_cost|-0]')
    (driver/'localisation/simp_chinese/QA_laws_l_simp_chinese.yml').write_text('l_simp_chinese:\n QA_NATIVE_IDEA_COST:0 "'+caption+'"\n','utf-8-sig')
    user=Path('C:/Users/ASUS/Documents/Paradox Interactive/Hearts of Iron IV')
    protected=[user/n for n in ['settings.txt','pdx_settings.txt','dlc_load.json','continue_game.json','gameplaysettings.txt','launcher-v2.sqlite','save games/autosave.hoi4'] if (user/n).is_file()]
    (OUT/'runtime-preparation.json').write_text(json.dumps(dict(profile=str(profile),user_files_before={str(p):sha(p) for p in protected},scenario='One normal GER 2060 opening; 150 selected/PP/cooldown tooltip cases; hidden tariff modifier values',disabled_dlcs=[]),indent=2),'utf-8')
    print(profile)


def verify(profile):
    text=(profile/'logs/game.log').read_text('utf-8-sig').replace('\x11','§').replace('\x13','£')
    cases=re.findall(r'QA_LAW CASE (\w+) (rich|poor|cooldown) \|(.*?)\|(?=\r?\n\[|\r?\n\r?\n|$)',text,re.S)
    # The resolved tooltip can contain physical newlines; the next timestamp
    # bounds each record, while the final pipe delimits its content.
    assert len(cases)==150,len(cases)
    failures=[]
    for law,mode,content in cases:
        current=law.endswith('_3')
        if current:
            if '花费（' in content:failures.append((law,mode,'selected cost'))
        else:
            expected='§R150§!' if mode=='poor' else '§Y150§!'
            if content.count('花费（£pol_power ）：'+expected)!=1:failures.append((law,mode,'cost missing/wrong'))
            if mode=='cooldown' and '后可再次变更\n花费（' not in content:failures.append((law,mode,'cooldown spacing'))
            if mode!='cooldown' and not law.startswith('distribution_') and '\n\n花费（' not in content:failures.append((law,mode,'section spacing'))
        plain=re.sub(r'£[^£]+£','',content)
        if re.search(r'APDC_|APDCEconomy|\[|\$',plain):failures.append((law,mode,'unresolved key'))
    assert not failures,failures[:10]
    assert 'QA_LAW FAIL' not in text and 'QA_LAW COMPLETE' in text
    assert all('QA_LAW PASS tariff_'+law in text for law in ['export_focus','limited_exports'])
    for i,amount in enumerate(['200K','1M','2M','4M','8M'],1):
        assert 'QA_LAW SOCIETY '+str(i)+' |民用工厂消费品产出：§Y'+amount+'§!|' in text
    prep=json.loads((OUT/'runtime-preparation.json').read_text('utf-8'))
    assert all(sha(Path(p))==h for p,h in prep['user_files_before'].items())
    report=dict(passed=True,profile=str(profile),cases=len(cases),failures=failures,hidden_tariff_rates_verified=2,society_labels_verified=5,user_files_unchanged=True,visual_verified=False,
                native_cost_format=re.search(r'QA_LAW NATIVE_COST \|(.*?)\|',text)[1],
                native_cost_format_scope='Standalone country-scope number formatter; does not exercise native idea-controller affordability colouring',
                samples=[dict(law=law,mode=mode,text=content) for law,mode,content in cases])
    (OUT/'runtime-validation.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),'utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='samples'},ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--profile',type=Path,required=True);p.add_argument('--verify',action='store_true');a=p.parse_args()
    verify(a.profile) if a.verify else prepare(a.profile)
