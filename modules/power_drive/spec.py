"""Declarative input fields and the result every application returns."""

from dataclasses import dataclass, field

from shared.numbers import parse_range


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    default: str
    help: str = ''
    choices: tuple = ()          # text choices; the value passed on is the chosen text
    minimum: float | None = None
    maximum: float | None = None
    positive: bool = False

    def parse(self, raw):
        if self.choices:
            text = str(raw)
            if text not in self.choices:
                raise ValueError(f'{self.title}: listeden bir seçenek seçin.')
            return text
        return parse_range(raw, self.title, minimum=self.minimum, maximum=self.maximum,
                           positive=self.positive)

    @property
    def title(self):
        return self.label.split(' · ')[0]


def number(key, label, default, help='', *, positive=True, minimum=None, maximum=None):
    return Field(key, label, str(default), help, (), minimum, maximum, positive and minimum is None)


def choice(key, label, choices, default=None, help=''):
    choices = tuple(choices)
    return Field(key, label, choices[0] if default is None else default, help, choices)


SAFETY = number('safety', 'Emniyet katsayısı', '1,2',
                'Hesaplanan güce eklenen pay (1–3). Darbeli, sık kalkışlı ya da belirsiz yüklerde '
                'büyütün.', minimum=1, maximum=3)
RATIO = number('ratio', 'Redüktör–makine arası tahvil i', '1',
               'Redüktör çıkışı ile makine mili arasındaki zincir, kayış ya da dişli oranı. '
               'Doğrudan bağlantıda 1.')


def efficiency(default='0,9'):
    return number('efficiency', 'Tahrik verimi η', default,
                  'Redüktör ve ara aktarma organlarının toplam verimi (0–1).', maximum=1)


@dataclass(frozen=True)
class Output:
    """Steady requirement of one application at the drive (motor) side."""
    power_kw: float                  # required motor power incl. safety and efficiency
    speed_rpm: float                 # required reducer output speed
    rows: tuple                      # (label, value) application details
    warnings: tuple = ()
    jn2: float | None = None         # load J·n² for start time, kg·m²·(1/min)²
    efficiency: float = .9
    velocity: float | None = None    # m/s for start/stop travel distances
    power_down_kw: float | None = None
    hoist: bool = False


@dataclass(frozen=True)
class App:
    key: str
    title: str
    summary: str
    fields: tuple
    compute: object
    formulas: str
    scope: str
    dynamics: str = 'none'           # none | start | braked
    notes: tuple = field(default=())

    def parse(self, raw):
        return {f.key: f.parse(raw.get(f.key, f.default)) for f in self.fields}
