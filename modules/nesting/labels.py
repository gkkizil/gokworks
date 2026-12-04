"""Identification shared by DXF marking and printed Nesting labels."""

from dataclasses import dataclass


LAYER = 'ETIKET'
COLUMNS = 3
ROWS = 8


@dataclass(frozen=True)
class Label:
    code: str
    instance: str
    material: str
    thickness: str
    project: str

    @property
    def lines(self):
        return (f'{self.code}  {self.instance}', f'{self.material}  {self.thickness}', self.project)


def make_label(project, part, placement):
    thickness = f'{part.thickness:g}'.replace('.', ',')
    return Label(' '.join(part.code.split()) or 'Parça',
                 f'{placement.instance}/{part.quantity}',
                 ' '.join(project.material(part.material).name.split()) or part.material,
                 f'{thickness} mm', ' '.join(project.name.split()) or 'Nesting')
