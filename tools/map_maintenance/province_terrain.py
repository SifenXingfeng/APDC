"""Stage APDC province gameplay terrain from satellite cover and real relief."""
import argparse
from collections import Counter
from hashlib import file_digest
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image
import rasterio
from rasterio.enums import Resampling
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
from city_sprawl_geography import CATEGORY, FROM_PAT, RADIUS, study_inputs

WOODY = (40, 50, 60, 61, 62, 70, 71, 72, 80, 81, 82, 90, 100)
WET = (160, 170, 180)
BARE = (150, 151, 152, 153, 200, 201, 202)
OFFSETS = (.16, .50, .84)

def sha(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()

def grid(path, shape, resampling):
    with rasterio.open(path) as ds:
        assert np.allclose(tuple(ds.bounds), (-180, -90, 180, 90)), path
        return ds.read(1, out_shape=shape, resampling=resampling)

def sample(values, lon, lat):
    h, w = values.shape
    y = np.clip(((90. - lat) * h / 180.).astype(np.int32), 0, h - 1)
    x = np.clip(((lon + 180.) * w / 360.).astype(np.int32), 0, w - 1)
    return values[y, x]

def choose(s):
    if s['urban'] >= .19 or (s['built'] >= .105 and s['core'] >= .06):
        return 'urban'
    if s['ice'] >= .52 or s['mountain'] >= .43:
        return 'mountain'
    if s['wet'] >= .32:
        return 'marsh'
    if s['desert'] >= .51:
        return 'desert'
    if s['jungle'] >= .41:
        return 'jungle'
    if s['hills'] >= .46 and s['forest'] < .58:
        return 'hills'
    if s['forest'] >= .39:
        return 'forest'
    return 'plains'

def run(args):
    original = args.definition.read_bytes()
    lut = np.zeros(1 << 24, dtype=np.uint16)
    old = {}
    for line in original.splitlines():
        c = line.split(b';')
        if len(c) < 8 or not c[0].isdigit() or c[4] != b'land' or int(c[0]) == 0:
            continue
        pid = int(c[0])
        r, g, b = map(int, c[1:4])
        lut[(r << 16) | (g << 8) | b] = pid
        old[pid] = c[6].decode('ascii')
    rgb = np.asarray(Image.open(ROOT/'map/provinces.bmp').convert('RGB'), dtype=np.uint32)
    ids = lut[(rgb[:, :, 0] << 16) | (rgb[:, :, 1] << 8) | rgb[:, :, 2]]
    del rgb, lut
    yy, xx = np.nonzero(ids)
    pid = ids[yy, xx]
    width = max(old) + 1
    cover_grid = grid(args.landcover, (7200, 14400), Resampling.nearest)
    climate = grid(args.climate, (3600, 7200), Resampling.nearest)
    height = grid(args.relief, (5400, 10800), Resampling.average)
    valid = np.isfinite(height) & (height >= 0.)
    top = ndi.maximum_filter(np.where(valid, height, -1.), size=7)
    bottom = ndi.minimum_filter(np.where(valid, height, 10000.), size=7)
    relief = np.maximum(top - bottom, 0.)
    height = np.maximum(height, 0.)
    del top, bottom, valid
    totals = {k: np.zeros(width) for k in ('valid','forest','jungle','wet','desert','ice','urban','mountain','hills')}
    a,b,c,d = json.loads((CATEGORY/'projection.json').read_bytes())['model']
    print(f'Sampling {len(pid):,} land map pixels', flush=True)
    for dy in OFFSETS:
        _, pat_lat = FROM_PAT.transform(np.zeros(ids.shape[0]), RADIUS * (np.arange(ids.shape[0])+dy-d) / c)
        lat = pat_lat[yy]
        for dx in OFFSETS:
            lon = np.degrees((xx.astype(np.float64)+dx-b)/a)
            inside = np.isfinite(lat) & (np.abs(lon) <= 180.)
            safe_lat = np.where(inside, lat, 0.)
            weight = np.maximum(np.cos(np.radians(safe_lat)), .08)
            cover = sample(cover_grid, lon, safe_lat)
            land = inside & (( (cover>0) & (cover<210)) | (cover==220))
            cl = sample(climate, lon, safe_lat)
            dz = sample(relief, lon, safe_lat)
            ht = sample(height, lon, safe_lat)
            forest = np.isin(cover, WOODY)
            metrics = {'valid':land, 'forest':forest, 'jungle':forest & np.isin(cl,(1,2,3)),
                       'wet':np.isin(cover,WET), 'desert':np.isin(cover,BARE),
                       'ice':cover==220, 'urban':cover==190, 'hills':(dz>=200.) | (ht>=1200.),
                       'mountain':((dz>=590.) & (ht>=480.)) | ((ht>=2250.) & (dz>=260.)) | (ht>=3400.)}
            for key, mask in metrics.items():
                take=land & mask
                totals[key] += np.bincount(pid[take], weights=weight[take], minlength=width)
    del cover_grid, climate, relief, height
    state_ids, states = study_inputs()
    black = np.isin(state_ids, [sid for sid,row in states.items() if row['band']=='black'])
    black = np.bincount(ids[black], minlength=width) > 0
    with np.load(args.settlements) as ghsl:
        cities = {}
        for key in ('land','built','core'):
            layer=ghsl[key]
            assert layer.shape==ids.shape
            cities[key]=np.bincount(pid, weights=layer[yy,xx], minlength=width)
    pixels=np.bincount(pid,minlength=width)
    result,audit={},{}
    for id_, previous in old.items():
        covered=totals['valid'][id_]
        s={k:round(float(v[id_]/covered),4) for k,v in totals.items() if k!='valid'} if covered else {}
        if covered:
            for key in ('built','core'):
                s[key]=round(float(cities[key][id_])/max(float(cities['land'][id_]),1.),4)
            if black[id_]:
                for key in ('urban','built','core'):
                    s[key]=0.
            new=choose(s)
        else:
            # A small game-map island can miss all co-located source land samples.
            new='plains' if black[id_] and previous=='urban' else previous
        result[id_]=new
        audit[id_]={'old':previous,'new':new,'map_pixels':int(pixels[id_]),'covered':bool(covered),'fractions':s}
    output=[]
    for line in original.splitlines(keepends=True):
        cols=line.split(b';')
        if cols[0].isdigit() and int(cols[0]) in result:
            cols[6]=result[int(cols[0])].encode('ascii')
        output.append(b';'.join(cols))
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/'definition.csv').write_bytes(b''.join(output))
    report={'land_provinces':len(old),'changed':sum(old[k]!=v for k,v in result.items()),
            'old_terrain':Counter(old.values()),'new_terrain':Counter(result.values()),
            'no_ground_observation':[pid for pid,a in audit.items() if not a['covered']],
            'input_sha256':{k:sha(getattr(args,k)) for k in ('landcover','relief','climate','settlements','definition')},'provinces':audit}
    (args.out/'terrain-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf8')
    print(json.dumps({k:report[k] for k in ('land_provinces','changed','new_terrain')}),flush=True)
    print('Land provinces without co-located observations:',len(report['no_ground_observation']),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--definition',type=Path,default=ROOT/'map/definition.csv')
    for name in ('landcover','relief','climate','settlements','out'):
        parser.add_argument('--'+name,type=Path,required=True)
    run(parser.parse_args())
