"""Hide internal isolation predicates while preserving authored gameplay conditions."""
from pathlib import Path
from collections import Counter
import argparse
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
REPORT=ROOT/'docs/country-isolation/20261122-hidden-conditions'
sys.path.insert(0,str(ROOT/'tools/unit_overhaul'))
from cw import parse,patches,walk

INTERNAL={'APDC_country_is_active','APDC_country_is_isolated',
          'APDC_isolation_diplomacy_allowed','APDC_isolation_valid_action'}
FOLDERS=('common/ideas','common/decisions','common/operations','common/national_focus',
         'common/scripted_guis','common/scripted_triggers','events')
CONDITION_FIELDS={'available','allowed','visible','trigger','target_trigger','target_root_trigger',
                  'allowed_to_remove','allowed_civil_war','cancel_if_invalid','continue_if_invalid',
                  'bypass','allow_branch','enable'}

def pure_internal(node):
    if node.value is not None:
        return node.key in INTERNAL or node.key in ('tag','original_tag') and node.value=='ZZZ'
    return bool(node.children) and all(pure_internal(n) for n in node.children)

def hide_conditions(text,relative):
    """Wrap the largest pure internal predicate, preserving each Boolean grouping.

    UI trigger roots are explicit. Effects, ai_strategy target tags, caches and
    territorial scripts are never treated as condition displays. Public trigger
    definitions hide their bodies so indirect/backend callers also stay silent.
    """
    folder=str(Path(relative).parent).replace('\\','/')
    if not any(folder==base or folder.startswith(base+'/') for base in FOLDERS):return text,[]
    edits=[];records=[];scripted_triggers=folder=='common/scripted_triggers'
    def visit(nodes,condition=False,route=()):
        for node in nodes:
            path=route+(node.key,)
            if node.key in ('hidden_trigger','hidden_effect'):continue
            if condition:
                if pure_internal(node):
                    source=text[node.start:node.end]
                    edits.append((node.start,node.end,'hidden_trigger = { '+source+' }'))
                    records.append({'path':'/'.join(path),'condition':source})
                else:visit(node.children,True,path)
            elif folder=='common/scripted_guis' and node.key=='triggers':
                for callback in node.children:visit(callback.children,True,path+(callback.key,))
            elif node.key in CONDITION_FIELDS:
                visit(node.children,True,path)
            else:visit(node.children,False,path)
    nodes=parse(text)
    if scripted_triggers:
        for definition in nodes:visit(definition.children,True,(definition.key,))
    else:visit(nodes)
    return patches(text,edits),records

def normalized(node):
    # We add single-predicate wrappers only. Unwrapping exactly one child is
    # Boolean-neutral even inside NOT/OR/scopes; do not flatten multi-child ANDs.
    if node.key=='hidden_trigger' and len(node.children)==1:return normalized(node.children[0])
    meta=tuple((k,v) for k,v in vars(node).items() if k not in ('children','start','end','value_start','value_end'))
    return meta,tuple(normalized(c) for c in node.children)

def runtime_files():
    for folder in FOLDERS:
        yield from sorted((ROOT/folder).rglob('*.txt'))

def apply():
    import country_isolation
    from pollution import write_json
    backup=Path((ROOT/'tools/.internal-conditions-backup').read_text('utf-8').strip())
    changed=[];counts=Counter()
    for path in runtime_files():
        relative=path.relative_to(ROOT).as_posix();text=path.read_text('utf-8-sig')
        if not ('ZZZ' in text or any(name in text for name in INTERNAL)):continue
        updated,records=hide_conditions(text,relative)
        if not records:continue
        assert tuple(normalized(n) for n in parse(text))==tuple(normalized(n) for n in parse(updated)),relative
        assert hide_conditions(updated,relative)[0]==updated,('Not idempotent',relative)
        country_isolation.put(path,updated,backup)
        counts[path.parent.relative_to(ROOT).as_posix()]+=len(records)
        changed.append({'file':relative,'hidden_predicates':records})
    write_json(REPORT/'changes.json',{'backup':str(backup),'files':changed,'counts':dict(counts)})
    print(json.dumps({'files_updated':len(changed),'predicates_hidden':sum(counts.values()),'by_folder':dict(counts)},ensure_ascii=False))

def check():
    from pollution import sha,write_json
    remaining=[];files_checked=0
    for path in runtime_files():
        relative=path.relative_to(ROOT).as_posix();text=path.read_text('utf-8-sig')
        if not ('ZZZ' in text or any(name in text for name in INTERNAL)):continue
        files_checked+=1
        _,records=hide_conditions(text,relative)
        if records:remaining.append({'file':relative,'conditions':records})
    assert not remaining,remaining[:5]
    definitions={n.key:n for n in parse((ROOT/'common/scripted_triggers/APDC_isolation.txt').read_text('utf-8'))}
    for name in INTERNAL:
        assert definitions[name].children and all(n.key=='hidden_trigger' for n in definitions[name].children),name
    backup=Path((ROOT/'tools/.internal-conditions-backup').read_text('utf-8').strip())
    changed=json.loads((backup/'changed-files.json').read_text('utf-8'))
    for rel in changed:
        before=(backup/'original'/rel).read_text('utf-8-sig');after=(ROOT/rel).read_text('utf-8-sig')
        assert tuple(normalized(n) for n in parse(before))==tuple(normalized(n) for n in parse(after)),rel
    protected=json.loads((backup/'protected-sha256.json').read_text('utf-8'));assert all(sha((ROOT/p).read_bytes())==h for p,h in protected.items())
    result={'passed':True,'relevant_runtime_files_checked':files_checked,'remaining_unhidden_internal_conditions':0,
            'central_internal_triggers_hidden':sorted(INTERNAL),'all_changed_files_boolean_equivalent':True,
            'idempotent':True,'protected_history_artwork_interface_files':len(protected),'game_started':False}
    write_json(REPORT/'validation.json',result);print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--apply',action='store_true');args=p.parse_args()
    if args.apply:apply()
    check()
