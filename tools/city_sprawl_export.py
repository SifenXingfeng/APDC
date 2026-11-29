"""Export buildings and their terrain anchors from the approved street layouts."""

from dataclasses import replace
import json
from pathlib import Path
import struct
import sys
from xml.etree.ElementTree import Element, SubElement

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from city_block_models import BLOCKS, EMISSION, REGIONS, footprint, make_model, materials
from pollution_clouds import pdx


MODEL_DIR = "gfx/models/apdc_city_blocks"
ATLAS_SIZE = 128
TILE = 8
OUTER = tuple(b for b in BLOCKS if b.family == "分散低层住宅")
LOW_STREETS = tuple(b for b in BLOCKS if b.family == "紧凑低层窄街")
SINGLE_SCALE = {
    "沿街围合中层": .43, "开放式住宅组团": .46, "密集高层商住": .50,
    "商务核心": .50, "工业仓储园": .48,
}
CITY_SHADER = "APDC_CityBuildings"
GROUND_SPEC = "APDC_city_terrain_and_spec.dds"
MAIN_HALF = .054
ANCHOR = .224
ADJUSTED_LOTS = {
    "cluster": {0: (-.5763, -.46)},
    "incremental": {1: (-.17, -.58), 3: (.6255, -.04), 4: (-.5655, .04), 8: (.5905, .53)},
}


def write_dds(path, pixels):
    # Little-endian BGRA with an explicit eight-bit alpha channel.
    fields = [124, 0x100F, ATLAS_SIZE, ATLAS_SIZE, ATLAS_SIZE * 4, 0, 0] + [0] * 11
    fields += [32, 0x41, 0, 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000]
    fields += [0x1000, 0, 0, 0, 0]
    path.write_bytes(b"DDS " + struct.pack("<31I", *fields) + pixels)


