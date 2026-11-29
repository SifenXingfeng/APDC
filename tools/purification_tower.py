"""Independent purification towers, live forecasts and retirement of hospitals."""
from pathlib import Path
from decimal import Decimal
import argparse,hashlib,io,json,re,shutil,sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tools'),str(ROOT/'tools/unit_overhaul')]
from cw import parse,walk,patches
ASSETS=ROOT/'tools/assets/purification_tower'
REPORT=ROOT/'docs/purification-tower/20261123-install'
BUILDING='APDC_purification_tower'
LANGS=('simp_chinese','english','french','german','spanish','braz_por','polish','russian','japanese','korean')
NAMES=dict(zip(LANGS,('净化塔','Purification Tower','Tour de purification','Reinigungsturm','Torre de purificación','Torre de purificação','Wieża oczyszczania','Очистительная башня','浄化塔','정화탑')))
READY='APDC_purification_tower_ready_v2'
POLLUTION_PER_LEVEL=Decimal('-0.15')
REPAIR_PER_LEVEL=Decimal('0.10')


def enabled():return (ROOT/'common/buildings/APDC_purification_tower.txt').exists()
def sha(p):
    digest=hashlib.sha256()
    with p.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
    return digest.hexdigest()
def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n','utf8')
def backup():return Path((REPORT/'backup-path.txt').read_text('utf8').strip())


def put(path,data):
    path=Path(path);path=path if path.is_absolute() else ROOT/path
    path=path.resolve();assert path.is_relative_to(ROOT.resolve())
    rel=path.relative_to(ROOT).as_posix()
    if isinstance(data,str):data=data.encode('utf-8-sig' if path.suffix=='.yml' else 'utf8')
    if path.exists() and path.read_bytes()==data:return
    before=json.loads((REPORT/'before-sha256.json').read_text('utf8'))
    record=REPORT/'writes.json';writes=json.loads(record.read_text('utf8')) if record.exists() else {}
    if path.exists():
        assert sha(path)==writes.get(rel,{}).get('after',before.get(rel)),rel
        if rel in before:
            original=backup()/'original'/rel
            if not original.exists():
                original.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,original)
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    writes[rel]={'before':before.get(rel),'after':sha(path)};dump(record,writes)


def retire(path):
    path=Path(path).resolve();assert path.is_relative_to(ROOT.resolve())
    if not path.exists():return
    rel=path.relative_to(ROOT).as_posix();assert path.is_file()
    before=json.loads((REPORT/'before-sha256.json').read_text('utf8'))
    assert sha(path)==before[rel] and (backup()/'original'/rel).exists(),rel
    path.unlink()
    record=REPORT/'writes.json';writes=json.loads(record.read_text('utf8')) if record.exists() else {}
    writes[rel]={'before':before[rel],'after':None};dump(record,writes)


def acknowledged_change(rel,expected):
    record=REPORT/'writes.json'
    if not record.exists():return False
    item=json.loads(record.read_text('utf8')).get(rel)
    if not item:return False
    p=ROOT/rel
    if (sha(p) if p.exists() else None)!=item['after']:return False
    reachable={item['before']}
    for topic in ('20261123-province-icon','20261123-lake-shores','20261123-half-size','20261123-province-modifiers','20261123-live-preview'):
        f=ROOT/'docs/isolation-wall'/topic/'final-manifest.json'
        if f.exists():
            old=json.loads(f.read_text('utf8')).get('files',{}).get(rel,{})
            if old.get('after') in reachable:reachable.add(old.get('before'))
    return expected in reachable


def condition(w,t,extra=''):
    return f'AND = {{ check_variable = {{ building_level@APDC_isolation_wall = {w} }} check_variable = {{ building_level@{BUILDING} = {t} }} {extra} }}'


def signed_condition(sign):
    return 'OR = { '+' '.join(condition(w,t,f'check_variable = {{ APDC_tower_weekly_{w}_{t} {sign} 0 }}') for w in range(11) for t in range(6))+' }'


def extend_wall_cache(text):
    hook=' APDC_tower_cache_pollution = yes\n'
    if hook in text:return text
    anchor=' set_state_flag = APDC_wall_live_preview_v1'
    assert text.count(anchor)==1
    return text.replace(anchor,hook+anchor)


