"""Export effective naval strategic-region panel textures as verified PNGs."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import argparse
import csv
import json

from export_state_panel_assets import Files, ROOT, RASTER, scalar, walk, norm, digest, safe

LABELS = {
    'naval_region_bg':'主面板背景', 'naval_region_header':'海锚标题栏',
    'naval_region_ship_icon':'友方舰船图标', 'naval_region_enemy_ship_icon':'敌方舰船图标',
    'naval_region_plane_icon':'友方飞机图标', 'naval_region_enemy_plane_icon':'敌方飞机图标',
    'naval_region_mine_icon':'友方水雷图标', 'naval_region_enemy_mine_icon':'敌方水雷图标',
    'naval_region_convoys_icon':'友方运输船图标', 'naval_region_enemy_convoys_icon':'敌方运输船图标',
    'progress_good':'制海权条友方', 'progress_bad':'制海权条敌方',
    'progress_disabled':'制海权条无信息', 'progress_frame':'制海权条边框',
    'temperature_icons':'温度图标整条', 'modifiers_weather_icons':'天气修正图标整条',
    'modifiers_terrain_icons':'海区地形修正图标整条',
}


def group(record):
    path=record['virtual_path'].lower()
    names=' '.join(u['name'].lower() for u in record['sprites'])
    if '/terrains/' in path:return '04_海面昼夜天气与战斗图片'
    if any(x in names for x in ('temperature','modifiers_weather','modifiers_terrain')):return '05_天气温度及海区修正'
    if any(x in names for x in ('progress','marker','dominance')):return '03_制海权进度条及标记'
    if any(x in names for x in ('window_ship','window_enemy','window_convoys','window_mine','window_plane')):return '02_舰船飞机水雷统计图标'
    return '01_面板背景标题栏与按钮'


def collect(files):
    sprites={}
    for item in sorted(files.files('interface',{'.gfx'}),key=lambda v:v[0].lower()):
        for node in walk(files.nodes(item)):
            name=scalar(node,'name','')
            if name.startswith('GFX_'):sprites[name]=(node,item)
    panel=files.resolve('interface/naval_strategic_region_view.gui')
    assert panel, 'Missing naval-region panel'
    reasons={}
    for n in walk(files.nodes(panel)):
        if n.key.lower() in ('spritetype','quadtexturesprite','background','foreground') and n.value:
            name=n.value.strip('"')
            if name.startswith('GFX_'):reasons.setdefault(name,set()).add('海区面板直接引用')
    direct=set(reasons)
    for name in sprites:
        if name.startswith(('GFX_terrain_water_','GFX_terrain_ongoing_sea_battle_water_')):
            reasons.setdefault(name,set()).add('引擎动态海面地形、昼夜、天气及战斗版本')
        if name in ('GFX_modifiers_weather_icons','GFX_modifiers_terrain_icons'):
            reasons.setdefault(name,set()).add('引擎动态海区天气及地形修正图条')
    textures={};missing=[];dynamic=[]
    for name in sorted(reasons):
        if name not in sprites:
            missing.append({'sprite':name,'reason':'找不到有效GFX定义'});continue
        node,item=sprites[name];found=False
        for child in walk(node.children):
            if child.value is None:continue
            value=norm(child.value.strip('"'))
            if Path(value).suffix.lower() not in RASTER:continue
            source=files.resolve(value)
            if source is None and value.lower().endswith('.tga'):source=files.resolve(str(Path(value).with_suffix('.dds')))
            if source is None:missing.append({'sprite':name,'texture':value,'definition':str(item[2])});continue
            rel,layer,path=source;found=True
            entry=textures.setdefault(rel.lower(),{'virtual_path':rel,'source':str(path),'layer':layer,'sprites':[],'reasons':set()})
            entry['sprites'].append({'name':name,'field':child.key,'frames':int(scalar(node,'noOfFrames','1')),'vertical_frames':scalar(node,'verticalFrames','no').lower()=='yes','definition':str(item[2]),'direct':name in direct})
            entry['reasons'].update(reasons[name])
        if not found:dynamic.append(name)
    return panel,direct,textures,missing,dynamic


def export(output, vanilla=False):
    from PIL import Image, ImageOps, ImageDraw
    game=Path('D:/SteamLibrary/steamapps/common/Hearts of Iron IV')
    documents=Path('C:/Users/ASUS/Documents/Paradox Interactive/Hearts of Iron IV')
    files=Files(game,documents,vanilla=vanilla)
    panel,direct,textures,missing,dynamic=collect(files)
    assert not missing,missing
    assert not output.exists() or not any(output.iterdir()),'Output must be new or empty'
    output.mkdir(parents=True,exist_ok=True)
    records=[];frames=[];used=set();previews=[]
    for key,entry in sorted(textures.items()):
        source=Path(entry['source']);source_bytes=source.read_bytes()
        with Image.open(source) as im:rgba=im.convert('RGBA')
        label=LABELS.get(source.stem,'')
        name=safe((label+'_' if label else '')+source.stem)+'.png'
        destination=output/group(entry)/name
        if str(destination).lower() in used:destination=destination.with_name(destination.stem+'_'+digest(key.encode())[:6]+'.png')
        used.add(str(destination).lower());destination.parent.mkdir(parents=True,exist_ok=True)
        rgba.save(destination,'PNG')
        with Image.open(destination) as check:assert check.size==rgba.size and check.convert('RGBA').tobytes()==rgba.tobytes(),destination
        assert digest(source.read_bytes())==digest(source_bytes),source
        entry.update(png=destination.relative_to(output).as_posix(),width=rgba.width,height=rgba.height,source_sha256=digest(source_bytes),rgba_sha256=digest(rgba.tobytes()),png_sha256=digest(destination.read_bytes()),pixel_verified=True)
        entry['reasons']=sorted(entry['reasons']);records.append(entry)
        formats=set()
        for usage in entry['sprites']:
            count=usage['frames'];vertical=usage['vertical_frames']
            if count<=1 or (count,vertical) in formats:continue
            formats.add((count,vertical));extent=rgba.height if vertical else rgba.width
            if extent%count:usage['frame_split']='不能等分，已保留完整图条';continue
            step=extent//count;folder=output/'06_图条逐帧拆分'/safe(usage['name']);folder.mkdir(parents=True,exist_ok=True)
            for index in range(count):
                box=(0,index*step,rgba.width,(index+1)*step) if vertical else (index*step,0,(index+1)*step,rgba.height)
                piece=rgba.crop(box);p=folder/f'{index+1:03d}.png';piece.save(p)
                with Image.open(p) as check:assert check.convert('RGBA').tobytes()==piece.tobytes(),p
                frames.append({'png':p.relative_to(output).as_posix(),'parent':entry['png'],'sprite':usage['name'],'frame':index+1,'box':box,'pixel_verified':True})
        if any(u['direct'] for u in entry['sprites']) or source.stem in LABELS:
            previews.append((name,rgba.copy()))
    # Contact sheet is a separate reference; full-resolution images stay intact.
    cols=3;cell=(300,180);rows=(len(previews)+cols-1)//cols
    sheet=Image.new('RGB',(cols*cell[0],rows*cell[1]),(55,55,55));draw=ImageDraw.Draw(sheet)
    for i,(name,im) in enumerate(previews):
        tile=ImageOps.contain(im,(280,145));x=(i%cols)*cell[0];y=(i//cols)*cell[1]
        sheet.paste(tile,(x+(cell[0]-tile.width)//2,y+(145-tile.height)//2),tile)
        draw.text((x+8,y+151),str(i+1)+' '+Path(name).stem.split('_')[-1][:35],fill='white')
    sheet.save(output/'素材总览.png')
    manifest={'created':datetime.now(timezone(timedelta(hours=8))).isoformat(),'output':str(output),'panel':{'virtual_path':panel[0],'source':str(panel[2]),'layer':panel[1]},'layers':[{'name':n,'path':str(p)} for n,p in files.layers],'active_dlcs':files.dlc,'direct_sprites':sorted(direct),'missing':missing,'dynamic_without_fixed_texture':dynamic,'assets':records,'frames':frames,'source_images':len(records),'split_frame_images':len(frames),'png_count':len(records)+len(frames)+1,'all_pixels_verified':True,'parse_errors':files.parse_errors}
    manifest['mode']='vanilla_with_active_dlc' if vanilla else 'enabled_mods'
    if vanilla:
        assert all(Path(e['source']).resolve().is_relative_to(game.resolve()) for e in records)
        reference=Path('D:/Desktop/APDC 战略海区面板美术素材/素材清单.json')
        if reference.is_file():
            original=json.loads(reference.read_text('utf-8-sig'))
            by_path={e['virtual_path'].lower():e for e in records}
            correspond=[]
            for current in original['assets']:
                native=by_path.get(current['virtual_path'].lower())
                correspond.append({'apdc_png':current['png'],'vanilla_png':native['png'] if native else '',
                                   'virtual_path':current['virtual_path'],'same_pixels':native['rgba_sha256']==current['rgba_sha256'] if native else None})
            with (output/'与APDC版本对应表.csv').open('w',encoding='utf-8-sig',newline='') as handle:
                writer=csv.writer(handle);writer.writerow(['APDC版本PNG','原版PNG','原贴图路径','像素是否相同'])
                for row in correspond:writer.writerow([row['apdc_png'],row['vanilla_png'],row['virtual_path'],'是' if row['same_pixels'] else '否' if row['same_pixels'] is not None else '无原版对应'])
            manifest['apdc_correspondence']={'reference':str(reference),'matched':sum(bool(x['vanilla_png']) for x in correspond),'missing':sum(not x['vanilla_png'] for x in correspond),'same_pixels':sum(x['same_pixels'] is True for x in correspond)}
    (output/'素材清单.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n','utf-8')
    with (output/'素材对应表.csv').open('w',encoding='utf-8-sig',newline='') as handle:
        writer=csv.writer(handle);writer.writerow(['PNG文件','像素尺寸','原贴图路径','来源','GFX名称与帧数'])
        for e in records:writer.writerow([e['png'],f"{e['width']}×{e['height']}",e['virtual_path'],e['layer'],'；'.join(u['name']+' / '+str(u['frames'])+'帧' for u in e['sprites'])])
    version='原版及当前启用DLC，不含任何模组覆盖' if vanilla else '当前实际加载版本'
    text=f'''战略海区面板素材（{version}）

原始贴图{len(records)}张，另附拆帧{len(frames)}张及1张总览图。
所有源贴图按原尺寸转为RGBA PNG，透明度保留，并逐像素核对。
01为背景标题栏和按钮，02为统计图标，03为制海权条，04为海面昼夜天气及战斗图片，05为天气温度和海区修正，06仅为方便查看的拆帧。
修改时以01—05中的完整图条为准；06是同一素材的拆分副本。
主面板：01中的“主面板背景_naval_region_bg.png”；海锚标题栏为“海锚标题栏_naval_region_header.png”。
每张PNG对应的原路径、GFX和帧数见素材对应表.csv，完整来源及哈希见素材清单.json。
海区名称、数字、百分比和“通行权”等为游戏文字，不是独立图片；动态国家旗帜由引擎提供，未重复导出全部国家旗帜。
未修改项目贴图、界面或游戏设置，也未启动游戏。
'''
    (output/'说明.txt').write_text(text,'utf-8-sig')
    report=ROOT/'docs/ui/20261121-naval-region-assets';report.mkdir(parents=True,exist_ok=True)
    (report/('vanilla-export.json' if vanilla else 'export.json')).write_text(json.dumps({k:v for k,v in manifest.items() if k not in ('assets','frames','layers','active_dlcs')},ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'output':str(output),'source_images':len(records),'split_frames':len(frames),'png_count':manifest['png_count'],'pixel_verified':True,'missing':missing},ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path);p.add_argument('--vanilla',action='store_true');a=p.parse_args()
    output=a.output or Path('D:/Desktop/原版 战略海区面板美术素材' if a.vanilla else 'D:/Desktop/APDC 战略海区面板美术素材')
    if a.output is None and output.exists():output=output.with_name(output.name+'_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
    export(output,a.vanilla)
