"""Project official settlement observations to APDC and plan decorative 2060 coverage."""

from collections import Counter
from contextlib import ExitStack
import csv
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
from PIL import Image
import pyproj
import rasterio
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.windows import Window
from scipy import ndimage as nd
import shapefile

from city_block_models import BLOCKS, REGIONS


ROOT = Path(__file__).resolve().parents[1]
CATEGORY = ROOT / "docs/map-maintenance/20261127-state-categories"
RADIUS = 6371008.8
WGS = pyproj.CRS.from_epsg(4326)
PAT = pyproj.CRS.from_proj4(f"+proj=patterson +R={RADIUS} +units=m +no_defs")
TO_PAT = pyproj.Transformer.from_crs(WGS, PAT, always_xy=True)
FROM_PAT = pyproj.Transformer.from_crs(PAT, WGS, always_xy=True)
NAMES = dict(zip(
    ("荒漠", "飞地", "极小岛屿", "牧区", "小岛", "乡村地区", "大型岛屿",
     "发达乡村地区", "稀疏城镇地区", "城镇地区", "密集城镇地区", "大城市地区", "大都市地区"),
    ("wasteland", "enclave", "tiny_island", "pastoral", "small_island", "rural", "large_island",
     "town", "large_town", "city", "large_city", "metropolis", "megalopolis"),
    strict=True,
))
INDEX = {f"APDC_city_{region}_{block.layout}": i
         for i, (region, block) in enumerate(((r, b) for r in REGIONS for b in BLOCKS), 1)}
LAYOUTS = tuple(dict.fromkeys(block.family for block in BLOCKS))
FAMILIES = {i: [b for b in BLOCKS if b.family == family] for i, family in enumerate(LAYOUTS)}
CONNECTED = np.ones((3, 3), dtype=np.uint8)
CARDINAL = np.array(((0, 1, 0), (1, 0, 1), (0, 1, 0)), dtype=np.uint8)
CULTURAL_LAYOUTS = {
    "europe": ("terraces", "perimeter", "high_street", "three_court"),
    "mediterranean": ("courtyard_houses", "perimeter", "three_court"),
    "west_asia": ("courtyard_houses", "incremental", "open_court"),
    "continental": ("duplex", "perimeter", "parallel_slabs", "slabs_and_towers"),
    "north_america": ("detached", "duplex", "corner", "tower_plaza"),
    "east_asia": ("shop_lane", "slabs_and_towers", "mixed_heights", "twin_offices"),
    "japan": ("detached", "shop_lane", "high_street", "mixed_high_street"),
    "south_asia": ("courtyard_houses", "incremental", "shop_lane", "mixed_high_street"),
    "southeast_asia": ("cluster", "shop_lane", "open_court", "twin_podium"),
    "latin": ("cluster", "incremental", "open_court", "staggered_slabs"),
    "africa": ("cluster", "incremental", "open_court"),
}


