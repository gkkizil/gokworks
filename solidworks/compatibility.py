"""Release identities shared by COM adapters and compatibility checks."""

from dataclasses import dataclass
import re


TARGET_YEARS = tuple(range(2022, 2027))

# These APIs were added during 2025, rather than 2025 FCS. Capability checks
# also handle an older wrapper or a feature whose definition is unavailable.
NEW_SHEET_API = {'BendCalculationTableFile': 3, 'SheetThickness': 2,
                 'OverrideDefaultBendAllowanceParameters': 3,
                 'OverrideDefaultSheetMetalParameters': 2}


def explain_missing_capability(member, error):
    if (member in NEW_SHEET_API and
            (isinstance(error, AttributeError) or getattr(error, 'hresult', None) in
             {-2147352573, -2147352570})):
        raise RuntimeError(
            f'{member}: bu sac özelliği için SolidWorks 2025 SP{NEW_SHEET_API[member]} veya daha yeni API gerekli. '
            'Güvenli geri alma bilgisi okunamadığından K/R değişikliği uygulanmadı.'
        ) from error


@dataclass(frozen=True)
class Release:
    major: int
    service_pack: int
    revision: str

    @property
    def year(self):
        return self.major+1992

    @property
    def label(self):
        return f'SolidWorks {self.year} · SP{self.service_pack}'


def release(revision):
    text = str(revision).strip()
    match = re.fullmatch(r'([1-9][0-9]*)\.([0-9]+)(?:\.[0-9]+){0,2}', text)
    if match is None:
        raise ValueError('SolidWorks sürüm numarası okunamadı: '+text)
    return Release(int(match[1]), int(match[2]), text)
