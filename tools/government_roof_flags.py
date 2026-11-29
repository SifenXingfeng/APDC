"""Compile the government building display and its attached national flag."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re

from PIL import Image

from shared_buildings import GAME, MODEL_DIR, ROOT, block, image_bytes, parse, write_files
from shared_building_catalog import NORMAL_TEXTURE, ROOF_FLAG_SHADER, SPECULAR_TEXTURE


FLAGS = f'{MODEL_DIR}/roof_flags'
BUILDING = 'APDC_government_building'
DISPLAY_ROOT = 'APDC_government_building_display'
FLAG_LOCATOR = 'roof_flag_building_origin'
EFFECTS = 'common/scripted_effects/APDC_government_roof_flags.txt'
PLACEMENTS = 'common/scripted_effects/APDC_government_roof_placements.txt'
ANIMATION = 'APDC_government_roof_wind'
ID_PREFIX = '732'


def assets():
    governments = {node.key for node in parse(
        (ROOT/'common/ideologies/00_ideologies.txt').read_text('utf-8-sig'))[0].children}
    tags = {node.key for path in (ROOT/'common/country_tags').glob('*.txt')
            for node in parse(path.read_text('utf-8-sig')) if re.fullmatch(r'[A-Z0-9]{3}', node.key)}
    source = ROOT/'gfx/flags'
    candidates = {path.stem: path for path in source.glob('*.tga')}
    for tag in tags:
        if tag not in candidates:
            vanilla = GAME/'gfx/flags'/f'{tag}.tga'
            if vanilla.is_file():
                candidates[tag] = vanilla
    prefixes = {}
    for name, path in sorted(candidates.items()):
        prefix, _, suffix = name.rpartition('_')
        if suffix in governments:
            prefixes.setdefault(prefix, {})[suffix] = path
        elif suffix not in {'democratic', 'neutrality', 'fascism'} - governments:
            prefixes.setdefault(name, {})[None] = path

    payload, mesh_refs, choices = {}, [], {}
    # The flag mesh is already expressed in the building's local coordinates.
    # A zero-offset locator shares the same translation, yaw and scale as the roof.
    entities = [block('entity', [
        f'name = "{DISPLAY_ROOT}"', f'pdxmesh = "{BUILDING}_mesh"',
        'default_state = "idle"', 'scale = 1', 'cull_radius = 12',
        f'locator = {{ name = "{FLAG_LOCATOR}" position = {{ 0 0 0 }} }}',
        'state = { name = "idle" }',
    ])]
    images = {}
    for flag, variants in sorted(prefixes.items()):
        choices[flag] = {}
        for ideology, path in variants.items():
            with Image.open(path) as source_image:
                texture = source_image.convert('RGB').resize((128, 64), Image.Resampling.LANCZOS).convert('RGBA')
            digest = hashlib.sha256(texture.tobytes()).hexdigest()[:20]
            skin = images.get(digest)
            if skin is None:
                skin = images[digest] = len(images) + 1
                name = f'APDC_roof_flag_{skin}'
                diffuse = f'APDC_roof_flag_{digest}.dds'
                payload[f'{FLAGS}/{diffuse}'] = image_bytes(texture, compressed=True)
                mesh_refs.append(block('pdxmesh', [
                    f'name = "{name}_mesh"', f'file = "{FLAGS}/roof_flag.mesh"',
                    f'animation = {{ id = "wind" type = "{ANIMATION}" }}',
                    f'meshsettings = {{ name = "APDC_roof_flagShape" index = 0 shader = "{ROOF_FLAG_SHADER}" '
                    f'texture_diffuse = "{diffuse}" texture_normal = "{NORMAL_TEXTURE}" texture_specular = "{SPECULAR_TEXTURE}" }}',
                ]))
                entities.append(block('entity', [
                    f'name = "{name}"', f'pdxmesh = "{name}_mesh"', 'default_state = "idle"',
                    'scale = 1', 'cull_radius = 12',
                    'state = { name = "idle" animation = "wind" looping = yes }',
                ]))
                entities.append(block('entity', [
                    f'name = "{DISPLAY_ROOT}_{skin}"', f'clone = "{DISPLAY_ROOT}"',
                    f'attach = {{ name = "national_flag" {FLAG_LOCATOR} = "{name}" }}',
                ]))
            choices[flag][ideology] = skin
    default = choices['AAA'][None]
    payload[f'{FLAGS}/APDC_roof_flag_default.dds'] = next(
        contents for filename, contents in payload.items()
        if filename.endswith(f"{list(images)[default-1]}.dds"))
    payload[f'{FLAGS}/APDC_roof_mast_diffuse.dds'] = image_bytes(Image.new('RGBA', (8, 8), (164, 160, 148, 255)))
    for path in (ROOT/FLAGS).glob('APDC_roof_flag_*.dds'):
        relative = path.relative_to(ROOT).as_posix()
        if relative not in payload:
            payload[relative] = None
    for texture in (NORMAL_TEXTURE, SPECULAR_TEXTURE):
        duplicate = f'{FLAGS}/{texture}'
        if (ROOT/duplicate).is_file():
            payload[duplicate] = None
    payload[f'{FLAGS}/animation.asset'] = block('animation', [f'name = "{ANIMATION}"', 'file = "roof_flag.anim"'])
    payload['gfx/entities/APDC_government_roof_flags.gfx'] = block('objectTypes', ''.join(mesh_refs).rstrip().splitlines())
    payload['gfx/entities/APDC_government_roof_flags.asset'] = ''.join(entities)
    return payload, choices, tags, default, len(images)


def flag_rules(choices, tags, default):
    # A cosmetic variant wins when it supplies the active ideology or a generic flag.
    cosmetic = {name: variants for name, variants in choices.items() if name not in tags}
    ordinary = {name: variants for name, variants in choices.items() if name in tags}
    rows = [f'set_temp_variable = {{ APDC_roof_skin = {default} }}']

    def assign(skin):
        return f'set_temp_variable = {{ APDC_roof_skin = {skin} }}'

    def branches(variations, national):
        result = []
        for name, variants in sorted(variations.items()):
            group = []
            for ideology, skin in sorted((ideology, skin) for ideology, skin in variants.items() if ideology):
                group.append(f'{"else_if" if group else "if"} = {{ limit = {{ has_government = {ideology} }} {assign(skin)} }}')
            plain = variants.get(None)
            if plain is not None:
                group.append(f'else = {{ {assign(plain)} }}' if group else assign(plain))
            qualifier = f'original_tag = {name}' if national else f'has_cosmetic_tag = {name}'
            if plain is None and not national:
                group_tests = ' '.join(f'has_government = {ideology}' for ideology in sorted(variants))
                qualifier += f' OR = {{ {group_tests} }}'
            result.append(f'{"else_if" if result else "if"} = {{ limit = {{ {qualifier} }}')
            result.extend('    '+line for line in group)
            result.append('}')
        return result

    rows.extend(branches(ordinary, True))
    rows.extend(branches(cosmetic, False))
    resolver = block('APDC_select_roof_flag', rows)
    active = f'check_variable = {{ building_level@{BUILDING} > 0 }}'
    sync = block('APDC_sync_roof_flag', [
        'owner = { APDC_select_roof_flag = yes }',
        'meta_effect = { text = { APDC_roof_at_[SID] = yes } SID = "[THIS.GetID]" }',
        'set_state_flag = APDC_roof_had_building',
        'set_state_flag = { flag = APDC_roof_flag_present value = 1 days = 7 }',
    ])
    poll = block('APDC_poll_roof_flag', [
        f'if = {{ limit = {{ {active} }}',
        '    if = { limit = { NOT = { has_state_flag = APDC_roof_flag_present } } APDC_sync_roof_flag = yes }',
        '}',
        'else_if = { limit = { has_state_flag = APDC_roof_had_building }',
        f'    meta_effect = {{ text = {{ destroy_entity = {ID_PREFIX}[SID] }} SID = "[THIS.GetID]" }}',
        '    clr_state_flag = APDC_roof_flag_present',
        '    clr_state_flag = APDC_roof_had_building',
        '}',
    ])
    actions = block('on_actions', [
        'on_state_owner_changed = { effect = {',
        f'    FROM.FROM = {{ if = {{ limit = {{ {active} }} APDC_sync_roof_flag = yes }} }}',
        '} }',
        'on_ruling_party_change = { effect = {',
        f'    every_owned_state = {{ limit = {{ {active} }} APDC_sync_roof_flag = yes }}',
        '} }',
    ])
    return {EFFECTS: resolver + sync + poll, 'common/on_actions/APDC_government_roof_flags.txt': actions}


def placement_rules(data):
    result = []
    ids = set()
    for state, kind, x, _, y, rotation, province in csv.reader(data.decode('utf-8-sig').splitlines(), delimiter=';'):
        if kind != BUILDING:
            continue
        assert state not in ids and province == '0', (state, kind)
        ids.add(state)
        # Keep the native yaw literal. Script variables store fixed-point
        # numbers with different precision from create_entity's transform.
        result.append(block(f'APDC_roof_at_{state}', [
            'meta_effect = {',
            f'    text = {{ create_entity = {{ entity = {DISPLAY_ROOT}_[SKIN] '
            f'id = {ID_PREFIX}{state} x = {x} y = {y} rotation = {rotation} scale = 1 min_zoom = 350 }} }}',
            '    SKIN = "[?APDC_roof_skin|0..]"',
            '}',
        ]))
    return ''.join(result)


def refresh_flag_textures():
    files, choices, tags, default, _ = assets()
    files.update(flag_rules(choices, tags, default))
    write_files(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--art-stage', type=Path)
    parser.add_argument('--positions', type=Path, default=ROOT/'map/buildings.txt')
    args = parser.parse_args()
    files, choices, tags, default, image_count = assets()
    files.update(flag_rules(choices, tags, default))
    positions = args.positions.read_bytes()
    placement = placement_rules(positions)
    if not placement:
        parser.error('The map has no government building placements')
    files[PLACEMENTS] = placement
    if args.positions.resolve() != (ROOT/'map/buildings.txt').resolve():
        files['map/buildings.txt'] = positions
    if args.art_stage:
        directory = args.art_stage/BUILDING
        for filename in ('roof_flag.mesh', 'roof_flag.anim'):
            files[f'{FLAGS}/{filename}'] = (directory/filename).read_bytes()
    for name, data in files.items():
        if isinstance(data, str):
            parse(data)
    if args.apply:
        write_files(files)
    else:
        for name, data in files.items():
            if data is None:
                assert not (ROOT/name).exists(), name
            else:
                expected = data.encode('utf-8') if isinstance(data, str) else data
                assert (ROOT/name).read_bytes() == expected, name
    print(json.dumps({'map_anchors': len(parse(placement)), 'flag_sources': sum(map(len, choices.values())),
                      'unique_flag_textures': image_count, 'registered_tags_with_flags': len(tags & choices.keys())}))


if __name__ == '__main__':
    main()
