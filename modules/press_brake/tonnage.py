"""Air-bending force and line load per step (K2), without Qt.

General rule of thumb for air bending with a die opening of about 6–12·t:

    F [kN] ≈ 1.42 · Rm [MPa] · t² [mm²] · L [mm] / (1000 · V [mm])

It is an estimate: punch radius, friction, material scatter and bottoming are
not modelled. Rm is the upper end of the catalog range (conservative for the
tool limit) unless the user enters a value.
"""

from dataclasses import dataclass
import math

from shared.materials import find

FACTOR = 1.42
G = 9.80665
UNITS = {'kn/m': 1.0, 'ton/m': G, 't/m': G, 'tf/m': G, 'kn/mm': 1000.0}


@dataclass(frozen=True)
class Tonnage:
    force_kn: float
    line_load_kn_m: float
    limit_kn_m: float | None      # the lower of the punch and die ratings, None if unknown
    limit_source: str
    exceeded: bool
    rm: float
    rm_source: str
    opening: float
    length: float

    @property
    def state(self):
        if self.limit_kn_m is None:
            return 'unknown'
        return 'exceeded' if self.exceeded else 'ok'


def bend_force_kn(rm, thickness, length, opening):
    for value, name in ((rm, 'Rm'), (thickness, 'kalınlık'), (length, 'büküm boyu'), (opening, 'V açıklığı')):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f'Tonaj için {name} pozitif sonlu bir sayı olmalı.')
    return FACTOR*rm*thickness**2*length/(1000*opening)


def tool_limit_kn_m(tool):
    """Manufacturer line-load rating in kN/m, or None when missing/unknown unit."""
    if tool.line_load is None:
        return None
    factor = UNITS.get(tool.line_load_unit.strip().casefold().replace(' ', ''))
    return None if factor is None else tool.line_load*factor


def material_rm(material, override=None):
    """(Rm MPa, source text); the user value wins, then the catalog upper bound."""
    if override is not None:
        return override, 'kullanıcı girdisi'
    grade = find(material)
    if grade is None:
        return None, f'{material}: katalogda yok; Rm girin.'
    return grade.rm_max, f'{grade.name} katalog üst sınırı ({grade.source})'


def step_tonnage(plan, step, rm_override=None):
    """Force, line load and tool limit for one plan step; None when Rm or V is unknown."""
    part = plan.part
    bend = plan.bend(step.bend)
    rm, source = material_rm(part.material, rm_override)
    die = plan.tool(step.die)
    channel = next((c for c in die.channels if c.id == step.channel), None)
    if rm is None or channel is None:
        return None
    force = bend_force_kn(rm, part.thickness, bend.length, channel.opening)
    load = force/(bend.length/1000)
    limits = [(tool_limit_kn_m(tool), tool.code) for tool in (plan.tool(step.punch), die)]
    known = [(value, code) for value, code in limits if value is not None]
    limit, limit_source = min(known) if known else (None, 'takım hat yükü bilinmiyor')
    return Tonnage(force, load, limit, limit_source, limit is not None and load > limit+1e-9, rm, source,
                   channel.opening, bend.length)


def describe(value):
    """One line for cards, the operator sheet and logs."""
    if value is None:
        return 'Tonaj: Rm veya V kanalı bilinmiyor'
    text = f'Tonaj ≈ {value.force_kn:.1f} kN · {value.line_load_kn_m:.0f} kN/m'
    if value.limit_kn_m is None:
        return text + ' · takım sınırı bilinmiyor'
    return text + f' / sınır {value.limit_kn_m:.0f} kN/m ({value.limit_source})' + (' · sınır aşıldı' if value.exceeded else '')