def atlas(target, palettes):
    maps = {suffix: bytearray(ATLAS_SIZE ** 2 * 4) for suffix in ("diffuse", "normal", "spec")}
    uv = {}
    for index, (key, mat) in enumerate((item for palette in palettes.values() for item in palette.items())):
        col, row = index % (ATLAS_SIZE // TILE), index // (ATLAS_SIZE // TILE)
        assert row < ATLAS_SIZE // TILE
        node = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
        rgb = node.inputs["Base Color"].default_value[:3]
        glow = 0
        if key in EMISSION:
            color, power = EMISSION[key]
            rgb = tuple(.18 * base + .82 * light for base, light in zip(rgb, color))
            glow = min(255, round(75 * power))
        red, green, blue = (round(x ** (1 / 2.2) * 255) for x in rgb)
        samples = {
            "diffuse": (blue, green, red, 255),
            "normal": (glow, 128, 0, 128),
            "spec": (round(node.inputs["Metallic"].default_value * 64), 28, 0,
                     round((1 - node.inputs["Roughness"].default_value) * 110)),
        }
        for suffix, bgra in samples.items():
            for y in range(row * TILE, (row + 1) * TILE):
                start = (y * ATLAS_SIZE + col * TILE) * 4
                maps[suffix][start:start + TILE * 4] = bytes(bgra) * TILE
        uv[mat.name] = ((col + .5) * TILE / ATLAS_SIZE, (row + .5) * TILE / ATLAS_SIZE)
    for suffix, pixels in maps.items():
        write_dds(target / f"APDC_city_{suffix}.dds", pixels)
    return uv


def world(vector):
    return float(vector.x), float(vector.z), float(vector.y)


def street_lots(block):
    if block not in (*OUTER, *LOW_STREETS):
        return block
    moves = ADJUSTED_LOTS.get(block.layout, {})
    buildings = tuple(replace(b, x=moves[i][0], y=moves[i][1]) if i in moves else b
                      for i, b in enumerate(block.buildings))
    scale = .263 if block in OUTER else .275
    available = min(ANCHOR - .004, .5 - MAIN_HALF - ANCHOR)
    assert all(max(abs(x) for x in footprint(b)) * scale < available for b in buildings), block.layout
    return replace(block, buildings=buildings)


def placements(block, groups):
    if block not in OUTER and block not in LOW_STREETS:
        scale = SINGLE_SCALE[block.family]
        return [(groups[block.layout], Matrix.Scale(scale, 4), block, scale)]
    family = OUTER if block in OUTER else LOW_STREETS
    layout_index = family.index(block)
    anchors = ((-ANCHOR, -ANCHOR), (ANCHOR, -ANCHOR), (-ANCHOR, ANCHOR), (ANCHOR, ANCHOR))
    scale = .263 if block in OUTER else .275
    result = []
    for i, (x, y) in enumerate(anchors[:len(family)]):
        neighbor = family[(layout_index + i) % len(family)]
        transform = (Matrix.Translation((x, y, 0)) @
                     Matrix.Rotation((i % 4) * 1.57079632679, 4, "Z") @ Matrix.Scale(scale, 4))
        result.append((groups[neighbor.layout], transform, street_lots(neighbor), scale))
    return result


def clear_groups(groups):
    for group in groups:
        for obj in list(group.objects):
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(data)
        bpy.data.collections.remove(group)


def mesh_geometry(objects, uv):
    positions, normals, tangents, texcoords, anchors, indices = [], [], [], [], [], []
    vertices = {}
    for obj, placement in objects:
        if obj.type != "MESH":
            continue
        data = obj.data
        data.calc_loop_triangles()
        matrix = placement @ obj.matrix_world
        normal_matrix = matrix.to_3x3().inverted().transposed()
        x, y = obj["building_anchor"]
        anchor = placement @ Vector((x, y, 0))
        footing = (float(anchor.x), float(anchor.y))
        for face in data.loop_triangles:
            if face.area < 1e-10:
                continue
            material = data.materials[face.material_index].name
            if ("窗与立面" in obj.name and material.endswith(" | frame") and face.area < .009):
                continue
            if face.normal.z < -.98 and max(data.vertices[v].co.z for v in face.vertices) < .05:
                continue
            swatch = uv[material]
            for loop_id in (face.loops[0], face.loops[2], face.loops[1]):
                loop = data.loops[loop_id]
                position = world(matrix @ data.vertices[loop.vertex_index].co)
                normal = (normal_matrix @ data.corner_normals[loop_id].vector).normalized()
                axis = Vector((0, 0, 1)) if abs(normal.z) < .9 else Vector((0, 1, 0))
                tangent = (*world(axis.cross(normal).normalized()), 1.)
                normal = world(normal)
                token = (position, normal, swatch, footing)
                if token not in vertices:
                    vertices[token] = len(vertices)
                    positions.extend(position)
                    normals.extend(normal)
                    tangents.extend(tangent)
                    texcoords.extend(swatch)
                    anchors.extend(footing)
                indices.append(vertices[token])
    if not indices or len(vertices) >= 65536:
        raise ValueError("Invalid native city geometry")
    low = [min(positions[i::3]) for i in range(3)]
    high = [max(positions[i::3]) for i in range(3)]
    radius = max(sum(p * p for p in position) ** .5 for position, _, _, _ in vertices)
    packet = {
        "p": positions, "n": normals, "ta": tangents, "u0": texcoords, "u1": anchors, "tri": indices,
        "boundingsphere": [0., 0., 0., radius],
    }
    return packet, low, high


def export_model(writer, placements, uv, key, target):
    clear = .5 - MAIN_HALF
    for _, transform, block, _ in placements:
        for building in block.buildings:
            x0, y0, x1, y1 = footprint(building)
            corners = [transform @ Vector((x, y, 0)) for x in (x0, x1) for y in (y0, y1)]
            assert all(max(abs(p.x), abs(p.y)) <= clear for p in corners), (key, building)
    objects = ((obj, placement) for group, placement, _, _ in placements for obj in group.all_objects)
    packet, low, high = mesh_geometry(objects, uv)
    source = Element("File", {"pdxasset": [1, 0]})
    shape = SubElement(SubElement(source, "object"), key + "Shape")
    mesh = SubElement(shape, "mesh", packet)
    SubElement(mesh, "aabb", {"min": low, "max": high})
    SubElement(mesh, "material", {"shader": [CITY_SHADER], "diff": ["APDC_city_diffuse.dds"],
                                 "n": ["APDC_city_normal.dds"], "spec": [GROUND_SPEC]})
    path = target / f"{key}.mesh"
    writer.write_meshfile(str(path), source)
    reopened = writer.read_meshfile(str(path)).find("object").find(".//mesh").attrib
    assert len(reopened["tri"]) == len(packet["tri"]), key
    assert len(reopened["u1"]) == 2 * len(reopened["p"]) // 3, key
    building_areas = [b.width * b.depth * scale ** 2 for _, _, block, scale in placements
                      for b in block.buildings]
    return {"triangles": len(reopened["tri"]) // 3, "bounds": [low, high],
               "terrain_anchors": len(set(zip(reopened["u1"][::2], reopened["u1"][1::2]))),
               "ground_geometry": False,
               "lot_width": 1.0,
               "number_of_building_footprints": len(building_areas),
               "building_footprint_areas": [round(area, 6) for area in building_areas]}


def export(stage):
    target = stage / MODEL_DIR
    target.mkdir(parents=True, exist_ok=True)
    palettes = {region: materials(region) for region in REGIONS}
    uv = atlas(target, palettes)
    writer = pdx()
    audit = stage / "mesh-audit.json"
    gfx, assets = ['objectTypes = {'], []
    report = {}
    for region, palette in palettes.items():
        groups = {}
        for block in BLOCKS:
            group = make_model(bpy, street_lots(block), region, palette,
                               prefix=region + "_", buildings_only=True)
            bpy.context.scene.collection.children.link(group)
            groups[block.layout] = group
        bpy.context.view_layer.update()
        for block in BLOCKS:
            key = f"APDC_city_{region}_{block.layout}"
            report[key] = export_model(writer, placements(block, groups), uv, key, target)
            gfx.append(f'\tpdxmesh = {{ name = "{key}" file = "{MODEL_DIR}/{key}.mesh" }}')
            assets.append(f'''entity = {{
    name = "{key}_entity"
    pdxmesh = "{key}"
    locator = {{ name = "damage" position = {{ 0.05 0.08 0.04 }} }}
    default_state = "idle"
    state = {{ name = "idle" }}
    state = {{ name = "damaged" event = {{ time = 0.1 node = "damage" particle = "city_smoke_particle" }} }}
    state = {{ name = "burning" event = {{ time = 0.1 node = "damage" particle = "city_fire_l_particle" }} }}
}}''')
        clear_groups(groups.values())
    entities = stage / "gfx/entities"
    entities.mkdir(parents=True, exist_ok=True)
    (entities / "APDC_city_blocks.gfx").write_text("\n".join([*gfx, "}", ""]), "utf8")
    (entities / "APDC_city_blocks.asset").write_text("\n\n".join(assets) + "\n", "utf8")
    audit.write_text(json.dumps(report, indent=2) + "\n", "utf8")
    print(f"Reopened {len(report)} APDC meshes. All contain buildings only.")


if __name__ == "__main__":
    export(Path(sys.argv[sys.argv.index("--") + 1]))
