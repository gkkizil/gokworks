"""Uniform static fillet-weld checks to EN 1993-1-8:2005, §4.5.1–4.5.3, Table 4.1.

The user gives what is known on the shop floor: the weld size as throat a or
leg z, the length and number of welds, and the force along and across the
weld. For an equal-leg 90° fillet a force across the weld acts at 45° to the
throat, so σ⊥ = τ⊥ = F⊥/(√2·a·ΣL); a force along the weld gives τ∥ = F∥/(a·ΣL).

Directional and simplified checks:
https://www.dlubal.com/en-US/support-and-learning/support/knowledge-base/001469
Worked example 7, room-temperature resistance on the JRC slide:
https://eurocodes.jrc.ec.europa.eu/sites/default/files/2022-06/10_Eurocodes_Steel_Workshop_VILA_REAL.pdf#page=107
"""

from dataclasses import dataclass
from math import ceil, hypot, isfinite, sqrt

from shared.materials import find
from shared.numbers import parse, parse_range


BETA = {'S235JR': .8, 'S275JR': .85, 'S355JR': .9}
DEFAULT_GAMMA_M2 = 1.25  # EN 1993-1-8 önerilen değeri; ulusal ek farklı olabilir.
SIZE_KINDS = ('Boğaz a', 'Bacak z')
# Force units the user may type in; kg means the weight of that mass (standard gravity).
FORCE_UNITS = {'kN': 1000.0, 'kg': 9.80665, 'N': 1.0}
# Welding processes with their ISO 4063 reference numbers. EN 1993-1-8 gives a fillet weld the
# same design resistance whatever the process, provided the filler metal matches the parent
# metal (§4.2); the process only adds the notes below.
PROCESSES = {
    'MAG · gazaltı, dolu tel': ('135', 'Yapı çeliğinde en yaygın gazaltı yöntemi (aktif gaz: CO₂ veya Ar/CO₂ karışımı).'),
    'MAG · gazaltı, özlü tel': ('136', 'Özlü telle gazaltı; yüksek dolgu hızı, cüruf temizlenir.'),
    'MIG · gazaltı, soy gaz': ('131', 'Soy gazla (Ar, He) gazaltı. Daha çok alüminyumda; '
                               'karbon çeliğinde gazaltı genelde MAG (135) olur.'),
    'Örtülü elektrot (elektrik ark)': ('111', 'Şantiyede ve her pozisyonda kullanılır; '
                                       'elektrot ana malzemeye uygun seçilmeli ve kuru tutulmalı.'),
    'TIG · tungsten elektrot': ('141', 'İnce levha ve kök paso için temiz, yavaş yöntem.'),
    'Tozaltı': ('121', 'Uzun, düz dikişlerde otomatik. Derin nüfuziyet ancak deneyle '
                       'kanıtlanırsa ek boğaz sayılır (EN 1993-1-8 §4.5.2(3)); burada sayılmaz.'),
    'Lazer': ('52', 'Dar, derin dikiş; bacak ölçüsü küçük kalır. Derin nüfuziyet burada '
                    'sayılmaz, boğaz görünen köşe kaynağından ölçülür.'),
    'Lazer hibrit (lazer + MAG)': ('52 + 135', 'Lazer derinliği ile MAG dolgusu birlikte. '
                                               'Derin nüfuziyet burada sayılmaz.'),
    'Plazma': ('15', 'Plazma ark kaynağı; ince ve orta kalınlıkta kullanılır.'),
}
PROCESS_NOTE = ('Kaynak yöntemi köşe kaynağının hesap dayanımını değiştirmez: dolgu metali ana '
                'malzemeye uygunsa (EN 1993-1-8 §4.2) bütün yöntemlerde aynı formül geçerlidir.')
SOURCE = 'https://www.dlubal.com/en-US/support-and-learning/support/knowledge-base/001469'
SCOPE = ('Ön boyutlandırma · EN 1993-1-8:2005 §4.5.1–4.5.3, Tablo 4.1. '
         'Tek dikişte eş dağılımlı statik yük varsayılır. Standart bütünüyle uygulanmaz. '
         'Eksantriklik, uzun birleşim etkisi, yorulma ve kaynak prosedürü kapsam dışıdır.')
GEOMETRY = ('Eş kollu, 90° köşe kaynağı: boğaz a = z / √2 ≈ 0,7·z. '
            'Dikişe dik kuvvet boğaza 45° gelir: σ⊥ = τ⊥ = F⊥ / (√2·a·ΣL). '
            'Dikiş boyunca kuvvet: τ∥ = F∥ / (a·ΣL). '
            'Dik kuvvet her zaman çekme kabul edilir (güvenli taraf). '
            'Ayak ince levhanın kalınlığıyla sınırlıysa geometrik üst sınır a = t/√2 olur.')


