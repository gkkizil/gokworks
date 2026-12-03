"""Springback per press-brake step (K3), from user material data only.

Uses the existing analytical model of ``core.unfolding.forming.mechanics``
(isotropic pure bending, bilinear hardening, elastic unloading). Without the
user's E, yield strength, hardening modulus and source nothing is estimated:
the step keeps its nominal target angle.
"""

from dataclasses import dataclass
import math

from core.unfolding.forming.mechanics import springback

FIELDS = (('young_modulus_mpa', 'Elastisite modülü E · MPa'), ('yield_strength_mpa', 'Akma dayanımı Re · MPa'),
          ('hardening_modulus_mpa', 'Pekleşme modülü H · MPa (ideal plastik 0)'))


@dataclass(frozen=True)
class Material:
    """Measured or certificate values entered by the user, with their source."""
    young_modulus_mpa: float
    yield_strength_mpa: float
    hardening_modulus_mpa: float
    source: str

    @classmethod
    def parse(cls, young, yield_strength, hardening, source):
        """Text fields → Material; all empty → None; partial input is an error."""
        values = [str(v).strip() for v in (young, yield_strength, hardening)]
        if not any(values) and not str(source).strip():
            return None
        numbers = []
        for text, (_, title) in zip(values, FIELDS):
            try:
                number = float(text.replace(',', '.'))
            except ValueError:
                raise ValueError(f'{title}: sayı girin.') from None
            if not math.isfinite(number) or number < 0:
                raise ValueError(f'{title}: sonlu ve negatif olmayan sayı girin.')
            numbers.append(number)
        if not str(source).strip():
            raise ValueError('Geri yaylanma için malzeme verisinin kaynağını yazın (ör. sertifika no).')
        if numbers[0] <= 0 or numbers[1] <= 0:
            raise ValueError('E ve akma dayanımı pozitif olmalı.')
        if numbers[2] >= numbers[0]:
            raise ValueError('Pekleşme modülü E’den küçük olmalı.')
        return cls(*numbers, str(source).strip())


@dataclass(frozen=True)
class Estimate:
    springback_deg: float        # how much the bend opens after unloading
    loaded_inside_deg: float     # inside angle to reach under load ("bıçak açısı")
    target_inside_deg: float
    loaded_radius_mm: float | None
    source: str
    reason: str


def step_springback(plan, step, material):
    """Estimate for one step, or None (no data, or outside the model's scope)."""
    if material is None:
        return None
    bend = plan.bend(step.bend)
    turn = plan.turn(step)
    if turn <= 0:
        return None
    options = dict(process='air_bending', springback='analytic',
                   material=dict(grade=plan.part.material or 'Kullanıcı malzemesi', source=material.source,
                                 young_modulus_mpa=material.young_modulus_mpa,
                                 yield_strength_mpa=material.yield_strength_mpa,
                                 hardening_modulus_mpa=material.hardening_modulus_mpa))
    result = springback(turn, bend.radius, plan.part.thickness, options)
    if result['status'] != 'ANALYTICAL_ESTIMATE':
        return None
    loaded = abs(result['loaded_turn_deg'])
    return Estimate(result['overbend_deg'], 180-loaded, plan.inside(step), result.get('loaded_inside_radius_mm'),
                    material.source, result['reason'])


def describe(estimate):
    if estimate is None:
        return 'Geri yaylanma: malzeme verisi girilmedi; hedef açı nominaldir'
    return (f'Geri yaylanma ≈ {estimate.springback_deg:.1f}° · bükerken iç açı ≈ {estimate.loaded_inside_deg:.1f}° '
            f'(hedef {estimate.target_inside_deg:g}°; kaynak: {estimate.source})')