def study_inputs():
    sys.path.insert(0, str(ROOT / "tools/unit_overhaul"))
    from cw import parse
    from state_category_modifiers import DEVELOPMENT_TIERS

    tiers = {key: i for i, (_, keys) in enumerate(DEVELOPMENT_TIERS) for key in keys}
    baselines = ROOT / "tools/map_maintenance/baseline"
    files = json.loads((baselines / "current_state_files.json").read_bytes())
    pollution = json.loads((ROOT / "tools/assets/pollution/initial_states.json").read_bytes())
    with (CATEGORY / "state-development.csv").open(encoding="utf-8-sig", newline="") as source:
        real = {row["state_id"]: row for row in csv.DictReader(source)}
    if files.keys() != real.keys() or files.keys() != pollution.keys():
        raise ValueError("Reality, state files and pollution must cover the same state IDs")
    province_state, states = {}, {}
    for sid, entry in files.items():
        block, = parse((ROOT / "history/states" / entry).read_text("utf-8-sig"))
        actual = block.val("state_category")
        assert block.val("id") == sid and actual in tiers
        provinces = [int(item.key) for item in block.get("provinces").children]
        if set(provinces) != set(map(int, real[sid]["provinces"].split())):
            raise ValueError(f"Refresh the reality classification for changed state geometry: {sid}")
        if province_state.keys() & set(provinces):
            raise ValueError(f"Duplicate state polygons at {sid}")
        province_state.update(dict.fromkeys(provinces, int(sid)))
        p = pollution[sid]
        band = ("black" if p["black"] else "red" if p["marked_as"] == "ZZZ" else
                "yellow" if p["marked_as"] == "D11" else "green" if p["level"] else "white")
        reality = NAMES[real[sid]["real_category"]]
        states[int(sid)] = {
            "name": real[sid]["name"], "band": band, "pollution": p["level"],
            "reality": reality, "opening": actual,
            "tier": tiers[actual], "delta": tiers[actual] - tiers[reality],
        }
    lut = np.zeros(1 << 24, dtype=np.uint16)
    with (ROOT / "map/definition.csv").open(encoding="utf-8-sig", newline="") as source:
        for row in csv.reader(source, delimiter=";"):
            if len(row) < 5 or not row[0].isdigit() or row[4] != "land":
                continue
            r, g, b = map(int, row[1:4])
            lut[(r << 16) | (g << 8) | b] = province_state.get(int(row[0]), 0)
    rgb = np.asarray(Image.open(ROOT / "map/provinces.bmp").convert("RGB"), dtype=np.uint32)
    ids = lut[(rgb[:, :, 0] << 16) | (rgb[:, :, 1] << 8) | rgb[:, :, 2]]
    with rasterio.open(CATEGORY / "state_areas.tif") as reference:
        historical = reference.read(1)
        if np.any((ids > 0) & (ids != historical)):
            raise ValueError("The calibrated Patterson state layer differs from the current land map")
    return ids, states


def projected_cells(ids, sources):
    """Deposit actual equal-area 1 km source cells into the calibrated world grid."""
    out = {key: np.zeros(ids.shape, dtype="float32") for key in
           ("land", "extent", "core", "built", "built_2020", "nonres")}
    statistics = Counter()
    sy, sx = ids.shape
    x_scale, x0, y_scale, y0 = json.loads((CATEGORY / "projection.json").read_bytes())["model"]
    with ExitStack() as stack:
        rasters = {key: stack.enter_context(rasterio.open(path)) for key, path in sources.items()}
        ref = rasters["smod"]
        assert ref.transform.a == 1000 and ref.transform.e == -1000
        assert all((v.shape, v.transform, v.crs) == (ref.shape, ref.transform, ref.crs)
                   for v in rasters.values())
        inverse = pyproj.Transformer.from_crs(ref.crs, WGS, always_xy=True)
        east = ref.transform.c + (np.arange(ref.width) + .5) * 1000
        north = ref.transform.f - (np.arange(ref.height) + .5) * 1000
        _, lat = inverse.transform(np.zeros_like(north), north)
        degree, _ = inverse.transform(np.full_like(north, 1000), north)
        _, pat_y = TO_PAT.transform(np.zeros_like(lat), lat)
        with np.errstate(invalid="ignore"):
            row_y = np.floor(y_scale * pat_y / RADIUS + y0)
        row_mult = np.radians(degree) * x_scale / 1000
        for start in range(0, ref.height, 128):
            win = Window(0, start, ref.width, min(128, ref.height - start))
            smod = ref.read(1, window=win)
            row, col = np.nonzero(np.isin(smod, (11, 12, 13, 21, 22, 23, 30)))
            x = row_mult[start + row] * east[col] + x0
            y = row_y[start + row]
            valid = (x >= 0) & (x < sx) & (y >= 0) & (y < sy)
            row, col, x, y = row[valid], col[valid], x[valid], y[valid]
            ix, iy = x.astype(np.int32), y.astype(np.int32)
            s = smod[row, col]
            values = {}
            for key, raster in rasters.items():
                if key != "smod":
                    value = raster.read(1, window=win)[row, col]
                    values[key] = np.where(value <= 1_000_000, value, 0).astype(np.float32) / 1e6
            built = values["built"]
            extent = ((s >= 21) & (built >= .022)) | (built >= .16) | ((s == 13) & (built >= .10))
            core = (s >= 23) & (built >= .06)
            # Resolve a coastal offset only onto an adjacent, unambiguous land surface.
            coastal = np.flatnonzero((ids[iy, ix] == 0) & extent)
            if len(coastal):
                distances, choices = [], []
                cy, cx = iy[coastal], ix[coastal]
                for dy, dx in ((-1, 0), (0, -1), (0, 1), (1, 0),
                               (-1, -1), (-1, 1), (1, -1), (1, 1)):
                    ny, nx = np.clip(cy + dy, 0, sy - 1), (cx + dx) % sx
                    d = (dy + cy + .5 - y[coastal]) ** 2 + (dx + cx + .5 - x[coastal]) ** 2
                    distances.append(np.where(ids[ny, nx] > 0, d, np.inf))
                    choices.append((ny, nx))
                distances = np.array(distances)
                best = distances.argmin(axis=0)
                d = distances[best, np.arange(len(best))]
                next_d = np.partition(distances, 1, axis=0)[1]
                use = (d <= 1.25 ** 2) & (next_d > d + .05)
                for k, (ny, nx) in enumerate(choices):
                    sel = use & (best == k)
                    iy[coastal[sel]], ix[coastal[sel]] = ny[sel], nx[sel]
                statistics["coastal_cells_aligned"] += int(use.sum())
            land = ids[iy, ix] > 0
            statistics["unmapped_urban_source_cells"] += int((extent & ~land).sum())
            target = (iy[land], ix[land])
            for name, value in (("land", np.ones(len(s), dtype=np.int8)),
                                ("extent", extent), ("core", core), *values.items()):
                np.add.at(out[name], target, value[land])
    return out, dict(statistics)


