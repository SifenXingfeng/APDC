"""Maintain the approved head-of-state display; default is read-only validation."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import sys
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_political_setup as source
from import_political_setup import ROOT, PARTIES, parse, walk, patches, native_leader_tooltip

BACKUP = ROOT.parent / '.codex_backups/APDC/20261111-ui-final-adjustments'
REPORT = ROOT / 'docs/country-setup/20261111-ui-final-adjustments'
ENTRIES = ROOT / 'docs/country-setup/20261111/ceremonial-display.json'
REMOVED = ('interface/subideology.gui',
           'common/scripted_guis/subideology_scripted_gui.txt',
           'common/scripted_localisation/APDC_2060_subideologies.txt')
# Paths identify the native widget's parent, not a globally repeated child name.
VIEWS = (
    ('politics', 'player_context', 'interface/countrypoliticsview.gui',
     ('countrypoliticsview',), 'leader', 1, ('countrypoliticsview',), 'leader_name', (18, 262), 155),
    ('diplomacy', 'diplomacy_target_context', 'interface/countrydiplomacyview.gui',
     ('countrydiplomacyview', 'country_info', 'diplomacy_tab_top'), 'leader_portrait', .74,
     ('countrydiplomacyview', 'country_info'), 'leader_name', (245, 43), 173),

)


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Writer:
    def __init__(self):
        self.path = BACKUP / 'file-manifest.json'
        self.manifest = json.loads(self.path.read_text('utf8'))

    def record(self, rel):
        if rel in self.manifest:
            return
        path = ROOT / rel
        item = {'existed': path.exists()}
        if path.exists():
            raw = path.read_bytes()
            dest = BACKUP / 'files' / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
            item['before'] = sha(raw)
        self.manifest[rel] = item

    def save(self):
        self.path.write_text(json.dumps(self.manifest, ensure_ascii=False, indent=2), 'utf8')

    def write(self, rel, data, bom=False):
        rel = Path(rel).as_posix()
        if isinstance(data, str):
            data = data.encode('utf-8-sig' if bom else 'utf8')
        self.record(rel)
        dest = ROOT / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        self.manifest[rel]['after'] = sha(data)
        self.save()

    def json(self, rel, data):
        self.write(rel, json.dumps(data, ensure_ascii=False, indent=2) + '\n')

    def remove(self, rel):
        self.record(rel)
        path = ROOT / rel
        if path.exists():
            path.unlink()
        self.manifest[rel]['after'] = None
        self.save()


def container(nodes, names):
    current = nodes
    for name in names:
        node = next(n for n in current if n.children and n.val('name') == name)
        current = node.children
    return node


def condition(entry):
    # History has no parliament variables in the frontend. Absence means the
    # documented initial regime/first rotating monarch, never another country.
    result = ('tag = ' + entry['tag'] + ' OR = { NOT = { has_variable = apdc_parl_regime } '
              'check_variable = { apdc_parl_regime = ' + str(entry['regime']) + ' } }')
    if entry['tag'] == 'MAL':
        index = str(entry['index'])
        result += (' OR = { NOT = { has_variable = APDC_ceremonial_index } '
                   'check_variable = { APDC_ceremonial_index = 1 } }' if index == '1' else
                   ' check_variable = { APDC_ceremonial_index = ' + index + ' }')
    return result


def clear_black_zone_names(writer):
    keys = {'ZZZ' + suffix for suffix in ('', '_DEF', '_ADJ')}
    for group in list(PARTIES.values()) + ['democratic', 'neutrality']:
        keys.update('ZZZ_' + group + suffix for suffix in ('', '_DEF', '_ADJ'))
    changed = []
    for path in (ROOT / 'localisation').rglob('*.yml'):
        text = path.read_text('utf-8-sig')
        result = re.sub(r'(?m)^([ \t]*)([^\s:]+):(?:-?\d+)?[ \t]*"[^\n]*"[ \t]*$',
                        lambda m: m[1] + m[2] + ':0 ""' if m[2] in keys else m[0], text)
        if text != result:
            rel = path.relative_to(ROOT).as_posix()
            writer.write(rel, result, bom=True)
            changed.append(rel)
    # Explicit base and ideology variants also cover languages with no old key.
    for language in ('simp_chinese', 'english', 'french', 'german', 'spanish',
                     'braz_por', 'polish', 'russian', 'japanese', 'korean'):
        writer.write('localisation/replace/zzzzzzz_APDC_black_zone_l_' + language + '.yml',
                     'l_' + language + ':\n' + ''.join(' ' + k + ':0 ""\n' for k in sorted(keys)), bom=True)
    return changed


def install(writer, entries=None):
    entries = entries or json.loads(ENTRIES.read_text('utf8'))
    for rel in REMOVED:
        writer.remove(rel)
    gui = 'guiTypes = {\n'
    scripted = 'scripted_gui = {\n'
    for view, context, rel, portrait_path, portrait_name, scale, name_path, name, name_pos, width in VIEWS:
        text = (ROOT / rel).read_text('utf8')
        # Rebuild only our hooks. Original native widgets and engine names stay.
        old_hooks = [n for n in walk(parse(text)) if n.key.lower() == 'containerwindowtype'
                     and (n.val('name') or '').startswith('APDC_head_of_state_')]
        # This file may contain hooks for more than one view. Remove this view's only.
        ids = {'APDC_head_of_state_' + view + '_hook', 'APDC_head_of_state_' + view + '_name_hook'}
        text = patches(text, [(n.start, n.end, '') for n in old_hooks if n.val('name') in ids])
        root = parse(text)[0].children
        parent = container(root, portrait_path)
        portrait = next(n for n in parent.children if n.val('name') == portrait_name)
        position = portrait.get('position')
        portrait_hook = 'APDC_head_of_state_' + view + '_hook'
        hook = '\ncontainerWindowType = { name = "' + portrait_hook + '" ' + text[position.start:position.end] + ' size = { width = 156 height = 210 } clipping = no }\n'
        text = text[:portrait.end] + hook + text[portrait.end:]
        root = parse(text)[0].children
        name_parent = container(root, name_path)
        native = next(n for n in name_parent.children if n.val('name') == name)
        fragment = text[native.start:native.end]
        label = fragment
        label = re.sub(r'name\s*=\s*"' + re.escape(name) + '"', 'name = "APDC_displayed_head_name"', label, count=1)
        label = re.sub(r'position\s*=\s*\{[^}]*\}', 'position = { x = 0 y = 0 }', label, count=1)
        if re.search(r'\btext\s*=', label):
            label = re.sub(r'\btext\s*=\s*"[^"]*"', 'text = "[APDCDisplayedHeadOfStateName]"', label, count=1)
        else:
            label = label[:-1] + ' text = "[APDCDisplayedHeadOfStateName]"\n}'
        # Preserve the engine-required widget while preventing the premier's
        # native name from overlapping our conditional display name.
        hidden = re.sub(r'position\s*=\s*\{[^}]*\}', 'position = { x = -10000 y = -10000 }', fragment, count=1)
        name_hook = 'APDC_head_of_state_' + view + '_name_hook'
        addition = '\ncontainerWindowType = { name = "' + name_hook + '" position = { x = ' + str(name_pos[0]) + ' y = ' + str(name_pos[1]) + ' } size = { width = ' + str(width) + ' height = 36 } clipping = no }\n'
        writer.write(rel, text[:native.start] + hidden + addition + text[native.end:])
        window = 'APDC_head_name_' + view
        gui += 'containerWindowType = { name = "' + window + '" position = { x = 0 y = 0 } size = { width = ' + str(width) + ' height = 36 }\n' + label + '\n}\n'
        scripted += window + ' = { context_type = ' + context + ' window_name = "' + window + '" parent_window_name = "' + name_hook + '" visible = { always = yes } }\n'
        for entry in entries:
            window = 'APDC_ceremonial_' + entry['tag'] + '_' + str(entry['index']) + '_' + view
            group = 'conservatism' if entry['tag'] == 'SWI' else 'dictatorship'
            rotation = ' rotation = -0.04' if view == 'bookmark' else ''
            gui += 'containerWindowType = { name = "' + window + '" position = { x = 0 y = 0 } size = { width = 156 height = 210 } clipping = no\n'
            gui += 'iconType = { name = "background" position = { x = 0 y = 0 } spriteType = "GFX_leader_unknown" scale = ' + str(scale) + rotation + ' alwaystransparent = yes }\n'
            gui += 'iconType = { name = "ceremonial_portrait" position = { x = 0 y = 0 } spriteType = "' + entry['portrait'] + '" scale = ' + str(scale) + rotation + '\nbound_tooltip = { ' + native_leader_tooltip(entry['character'], group) + ' } }\n}\n'
            scripted += window + ' = { context_type = ' + context + ' window_name = "' + window + '" parent_window_name = "' + portrait_hook + '" visible = { ' + condition(entry) + ' } }\n'
    writer.write('interface/APDC_head_of_state_display.gui', gui + '}\n')
    writer.write('common/scripted_guis/APDC_head_of_state_display.txt', scripted + '}\n')
    loc = 'defined_text = { name = APDCDisplayedHeadOfStateName\n'
    for entry in entries:
        loc += 'text = { trigger = { ' + condition(entry) + ' } localization_key = ' + entry['name_key'] + ' }\n'
    loc += 'text = { localization_key = APDC_NATIVE_HEAD_NAME }\n}\n'
    writer.write('common/scripted_localisation/APDC_head_of_state_display.txt', loc)
    for language in ('simp_chinese', 'english', 'french', 'german', 'spanish', 'braz_por', 'polish', 'russian', 'japanese', 'korean'):
        writer.write('localisation/replace/zzzzzzz_APDC_head_display_l_' + language + '.yml',
                     'l_' + language + ':\n APDC_NATIVE_HEAD_NAME:0 "[THIS.GetLeader]"\n', bom=True)
    apply_adjustments(writer)
    clear_black_zone_names(writer)


CREDIT = re.compile(r'[（(]\s*(?:by|ｂｙ)[^）)]*[）)]', re.I)
BLACK_CHARACTER = 'ZZZ_APDC_doc_37e3cbeaf737'
BLACK_CHARACTER_FILE = 'common/characters/APDC_country_document_setup.txt'


def canonical(nodes, skip_black_portraits=False):
    return [(n.key,n.op,n.value,canonical(
        [c for c in n.children if not (skip_black_portraits and n.key==BLACK_CHARACTER and c.key=='portraits')],
        skip_black_portraits)) for n in nodes]


def remove_frontend(writer):
    """User withdrew frontend ceremonial display; remove only our additions."""
    identities={e['character'] for e in json.loads(ENTRIES.read_text('utf8'))}
    removed=[];metadata=[]
    for path in (ROOT/'common/bookmarks').glob('*.txt'):
        text=path.read_text('utf8');edits=[]
        for bookmark in (n for n in walk(parse(text)) if n.key=='bookmark'):
            for entry in bookmark.children:
                override=entry.get('override_leader_portrait')
                if not override or override.value not in identities:continue
                removed.append(entry.key)
                if {n.key for n in entry.children} <= {'minor','available','override_leader_portrait'}:
                    edits.append((entry.start,entry.end,''));metadata.append(entry.key)
                else:edits.append((override.start,override.end,''))
        if edits:
            updated=patches(text,edits)
            original=ROOT.parent/'.codex_backups/APDC/20261111-head-of-state-ui-fix/files'/path.relative_to(ROOT)
            if original.exists() and canonical(parse(updated))==canonical(parse(original.read_text('utf8'))):
                writer.write(path.relative_to(ROOT),original.read_bytes())
            else:writer.write(path.relative_to(ROOT),updated)
    writer.json(REPORT.relative_to(ROOT)/'frontend-removal.json',
                {'removed_overrides':removed,'removed_metadata_entries':metadata,'frontend_override_enabled':False})


def restore_black_portrait(writer):
    donor=next(n for n in walk(parse((ROOT/'common/characters/ZZZ.txt').read_text('utf8'))) if n.key=='ZZZ_Nothing')
    sprite=donor.get('portraits').get('civilian').val('large')
    path=ROOT/BLACK_CHARACTER_FILE;text=path.read_text('utf8')
    character=next(n for n in walk(parse(text)) if n.key==BLACK_CHARACTER)
    portraits=character.get('portraits');civilian=portraits.get('civilian') if portraits else None
    large=civilian.get('large') if civilian else None
    if large:text=patches(text,[(large.value_start,large.value_end,sprite)])
    elif not portraits:
        text=text[:character.end-1]+'\n        portraits = { civilian = { large = '+sprite+' } }\n    '+text[character.end-1:]
    else:raise ValueError('Unexpected existing black-zone portrait layout; preserve other portrait roles')
    writer.write(BLACK_CHARACTER_FILE,text)
    writer.json(REPORT.relative_to(ROOT)/'black-zone-portrait.json',
                {'character':BLACK_CHARACTER,'sprite':sprite,'donor':'ZZZ_Nothing',
                 'original_asset':'gfx/leaders/ZZZ/ZZZ_Nothing.dds','name_and_leader_roles_unchanged':True})


def strip_subtype_credits(writer):
    groups,_,_=source.read_sources()
    keys={e['id']+'_desc' for es in groups.values() for e in es}
    changes=[]
    for path in (ROOT/'localisation').rglob('*.yml'):
        text=path.read_text('utf-8-sig')
        def replace(match):
            if match[2] not in keys:return match[0]
            cleaned,count=CREDIT.subn('',match[0])
            if count:changes.append({'file':path.relative_to(ROOT).as_posix(),'key':match[2],'credits_removed':count})
            return cleaned
        updated=re.sub(r'(?m)^([ \t]*)([^\s:]+):[^\n]*$',replace,text)
        if updated!=text:writer.write(path.relative_to(ROOT),updated,bom=True)
    writer.json(REPORT.relative_to(ROOT)/'subtype-credit-removal.json',{'subtypes_checked':len(keys),'changes':changes})


def economic_target():
    return tuple(source.corrections()['politics_economic_icon']['display_size'])


def resize_economic_icons(writer):
    path=ROOT/'interface/APDC_economic_system.gui';text=path.read_text('utf8');edits=[];report=[]
    target=economic_target()
    for n in walk(parse(text)):
        if n.key.lower()!='buttontype' or not n.val('name','').startswith('APDC_economic_system_'):continue
        key=n.val('name').removeprefix('APDC_economic_system_')
        raw=Image.open(ROOT/('gfx/interface/APDC/economic_systems/'+key+'.png')).size
        scale=target[0]/raw[0]
        assert abs(raw[1]*scale-target[1])<1e-9
        fragment=text[n.start:n.end]
        for field,value in [('scale',format(scale,'.10g')),('centerposition','no')]:
            if re.search(r'\b'+field+r'\s*=',fragment):fragment=re.sub(r'\b'+field+r'\s*=\s*[^\s}]+',field+' = '+value,fragment)
            else:fragment=fragment[:-1]+'\n'+field+' = '+value+'\n}'
        edits.append((n.start,n.end,fragment))
        report.append({'key':key,'raw_size':raw,'scale':scale,'display_size':target,'button_position':[float(n.get('position').val(k)) for k in ('x','y')]})
    writer.write(path.relative_to(ROOT),patches(text,edits))
    writer.json(REPORT.relative_to(ROOT)/'economic-icon-size.json',
                {'target_display_size':target,'anchor_position':[228,493],'absolute_top_left':[233,498],
                 'anchor_and_button_positions_unchanged':True,'icons':report})


def apply_adjustments(writer):
    remove_frontend(writer)
    restore_black_portrait(writer)
    strip_subtype_credits(writer)
    resize_economic_icons(writer)


def check():
    entries = json.loads(ENTRIES.read_text('utf8'))
    problems = []; checks = []
    def test(label, ok):
        (checks if ok else problems).append(label)
    for rel in REMOVED:
        test('unrequested_subtype_panel_removed:' + rel, not (ROOT / rel).exists())
    widgets = {n.val('name'): n for n in parse((ROOT / 'interface/APDC_head_of_state_display.gui').read_text('utf8'))[0].children}
    scripted = {n.key: n for n in parse((ROOT / 'common/scripted_guis/APDC_head_of_state_display.txt').read_text('utf8'))[0].children}
    for view, context, rel, pp, portrait, scale, np, name, pos, width in VIEWS:
        nodes = parse((ROOT / rel).read_text('utf8'))[0].children
        for role in ('hook', 'name_hook'):
            test(view + ':' + role, sum(n.val('name') == 'APDC_head_of_state_' + view + '_' + role for n in walk(nodes)) == 1)
        native = next(n for n in container(nodes, np).children if n.val('name') == name)
        test(view + ':native_name_retained_hidden', native.get('position').val('x') == '-10000')
        label = scripted['APDC_head_name_' + view]
        test(view + ':name_context', label.val('context_type') == context)
        test(view + ':name_dynamic', any(n.val('text') == '[APDCDisplayedHeadOfStateName]' for n in widgets['APDC_head_name_' + view].children))
        for entry in entries:
            ident = 'APDC_ceremonial_' + entry['tag'] + '_' + str(entry['index']) + '_' + view
            test(ident + ':target_context', scripted[ident].val('context_type') == context)
            node = widgets[ident]
            icon = next(n for n in node.children if n.val('name') == 'ceremonial_portrait')
            test(ident + ':exact_portrait', icon.val('spriteType') == entry['portrait'] and float(icon.val('scale')) == scale)
            tooltip = icon.get('bound_tooltip')
            test(ident + ':native_tooltip', tooltip.val('localization_key') == 'COUNTRY_SELECTION_CHARACTER_DESC' and tooltip.val('NAME') == entry['name_key'])
    identities={e['character'] for e in entries}
    test('all_frontend_ceremonial_overrides_removed',not any(n.key=='override_leader_portrait' and n.value in identities for path in (ROOT/'common/bookmarks').glob('*.txt') for n in walk(parse(path.read_text('utf8')))))
    front = (ROOT/'interface/frontendgamesetupview.gui').read_bytes()
    test('frontend_native_widgets_preserved', front==(BACKUP/'files/interface/frontendgamesetupview.gui').read_bytes())
    for path in (ROOT / 'localisation/replace').glob('zzzzzzz_APDC_black_zone_l_*.yml'):
        test(path.name + ':all_names_empty', all(not value for value in re.findall(r':0 "([^"]*)"', path.read_text('utf-8-sig'))))
    protected = json.loads((BACKUP / 'protected-before.json').read_text('utf8'))
    changed = [rel for rel, digest in protected.items() if sha((ROOT / rel).read_bytes()) != digest]
    unexplained=[]
    for rel in changed:
        allowed=rel==BLACK_CHARACTER_FILE and canonical(parse((BACKUP/'files'/rel).read_text('utf8')),True)==canonical(parse((ROOT/rel).read_text('utf8')),True)
        if not allowed:unexplained.append(rel)
    test('protected_content_unchanged_except_black_portrait',not unexplained)
    black=next(n for n in walk(parse((ROOT/BLACK_CHARACTER_FILE).read_text('utf8'))) if n.key==BLACK_CHARACTER)
    test('black_zone_uses_original_portrait',black.get('portraits').get('civilian').val('large')=='GFX_Portrait_ZZZ')
    groups,_,_=source.read_sources();keys={e['id']+'_desc' for es in groups.values() for e in es}
    credits=[]
    for path in (ROOT/'localisation').rglob('*.yml'):
        for line in path.read_text('utf-8-sig').splitlines():
            match=re.match(r'\s*([^\s:]+):',line)
            if match and match[1] in keys and CREDIT.search(line):credits.append((path.name,match[1]))
    test('all_81_subtype_descriptions_have_no_by_credit',not credits)
    economic=(ROOT/'interface/APDC_economic_system.gui').read_text('utf8')
    original=(BACKUP/'files/interface/APDC_economic_system.gui').read_text('utf8')
    original_buttons={n.val('name'):n for n in walk(parse(original)) if n.key.lower()=='buttontype'}
    for button in (n for n in walk(parse(economic)) if n.key.lower()=='buttontype'):
        name=button.val('name');key=name.removeprefix('APDC_economic_system_')
        dimensions=Image.open(ROOT/('gfx/interface/APDC/economic_systems/'+key+'.png')).size
        target=economic_target()
        test(name+':matches_configured_size',all(abs(dimensions[i]*float(button.val('scale','1'))-target[i])<1e-8 for i in (0,1)))
        test(name+':top_left_unchanged',canonical(button.get('position').children)==canonical(original_buttons[name].get('position').children) and button.val('centerposition','no')=='no')
    test('economy_hook_position_unchanged',canonical(parse((ROOT/'interface/countrypoliticsview.gui').read_text('utf8')))==canonical(parse((BACKUP/'files/interface/countrypoliticsview.gui').read_text('utf8'))))
    man = json.loads((BACKUP / 'file-manifest.json').read_text('utf8'))
    for rel in man:
        path = ROOT / rel
        if path.exists() and path.suffix in ('.gui', '.txt', '.gfx') and rel.startswith(('common/', 'interface/')):
            try:
                raw = path.read_bytes(); parse(raw.decode('utf8'))
                test('script:' + rel, not raw.startswith(b'\xef\xbb\xbf'))
            except Exception:
                test('script:' + rel, False)
    result = {'status': 'passed' if not problems else 'failed', 'checks_passed': len(checks), 'problems': problems,
              'views': [v[0] for v in VIEWS], 'frontend_override_targets': 0, 'frontend_mode': 'native_actual_leader', 'display_identities': len(entries), 'protected_files': len(protected),
              'protected_differences': changed, 'unexplained_protected_differences':unexplained, 'interactive_visual_validation': 'not claimed by static checks'}
    REPORT.mkdir(parents=True, exist_ok=True)
    (REPORT / 'static-validation.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), 'utf8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if problems:
        raise SystemExit(1)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--apply-adjustments', action='store_true')
    args = parser.parse_args()
    if args.apply:
        writer = Writer()
        install(writer)
    elif args.apply_adjustments:
        apply_adjustments(Writer())
    check()


if __name__ == '__main__':
    main()
