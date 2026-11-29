"""Import native-law artwork and retire options without an approved icon.

Retired idea IDs remain defined for existing scripts and old saves. Only their
selection visibility/eligibility is disabled; their effects are not rewritten.
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import shutil

from common import GAME, ROOT, parse, patches
from law_rules import native_law_files


ASSETS = ROOT / 'tools/assets/native_laws'
LEGACY_TEXTURES = ROOT / 'gfx/interface/APDC/native_laws'
SPRITES = ROOT / 'interface/zzzz_APDC_native_laws.gfx'
ROWS = (
    ('economy', '经济法案', '与世隔绝', 'undisturbed_isolation'),
    ('economy', '经济法案', '孤立主义', 'isolation'),
    ('economy', '经济法案', '民用经济', 'civilian_economy'),
    ('economy', '经济法案', '前期动员', 'low_economic_mobilisation'),
    ('economy', '经济法案', '部分动员', 'partial_economic_mobilisation'),
    ('economy', '经济法案', '战时经济', 'war_economy'),
    ('economy', '经济法案', '总动员', 'tot_economic_mobilisation'),
    ('trade_laws', '贸易法案', '经贸受限', 'uncontrolled_exports'),
    ('trade_laws', '贸易法案', '自由贸易', 'free_trade'),
    ('trade_laws', '贸易法案', '重视出口', 'export_focus'),
    ('trade_laws', '贸易法案', '有限出口', 'limited_exports'),
    ('trade_laws', '贸易法案', '自给自足', 'autarkic_economy_improved'),
    ('trade_laws', '贸易法案', '封闭经济', 'closed_economy'),
    ('mobilization_laws', '征兵法案', '非军事化国家', 'disarmed_nation'),
    ('mobilization_laws', '征兵法案', '志愿兵役制', 'volunteer_only'),
    ('mobilization_laws', '征兵法案', '有限征兵', 'limited_conscription'),
    ('mobilization_laws', '征兵法案', '广泛征兵', 'extensive_conscription'),
    ('mobilization_laws', '征兵法案', '按要求服兵役', 'service_by_requirement'),
    ('mobilization_laws', '征兵法案', '所有成人服兵役', 'all_adults_serve'),
    ('mobilization_laws', '征兵法案', '榨干他们', 'scraping_the_barrel'),
)
KEEP = {row[3] for row in ROWS}


def texture_path(idea_id):
    # Override the original files at their exact virtual filesystem paths.
    # uncontrolled_exports has no original sprite and previously borrowed the
    # economic isolation picture, so it needs its own dedicated image.
    names = {
        'free_trade': 'idea_generic_free_trade',
        'export_focus': 'idea_generic_export_focus',
        'limited_exports': 'idea_generic_limited_exports',
        'closed_economy': 'idea_generic_closed_economy',
        'autarkic_economy_improved': 'idea_autarkic_economy',
    }
    return ROOT / 'gfx/interface/ideas' / (names.get(idea_id, 'idea_' + idea_id) + '.dds')


def picture(idea_id):
    if idea_id == 'uncontrolled_exports':
        return idea_id
    if idea_id == 'autarkic_economy_improved':
        return 'autarkic_economy'
    return None


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def output(path, data, backup):
    if path.exists() and path.read_bytes() == data:
        return
    if path.exists():
        original = backup / 'original' / path.relative_to(ROOT)
        if not original.exists():
            original.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, original)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def import_sources(folder, backup):
    from PIL import Image
    expected = {folder / group / (label + '.png') for _, group, label, _ in ROWS}
    actual = {p for group in {row[1] for row in ROWS}
              for p in (folder / group).rglob('*.png')}
    if expected != actual:
        raise ValueError({'missing': sorted(map(str, expected - actual)),
                          'unmapped': sorted(map(str, actual - expected))})
    manifest = []
    for group, source_group, label, idea_id in ROWS:
        source = folder / source_group / (label + '.png')
        with Image.open(source) as im:
            assert im.size == (64, 64), (source, im.size)
            assert im.mode == 'RGBA', (source, im.mode)
        target = ASSETS / group / (idea_id + '.png')
        output(target, source.read_bytes(), backup)
        manifest.append(dict(group=group, idea=idea_id, label=label,
                             source=str(source), sha256=digest(source),
                             asset=target.relative_to(ROOT).as_posix()))
    output(ASSETS / 'manifest.json',
           (json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode('utf-8'), backup)


def collect():
    result = list(native_law_files())
    found = [idea.key for _, _, groups in result for group in groups
             for idea in group.children if idea.value is None]
    assert len(found) == len(set(found)), 'Duplicate native-law IDs'
    assert KEEP <= set(found), ('Missing retained laws', KEEP - set(found))
    return result


def apply(backup):
    from PIL import Image
    from io import BytesIO
    sprites = ['spriteTypes = {']
    for group, _, _, idea_id in ROWS:
        source = ASSETS / group / (idea_id + '.png')
        with Image.open(source) as im:
            stream = BytesIO()
            im.convert('RGBA').save(stream, format='DDS')
        texture = texture_path(idea_id)
        output(texture, stream.getvalue(), backup)
        if idea_id == 'uncontrolled_exports':
            sprites.extend(('\tspriteType = {',
                            '\t\tname = "GFX_idea_uncontrolled_exports"',
                            '\t\ttexturefile = "' + texture.relative_to(ROOT).as_posix() + '"',
                            '\t}'))
        legacy = LEGACY_TEXTURES / (idea_id + '.dds')
        if legacy.exists():
            # Remove only our obsolete output, after verifying and backing up
            # its exact bytes; never remove the directory or unrelated files.
            assert legacy.resolve().is_relative_to(LEGACY_TEXTURES.resolve())
            assert legacy.read_bytes() == stream.getvalue(), ('Modified legacy file', legacy)
            original = backup / 'original' / legacy.relative_to(ROOT)
            if not original.exists():
                original.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(legacy, original)
            legacy.unlink()
    sprites.append('}')
    output(SPRITES, ('\n'.join(sprites) + '\n').encode('utf-8'), backup)

    for path, text, groups in collect():
        assert path.is_relative_to(ROOT), ('Refusing to change base game', path)
        edits = []
        for group in groups:
            for idea in group.children:
                if idea.value is not None:
                    continue
                fields = ({'picture': picture(idea.key)} if idea.key in KEEP else
                          {'visible': '{ always = no }', 'allowed': '{ always = no }'})
                additions = []
                for key, value in fields.items():
                    current = idea.get(key)
                    if value is None:
                        if current:
                            edits.append((current.start, current.end, ''))
                        continue
                    replacement = key + ' = ' + value
                    if current:
                        if text[current.start:current.end] != replacement:
                            edits.append((current.start, current.end, replacement))
                    else:
                        additions.append('\n\t\t\t' + replacement)
                if additions:
                    edits.append((idea.value_start + 1, idea.value_start + 1,
                                  ''.join(additions) + '\n'))
        output(path, patches(text, edits).encode('utf-8'), backup)


def check():
    from PIL import Image
    manifest = json.loads((ASSETS / 'manifest.json').read_text('utf-8'))
    assert {entry['idea'] for entry in manifest} == KEEP
    sprite_nodes = parse(SPRITES.read_text('utf-8'))[0].children
    sprites = {node.val('name'): node for node in sprite_nodes}
    assert set(sprites) == {'GFX_idea_uncontrolled_exports'}
    assert sprites['GFX_idea_uncontrolled_exports'].val('texturefile') == texture_path('uncontrolled_exports').relative_to(ROOT).as_posix()
    original_sprites = {node.val('name'): node
                        for top in parse((GAME / 'interface/ideas.gfx').read_text('utf-8-sig'))
                        for node in top.children if node.val('name')}
    for entry in manifest:
        source = ROOT / entry['asset']
        assert digest(source) == entry['sha256'], source
        idea_id = entry['idea']
        texture = texture_path(idea_id)
        sprite_name = 'GFX_idea_' + (picture(idea_id) or idea_id)
        sprite = sprites.get(sprite_name) or original_sprites[sprite_name]
        assert sprite.val('texturefile') == texture.relative_to(ROOT).as_posix(), (idea_id, 'Original resource path mismatch')
        with Image.open(source) as png, Image.open(texture) as dds:
            assert png.size == dds.size == (64, 64)
            assert png.convert('RGBA').tobytes() == dds.convert('RGBA').tobytes(), idea_id
    retained, retired = {}, {}
    for _, _, groups in collect():
        for group in groups:
            for idea in group.children:
                if idea.value is not None:
                    continue
                if idea.key in KEEP:
                    assert idea.val('picture') == picture(idea.key), idea.key
                    retained[idea.key] = group.key
                else:
                    for key in ('visible', 'allowed'):
                        node = idea.get(key)
                        assert node and len(node.children) == 1 and node.val('always') == 'no', (idea.key, key)
                    retired[idea.key] = group.key
    return dict(retained_counts=dict(Counter(retained.values())),
                retained=retained, retired=retired, lossless_icons=len(manifest),
                retired_count=len(retired), original_texture_overrides=19,
                native_sprite_paths_checked=len(manifest),
                dedicated_trade_texture='uncontrolled_exports', runtime_tested=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--import-sources', type=Path, help='Explicitly import the three supplied PNG directories')
    parser.add_argument('--apply', action='store_true', help='Generate icons and retire options; default is read-only validation')
    parser.add_argument('--backup', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    if args.import_sources or args.apply:
        stamp = datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%d-%H%M%S')
        backup = args.backup or ROOT.parent / '.codex_backups/APDC' / (stamp + '-native-law-icons')
        backup.mkdir(parents=True, exist_ok=True)
        if args.import_sources:
            import_sources(args.import_sources, backup)
        if args.apply:
            apply(backup)
    report = check()
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