def resize_footprints(ids, state_info, data, terrain, height):
    extent, core, built, land = (data[k] for k in ("extent", "core", "built", "land"))
    plausible = (ids != 0) & ~np.isin(terrain, (14, 15))
    build_fraction = built / np.maximum(land, 8)
    baseline = plausible & (
        ((extent >= 7) & (extent >= .26 * land) & (built >= 2.4) &
         ((core > 0) | (built >= 3.8))) |
        ((core >= 4) & (built >= 1.4)) |
        ((extent >= 2) & (built >= 6.))
    )
    connected, _ = nd.label(baseline, structure=CONNECTED)
    sizes = np.bincount(connected.ravel())
    independent_town = baseline & (
        ((core >= 6) & (built >= 2.2)) | ((built >= 5.8) & (extent >= 4))
    )
    supported = np.bincount(connected[independent_town], minlength=len(sizes)) > 0
    baseline &= (sizes[connected] >= 3) | supported[connected]
    cluster_sizes = sizes[connected]
    depth = nd.distance_transform_edt(baseline)
    peak = nd.maximum_filter(height, size=3).astype(np.int16)
    lowest = nd.minimum_filter(height, size=3).astype(np.int16)
    rugged = peak - lowest
    score = (.7 * np.log1p(built) + .39 * np.log1p(core) +
             .5 * np.log1p(extent) + 2 * build_fraction + .12 * depth)
    final = baseline.copy()
    bounds = nd.find_objects(ids)
    for sid, state in sorted(state_info.items()):
        roi = bounds[sid - 1]
        if roi is None:
            raise ValueError(f"Missing raster land for state {sid}")
        own = ids[roi] == sid
        own_base = own & baseline[roi]
        patch = final[roi]
        level, band, delta = (state[k] for k in ("pollution", "band", "delta"))
        count = int(own_base.sum())
        if count and band in ("black", "red", "yellow"):
            if band == "black":
                factor = 0.
                viable = np.zeros_like(own)
            elif band == "red":
                factor = np.clip(.47 - .005 * (level - 45) + .065 * min(delta, 0), .065, .46)
                viable = own_base & (cluster_sizes[roi] >= (3 if level < 70 else 5))
                viable &= (core[roi] >= 2) | (built[roi] >= 1.5)
            else:
                factor = np.clip(.95 - .004 * (level - 12.5) + .07 * min(delta, 0), .68, .95)
                viable = own_base
            quota = round(count * factor)
            if band == "red" and np.any(viable & ((core[roi] >= 7) | (built[roi] >= 3.8))):
                quota = max(1, quota)
            patch[own] = False
            ranked = np.flatnonzero(viable)
            keep = ranked[np.argsort(-score[roi].flat[ranked], kind="stable")[:quota]]
            patch.flat[keep] = True
        elif count and delta > 0 and band in ("white", "green"):
            # Upgrades extend existing settlements into their immediate suitable fringe.
            # Newly eligible pixels must stay contiguous with their seed in the same state.
            cap = round(count * min(1.35, .37 * delta + .12 * max(delta - 1, 0))
                        * (1 - .045 * level))
            base_score = (score[roi] + .25 * np.log1p(land[roi]) -
                          .038 * rugged[roi] - .005 * height[roi])
            viable = own & plausible[roi] & (rugged[roi] <= 19)
            viable &= (land[roi] >= 3) | (built[roi] > .08)
            grown = own_base.copy()
            for _ in range(min(3, delta + 1)):
                frontier = nd.binary_dilation(grown) & viable & ~grown
                ranked = np.flatnonzero(frontier)
                if not cap or not len(ranked):
                    break
                merit = base_score + .2 * nd.convolve(grown.astype(np.uint8), np.ones((3, 3)))
                take = ranked[np.argsort(-merit.flat[ranked], kind="stable")[:cap]]
                grown.flat[take] = True
                cap -= len(take)
            patch[own] = grown[own]
        state["reality_pixels"] = count
        state["opening_pixels"] = int((patch & own).sum())
        state["opening_added"] = int((patch & own & ~own_base).sum())
    black = [sid for sid, st in state_info.items() if st["band"] == "black"]
    assert not np.any(final & (~plausible | np.isin(ids, black)))
    return baseline, final, score


