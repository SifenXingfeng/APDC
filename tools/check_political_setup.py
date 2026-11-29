"""Read-only source, political-data, asset and preservation audit."""
from pathlib import Path
from collections import Counter
from io import BytesIO
import json
import re
import sys
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parent))
import import_political_setup as source
from import_political_setup import ROOT, BACKUP, REPORT, PARTIES, parse, walk, sha


def canonical(nodes, excluded=()):
    return [(n.key,n.op,n.value,canonical(n.children,excluded)) for n in nodes if n.key not in excluded]


def run():
    groups,countries,media=source.read_sources();loc,_=source.loc_index()
    problems=[];checks=[]
    def check(name,condition,details=None):
        (checks if condition else problems).append(name if condition else {'check':name,'details':details})
    expected={PARTIES[g]:{e['id'] for e in es} for g,es in groups.items()}
    path=ROOT/'common/ideologies/00_ideologies.txt';text=path.read_text('utf8');current=parse(text)[0]
    actual={g.key:{n.key for n in g.get('types').children} for g in current.children}
    check('all_nine_groups_and_81_subtypes_match_the_document',actual==expected)
    old=(BACKUP/'files/common/ideologies/00_ideologies.txt').read_text('utf8')
    check('all_main_ideology_rules_modifiers_and_colors_preserved',
          {g.key:canonical(g.children,('types',)) for g in parse(old)[0].children}=={g.key:canonical(g.children,('types',)) for g in current.children})
    for group,entries in groups.items():
        for entry in entries:
            name=entry['id'];description='\n\n'.join(entry['paragraphs'])
            escaped=description.replace('\\','\\\\').replace('"','\\"').replace('\n','\\n')
            check('document_name_and_description_'+name,loc.get(name)==entry['name'] and loc.get(name+'_desc')==escaped)
            check('nonempty_document_description_'+name,bool(description))
    manifest=json.loads((BACKUP/'file-manifest.json').read_text('utf8'))
    parsed=0
    for rel,entry in manifest.items():
        p=ROOT/rel
        if not p.exists():
            check('authorized_retired_file_'+rel,rel.startswith(('history/countries/DEN - ','history/countries/EZO - ')) or rel in ('common/countries/APDC_map_EZO.txt','interface/subideology.gui','common/scripted_guis/subideology_scripted_gui.txt','common/scripted_localisation/APDC_2060_subideologies.txt'))
            continue
        if p.suffix in ('.txt','.gui','.gfx') and rel.startswith(('common/','history/','interface/')):
            data=p.read_bytes()
            check('no_script_bom_'+rel,not data.startswith(b'\xef\xbb\xbf'))
            try:parse(data.decode('utf8'));parsed+=1
            except Exception as e:check('syntax_'+rel,False,str(e))
        if p.suffix=='.yml':
            data=p.read_bytes()
            check('localisation_bom_'+rel,data.startswith(b'\xef\xbb\xbf'))
            language=re.search(r'_l_(\w+)\.yml$',p.name)[1]
            check('localisation_header_'+rel,data.decode('utf-8-sig').splitlines()[0]=='l_'+language+':')
    definitions={};invalid_roles=[]
    for p in (ROOT/'common/characters').glob('*.txt'):
        for outer in parse(p.read_text('utf-8-sig')):
            if outer.key=='characters':
                for n in outer.children:
                    check('unique_character_'+n.key,n.key not in definitions)
                    definitions[n.key]=n
                    for role in n.children:
                        if role.key=='country_leader' and role.val('ideology') not in set.union(*expected.values()):
                            invalid_roles.append({'character':n.key,'subtype':role.val('ideology')})
    check('all_character_leader_roles_use_document_subtypes',not invalid_roles,invalid_roles)
    pending=json.loads((REPORT/'pending.json').read_text('utf8'))
    updated={c['tag']:c for c in json.loads((REPORT/'political-changes.json').read_text('utf8'))}
    for country in countries:
        tag=country['tag'];paths=list((ROOT/'history/countries').glob(tag+' - *.txt'))
        if not paths:
            check('registered_country_'+tag,False,'User identity mapping pending');continue
        text=paths[0].read_text('utf8');nodes=parse(text);gov=country['government'];group=PARTIES[gov['开局执政主意识形态']]
        politics=[n for n in nodes if n.key=='set_politics'];check('opening_ruling_party_'+tag,politics[-1].val('ruling_party')==group)
        popularity=[n for n in nodes if n.key=='set_popularities']
        wanted={PARTIES[p['group']]:p['support'] for p in country['parties']}
        written={n.key:float(n.value) for n in popularity[-1].children}
        corrected=source.corrections().get('support',{}).get(tag,{})
        wanted.update({PARTIES.get(k,k):v for k,v in corrected.items()})
        check('opening_popularity_'+tag,wanted==written)
        check('opening_display_name_'+tag,loc.get(tag)==source.corrections().get('display_names',{}).get(tag,country['name']) and loc.get(tag+'_'+group)==source.corrections().get('display_names',{}).get(tag,country['name']))
        recruited={n.value for n in nodes if n.key=='recruit_character'}
        for n in nodes:
            if n.key=='recruit_character':check('valid_recruit_'+n.value,n.value in definitions,tag)
            if n.key=='promote_character':
                char=n.val('character');sub=n.val('ideology')
                check('valid_promotion_'+tag+'_'+char,char in recruited and char in definitions and any(r.val('ideology')==sub for r in definitions[char].children if r.key=='country_leader'))
    for entry in json.loads((REPORT/'flags.json').read_text('utf8')):
        raw=(ROOT/entry['raw']).read_bytes();check('direct_embedded_flag_'+entry['tag'],sha(raw)==entry['source_sha256'] and raw==media[entry['embedded']])
        for output in entry['outputs']:
            size=(10,7) if '/small/' in output else (41,26) if '/medium/' in output else (82,52)
            target=Image.open(ROOT/output).convert('RGB');expected_image=Image.open(BytesIO(raw)).convert('RGBA').resize(size,Image.Resampling.LANCZOS).convert('RGB')
            check('flag_pixels_'+output,target.size==size and target.tobytes()==expected_image.tobytes())
    for entry in json.loads((REPORT/'ideology-art.json').read_text('utf8')):
        check('exact_icon_'+entry['name'],sha((ROOT/entry['target']).read_bytes())==entry['sha256'])
    protected=json.loads((BACKUP/'protected-before.json').read_text('utf8'))
    changed=[p for p,h in protected.items() if sha((ROOT/p).read_bytes())!=h]
    unexplained=[]
    mapping={'EZO':'OJP','DEN':'NOR'}
    def mapped(nodes):
        result=[]
        for n in nodes:
            if n.key in ('add_core_of','add_claim_by'):
                v=mapping.get(n.value,n.value)
                item=(n.key,n.op,v,mapped(n.children))
                if item not in result:result.append(item)
                continue
            k=re.sub(r'\b(EZO|DEN)\.',lambda m:mapping[m[1]]+'.',n.key)
            v=n.value
            if v is not None:
                v=mapping.get(v,v);v=re.sub(r'\b(EZO|DEN)\.',lambda m:mapping[m[1]]+'.',v)
            result.append((k,n.op,v,mapped(n.children)))
        return result
    for rel in changed:
        before=(BACKUP/'files'/rel).read_text('utf-8-sig');after=(ROOT/rel).read_text('utf-8-sig')
        if mapped(parse(before))!=mapped(parse(after)):unexplained.append(rel)
    check('protected_content_preserved_except_approved_identity_references',not unexplained,unexplained)
    for rel,entry in manifest.items():
        if not entry.get('existed'):continue
        if not (ROOT/rel).exists():continue
        if rel.startswith('common/characters/'):
            old=(BACKUP/'files'/rel).read_text('utf-8-sig');new=(ROOT/rel).read_text('utf-8-sig')
            before={n.key:n for o in parse(old) for n in o.children};after={n.key:n for o in parse(new) for n in o.children}
            for key,n in before.items():
                portrait_override=source.corrections().get('character_portraits',{}).get(key)
                excluded=('country_leader','portraits') if portrait_override else ('country_leader',)
                if portrait_override:
                    portraits=after[key].get('portraits') if key in after else None
                    civilian=portraits.get('civilian') if portraits else None
                    check('explicit_user_portrait_override_'+key,civilian is not None and civilian.val('large')==portrait_override)
                check('existing_character_and_all_nonleader_roles_'+key,key in after and canonical(n.children,excluded)==canonical(after[key].children,excluded))
        if rel.startswith('history/countries/'):
            old=(BACKUP/'files'/rel).read_text('utf-8-sig');new=(ROOT/rel).read_text('utf-8-sig')
            before=parse(old);after=parse(new)
            for key in ['capital','set_oob','oob','set_technology','set_research_slots','set_stability','set_war_support','set_convoys','set_autonomy','puppet']:
                check('preserved_history_'+rel+'_'+key,canonical([n for n in before if n.key==key])==canonical([n for n in after if n.key==key]))
            before_recruits={n.value for n in before if n.key=='recruit_character'};after_recruits={n.value for n in after if n.key=='recruit_character'}
            check('all_preexisting_character_recruits_kept_'+rel,before_recruits<=after_recruits)
    for display in json.loads((REPORT/'ceremonial-display.json').read_text('utf8')):
        tag=display['tag'];char=display['character'];p=next((ROOT/'history/countries').glob(tag+' - *.txt'))
        check('ceremonial_character_never_recruited_'+char,not any(n.key=='recruit_character' and n.value==char for n in walk(parse(p.read_text('utf8')))))
    # A full acceptance report remains pending until source contradictions and
    # absent artwork have been resolved, even when the independent checks pass.
    missing=json.loads((REPORT/'missing-ceremonial-portraits.json').read_text('utf8'))
    defaults_approved=source.corrections().get('default_portraits_approved',False)
    result={'status':'passed' if not problems and not pending and (not missing or defaults_approved) else 'pending_user_inputs' if pending or missing and not defaults_approved else 'failed',
            'checks_passed':len(checks),'scripts_parsed':parsed,'protected_files':len(protected),'problems':problems,
            'pending_source_fields':pending,'default_ceremonial_portraits':missing,'default_portraits_approved':defaults_approved,'runtime':'see_runtime_diagnostic_report'}
    REPORT.mkdir(parents=True,exist_ok=True);(REPORT/'static-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('pending_source_fields','missing_ceremonial_portraits')},ensure_ascii=False,indent=2))
    return result


if __name__=='__main__':run()
