"""Import the approved 2060 political reference documents and artwork.

Run through tools/compile.py political-setup. The default is a read-only plan;
--import-sources archives desktop inputs; --apply writes backed-up game files.
The personnel/business tables are deliberately never used as input.
"""
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO
import argparse
import collections
import hashlib
import json
import re
import sys
from lxml import etree as ET
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools/unit_overhaul'))
from cw import parse, walk, patches
from parliament.opening_calendar import detach_opening_calendar

ASSETS = ROOT / 'tools/assets/political_setup'
REPORT = ROOT / 'docs/country-setup/20261111'
BACKUP = ROOT.parent / '.codex_backups/APDC/20261111-country-ideology-refresh'
PARTIES = dict(zip(
    ['先锋社会主义', '广泛社会主义', '社会民主主义', '自由主义', '保守主义', '威权主义', '独裁制', '法西斯主义', '原教旨主义'],
    ['communism', 'socialism', 'social_democracy', 'liberalism', 'conservatism', 'authoritarianism', 'dictatorship', 'fascism', 'fundamentalism']))
SUBTYPES = {
    '原教旨共产主义': 'orthodox_communism', '红色军政府': 'red_military_government',
    '左派欧亚主义': 'left_eurasianism', '安保社会主义': 'security_socialism',
    '技官共产主义': 'technocratic_communism', '军政共产主义': 'military_political_communism',
    '左翼恐怖主义': 'left_wing_terrorism', '边疆共产主义': 'frontier_communism',
    '民族布尔什维克主义': 'national_bolshevism', '务实社会主义': 'pragmatic_socialism',
    '主体思想': 'juche', '卢卡申科思想': 'lukashenko_thought', '新铁托主义': 'neo_titoism',
    '马克思列宁主义': 'marxism_leninism', '泛非主义': 'pan_africanism', '纳赛尔主义': 'nasserism',
    '左翼复兴主义': 'left_revivalism', '南亚共产主义': 'indian_communism',
    '无政府共产主义': 'anarcho_communism', '无政府技官主义': 'anarcho_technocracy',
    '基督教社会主义': 'christian_socialism', '玻利瓦尔主义': 'bolivarianism',
    '左翼民族主义': 'left_nationalism', '工团主义': 'syndicalism', '人民阵线': 'popular_front',
    '卡扎菲主义': 'gaddafism', '革新社会主义': 'reform_socialism',
    '边疆进步主义': 'frontier_progressivism', '左翼民粹主义': 'left_populism',
    '民主社会主义': 'democratic_socialism', '左翼农业主义': 'left_agrarianism',
    '大平原罗克萨特主义': 'great_plains_rossartrism', '人道资本主义': 'humanitarian_capitalism',
    '改良主义': 'reformism', '进步自由主义': 'progressive_liberalism',
    '宪政自由主义': 'constitutional_liberalism', '市场自由主义': 'market_liberalism',
    '无政府资本主义': 'anarcho_capitalism', '自由保守主义': 'liberal_conservatism',
    '自由技官主义': 'liberal_technocracy', '南美洲罗克萨特主义': 'south_american_rossartrism',
    '强人发展主义': 'strongman_developmentalism', '民粹保守主义': 'populist_conservatism',
    '建制保守主义': 'establishment_conservatism', '寡头自由主义': 'oligarchic_liberalism',
    '自由法团主义': 'liberal_corporatism', '基督教保守主义': 'christian_conservatism',
    '中间路线': 'middle_way', '宪政罗克萨特主义': 'constitutional_rossartrism',
    '过渡政府': 'transitional_government', '沙里亚民主': 'sharia_democracy',
    '广泛罗克萨特主义': 'broad_rossartrism', '玻利瓦尔-罗克萨特主义': 'bolivarian_rossartrism',
    '企业委员会': 'corporate_council', '无支配体制': 'non_dominant_system',
    '科学技官主义': 'scientific_technocracy', '共治主义': 'co_governance',
    '神权制': 'theocracy', '绝对君主制': 'absolute_monarchy', '军队国家': 'military_state',
    '军政府': 'military_junta', '右翼技官主义': 'right_technocracy', '指令技官主义': 'command_technocracy',
    '盟权罗克萨特主义': 'league_authority_rossartrism', '指导式民主': 'guided_democracy',
    '萨拉菲主义': 'salafism', '民族威权统合主义': 'national_authoritarian_integralism',
    '个人专制': 'personalist_autocracy', '格式塔思维': 'gestalt_thinking',
    '新斯特拉瑟主义': 'neo_strasserism', '原教旨法西斯主义': 'fundamental_fascism',
    '锡安法西斯主义': 'zionist_fascism', '新纳粹主义': 'neo_nazism',
    '极端军国主义': 'extreme_militarism', '军政法西斯主义': 'military_political_fascism',
    '罪犯国度': 'criminal_state', '古典社会主义': 'classical_socialism',
    '右翼复兴主义': 'right_revivalism', '密传神权': 'esoteric_theocracy',
    '密传专制主义': 'esoteric_despotism', '神秘主义': 'mysticism',
}
ECONOMIES = dict(zip(
    ['土匪经济','传统农业经济','依附型经济','自由市场经济','混合市场经济','国家指导经济','国家资本主义','市场社会主义','分散计划经济','中央计划经济'],
    ['bandit_economy','traditional_agriculture','dependent_economy','free_market','mixed_market','state_guided','state_capitalism','market_socialism','decentralized_planning','central_planning']))