def extend_reconstruction(text):
    if 'APDC_tower_prepare_repairs = yes' not in text:
        from reconstruction import POPULATION_REPAIR_PER_THOUSAND
        anchor = f'    multiply_variable = {{ APDC_reconstruction_repair = {POPULATION_REPAIR_PER_THOUSAND} }}'
        assert text.count(anchor)==1
        text=text.replace(anchor,anchor+'\n    APDC_tower_prepare_repairs = yes')
    if 'APDC_tower_cache_repairs = yes' not in text:
        nodes={node.key: node for node in parse(text)}
        name='APDC_reconstruction_publish' if 'APDC_reconstruction_publish' in nodes else 'APDC_reconstruction_preview'
        i=nodes[name].value_end-1;text=text[:i]+'    APDC_tower_cache_repairs = yes\n'+text[i:]
    from regional_weekly import reconstruction
    return reconstruction(text)


def runtime():
    lines=['# Percentage points. Neither preview advances pollution or reconstruction.',
      'APDC_tower_add_pollution = {',
      f' set_variable = {{ APDC_tower_pollution_source = building_level@{BUILDING} }}',
      f' multiply_variable = {{ APDC_tower_pollution_source = {POLLUTION_PER_LEVEL} }}',
      ' if = { limit = { has_state_flag = APDC_pollution_black } set_variable = { APDC_tower_pollution_source = 0 } }',
      ' add_to_variable = { APDC_pollution_weekly = APDC_tower_pollution_source }','}',
      'APDC_tower_cache_pollution = {']
    for w in range(11):
        for t in range(6):
            var=f'APDC_tower_weekly_{w}_{t}'
            lines.extend([f' set_variable = {{ {var} = APDC_wall_weekly_{w} }}',
              f' subtract_from_variable = {{ {var} = APDC_tower_pollution_source }}',
              f' add_to_variable = {{ {var} = {POLLUTION_PER_LEVEL*t:.2f} }}',
              f' if = {{ limit = {{ has_state_flag = APDC_pollution_black }} set_variable = {{ {var} = 0 }} }}'])
    lines+=['}', 'APDC_tower_prepare_repairs = {',
      ' set_variable = { APDC_tower_repair_base = APDC_reconstruction_repair }',
      f' set_variable = {{ APDC_tower_repair_bonus = building_level@{BUILDING} }}',
      f' multiply_variable = {{ APDC_tower_repair_bonus = {REPAIR_PER_LEVEL} }}',
      ' set_variable = { APDC_tower_repair_factor = APDC_tower_repair_bonus }',
      ' add_to_variable = { APDC_tower_repair_factor = 1 }',
      ' multiply_variable = { APDC_reconstruction_repair = APDC_tower_repair_factor }','}',
      'APDC_tower_cache_repairs = {',
      ' set_variable = { APDC_tower_other_reconstruction = APDC_reconstruction_weekly }',
      ' subtract_from_variable = { APDC_tower_other_reconstruction = APDC_reconstruction_damage }',
      ' subtract_from_variable = { APDC_tower_other_reconstruction = APDC_reconstruction_repair }']
    for t in range(6):
        lines += [f' set_variable = {{ APDC_tower_repair_{t} = APDC_tower_repair_base }}',
          f' multiply_variable = {{ APDC_tower_repair_{t} = {1+REPAIR_PER_LEVEL*t:.1f} }}',
          f' set_variable = {{ APDC_tower_recon_weekly_{t} = APDC_reconstruction_damage }}',
          f' add_to_variable = {{ APDC_tower_recon_weekly_{t} = APDC_tower_repair_{t} }}',
          f' add_to_variable = {{ APDC_tower_recon_weekly_{t} = APDC_tower_other_reconstruction }}',
          f' set_variable = {{ APDC_tower_recon_frame_{t} = 1 }}',
          f' if = {{ limit = {{ check_variable = {{ APDC_tower_recon_weekly_{t} < 0 }} }} set_variable = {{ APDC_tower_recon_frame_{t} = 3 }} }}',
          f' else_if = {{ limit = {{ check_variable = {{ APDC_tower_recon_weekly_{t} > 0 }} check_variable = {{ APDC_reconstruction < APDC_reconstruction_cap }} }} set_variable = {{ APDC_tower_recon_frame_{t} = 2 }} }}']
    lines += [f' set_variable = {{ APDC_tower_preview_level = building_level@{BUILDING} }}','}',
      'APDC_tower_unlock = {',f' every_country = {{ limit = {{ APDC_country_is_active = yes NOT = {{ has_tech = {BUILDING}_unlock }} }} set_technology = {{ {BUILDING}_unlock = 1 popup = no }} }}','}',
      'APDC_tower_refresh_forecasts = {',
      ' if = { limit = { has_global_flag = APDC_pollution_ready_v1 }',
      f'  every_state = {{ if = {{ limit = {{ OR = {{ NOT = {{ has_global_flag = {READY} }} NOT = {{ check_variable = {{ APDC_tower_preview_level = building_level@{BUILDING} }} }} }} }}',
      '   APDC_pollution_preview = yes',
      '   if = { limit = { has_global_flag = APDC_reconstruction_ready_v1 } APDC_reconstruction_refresh = yes }',
      '  } }',f'  set_global_flag = {READY}',' }','}',
      'APDC_tower_daily = {',' APDC_tower_unlock = yes',' APDC_tower_refresh_forecasts = yes','}']
    return '\n'.join(lines)+'\n'


