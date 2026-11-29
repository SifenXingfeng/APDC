"""Units shared by the six development and living-standard tracks."""

from decimal import Decimal
import re


PROGRESS_SCALE = 10
POLITICAL_TRACKS = ('society', 'science', 'defense')
WELFARE_TRACKS = ('food', 'education', 'medical')
WEEKLY_MODIFIERS = frozenset(
    'APDC_eco_' + track + '_weekly' for track in (*POLITICAL_TRACKS, *WELFARE_TRACKS)
)
FIXED_BUILDING_GAIN = (Decimal('0.001') * PROGRESS_SCALE).normalize()


def scale_rate(value):
    return (Decimal(str(value)) * PROGRESS_SCALE).normalize()


def scale_political_rate_text(text):
    pattern = r'(每周(?:社会|科研|国防)发展等级增长：(?:§[GRY])?)([+-]?\d+(?:\.\d+)?)'
    return re.sub(pattern, lambda match: f'{match[1]}{scale_rate(match[2]):+.2f}', text)
