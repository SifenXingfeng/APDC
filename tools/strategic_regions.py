"""Audit strategic-region connectivity using current province pixels and whole states."""
from pathlib import Path
import argparse
import collections
import csv
import datetime
import hashlib
import json
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/unit_overhaul'))
from cw import parse


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def components(members, neighbors):
    remaining = set(members)
    out = []
    while remaining:
        seed = min(remaining)
        remaining.remove(seed)
        group = {seed}
        queue = [seed]
        while queue:
            for target in neighbors[queue.pop()]:
                if target in remaining:
                    remaining.remove(target)
                    group.add(target)
                    queue.append(target)
        out.append(group)
    return sorted(out, key=lambda g: (-len(g), min(g)))


def load_map():
    import numpy as np
    from PIL import Image
    definitions = {}
    for row in csv.reader((ROOT/'map/definition.csv').read_text('utf-8-sig').splitlines(), delimiter=';'):
        if row and row[0].isdigit():
            definitions[int(row[0])] = dict(rgb=tuple(map(int,row[1:4])), type=row[4], coastal=row[5])
    lut = np.full(1 << 24, -1, dtype=np.int32)
    for pid, item in definitions.items():
        r,g,b = item['rgb']
        lut[r+(g<<8)+(b<<16)] = pid
    image = np.asarray(Image.open(ROOT/'map/provinces.bmp'), dtype=np.uint32)
    raster = lut[image[:,:,0]+(image[:,:,1]<<8)+(image[:,:,2]<<16)]
    assert raster.min() >= 0, 'Unknown province color'
    height,width = raster.shape
    area = np.bincount(raster.ravel(), minlength=max(definitions)+1)
    sumx = np.bincount(raster.ravel(), weights=np.tile(np.arange(width),height), minlength=len(area))
    sumy = np.bincount(raster.ravel(), weights=np.repeat(np.arange(height),width), minlength=len(area))
    centers = {p:[float(sumx[p]/area[p]),float(sumy[p]/area[p])] for p in definitions if area[p]}
    border = collections.Counter()
    base = max(definitions)+1
    for a,b in [(raster[:,:-1],raster[:,1:]),(raster[:-1,:],raster[1:,:]),(raster[:,-1],raster[:,0])]:
        mask = a != b
        x = a[mask].astype(np.int64); y = b[mask].astype(np.int64)
        codes,counts = np.unique(np.minimum(x,y)*base+np.maximum(x,y),return_counts=True)
        border.update({(int(n//base),int(n%base)):int(c) for n,c in zip(codes,counts)})
    neighbors = collections.defaultdict(set)
    for a,b in border:
        neighbors[a].add(b);neighbors[b].add(a)
    return definitions,raster,centers,area,border,neighbors


def load_regions():
    regions = {};assignment = {}
    for path in sorted((ROOT/'map/strategicregions').glob('*.txt')):
        text=path.read_bytes().decode('utf-8-sig');node=parse(text)[0];rid=int(node.val('id'))
        assert rid not in regions, ('Duplicate region',rid)
        pids=[int(n.key) for n in node.get('provinces').children]
        assert len(pids)==len(set(pids)),('Repeated province inside region',rid)
        regions[rid]=dict(path=path,text=text,node=node,pids=set(pids))
        for pid in pids:
            assert pid not in assignment,('Repeated strategic province',pid,assignment.get(pid),rid)
            assignment[pid]=rid
    return regions,assignment


def load_states():
    states = {};assignment = {}
    for path in sorted((ROOT/'history/states').glob('*.txt')):
        node=parse(path.read_text('utf-8-sig'))[0];sid=int(node.val('id'))
        assert sid not in states,('Duplicate state ID',sid)
        pids={int(n.key) for n in node.get('provinces').children}
        states[sid]=dict(path=path,pids=pids)
        for p in pids:
            assert p not in assignment,('Repeated state province',p)
            assignment[p]=sid
    return states,assignment


def names(language='simp_chinese'):
    import re
    path=ROOT/f'localisation/replace/zzzz_apdc_map_geography_l_{language}.yml'
    return dict(re.findall(r'^\s*([\w.]+):\d+ "([^"\r\n]*)"',path.read_text('utf-8-sig'),re.M))


def scan(output):
    defs,raster,centers,areas,borders,neighbors=load_map()
    regions,assignment=load_regions();states,pstate=load_states();loc=names()
    valid={p for p in defs if p and areas[p]}
    assert valid==set(assignment),('Strategic coverage',sorted(valid-set(assignment)),sorted(set(assignment)-valid))
    mixed={s:sorted({assignment[p] for p in v['pids']}) for s,v in states.items() if len({assignment[p] for p in v['pids']})>1}
    land={p for p in valid if defs[p]['type']=='land'}
    water=valid-land
    landmasses=components(land,neighbors);watermasses=components(water,neighbors)
    mass={p:i for i,g in enumerate(landmasses) for p in g}
    wmass={p:i for i,g in enumerate(watermasses) for p in g}
    report=[]
    for rid,data in sorted(regions.items()):
        parts=components(data['pids']&land,neighbors)
        wet=components(data['pids']&water,neighbors)
        if len(parts)<2 and len(wet)<2:continue
        row={'region':rid,'name':loc.get('STRATEGICREGION_'+str(rid)), 'land_components':[], 'water_components':[]}
        for groups,key,lookup in [(parts,'land_components',mass),(wet,'water_components',wmass)]:
            bymass=collections.defaultdict(list)
            for i,g in enumerate(groups):bymass[lookup[min(g)]].append(i)
            for i,g in enumerate(groups):
                weights=collections.Counter()
                for p in g:
                    for q in neighbors[p]:
                        if q not in g and defs[q]['type']==defs[p]['type']:
                            weights[assignment[q]]+=borders[tuple(sorted((p,q)))]
                total=sum(int(areas[p]) for p in g)
                row[key].append({'index':i,'provinces':sorted(g),'states':sorted({pstate[p] for p in g if p in pstate}),
                    'state_names':[loc.get('STATE_'+str(s),str(s)) for s in sorted({pstate[p] for p in g if p in pstate})],
                    'pixels':total,'center':[sum(centers[p][a]*int(areas[p]) for p in g)/total for a in [0,1]],
                    'land_or_water_mass':lookup[min(g)],'same_mass_other_components':[j for j in bymass[lookup[min(g)]] if j!=i],
                    'neighbor_regions':dict(weights.most_common()),'entire_states':all(states[pstate[p]]['pids']<=g for p in g if p in pstate)})
        report.append(row)
    result={'inputs':{n:sha(ROOT/n) for n in ['map/provinces.bmp','map/definition.csv','map/adjacencies.csv']},
            'regions':len(regions),'empty_regions':[rid for rid,data in regions.items() if not data['pids']],
            'states':len(states),'provinces':len(valid),'raster_size':[raster.shape[1],raster.shape[0]],
            'states_crossing_regions':mixed,'landmasses':len(landmasses),'watermasses':len(watermasses),'disconnected_regions':report}
    output.mkdir(parents=True,exist_ok=True)
    (output/'scan.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),'utf-8')
    print(json.dumps({'regions':len(regions),'states_crossing_regions':mixed,'disconnected_regions':len(report)},ensure_ascii=False))
    for row in report:
        suspects=[g for g in row['land_components'][1:] if g['same_mass_other_components']]
        seas=[g for g in row['water_components'][1:] if g['same_mass_other_components']]
        if suspects or seas:
            print(json.dumps({'region':row['region'],'name':row['name'],'land':suspects,'water':seas},ensure_ascii=False))


def apply_plan(plan_path, output):
    """Apply reviewed whole-state transfers after exact-input and geometry checks."""
    plan=json.loads(plan_path.read_text('utf-8'))
    regions,assignment=load_regions();states,pstate=load_states()
    for name,digest in plan['inputs'].items():
        assert sha(ROOT/name)==digest,('Plan inputs changed',name)
    defs,raster,centers,areas,borders,neighbors=load_map()
    before={rid:set(data['pids']) for rid,data in regions.items()}
    after={rid:set(pids) for rid,pids in before.items()}
    moved=[]
    for item in plan['transfers']:
        sid,source,target=item['state'],item['from'],item['to']
        pids=states[sid]['pids']
        assert pids==set(item['provinces']),('Changed state boundary',sid)
        assert pids<=after[source] and not(pids&after[target]),item
        assert any(q in after[target] for p in pids for q in neighbors[p]),('Destination not adjacent',item)
        after[source]-=pids;after[target]|=pids
        moved.extend(dict(province=p,state=sid,source=source,target=target) for p in sorted(pids))
    flat=[p for v in after.values() for p in v]
    assert len(flat)==len(set(flat)) and set(flat)==set(assignment)
    assert {rid for rid,v in after.items() if not v}=={rid for rid,v in before.items() if not v},'New empty strategic region'
    land={p for p,d in defs.items() if d['type']=='land'}
    for item in plan['transfers']:
        for rid in [item['from'],item['to']]:
            assert len(components(after[rid]&land,neighbors))==1,('Affected region still disconnected',rid)
    changed=[rid for rid in regions if before[rid]!=after[rid]]
    protected={}
    for folder in ['history','common','events','localisation','interface','gfx/FX','gfx/fonts']:
        for path in (ROOT/folder).rglob('*'):
            if path.is_file():protected[path.relative_to(ROOT).as_posix()]=sha(path)
    for path in (ROOT/'map').glob('*'):
        if path.is_file():protected[path.relative_to(ROOT).as_posix()]=sha(path)
    for name in ['tools/map_maintenance/baseline/initial_territories.json','tools/map_maintenance/baseline/current_state_files.json']:
        protected[name]=sha(ROOT/name)
    backup=ROOT.parent/'.codex_backups/APDC'/ (datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'-strategic-enclaves')
    backup.mkdir(parents=True,exist_ok=False)
    originals=[regions[rid]['path'] for rid in changed]
    originals += [ROOT/'tools/map_maintenance/baseline/latest_checkpoint.json']
    with zipfile.ZipFile(backup/'original.zip','w',zipfile.ZIP_DEFLATED) as archive:
        for path in originals:archive.write(path,path.relative_to(ROOT).as_posix())
        archive.write(plan_path,'input/plan.json')
        user=Path('C:/Users/ASUS/Documents/Paradox Interactive/Hearts of Iron IV')
        for name in ['game.log','error.log','system.log']:
            path=user/'logs'/name
            if path.is_file():archive.write(path,'logs/'+name)
    original_hashes={p.relative_to(ROOT).as_posix():sha(p) for p in originals}
    (backup/'manifest.json').write_text(json.dumps(original_hashes,indent=2),'utf-8')
    (backup/'protected.json').write_text(json.dumps(protected,indent=2),'utf-8')
    changes=[]
    for rid in changed:
        data=regions[rid];old=data['text'];node=data['node'].get('provinces')
        nl='\r\n' if '\r\n' in old else '\n'
        value='{'+nl+'\t\t'+' '.join(map(str,sorted(after[rid])))+nl+'\t}'
        new=old[:node.value_start]+value+old[node.value_end:]
        def canon(n):return (n.key,n.value,n.op,tuple(canon(c) for c in n.children if c.key!='provinces'))
        assert canon(parse(old)[0])==canon(parse(new)[0]),('Weather or metadata changed',rid)
        data['path'].write_bytes(new.encode('utf-8'))
        changes.append(dict(region=rid,file=data['path'].relative_to(ROOT).as_posix(),before=original_hashes[data['path'].relative_to(ROOT).as_posix()],after=sha(data['path']),removed=sorted(before[rid]-after[rid]),added=sorted(after[rid]-before[rid])))
    assert all(sha(ROOT/name)==digest for name,digest in protected.items()),'Unrelated data changed'
    current,pmap=load_regions()
    assert all(len({pmap[p] for p in state['pids']})==1 for state in states.values())
    assert all(current[rid]['pids']==after[rid] for rid in current)
    with zipfile.ZipFile(output/'strategic-regions-checkpoint.zip','w',zipfile.ZIP_DEFLATED) as archive:
        for item in current.values():archive.write(item['path'],item['path'].relative_to(ROOT).as_posix())
    report=dict(passed=True,backup=str(backup),regions=len(current),province_transfers=moved,changes=changes,
                affected_regions_land_connected=True,all_states_within_one_region=True,all_provinces_once=True,
                state_boundaries_politics_population_resources_unchanged=True,weather_and_metadata_preserved=True,
                protected_files=len(protected),protected_hashes_file=str(backup/'protected.json'))
    (output/'static-validation.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),'utf-8')
    print(json.dumps({'changed_regions':changed,'moved_provinces':len(moved),'backup':str(backup)},ensure_ascii=False))


def prepare_qa(profile, output):
    """Prepare one normal GER opening; no launch and no user-profile mutations."""
    import re
    assert not profile.exists(),profile
    assert json.loads((output/'static-validation.json').read_text('utf-8'))['passed']
    driver=profile/'driver'
    for rel in ['mod','driver/common/on_actions','driver/common/defines']:(profile/rel).mkdir(parents=True,exist_ok=True)
    descriptor=(ROOT/'descriptor.mod').read_text('utf-8-sig')
    descriptor=re.sub(r'^path=.*$','path="'+ROOT.as_posix()+'"',descriptor,flags=re.M)
    (profile/'mod/APDC.mod').write_text(descriptor,'utf-8')
    overlay='name="APDC strategic region QA"\npath="'+driver.as_posix()+'"\nsupported_version="1.19.*"\ndependencies={ "少女前线-APDC" }\n'
    (profile/'mod/QA_regions.mod').write_text(overlay,'utf-8')
    (driver/'descriptor.mod').write_text(overlay,'utf-8')
    (profile/'dlc_load.json').write_text(json.dumps({'enabled_mods':['mod/APDC.mod','mod/QA_regions.mod'],'disabled_dlcs':[]}),'utf-8')
    (profile/'settings.txt').write_text('language="l_simp_chinese"\ngraphics={ size={ x=1280 y=720 } min_gui={ x=1280 y=720 } gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 vsync=no }\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="MONTHLY"\nsave_career_to_cloud=no\ntelemetry_enabled=no\n','utf-8')
    (driver/'common/defines/zzzz_QA_regions.lua').write_text('NDefines.NGame.GAME_SPEED_SECONDS = { 0.04, 0.04, 0.04, 0.04, 0.04 }\n','utf-8')
    checks=''
    for sid in [722,1604,582]:
        checks+=str(sid)+' = { if = { limit = { is_owned_by = SOV is_controlled_by = SOV is_core_of = SOV } log = "QA_SR PASS state_'+str(sid)+'" } else = { log = "QA_SR FAIL state_'+str(sid)+'" } }\n'
    daily='if = { limit = { NOT = { has_country_flag = QA_SR_started } } set_country_flag = QA_SR_started '+checks+' } log = "QA_SR DAY [GetDateText]"\n'
    (driver/'common/on_actions/zzzz_QA_regions.txt').write_text('on_actions = { on_startup = { effect = { log = "QA_SR START" } } on_daily_GER = { effect = { '+daily+' } } }\n','utf-8')
    user=Path('C:/Users/ASUS/Documents/Paradox Interactive/Hearts of Iron IV')
    protected=[user/n for n in ['settings.txt','pdx_settings.txt','dlc_load.json','continue_game.json','gameplaysettings.txt','launcher-v2.sqlite'] if (user/n).is_file()]
    protected.extend(p for p in (user/'save games').glob('*') if p.is_file() and ('autosave' in p.name.lower() or 'continue' in p.name.lower()))
    prep=dict(profile=str(profile),project=str(ROOT),scenario='One normal GER 2060 start, actual monthly text autosave',user_files_before={str(p):sha(p) for p in protected},toolpack_loaded=False,disabled_dlcs=[],user_dlc_load=json.loads((user/'dlc_load.json').read_text('utf-8-sig')),
              strategic_file_hashes={v['path'].relative_to(ROOT).as_posix():sha(v['path']) for v in load_regions()[0].values()})
    (output/'runtime-preparation.json').write_text(json.dumps(prep,indent=2,ensure_ascii=False),'utf-8')
    print(profile)


def audit(output):
    plan=json.loads((output/'plan.json').read_text('utf-8'))
    applied=json.loads((output/'static-validation.json').read_text('utf-8'))
    protected=json.loads((Path(applied['backup'])/'protected.json').read_text('utf-8'))
    assert all(sha(ROOT/n)==h for n,h in protected.items()),'Protected runtime data changed'
    defs,raster,centers,areas,borders,neighbors=load_map()
    regions,assignment=load_regions();states,pstate=load_states()
    valid={p for p in defs if p and areas[p]}
    land={p for p in valid if defs[p]['type']=='land'}
    assert valid==set(assignment)
    assert land<=set(pstate) and set(pstate)<=valid
    assert all(len({assignment[p] for p in v['pids']})==1 for v in states.values())
    changed=[]
    for data in regions.values():
        name=data['path'].relative_to(ROOT).as_posix()
        if sha(data['path'])!=plan['inputs'][name]:changed.append(name)
    assert set(changed)=={v['file'] for v in applied['changes']}
    for item in plan['transfers']:
        assert all(assignment[p]==item['to'] for p in item['provinces'])
        assert all(len(components(regions[rid]['pids']&land,neighbors))==1 for rid in [item['from'],item['to']])
    ocean_gaps={rid:[sorted(c) for c in components({p for p in v['pids'] if defs[p]['type']=='sea'},neighbors)] for rid,v in regions.items()}
    assert not {rid:parts for rid,parts in ocean_gaps.items() if len(parts)>1}
    finalscan=json.loads((output/'after/scan.json').read_text('utf-8'))
    retained=[];whole_state_enclaves=[]
    for row in finalscan['disconnected_regions']:
        for part in row['land_components'][1:]:
            if not part['same_mass_other_components']:continue
            target=whole_state_enclaves if part['entire_states'] else retained
            target.append(dict(region=row['region'],provinces=part['provinces'],states=part['states']))
    assert not whole_state_enclaves,whole_state_enclaves
    assert {v['region'] for v in retained}<={25,93},retained
    report=dict(passed=True,regions=len(regions),states=len(states),provinces=len(valid),
                changed_runtime_files=changed,changed_provinces=len(applied['province_transfers']),
                all_states_within_one_region=True,all_land_provinces_in_states=True,all_provinces_once=True,
                affected_land_regions_connected=True,whole_state_mainland_enclaves_remaining=whole_state_enclaves,
                retained_same_state_natural_disconnections=retained,all_ocean_region_parts_connected=True,
                existing_empty_regions=[rid for rid,v in regions.items() if not v['pids']],new_empty_regions=[],
                protected_file_count=len(protected),protected_runtime_byte_identical=True,
                original_state_boundaries_politics_economy_models_transport_localisation_art_preserved=True)
    (output/'audit.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),'utf-8')
    print(json.dumps(report,ensure_ascii=False))


def audit_runtime(profile, output):
    import re
    from cw import TOKEN
    def section(text,name):
        hit=re.search(r'^'+re.escape(name)+r'=\{',text,re.M)
        assert hit,('Missing save section',name)
        depth=1
        for token in TOKEN.finditer(text,hit.end()):
            if token.group()=='{':depth+=1
            elif token.group()=='}':
                depth-=1
                if not depth:return text[hit.end():token.start()]
        raise ValueError('Incomplete save '+name)
    start=json.loads((profile/'silent-process.json').read_text('utf-8-sig'))
    stop=json.loads((profile/'silent-stop.json').read_text('utf-8-sig'))
    assert not stop['still_running'] and not stop['remaining_helpers'],stop
    assert start['preexisting_steam_running']==stop['steam_app_running'],('Steam baseline changed',start,stop)
    save=profile/'save games/autosave.hoi4'
    assert save.stat().st_mtime>=datetime.datetime.fromisoformat(start['started']).timestamp()
    text=save.read_text('utf-8-sig');date=re.search(r'^date="([^"]+)"',text,re.M)[1]
    assert date.startswith('2060.2.'),date
    native={int(n.key):n for n in parse(section(text,'states'))}
    authority=json.loads((ROOT/'tools/map_maintenance/baseline/initial_territories.json').read_text('utf-8'))
    assert set(native)==set(map(int,authority))
    cores=collections.defaultdict(list);claims=collections.defaultdict(list);countries={}
    country_text=section(text,'countries')
    hits=list(re.finditer(r'^\t([A-Z0-9]{3})=\{',country_text,re.M))
    for i,hit in enumerate(hits):
        tag=hit[1];body=country_text[hit.end():hits[i+1].start() if i+1<len(hits) else len(country_text)];countries[tag]=body
        for key,target in [('cores',cores),('claims',claims)]:
            match=re.search(r'(?m)^\t\t'+key+r'=\{([^}]*)\}',body)
            if match:
                for sid in map(int,re.findall(r'\d+',match[1])):target[sid].append(tag)
    differences=[]
    for sid,node in native.items():
        actual={'owner':node.val('owner'),'controller':node.val('controller',node.val('owner')),'cores':sorted(cores[sid]),'claims':sorted(claims[sid])}
        expected={**authority[str(sid)],'cores':sorted(authority[str(sid)]['cores']),'claims':sorted(authority[str(sid)]['claims'])}
        if actual!=expected:differences.append(dict(state=sid,expected=expected,actual=actual))
    assert not differences,differences
    game=(profile/'logs/game.log').read_text('utf-8-sig');error=(profile/'logs/error.log').read_text('utf-8-sig')
    evidence=[line for line in game.splitlines() if 'QA_SR' in line]
    assert all('QA_SR PASS state_'+str(sid) in game for sid in [582,722,1604])
    assert 'QA_SR FAIL' not in game
    relevant=[line for line in error.splitlines() if re.search(r'MAP_ERROR|strategicregions/|Province with id:|State \d+ has no|zzzz_QA_regions.txt',line)]
    assert not relevant,relevant
    prep=json.loads((output/'runtime-preparation.json').read_text('utf-8'))
    assert all(sha(Path(p))==h for p,h in prep['user_files_before'].items()),'User settings or save changed'
    assert all(sha(ROOT/p)==h for p,h in prep['strategic_file_hashes'].items()),'Tested region data changed'
    report=dict(passed=True,date=date,save=str(save),save_sha256=sha(save),states_checked=len(native),political_differences=differences,
                regional_native_load_errors=relevant,evidence=evidence,process=start,stop=stop,user_files_unchanged=True,
                enabled_mods=json.loads((profile/'dlc_load.json').read_text('utf-8-sig')),toolpack_loaded=False,
                tested_strategic_files_match_installed=True,visual_game_view_check=False,
                native_mapping_validation='Static pixel/whole-state mapping plus successful native loading; actual save verifies all state political relationships, not a saved province-to-region table')
    (output/'runtime-validation.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),'utf-8')
    (output/'native-evidence.log').write_text('\n'.join(evidence)+'\n','utf-8')
    for name in ['error.log','system.log']:(output/name).write_bytes((profile/'logs'/name).read_bytes())
    print(json.dumps({'passed':True,'date':date,'states_checked':len(native),'user_files_unchanged':True},ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/('docs/map-maintenance/'+datetime.datetime.now().strftime('%Y%m%d')+'-strategic-enclaves'))
    parser.add_argument('--apply-plan',type=Path,help='Apply an explicit reviewed plan whose input hashes still match')
    parser.add_argument('--prepare-qa',type=Path,help='Prepare a private normal GER 2060 opening; never launches')
    parser.add_argument('--audit',action='store_true',help='Verify applied plan, coverage, connectivity and protected runtime hashes')
    parser.add_argument('--audit-runtime',type=Path,help='Verify completed private QA autosave and process cleanup')
    args=parser.parse_args()
    if args.audit_runtime:audit_runtime(args.audit_runtime,args.output)
    elif args.audit:audit(args.output)
    elif args.prepare_qa:prepare_qa(args.prepare_qa,args.output)
    elif args.apply_plan:apply_plan(args.apply_plan,args.output)
    else:scan(args.output)
