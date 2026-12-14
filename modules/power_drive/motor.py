"""Standard motor, brake tables and start/stop dynamics shared by every application.

Motor data are the starting-torque ratio kmot = Mk/Mn and rotor inertia Jm of
four-pole, two-pole and six-pole IE motors as used in gearmotor power tables.
The 1400 1/min, 1.1 kW rotor inertia is 0.0017 kg·m² (one source page carries
0.00017, a misplaced decimal between the 0.75 and 1.5 kW values).
"""

from dataclasses import dataclass


STANDARD_POWERS = (0.18, 0.25, 0.37, 0.55, 0.75, 1.1, 1.5, 2.2, 3, 4, 5.5, 7.5, 11, 15, 18.5, 22, 30, 37)
MOTOR_SPEEDS = (1400, 2800, 900)

# synchronous label speed -> (kmot, Jm kg·m²) per standard power
_MOTOR_ROWS = {
    1400: ((1.9, .00019), (1.7, .00037), (2, .00048), (1.6, .00073), (1.6, .00092), (2, .0017),
           (2.1, .0021), (2, .0034), (1.9, .0044), (2, .0081), (2.1, .017), (2.3, .022), (2.3, .047),
           (2, .063), (2, .094), (1.8, .11), (1.8, .16), (1.7, .26)),
    2800: ((2.6, .0001), (2.2, .00012), (2.1, .00023), (2.1, .0003), (2.1, .00045), (2.2, .00056),
           (2, .00091), (2.2, .0011), (2.4, .002), (2, .0033), (2, .0078), (1.8, .0099), (2, .023),
           (2, .029), (2, .036), (2, .055), (1.8, .086), (1.8, .11)),
    900: ((1.4, .00059), (1.5, .00079), (1.9, .0015), (1.7, .002), (1.4, .0026), (1.6, .0034),
          (1.8, .0074), (1.9, .012), (1.9, .019), (2, .025), (2, .038), (2.2, .071), (2, .1),
          (1.8, .15), (1.7, .18), (1.8, .23), (2.1, .52), (1.5, .69)),
}
MOTORS = {speed: dict(zip(STANDARD_POWERS, rows)) for speed, rows in _MOTOR_ROWS.items()}

# brake torque Mb Nm -> (Jb kg·m², t1 normal, t2 sudden switching, t3 response time · s)
# t3 of 4.5 and 8 Nm is 0.01 and 0.015 s as in the brake maker's time table (one source has .001, .0015).
BRAKES = {
    4.5: (.0000096, .045, .02, .01), 8: (.000021, .05, .03, .015), 12: (.000068, .055, .03, .015),
    16: (.000093, .065, .04, .015), 35: (.00015, .075, .045, .02), 60: (.00024, .18, .085, .025),
    80: (.00059, .2, .095, .05), 150: (.0017, .21, .1, .06), 200: (.00285, .31, .135, .06),
    300: (.017, .21, .1, .06), 400: (.0285, .31, .135, .06),
}
BRAKING = ('Normal frenleme', 'Ani frenleme')

# J·n² of a body moving at 1 m/s: m·(60/2π)² = 91.19·m (kg·m²·(1/min)²)
LINEAR_JN2 = (60 / (2 * 3.141592653589793)) ** 2


def linear_jn2(mass_kg, speed_ms):
    """Moving mass as rotating inertia: J·n² in kg·m²·(1/min)²; divide by n_motor²."""
    return LINEAR_JN2 * mass_kg * speed_ms ** 2


def select_power(power_kw):
    """Smallest standard motor power that covers power_kw, None above 37 kW."""
    return next((p for p in STANDARD_POWERS if p >= power_kw - 1e-12), None)


def select_brake(torque_nm):
    """Smallest table brake torque that covers torque_nm, None above 400 Nm."""
    return next((mb for mb in BRAKES if mb >= torque_nm - 1e-12), None)


def motor_data(power_kw, speed):
    return MOTORS[speed][power_kw]


@dataclass(frozen=True)
class Start:
    """Acceleration to running speed without brake data (conveyor, table, drum)."""
    time_s: float
    load_inertia_motor: float      # jx · kg·m² at motor shaft
    load_torque_nm: float          # mx at motor shaft
    motor_torque_nm: float         # mh, mean starting torque


