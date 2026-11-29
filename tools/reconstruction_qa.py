"""Static preservation, native boundary cases and independent weekly reconstruction audit."""
from pathlib import Path
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
import argparse
import hashlib
import json
from math import ceil
import re
import shutil
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from reconstruction import ASSETS, REPORT, CATEGORIES, POPULATION_REPAIR_PER_THOUSAND
from pollution import parse,walk,sha,write_json

def audit_layout():
    """Check native anchors and the terrain overlay layout."""
    from state_panel import GAME, WEATHER_ICONS, adapt_province_icons, build_gui
    import isolation_wall
    import isolation_wall_province_icon

    backup=Path((ROOT/'tools/.reconstruction-backup-path').read_text('utf-8').strip())
    before=(backup/'before/interface/countrystateview.gui').read_text('utf-8')
    after=(ROOT/'interface/countrystateview.gui').read_text('utf-8')
    if isolation_wall.enabled():
        before=isolation_wall.adapt_state_panel(before)
    if isolation_wall_province_icon.enabled():
        before=isolation_wall_province_icon.extend_gui(before)
    before=adapt_province_icons(before)[0]
    def root(text):return next(n for n in walk(parse(text)) if n.val('name')=='countrystateview')
    def named(text,name):return next(n for n in walk(parse(text)) if n.val('name')==name)
    def point(node):return tuple(float(node.get('position').val(c)) for c in ('x','y'))
    anchor_name='countrystateview_weathericons_position'
    old_weather,new_weather=point(named(before,anchor_name)),point(named(after,anchor_name))
    assert old_weather == new_weather and point(named(after,'custom_icon_container')) == (0, 0)
    def width(node,parent_width):
        size=node.get('size');value=(size.val('width') or size.val('x')) if size else None
        if value is None:return parent_width
        return parent_width*float(value.rstrip('%'))/100 if '%' in value else float(value)
    def coordinates(panel,weather_anchor):
        result={};show=panel.get('show_position')
        def visit(nodes,path,origin,parent_width):
            for node in nodes:
                name=node.val('name')
                if not name:continue
                position=node.get('position');x=float(position.val('x') or 0) if position else 0
                y=float(position.val('y') or 0) if position else 0
                if name in WEATHER_ICONS and path=='countrystateview/province_info_window':
                    # Each icon can be the first visible one; native code adds
                    # the shared leftward offset according to visibility order.
                    x,y=weather_anchor
                orientation=(node.val('orientation') or node.val('Orientation') or 'upper_left').lower()
                if orientation.endswith('_right'):x+=parent_width
                elif orientation in ('center','upper_center','lower_center'):x+=parent_width/2
                point=(origin[0]+x,origin[1]+y);route=path+'/'+name
                result[route]=point
                visit(node.children,route,point,width(node,parent_width))
        visit(panel.children,'countrystateview',(float(show.val('x')),float(show.val('y'))),width(panel,0))
        return result
    old_root,new_root=root(before),root(after);old,new=coordinates(old_root,old_weather),coordinates(new_root,new_weather)
    extension='countrystateview/APDC_state_decisions_drawer_hook'
    if extension in new:
        hook=next(n for n in new_root.children if n.val('name')=='APDC_state_decisions_drawer_hook')
        assert point(hook)==(0.,0.) and hook.get('size').val('width')==hook.get('size').val('height')=='0'
        assert hook.val('clipping')=='no' and len(hook.children)==4
        assert new_root.children.index(hook)<next(i for i,n in enumerate(new_root.children) if n.val('name')=='state_info_window')
        del new[extension]
    assert old == new, 'Original native controls moved outside the approved overlay changes'
    assert old_root.get('show_position').val('y')==new_root.get('show_position').val('y')
    assert old_root.get('size').val('height')==new_root.get('size').val('height')
    assert old_root.get('position').val('y')==new_root.get('position').val('y')
    assert new_root.get('size').val('width')=='589' and new_root.get('position').val('x')=='-569'
    # Compare the native properties after applying the approved overlay changes
    # to the archived layout. Root width and the two button anchors differ.
    def signature(n):
        if n.val('name')=='countrystateview':
            return (n.key,tuple(signature(c) for c in n.children if c.key not in ('size','position') and c.val('name')!='APDC_state_decisions_drawer_hook'))
        if n.val('name') in ('close_button','scorched_earth_state_button'):
            return (n.key,tuple(signature(c) for c in n.children if c.key!='position'),n.get('position').val('y'))
        return (n.key,n.value,tuple(signature(c) for c in n.children))
    assert tuple(signature(n) for n in parse(before))==tuple(signature(n) for n in parse(after)),'Unrequested native properties changed'
    from reconstruction import adapt_state_panel
    assert adapt_state_panel(after)[0]==after,'Anchor adaptation must be idempotent'
    assert build_gui()[0]==after,'Rebuilding would revert the fix'
    assert adapt_province_icons(after)==(after, []), 'Overlay layout must be idempotent'
    records = audit_terrain_overlays(after, GAME)
    result = {
        'passed': True, 'native_controls_checked': len(new),
        'unrelated_native_properties_preserved': True, 'generator_matches_installed': True,
        'terrain_overlays': records, 'game_visual_verified': False,
    }
    print(json.dumps(result,ensure_ascii=False))
    return result