def refresh_saved_forecasts(text):
    anchor='APDC_pollution_preview_dirty_regions = {\n'
    hook=f'    if = {{ limit = {{ NOT = {{ has_global_flag = {READY} }} }} APDC_tower_refresh_forecasts = yes }}\n'
    if hook in text:
        return text
    assert text.count(anchor)==1
    return text.replace(anchor,anchor+hook)


def source_strings(language):
    separator='：' if language=='simp_chinese' else ': '
    labels={}
    for tier in range(1,6):
        labels[f'APDC_TOWER_SOURCE_{tier}']=f'\\n\\n{NAMES[language]}{separator}§G{POLLUTION_PER_LEVEL*tier:.2f}%§!'
        labels[f'APDC_TOWER_REPAIR_SOURCE_{tier}']=f'\\n  {NAMES[language]}{separator}§G+{100*REPAIR_PER_LEVEL*tier:.2f}%§!'
    return labels


def source_hook(path,key,call):
    text=(ROOT/path).read_text('utf8')
    if call in text:return
    node=next(n for n in parse(text) if n.key==key);i=node.value_end-1
    put(path,text[:i]+' '+call+' '+text[i:])


def presentation(writer=put):
    target_writer=writer
    def writer(path,data):
        if isinstance(data,str) and Path(path).suffix=='.yml':data=data.encode('utf-8-sig')
        target_writer(path,data)
    definitions=[];loc={l:{} for l in LANGS}
    def defined(name,cases):
        definitions.append('defined_text = { name = '+name+'\n'+''.join(' text = { '+('trigger = { '+cond+' } ' if cond else '')+'localization_key = '+key+' }\n' for cond,key in cases)+'}')
    cases=[]
    for w in range(11):
        for t in range(6):
            for sign,suffix,color,prefix in [('>','POS','R','+'),('<','NEG','G','')]:
                key=f'APDC_TOWER_WEEKLY_{w}_{t}_{suffix}'
                cases.append((condition(w,t,f'check_variable = {{ APDC_tower_weekly_{w}_{t} {sign} 0 }}'),key))
                for l in LANGS:loc[l][key]=f'§{color}{prefix}[?APDC_tower_weekly_{w}_{t}|2]%§!'
    defined('APDCTowerPollutionWeekly',cases+[(None,'APDC_POLLUTION_WEEKLY_ZERO')])
    sources='OR = { '+' '.join(f'AND = {{ check_variable = {{ building_level@APDC_isolation_wall = {w} }} check_variable = {{ APDC_wall_source_count_{w} > 0 }} }}' for w in range(11))+' }'
    defined('APDCTowerDiffusionGap',[(sources,'APDC_TOWER_DIFFUSION_GAP'),(None,'APDC_POLLUTION_EMPTY')])
    defined('APDCWallLiveWeeklyTooltip',[(None,'APDC_POLLUTION_WEEKLY_BODY')])
    defined('APDCTowerPurificationSource',[(f'NOT = {{ has_state_flag = APDC_pollution_black }} check_variable = {{ building_level@{BUILDING} = {t} }}',f'APDC_TOWER_SOURCE_{t}') for t in range(1,6)]+[(None,'APDC_POLLUTION_EMPTY')])
    defined('APDCTowerRepairSource',[(f'check_variable = {{ building_level@{BUILDING} = {t} }}',f'APDC_TOWER_REPAIR_SOURCE_{t}') for t in range(1,6)]+[(None,'APDC_RECONSTRUCTION_EMPTY')])
    defined('APDCTowerPopulationRepair',[(f'check_variable = {{ building_level@{BUILDING} = {t} }}',f'APDC_TOWER_REPAIR_{t}') for t in range(6)])
    defined('APDCTowerReconstructionWeekly',[(f'check_variable = {{ building_level@{BUILDING} = {t} }} check_variable = {{ APDC_tower_recon_weekly_{t} {s} 0 }}',f'APDC_TOWER_RECON_{t}_{suffix}') for t in range(6) for s,suffix in [('>','POS'),('<','NEG')]]+[(None,'APDC_RECONSTRUCTION_ZERO')])
    for l in LANGS:
        loc[l]['APDC_TOWER_DIFFUSION_GAP']='\\n'
        loc[l].update(source_strings(l))
        for t in range(6):
            loc[l][f'APDC_TOWER_REPAIR_{t}']=f'[?APDC_tower_repair_{t}|2]'
            for suffix,color,sign in [('POS','G','+'),('NEG','R','')]:loc[l][f'APDC_TOWER_RECON_{t}_{suffix}']=f'§{color}{sign}[?APDC_tower_recon_weekly_{t}|2]%§!'
        p=ROOT/f'localisation/{l}/APDC_pollution_l_{l}.yml';text=p.read_text('utf-8-sig')
        body=re.search(r'^ APDC_POLLUTION_WEEKLY_BODY:0 "(.*)"$',text,re.M)[1]
        body=re.sub(r'\[APDCTowerDiffusionGap\]|\[APDCTowerPurificationSource\]','',body)
        first=body.index('[APDC_wall_land_source_0]');body=body[:first]+'[APDCTowerDiffusionGap]'+body[first:]+'[APDCTowerPurificationSource]'
        def change(s,key,value):return re.sub(r'(?m)^(\s*'+key+r':0 ")[^"\n]*("\s*)$',lambda m:m[1]+value+m[2],s)
        text=change(text,'APDC_POLLUTION_WEEKLY_BODY',body)
        text=change(text,'APDC_POLLUTION_WEEKLY_VALUE','[APDCTowerPollutionWeekly]')
        writer(p,text)
        p=ROOT/f'localisation/{l}/APDC_reconstruction_l_{l}.yml';text=p.read_text('utf-8-sig')
        text=text.replace('[?APDC_reconstruction_repair|2]','[APDCTowerPopulationRepair]')
        key='APDC_RECONSTRUCTION_WEEKLY_TOOLTIP'
        body=re.search(r'^ '+key+r':0 "(.*)"$',text,re.M)[1]
        if '[APDCTowerRepairSource]' not in body:body+='[APDCTowerRepairSource]'
        text=change(text,key,body);text=change(text,'APDC_RECONSTRUCTION_WEEKLY_VALUE','[APDCTowerReconstructionWeekly]');writer(p,text)
        labels={'APDC_local_weekly_pollution':'当地每周污染度' if l=='simp_chinese' else 'Local weekly pollution',
                'APDC_population_natural_repair_factor':'人口自然维修' if l=='simp_chinese' else 'Natural repairs from population',
                BUILDING:NAMES[l],BUILDING+'_plural':NAMES[l],BUILDING+'_desc':('净化环境污染，并提高人口自然维修效率。' if l=='simp_chinese' else 'Purifies pollution and improves natural repairs from population.'),BUILDING+'_unlock':NAMES[l]}
        labels.update(loc[l]);writer(ROOT/f'localisation/{l}/APDC_purification_tower_l_{l}.yml','l_'+l+':\n'+''.join(f' {k}:0 "{v}"\n' for k,v in labels.items()))
    # Replace the older native-live tooltip selector, avoiding duplicate defined_text IDs.
    old=ROOT/'common/scripted_localisation/APDC_isolation_wall_preview.txt'
    text=old.read_text('utf8');nodes=[n for n in parse(text) if n.val('name')=='APDCWallLiveWeeklyTooltip']
    writer(old,patches(text,[(n.start,n.end,'') for n in nodes]))
    writer(ROOT/'common/scripted_localisation/APDC_purification_tower.txt','\n'.join(definitions)+'\n')
    # The selected-state widgets read native levels every frame, including paused construction.
    p=ROOT/'common/scripted_guis/APDC_pollution.txt';text=p.read_text('utf8');edits=[]
    from pollution_cap import RIGHT_ARROW_CAP
    for n in walk(parse(text)):
        if n.key in ('pollution_left_visible','pollution_right_visible'):
            is_right = n.key == 'pollution_right_visible'
            cap = f'{RIGHT_ARROW_CAP} ' if is_right and 'pollution_cap_visible' in text else ''
            edits.append((n.start,n.end,n.key+' = { NOT = { has_state_flag = APDC_pollution_black } '+cap+signed_condition('>' if is_right else '<')+' }'))
    writer(p,patches(text,edits))
    p=ROOT/'interface/APDC_reconstruction.gui';text=p.read_text('utf8')
    nodes=[n for n in walk(parse(text)) if re.fullmatch('reconstruction_fill(?:_[0-5])?',n.val('name') or '')]
    anchor=nodes[0];template=text[anchor.start:anchor.end]
    template=re.sub(r'name = "reconstruction_fill(?:_[0-5])?"','name = "reconstruction_fill_{t}"',template)
    edits=[(anchor.start,nodes[-1].end,'\n'.join(template.replace('{t}',str(t)) for t in range(6)))]
    writer(p,patches(text,edits))
    p=ROOT/'common/scripted_guis/APDC_reconstruction.txt';text=p.read_text('utf8')
    text=re.sub(r'\s*dirty = global.APDC_reconstruction_revision','',text)
    props=next(n for n in walk(parse(text)) if n.key=='properties')
    content='\n'+''.join(f' reconstruction_fill_{t} = {{ y = APDC_reconstruction_fill_y frame = APDC_tower_recon_frame_{t} }}\n' for t in range(6))
    content+=' reconstruction_needle = { y = APDC_reconstruction_needle_y frame = APDC_reconstruction_needle_frame }\n reconstruction_limit = { y = APDC_reconstruction_limit_y }\n'
    text=patches(text,[(props.value_start,props.value_end,'{'+content+'}')])
    root=next(n for n in parse(text)[0].children if n.key=='APDC_reconstruction_window')
    existing=root.get('triggers')
    triggers='triggers = {\n'+''.join(f' reconstruction_fill_{t}_visible = {{ check_variable = {{ building_level@{BUILDING} = {t} }} }}\n' for t in range(6))+'}\n'
    if existing:text=patches(text,[(existing.start,existing.end,triggers.rstrip())])
    else:i=root.value_end-1;text=text[:i]+triggers+text[i:]
    writer(p,text)


