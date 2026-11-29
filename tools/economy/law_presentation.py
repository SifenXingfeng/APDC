"""Update law tooltip formatting without importing design documents or changing gameplay."""
import json
import re

from common import ROOT, block, effective_files, parse, patches

LANGUAGES = ('simp_chinese', 'english')
TARIFF = 'APDC_eco_consumer_tariff'
RUBLE = '£APDC_ruble_texticon£'


def localisations(path):
    return dict(re.findall(r'^\s*([\w.-]+):\d+ "([^\r\n]*)"\s*$', path.read_text('utf-8-sig'), re.M))


def update_localisations(path, updates):
    raw=path.read_bytes();text=raw.decode('utf-8-sig')
    nl='\r\n' if '\r\n' in text else '\n'
    for key,value in updates.items():
        assert not any(c in value for c in '\r\n"'),key
        pattern=r'(?m)^\s*'+re.escape(key)+r':\d+ "[^\r\n]*"[^\S\r\n]*'
        line=' '+key+':0 "'+value+'"'
        if re.search(pattern,text):text=re.sub(pattern,lambda _:line,text)
        else:text=text.rstrip('\r\n')+nl+line+nl
    result=b'\xef\xbb\xbf'+text.encode('utf-8')
    if result!=raw:path.write_bytes(result)


def apply_native_trade_rates():
    """Keep the modifier real but use fixed per-idea text for neutral rates."""
    labels={TARIFF:'消费品进出口税','modifier_'+TARIFF:'消费品进出口税'}
    for path in effective_files('common/ideas'):
        raw=path.read_bytes();text=raw.decode('utf-8-sig')
        if TARIFF not in text:continue
        edits=[]
        for top in parse(text):
            if top.key!='ideas':continue
            for group in top.children:
                if group.key!='trade_laws':continue
                for idea in group.children:
                    modifier=idea.get('modifier')
                    if not modifier:continue
                    direct=[n for n in modifier.children if n.key==TARIFF]
                    holders=[h for h in modifier.children if h.key=='hidden_modifier' and h.get(TARIFF)]
                    hidden=[h.get(TARIFF) for h in holders]
                    if not direct and not hidden:continue
                    assert path.is_relative_to(ROOT),('Refusing to modify base game',path)
                    assert len(direct)+len(hidden)==1,(idea.key,'Ambiguous tariff')
                    value=float((direct+hidden)[0].value)
                    key='APDC_eco_'+idea.key+'_consumer_tariff_tt'
                    tooltip=next((n for n in modifier.children if n.key=='custom_modifier_tooltip' and n.value==key),None)
                    if direct:
                        n=direct[0]
                        replacement='hidden_modifier = { '+TARIFF+' = '+n.value+' }'
                        if value:replacement+='\ncustom_modifier_tooltip = '+key
                        edits.append((n.start,n.end,replacement))
                        if tooltip:edits.append((tooltip.start,tooltip.end,''))
                    if value:
                        labels[key]='消费品进出口税：§Y'+f'{value:.2f}'+RUBLE+'§!'
                        if not direct and (not tooltip or tooltip.start<holders[0].end or text[holders[0].end:tooltip.start].strip()):
                            if tooltip:edits.append((tooltip.start,tooltip.end,''))
                            edits.append((holders[0].end,holders[0].end,'\ncustom_modifier_tooltip = '+key))
                    elif tooltip:edits.append((tooltip.start,tooltip.end,''))
        if edits:
            result=patches(text,edits).encode('utf-8')
            if raw.startswith(b'\xef\xbb\xbf'):result=b'\xef\xbb\xbf'+result
            path.write_bytes(result)
    for language in LANGUAGES:
        update_localisations(ROOT/f'localisation/{language}/APDC_economy_l_{language}.yml',labels)


def apply_society_output():
    from build_data import development_modifier_lines
    text=(ROOT/'common/ideas/APDC_economy_laws.txt').read_text('utf-8-sig')
    labels={}
    for group in parse(text)[0].children:
        for idea in group.children:
            if not re.fullmatch(r'APDC_eco_society_[1-5]',idea.key):continue
            modifier=idea.get('modifier')
            values=[n for h in modifier.children if h.key=='hidden_modifier'
                    for n in h.children if n.key=='APDC_eco_civ_goods']
            assert len(values)==1,idea.key
            development_modifier_lines(idea.key,{'APDC_eco_civ_goods':float(values[0].value)},labels)
    assert len(labels)==5
    for language in LANGUAGES:
        update_localisations(ROOT/f'localisation/{language}/APDC_economy_l_{language}.yml',labels)


def apply_option_costs():
    from law_rules import add_tooltips
    descriptions=localisations(ROOT/'localisation/simp_chinese/APDC_economy_l_simp_chinese.yml')
    loc={}
    def defined(name,rows,fallback):
        return block('defined_text','name = '+name+'\n'+''.join(
            'text = { trigger = { '+condition+' } localization_key = '+key+' }\n' for condition,key in rows)
            +'text = { localization_key = '+fallback+' }\n')
    generated=add_tooltips(loc,defined,descriptions)
    path=ROOT/'common/scripted_localisation/APDC_economy_ui.txt'
    raw=path.read_bytes();text=raw.decode('utf-8-sig')
    existing={n.val('name'):n for n in parse(text) if n.key=='defined_text'}
    def canon(n):return (n.key,n.value,n.op,tuple(canon(c) for c in n.children))
    edits=[];added=[]
    for node in parse(generated):
        name=node.val('name');old=existing.get(name);new=generated[node.start:node.end]
        if not old:added.append(new)
        elif canon(old)!=canon(node):edits.append((old.start,old.end,new))
    text=patches(text,edits)
    if added:text=text.rstrip()+'\n'+'\n'.join(added)+'\n'
    if text.encode('utf-8')!=raw:path.write_bytes(text.encode('utf-8'))
    for language in LANGUAGES:
        update_localisations(ROOT/f'localisation/{language}/APDC_economy_panel_l_{language}.yml',loc)
    return dict(new_scripted_texts=len(added),updated_scripted_texts=len(edits),localisation_entries=len(loc))


def build():
    apply_native_trade_rates()
    apply_society_output()
    print(json.dumps(apply_option_costs()))


if __name__=='__main__':build()