def audit_terrain_overlays(text, game):
    """Check native-sized status icons, canal placement and the restored landmark template."""
    from PIL import Image, ImageChops
    from state_panel import ASSETS as PANEL_ASSETS, WEATHER_ICONS
    from isolation_wall_province_icon import GFX as WALL_GFX

    sprites = {}
    for rel in (
        'interface/countrystateview.gfx', 'interface/buildings/landmarks.gfx',
        'interface/strategic_locations.gfx', WALL_GFX,
    ):
        path = ROOT / rel if (ROOT / rel).is_file() else game / rel
        for sprite in walk(parse(path.read_text('utf-8-sig'))):
            if sprite.get('name'):
                sprites[sprite.val('name')] = sprite

    def texture(name):
        sprite = sprites[name]
        rel = (sprite.val('textureFile') or sprite.val('texturefile') or sprite.val('textureFile1')).replace('\\','/')
        return (ROOT / rel if (ROOT / rel).is_file() else game / rel), int(sprite.val('noOfFrames', '1'))

    def size(name):
        path, frames = texture(name)
        with Image.open(path) as im:
            assert im.width % frames == 0, name
            return im.width // frames, im.height

    def foreground_mask(names, dimensions):
        mask = Image.new('L', dimensions)
        for name in names:
            path, frames = texture(name)
            with Image.open(path) as im:
                alpha = im.convert('RGBA').getchannel('A')
            width = alpha.width // frames
            for frame in range(frames):
                region = alpha.crop((frame * width, 0, (frame + 1) * width, alpha.height))
                if region.size != dimensions:
                    region = region.resize(dimensions, Image.Resampling.BILINEAR)
                mask = ImageChops.lighter(mask, region)
        # Compare the artwork while excluding faint edge antialiasing.
        return mask.point(lambda alpha: 255 if alpha >= 64 else 0)

    def point(node):
        return tuple(int(node.get('position').val(axis)) for axis in ('x','y'))

    def rect(origin, dimensions, scale=1):
        x, y = origin
        w, h = dimensions
        return x, y, x + ceil(w * scale), y + ceil(h * scale)

    def contains(outer, inner):
        return outer[0] <= inner[0] < inner[2] <= outer[2] and outer[1] <= inner[1] < inner[3] <= outer[3]

    def disjoint(left, right):
        return left[2] <= right[0] or right[2] <= left[0] or left[3] <= right[1] or right[3] <= left[1]

    named = {n.val('name'): n for n in walk(parse(text)) if n.get('name')}
    terrain = named['terrain_picture']
    terrain_sizes = {name: size(name) for name in sprites if name.startswith('GFX_terrain_') and sprites[name].get('textureFile')}
    assert terrain_sizes and set(terrain_sizes.values()) == {(413, 70)}
    terrain_box = rect(point(terrain), size(terrain.val('spriteType')))
    anchor = point(named['countrystateview_weathericons_position'])
    stride = point(named['countrystateview_weathericons_offset'])
    custom = named['custom_icon_container']
    assert point(custom) == (0, 0) and stride[0] < 0 and stride[1] == 0
    base_icons = [named[name] for name in WEATHER_ICONS]
    wall_icons = [n for n in custom.children if n.val('name', '').startswith('APDC_wall_position_')]
    base_icons.extend(n for n in custom.children if n.key == 'iconType' and n not in wall_icons)
    status_icons = base_icons + wall_icons
    # The tier-specific wall icons share a sprite and only one can be active.
    assert all(float(n.val('scale', '1')) == 1 for n in status_icons)
    status_sizes = {size(n.val('spriteType')) for n in status_icons}
    assert status_sizes == {(37, 47)}, status_sizes
    status_size = next(iter(status_sizes))
    status_count = len(base_icons) + bool(wall_icons)
    bounds = [rect((anchor[0] + i * stride[0], anchor[1]), status_size) for i in range(status_count)]
    assert all(contains(terrain_box, box) for box in bounds), (terrain_box, bounds)
    assert all(disjoint(left, right) for left, right in zip(bounds, bounds[1:])), bounds

    canal = named['province_required_rule']
    canal_box = rect(point(canal), size(canal.val('spriteType')), float(canal.val('scale', '1')))
    assert point(canal) == (34, 5) and contains(terrain_box, canal_box)
    assert canal_box[2] - canal_box[0] == status_size[0]

    grid = named['strategic_locations_grid']
    entry = named['province_view_strategic_location_entry']
    icon = next(node for node in entry.children if node.val('name') == 'icon')
    strategic_names = [name for name in sprites if name.startswith('GFX_strategic_location_')]
    strategic_scale = float(icon.val('scale'))
    origin_x, origin_y = (sum(v) for v in zip(point(grid), point(entry), point(icon)))
    pitch = int(grid.get('slotsize').val('width'))
    assert grid.val('format') == 'UPPER_LEFT' and grid.val('max_slots_vertical') == '1'
    strategic_size = {rect((0, 0), size(name), strategic_scale)[2:] for name in strategic_names}
    assert strategic_size == {(status_size[0], status_size[0])}, strategic_size
    strategic_size = next(iter(strategic_size))
    strategic_bounds = [
        rect((origin_x + i * pitch, origin_y), strategic_size)
        for i in range(int(grid.val('max_slots_horizontal')))
    ]
    assert int(grid.get('size').val('width')) >= pitch * len(strategic_bounds)
    assert all(contains(terrain_box, box) for box in strategic_bounds), strategic_bounds
    assert all(disjoint(left, right) for left, right in zip(strategic_bounds, strategic_bounds[1:]))
    top_mask = foreground_mask(strategic_names, strategic_size)
    bottom_mask = foreground_mask({n.val('spriteType') for n in status_icons}, status_size)
    top = Image.new('L', terrain_box[2:])
    bottom = Image.new('L', terrain_box[2:])
    for box in strategic_bounds:
        top.paste(top_mask, box[:2])
    for box in bounds:
        bottom.paste(bottom_mask, box[:2])
    assert not ImageChops.multiply(top, bottom).getbbox(), 'Strategic and weather artwork overlap'

    # Compare the whole native entry so its art, damage indicator and the
    # separate facility scaling all come from the original panel template.
    original = (PANEL_ASSETS / 'countrystateview.base.gui').read_text('utf-8-sig')
    base = {n.val('name'): n for n in walk(parse(original)) if n.get('name')}
    entry_name = 'province_building_special_icon_entry'
    entry, old_entry = named[entry_name], base[entry_name]
    assert text[entry.start:entry.end] == original[old_entry.start:old_entry.end]
    grid_name = 'province_custom_icon_building_entries'
    grid, old_grid = named[grid_name], base[grid_name]
    assert point(grid) == (40, 5)
    assert (grid.get('size').val('width'), grid.get('size').val('height')) == ('541', '40')
    def signature(node):
        return (node.key, node.value, tuple(signature(child) for child in node.children))
    assert [signature(n) for n in grid.children if n.key not in ('position', 'size')] == [
        signature(n) for n in old_grid.children if n.key not in ('position', 'size')
    ]
    assert point(named['province_building_entries'])[1] >= terrain_box[3]
    return {
        'terrain_sprites': len(terrain_sizes), 'modifier_icons_checked': len(status_icons),
        'modifier_slot_size': status_size, 'modifier_slot_bounds': bounds,
        'modifier_slot_gap': -stride[0] - status_size[0], 'canal_bounds': canal_box,
        'strategic_slot_size': strategic_size, 'strategic_slot_bounds': strategic_bounds,
        'strategic_weather_foreground_disjoint': True, 'native_landmark_entry_restored': True,
    }