def native_model():
    import numpy as np
    from PIL import Image
    from pollution_clouds import pdx
    d=json.loads((ASSETS/'mesh.json').read_text('utf8'));pos=np.array(d['p']).reshape(-1,3);normal=np.array(d['n']).reshape(-1,3);uv=np.array(d['u0']).reshape(-1,2)
    dims=pos.max(axis=0)-pos.min(axis=0);assert all(dims<=[6,4,6]),dims
    tangent=[]
    for i in range(0,len(pos),3):
        a,b=pos[i+1]-pos[i],pos[i+2]-pos[i];u,v=uv[i+1]-uv[i],uv[i+2]-uv[i];det=u[0]*v[1]-u[1]*v[0]
        t=(a*v[1]-b*u[1])/det if abs(det)>1e-10 else np.array([1.,0,0])
        t-=normal[i]*np.dot(t,normal[i]);t/=max(np.linalg.norm(t),1e-9)
        bt=(-a*v[0]+b*u[0])/det if abs(det)>1e-10 else np.cross(normal[i],t)
        sign=-1 if np.dot(np.cross(normal[i],t),bt)<0 else 1;tangent.extend([*t,sign]*3)
    xml=ET.Element('File',{'pdxasset':[1,0]});obj=ET.SubElement(xml,'object');shape=ET.SubElement(obj,'APDC_purification_towerShape')
    mesh=ET.SubElement(shape,'mesh',{'p':d['p'],'n':d['n'],'ta':list(map(float,tangent)),'u0':d['u0'],'tri':d['tri'],'boundingsphere':[0.,2.,0.,float(np.linalg.norm(pos-[0,2,0],axis=1).max())]})
    ET.SubElement(mesh,'aabb',{'min':pos.min(axis=0).tolist(),'max':pos.max(axis=0).tolist()})
    ET.SubElement(mesh,'material',{'shader':['PdxMeshAdvancedSnow'],'diff':['diffuse.dds'],'n':['normal.dds'],'spec':['specular.dds']})
    stage=ASSETS/'tower.mesh';pdx().write_meshfile(str(stage),xml)
    base=ROOT/'gfx/models/buildings/APDC_purification_tower';put(base/'tower.mesh',stage.read_bytes());stage.unlink()
    for name,image in [('diffuse',Image.open(ASSETS/'diffuse.png').convert('RGBA')),('normal',Image.new('RGBA',(8,8),(128,128,255,255))),('specular',Image.new('RGBA',(8,8),(25,25,25,90)))]:
        buf=io.BytesIO()
        if name=='diffuse':
            image.save(buf,format='DDS',pixel_format='DXT5')
        else:
            image.save(buf,format='DDS')
        put(base/(name+'.dds'),buf.getvalue())
    put('gfx/entities/APDC_purification_tower.asset','entity = { name = "building_APDC_purification_tower" pdxmesh = "APDC_purification_tower_mesh" scale = 1.0 default_state = "idle" state = { name = "idle" } }\n')
    put('gfx/entities/APDC_purification_tower.gfx','objectTypes = { pdxmesh = { name = "APDC_purification_tower_mesh" file = "gfx/models/buildings/APDC_purification_tower/tower.mesh" scale = 1.0 meshsettings = { name = "APDC_purification_towerShape" index = 0 texture_diffuse = "diffuse.dds" texture_normal = "normal.dds" texture_specular = "specular.dds" shader = "PdxMeshAdvancedSnow" } } }\n')


