"""Power and speed calculation for drive applications, motor and brake selection.

Pure Python, no Qt. `evaluate` parses raw form values of one application,
computes the steady requirement and adds motor selection, reducer torque and
ratio, start time or braked start/stop where the application has them.
"""

from dataclasses import dataclass

from .apps import APPS, BY_KEY
from .motor import (BRAKES, BRAKING, MOTOR_SPEEDS, STANDARD_POWERS, braked_drive, motor_data, select_power,
                    start_time)
from .spec import Output

AUTO = 'Otomatik'
# Load class by inertia factor Fi = J_load,motor / J_motor (gear-motor service-factor tables)
LOAD_CLASSES = ((.25, 'U · düzgün yük'), (3, 'M · orta darbeli yük'), (float('inf'), 'H · darbeli yük'))

__all__ = ('APPS', 'AUTO', 'BRAKES', 'BRAKING', 'BY_KEY', 'LOAD_CLASSES', 'MOTOR_SPEEDS', 'Result',
           'STANDARD_POWERS', 'evaluate', 'load_class')


@dataclass(frozen=True)
class Result:
    app: object
    output: Output
    motor_speed: int
    selected_kw: float | None
    output_torque_nm: float
    ratio: float
    start: object = None
    braked: object = None
    inertia_factor: float | None = None
    load_class: str | None = None
    warnings: tuple = ()


def load_class(factor):
    return next((name for limit, name in LOAD_CLASSES if factor < limit), None)


def _number(text, label):
    from shared.numbers import parse
    try:
        return parse(text)
    except ValueError:
        raise ValueError(f'{label}: geçerli bir sayı girin.') from None


def evaluate(app_key, raw, motor_speed=1400, motor_power=AUTO, brake=AUTO, braking=BRAKING[0]):
    app = BY_KEY[app_key]
    output = app.compute(app.parse(raw))
    if output.power_kw <= 0 or output.speed_rpm <= 0:
        raise ValueError('Hesaplanan güç ya da devir sıfırdan büyük değil; girdileri kontrol edin.')
    motor_speed = int(motor_speed)
    if motor_speed not in MOTOR_SPEEDS:
        raise ValueError('Motor devri 900, 1400 ya da 2800 1/min olmalı.')
    warnings = list(output.warnings)
    auto = select_power(output.power_kw)
    if motor_power == AUTO:
        selected = auto
    else:
        selected = _number(motor_power, 'Motor gücü')
        if selected not in STANDARD_POWERS:
            raise ValueError('Motor gücü standart güçlerden biri olmalı.')
        if selected < output.power_kw:
            raise ValueError(f'Seçilen {selected:g} kW motor, gereken {output.power_kw:.2f} kW gücü karşılamıyor.')
    if selected is None:
        warnings.append('Gereken güç 37 kW üstünde; motor tablosu dışında, kalkış hesabı yapılmadı.')
    torque = 9550 * output.power_kw / output.speed_rpm
    ratio = motor_speed / output.speed_rpm
    start = braked = None
    if selected is not None and app.dynamics == 'start' and output.jn2 is not None:
        start = start_time(output.power_kw, selected, motor_speed, output.jn2, output.efficiency)
    elif selected is not None and app.dynamics == 'braked':
        brake_nm = None if brake == AUTO else _number(brake, 'Fren momenti')
        if brake_nm is not None and brake_nm not in BRAKES:
            raise ValueError('Fren momenti tablodaki değerlerden biri olmalı.')
        if braking not in BRAKING:
            raise ValueError('Frenleme biçimi listeden seçilmeli.')
        braked = braked_drive(output.power_kw, selected, motor_speed, output.jn2, output.velocity,
                              output.efficiency, braking, brake_nm, hoist=output.hoist,
                              power_down_kw=output.power_down_kw)
        warnings.extend(braked.warnings)
    factor = cls = None
    if selected is not None and output.jn2 is not None:
        factor = output.jn2 / motor_speed ** 2 / motor_data(selected, motor_speed)[1]
        cls = load_class(factor)
        if factor >= 10:
            warnings.append(f'Atalet faktörü {factor:.0f}: servis faktörü tablolarının (Fi < 10) dışında. '
                            'Redüktörü üreticiyle seçin; yumuşak kalkış ya da frekans çevirici önerilir.')
    accel = start.time_s if start is not None else braked.up.accel_s if braked is not None else 0
    if accel > 3:
        warnings.append(f'Kalkış süresi {accel:.1f} s; 3 s üstünde motor ısınır, bir üst motor gücü seçin.')
    if ratio < 1:
        warnings.append('Makine devri motor devrinden yüksek: hız artırıcı ya da daha yavaş motor gerekir.')
    return Result(app, output, motor_speed, selected, torque, ratio, start, braked, factor, cls, tuple(warnings))
