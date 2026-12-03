"""Preliminary tightening load for one full-shank steel bolt.

VDI 2230 Blatt 1:2015, §5.4.2.1 (settlement), §5.4.3.1 (torque) and §5.5.1
(assembly stress, Wp = πds³/12 and selected yield utilization):
https://www.vdi.de/en/home/vdi-standards/details/vdi-2230-blatt-1-systematic-calculation-of-highly-stressed-bolted-joints-joints-with-one-cylindrical-bolt
Bossard F.052–F.054 (torque/preload and scatter), F.046 (bearing diameters):
https://media.bossard.com/-/media/bossard-group/website/documents/technical-resources/en/f_047_en.pdf
https://media.bossard.com/global-en/-/media/bossard-group/website/documents/technical-resources/en/f-040-en.pdf#page=2
"""

from dataclasses import dataclass
from math import hypot, isfinite, pi, sqrt

from modules.bolt.rules import thread_geometry
from modules.bolt_torque.rules import DEFAULT_K, LARGE_88, STRENGTHS, torque_for_preload
from shared.numbers import parse_range


ALPHA_DEFAULT = 1.6  # Varsayılan, kullanıcı onayı bekliyor (tork anahtarı).
SOURCE = 'https://media.bossard.com/-/media/bossard-group/website/documents/technical-resources/en/f_047_en.pdf'
SCOPE = ('Ön boyutlandırma · VDI 2230 Blatt 1:2015. Standart bütünüyle uygulanmaz. '
         'Bağlantı rijitliği modellemesi, işletme yükleri ve yorulma kapsam dışıdır.')
ASSUMPTIONS = ('Akma yüzdesi, montajdaki çekme ve diş burulmasının eşdeğer gerilmesine uygulanır. '
               'Sürtünme ve DKm gerçek bağlantıyı temsil etmelidir. Boş DKm alanı, varsa Bossard '
               'F.046 ISO 4014/4017 ve orta boşluk deliği tablosunu kullanır. '
               'Oturma kaybı Fz = fz/δ toplam esneklik üzerinden tahmin edilir. '
               'Oturma girilmezse kayıp sıfır alınır.')

# F.046: dw min and dh (ISO 273 medium) for ISO hex-head bolts, in mm.
BEARING_DIMS = {
    'M4': (5.9, 4.5), 'M5': (6.9, 5.5), 'M6': (8.9, 6.6), 'M8': (11.6, 9),
    'M10': (14.63, 11), 'M12': (16.63, 13.5), 'M14': (19.64, 15.5),
    'M16': (22.5, 17.5), 'M18': (25.3, 20), 'M20': (28.2, 22),
    'M22': (31.71, 24), 'M24': (33.6, 26), 'M27': (38, 30), 'M30': (42.7, 33),
}


@dataclass(frozen=True)
class Result:
    yield_mpa: float
    preload_percent: float
    pitch_mm: float
    pitch_diameter_mm: float
    bearing_diameter_mm: float
    bearing_from_table: bool
    mu_thread: float
    mu_bearing: float
    alpha_range: tuple
    settlement_um: float
    compliance_um_kn: float | None
    preload_n: float
    minimum_range_n: tuple
    settlement_loss_n: float
    retained_minimum_range_n: tuple
    torque_nm: float
    equivalent_k: float
    quick_k: float
    quick_torque_nm: float


def table_bearing_diameter(metric):
    dims = BEARING_DIMS.get(metric)
    return sum(dims)/2 if dims else None


def calculate(*, metric, grade, thread_series, pitch, preload_percent=70, mu_thread=.12, mu_bearing=.12,
              bearing_diameter='', alpha_low=ALPHA_DEFAULT, alpha_high='', settlement=0, compliance='',
              quick_k=DEFAULT_K['Kuru']):
    d, pitch = thread_geometry(metric, thread_series, pitch)
    if grade in ('4.6', '5.6'):
        yield_stress = 240. if grade == '4.6' else 300.
    elif grade in STRENGTHS:
        yield_stress = (LARGE_88 if grade == '8.8' and d > 16 else STRENGTHS[grade]).mpa
    else:
        raise ValueError('Ön yük hesabı için geçerli bir çelik cıvata sınıfı seçin.')
    percent = parse_range(preload_percent, 'Akma yüzdesi', minimum=0, maximum=100)
    mu_g = parse_range(mu_thread, 'Diş sürtünmesi μG', minimum=0)
    mu_k = parse_range(mu_bearing, 'Baş altı sürtünmesi μK', minimum=0)
    from_table = bearing_diameter is None or not str(bearing_diameter).strip()
    if from_table:
        bearing_diameter = table_bearing_diameter(metric)
        if bearing_diameter is None:
            raise ValueError('Bu çap için baş altı ortalama sürtünme çapı DKm değerini girin.')
    dk = parse_range(bearing_diameter, 'Baş altı ortalama çapı DKm', positive=True)
    alpha_min = parse_range(alpha_low, 'Alt sıkma faktörü αA', minimum=1)
    alpha_max = (alpha_min if alpha_high is None or not str(alpha_high).strip() else
                 parse_range(alpha_high, 'Üst sıkma faktörü αA', minimum=alpha_min))
    settled = parse_range(settlement, 'Oturma miktarı', minimum=0)
    flexibility = None
    if settled or compliance is not None and str(compliance).strip():
        flexibility = parse_range(compliance, 'Toplam esneklik', positive=True)
    loss = settled/flexibility*1000 if settled else 0.
    k_quick = parse_range(quick_k, 'Hızlı tork katsayısı K', positive=True)

    d2 = d-.649519*pitch
    ds = d-.938194*pitch
    area = pi/4*ds**2
    polar_modulus = pi/12*ds**3
    thread_lever = .16*pitch + .58*d2*mu_g
    lever = thread_lever + dk/2*mu_k
    stress_per_newton = hypot(1/area, sqrt(3)*(thread_lever/polar_modulus))
    preload = (percent/100*yield_stress)/stress_per_newton
    k_equivalent = lever/d
    torque = preload/1000*lever
    if not all(isfinite(value) for value in (lever, stress_per_newton, loss, torque, k_equivalent)):
        raise ValueError('Sürtünme, oturma veya moment hesaplama aralığını aşıyor.')
    minimum = (preload/alpha_max, preload/alpha_min)
    remaining = tuple(max(0., value-loss) for value in minimum)
    return Result(yield_stress, percent, pitch, d2, dk, from_table, mu_g, mu_k, (alpha_min, alpha_max),
                  settled, flexibility, preload, minimum, loss, remaining, torque, k_equivalent,
                  k_quick, torque_for_preload(preload, d, k_quick))
