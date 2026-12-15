"""Liquid mixer: power number from the Reynolds number (estimate)."""

from math import inf

from ..spec import App, Output, RATIO, SAFETY, choice, efficiency, number

OWN = 'Kendi değerim'
# Newtonian liquids at room temperature: density kg/m³, viscosity mPa·s
LIQUIDS = {
    'Su': (1000, 1), 'Asetik asit': (1080, 1.15), 'Aseton': (790, .31), 'Amonyak (sıvı)': (770, .1),
    'Benzen': (890, .65), 'Kloroform': (1530, .52), 'Oktan': (703, .54), 'Sodyum (sıvı)': (980, 1.3),
    'Sülfürik asit': (1840, 40),
}
# Non-Newtonian: density, a, b with μ = a·(11·n/60)^b mPa·s (b = 0: constant)
SLURRIES = {
    '%4 kâğıt hamuru': (1200, 20020, -.425), '%14 kâğıt hamuru': (1400, 159, -.65),
    '%25 kâğıt hamuru': (1600, 1440, -.815), 'Muz püresi': (977, 6510, -.542),
    'Elma püresi': (1100, 500, -.355), 'Bal': (1600, 5610, 0), '%30 krema': (1600, 14, 0),
    'Domates püresi': (1400, 223, -.41),
}
FLUIDS = tuple(LIQUIDS) + tuple(SLURRIES) + (OWN,)
_LOW = (3, 4, 5, 8, 10, 20, 40, 60, 80)
IMPELLERS = {
    'Altı düz kanatlı türbin': tuple(zip(_LOW + (100, 600, 2000, inf),
                                         (20, 15, 10, 8, 6, 5, 4, 3.5, 3, 2.8, 2.3, 2.5, 3))),
    'Altı kanatlı diskli türbin': tuple(zip(_LOW + (100, 600, 2000, 4000, inf),
                                            (30, 27, 18, 15, 10, 8, 5, 4, 3.8, 3.7, 3.7, 4, 4.5, 5))),
    'Altı kanatlı 45° eğik türbin': tuple(zip(_LOW + (150, 300, 600, 4000, inf),
                                              (20, 15, 10, 8, 7, 6, 4, 3.5, 2.5, 2, 1.8, 1.5, 1.3, 1.1))),
    'Pervane, hatve = 2 × çap': tuple(zip(_LOW + (150, 300, 1000, 4000, inf),
                                          (20, 15, 10, 8, 5.8, 5, 3, 2, 1.8, 1.5, 1.2, 1.1, 1, .9))),
    'Pervane, hatve = çap': tuple(zip(_LOW + (150, 300, 1000, 4000, inf),
                                      (18, 13, 9, 7, 4.5, 4, 2, 1.5, 1.1, 1, .8, .6, .5, .4))),
}

FIELDS = (
    choice('fluid', 'Sıvı türü', FLUIDS, help='Sıvı listede yoksa Kendi değerim seçeneğini kullanın.'),
    number('density', 'Sıvı yoğunluğu · kg/m³', 1000,
           'Kendi değerim seçiliyse bir metreküp sıvının kaç kilo geldiğini girin.'),
    number('viscosity', 'Sıvı kıvamı · mPa·s', 1,
           'Kendi değerim seçiliyse çalışma sıcaklığındaki dinamik viskoziteyi girin (su için yaklaşık 1).'),
    choice('impeller', 'Kanat tipi', tuple(IMPELLERS),
           help='Türbin veya pervaneyi kanat şekline ve eğimine göre seçin.'),
    number('impeller_d', 'Karıştırıcı çapı · mm', 400,
           'Kanat uçlarının dönerken çizdiği dairenin çapını girin.'),
    number('tank_d', 'Kazan iç çapı · mm', 1000, 'Kazanın karşılıklı iç duvarları arasını merkezden ölçün.'),
    number('mixer_n', 'Karıştırıcı devri · 1/min', 120, 'Kanatların dakikada kaç tur atacağını girin.'),
    RATIO, SAFETY, efficiency(),
)

FORMULAS = ('Reynolds sayısı: <b>Re = Da²·n·ρ/μ</b> (n 1/s)<br>'
            'Güç sayısı Np: karıştırıcı tipine ve Re değerine göre tablodan<br>'
            '<b>P = Np·ρ·n³·Da⁵·S/η</b><br>'
            'Newtonyen olmayan sıvı: <b>μ = a·(11·n/60)^b</b> (Metzner–Otto kayma hızı)')


def power_number(impeller, re):
    return next(np for limit, np in IMPELLERS[impeller] if re < limit)


def compute(v):
    fluid, n = v['fluid'], v['mixer_n']
    if v['impeller_d'] >= v['tank_d']:
        raise ValueError('Karıştırıcı çapı kazan çapından küçük olmalı.')
    if fluid in LIQUIDS:
        rho, mu = LIQUIDS[fluid]
    elif fluid in SLURRIES:
        rho, a, b = SLURRIES[fluid]
        mu = a * (11 * n / 60) ** b
    else:
        rho, mu = v['density'], v['viscosity']
    da = v['impeller_d'] / 1000
    re = da ** 2 * n / 60 * rho / (mu / 1000)
    if re < 2:
        raise ValueError(f'Reynolds sayısı {re:.2f}: çok viskoz akış, güç sayısı tablosunun dışında.')
    np_ = power_number(v['impeller'], re)
    power = np_ * rho * (n / 60) ** 3 * da ** 5 / 1000 * v['safety'] / v['efficiency']
    regime = 'laminer' if re < 10 else 'geçiş' if re < 10000 else 'türbülanslı'
    warnings = ('Sonuç bir tahmindir; bölme levhası, sıvı seviyesi ve kazan biçimi gücü değiştirir.',)
    rows = (('Yoğunluk · kg/m³', rho), ('Viskozite · mPa·s', mu), ('Reynolds sayısı Re', re),
            ('Akış', regime), ('Güç sayısı Np', np_),
            ('Önerilen kanat genişliği · mm', v['impeller_d'] / (5 if 'diskli' in v['impeller'] else 8)),
            ('Önerilen bölme levhası genişliği · mm',
             v['tank_d'] / (10 if v['impeller'].startswith('Pervane') else 12)))
    return Output(power, n * v['ratio'], rows, warnings, efficiency=v['efficiency'])


APP = App('mixer', 'Sıvı karıştırıcı', 'Türbin ve pervane gücü',
          FIELDS, compute, FORMULAS,
          'Bölme levhalı, karıştırıcı çapı kadar sıvı yüksekliği olan silindirik kazan kabul edilir. '
          'Sonuç bir tahmindir.')
