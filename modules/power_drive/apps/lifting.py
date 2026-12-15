"""Screw jack, rope hoist and travel drives."""

from math import atan, cos, degrees, pi, radians, sin, tan

from ..motor import linear_jn2
from ..spec import App, Output, RATIO, SAFETY, choice, efficiency, number

# ---------------------------------------------------------------- screw jack
THREADS = ('Kare / düz profil', 'Trapez (açılı) profil')
OWN = 'Kendi değerim'
SCREW_FRICTION = {
    'Çelik vida – bronz somun, gresli': .19, 'Çelik vida – bronz somun, kuru': .35,
    'Çelik vida – çelik somun, gresli': .35, 'Çelik vida – çelik somun, kuru': .8,
    'Çelik vida – sfero somun, gresli': .21, 'Çelik vida – sfero somun, kuru': .4,
}

SCREW_FIELDS = (
    number('mass', 'Kaldırılan yük · kg', 2000,
           'Vidayla birlikte yükselen tabla ve yükün toplam ağırlığını girin.'),
    number('speed', 'Kaldırma hızı · m/min', 1, 'Yükün bir dakikada kaç metre yükseleceğini girin.'),
    choice('thread', 'Vida diş biçimi', THREADS, help='Dişin kesitine göre kare veya trapez seçin.'),
    number('flank', 'Diş açısı · °', 30, 'Trapez dişin iki yanağı arasındaki açıyı girin (genellikle 30°).',
           maximum=90),
    number('pitch', 'Vida adımı · mm', 6, 'Yan yana iki diş tepesi arasını mil boyunca ölçün.'),
    number('starts', 'Vida ağız sayısı', 1,
           'Vida ucunda başlayan ayrı diş yollarını sayın. Tek ağızlı vida için 1 girin.'),
    number('pitch_d', 'Vida orta çapı · mm', 37,
           'Vida çizimindeki bölüm çapını kullanın (diş dibi ile diş tepesi arasındaki çap).'),
    choice('pair', 'Vida ve somun', tuple(SCREW_FRICTION) + (OWN,),
           help='Malzeme çiftini ve yağlama durumunu seçin.'),
    number('mu', 'Diş sürtünme katsayısı', '0,2',
           'Kendi değerim seçiliyse vida ve somun için verilen sürtünme katsayısını girin.', maximum=1),
    RATIO, SAFETY, efficiency(),
)


def screw_compute(v):
    mu = v['mu'] if v['pair'] == OWN else SCREW_FRICTION[v['pair']]
    rho = atan(mu / cos(radians(v['flank'] / 2))) if v['thread'] == THREADS[1] else atan(mu)
    lead = v['pitch'] * v['starts']
    alpha = atan(lead / (pi * v['pitch_d']))
    n = v['speed'] / lead * 1000
    torque = v['mass'] * 9.81 * v['pitch_d'] / 2000 * tan(alpha + rho)
    power = torque * n / 9550 * v['safety'] / v['efficiency']
    self_locking = alpha < rho
    screw_eff = tan(alpha) / tan(alpha + rho)
    rows = (('Vida devri · 1/min', n), ('Helis açısı α · °', degrees(alpha)),
            ('Sürtünme açısı ρ · °', degrees(rho)), ('Vida momenti · Nm', torque),
            ('Vida verimi · %', screw_eff * 100),
            ('Kendiliğinden kilitlenme', 'Var (α < ρ)' if self_locking else 'Yok: yük vidayı geri çevirir'))
    warnings = () if self_locking else ('Vida kendiliğinden kilitlenmiyor; fren ya da kilit gerekir.',)
    return Output(power, n * v['ratio'], rows, warnings, efficiency=v['efficiency'])


SCREW = App('screw_jack', 'Vidalı kaldırıcı', 'Vidayla yük kaldırma',
            SCREW_FIELDS, screw_compute,
            '<b>α = atan(s·z/(π·d2))</b>, <b>ρ = atan(μ/cos(β/2))</b> (düz profilde atan μ)<br>'
            '<b>M = m·g·d2/2·tan(α+ρ)</b>, <b>n = v/(s·z)</b><br><b>P = M·n/9550·S/η</b>',
            'Eksenel yatak sürtünmesi ihmal edilir; gerekirse emniyet katsayısıyla karşılayın.')

# ---------------------------------------------------------------- rope hoist
REEVING = {'Tek halat (1 donam)': (1, .95), 'İki donam': (2, .9), 'Dört donam': (4, .8)}

