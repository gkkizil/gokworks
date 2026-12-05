"""Identity of a published CAM plan, independent of its output directory."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import re

from .core.toolpath import CutSettings
from .dxf_import import check_cancel


@dataclass(frozen=True)
class CamRecord:
    settings: CutSettings
    signature: str

    def __post_init__(self):
        if not isinstance(self.settings, CutSettings) or not re.fullmatch(r'[0-9a-f]{64}', self.signature):
            raise ValueError('Takım yolu kayıt imzası geçersiz.')


def program_signature(plates, settings, stop=None):
    digest = sha256(json.dumps(asdict(settings), allow_nan=False).encode())
    for plate in plates:
        plan = plate.toolpath
        digest.update(json.dumps((plate.stock_id, plate.stock_number, plate.material, plate.thickness,
                                  plate.kerf, plan.tab_count, plan.shared_mm), allow_nan=False).encode())
        for motion in plate.motions():
            check_cancel(stop)
            curve = motion.curve
            arc = curve.arc
            geometry = (arc.center, arc.radius, arc.angle, arc.sweep) if arc else list(curve.line.coords)
            digest.update(json.dumps((motion.pass_number, motion.step, motion.kind, motion.owners,
                                      bool(arc), geometry), allow_nan=False).encode())
    return digest.hexdigest()


def verified_programs(project, result, *, stop=None, progress=None):
    """Recreate the selected CAM output and refuse a different movement sequence."""
    from .cam_export import plate_programs

    record = result.cam_record
    if record is None:
        return ()
    programs = tuple(plate_programs(project, result, record.settings, stop=stop, progress=progress))
    if program_signature(programs, record.settings, stop) != record.signature:
        raise ValueError('Takım yolu kaydı bu yerleşimde yeniden doğrulanamadı. Telafili DXF’i tekrar kaydedin.')
    return programs