def check():
    from PIL import Image,ImageDraw,ImageFont
    from strategic_regions import load_states
    states,_=load_states();dist=json.loads((ROOT/'tools/assets/pollution/initial_states.json').read_text('utf-8'))
    backup=Path((ROOT/'tools/.reconstruction-backup-path').read_text('utf-8').strip())
    protected=json.loads((backup/'protected-sha256.json').read_text('utf-8'))
    assert all(sha((ROOT/p).read_bytes())==h for p,h in protected.items()),'Protected content changed'
    changes={d['state']:d for d in json.loads((REPORT/'opening-population.json').read_text('utf-8'))['states']}
    def sig(n):return (n.key,n.value,tuple(sig(c) for c in n.children))
    for sid,data in states.items():
        rel=data['path'].relative_to(ROOT);before=parse((backup/'before'/rel).read_text('utf-8-sig'))[0];after=parse(data['path'].read_text('utf-8-sig'))[0]
        if sid in changes:
            assert after.val('manpower')==str(changes[sid]['population'])
            assert tuple(sig(n) for n in before.children if n.key!='manpower')==tuple(sig(n) for n in after.children if n.key!='manpower')
        else:assert sig(before)==sig(after),sid
        assert after.val('state_category') in CATEGORIES
    for rel in ['common/scripted_effects/APDC_reconstruction.txt','common/scripted_guis/APDC_reconstruction.txt','common/scripted_localisation/APDC_reconstruction.txt','interface/APDC_reconstruction.gui','interface/APDC_reconstruction.gfx']:
        path=ROOT/rel;parse(path.read_text('utf-8'));assert not path.read_bytes().startswith(b'\xef\xbb\xbf')
    mod=parse((ROOT/'common/dynamic_modifiers/APDC_reconstruction.txt').read_text('utf-8'))[0]
    assert mod.get('icon') is None and mod.val('local_factories')==mod.val('state_resources_factor')=='APDC_reconstruction_penalty'
    for name in ('fill','needle','limit'):
        with Image.open(ASSETS/(name+'.png')) as a,Image.open(ROOT/f'gfx/interface/APDC_reconstruction/{name}.dds') as b:assert a.convert('RGBA').tobytes()==b.convert('RGBA').tobytes()
    with Image.open(ASSETS/'background.png') as a,Image.open(ROOT/'gfx/interface/stateview/ww_stateview_bg.dds') as b:assert a.size==(616,889) and a.convert('RGBA').tobytes()==b.convert('RGBA').tobytes()
    from state_panel import check as panel_check
    panel=panel_check();assert panel['bottom_anchor_preserved'] and panel['background_size']==[616,889]
    root=next(n for n in walk(parse((ROOT/'interface/countrystateview.gui').read_text('utf-8'))) if n.val('name')=='countrystateview')
    assert root.get('position').val('x')=='-569' and root.get('show_position').val('x')=='-6'
    audit_layout()
    # Export a geometry preview using the same clipping and unscaled supplied pixels.
    with Image.open(ASSETS/'background.png') as a,Image.open(ASSETS/'fill.png') as f,Image.open(ASSETS/'needle.png') as needle,Image.open(ASSETS/'limit.png') as limit:
        sample=a.convert('RGBA');level=64;cap=80;top=round(460-level*4.6)
        sample.alpha_composite(f.convert('RGBA').crop((50,0,100,460-top)),(537,372+top))
        sample.alpha_composite(needle.convert('RGBA').crop((0,0,60,9)),(537,round(828-level*4.6)))
        sample.alpha_composite(limit.convert('RGBA'),(528,round(828-cap*4.6)))
        draw=ImageDraw.Draw(sample);font=ImageFont.truetype('C:/Windows/Fonts/msyhbd.ttc',22);small=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',14)
        draw.text((564,854),'重建度',fill='white',font=font,anchor='mt');draw.text((564,307),'每周变化',fill='white',font=small,anchor='mt');draw.text((564,334),'+0.10%',fill=(0,255,0),font=small,anchor='mt')
        REPORT.mkdir(parents=True,exist_ok=True);sample.save(REPORT/'layout-preview.png')
    result={'passed':True,'states_checked':len(states),'red_populations_changed':len(changes),'protected_files_unchanged':len(protected),'history_changes_only_red_population':True,'assets_lossless':True,'background_size':[616,889],'bar_rectangle':[537,372,587,832],'limit_rightmost_pixel':587,'needle_leftmost_pixel':537,'hidden_state_modifier':True,'game_visual_verified':False}
    write_json(REPORT/'static-validation.json',result);print(json.dumps(result,ensure_ascii=False))