def install_icon():
    from PIL import Image
    import isolation_wall
    path=ROOT/'gfx/interface/buildings/APDC_building_icon_strip.dds'
    with Image.open(path) as original:strip=original.convert('RGBA')
    with Image.open(ASSETS/'icon.png') as source:icon=source.convert('RGBA').resize((46,46),Image.Resampling.LANCZOS)
    assert strip.size==(1472,46);strip.paste(icon,(1426,0))
    buf=io.BytesIO();strip.save(buf,format='DDS');put(path,buf.getvalue())
    buf=io.BytesIO();strip.save(buf,format='PNG');arch='gfx/interface/buildings/APDC_building_icon_strip.png';put(ROOT/'tools/assets/state_panel'/arch,buf.getvalue())
    p=ROOT/'tools/assets/state_panel/manifest.json';m=json.loads(p.read_text('utf8'))
    entry=next(a for a in m['assets'] if a['target']==path.relative_to(ROOT).as_posix())
    entry['png_sha256']=sha(ROOT/'tools/assets/state_panel'/arch);entry['source_png']='purification_tower/icon.png (frame 32)'
    for s in entry['sprites']:s['definition']=str(ROOT/'interface/zz_APDC_purification_tower.gfx')
    put(p,json.dumps(m,ensure_ascii=False,indent=2)+'\n')
    buf=io.BytesIO();icon.save(buf,format='DDS');put('gfx/interface/buildings/APDC_purification_tower_icon.dds',buf.getvalue())
    put('interface/zz_APDC_purification_tower.gfx','spriteTypes = { spriteType = { name = "GFX_buildings_strip" textureFile = "gfx/interface/buildings/APDC_building_icon_strip.dds" noOfFrames = 32 } spriteType = { name = "GFX_APDC_purification_tower" textureFile = "gfx/interface/buildings/APDC_purification_tower_icon.dds" } }\n')
    isolation_wall.icon_strip(put)


