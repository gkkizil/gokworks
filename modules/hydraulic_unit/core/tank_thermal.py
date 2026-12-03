"""Kalma süresi hacmi ve kararlı P=kAΔT tank ısı bilançosu.

Alt yüzey kapalı kabul edilir: açık üst + dört yan yüzey. Gerçek montaj,
boya, havalandırma ve yağ özellikleri için kullanıcı katsayısı gerekir.
"""
from .models import Thermal
from .validation import number, choice, InputError


def thermal_result(t: Thermal, pump_flow: float, average_loss: float, *,
                   oil_drawdown: float = 0., oil_gain: float = 0.) -> dict:
    choice(t.installation, ('stationary','mobile'), 'thermal.installation')
    for key in ('residence_time','length','width','height','heat_transfer','ambient','target'):
        number(getattr(t, key), 'thermal.' + key)
    number(pump_flow, 'pump_flow', zero=True); number(average_loss, 'average_loss', zero=True)
    number(t.fill_fraction, 'thermal.fill_fraction')
    if t.fill_fraction > 1:
        raise InputError('thermal.fill_fraction', 'Doluluk oranı en çok 1 olmalı.')
    if t.target <= t.ambient:
        raise InputError('thermal.target', 'Hedef sıcaklık ortamdan yüksek olmalı.')
    number(oil_drawdown, 'thermal.oil_drawdown', zero=True)
    number(oil_gain, 'thermal.oil_gain', zero=True)
    area = t.length * t.width + 2 * t.height * (t.length + t.width)
    gross_volume = t.length * t.width * t.height
    filled_volume = gross_volume * t.fill_fraction
    required_volume = pump_flow * t.residence_time
    return dict(required_volume=required_volume, required_initial_oil_volume=required_volume + oil_drawdown,
                gross_volume=gross_volume, usable_volume=filled_volume,
                minimum_oil_volume=filled_volume - oil_drawdown,
                maximum_oil_volume=filled_volume + oil_gain,
                exposed_area=area, average_loss=average_loss,
                equilibrium_temperature=t.ambient + average_loss / (t.heat_transfer * area),
                cooler_power=max(0., average_loss - t.heat_transfer * area * (t.target - t.ambient)))