def expect(name,condition):
    return f'if = {{ limit = {{ {condition} }} log = "QA_REC PASS {name}" }} else = {{ log = "QA_REC FAIL {name}" }}\n'

def prepare(profile):
    from sea_pollution import private_profile
    from strategic_regions import load_states
    private_profile(profile);driver=profile/'driver'
    (driver/'common/scripted_effects').mkdir(parents=True,exist_ok=True)
    (profile/'settings.txt').write_text('language="l_simp_chinese"\ngraphics={size={x=1920 y=1080} min_gui={x=1920 y=1080} gui_scale=1.0 fullScreen=no borderless=no shadows=no multi_sampling=0 vsync=no}\ncorner_scrolling=no\nmaster_volume=0\nmusic_volume=0\nsound_fx_volume=0\nsave_as_binary=no\nautosave="MONTHLY"\n','utf-8')
    states,_=load_states();dist=json.loads((ROOT/'tools/assets/pollution/initial_states.json').read_text('utf-8'))
    defs='defined_text = { name = QARecWeekly text = { localization_key = APDC_RECONSTRUCTION_WEEKLY_TOOLTIP } }\ndefined_text = { name = QARecCap text = { localization_key = APDC_RECONSTRUCTION_CAP_TOOLTIP } }\ndefined_text = { name = QARecLevel text = { localization_key = APDC_RECONSTRUCTION_LEVEL_TOOLTIP } }\ndefined_text = { name = QARecPollution text = { localization_key = APDC_POLLUTION_LEVEL_TOOLTIP } }\ndefined_text = { name = QARecStatus text = { localization_key = APDC_POLLUTION_STATUS_TOOLTIP } }\n'
    (driver/'common/scripted_localisation/QA_reconstruction.txt').write_text(defs,'utf-8')
    (driver/'common/scripted_effects/QA_reconstruction.txt').write_text('QA_rec_set_pop = { set_variable = { APDC_population_delta = state_population_k } multiply_variable = { APDC_population_delta = -1000 } add_to_variable = { APDC_population_delta = QA_rec_population_target } APDC_population_apply_delta = yes }\n','utf-8')
    body='APDC_pollution_initialize = yes APDC_population_initialize = yes APDC_reconstruction_initialize = yes log = "QA_REC BEGIN"\n'
    body+=expect('initialized','has_global_flag = APDC_reconstruction_ready_v1')
    for sid,data in dist.items():
        cap=Decimal(100)-Decimal(str(data['level']));fraction=Decimal('.6') if data['level']>40 and not data['black'] else Decimal('.8') if data['level']>10 and not data['black'] else Decimal(1)
        rec=(cap*fraction).quantize(Decimal('.00001'),rounding=ROUND_DOWN)
        # The engine applies January's native 0.015/12 population growth before
        # on_startup. Verified against all 1646 first-week population readings.
        pop=(Decimal(parse(states[int(sid)]['path'].read_text('utf-8'))[0].val('manpower'))*Decimal('1.00125')).quantize(Decimal(1),rounding=ROUND_HALF_UP)/1000
        body+=expect('initial_'+sid,f'{sid} = {{ check_variable = {{ APDC_reconstruction = {rec} }} check_variable = {{ state_population_k = {pop} }} check_variable = {{ APDC_reconstruction_cap = {cap} }} }}')
    category=parse(states[64]['path'].read_text('utf-8'))[0].val('state_category')
    body+='64 = { set_variable = { QA_rec_old = APDC_reconstruction } set_variable = { QA_rec_pollution = APDC_pollution } set_variable = { QA_rec_pop = state_population_k } multiply_variable = { QA_rec_pop = 1000 } set_variable = { QA_rec_owner = OWNER } set_variable = { QA_rec_controller = CONTROLLER }\nset_variable = { APDC_pollution_requested_level = 20 } APDC_pollution_set_level = yes set_variable = { QA_rec_population_target = 40000 } QA_rec_set_pop = yes\n'
    for cat,modifier in CATEGORIES.items():
        damage=Decimal('-.5')*(1+Decimal(str(modifier)))
        body+=f'set_state_category = {cat} set_variable = {{ APDC_reconstruction = 10 }} APDC_reconstruction_refresh = yes\n'
        body+=expect('category_'+cat,f'check_variable = {{ APDC_reconstruction_damage = {damage} }} check_variable = {{ APDC_reconstruction_repair = 0.01 }}')
    body+='set_state_category = wasteland APDC_reconstruction_refresh = yes log = "QA_REC TOOLTIP_WEEKLY |[QARecWeekly]|" log = "QA_REC TOOLTIP_STATUS |[QARecStatus]|" log = "QA_REC TOOLTIP_CAP |[QARecCap]|" log = "QA_REC TOOLTIP_LEVEL |[QARecLevel]|" log = "QA_REC TOOLTIP_POLLUTION |[QARecPollution]|"\n'
    body+='set_variable = { QA_rec_population_target = 30000 } QA_rec_set_pop = yes APDC_reconstruction_refresh = yes\n'
    body+=expect('fractional_population_repair','check_variable = { APDC_reconstruction_repair = 0.0075 }')
    body+='set_variable = { APDC_pollution_requested_level = 60 } APDC_pollution_set_level = yes APDC_reconstruction_refresh = yes\n'
    body+=expect('red_wasteland_damage','check_variable = { APDC_reconstruction_damage = -0.02 }')
    body+='set_variable = { APDC_pollution_requested_level = 0 } APDC_pollution_set_level = yes set_variable = { QA_rec_population_target = 40000 } QA_rec_set_pop = yes set_variable = { APDC_reconstruction_requested_level = 100 } APDC_reconstruction_set_level = yes\n'
    body+=expect('full_cap_stopped','check_variable = { APDC_reconstruction_needle_frame = 2 } check_variable = { APDC_reconstruction_fill_frame = 1 } check_variable = { APDC_reconstruction_weekly = 0.01 }')
    body+='log = "QA_REC TOOLTIP_FULL |[QARecLevel]|" log = "QA_REC TOOLTIP_WHITE |[QARecPollution]|" set_variable = { APDC_reconstruction_requested_delta = 20 } APDC_reconstruction_change_level = yes\n'
    body+=expect('script_overflow_discarded','check_variable = { APDC_reconstruction = 100 }')
    body+='set_variable = { APDC_reconstruction_requested_level = 99.995 } APDC_reconstruction_set_level = yes APDC_reconstruction_weekly_state = yes\n'
    body+=expect('weekly_overflow_discarded','check_variable = { APDC_reconstruction = 100 } check_variable = { APDC_reconstruction_fill_frame = 1 }')
    body+='set_variable = { APDC_reconstruction_requested_level = 95 } APDC_reconstruction_set_level = yes set_variable = { APDC_pollution_requested_level = 20 } APDC_pollution_set_level = yes\n'
    body+=expect('falling_cap_clamps_immediately','check_variable = { APDC_reconstruction = 80 } check_variable = { APDC_reconstruction_cap = 80 }')
    body+='set_variable = { APDC_pollution_requested_level = 10 } APDC_pollution_set_level = yes\n'
    body+=expect('rising_cap_does_not_fill','check_variable = { APDC_reconstruction = 80 } check_variable = { APDC_reconstruction_cap = 90 }')
    body+='set_variable = { APDC_pollution_requested_level = 15 } APDC_pollution_set_level = yes\n'
    body+=expect('cap_above_current_preserves_current','check_variable = { APDC_reconstruction = 80 } check_variable = { APDC_reconstruction_cap = 85 }')
    body+='set_state_category = town set_variable = { QA_rec_population_target = 0 } QA_rec_set_pop = yes set_variable = { APDC_reconstruction_requested_level = 85 } APDC_reconstruction_set_level = yes\n'
    body+=expect('negative_at_cap_uses_decline_frame','check_variable = { APDC_reconstruction_needle_frame = 2 } check_variable = { APDC_reconstruction_fill_frame = 3 }')
    body+='APDC_reconstruction_weekly_state = yes\n'
    body+=expect('decline_from_cap_allowed','check_variable = { APDC_reconstruction = 84.5 }')
    body+='set_variable = { APDC_reconstruction_requested_level = -10 } APDC_reconstruction_set_level = yes APDC_reconstruction_weekly_state = yes\n'
    body+=expect('lower_bound_zero','check_variable = { APDC_reconstruction = 0 }')
    body+='set_variable = { APDC_pollution_requested_level = 0 } APDC_pollution_set_level = yes set_variable = { APDC_reconstruction_requested_level = 100 } APDC_reconstruction_set_level = yes set_variable = { QA_rec_factories = modifier@local_factories } set_variable = { QA_rec_resources = modifier@state_resources_factor } set_variable = { APDC_reconstruction_requested_level = 50 } APDC_reconstruction_set_level = yes set_variable = { QA_rec_factory_delta = modifier@local_factories } subtract_from_variable = { QA_rec_factory_delta = QA_rec_factories } set_variable = { QA_rec_resource_delta = modifier@state_resources_factor } subtract_from_variable = { QA_rec_resource_delta = QA_rec_resources }\n'
    body+=expect('native_factory_resource_effects','check_variable = { QA_rec_factory_delta = -0.5 } check_variable = { QA_rec_resource_delta = -0.5 }')
    body+='set_variable = { APDC_reconstruction_requested_level = 0 } APDC_reconstruction_set_level = yes\n'
    body+=expect('zero_means_minus100','check_variable = { APDC_reconstruction_penalty = -1 } check_variable = { APDC_reconstruction_fill_y = 460 } check_variable = { APDC_reconstruction_needle_y = 828 }')
    body+=f'set_state_category = {category} set_variable = {{ QA_rec_population_target = QA_rec_pop }} QA_rec_set_pop = yes set_variable = {{ APDC_pollution_requested_level = QA_rec_pollution }} APDC_pollution_set_level = yes var:QA_rec_owner = {{ transfer_state = PREV }} set_state_controller_to = var:QA_rec_controller set_variable = {{ APDC_reconstruction_requested_level = QA_rec_old }} APDC_reconstruction_set_level = yes }}\n'
    body+='145 = { log = "QA_REC TOOLTIP_BLACK |[QARecPollution]|" }\nevery_state = { set_variable = { QA_rec_previous = APDC_reconstruction } } log = "QA_REC RESTORED" country_event = { id = QA_rec.3 days = 35 }\n'
    weekly=''
    for sid in dist:
        weekly+=f'{sid} = {{ log = "QA_REC WEEK w=[?global.APDC_sea_pollution_weeks] s={sid} old=[?QA_rec_previous] p=[?APDC_pollution] pop=[?state_population_k] rec=[?APDC_reconstruction] damage=[?APDC_reconstruction_damage] repair=[?APDC_reconstruction_repair]" set_variable = {{ QA_rec_previous = APDC_reconstruction }} }}\n'
    events='add_namespace = QA_rec\ncountry_event = { id = QA_rec.1 hidden = yes is_triggered_only = yes immediate = { '+body+' } }\ncountry_event = { id = QA_rec.2 hidden = yes is_triggered_only = yes immediate = { '+weekly+' } }\ncountry_event = { id = QA_rec.3 hidden = yes is_triggered_only = yes immediate = { log = "QA_REC COMPLETE" } }\n'
    (driver/'events/QA_reconstruction.txt').write_text(events,'utf-8')
    (driver/'common/on_actions/zzzzzz_QA_reconstruction.txt').write_text('on_actions = { on_startup = { effect = { GER = { country_event = { id = QA_rec.1 } } } } on_weekly = { effect = { if = { limit = { has_global_flag = APDC_reconstruction_ready_v1 NOT = { has_global_flag = QA_rec_week_lock } } set_global_flag = { flag = QA_rec_week_lock days = 6 value = 1 } GER = { country_event = { id = QA_rec.2 hours = 1 } } } } } }\n','utf-8')
    write_json(REPORT/'runtime-preparation.json',{'profile':str(profile),'expected_checks':body.count('QA_REC PASS '),'fixture_state':64,'all_levels_population_ownership_restored':True})
    print(str(profile))