@dataclass(frozen=True)
class Result:
    material: str
    process: str
    fu_mpa: float
    fu_source: str
    beta_w: float
    gamma_m2: float
    throat_mm: float
    leg_mm: float
    length_mm: float
    count: int
    force_unit: str
    total_length_mm: float
    thin_plate_mm: float
    along_n: float
    across_n: float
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
    capacity_n: float
    required_throat_mm: float
    required_length_mm: float
    maximum_throat_mm: float
    warnings: tuple

    @property
    def total_force_n(self):
        return hypot(self.along_n, self.across_n)

    def force(self, newton):
        """A force in newtons, in the unit the user typed."""
        return newton/FORCE_UNITS[self.force_unit]

    @property
    def process_code(self):
        """ISO 4063 reference number of the chosen process."""
        return PROCESSES[self.process][0]

    @property
    def throat_fits(self):
        """The suggested throat still fits on the thinner plate (equal legs, 90°)."""
        return self.required_throat_mm <= self.maximum_throat_mm

    @property
    def ok(self):
        """EN 1993-1-8 §4.5.3.1: either method may be used; the directional one is the finer."""
        return self.directional_ratio <= 1


def round_up(value, step=.5):
    return ceil(value/step - 1e-9)*step


def calculate(*, material, process=next(iter(PROCESSES)), size_kind=SIZE_KINDS[0], size, length, count='1', thin_plate,
              along_force, across_force, force_unit='N', gamma_m2=DEFAULT_GAMMA_M2, fu=''):
    grade = find(material)
    if grade is None or grade.name not in BETA:
        raise ValueError('Malzeme için S235JR, S275JR veya S355JR seçin.')
    if process not in PROCESSES:
        raise ValueError('Listeden bir kaynak yöntemi seçin.')
    if size_kind not in SIZE_KINDS:
        raise ValueError('Kaynak ölçüsü için boğaz a veya bacak z seçin.')
    beta = BETA[grade.name]
    gamma = parse_range(gamma_m2, 'γM2', minimum=1)
    measured = parse_range(size, 'Kaynak ölçüsü', positive=True)
    a = measured if size_kind == SIZE_KINDS[0] else measured/sqrt(2)
    weld_length = parse_range(length, 'Dikiş boyu', positive=True)
    welds = parse_range(count, 'Dikiş sayısı', minimum=1, maximum=20)
    if welds != int(welds):
        raise ValueError('Dikiş sayısı tam sayı olmalı.')
    welds = int(welds)
    plate = parse_range(thin_plate, 'İnce levha kalınlığı', positive=True)
    if force_unit not in FORCE_UNITS:
        raise ValueError('Yük birimi için kN veya kg seçin.')
    along = parse(along_force, 'Boyuna yük')*FORCE_UNITS[force_unit]
    across = parse(across_force, 'Dik yük')*FORCE_UNITS[force_unit]
    use_catalog = fu is None or isinstance(fu, str) and not fu.strip()
    tensile = grade.rm_min if use_catalog else parse_range(fu, 'Çekme dayanımı fu', positive=True)
    source = f'Katalog alt sınırı · {grade.source}' if use_catalog else 'Kullanıcı girdisi'

    total_length = welds*weld_length
    area = a*total_length
    factor = sqrt(3)
    equivalent_limit = tensile/gamma/beta
    normal_limit = .9*(tensile/gamma)
    resistance = equivalent_limit/factor*a
    if not all(isfinite(value) and value > 0 for value in (area, equivalent_limit, normal_limit, resistance)):
        raise ValueError('Geometri veya dayanım hesaplama aralığını aşıyor.')
    longitudinal = abs(along)/area
    normal = transverse = abs(across)/(sqrt(2)*area)
    equivalent = hypot(normal, factor*transverse, factor*longitudinal)
    directional = max(equivalent/equivalent_limit, normal/normal_limit)
    load_per_mm = hypot(along, across)/total_length
    simplified = load_per_mm/resistance
    if not all(isfinite(value*100) for value in (directional, simplified)):
        raise ValueError('Kuvvetler hesaplama aralığını aşıyor.')
    # Both stresses scale with 1/a and with 1/L, so the ratio tells the size that would just pass.
    force = hypot(along, across)
    capacity = force/directional if directional else 0.0
    required_throat = max(3.0, round_up(a*directional))
    required_length = max(30.0, 6*a, ceil(weld_length*directional))
    maximum = plate/sqrt(2)
    warnings = []
    if PROCESSES[process][0] == '131':
        warnings.append('Bu malzemeler karbon çeliği: gazaltında genelde MAG (135) kullanılır; '
                        'MIG soy gazla daha çok alüminyumda tercih edilir.')
    if a < 3:
        warnings.append('Boğaz kalınlığı 3 mm alt sınırının altında.')
    if a > maximum:
        warnings.append('Boğaz kalınlığı bu eş kollu dikiş için geometrik üst sınırı aşıyor.')
    if weld_length < max(30, 6*a):
        warnings.append('Etkin dikiş boyu en az 30 mm ve 6 × a olmalı.')
    if weld_length > 150*a:
        warnings.append('Dikiş boyu 150 × a üstünde: uzun birleşim azaltması (EN 1993-1-8 §4.11) '
                        'hesaba katılmadı.')
    return Result(grade.name, process, tensile, source, beta, gamma, a, a*sqrt(2), weld_length, welds, force_unit, total_length,
                  plate, along, across, area, normal, transverse, longitudinal, equivalent, equivalent_limit,
                  normal_limit, directional, load_per_mm, resistance, simplified, capacity, required_throat,
                  required_length, maximum, tuple(warnings))