ALIASES = {'犯罪国度':'罪犯国度', '秘传神权':'密传神权', '改良':'改良主义'}
NS = {'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
      'a':'http://schemas.openxmlformats.org/drawingml/2006/main',
      'r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
      'v':'urn:schemas-microsoft-com:vml'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Writer:
    def __init__(self):
        BACKUP.mkdir(parents=True, exist_ok=True)
        self.path = BACKUP / 'file-manifest.json'
        self.manifest = json.loads(self.path.read_text('utf8')) if self.path.exists() else {}

    def write(self, rel, data, bom=False):
        path = ROOT / rel
        if isinstance(data, str):
            data = data.encode('utf-8-sig' if bom else 'utf8')
        if path.exists() and path.read_bytes() == data:
            return
        key = path.relative_to(ROOT).as_posix()
        if key not in self.manifest:
            record = {'existed':path.exists()}
            if path.exists():
                original = path.read_bytes()
                record['before'] = sha(original)
                original_path = BACKUP / 'files' / key
                original_path.parent.mkdir(parents=True, exist_ok=True)
                original_path.write_bytes(original)
            self.manifest[key] = record
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        self.manifest[key]['after'] = sha(data)
        self.path.write_text(json.dumps(self.manifest, ensure_ascii=False, indent=2), 'utf8')

    def json(self, rel, data):
        self.write(rel, json.dumps(data, ensure_ascii=False, indent=2) + '\n')

    def remove(self,rel):
        path=ROOT/rel
        if not path.exists():return
        key=path.relative_to(ROOT).as_posix()
        if key not in self.manifest:
            data=path.read_bytes();original=BACKUP/'files'/key;original.parent.mkdir(parents=True,exist_ok=True);original.write_bytes(data)
            self.manifest[key]={'existed':True,'before':sha(data)}
        path.unlink();self.manifest[key]['after']=None
        self.path.write_text(json.dumps(self.manifest,ensure_ascii=False,indent=2),'utf8')


def blocks(path):
    with ZipFile(path) as z:
        tree = ET.fromstring(z.read('word/document.xml'))
        rels = {r.get('Id'):r.get('Target') for r in ET.fromstring(z.read('word/_rels/document.xml.rels'))}
        def cell(el):
            texts = [''.join(p.xpath('.//w:t/text()',namespaces=NS)) for p in el.findall('w:p',NS)]
            if ET.QName(el).localname == 'p':
                texts = [''.join(el.xpath('.//w:t/text()',namespaces=NS))]
            images = [rels[r] for r in el.xpath('.//a:blip/@r:embed | .//v:imagedata/@r:id',namespaces=NS)]
            return {'text':'\n'.join(texts).strip(), 'images':images}
        result = []
        for i, el in enumerate(tree.find('w:body',NS)):
            if ET.QName(el).localname == 'p':
                result.append({'i':i, 'type':'p', **cell(el)})
            elif ET.QName(el).localname == 'tbl':
                result.append({'i':i,'type':'table','rows':[[cell(c) for c in r.findall('w:tc',NS)] for r in el.findall('w:tr',NS)]})
        media = {Path(n).name:z.read(n) for n in z.namelist() if n.startswith('word/media/')}
        return result, media


def read_sources():
    raw, _ = blocks(ASSETS/'documents/ideologies.docx')
    groups = {}; group = None; entry = None
    for i, item in enumerate(raw):
        t = item['text'].strip()
        if re.match(r'^【[^】]+】#?',t) and not re.search('logo',t,re.I):
            candidate = re.sub(r'^【[^】]+】#?','',t).split('（')[0].strip()
            if candidate not in PARTIES:continue
            group=candidate
            groups[group] = []; entry = None
        elif group and i+1<len(raw) and re.match(r'(?:【待定】)?logo',raw[i+1]['text'],re.I):
            name = t.lstrip('+').split('（')[0].strip()
            assert name in SUBTYPES, name
            entry = {'name':name,'id':SUBTYPES[name],'source_block':i,'paragraphs':[]}
            groups[group].append(entry)
        elif entry and t and not re.match(r'(?:【待定】)?logo|色号',t,re.I):
            t = re.sub(r'[（(]\s*(?:by|ｂｙ)[^）)]*[）)]', '', t,flags=re.I).strip()
            if t:entry['paragraphs'].append(t)
    raw, media = blocks(ASSETS/'documents/countries.docx')
    countries = []; country = None
    for item in raw:
        if item['type']=='p':
            m = re.search(r'[（(]([A-Z0-9]{3})[）)]\s*$',item['text'])
            if m:
                country={'tag':m[1],'heading':item['text'],'images':[]};countries.append(country)
            elif country and item['text'].startswith('开局国家名称'):
                country['name']=re.split('[:：]',item['text'],maxsplit=1)[-1].strip()
            if country:country['images']+=item['images']
        elif country:
            rows=item['rows']
            if len(rows[0])==2 and rows[0][0]['text']=='开局执政主意识形态':
                country['government']={r[0]['text']:r[1]['text'] for r in rows}
            elif len(rows[0])==4 and rows[0][0]['text']=='意识形态':
                country['parties']=[{'group':r[0]['text'],'support':float(r[1]['text'].strip('%')),'name':r[2]['text'],'leader':r[3]['text']} for r in rows[1:]]
            # Never read personnel/business table values.
            country['images'] += [im for r in rows for c in r for im in c['images']]
    assert len({c['tag'] for c in countries})==len(countries)
    return groups, countries, media


def import_sources(writer):
    for name, source in [('ideologies',Path('D:/Desktop/全部意识形态汇总.docx')),('countries',Path('D:/Desktop/APDC开局国家基础信息汇编.docx'))]:
        writer.write(f'tools/assets/political_setup/documents/{name}.docx', source.read_bytes())
    for name, source in [('ideologies',Path('D:/Desktop/意识形态美工图')),('organizations',Path('D:/Desktop/合作组织')),('economies',Path('D:/Desktop/经济体制'))]:
        for path in source.rglob('*'):
            if path.is_file():writer.write('tools/assets/political_setup/'+name+'/'+path.relative_to(source).as_posix(),path.read_bytes())


def loc_index():
    result = {}; locations = collections.defaultdict(list)
    for path in sorted((ROOT/'localisation/simp_chinese').rglob('*.yml'))+sorted((ROOT/'localisation/replace').glob('*simp_chinese.yml')):
        text=path.read_text('utf-8-sig')
        for m in re.finditer(r'^\s*([\w.-]+):(?:-?\d+)?\s+"((?:\\.|[^"\\])*)"',text,re.M):
            result[m[1]]=m[2];locations[m[1]].append(path)
    return result,locations


def update_localisation(writer, values, newfile):
    _, locations = loc_index()
    edits=collections.defaultdict(dict);new={}
    for k,v in values.items():
        if k in locations:
            for p in locations[k]:edits[p][k]=v
        else:new[k]=v
    for path,entries in edits.items():
        text=path.read_text('utf-8-sig')
        for key,value in entries.items():
            escaped=value.replace('\\','\\\\').replace('"','\\"').replace('\n','\\n')
            text=re.sub(r'^(\s*'+re.escape(key)+r'):(?:-?\d+)?\s+"(?:\\.|[^"\\])*"',lambda m:m[1]+':0 "'+escaped+'"',text,flags=re.M)
        writer.write(path.relative_to(ROOT),text,bom=True)
    if new:
        path=ROOT/newfile
        existing=path.read_text('utf-8-sig') if path.exists() else 'l_simp_chinese:\n'
        existing+=''.join(' '+k+':0 "'+v.replace('\\','\\\\').replace('"','\\"').replace('\n','\\n')+'"\n' for k,v in new.items())
        writer.write(newfile,existing,bom=True)


def install_ideologies(writer,groups):
    path=ROOT/'common/ideologies/00_ideologies.txt'; text=path.read_text('utf8')
    edits=[];loc={};old={}
    for group in parse(text)[0].children:
        types=group.get('types'); old.update({n.key:(group.key,text[n.start:n.end]) for n in types.children})
    for group in parse(text)[0].children:
        types=group.get('types');source=groups[next(n for n,k in PARTIES.items() if k==group.key)]
        body='types = {\n'
        for entry in source:
            key=entry['id']
            body+='\t\t\t'+(old[key][1] if key in old else key+' = { can_be_randomly_selected = no }')+'\n'
            loc[key]=entry['name'];loc[key+'_desc']='\n\n'.join(entry['paragraphs'])
        body+='\t\t}'
        edits.append((types.start,types.end,body))
    writer.write(path.relative_to(ROOT),patches(text,edits))
    update_localisation(writer,loc,'localisation/simp_chinese/zzzz_APDC_political_reference_l_simp_chinese.yml')
    gfx='spriteTypes = {\n'
    asset_records=[]
    for name,entries in groups.items():
        group=PARTIES[name]
        for entry in [{'name':name,'id':group+'_group'}]+entries:
            source=ASSETS/'ideologies'/name/(entry['name']+'.png')
            assert source.is_file(), source
            target='gfx/interface/ideologies/APDC/'+entry['id']+'.png'
            writer.write(target,source.read_bytes())
            gfx+='\tspriteType = { name = "GFX_ideology_'+entry['id']+'" texturefile = "'+target+'" }\n'
            asset_records.append({'name':entry['name'],'source':str(source.relative_to(ROOT)), 'target':target, 'sha256':sha(source.read_bytes()),'size':Image.open(source).size})
    gfx+='}\n';writer.write('interface/APDC_ideologies.gfx',gfx)
    # Vanilla registers two group sprites in ideologies.gfx; update their actual
    # definitions too so load order cannot resurrect the old group artwork.
    for p in (ROOT/'interface').glob('*.gfx'):
        if p.name=='APDC_ideologies.gfx':continue
        original=p.read_text('utf-8-sig'); patches_here=[]
        for n in walk(parse(original)):
            if n.key=='spriteType' and n.val('name') in ('GFX_ideology_communism_group','GFX_ideology_fascism_group'):
                tx=n.get('texturefile') or n.get('textureFile')
                if tx:patches_here.append((tx.value_start,tx.value_end,'"gfx/interface/ideologies/APDC/'+n.val('name').removeprefix('GFX_ideology_')+'.png"'))
        if patches_here:writer.write(p.relative_to(ROOT),patches(original,patches_here))
    writer.json('docs/country-setup/20261111/ideology-art.json',asset_records)
    writer.json('docs/country-setup/20261111/ideologies.json',groups)


def install_subtype_display(writer,groups):
    """Compatibility flag: user requested removal of the extra subtype panels."""
    from head_of_state_ui import REMOVED
    for rel in REMOVED:
        writer.remove(rel)


def install_economy_art(writer):
    for name,key in ECONOMIES.items():
        source=ASSETS/'economies'/(name+'.png')
        for target in ['gfx/interface/APDC/economic_systems/'+key+'.png','tools/assets/parliament/economic_systems/'+key+'.png']:
            writer.write(target,source.read_bytes())
    # The economy law also has a separate DDS icon. Replace all ten law icons
    # from the same source rather than leaving market socialism on its old DDS.
    for name,key in ECONOMIES.items():
        im=Image.open(ASSETS/'economies'/(name+'.png')).convert('RGBA')
        output=BytesIO();im.save(output,format='DDS')
        writer.write('gfx/interface/APDC/economic_systems/'+key+'.dds',output.getvalue())


def install_flags(writer,countries,media):
    manifest=[]
    for c in countries:
        assert len(c['images'])==1,c['tag']
        name=Path(c['images'][0]).name;data=media[name]
        im=Image.open(BytesIO(data)).convert('RGBA')
        raw='tools/assets/political_setup/flags/'+c['tag']+Path(name).suffix
        writer.write(raw,data)
        entry={'tag':c['tag'],'embedded':name,'source_sha256':sha(data),'source_size':im.size,'raw':raw,'outputs':[]}
        # Keep ideology variants for future routes. Only the generic and current
        # ruling-party filenames are replaced with this opening flag.
        for size,folder in [((82,52),''),((41,26),'medium/'),((10,7),'small/')]:
            output=BytesIO();im.resize(size,Image.Resampling.LANCZOS).convert('RGB').save(output,format='TGA')
            for stem in [c['tag'], c['tag']+'_'+PARTIES[c['government']['开局执政主意识形态']]]:
                target='gfx/flags/'+folder+stem+'.tga';writer.write(target,output.getvalue());entry['outputs'].append(target)
        manifest.append(entry)
    writer.json('docs/country-setup/20261111/flags.json',manifest)


def plan(groups,countries):
    parent={e['name']:g for g,entries in groups.items() for e in entries};conflicts=[];fixes=corrections()
    for c in countries:
        gov=c['government'];sub=ALIASES.get(gov['开局领导人子意识形态'],gov['开局领导人子意识形态'])
        sub=fixes.get('subtypes',{}).get(c['tag'],{}).get('ruler',sub)
        if parent.get(sub)!=gov['开局执政主意识形态']:conflicts.append({'tag':c['tag'],'field':'ruler','group':gov['开局执政主意识形态'],'subtype':sub})
        for p in c['parties']:
            m=re.search('（([^（）]+)）',p['leader'])
            if m:
                sub=ALIASES.get(m[1],m[1])
                sub=fixes.get('subtypes',{}).get(c['tag'],{}).get(p['group'],sub)
                if sub in PARTIES and sub==p['group']:continue
                if parent.get(sub)!=p['group']:conflicts.append({'tag':c['tag'],'field':p['group'],'leader':p['leader'],'subtype':sub})
    return {'countries':len(countries),'groups':{g:len(v) for g,v in groups.items()},'subtypes':sum(map(len,groups.values())),
            'flags':sum(len(c['images'])==1 for c in countries),'conflicts':conflicts,
            'support_totals':{c['tag']:sum(fixes.get('support',{}).get(c['tag'],{}).get(p['group'],p['support']) for p in c['parties']) for c in countries if sum(fixes.get('support',{}).get(c['tag'],{}).get(p['group'],p['support']) for p in c['parties'])!=100}}


def normalized_name(name):
    return re.sub(r'[\W_]+','',name)


class Characters:
    """Change leader roles without reserializing any military/adviser role."""
    def __init__(self, groups):
        self.loc,_=loc_index();self.files={};self.chars={};self.new={};self.used=set();self.gfx=[]
        self.parent={e['id']:PARTIES[g] for g,es in groups.items() for e in es}
        self.names={};self.report=[]
        self.newpath=Path('common/characters/APDC_2060_reference_characters.txt')
        for p in (ROOT/'common/characters').glob('*.txt'):
            text=p.read_text('utf-8-sig');self.files[p]=text
            for outer in parse(text):
                if outer.key=='characters':
                    for n in outer.children:
                        self.chars[n.key]={'path':p,'node':n,'text':text[n.start:n.end],
                            'name':self.loc.get(n.val('name'),n.val('name'))}
        self.portraits={normalized_name(p.stem):p for p in Path('D:/Desktop/少前/领导人').glob('*.png')}

    def find(self,tag,name,group=None):
        candidates=[(key,c) for key,c in self.chars.items() if key.startswith(tag+'_') and normalized_name(c['name'] or '')==normalized_name(name)]
        def grade(pair):
            n=parse(pair[1]['text'])[0]
            return 0 if group and any(self.parent.get(r.val('ideology'))==group for r in n.children if r.key=='country_leader') else 1
        candidates.sort(key=grade)
        return candidates[0][0] if candidates else None

    def ensure(self,tag,name,group=None,subtype=None,display=False):
        key=self.find(tag,name,group)
        if key is None:
            key=tag+'_APDC_2060_'+sha((normalized_name(name)+('display' if display else '')).encode('utf8'))[:12]
            self.chars[key]={'path':ROOT/self.newpath,'node':None,'text':key+' = {\n\tname = '+key+'\n}', 'name':name}
            self.names[key]=name
            self.report.append({'id':key,'name':name,'new':True,'display_only':display})
        c=self.chars[key];text=c['text'];node=parse(text)[0]
        if subtype:
            roles=[r for r in node.children if r.key=='country_leader']
            role=next((r for r in roles if self.parent.get(r.val('ideology'))==group),None)
            if role:
                old=role.get('ideology');text=patches(text,[(old.value_start,old.value_end,subtype)])
            else:
                text=text[:-1]+'\n\tcountry_leader = { ideology = '+subtype+' traits = { } expire = "2200.1.1.1" id = -1 }\n}'
        node=parse(text)[0];portraits=node.get('portraits')
        if not portraits and normalized_name(name) in self.portraits:
            source=self.portraits[normalized_name(name)];sprite='GFX_APDC_2060_'+key
            text=text[:-1]+'\n\tportraits = { civilian = { large = '+sprite+' } }\n}'
            self.gfx.append((key,sprite,source))
        c['text']=text;self.used.add(key)
        return key

    def portrait(self,key):
        node=parse(self.chars[key]['text'])[0];p=node.get('portraits');civilian=p.get('civilian') if p else None
        return civilian.val('large') if civilian and civilian.get('large') else 'GFX_leader_unknown'

    def write(self,writer):
        changes=collections.defaultdict(list);new=[]
        for key,c in self.chars.items():
            if c['node']:
                n=c['node'];old=self.files[c['path']][n.start:n.end]
                if c['text']!=old:changes[c['path']].append((n.start,n.end,c['text']))
            else:new.append(c['text'])
        for p,edits in changes.items():writer.write(p.relative_to(ROOT),patches(self.files[p],edits))
        if new:
            p=ROOT/self.newpath
            text=p.read_text('utf8') if p.exists() else 'characters = {\n}\n'
            writer.write(self.newpath,text.rstrip()[:-1]+'\n'+'\n'.join(new)+'\n}\n')
        gfx='spriteTypes = {\n'
        for key,sprite,source in self.gfx:
            raw='tools/assets/political_setup/portraits/'+source.name;writer.write(raw,source.read_bytes())
            im=Image.open(source).convert('RGBA');out=BytesIO();im.save(out,format='DDS')
            target='gfx/leaders/APDC/2060_reference/'+key+'.dds';writer.write(target,out.getvalue())
            gfx+='spriteType = { name = "'+sprite+'" texturefile = "'+target+'" }\n'
        existing=ROOT/'interface/APDC_2060_reference_portraits.gfx'
        if self.gfx:
            previous=existing.read_text('utf8') if existing.exists() else 'spriteTypes = {\n}\n'
            writer.write(existing.relative_to(ROOT),previous.rstrip()[:-1]+gfx.split('\n',1)[1]+'}\n')
        tokenpath=ROOT/'common/synchronized_dynamic_tokens/APDC_2060_reference.txt'
        previous=tokenpath.read_text('utf8') if tokenpath.exists() else '# Native political reference identities.\n'
        registered=set()
        for p in (ROOT/'common/synchronized_dynamic_tokens').glob('*.txt'):
            registered.update(re.findall(r'^[A-Za-z_][A-Za-z_0-9.\-]*$',p.read_text('utf-8-sig'),re.M))
        required=self.used | {self.portrait(key) for key in self.used}
        added=sorted(required-registered)
        if added:writer.write(tokenpath.relative_to(ROOT),previous+'\n'.join(added)+'\n')
        update_localisation(writer,self.names,'localisation/simp_chinese/zzzz_APDC_political_reference_l_simp_chinese.yml')


ORGANIZATIONS = {
    '英联邦国家联合体':(3,'commonwealth','ENG'),
    '丝绸之路经济带':(4,'silk_road','PRC'),
    '泛欧联盟':(5,'pan_european_union','FRA'),
    '伊斯兰国':(6,'islamic_state','ISP'),
    '基地组织':(7,'al_qaeda','JNM'),
}


def install_organizations(writer,countries):
    gfx='spriteTypes = {\n';effects='# Opening organization definitions from the 2060 country reference.\n';names={};report=[]
    definition_names=[];icon_names=[]
    for name,(identity,key,anchor) in ORGANIZATIONS.items():
        members=[c['tag'] for c in countries if c['government']['开局所属合作组织']==name]
        assert anchor in members,(name,anchor,members)
        target='gfx/interface/APDC/cooperation_organizations/'+key+'.png'
        writer.write(target,(ASSETS/'organizations'/(name+'.png')).read_bytes())
        gfx+='spriteType = { name = "GFX_APDC_cooperation_organization_'+key+'" texturefile = "'+target+'" }\n'
        effects+='APDC_create_'+key+'_cooperation_organization_from_template = {\n'
        for field in ['definition','name','icon']:effects+='set_variable = { APDC_cooperation_organization_'+field+'_id = '+str(identity)+' }\n'
        effects+='APDC_create_cooperation_organization = yes\nclear_array = APDC_cooperation_organization_template_opening_members\n'
        effects+=''.join('add_to_array = { array = APDC_cooperation_organization_template_opening_members value = '+t+' }\n' for t in members)
        effects+='APDC_apply_cooperation_organization_template_opening_members = yes\n'
        chair=corrections().get('organization_chairs',{}).get(key)
        if chair:
            assert chair in members, (name,chair)
            effects+=chair+' = { APDC_set_cooperation_organization_chair = yes }\n'
        effects+='}\n'
        names['APDC_COOPERATION_ORGANIZATION_'+key.upper()]=name
        condition='APDC_has_cooperation_organization = yes var:APDC_cooperation_organization_container = { check_variable = { APDC_cooperation_organization_%s_id = '+str(identity)+' } }'
        definition_names.append('text = { trigger = { '+condition%('name')+' } localization_key = APDC_COOPERATION_ORGANIZATION_'+key.upper()+' }\n')
        icon_names.append('text = { trigger = { '+condition%('icon')+' } localization_key = GFX_APDC_cooperation_organization_'+key+' }\n')
        report.append({'name':name,'id':identity,'anchor':anchor,'chair':chair,'members':members})
    writer.write('interface/APDC_2060_organizations.gfx',gfx+'}\n')
    writer.write('common/scripted_effects/APDC_2060_organizations.txt',effects)
    path=ROOT/'common/scripted_localisation/APDC_cooperation_organizations_scripted_localisation.txt';text=path.read_text('utf8');edits=[]
    for n in parse(text):
        if n.val('name') not in ('APDCCooperationOrganizationName','APDCCooperationOrganizationIcon'):continue
        # Replace this import's cases on repeat runs; preserve all other cases.
        remove=[r for r in n.children if r.key=='text' and any(v.key=='check_variable' and any(c.key in ('APDC_cooperation_organization_name_id','APDC_cooperation_organization_icon_id') and c.value in ('3','4','5','6','7') for c in v.children) for v in walk(r.children))]
        owntext=text[n.start:n.end]
        owntext=patches(owntext,[(r.start-n.start,r.end-n.start,'') for r in remove])
        pos=owntext.index('\n',owntext.index('name ='))+1
        addition=''.join(definition_names if n.val('name').endswith('Name') else icon_names)
        edits.append((n.start,n.end,owntext[:pos]+addition+owntext[pos:]))
    writer.write(path.relative_to(ROOT),patches(text,edits))
    update_localisation(writer,names,'localisation/simp_chinese/zzzz_APDC_political_reference_l_simp_chinese.yml')
    writer.json('docs/country-setup/20261111/organizations.json',report)


def corrections():
    path=ASSETS/'corrections.json'
    return json.loads(path.read_text('utf8')) if path.exists() else {}


def install_politics(writer,groups,countries):
    fixes=corrections();chars=Characters(groups);subparent={e['name']:PARTIES[g] for g,es in groups.items() for e in es}
    defaults={PARTIES[g]:es[0]['id'] for g,es in groups.items()}
    # Reproducible migration for removed, non-opening leader roles only. These
    # do not touch the market-socialist economic system or its effects.
    migration={'market_socialism':'reform_socialism','automated_communism':'technocratic_communism',
               'guardian_authoritarianism':'constitutional_rossartrism'}
    for c in chars.chars.values():
        text=c['text'];edits=[]
        for n in walk(parse(text)):
            if n.key=='ideology' and n.value in migration:edits.append((n.value_start,n.value_end,migration[n.value]))
        if edits:c['text']=patches(text,edits)
    loc={};report=[];pending=[];office_effects={};new_candidates=[]
    openingpath=ROOT/'tools/parliament/data/opening_countries.json';opening=json.loads(openingpath.read_text('utf8'))
    backendpath=ROOT/'common/scripted_effects/apdc_parliament_backend.txt';backend=backendpath.read_text('utf8');backend_edits=[]
    backend_nodes={n.key:n for n in parse(backend)}
    existing_candidates={}
    for p in (ROOT/'common/scripted_effects').glob('apdc_candidates_*.txt'):
        if p.name.startswith('apdc_candidates_2060_'):continue
        for n in parse(p.read_text('utf8')):
            match=re.fullmatch(r'apdc_candidate_(\d+)_setup',n.key)
            if match:
                variables={c.key:c.value for child in n.children if child.key=='set_temp_variable' for c in child.children}
                token=variables.get('apdc_nc_character','').removeprefix('token:')
                if token:existing_candidates.setdefault(token,[]).append((int(match[1]),variables,p))
    for country in countries:
        tag=country['tag'];gov=country['government'];group=PARTIES[gov['开局执政主意识形态']]
        paths=list((ROOT/'history/countries').glob(tag+' - *.txt'))
        if not paths:
            pending.append({'tag':tag,'reason':'identity mapping pending'});continue
        assert len(paths)==1,tag
        path=paths[0];text=path.read_text('utf8')
        text,calendar=detach_opening_calendar(text,list(PARTIES.values()))
        text=re.sub(r'\n# APDC political reference 2026-11-11 BEGIN\n.*?\n# APDC political reference 2026-11-11 END\n','\n',text,flags=re.S)
        nodes=parse(text);edits=[]
        def geographic_free(nodes):
            for n in nodes:
                if re.fullmatch(r'\d{4}\.\d{1,2}\.\d{1,2}',n.key) and tuple(map(int,n.key.split('.')))>(2060,1,1):continue
                if n.key=='set_politics':
                    rp=n.get('ruling_party')
                    if rp:edits.append((rp.value_start,rp.value_end,group))
                    continue
                if n.key=='set_popularities' or n.key=='promote_character' or n.key.startswith(('APDC_set_economic_system_','APDC_add_','APDC_remove_')) and n.key.endswith('_to_governing_coalition') or n.key.startswith('APDC_create_') and 'cooperation_organization' in n.key:
                    edits.append((n.start,n.end,''));continue
                if n.key=='set_variable' and any(c.key.startswith('APDC_document_party_leader_') or c.key in ('APDC_prime_minister_character','APDC_deputy_prime_minister_character') for c in n.children):
                    edits.append((n.start,n.end,''));continue
                if n.key in ('if','else_if','else') or re.fullmatch(r'\d{4}\.\d{1,2}\.\d{1,2}',n.key):
                    geographic_free([c for c in n.children if c.key!='limit'])
        geographic_free(nodes)
        text=patches(text,edits).rstrip()+'\n\n# APDC political reference 2026-11-11 BEGIN\n'
        text+='set_politics = { ruling_party = '+group+' }\n'
        supports=fixes.get('support',{}).get(tag)
        if supports:
            for p in country['parties']:p['support']=supports.get(p['group'],p['support'])
        text+='set_popularities = { '+' '.join(PARTIES[p['group']]+' = '+format(p['support'],'g') for p in country['parties'])+' }\n'
        text+=''.join('clr_country_flag = APDC_governing_coalition_'+p+'\n' for p in PARTIES.values())
        coalition=[k for n,k in PARTIES.items() if n in gov.get('开局执政联盟各意识形态','')]
        if '开局执政联盟各意识形态' not in gov:
            coalition=list(opening.get(tag,{}).get('opening_governing_coalition',[]))
        if group not in coalition:coalition.append(group)
        text+=''.join('APDC_add_'+p+'_to_governing_coalition = yes\n' for p in coalition)
        economy=ECONOMIES[gov['开局经济体制']];text+='APDC_set_economic_system_'+economy+' = yes\n'
        selected={};ruler_name=re.split('[（(]',gov['开局领导人'])[0].strip()
        recruited={n.value for n in nodes if n.key=='recruit_character'}
        def recruit(key):
            if key in recruited:return ''
            recruited.add(key)
            return 'recruit_character = '+key+'\n'
        for p in country['parties']:
            party=PARTIES[p['group']]
            party_name=fixes.get('party_names',{}).get(tag,{}).get(p['group'],p['name'])
            loc[tag+'_'+party+'_party']=party_name
            loc[tag+'_'+party+'_party_long']=party_name
            raw=p['leader'];m=re.match(r'^(.*?)[（(]([^（）()]+)[）)]\s*$',raw)
            name=m[1].strip() if m else raw.strip()
            if name in ('默认','无','', '还没名字'):continue
            sub=ALIASES.get(m[2],m[2]) if m else None
            sub=fixes.get('subtypes',{}).get(tag,{}).get(p['group'],sub)
            if sub==p['group']:sub=None
            if sub and subparent.get(sub)!=party:
                pending.append({'tag':tag,'field':p['group'],'reason':'conflicting subtype','subtype':sub});continue
            existing=chars.find(tag,name,party)
            if sub is None:
                previous=next((r.val('ideology') for r in parse(chars.chars[existing]['text'])[0].children if r.key=='country_leader' and chars.parent.get(r.val('ideology'))==party),None) if existing else None
                subtype=previous or defaults[party]
            else:subtype=SUBTYPES[sub]
            key=chars.ensure(tag,name,party,subtype);selected[party]={'character':key,'subtype':subtype}
            text+=recruit(key)+'promote_character = { character = '+key+' ideology = '+subtype+' }\n'
            text+='set_variable = { APDC_document_party_leader_'+party+' = token:'+key+' }\n'
        rulersub=ALIASES.get(gov['开局领导人子意识形态'],gov['开局领导人子意识形态'])
        rulersub=fixes.get('subtypes',{}).get(tag,{}).get('ruler',rulersub)
        if subparent.get(rulersub)==group:
            key=chars.ensure(tag,ruler_name,group,SUBTYPES[rulersub]);selected['ruler']={'character':key,'subtype':SUBTYPES[rulersub]}
            text+=recruit(key)+'promote_character = { character = '+key+' ideology = '+SUBTYPES[rulersub]+' }\n'
        else:pending.append({'tag':tag,'field':'ruler','reason':'conflicting subtype','subtype':rulersub})
        ceremonial='君主' in gov['开局领导人'] or tag=='SWI'
        # These are the explicitly supplied chief offices, not the excluded
        # military/adviser/scientist personnel table.
        offices=[]
        for role,field in [(7,'开局总理'),(8,'开局副总理')]:
            name=gov[field]
            if role==7 and ceremonial:name=ruler_name
            if name in ('无','默认',''):
                text+='clear_variable = '+('APDC_prime_minister_character' if role==7 else 'APDC_deputy_prime_minister_character')+'\n'
                text+='clear_variable = apdc_parl_role_'+str(role)+'\n';continue
            key=chars.ensure(tag,name)
            candidate_id=20000+int(sha((tag+':'+normalized_name(name)).encode('utf8'))[:4],16)
            # Metadata is independent native content; no central candidate JSON.
            candidate_party=group;leader_role_found=False
            charnode=parse(chars.chars[key]['text'])[0]
            for r in charnode.children:
                if r.key=='country_leader' and r.val('ideology') in chars.parent:
                    candidate_party=chars.parent[r.val('ideology')];leader_role_found=True;break
            if not leader_role_found and existing_candidates.get(key):
                authored=existing_candidates[key][0][1].get('apdc_nc_party')
                if authored and 1<=int(authored)<=len(PARTIES):candidate_party=list(PARTIES.values())[int(authored)-1]
            index=list(PARTIES.values()).index(candidate_party)+1
            reusable=next((r for r in existing_candidates.get(key,[]) if r[1].get('apdc_nc_member_only','0')=='0' and r[1].get('apdc_nc_party')==str(index)),None)
            if reusable:
                candidate_id=reusable[0]
            else:
                new_candidates.append((tag,candidate_id,key,name,index,chars.portrait(key)))
            text+=recruit(key)+'set_temp_variable = { apdc_nc_id = '+str(candidate_id)+' }\napdc_register_candidate = yes\n'
            text+='set_variable = { apdc_parl_role_'+str(role)+' = '+str(candidate_id)+' }\n'
            text+='set_variable = { '+('APDC_prime_minister_character' if role==7 else 'APDC_deputy_prime_minister_character')+' = token:'+key+' }\n'
            offices.append({'role':role,'character':key,'name':name,'candidate_id':candidate_id})
        organization=gov['开局所属合作组织']
        if organization in ORGANIZATIONS:
            _,org,anchor=ORGANIZATIONS[organization]
            if tag==anchor:text+='APDC_create_'+org+'_cooperation_organization_from_template = yes\n'
        text+='# APDC political reference 2026-11-11 END\n'
        if calendar:
            text+='\n'+calendar+'\n'
        writer.write(path.relative_to(ROOT),text)
        for suffix in ('','_DEF','_'+group,'_'+group+'_DEF'):loc[tag+suffix]=corrections().get('display_names',{}).get(tag,country['name'])
        for n in nodes:
            if n.key=='set_cosmetic_tag':
                cosmetic=n.value.strip('"')
                for suffix in ('','_DEF','_'+group,'_'+group+'_DEF'):loc[cosmetic+suffix]=country['name']
                for folder in ('','medium/','small/'):
                    source=ROOT/'gfx/flags'/folder/(tag+'.tga')
                    writer.write('gfx/flags/'+folder+cosmetic+'.tga',source.read_bytes())
                    writer.write('gfx/flags/'+folder+cosmetic+'_'+group+'.tga',source.read_bytes())
        if tag in opening:
            setup=opening[tag];setup.update({'name':corrections().get('display_names',{}).get(tag,country['name']),'observed_ruling_party':group,'observed_ruling_subtype':SUBTYPES.get(rulersub),
                'economic_system':economy,'economic_system_name':gov['开局经济体制'],'economic_system_basis':'2026-11-11 用户国家文档',
                'opening_governing_coalition':coalition})
            if ceremonial:
                setup['political_system']='committee' if tag=='SWI' else 'constitutional_monarchy'
                setup['political_system_name']='委员会制' if tag=='SWI' else '君主立宪制'
                setup['political_system_basis']='2026-11-11 用户国家文档的元首显示说明'
            node=backend_nodes.get('apdc_parl_opening_'+tag)
            if node:
                fragment=backend[node.start:node.end]
                for n in walk(parse(fragment)):
                    if n.key.startswith('apdc_parl_enact_economic_system_'):
                        fragment=fragment[:n.start]+re.sub(r'economic_system_\d+','economic_system_'+str(list(ECONOMIES.values()).index(economy)+1),fragment[n.start:n.end])+fragment[n.end:];break
                if ceremonial:
                    regime='9' if tag=='SWI' else '3'
                    fragment=re.sub(r'(apdc_parl_regime\s*=\s*)\d+',lambda m:m[1]+regime,fragment)
                    fragment=re.sub(r'apdc_parl_enact_political_system_\d+', 'apdc_parl_enact_political_system_'+regime,fragment)
                backend_edits.append((node.start,node.end,fragment))
        report.append({'tag':tag,'name':country['name'],'group':group,'leaders':selected,'offices':offices,'coalition':coalition,'economy':economy})
    # A removed ideology must not remain as an invalid engine role while the
    # replacement is awaiting the author. Keep the character and every other
    # role; do not invent a new political subtype for that person.
    valid_subtypes=set(SUBTYPES.values())
    for c in chars.chars.values():
        text=c['text'];obsolete=[n for n in parse(text)[0].children if n.key=='country_leader' and n.val('ideology') not in valid_subtypes]
        if obsolete:c['text']=patches(text,[(n.start,n.end,'') for n in obsolete])
    chars.write(writer)
    for tag in sorted({x[0] for x in new_candidates}):
        text='# Native 2060 chief-office metadata; authored independently of legacy JSON.\n'
        for t,cid,key,name,party,portrait in dict((r[1],r) for r in new_candidates if r[0]==tag).values():
            text+='apdc_candidate_'+str(cid)+'_setup = {\n'
            for field,value in [('name','token:'+key),('portrait','token:'+portrait),('character','token:'+key),('party',str(party)),('member_only','0')]:
                text+='set_temp_variable = { apdc_nc_'+field+' = '+value+' }\n'
            text+='if = { limit = { original_tag = '+tag+' has_character = '+key+' } set_temp_variable = { apdc_nc_visible = 1 } }\n}\n'
            for callback in ('on_appoint_member','on_remove_member','on_appoint_chief','on_remove_chief'):text+='apdc_candidate_'+str(cid)+'_'+callback+' = { }\n'
        writer.write('common/scripted_effects/apdc_candidates_2060_'+tag+'.txt',text)
    used_tags={x[0] for x in new_candidates}
    for p in (ROOT/'common/scripted_effects').glob('apdc_candidates_2060_*.txt'):
        if p.stem.removeprefix('apdc_candidates_2060_') not in used_tags:
            # Every such file was created by this import, and no save has been
            # made with the draft. Keep an empty compatibility file on repeat.
            writer.write(p.relative_to(ROOT),'# Opening offices reuse the original native candidates.\n')
    writer.write(backendpath.relative_to(ROOT),patches(backend,backend_edits));writer.json(openingpath.relative_to(ROOT),opening)
    update_localisation(writer,loc,'localisation/simp_chinese/zzzz_APDC_political_reference_l_simp_chinese.yml')
    writer.json('docs/country-setup/20261111/political-changes.json',report)
    writer.json('docs/country-setup/20261111/pending.json',pending)
    print('Country setup pending:',json.dumps(pending,ensure_ascii=False))


def install_faction(writer,countries):
    members=[c['tag'] for c in countries if c['government']['开局所属军事阵营']!='无']
    anchor='WIS';assert anchor in members
    for p in (ROOT/'history/countries').glob('*.txt'):
        text=p.read_text('utf8');edits=[]
        text=re.sub(r'\n# APDC Deccan AI BEGIN\n.*?# APDC Deccan AI END\n','\n',text,flags=re.S)
        def visit(nodes):
            for n in nodes:
                if re.fullmatch(r'\d{4}\.\d{1,2}\.\d{1,2}',n.key) and tuple(map(int,n.key.split('.')))>(2060,1,1):continue
                if n.key in ('create_faction','create_faction_from_template','add_to_faction','set_faction_name'):
                    edits.append((n.start,n.end,''));continue
                if n.key in ('if','else_if','else') or re.fullmatch(r'\d{4}\.\d{1,2}\.\d{1,2}',n.key):visit([c for c in n.children if c.key!='limit'])
        visit(parse(text))
        if not edits and not p.name.startswith(anchor+' - ') and p.name[:3] not in members:continue
        text=patches(text,edits)
        if p.name[:3] in members and 'can_join_opposite_factions = yes' not in text:
            text+='\n# The documented Deccan pact includes several main ideologies.\nset_rule = { can_join_opposite_factions = yes }\n'
        if p.name[:3] in members:
            text+='\n# APDC Deccan AI BEGIN\n'
            targets=[t for t in members if t!=anchor] if p.name[:3]==anchor else [anchor]
            for t in targets:
                text+='add_ai_strategy = { type = alliance id = '+t+' value = 200 }\n'
                text+='add_ai_strategy = { type = befriend id = '+t+' value = 200 }\n'
            text+='# APDC Deccan AI END\n'
        if p.name.startswith(anchor+' - '):
            text+='\ncreate_faction_from_template = faction_template_APDC_deccan_solidarity\n'
            text+=''.join('add_to_faction = '+t+'\n' for t in members if t!=anchor)
        writer.write(p.relative_to(ROOT),text)
    writer.write('common/factions/templates/APDC_deccan_solidarity.txt','faction_template_APDC_deccan_solidarity = {\nname = APDC_deccan_solidarity_pact\nmanifest = faction_manifest_strength_in_unity\nicon = GFX_faction_logo_generic\ndefault_rules = { joining_rule_APDC_deccan_solidarity change_leader_rule_manpower }\n}\n')
    writer.write('common/factions/rules/APDC_deccan_solidarity.txt','joining_rule_APDC_deccan_solidarity = {\ntype = joining_rules\nai_will_do = { base = 0 }\ntrigger = { always = yes }\n}\n')
    group_path=Path('common/factions/rules/groups/rule_groups.txt')
    group_file=ROOT/group_path
    group_text=(group_file if group_file.exists() else Path('D:/SteamLibrary/steamapps/common/Hearts of Iron IV')/group_path).read_text('utf-8-sig')
    ideology_group=next(n for n in parse(group_text) if n.key=='rule_group_ideology').get('rules')
    if not any(n.key=='joining_rule_APDC_deccan_solidarity' for n in ideology_group.children):
        writer.write(group_path,group_text[:ideology_group.end-1]+'\tjoining_rule_APDC_deccan_solidarity\n\t'+group_text[ideology_group.end-1:])
    update_localisation(writer,{'APDC_deccan_solidarity_pact':'德干团结协定','joining_rule_APDC_deccan_solidarity':'德干团结协定','joining_rule_APDC_deccan_solidarity_desc':'成员资格不受主意识形态限制。'},'localisation/simp_chinese/zzzz_APDC_political_reference_l_simp_chinese.yml')
    writer.json('docs/country-setup/20261111/faction.json',{'name':'德干团结协定','anchor':anchor,'members':members,'icon':'GFX_faction_logo_generic'})


def install_ceremonial_display(writer,groups,countries):
    """Keep actual rulers intact and maintain all approved display surfaces."""
    from head_of_state_ui import install
    chars=Characters(groups);entries=[];missing=[]
    for country in countries:
        tag=country['tag'];gov=country['government'];raw=gov['开局领导人']
        names=[]
        if tag=='SWI':names=['联邦委员会']
        elif tag=='MAL':
            bracket=re.search('（(.*)）',raw)[1]
            names=bracket.split('按顺序')[0].split('、')
        elif '君主为' in raw:
            names=[re.search('君主为[：:]?([^）]+)',raw)[1].strip()]
        for i,name in enumerate(names,1):
            group='dictatorship' if tag!='SWI' else PARTIES[gov['开局执政主意识形态']]
            subtype='absolute_monarchy' if tag!='SWI' else SUBTYPES[gov['开局领导人子意识形态']]
            char=chars.ensure(tag,name,group,subtype,display=True);portrait=chars.portrait(char)
            if portrait=='GFX_leader_unknown':missing.append({'tag':tag,'name':name})
            entries.append({'tag':tag,'name':name,'character':char,'portrait':portrait,'index':i,
                            'regime':9 if tag=='SWI' else 3,'tooltip_formatter':'country_leader_desc',
                            'name_key':char,'native_wrapper':'COUNTRY_SELECTION_CHARACTER_DESC','recruited':False})
    install(writer,entries)
    effect='APDC_update_malaysian_ceremonial_rotation = {\nset_temp_variable = { APDC_ceremonial_year = global.year }\nsubtract_from_temp_variable = { APDC_ceremonial_year = 2060 }\ndivide_temp_variable = { APDC_ceremonial_year = 5 }\nset_temp_variable = { APDC_ceremonial_exact = APDC_ceremonial_year }\nround_temp_variable = APDC_ceremonial_year\nif = { limit = { check_variable = { APDC_ceremonial_year > APDC_ceremonial_exact } } subtract_from_temp_variable = { APDC_ceremonial_year = 1 } }\nmodulo_temp_variable = { APDC_ceremonial_year = 9 }\nset_variable = { APDC_ceremonial_index = APDC_ceremonial_year }\nadd_to_variable = { APDC_ceremonial_index = 1 }\n}\n'
    writer.write('common/scripted_effects/APDC_head_of_state_display.txt',effect)
    writer.write('common/on_actions/APDC_head_of_state_display.txt','on_actions = {\non_startup = { effect = { MAL = { APDC_update_malaysian_ceremonial_rotation = yes } } }\non_yearly = { effect = { MAL = { APDC_update_malaysian_ceremonial_rotation = yes } } }\n}\n')
    chars.write(writer)
    writer.json('docs/country-setup/20261111/ceremonial-display.json',entries)
    writer.json('docs/country-setup/20261111/missing-ceremonial-portraits.json',missing)


def native_leader_tooltip(character,group):
    # The engine's leader-description formatter supplies authored traits and
    # descriptions but not the name. Bind the exact character name key through
    # the native character tooltip layout; never author a substitute biography.
    return 'localization_key = COUNTRY_SELECTION_CHARACTER_DESC NAME = '+character+' DESC = APDC_REFERENCE_EMPTY TRAITS_DESC = { localization_key = country_leader_desc|'+character+' IDEOLOGY = token:'+group+' }'


def migrate_retired_countries(writer):
    """User-approved identity migration, with state borders/economy untouched."""
    mapping={'EZO':'OJP','DEN':'NOR'};history=ROOT/'history/countries'
    report={'mapping':mapping,'states':[],'references':[]}
    game=Path('D:/SteamLibrary/steamapps/common/Hearts of Iron IV')
    replaces=re.findall(r'replace_path\s*=\s*"([^"]+)"',(ROOT/'descriptor.mod').read_text('utf8'))
    imported=[]
    # Deregistered vanilla tags can also occur in inherited engine databases.
    # Override only active base files absent from APDC, retaining their exact
    # non-tag data rather than letting an unknown tag break their parsing.
    for folder in ['common','gfx/interface/equipmentdesigner/graphic_db','history/general']:
        for p in (game/folder).rglob('*.txt'):
            rel=p.relative_to(game).as_posix()
            if (ROOT/rel).exists() or any(rel==r or rel.startswith(r+'/') for r in replaces):continue
            data=p.read_bytes();text=data.decode('utf-8-sig')
            if not re.search(r'\b(DEN|EZO)\b',text):continue
            try:nodes=parse(text)
            except (ValueError,IndexError):continue
            if not any(n.key in mapping or n.value and re.search(r'^(?:var:)?(?:DEN|EZO)(?:\.|$)',n.value.strip('"')) for n in walk(nodes)):continue
            writer.write(rel,data);imported.append({'path':rel,'base_sha256':sha(data)})
    existing=list(history.glob('EZO - *.txt'))
    if existing:
        src=existing[0];writer.write('history/countries/OJP - Old Japan Reservation.txt',src.read_bytes());writer.remove(src.relative_to(ROOT))
    for p in history.glob('DEN - *.txt'):writer.remove(p.relative_to(ROOT))
    src=ROOT/'common/countries/APDC_map_EZO.txt'
    if src.exists():
        writer.write('common/countries/APDC_OJP.txt',src.read_bytes());writer.remove(src.relative_to(ROOT))
    for p in (ROOT/'common/country_tags').glob('*.txt'):
        text=p.read_text('utf8');edits=[]
        for n in parse(text):
            if n.key=='DEN':edits.append((n.start,n.end,''))
            elif n.key=='EZO':edits.append((n.start,n.end,'OJP = "countries/APDC_OJP.txt"'))
        if edits:writer.write(p.relative_to(ROOT),patches(text,edits))
    # Remove retired color/name entries instead of overwriting NOR's identity.
    for rel in ['common/countries/colors.txt','common/names/00_names.txt']:
        p=ROOT/rel;text=p.read_text('utf8');edits=[]
        for n in parse(text):
            if n.key=='DEN':edits.append((n.start,n.end,''))
            elif n.key=='EZO':edits.append((n.start,n.start+len(n.key),'OJP'))
        if edits:writer.write(rel,patches(text,edits))
    # The palette protocol is persisted. Reuse EZO's existing slot for OJP;
    # DEN's old pixel slot remains an unused historical palette slot only.
    geometry=ROOT/'docs/cold-war/20261024/geometry.json'
    data=json.loads(geometry.read_text('utf8'))
    for key in ['colors','palette_ids','registry']:
        if 'EZO' in data.get(key,{}):data[key]['OJP']=data[key].pop('EZO')
    if 'OJP' in data.get('registry',{}):data['registry']['OJP']='countries/APDC_OJP.txt'
    data.get('registry',{}).pop('DEN',None)
    for state in data.get('states',{}).values():
        if state.get('owner') in mapping:state['owner']=mapping[state['owner']]
    writer.write(geometry.relative_to(ROOT),json.dumps(data,separators=(',',':'),ensure_ascii=False))
    for folder in ['common','history','events','gfx/interface/equipmentdesigner/graphic_db']:
        for p in (ROOT/folder).rglob('*.txt'):
            if '/country_tags/' in p.as_posix() or p.relative_to(ROOT).as_posix() in ['common/countries/colors.txt','common/names/00_names.txt']:continue
            text=p.read_text('utf-8-sig')
            if not re.search(r'\b(?:EZO|DEN)\b|apdc_parl_opening_(?:DEN|EZO)\b',text):continue
            nodes=parse(text);edits=[]
            def visit(items,parent=None):
                for n in items:
                    # DEN parliament setup cannot run twice on the merged NOR.
                    if p.name=='apdc_parliament_backend.txt':
                        if n.key=='apdc_parl_opening_DEN' or n.key=='if' and n.get('limit') and any(c.key=='original_tag' and c.value=='DEN' for c in n.get('limit').children):
                            edits.append((n.start,n.end,''));continue
                    if p.name=='APDC_cold_war_view.txt' and n.key=='DEN':
                        edits.append((n.start,n.end,''));continue
                    if n.key=='DEN' and n.children and any(s.key=='NOR' and s.children for s in items):
                        edits.append((n.start,n.end,''));continue
                    newkey=n.key
                    if n.key in mapping:newkey=mapping[n.key]
                    elif n.key=='apdc_parl_opening_EZO':newkey='apdc_parl_opening_OJP'
                    else:newkey=re.sub(r'\b(EZO|DEN)\.',lambda m:mapping[m[1]]+'.',newkey)
                    if n.op=='' and n.key in mapping and any(s.key==mapping[n.key] and s.op=='' for s in items):
                        edits.append((n.start,n.end,''));continue
                    if newkey!=n.key:edits.append((n.start,n.start+len(n.key),newkey))
                    if n.children:visit(n.children,n)
                    elif n.value is not None and n.op:
                        bare=n.value.strip('"');new=mapping.get(bare,bare)
                        new=re.sub(r'\b(EZO|DEN)\.',lambda m:mapping[m[1]]+'.',new)
                        if bare=='apdc_parl_opening_EZO':new='apdc_parl_opening_OJP'
                        if new!=bare:
                            if n.value.startswith('"'):new='"'+new+'"'
                            edits.append((n.value_start,n.value_end,new))
            visit(nodes)
            if edits:
                changed=patches(text,edits)
                if p.parent.name=='states':
                    sid=parse(text)[0].val('id');report['states'].append({'id':int(sid),'file':p.relative_to(ROOT).as_posix(),'before':sha(p.read_bytes())})
                    # Mapping repeated cores to NOR must not create duplicates.
                    state=parse(changed)[0];dup=[]
                    for block in walk([state]):
                        seen=set()
                        for n in block.children:
                            if n.key in ('add_core_of','add_claim_by') and n.value is not None:
                                pair=(n.key,n.value)
                                if pair in seen:dup.append((n.start,n.end,''))
                                seen.add(pair)
                    changed=patches(changed,dup)
                writer.write(p.relative_to(ROOT),changed)
                report['references'].append(p.relative_to(ROOT).as_posix())
    # Scoped localisation references, not old untranslated name keys.
    for p in (ROOT/'localisation').rglob('*.yml'):
        text=p.read_text('utf-8-sig')
        changed=re.sub(r'(?<=\[)(DEN|EZO)(?=\.)',lambda m:mapping[m[1]],text)
        if changed!=text:writer.write(p.relative_to(ROOT),changed,bom=True)
    path=ROOT/'tools/parliament/data/opening_countries.json';data=json.loads(path.read_text('utf8'))
    if 'EZO' in data:
        data['OJP']=data.pop('EZO');data['OJP']['history']='history/countries/OJP - Old Japan Reservation.txt'
    data.pop('DEN',None);writer.json(path.relative_to(ROOT),data)
    # The current territorial snapshot is updated; imported snapshots and the
    # original tag mapping remain untouched as provenance.
    path=ROOT/'tools/map_maintenance/baseline/initial_territories.json';relations=json.loads(path.read_text('utf-8-sig'))
    for row in relations.values():
        for key in ('owner','controller'):
            if row.get(key) in mapping:row[key]=mapping[row[key]]
        for key in ('cores','claims'):
            if key in row:row[key]=list(dict.fromkeys(mapping.get(t,t) for t in row[key]))
    writer.json(path.relative_to(ROOT),relations)
    writer.json('tools/map_maintenance/baseline/country_identity_20261111.json',{'date':'2026-11-11','user_approved':True,'mapping':mapping,'retired_tags':['DEN','EZO'],
        'OJP':{'name':'旧日本保留地','predecessor':'EZO','capital':536,'territory':'all current EZO states and cores'},'NOR':{'name':'北欧联合王国','absorbed':'DEN','territory':'all current DEN states and cores'},
        'province_boundaries_unchanged':True,'economy_values_unchanged':True,'flags_from_country_document':True})
    previous=REPORT/'identity-migration.json'
    if previous.exists():
        old=json.loads(previous.read_text('utf8'));report['states']=old['states']+report['states'];report['references']=sorted(set(old['references']+report['references']))
        imported=old.get('base_reference_overrides',[])+imported
    report['base_reference_overrides']=imported
    writer.json(previous.relative_to(ROOT),report)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--import-sources',action='store_true')
    parser.add_argument('--apply-art',action='store_true')
    parser.add_argument('--apply-politics',action='store_true')
    parser.add_argument('--apply-display',action='store_true')
    parser.add_argument('--apply-subtype-display',action='store_true')
    parser.add_argument('--migrate-identities',action='store_true')
    parser.add_argument('--plan',action='store_true')
    args=parser.parse_args(); writer=Writer()
    if args.import_sources:import_sources(writer)
    groups,countries,media=read_sources()
    if args.migrate_identities:migrate_retired_countries(writer)
    if args.apply_art:
        install_ideologies(writer,groups);install_economy_art(writer);install_flags(writer,countries,media)
        writer.json('docs/country-setup/20261111/countries.json',countries)
    if args.apply_politics:
        install_organizations(writer,countries)
        install_politics(writer,groups,countries)
        install_faction(writer,countries)
    if args.apply_display:install_ceremonial_display(writer,groups,countries)
    if args.apply_subtype_display:install_subtype_display(writer,groups)
    if args.apply_art or args.apply_politics:
        from government_roof_flags import FLAGS, refresh_flag_textures
        if (ROOT / FLAGS / 'roof_flag.mesh').is_file():
            refresh_flag_textures()
    print(json.dumps(plan(groups,countries),ensure_ascii=False,indent=2))


if __name__=='__main__':main()
