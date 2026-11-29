"""Verify actual autosave politics and every state against approved inputs."""
from pathlib import Path
import argparse
import collections
import json
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import import_political_setup as src
from import_political_setup import ROOT, REPORT, parse, walk, sha, PARTIES
from cw import TOKEN


def section(text,name):
    match=re.search(r'^'+re.escape(name)+r'=\{',text,re.M)
    if not match:raise ValueError('Missing save section '+name)
    depth=1
    for token in TOKEN.finditer(text,match.end()):
        if token.group()=='{':depth+=1
        elif token.group()=='}':
            depth-=1
            if depth==0:return text[match.end():token.start()]
    raise ValueError('Unclosed save section '+name)


def records(text,pattern):
    hits=list(re.finditer(pattern,text,re.M))
    for i,hit in enumerate(hits):yield hit[1],text[hit.start():hits[i+1].start() if i+1<len(hits) else len(text)]


def audit(save,output,allow_existing_gameplay=False):
    raw=save.read_bytes();text=raw.decode('utf-8-sig');errors=[];verified=[]
    def check(name,valid,details=None):
        (verified if valid else errors).append(name if valid else {'check':name,'details':details})
    check('actual_date_advanced',bool(re.search(r'^date="2060\.(?:2|3|4)\.',text,re.M)))
    data=section(text,'countries');countries={}
    for tag,part in records(data,r'^\t([A-Z0-9]{3})=\{'):
        countries[tag]=parse(part)[0]
    # Global character instances are mapped to their permanent template tokens.
    character_ids={}
    for match in re.finditer(r'(?m)^\t\tcharacter=\{\s*\n\s*id=\{\s*id=(\d+)\s+type=73\s*\}\s*\n\s*token="([^"]+)"',text):
        character_ids[match[1]]=match[2]
    expected=json.loads((REPORT/'political-changes.json').read_text('utf8'))
    source={c['tag']:c for c in src.read_sources()[1]};fixes=src.corrections()
    gameplay_changes=[]
    sov=countries.get('SOV');sov_focus=sov.get('focus') if sov else None
    completed={n.value.strip('"') for n in sov_focus.children if n.key=='completed'} if sov_focus else set()
    relation=sov.get('diplomacy').get('active_relations').get('POL') if sov else None
    puppet=relation.get('puppet') if relation else None
    pol_focus_applied=bool('aftermath_of_northern_lights_event' in completed and puppet and puppet.val('first')=='SOV' and puppet.val('second')=='POL' and puppet.val('autonomy_state')=='autonomy_communist_satellite' and puppet.val('start_date','')>'2060.1.1.12')
    for entry in expected:
        tag=entry['tag'];country=countries[tag];politics=country.get('politics');group=entry['group']
        check('ruling_party_'+tag,politics.val('ruling_party')==group,politics.val('ruling_party'))
        parties=politics.get('parties');variables=country.get('variables')
        for party in source[tag]['parties']:
            name=party['group'];g=PARTIES[name];p=parties.get(g)
            value=fixes.get('support',{}).get(tag,{}).get(name,party['support'])
            if allow_existing_gameplay and tag=='POL' and pol_focus_applied:
                value=60 if g=='communism' else 5
                gameplay_changes.append({'tag':tag,'field':'popularity_'+g,'initial':fixes.get('support',{}).get(tag,{}).get(name,party['support']),
                    'observed_after_focus':value,'existing_focus':'aftermath_of_northern_lights_event','effect':'set_autonomy: POL / autonomy_communist_satellite',
                    'relationship_start_date':puppet.val('start_date'),'source':'common/national_focus/SOV_national_focus.txt:23'})
            check('popularity_'+tag+'_'+g,abs(float(p.val('popularity'))-value)<0.001,p.val('popularity'))
        for g,leader in entry['leaders'].items():
            if g==group:continue
            p=parties.get(group if g=='ruler' else g);role=p.get('country_leader')
            ideology=next((n.value.strip('"') for n in walk(role.children) if n.key=='ideology'),None) if role else None
            ident=next((n.val('id') for n in walk(role.children) if n.key=='character'),None) if role else None
            token=character_ids.get(ident)
            check('leader_subtype_'+tag+'_'+g,ideology==leader['subtype'],ideology)
            check('leader_character_'+tag+'_'+g,token==leader['character'],{'actual':token,'expected':leader['character'],'instance':ident})
        ideas={n.key for n in politics.get('ideas').children}
        check('economic_system_'+tag,'APDC_economic_system_'+entry['economy']+'_idea' in ideas)
        flags={n.key.lower() for n in country.get('flags').children}
        actual_coalition={g for g in PARTIES.values() if 'apdc_governing_coalition_'+g in flags}
        check('governing_coalition_'+tag,actual_coalition==set(entry['coalition']),sorted(actual_coalition))
        for office in entry['offices']:
            check('chief_office_'+tag+'_'+str(office['role']),variables.val('apdc_parl_role_'+str(office['role']))==str(office['candidate_id']),variables.val('apdc_parl_role_'+str(office['role'])))
    # Core and claim state lists are authoritative on each country in saves.
    cores=collections.defaultdict(set);claims=collections.defaultdict(set)
    for tag,country in countries.items():
        for name,dest in [('cores',cores),('claims',claims)]:
            n=country.get(name)
            if n:
                for c in n.children:dest[int(c.key)].add(tag)
    actual_states={}
    for sid,part in records(section(text,'states'),r'^\t(\d+)=\{'):
        n=parse(part)[0];actual_states[sid]={'owner':n.val('owner'),'controller':n.val('controller',n.val('owner')),'cores':sorted(cores[int(sid)]),'claims':sorted(claims[int(sid)])}
    expected_states=json.loads((ROOT/'tools/map_maintenance/baseline/initial_territories.json').read_text('utf8'))
    for sid,row in expected_states.items():
        want={k:sorted(row.get(k,[])) if k in ('cores','claims') else row.get(k) for k in ['owner','controller','cores','claims']}
        got=actual_states[sid]
        check('state_relationship_'+sid,got==want,{'expected':want,'actual':got})
    check('retired_tags_absent_from_save','DEN' not in countries and 'EZO' not in countries)
    factions=[]
    for match in re.finditer(r'^faction=\{',text,re.M):
        end=match.end()+re.search(r'^\}',text[match.end():],re.M).end()
        node=parse(text[match.start():end])[0];members={n.key.strip('"') for n in node.get('members').children};factions.append({'template':node.val('template'),'members':sorted(members),'name':node.val('name')})
    faction_expected=json.loads((REPORT/'faction.json').read_text('utf8'))
    check('one_military_faction_and_all_six_members',len(factions)==1 and set(factions[0]['members'])==set(faction_expected['members']),factions)
    # Organization memberships are read from actual scoped variables, not logs
    # claiming that a synchronization routine ran.
    for org in json.loads((REPORT/'organizations.json').read_text('utf8')):
        anchor=countries[org['anchor']];v=anchor.get('variables');pointer=v.val('apdc_cooperation_organization_container')
        actual={tag for tag,c in countries.items() if c.get('variables') and c.get('variables').val('apdc_cooperation_organization_container')==pointer}
        check('organization_members_'+str(org['id']),pointer is not None and actual==set(org['members']),sorted(actual))
    result={'status':'passed' if not errors else 'failed','save':str(save),'sha256':sha(raw),
        'date':re.search(r'^date="([^"]+)"',text,re.M)[1],'checks_passed':len(verified),'states_checked':len(expected_states),'countries_checked':len(expected),'errors':errors,'factions':factions,
        'explicitly_allowed_existing_gameplay_changes':gameplay_changes}
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')
    print(json.dumps({k:v for k,v in result.items() if k!='factions'},ensure_ascii=False,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('save',type=Path);p.add_argument('--output',type=Path,default=REPORT/'actual-save-validation.json');p.add_argument('--allow-existing-gameplay',action='store_true');a=p.parse_args();audit(a.save,a.output,a.allow_existing_gameplay)
