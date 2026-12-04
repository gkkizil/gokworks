"""Uniform static fillet-weld checks to EN 1993-1-8:2005, §4.5.1–4.5.3, Table 4.1.

Directional and simplified checks:
https://www.dlubal.com/en-US/support-and-learning/support/knowledge-base/001469
Worked example 7, room-temperature resistance on the JRC slide:
https://eurocodes.jrc.ec.europa.eu/sites/default/files/2022-06/10_Eurocodes_Steel_Workshop_VILA_REAL.pdf#page=107
"""

from dataclasses import dataclass
from math import hypot, isfinite, sqrt

from shared.materials import find
from shared.numbers import parse, parse_range


BETA = {'S235JR': .8, 'S275JR': .85, 'S355JR': .9}
DEFAULT_GAMMA_M2 = 1.25  # Varsayılan, kullanıcı onayı bekliyor.
SOURCE = 'https://www.dlubal.com/en-US/support-and-learning/support/knowledge-base/001469'
SCOPE = ('Ön boyutlandırma · EN 1993-1-8:2005 §4.5.1–4.5.3, Tablo 4.1. '
         'Tek dikişte eş dağılımlı statik yük varsayılır. Standart bütünüyle uygulanmaz. '
         'Eksantriklik, uzun birleşim etkisi, yorulma ve kaynak prosedürü kapsam dışıdır.')
GEOMETRY = ('Çekmede F⊥ pozitiftir. Kayma bileşenleri boğaz düzlemindedir. '
            'Etkin boy tam boğaz ölçüsüne ulaşan kısmı kapsar. '
            'Eş kollu 90° kaynakta, ayak ince levhanın kalınlığıyla sınırlıysa '
            'geometrik üst sınır a = t/√2 olur.')


@dataclass(frozen=True)
class Result:
    material: str
    fu_mpa: float
    fu_source: str
    beta_w: float
    gamma_m2: float
    throat_mm: float
    length_mm: float
    thin_plate_mm: float
    component_forces_n: tuple
    throat_area_mm2: float
    normal_mpa: float
    shear_transverse_mpa: float
    shear_longitudinal_mpa: float
    equivalent_mpa: float
    equivalent_limit_mpa: float
    normal_limit_mpa: float
    directional_ratio: float
    load_n_per_mm: float
    resistance_n_per_mm: float
    simplified_ratio: float
    maximum_throat_mm: float
    warnings: tuple


def calculate(*, material, throat, length, thin_plate, normal_force, transverse_force,
              longitudinal_force, gamma_m2=DEFAULT_GAMMA_M2, fu=''):
    grade = find(material)
    if grade is None or grade.name not in BETA:
        raise ValueError('Malzeme için S235JR, S275JR veya S355JR seçin.')
    beta = BETA[grade.name]
    gamma = parse_range(gamma_m2, 'γM2', minimum=1)
    a = parse_range(throat, 'Boğaz kalınlığı', positive=True)
    weld_length = parse_range(length, 'Etkin dikiş boyu', positive=True)
    plate = parse_range(thin_plate, 'İnce levha kalınlığı', positive=True)
    forces = (parse(normal_force, 'Boğaza dik kuvvet'),
              parse(transverse_force, 'Dikişe dik kayma kuvveti'),
              parse(longitudinal_force, 'Dikişe paralel kayma kuvveti'))
    use_catalog = fu is None or isinstance(fu, str) and not fu.strip()
    tensile = grade.rm_min if use_catalog else parse_range(fu, 'Çekme dayanımı fu', positive=True)
    source = f'Katalog alt sınırı · {grade.source}' if use_catalog else 'Kullanıcı girdisi'
    area = a*weld_length
    factor = sqrt(3)
    equivalent_limit = tensile/gamma/beta
    normal_limit = .9*(tensile/gamma)
    resistance = equivalent_limit/factor*a
    if not all(isfinite(value) and value > 0 for value in (area, equivalent_limit, normal_limit, resistance)):
        raise ValueError('Geometri veya dayanım hesaplama aralığını aşıyor.')
    normal, transverse, longitudinal = (force/area for force in forces)
    equivalent = hypot(normal, factor*transverse, factor*longitudinal)
    directional = max(equivalent/equivalent_limit, max(normal, 0)/normal_limit)
    load_per_mm = hypot(*(force/weld_length for force in forces))
    simplified = load_per_mm/resistance
    if not all(isfinite(value*100) for value in (directional, simplified)):
        raise ValueError('Kuvvetler hesaplama aralığını aşıyor.')
    maximum = plate/sqrt(2)
    warnings = []
    if a < 3:
        warnings.append('Boğaz kalınlığı 3 mm alt sınırının altında.')
    if a > maximum:
        warnings.append('Boğaz kalınlığı bu eş kollu dikiş için geometrik üst sınırı aşıyor.')
    if weld_length < max(30, 6*a):
        warnings.append('Etkin dikiş boyu en az 30 mm ve 6 × a olmalı.')
    return Result(grade.name, tensile, source, beta, gamma, a, weld_length, plate, forces, area,
                  normal, transverse, longitudinal, equivalent, equivalent_limit, normal_limit,
                  directional, load_per_mm, resistance, simplified, maximum, tuple(warnings))