HOIST_FIELDS = (
    number('mass', 'Yük ve kanca ağırlığı · kg', 2000,
           'Yük, kanca bloğu ve kaldırılan halatın toplamını girin.'),
    number('speed', 'Kaldırma hızı · m/s', '0,2', 'Kancanın bir saniyede yükseldiği mesafeyi girin.'),
    number('drum_d', 'Halat tamburu çapı · mm', 300, 'Halatın sarıldığı çapı halat merkezinden ölçün.'),
    choice('reeving', 'Taşıyan halat kolu', tuple(REEVING),
           help='Kanca bloğunu taşıyan halat kollarını sayın. İki kol için iki donam seçin.'),
    RATIO, SAFETY, efficiency('0,9'),
)


def hoist_compute(v):
    k, rope_eff = REEVING[v['reeving']]
    force = v['mass'] * 9.81 / k
    torque = force * v['drum_d'] / 2000
    n_drum = 60000 * v['speed'] / (pi * v['drum_d']) * k
    eta = v['efficiency'] * rope_eff
    power = torque * n_drum / 9550 * v['safety'] / eta
    rows = (('Halat kuvveti · N', force), ('Tambur momenti · Nm', torque), ('Tambur devri · 1/min', n_drum),
            ('Halat donam verimi', rope_eff))
    return Output(power, n_drum * v['ratio'], rows, jn2=linear_jn2(v['mass'], v['speed']), efficiency=eta,
                  velocity=v['speed'], hoist=True)


HOIST = App('hoist', 'Halatlı kaldırıcı', 'Yük kaldırma ve fren',
            HOIST_FIELDS, hoist_compute,
            '<b>F = m·g/k</b>, <b>M = F·D/2</b>, <b>n = 60 000·V/(π·D)·k</b><br>'
            '<b>P = M·n/9550·S/(η·ηd)</b>, fren <b>Mb ≥ 2·P·9550/ns</b><br>'
            'İnişte yük motoru 1,1·ns devrine çıkarır; frenleme yük yönünde olur.',
            'Kanca bloğu ve halat kütlesi yük kütlesine eklenmelidir. İniş hareketinde motor jeneratör '
            'çalışır.', 'braked')

# ---------------------------------------------------------------- travel
DRIVES = ('Tekerden tahrik', 'Halatla çekme', 'Kremayer–pinyon')
ROLLING = {   # rolling lever arm f · cm
    'Çelik ray – çelik teker': .05, 'Dökme demir – dökme demir': .051, 'Çelik – ahşap': .12,
    'Ahşap – ahşap': 6, 'Granit – demir': 8.5, 'Ahşap – demir': 22, 'Çelik – sert kauçuk': .77,
    'Beton – sert kauçuk': 1.5, 'Beton – kauçuk': 2.5,
}
TRACKS = {'İdeal': 1, 'Kirli': 1.15, 'Deforme': 1.3, 'Çok kötü': 1.5}
BEARINGS = {'Bilyalı / makaralı yatak': .005, 'Kaymalı yatak': .1}

TRAVEL_FIELDS = (
    choice('drive', 'Hareket şekli', DRIVES,
           help='Aracın teker, halat ya da düz dişli ray ile nasıl yürüdüğünü seçin.'),
    number('mass', 'Araç ve yük ağırlığı · kg', 3000, 'Araçla birlikte hareket eden her şeyi toplayın.'),
    number('speed', 'Araç hızı · m/s', '0,3', 'Aracın bir saniyede kaç metre gittiğini girin.'),
    number('angle', 'Yol eğimi · °', 0, 'Yatay yol için 0 girin. Eğim varsa derece kullanın.', positive=False,
           minimum=0, maximum=60),
    number('wheel_d', 'Teker çapı · mm', 300, 'Yola basan kısmın dış çapını ölçün.'),
    number('axle_d', 'Teker mili çapı · mm', 80,
           'Milin yataktaki çapını girin. İlk tahmin için teker çapının üçte birini kullanabilirsiniz.'),
    choice('bearing', 'Teker yatağı', tuple(BEARINGS),
           help='Milin rulmanlı mı yoksa kaymalı yataklı mı olduğunu seçin.'),
    choice('pair', 'Yol ve teker', tuple(ROLLING), help='Birbirine değen yol ve teker malzemelerini seçin.'),
    choice('track', 'Yol durumu', tuple(TRACKS),
           help='Kir ve bozukluk tekerin dönmesini zorlaştırır. Rayı veya zemini kontrol edin.'),
    number('drum_d', 'Tambur veya pinyon çapı · mm', 200,
           'Halatla çekmede sarım çapını, dişli rayda küçük dişlinin bölüm çapını girin.'),
    choice('reeving', 'Çeken halat kolu', tuple(REEVING),
           help='Halatla çekmede arabayı çeken halat kollarını sayın.'),
    number('area', 'Rüzgâr alan yüzey · m²', 0,
           'Aracın ve yükün önden görünen alanını girin. Hava direnci hesaba katılmayacaksa 0 girin.',
           positive=False, minimum=0, maximum=50),
    number('drag', 'Hava direnci katsayısı', '0,3',
           'Aracın biçimine bağlı katsayıyı girin (0,1–1,5). Düz ve geniş yüzlerde direnç artar.',
           minimum=.1, maximum=1.5),
    RATIO, SAFETY, efficiency(),
)