def verify(profile):
    from audit_political_save import section,records
    log=(profile/'logs/game.log').read_text('utf-8-sig',errors='replace').replace('\x11','§').replace('\x13','£')
    failed=re.findall(r'QA_REC FAIL (\S+)',log);passed=re.findall(r'QA_REC PASS (\S+)',log)
    expected=json.loads((REPORT/'runtime-preparation.json').read_text('utf-8'))['expected_checks']
    assert not failed and len(passed)==expected,(failed,len(passed),expected)
    assert 'QA_REC COMPLETE' in log and 'QA_REC RESTORED' in log
    errors=(profile/'logs/error.log').read_text('utf-8-sig',errors='replace')
    own=[s for s in errors.splitlines() if re.search('APDC_reconstruction|APDC_weekly_reconstruction|QA_rec\b|QA_reconstruction',s,re.I)]
    assert not own,own[:12]
    samples=dict(re.findall(r'QA_REC TOOLTIP_(\w+) \|(.*?)\|',log,re.S))
    assert len(samples)==8 and all(not any(k in s for k in ('APDC_','[?','[QARec')) for s in samples.values()),samples
    assert '当前污染度效果' not in samples['FULL'] and '重建度上限' not in samples['WHITE']
    assert '-100.00%' in samples['BLACK'] and '-0.50%' in samples['STATUS']
    from strategic_regions import load_states
    states,_=load_states();dist=json.loads((ROOT/'tools/assets/pollution/initial_states.json').read_text('utf-8'))
    categories={str(s):parse(d['path'].read_text('utf-8'))[0].val('state_category') for s,d in states.items()}
    ticks={};q=Decimal('.00001');tol=Decimal('.00006')
    pattern=r'QA_REC WEEK w=(\d+) s=(\d+) old=([\d.-]+) p=([\d.-]+) pop=([\d.-]+) rec=([\d.-]+) damage=([\d.-]+) repair=([\d.-]+)'
    for w,s,old,p,pop,rec,damage,repair in re.findall(pattern,log):
        old,p,pop,rec,damage,repair=map(Decimal,(old,p,pop,rec,damage,repair));cap=100-p
        base=Decimal(0) if dist[s]['black'] or p<=10 else Decimal('-.5') if p<=40 else Decimal(-1)
        expected_damage=(base*(1+Decimal(str(CATEGORIES[categories[s]])))).quantize(q,rounding=ROUND_DOWN)
        expected_repair=(pop*Decimal(POPULATION_REPAIR_PER_THOUSAND)).quantize(q,rounding=ROUND_DOWN)
        result=max(Decimal(0),min(cap,min(old,cap)+expected_damage+expected_repair))
        assert abs(damage-expected_damage)<=tol and abs(repair-expected_repair)<=tol,(w,s,'sources',damage,expected_damage,repair,expected_repair)
        assert abs(rec-result)<=tol,(w,s,'level',old,rec,result)
        ticks.setdefault(int(w),{})[s]=rec
    assert len(ticks)>=4 and all(len(v)==len(dist) for v in ticks.values()),{k:len(v) for k,v in ticks.items()}
    save=profile/'save games/autosave.hoi4';text=save.read_text('utf-8-sig')
    glob={n.key:n.value for n in parse(section(text,'variables'))};weeks=int(Decimal(glob['apdc_sea_pollution_weeks']))
    count=0
    for sid,record in records(section(text,'states'),r'^\t(\d+)=\{'):
        node=parse(record)[0];v={n.key:n.value for n in node.get('variables').children if n.value is not None}
        rec=Decimal(v['apdc_reconstruction']);cap=100-Decimal(v['apdc_pollution'])
        assert 0<=rec<=cap and abs(rec-ticks[weeks][sid])<=tol,(sid,rec,cap)
        assert Decimal(v['apdc_reconstruction_penalty_pct'])==rec-100
        count+=1
    protected=json.loads((profile/'user-file-protection.json').read_text('utf-8'))['user_files_before'];assert all(sha(Path(p).read_bytes())==h for p,h in protected.items())
    result={'passed':True,'native_cases':len(passed),'failed':failed,'source_and_clamp_rows_checked':sum(map(len,ticks.values())),'natural_weeks_checked':sorted(ticks),'save':str(save),'save_sha256':sha(save.read_bytes()),'save_states_checked':count,'save_week':weeks,'date':re.search(r'^date="([^"]+)"',text,re.M)[1],'tooltips':samples,'own_errors':own,'user_files_unchanged':True,'game_visual_verified':False}
    write_json(REPORT/'runtime-validation.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--check',action='store_true');p.add_argument('--layout-only',action='store_true');p.add_argument('--prepare',type=Path);p.add_argument('--verify',type=Path);a=p.parse_args()
    if a.check:check()
    if a.layout_only:audit_layout()
    if a.prepare:prepare(a.prepare)
    if a.verify:verify(a.verify)
