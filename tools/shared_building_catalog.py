"""Approved shared-slot buildings and their model sources."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Building:
    source: str
    name: str
    english: str
    cost: int
    cap: int
    track: str = ''
    boosts: str = ''
    factory: str = ''
    coastal: bool = False

    @property
    def key(self):
        return 'APDC_' + self.source.replace('medical_center_reference', 'medical_center')

    @property
    def special(self):
        return self.cap == 1


BUILDINGS = (
    Building('supercomputer_complex', '超级计算机组', 'Supercomputer Complex', 20000, 1, boosts='research_center'),
    Building('medical_complex', '医疗综合体', 'Medical Complex', 20000, 1, boosts='medical_center'),
    Building('civilian_industrial_complex', '民用工业复合体', 'Civilian Industrial Complex', 20000, 1, factory='industrial_complex'),
    Building('military_industrial_complex', '军用工业复合体', 'Military Industrial Complex', 20000, 1, factory='arms_factory'),
    Building('dockyard_industrial_complex', '船坞工业复合体', 'Dockyard Industrial Complex', 20000, 1, factory='dockyard', coastal=True),
    Building('basic_education_research_center', '基础教育研究中心', 'Basic Education Research Center', 20000, 1, boosts='basic_education_school'),
    Building('officer_education_base', '军官教育基地', 'Officer Education Base', 20000, 1, boosts='officer_school'),
    Building('academy_of_social_sciences', '社会科学院', 'Academy of Social Sciences', 20000, 1, boosts='social_sciences_school'),
    Building('special_economic_zone', '经济特区', 'Special Economic Zone', 20000, 1, boosts='office_park'),
    Building('agricultural_research_center', '农业研究中心', 'Agricultural Research Center', 20000, 1, boosts='agricultural_park'),
    Building('mining_hub', '矿业中枢', 'Mining Hub', 20000, 1),
    Building('government_building', '政府大楼', 'Government Building', 20000, 1, boosts='administrative_hub'),
    Building('basic_education_school', '基础教育学校', 'Basic Education School', 7200, 10, track='education'),
    Building('officer_school', '军官学校', 'Officer School', 10800, 5, track='defense'),
    Building('social_sciences_school', '社科学校', 'Social Sciences School', 10800, 5, track='society'),
    Building('research_center', '科研中心', 'Research Center', 10800, 5, track='science'),
    Building('medical_center_reference', '医疗中心', 'Medical Center', 7200, 10, track='medical'),
    Building('office_park', '办公园区', 'Office Park', 7200, 10, track='finance'),
    Building('agricultural_park', '农业园区', 'Agricultural Park', 7200, 10, track='food'),
    Building('administrative_hub', '行政中枢', 'Administrative Hub', 7200, 10, track='political_power'),
)

SPECIAL_GROUP = 'APDC_specialized_buildings'
PRIVATE_ICON_FRAMES = {'civ': 52, 'mil': 53}
NEW_ICON_FRAMES = {'APDC_government_building': 54, 'APDC_administrative_hub': 55}
GRID_ICON_FRAMES = {'energy_infrastructure': 56, 'industrial_infrastructure': 57}
POLITICAL_POWER_PER_HUB = 0.02
SPECIAL_KEYS = tuple(b.key for b in BUILDINGS if b.special) + ('stronghold_network',)
OUTPUTS = {b.track: b for b in BUILDINGS if b.track}
NORMAL_TEXTURE = 'APDC_shared_building_normal.dds'
SPECULAR_TEXTURE = 'APDC_shared_building_specular.dds'
GLASS_TEXTURE = 'APDC_shared_building_glass.dds'
ROOF_FLAG_SHADER = 'PdxMeshStandard'
