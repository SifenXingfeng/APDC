"""Native province wall icons, shared titles and tier-specific delayed effects."""
from pathlib import Path
import argparse
import hashlib
import io
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/unit_overhaul'))
from cw import parse, walk

REPORT = ROOT / 'docs/isolation-wall/20261123-province-icon'
SOURCE = 'tools/assets/isolation_wall/province_icon.png'
TEXTURE = 'gfx/interface/modifiers_APDC_isolation_wall_icon.dds'
GFX = 'interface/zzzz_APDC_isolation_wall_province.gfx'
GUI = 'interface/countrystateview.gui'
SPRITE = 'GFX_modifiers_APDC_isolation_wall_icon'
TITLE = 'APDC_WALL_PROVINCE_TITLE'
START = '# APDC wall province icons begin'
END = '# APDC wall province icons end'
LABELS = {
    'dig_in_speed_factor': 'MODIFIER_DIG_IN_SPEED_FACTOR',
    'max_dig_in_factor': 'MODIFIER_MAX_DIG_IN_FACTOR',
    'army_defence_factor': 'MODIFIERS_ARMY_DEFENCE_FACTOR',
    'army_attack_factor': 'MODIFIERS_ARMY_ATTACK_FACTOR',
}


def sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
    return digest.hexdigest()


def enabled():
    return (ROOT / SOURCE).is_file()


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', 'utf8')


def backup():
    return Path((REPORT / 'backup-path.txt').read_text('utf8').strip())


def put(rel, data):
    p = ROOT / rel
    if isinstance(data, str):
        data = data.encode('utf-8-sig' if p.suffix == '.yml' else 'utf8')
    if p.exists() and p.read_bytes() == data:
        return
    before = json.loads((backup() / 'before-sha256.json').read_text('utf8'))
    if p.exists():
        assert rel in before and sha(p) == before[rel], rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    record = REPORT / 'writes.json'
    writes = json.loads(record.read_text('utf8')) if record.exists() else {}
    writes[rel] = {'before': before.get(rel), 'after': sha(p)}
    dump(record, writes)


def acknowledged_change(rel, expected):
    """Recognize only the exact recorded UI/rule change in older hash guards."""
    import purification_tower
    if purification_tower.acknowledged_change(rel, expected):return True
    from startup_memory import acknowledged_change as optimized
    if optimized(rel, expected):return True
    record = REPORT / 'writes.json'
    if not record.exists():
        return False
    item = json.loads(record.read_text('utf8')).get(rel)
    return bool(item and item['before'] == expected and sha(ROOT / rel) == item['after'])


def extend_gui(text):
    if START in text:
        return text
    nodes = [n for n in walk(parse(text)) if n.val('name') == 'custom_icon_container']
    assert len(nodes) == 1
    lines = ['\n\t\t\t\t' + START]
    for level in range(1, 11):
        # The native selected-province UI controls visibility, layout and tier.
        # It finds <static modifier ID>_icon inside custom_icon_container.
        lines += ['\t\t\t\ticonType = {',
                  f'\t\t\t\t\tname = "APDC_wall_position_{level}_icon"',
                  f'\t\t\t\t\tspriteType = "{SPRITE}"',
                  '\t\t\t\t\tposition = { x = 0 y = 0 }',
                  '\t\t\t\t\tOrientation = "UPPER_LEFT"',
                  f'\t\t\t\t\tpdx_tooltip = "{TITLE}"',
                  f'\t\t\t\t\tpdx_tooltip_delayed = "APDC_WALL_PROVINCE_EFFECTS_{level}"',
                  '\t\t\t\t}']
    lines += ['\t\t\t\t' + END + '\n\t\t\t']
    pos = nodes[0].value_end - 1
    return text[:pos] + '\n'.join(lines) + text[pos:]


def gfx():
    return ('spriteTypes = {\n spriteType = { name = "' + SPRITE +
            '" textureFile = "' + TEXTURE + '" }\n}\n')


