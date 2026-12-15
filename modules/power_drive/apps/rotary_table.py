"""Rotary table on an axial bearing or on support wheels."""

from math import pi

from ..spec import App, Output, RATIO, SAFETY, choice, efficiency, number

SUPPORTS = ('Eksenel yatak', 'Destek tekerleri')
DRIVES = ('Merkezden', 'Yandan (çevre dişlisi / kasnak)', 'Destek tekerinden')
LOAD_POSITIONS = {'Yük merkezde': .5, 'Yük merkez dışında': 1}
BEARINGS = {'Bilyalı / makaralı yatak': .005, 'Kaymalı yatak': .1}
WHEEL_PAIRS = {'Çelik / çelik': .5, 'Çelik / plastik': 2, 'Çelik / lastik': 7}

FIELDS = (
    choice('support', 'Tabla desteği', SUPPORTS,
           help='Tablanın yükünü ortadaki yatak mı yoksa çevredeki tekerler mi taşıyor, seçin.'),
    choice('drive', 'Döndürme noktası', DRIVES,
           help='Motorun tablayı nereden çevirdiğini seçin. Tekerden sürmek için tekerli destek gerekir.'),
    number('table_d', 'Tabla çapı · mm', 1500, 'Tablanın dış çapını ölçün.'),
    number('table_m', 'Boş tabla ağırlığı · kg', 400, 'Üzerinde yük yokken dönen tablanın ağırlığını girin.'),
    number('load_m', 'Yük ağırlığı · kg', 1000, 'Tabla üzerindeki parçaların toplam ağırlığını girin.',
           positive=False, minimum=0),
    choice('load_pos', 'Yükün yeri', tuple(LOAD_POSITIONS),
           help='Yükün ağırlık merkezi dönme eksenindeyse merkezde seçeneğini kullanın.'),
    number('load_d', 'Yükün dönme çapı · mm', 1000,
           'Merkezdeyse yükün çapını, değilse ağırlık merkezinin çizdiği dairenin çapını girin.'),
    number('table_n', 'Tabla devri · 1/min', 2, 'Tablanın dakikada kaç tur atacağını girin.'),
    number('accel_t', 'Hızlanma süresi · s', 1,
           'Duran tablanın istenen devre kaç saniyede çıkacağını girin (en fazla 5).', maximum=5),
    choice('bearing', 'Yatak türü', tuple(BEARINGS),
           help='Dönen parçayı taşıyan rulman veya kaymalı yatağı seçin.'),
    number('axial_d', 'Alt yatak çapı · mm', 300,
           'Orta destekli tablada yükü alttan taşıyan eksenel yatağın çapını girin.'),
    number('wheel_d', 'Destek tekeri çapı · mm', 150, 'Tekerli tablada taşıyıcı tekerin dış çapını girin.'),
    number('wheel_bearing_d', 'Teker yatak çapı · mm', 40,
           'Taşıyıcı tekerin rulman veya burcunun oturduğu mil çapını ölçün.'),
    number('wheel_track_d', 'Teker izi çapı · mm', 1200,
           'Tekerlerin tablanın altında bıraktığı dairesel izin çapını ölçün.'),
    choice('wheel_pair', 'Teker ve tabla', tuple(WHEEL_PAIRS),
           help='Birbirine değen iki yüzeyin malzemesini seçin.'),
    number('ring_d', 'Tabla dişlisi çapı · mm', 1400,
           'Yandan döndürmede büyük dişlinin bölüm çapını veya büyük kasnağın çalışma çapını girin.'),
    number('pinion_d', 'Küçük dişli çapı · mm', 140,
           'Yandan döndürmede küçük dişlinin bölüm çapını veya küçük kasnağın çalışma çapını girin.'),
    RATIO, SAFETY, efficiency(),
)

FORMULAS = ('Atalet: <b>J = ½·mt·(d1/2000)² + k·ml·(dl/2000)²</b> (k = 0,5 merkezde, 1 merkez dışında)<br>'
            'Hızlanma gücü: <b>Pa = J·nt² / (91 200·ta)·S/η</b><br>'
            'Eksenel yatak: <b>M = (ml+mt)·g·μ·d4/2000</b>, <b>Ps = M·nt/9550·S/η</b><br>'
            'Destek tekeri: <b>F = (ml+mt)·g·(2/d7·(μ·d8/2 + f) + 0,005)</b>, '
            '<b>Ps = F·π·d9·nt/60 000·S/η</b><br>'
            '<b>P = Ps + Pa</b>')


def compute(v):
    support, drive = v['support'], v['drive']
    if drive == DRIVES[2] and support != SUPPORTS[1]:
        raise ValueError('Destek tekerinden tahrik yalnız destek tekerli tablada seçilebilir.')
    mt, ml, nt, eta, sf = v['table_m'], v['load_m'], v['table_n'], v['efficiency'], v['safety']
    k = LOAD_POSITIONS[v['load_pos']]
    if v['load_d'] > v['table_d']:
        raise ValueError('Yük çapı tabla çapından büyük olamaz.')
    j = .5 * (v['table_d'] / 2000) ** 2 * mt + (v['load_d'] / 2000) ** 2 * ml * k
    p_accel = j * nt ** 2 / v['accel_t'] / eta / 91203 * sf
    mu = BEARINGS[v['bearing']]
    if support == SUPPORTS[0]:
        torque = (ml + mt) * 9.81 * mu * v['axial_d'] / 2000
        p_static = torque * nt / 9550 * sf / eta
        friction = ('Yatak sürtünme momenti · Nm', torque)
    else:
        f = WHEEL_PAIRS[v['wheel_pair']]
        force = (ml + mt) * 9.81 * (2 / v['wheel_d'] * (mu * v['wheel_bearing_d'] / 2 + f) + .005)
        speed = pi * v['wheel_track_d'] / 1000 * nt / 60
        p_static = force * speed / 1000 * sf / eta
        friction = ('Tekerlerdeki direnç kuvveti · N', force)
    n_out = nt * v['ratio']
    if drive == DRIVES[1]:
        n_out *= v['ring_d'] / v['pinion_d']
    elif drive == DRIVES[2]:
        n_out *= v['wheel_track_d'] / v['wheel_d']
    rows = (('Tabla ve yük ataleti J · kg·m²', j), friction,
            ('Sürtünme gücü · kW', p_static), ('Hızlanma gücü · kW', p_accel))
    return Output(p_static + p_accel, n_out, rows, jn2=j * nt ** 2, efficiency=eta)


APP = App('rotary_table', 'Döner tabla', 'Yükü eksende döndürme',
          FIELDS, compute, FORMULAS,
          'Hızlanma gücü sabit ivmeyle tam devre çıkış için alınır. Tekerli tablada güç tekerlerin '
          'dolaştığı çaptaki hızla hesaplanır; tahrik yeri yalnız devri değiştirir.', 'start')