def _wheel_torque(v, sign):
    m, dw, al = v['mass'], v['wheel_d'], radians(v['angle'])
    weight = m * 9.81
    rolling = weight * cos(al) * ROLLING[v['pair']] * TRACKS[v['track']] / 100
    slope = sign * weight * sin(al) * dw / 2000
    bearing = weight * BEARINGS[v['bearing']] * v['axle_d'] / 2000
    flange = weight * .005 * dw / 2000
    air = v['drag'] * 1.225 * v['speed'] ** 2 / 2 * v['area'] * dw / 2000
    return rolling + slope + bearing + flange + air, (rolling, slope, bearing, flange, air)


def travel_compute(v):
    up, parts = _wheel_torque(v, 1)
    down, _ = _wheel_torque(v, -1)
    drive, sf, eta = v['drive'], v['safety'], v['efficiency']
    k = 1
    if drive == DRIVES[0]:
        scale, n_out, losses = 1, 60000 * v['speed'] / (pi * v['wheel_d']), 1
    elif drive == DRIVES[1]:
        k = REEVING[v['reeving']][0]
        scale = v['drum_d'] / v['wheel_d'] / k
        n_out = 60000 * v['speed'] / (pi * v['drum_d']) * k
        losses = .98 ** k
    else:
        scale, n_out, losses = v['drum_d'] / v['wheel_d'], 60000 * v['speed'] / (pi * v['drum_d']), .98
    power = up * scale * n_out / 9550 * sf / (eta * losses)
    power_down = down * scale * n_out / 9550 * sf / (eta * losses) if v['angle'] > 0 else None
    force = up / (v['wheel_d'] / 2000)
    rows = (('Yürüme direnci · N', force), ('Yuvarlanma momenti · Nm', parts[0]),
            ('Eğim momenti · Nm', parts[1]), ('Yatak + flanş momenti · Nm', parts[2] + parts[3]),
            ('Rüzgâr momenti · Nm', parts[4]), ('Tahrik mili momenti · Nm', up * scale))
    if power_down is not None:
        rows += (('Geri / aşağı yönde güç · kW', power_down),)
    warnings = ()
    if power_down is not None and power_down < 0:
        warnings = ('Aşağı yönde yük aracı sürüklüyor: motor frenleyerek çalışır, fren seçimi önemli.',)
    return Output(power, n_out * v['ratio'], rows, warnings, jn2=linear_jn2(v['mass'], v['speed']),
                  efficiency=eta, velocity=v['speed'], power_down_kw=power_down)


TRAVEL = App('travel', 'Yürütme (araba, kren)', 'Rayda hareket ve fren',
             TRAVEL_FIELDS, travel_compute,
             'Teker momenti: <b>M = m·g·(cos α·f·c + sin α·Dt/2) + yatak + flanş + rüzgâr</b><br>'
             'Yatak: <b>m·g·μ·dm/2</b>, flanş: <b>m·g·0,005·Dt/2</b>, rüzgâr: <b>Cw·ρ·V²/2·A·Dt/2</b><br>'
             '<b>P = M·n/9550·S/η</b>; halatta ×D/(Dt·k), %2 kayıp/donam; kremayerde ×D/Dt',
             'Aşağı yönde eğim momenti işaret değiştirir; negatif güç yükün aracı sürüklediğini gösterir.',
             'braked')
