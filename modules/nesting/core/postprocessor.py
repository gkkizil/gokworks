"""Controller-independent contract for future laser and plasma posts."""

from collections.abc import Iterator
from dataclasses import dataclass
from math import dist
from threading import Event
from typing import Literal, Protocol

from shapely.geometry import LineString

from .toolpath import SheetPlan
from .toolpath_geometry import EPS, Curve


@dataclass(frozen=True)
class Motion:
    pass_number: int
    step: int
    kind: str
    owners: tuple[int, ...]
    curve: Curve

    @property
    def cutting(self) -> bool:
        return self.kind != 'rapid'

    @property
    def pierce(self) -> bool:
        return self.step == 1


@dataclass(frozen=True)
class PlateProgram:
    """Ordered, compensated millimetre moves, relative to the plate origin."""

    number: int
    stock_id: str
    stock_number: int
    material: str
    thickness: float
    kerf: float
    toolpath: SheetPlan
    origin: tuple[float, float] = (0., 0.)

    def motions(self) -> Iterator[Motion]:
        previous = self.origin
        for index, cut in enumerate(self.toolpath.passes, 1):
            if dist(previous, cut.start) > EPS:
                yield Motion(index, 0, 'rapid', cut.owners, Curve(LineString([previous, cut.start])))
            for step, (kind, curve) in enumerate(cut.strokes, 1):
                yield Motion(index, step, cut.kind if kind == 'cut' else kind, cut.owners, curve)
            previous = cut.end


class MachinePostprocessor(Protocol):
    technology: Literal['laser', 'plasma']

    def render(self, plate: PlateProgram, *, stop: Event | None = None) -> str:
        """Apply controller-specific commands and settings to one plate program."""
        ...