def building_definition():
    return f'buildings = {{ {BUILDING} = {{ base_cost = 6000 icon_frame = 32 show_on_map = 1 always_shown = yes hide_if_missing_tech = yes show_modifier = yes infrastructure_construction_effect = yes value = 0 level_cap = {{ state_max = 5 }} state_modifiers = {{ APDC_local_weekly_pollution = {POLLUTION_PER_LEVEL/100} APDC_population_natural_repair_factor = {REPAIR_PER_LEVEL} }} }} }}\n'


def modifier_definitions():
    return 'APDC_local_weekly_pollution = { color_type = bad value_type = percentage precision = 2 category = state }\nAPDC_population_natural_repair_factor = { color_type = good value_type = percentage category = state }\n'


def install():
    put(f'common/buildings/{BUILDING}.txt',building_definition())
    put(f'common/technologies/{BUILDING}.txt',f'technologies = {{ {BUILDING}_unlock = {{ allow = {{ always = no }} start_year = 2060 research_cost = 1 enable_building = {{ building = {BUILDING} level = 5 }} ai_will_do = {{ factor = 0 }} }} }}\n')
    put(f'common/modifier_definitions/{BUILDING}.txt',modifier_definitions())
    put(f'common/synchronized_dynamic_tokens/{BUILDING}.txt',BUILDING+'\nAPDC_local_weekly_pollution\nAPDC_population_natural_repair_factor\n')
    put(f'common/scripted_effects/{BUILDING}.txt',runtime())
    put(f'common/on_actions/{BUILDING}.txt','on_actions = { on_startup = { effect = { GER = { APDC_tower_unlock = yes } } } on_daily_GER = { effect = { APDC_tower_daily = yes } } }\n')
    source_hook('common/scripted_effects/APDC_pollution_sources.txt','APDC_pollution_add_weekly_sources','APDC_tower_add_pollution = yes')
    caps=ROOT/'common/scripted_effects/APDC_pollution_cap.txt'
    if caps.exists():put(caps,refresh_saved_forecasts(caps.read_text('utf-8')))
    p=ROOT/'common/scripted_effects/APDC_reconstruction.txt';put(p,extend_reconstruction(p.read_text('utf8')))
    p=ROOT/'common/scripted_effects/APDC_isolation_wall_preview.txt';put(p,extend_wall_cache(p.read_text('utf8')))
    # Remove the obsolete research-count branch, not unrelated economic logic.
    p=ROOT/'common/scripted_effects/APDC_economy_backend.txt';text=p.read_text('utf8');edits=[]
    for n in walk(parse(text)):
        if n.key=='if' and n.get('limit') and n.get('limit').val('is_researching_technology')=='APDC_medical_center_unlock':edits.append((n.start,n.end,''))
    put(p,patches(text,edits))
    p=ROOT/'map/buildings.txt';text=p.read_text('utf8')
    if (ROOT/'common/buildings/APDC_shared_buildings.txt').is_file():
        # This ID now belongs to the new, shared-slot medical center.
        assert ';APDC_purification_tower;' in text
    else:
        assert ';APDC_medical_center;' in text or ';APDC_purification_tower;' in text
        put(p,text.replace(';APDC_medical_center;',';APDC_purification_tower;'))
    native_model();install_icon();presentation()
    # Runtime, editable hospital model and its obsolete builders are all retired.
    folders=['art_source/medical_center','gfx/models/buildings/APDC_medical_center','tools/medical_center']
    files=['common/buildings/APDC_medical_center.txt','common/technologies/APDC_medical_center.txt','common/on_actions/APDC_medical_center.txt','gfx/entities/APDC_medical_center.asset','gfx/entities/APDC_medical_center.gfx','interface/zz_APDC_medical_center.gfx','gfx/interface/buildings/APDC_medical_center_icon.dds','localisation/simp_chinese/APDC_medical_center_l_simp_chinese.yml','localisation/english/APDC_medical_center_l_english.yml']
    for folder in folders:
        directory=(ROOT/folder).resolve();assert directory.is_relative_to(ROOT.resolve())
        if directory.exists():files.extend(p.relative_to(ROOT).as_posix() for p in directory.rglob('*') if p.is_file())
    for name in files:retire(ROOT/name)
    for folder in folders:
        directory=(ROOT/folder).resolve();assert directory.is_relative_to(ROOT.resolve())
        if directory.exists():
            for p in sorted(directory.rglob('*'),key=lambda p:len(p.parts),reverse=True):
                if p.is_dir():p.rmdir()
            directory.rmdir()