def start_time(power_kw, selected_kw, speed, jn2, efficiency):
    """ta = (Jm + jx/η)·ns / (9.55·(mh − mx)) with jx = J·n²/ns²."""
    kmot, jm = motor_data(selected_kw, speed)
    jx = jn2 / speed ** 2
    mx = power_kw * 9550 / speed
    mh = selected_kw * 9550 / speed * kmot
    if mh <= mx:
        raise ValueError('Seçilen motorun kalkış momenti yük momentini karşılamıyor.')
    return Start((jm + jx / efficiency) * speed / (9.55 * (mh - mx)), jx, mx, mh)


@dataclass(frozen=True)
class Motion:
    """One direction of a braked drive: start and stop times and travel."""
    accel_s: float
    accel_mm: float
    brake_s: float
    brake_mm: float


@dataclass(frozen=True)
class BrakedDrive:
    brake_nm: float
    brake_inertia: float
    switching_s: float
    response_s: float
    load_torque_nm: float
    up: Motion
    down: Motion | None
    warnings: tuple


def _motion(n0, speed, velocity, jt, jx, eta, mh, accel_load, brake_load, brake_nm, t_brake, t_resp):
    """Start and stop at motor speed n0.

    accel_load: load torque at the motor opposing acceleration (negative when the
    load drives, e.g. lowering). brake_load: load torque helping the brake
    (negative when it drives against the brake).
    """
    v0 = velocity * n0 / speed
    if mh - accel_load <= 0:
        raise ValueError('Motorun kalkış momenti yük momentini karşılamıyor.')
    ta = (jt + jx / eta) * n0 / (9.55 * (mh - accel_load)) + t_resp
    sa = 0.5 * (ta - t_resp) * v0 * 1000
    j_brake = jt + jx * eta
    dn = 9.55 * brake_load * t_brake / j_brake
    if brake_nm + brake_load <= 0:
        raise ValueError('Fren momenti yetersiz: yük freni yeniyor.')
    tb = j_brake * (n0 - dn) / (9.55 * (brake_nm + brake_load)) + t_brake
    sb = 1000 * v0 * (t_brake * (n0 - dn / 2) / n0 + 0.5 * (tb - t_brake) * (n0 - dn) / n0)
    return Motion(ta, sa, tb, sb)


def braked_drive(power_kw, selected_kw, speed, jn2, velocity, eta, braking, brake_nm=None,
                 *, hoist=False, power_down_kw=None):
    """Start/stop of a hoist or travel drive with a motor brake.

    Hoist: lowering runs at 1.1·ns (load drives, motor in generator mode).
    Travel: the reverse direction uses power_down_kw (negative when the load
    drives, e.g. downhill); a driving load also speeds the motor to 1.1·ns.
    """
    kmot, jm = motor_data(selected_kw, speed)
    mx = power_kw * 9550 / speed
    mh = kmot * 9550 * selected_kw / speed
    brake_nm = select_brake(2 * mx) if brake_nm is None else brake_nm
    if brake_nm is None:
        raise ValueError('Gerekli fren momenti 400 Nm tablo sınırını aşıyor.')
    jb, t1, t2, t3 = BRAKES[brake_nm]
    t_brake = t1 if braking == BRAKING[0] else t2
    jt = 1.2 * jm + jb
    jx = jn2 / speed ** 2
    up = _motion(speed, speed, velocity, jt, jx, eta, mh, mx, mx * eta ** 2, brake_nm, t_brake, t3)
    down = None
    if hoist:
        down = _motion(1.1 * speed, speed, velocity, jt, jx, eta, mh, -mx * eta ** 2, -mx * eta ** 2,
                       brake_nm, t_brake, t3)
    elif power_down_kw is not None:
        mxd = power_down_kw * 9550 / speed
        n0 = 1.1 * speed if mxd < 0 else speed
        down = _motion(n0, speed, velocity, jt, jx, eta, mh, mxd, mxd * eta ** 2, brake_nm, t_brake, t3)
    warnings = []
    if brake_nm < 2 * mx:
        warnings.append(f'Fren momenti {brake_nm:g} Nm, yük momentinin iki katından küçük; '
                        'daha büyük fren önerilir.')
    elif brake_nm > 4 * mx and (select_brake(2 * mx) or brake_nm) < brake_nm:
        warnings.append(f'Fren momenti {brake_nm:g} Nm, yük momentinin dört katından büyük; '
                        'frenleme sert olur, daha küçük fren önerilir.')
    return BrakedDrive(brake_nm, jb, t_brake, t3, mx, up, down, tuple(warnings))
