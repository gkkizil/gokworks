"""Analysis entry points: pure Python, safe on a worker thread, read-only on sources."""

from datetime import datetime
import hashlib
from math import isfinite
from pathlib import Path

from .geometry import topology
from .models import AnalysisResult
from .profiles import bundled
from .rules import Context, evaluate

SCOPE = ('Bu ekran DXF çizimindeki seçili kontrolleri yapan bir ön kontroldür. '
         'Üretim kararı için sonuçları makine ve malzeme koşullarınızla karşılaştırın. '
         'Kesim payı, ısı dağılımı ve takım yolu ayrı kontrol gerektirir. '
         'Büküm için V açıklığı, iç yarıçap, büküm açısı ve malzeme ayrıca değerlendirilir.')


def analyze(path, profile, *, thickness=None, material='', unit=None, tolerance=.01, excluded_layers=(),
            stop=None, progress=None):
    """Read ``path`` (DXF) and evaluate ``profile``. Raises MissingUnits when the unit is needed."""
    path = Path(path)
    if path.suffix.casefold() != '.dxf':
        raise ValueError('Bu ekranda yalnız DXF kontrol edilir. DWG çiziminizi önce DXF olarak kaydedin.')
    if thickness is not None and (isinstance(thickness, bool) or not isfinite(thickness) or thickness <= 0):
        raise ValueError('Sac kalınlığı sıfırdan büyük, sonlu bir ölçü olmalı.')
    if isinstance(tolerance, bool) or not isfinite(tolerance) or tolerance <= 0:
        raise ValueError('Eğri toleransı sıfırdan büyük, sonlu bir ölçü olmalı.')
    report = progress or (lambda *args: None)
    report(0, 3, 'DXF okunuyor')
    from .importers import dxf as dxf_reader      # ezdxf (~0,3 s) loads with the first analysis
    drawing, data = dxf_reader.read(path, unit=unit, tolerance=tolerance, excluded_layers=excluded_layers, stop=stop)
    report(1, 3, 'Parça hatları bulunuyor')
    topo = topology.build(drawing.contours, closure=profile.closure_tolerance, short_segment=profile.short_segment,
                          tolerance=tolerance, stop=stop)
    report(2, 3, 'Seçili kontroller başlıyor')
    material = material.strip()
    context = Context(topo, drawing, profile, thickness, material, accuracy=tolerance, stop=stop)
    outcomes, findings = evaluate(context)
    if path.read_bytes() != data:
        raise ValueError('Çizim kontrol sırasında değişti. Kontrolü yeniden başlatın.')
    accuracy = f'{tolerance:g}'.replace('.', ',')
    notes = [f'Çizimin birimi: {drawing.source_unit or "mm"}. Sonuçlar mm olarak gösterilir.',
             f'Eğriler {accuracy} mm toleransla düz çizgilere yaklaştırıldı. Eğriye dayanan ölçüler yaklaşık olabilir.']
    if drawing.ignored:
        kinds = {}
        for kind, layer, reason in drawing.ignored:
            kinds[(reason, layer)] = kinds.get((reason, layer), 0) + 1
        notes += [f'{n} nesne kesime katılmadı ({layer}): {reason}.' for (reason, layer), n in sorted(kinds.items())]
    if not profile.verified:
        notes.append('Bu sonuçta örnek sınırlar kullanıldı. Üretimden önce kendi makinenizin sınırlarını doğrulayın.')
    report(3, 3, 'Tamamlandı')
    return AnalysisResult(
        source=str(path.resolve()), sha256=hashlib.sha256(data).hexdigest(),
        analysed_at=datetime.now().astimezone().isoformat(timespec='seconds'), process=profile.process,
        material=material, thickness_mm=thickness, profile_id=profile.id, profile_name=profile.name,
        profile_version=profile.profile_version, profile_verified=profile.verified, unit='mm',
        outcomes=outcomes, findings=findings,
        parts=[dict(name=p.name, island=p.island, outline=list(p.outline.polygon.exterior.coords),
                    holes=[list(h.polygon.exterior.coords) for h in p.holes]) for p in topo.parts],
        contours=[dict(handle=c['handle'], layer=c['layer'], points=c['points']) for c in drawing.contours],
        notes=notes, scope=SCOPE)


def profiles():
    return bundled()


def worker(path, profile, options):
    """Run the analysis and tell the page if it needs a unit choice."""
    def run(events, stop):
        from .importers.dxf import MissingUnits

        try:
            result = analyze(path, profile, stop=stop,
                             progress=lambda i, n, text: events.put(('dfm_progress', (i, n, text))), **options)
        except MissingUnits as error:
            events.put(('dfm_units_required', str(error)))
            return
        events.put(('dfm_result', result))
    return run