def culture_map(countries, lon, lat):
    """Use contemporary national geography, independently of APDC's political tags."""
    with ZipFile(countries) as archive:
        def member(ext):
            return BytesIO(archive.read(next(n for n in archive.namelist() if n.endswith(ext))))
        shapes = shapefile.Reader(shp=member(".shp"), shx=member(".shx"), dbf=member(".dbf"))
        records = []
        for entry in shapes.iterShapeRecords():
            row = entry.record.as_dict()
            iso, sub, cont = row["ADM0_A3"], row["SUBREGION"], row["CONTINENT"]
            region = {
                "Northern America": "north_america", "Central America": "latin",
                "South America": "latin", "Caribbean": "latin",
                "Southern Asia": "south_asia", "South-Eastern Asia": "southeast_asia",
                "Eastern Asia": "east_asia", "Northern Africa": "west_asia",
                "Western Asia": "west_asia", "Central Asia": "continental",
                "Eastern Europe": "continental", "Northern Europe": "europe",
                "Western Europe": "europe", "Southern Europe": "mediterranean",
                "Australia and New Zealand": "north_america",
            }.get(sub, "africa" if cont == "Africa" else "southeast_asia")
            region = {"JPN": "japan", "IRN": "west_asia", "RUS": "continental"}.get(iso, region)
            records.append((entry.shape.__geo_interface__, region))
    names = ["unassigned", *sorted({key for _, key in records})]
    raster = rasterize([(shape, names.index(region)) for shape, region in records],
                       out_shape=(3600, 7200), transform=from_origin(-180, 90, .05, .05),
                       dtype="uint8")
    col = np.clip(((lon + 180) * 20).astype(int), 0, 7199)
    row = np.clip(((90 - lat) * 20).astype(int), 0, 3599)
    result = raster[row, col]
    # Near mapped coasts, find the closest recognized land before using a latitude fallback.
    missing = np.flatnonzero(result == 0)
    for step in (1, 2, 4, 8):
        for dy, dx in ((0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            value = raster[np.clip(row[missing] + dy * step, 0, 3599),
                           (col[missing] + dx * step) % 7200]
            result[missing] = value
            missing = missing[value == 0]
    return [names[i] for i in result]


def urban_zones(final, baseline, score, data):
    """Keep one continuous street field per settlement, including the suburban fringe."""
    zone = np.zeros(final.shape, dtype=np.uint8)
    sides = nd.convolve(final.astype(np.uint8), CARDINAL)
    depth = nd.distance_transform_edt(final).astype(np.float32)
    support = nd.gaussian_filter(np.where(final, score, 0), sigma=.8)
    group, count = nd.label(final, structure=CONNECTED)
    area = np.bincount(group.ravel())
    tallest_nearby = nd.maximum_filter(support, size=9)
    relative = support / np.maximum(tallest_nearby, .01)
    zoning = final & (area[group] >= 3)
    neighborhood = zoning & (sides >= 2)
    zone[neighborhood] = 1
    inner = neighborhood & ((depth >= 1.414) |
                           ((sides >= 3) & (relative >= .66) & (data["core"] >= 6)))
    zone[inner] = 2
    core = inner & (area[group] >= 11) & (
        ((depth >= 2.) & (relative >= .76) & (data["core"] >= 5)) |
        ((relative >= .87) & (sides >= 3) & (data["core"] >= 12) & (data["built"] >= 6))
    )
    zone[core] = 3
    zone[final & ~baseline] = np.minimum(zone[final & ~baseline], 1)
    return zone, {"settlements": count, "single_cell_settlements": int((area[1:] == 1).sum())}


def assign_layouts(ids, final, baseline, score, data, states, countries, climate_path):
    zone, zoning = urban_zones(final, baseline, score, data)
    rows, cols = np.nonzero(final)
    a, b, c, d = json.loads((CATEGORY / "projection.json").read_bytes())["model"]
    lon, lat = FROM_PAT.transform((cols + .5 - b) * RADIUS / a, (rows + .5 - d) * RADIUS / c)
    cultures = culture_map(countries, lon, lat)
    with rasterio.open(climate_path) as dataset:
        coords = zip(lon, lat)
        if dataset.crs.to_epsg() != 4326:
            coords = zip(*pyproj.Transformer.from_crs(WGS, dataset.crs, always_xy=True).transform(lon, lat))
        climate = [int(cell[0]) for cell in dataset.sample(coords, masked=False)]
    built = data["built"][rows, cols]
    nonres = data["nonres"][rows, cols] / np.maximum(built, .1)
    output = np.zeros(ids.shape, dtype=np.uint8)
    used, cultural_count, climate_unknown = Counter(), Counter(), Counter()
    zones = ("outer_suburb", "low_streets", "inner_city", "core")
    placed_by_zone = {name: Counter() for name in zones}
    for i, (row, col) in enumerate(zip(rows.tolist(), cols.tolist())):
        seed = ((row * 73856093) ^ (col * 19349663)) & 0xffffffff
        tier = int(zone[row, col])
        family_options = ((0, 0, 1), (1, 1, 1, 2), (2, 3, 2, 3), (4, 5, 4, 4, 3))
        family = family_options[tier][seed % len(family_options[tier])]
        if tier in (1, 2) and nonres[i] >= .39 and built[i] >= 3.1:
            family = 6
        kg, culture = climate[i], cultures[i]
        if 4 <= kg <= 7 or (8 <= kg <= 10 and culture in ("mediterranean", "west_asia", "north_america")):
            region = "dry"
        elif 17 <= kg <= 30 or (kg in (13, 16) and abs(lat[i]) >= 32):
            region = "cold"
        elif kg in (1, 3) and culture in ("latin", "africa", "southeast_asia", "unassigned"):
            region = "humid"
        elif kg in (1, 2, 3, 11, 12, 13, 14, 15, 16) and culture in (
                "east_asia", "japan", "south_asia", "southeast_asia"):
            region = "monsoon"
        elif kg in (1, 2, 3):
            region = "humid"
        elif 8 <= kg <= 16:
            region = "temperate"
        else:
            climate_unknown[culture] += 1
            region = ("cold" if abs(lat[i]) > 51 else "humid" if abs(lat[i]) < 19 else
                      "dry" if culture == "west_asia" else "temperate")
        band = states[int(ids[row, col])]["band"]
        if band == "red" and family in (4, 5):
            family = 3
        choices = FAMILIES[family]
        preferred = [block for block in choices if block.layout in CULTURAL_LAYOUTS.get(culture, ())]
        choices = preferred if preferred and seed % 7 < 4 else choices
        chosen = choices[(seed // 13) % len(choices)]
        key = f"APDC_city_{region}_{chosen.layout}"
        output[row, col] = INDEX[key]
        used[key] += 1
        cultural_count[culture] += 1
        placed_by_zone[zones[tier]][chosen.family] += 1
    sizing = {**zoning, "layout_zones": {name: dict(counts) for name, counts in placed_by_zone.items()}}
    return output, dict(used), dict(cultural_count), dict(climate_unknown), sizing