def check():
    from PIL import Image
    import numpy as np
    building=parse((ROOT/f'common/buildings/{BUILDING}.txt').read_text('utf8'))[0].children[0]
    assert building.val('base_cost')=='6000' and building.get('level_cap').val('state_max')=='5'
    assert not building.get('shares_slots')
    modifiers=building.get('state_modifiers')
    assert Decimal(modifiers.val('APDC_local_weekly_pollution')) == POLLUTION_PER_LEVEL/100
    assert Decimal(modifiers.val('APDC_population_natural_repair_factor')) == REPAIR_PER_LEVEL
    assert (ROOT/f'common/scripted_effects/{BUILDING}.txt').read_text('utf8')==runtime()
    for prefix in ('common','gfx/entities','interface','history/states'):
        for p in (ROOT/prefix).rglob('*'):
            if p.is_file() and p.suffix in ('.txt','.gfx','.asset','.gui'):
                assert 'APDC_medical_center' not in p.read_text('utf-8-sig'),p
    for p in (ROOT/'history/states').glob('*.txt'):assert BUILDING not in p.read_text('utf8'),p
    source=json.loads((ASSETS/'mesh.json').read_text('utf8'));p=np.array(source['p']).reshape(-1,3);dims=p.max(axis=0)-p.min(axis=0)
    assert all(dims<=[6,4,6])
    before=json.loads((REPORT/'before-sha256.json').read_text('utf8'));writes=json.loads((REPORT/'writes.json').read_text('utf8'))
    from startup_memory import acknowledged_change as optimized
    for rel,h in before.items():
        q=ROOT/rel;current=sha(q) if q.exists() else None
        expected=writes.get(rel,{}).get('after',h)
        if current!=h:assert current==expected or optimized(rel,expected),rel
    # The unchanged 31 vanilla/custom earlier frames and the wall frame remain exact.
    b=backup()/'original/gfx/interface/buildings'
    for name,right in [('APDC_building_icon_strip.dds',31*46),('APDC_wall_building_icon_strip.dds',31*46)]:
        with Image.open(b/name) as a,Image.open(ROOT/'gfx/interface/buildings'/name) as c:
            assert a.crop((0,0,right,46)).tobytes()==c.crop((0,0,right,46)).tobytes()
    with Image.open(b/'APDC_wall_building_icon_strip.dds') as a,Image.open(ROOT/'gfx/interface/buildings/APDC_wall_building_icon_strip.dds') as c:
        assert a.crop((1472,0,1518,46)).tobytes()==c.crop((1472,0,1518,46)).tobytes()
    for rel in writes:
        f=ROOT/rel
        if f.exists() and f.suffix in ('.txt','.gfx','.asset','.gui') and not rel.startswith('map/'):
            assert not f.read_bytes().startswith(b'\xef\xbb\xbf'),rel
            parse(f.read_text('utf8'))
    result={'passed':True,'cost':6000,'independent_slots':5,'per_level_pollution_points':float(POLLUTION_PER_LEVEL),'per_level_population_repairs':float(REPAIR_PER_LEVEL),'native_dimensions':dims.tolist(),'no_opening_towers':True,'all_unchanged_files_protected':len(before)-len([n for n in before if n in writes]),'live_pollution_forecasts':66,'live_repair_forecasts':6}
    dump(REPORT/'static-validation.json',result);print(json.dumps(result))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--apply',action='store_true');a=p.parse_args()
    if a.apply:install()
    check()


if __name__=='__main__':main()