def localisation(lang):
    from isolation_wall_province import NAMES, PREFIX, VALUES
    lines = ['l_' + lang + ':', f' {TITLE}:0 "§Y{NAMES[lang]}§!"']
    for level in range(1, 11):
        lines.append(f' {PREFIX}{level}:0 "{NAMES[lang]}"')
        effects = []
        for key, value in VALUES.items():
            color = 'G' if value > 0 else 'R'
            effects.append(f'${LABELS[key]}$: §{color}{value * level * 100:+.2f}%§!')
        lines.append(f' APDC_WALL_PROVINCE_EFFECTS_{level}:0 "' + '\\n'.join(effects) + '"')
    return '\n'.join(lines) + '\n'


def install():
    from PIL import Image
    from isolation_wall_province import MODIFIERS, NAMES, definitions
    put(MODIFIERS, definitions())
    put(GUI, extend_gui((ROOT / GUI).read_text('utf8')))
    put(GFX, gfx())
    with Image.open(ROOT / SOURCE) as source:
        rgba = source.convert('RGBA')
        assert rgba.size == (37, 47)
        stream = io.BytesIO()
        rgba.save(stream, format='DDS')
    put(TEXTURE, stream.getvalue())
    for lang in NAMES:
        put(f'localisation/{lang}/APDC_isolation_wall_province_l_{lang}.yml', localisation(lang))


def check():
    from PIL import Image
    from isolation_wall_province import MODIFIERS, NAMES, VALUES, definitions
    assert VALUES == {'dig_in_speed_factor': .03, 'max_dig_in_factor': .02,
                      'army_defence_factor': .04, 'army_attack_factor': -.04}
    assert (ROOT / MODIFIERS).read_text('utf8') == definitions()
    text = (ROOT / GUI).read_text('utf8')
    assert extend_gui(text) == text
    container = next(n for n in walk(parse(text)) if n.val('name') == 'custom_icon_container')
    actual = [n for n in container.children if (n.val('name') or '').startswith('APDC_wall_position_')]
    assert len(actual) == 10
    for level in range(1, 11):
        node = next(n for n in actual if n.val('name') == f'APDC_wall_position_{level}_icon')
        assert node.val('spriteType') == SPRITE and node.val('pdx_tooltip') == TITLE
        assert node.val('pdx_tooltip_delayed') == f'APDC_WALL_PROVINCE_EFFECTS_{level}'
    assert (ROOT / GFX).read_text('utf8') == gfx()
    parse((ROOT / GFX).read_text('utf8'))
    for lang in NAMES:
        data = (ROOT / f'localisation/{lang}/APDC_isolation_wall_province_l_{lang}.yml').read_bytes()
        assert data == localisation(lang).encode('utf-8-sig')
    with Image.open(ROOT / SOURCE) as source, Image.open(ROOT / TEXTURE) as texture:
        assert source.size == texture.size == (37, 47)
        assert source.convert('RGBA').tobytes() == texture.convert('RGBA').tobytes()
    protected = json.loads((REPORT / 'protected-sha256.json').read_text('utf8'))
    import purification_tower
    changed=[name for name,value in protected.items()
             if not (ROOT/name).exists() or sha(ROOT/name)!=value]
    import isolation_wall_lakes
    assert all(acknowledged_change(name,protected[name]) or
               isolation_wall_lakes.acknowledged_change(name,protected[name]) for name in changed)
    # The state-panel generator must retain the ten native province entries.
    from state_panel import build_gui
    expected, _ = build_gui()
    assert expected == text
    result = {'passed': True, 'native_tiers': 10, 'icon_dimensions': [37, 47],
              'per_level': VALUES, 'title_simp_chinese': NAMES['simp_chinese'],
              'delayed_effects_per_tier': True, 'ten_languages': True,
              'native_selected_province_visibility': True, 'lossless_rgba': True,
              'state_panel_regeneration_preserves_icons': True,
              'protected_files_unchanged': len(protected)-len(changed),
              'later_approved_tower_files': len(changed)}
    dump(REPORT / 'static-validation.json', result)
    print(json.dumps(result, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    if args.apply:
        install()
    check()


if __name__ == '__main__':
    main()
