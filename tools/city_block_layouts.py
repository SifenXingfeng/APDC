"""Approved APDC street blocks, with dimensions in Blender model units."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Building:
    x: float
    y: float
    width: float
    depth: float
    height: float
    kind: str
    turn: int = 0


@dataclass(frozen=True)
class Block:
    layout: str
    label: str
    family: str
    region: str
    ground: str
    buildings: tuple[Building, ...]


B = Building
BLOCKS = (
    Block('detached', '独栋带院落', '分散低层住宅', 'temperate', 'gardens', (
        B(-.51, -.44, .43, .42, .29, 'house'), B(.45, -.40, .46, .37, .26, 'house', 1),
        B(-.46, .43, .49, .37, .33, 'house', 1), B(.46, .46, .42, .42, .28, 'house'),
    )),
    Block('duplex', '低层双拼', '分散低层住宅', 'cold', 'gardens', (
        B(-.45, -.46, .66, .33, .28, 'duplex'), B(.45, -.44, .65, .37, .30, 'duplex'),
        B(-.45, .45, .63, .37, .31, 'duplex', 2), B(.45, .45, .65, .35, .32, 'duplex', 2),
    )),
    Block('cluster', '小簇住宅', '分散低层住宅', 'humid', 'gardens', (
        B(-.58, -.46, .34, .49, .30, 'house', 1), B(-.11, -.63, .38, .29, .26, 'house'),
        B(.47, -.42, .43, .43, .37, 'house', 3), B(.56, .19, .40, .43, .32, 'house', 2),
        B(-.42, .47, .49, .36, .29, 'house'), B(.14, .59, .39, .30, .27, 'house', 2),
    )),
    Block('terraces', '连续排屋', '紧凑低层窄街', 'temperate', 'lanes', (
        B(0, -.53, 1.54, .38, .43, 'row'), B(-.43, .11, .68, .30, .36, 'row'),
        B(.44, .11, .68, .30, .40, 'row'), B(0, .57, 1.54, .32, .44, 'row', 2),
    )),
    Block('courtyard_houses', '围院民居', '紧凑低层窄街', 'dry', 'court', (
        B(0, -.58, 1.57, .30, .38, 'row'), B(-.59, -.02, .53, .32, .34, 'row', 1),
        B(.59, .01, .60, .34, .38, 'row', 3), B(-.22, .57, 1.13, .34, .41, 'row', 2),
    )),
    Block('shop_lane', '窄巷商住', '紧凑低层窄街', 'monsoon', 'lanes', (
        B(-.42, -.55, .71, .35, .44, 'shop'), B(.41, -.53, .73, .38, .51, 'shop'),
        B(-.54, .06, .52, .39, .46, 'row', 1), B(.53, .08, .53, .40, .48, 'shop', 3),
        B(-.36, .58, .79, .33, .45, 'shop', 2), B(.53, .56, .47, .39, .42, 'row', 2),
    )),
    Block('incremental', '错落自建街坊', '紧凑低层窄街', 'humid', 'lanes', (
        B(-.59, -.57, .32, .33, .28, 'house'), B(-.17, -.58, .37, .39, .40, 'shop'),
        B(.38, -.53, .51, .34, .31, 'house', 2), B(.67, -.04, .30, .32, .46, 'house', 3),
        B(-.60, .04, .35, .44, .42, 'house', 1), B(-.14, .10, .36, .32, .32, 'house', 1),
        B(-.49, .57, .47, .32, .50, 'shop', 2), B(.08, .59, .48, .33, .37, 'house', 2),
        B(.61, .53, .34, .39, .34, 'house', 3),
    )),
    Block('perimeter', '完整围合', '沿街围合中层', 'temperate', 'court', (
        B(0, -.60, 1.62, .31, .78, 'mid'), B(0, .60, 1.62, .31, .74, 'mid', 2),
        B(-.64, 0, .81, .30, .71, 'mid', 1), B(.64, 0, .81, .30, .75, 'mid', 3),
    )),
    Block('open_court', '半开口院落', '沿街围合中层', 'cold', 'court', (
        B(0, -.60, 1.56, .35, .78, 'mid'), B(-.60, .08, .87, .36, .73, 'mid', 1),
        B(.60, .16, 1.00, .36, .85, 'mid', 3), B(-.47, .65, .57, .25, .48, 'shop', 2),
    )),
    Block('corner', '转角街坊', '沿街围合中层', 'dry', 'court', (
        B(0, -.59, 1.56, .35, .83, 'mid'), B(-.57, .10, .92, .42, .90, 'mid', 1),
        B(-.32, .70, .96, .23, .57, 'mid', 2), B(.55, .28, .40, .53, .58, 'shop', 3),
    )),
    Block('high_street', '沿主街商住街坊', '沿街围合中层', 'monsoon', 'plaza', (
        B(-.42, -.55, .73, .39, .79, 'mid_shop'), B(.41, -.55, .76, .40, .88, 'mid_shop'),
        B(-.54, .07, .54, .38, .62, 'mid', 1), B(.52, .37, .78, .39, .74, 'mid_shop', 3),
        B(-.31, .61, .85, .33, .67, 'mid', 2),
    )),
    Block('parallel_slabs', '平行板楼', '开放式住宅组团', 'cold', 'green', (
        B(0, -.56, 1.44, .26, .83, 'slab'), B(0, 0, 1.44, .26, .84, 'slab'),
        B(0, .56, 1.44, .26, .85, 'slab'),
    )),
    Block('staggered_slabs', '错列板楼', '开放式住宅组团', 'humid', 'green', (
        B(-.24, -.57, .99, .30, .87, 'slab'), B(.21, -.01, 1.03, .30, 1.02, 'slab'),
        B(-.22, .57, 1.04, .30, .96, 'slab', 2),
    )),
    Block('point_blocks', '独立点塔', '开放式住宅组团', 'monsoon', 'green', (
        B(-.50, -.48, .42, .44, 1.06, 'point'), B(.48, -.51, .44, .43, 1.20, 'point'),
        B(-.48, .46, .43, .46, 1.15, 'point', 1), B(.46, .45, .47, .47, 1.29, 'point', 2),
    )),
    Block('slabs_and_towers', '板楼与点塔混合', '开放式住宅组团', 'dry', 'green', (
        B(-.60, .04, 1.28, .27, .98, 'slab', 1), B(.03, -.57, .42, .43, 1.15, 'point'),
        B(.55, -.23, .38, .43, 1.31, 'point', 1), B(.31, .52, .83, .36, .76, 'slab', 2),
    )),
    Block('twin_podium', '双塔共用裙楼', '密集高层商住', 'monsoon', 'plaza', (
        B(0, -.01, 1.50, 1.28, 1.66, 'twin'),
    )),
    Block('three_court', '三塔围合', '密集高层商住', 'humid', 'court', (
        B(-.49, -.47, .56, .56, 1.54, 'mixed'), B(.48, -.46, .55, .56, 1.69, 'mixed'),
        B(.00, .52, .66, .51, 1.46, 'mixed', 2),
    )),
    Block('mixed_high_street', '沿街商住塔楼', '密集高层商住', 'dry', 'plaza', (
        B(-.47, -.41, .64, .70, 1.67, 'mixed'), B(.45, -.44, .66, .68, 1.53, 'mixed'),
        B(-.42, .51, .70, .46, .88, 'mid_shop', 2), B(.51, .53, .52, .40, 1.18, 'point'),
    )),
    Block('mixed_heights', '高低楼混合街区', '密集高层商住', 'temperate', 'plaza', (
        B(.42, .12, .65, 1.17, 1.72, 'mixed'), B(-.50, -.51, .58, .50, .74, 'mid_shop'),
        B(-.51, .43, .63, .56, 1.24, 'point', 1),
    )),
    Block('tower_plaza', '独塔与广场', '商务核心', 'temperate', 'plaza', (
        B(-.14, .16, .91, .87, 1.94, 'office'), B(.54, .56, .43, .34, .63, 'mid_shop', 2),
    )),
    Block('twin_offices', '双塔街角', '商务核心', 'dry', 'plaza', (
        B(-.41, -.33, .67, .71, 1.88, 'office'), B(.42, .35, .70, .70, 1.61, 'office', 1),
        B(-.45, .59, .58, .31, .42, 'shop', 2),
    )),
    Block('office_cluster', '紧凑办公楼群', '商务核心', 'monsoon', 'plaza', (
        B(-.46, -.45, .56, .59, 1.88, 'office'), B(.43, -.43, .59, .55, 1.62, 'office'),
        B(-.42, .47, .63, .55, 1.40, 'office', 2), B(.47, .49, .57, .53, 1.59, 'office', 1),
    )),
    Block('works', '厂房组团', '工业仓储园', 'cold', 'industrial', (
        B(-.46, .01, 1.45, .62, .41, 'shed', 1), B(.48, -.49, .62, .51, .37, 'shed'),
        B(.47, .44, .61, .55, .39, 'shed', 2),
    )),
    Block('logistics', '物流仓储', '工业仓储园', 'dry', 'industrial', (
        B(0, .36, 1.54, .77, .43, 'logistics'), B(-.58, -.49, .37, .38, .26, 'logistics', 2),
        B(.58, -.52, .35, .38, .23, 'logistics', 1),
    )),
    Block('works_and_warehouses', '厂库混合园区', '工业仓储园', 'humid', 'industrial', (
        B(-.47, .00, 1.45, .59, .53, 'shed', 1), B(.42, .39, .70, .64, .39, 'logistics'),
        B(.40, -.49, .69, .48, .39, 'shop'),
    )),
)
