"""Labels identify each placed copy without altering the nominal contours."""

import builtins
import csv

import ezdxf
from pypdf import PdfReader
from shapely.geometry import MultiLineString, box

from modules.nesting.dxf_export import export_dxf
from modules.nesting.dxf_import import read_dxf
from modules.nesting.geometry import placed
from modules.nesting.labels import LAYER
from modules.nesting.materials import new_project
from modules.nesting.models import Marking, Part, Placement, Result, Sheet


def project_with_labels(parts, placements):
    project = new_project()
    project.name = 'İş 51'
    project.parts = parts
    project.sheets = [Sheet('s', 'Sac', 600, 370, thickness=1.5)]
    result = Result(project.fingerprint(), placements, [], 'test', '1', 0, 1, '')
    return project, result


def test_dxf_labels_stay_inside_rotated_plate_with_hole_and_listing_includes_skips(tmp_path):
    outline = box(0, 0, 100, 70).difference(box(30, 24, 70, 50))
    part = Part.create('ÖLÇÜ-1', outline, thickness=1.5, marking=Marking('M', height=3, x=8, y=8))
    tiny = Part.create('MİNİ', box(0, 0, 7, 6), thickness=1.5)
    locations = [Placement(part.id, 1, 's', 1, 105, 15, 90),
                 Placement(tiny.id, 1, 's', 1, 120, 20, 0)]
    project, result = project_with_labels([part, tiny], locations)
    baseline, = export_dxf(project, result, tmp_path/'original')
    output, = export_dxf(project, result, tmp_path/'labelled', labels=True)
    doc = ezdxf.readfile(output)
    labels = [entity for entity in doc.modelspace().query('LWPOLYLINE') if entity.dxf.layer == LAYER]
    strokes = MultiLineString([list(entity.get_points('xy')) for entity in labels])
    panel = placed(part, locations[0])
    assert labels and panel.contains(strokes) and not panel.boundary.intersects(strokes)
    assert not placed(tiny, locations[1]).intersects(strokes)
    assert LAYER not in ezdxf.readfile(baseline).layers
    assert not (baseline.parent/'ETIKETLER.csv').exists()

    fields = ('Parça', 'Örnek', 'Malzeme', 'Kalınlık', 'Proje', 'Durum')
    with (output.parent/'ETIKETLER.csv').open(encoding='utf-8-sig', newline='') as stream:
        rows = [tuple(row[field] for field in fields) for row in csv.DictReader(stream, delimiter=';')]
    assert rows == [('ÖLÇÜ-1', '1/1', 'S235JR', '1,5 mm', 'İş 51', 'Yazıldı'),
                    ('MİNİ', '1/1', 'S235JR', '1,5 mm', 'İş 51', 'Parça içine sığmadı')]
    before = read_dxf(baseline, excluded_layers=['SHEET_BOUNDARY'])
    after = read_dxf(output, excluded_layers=['SHEET_BOUNDARY'])
    assert len(after) == len(before) == 2
    assert all(x.polygon.equals(y.polygon) for x, y in zip(after, before))


def test_a4_has_24_labels_per_page_and_qr_off_does_not_import_segno(qapp, tmp_path, monkeypatch):
    from modules.nesting.labels_pdf import export_labels_pdf

    part = Part.create('ÖLÇÜ-1', box(0, 0, 45, 22), thickness=1.5, quantity=25)
    locations = [Placement(part.id, i+1, 's', 1, 12+58*(i%5), 12+36*(i//5), 0)
                 for i in range(part.quantity)]
    project, result = project_with_labels([part], locations)
    original_import = builtins.__import__

    def import_without_segno(name, *args, **kwargs):
        assert name != 'segno'
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, '__import__', import_without_segno)
    output = export_labels_pdf(project, result, tmp_path/'labels.pdf')
    first, second = PdfReader(output).pages
    first_text, second_text = first.extract_text(), second.extract_text()
    assert round(float(first.mediabox.width)/72*25.4) == 210
    assert round(float(first.mediabox.height)/72*25.4) == 297
    assert all(f'{i}/25' in first_text for i in range(1, 25))
    assert '25/25' not in first_text and '25/25' in second_text
    assert first_text.count('ÖLÇÜ-1') == 24 and second_text.count('ÖLÇÜ-1') == 1
    assert all(value in second_text for value in ('S235JR', '1,5', 'İş 51'))


def test_qr_labels_encode_the_same_printed_identification(qapp, tmp_path, monkeypatch):
    import segno
    from modules.nesting.labels_pdf import export_labels_pdf

    part = Part.create('ÖLÇÜ-1', box(0, 0, 100, 50), thickness=1.5)
    location = Placement(part.id, 1, 's', 1, 20, 20, 0)
    project, result = project_with_labels([part], [location])
    encode, sent = segno.make_qr, []

    def record(data, **options):
        sent.append((data, options))
        return encode(data, **options)

    monkeypatch.setattr(segno, 'make_qr', record)
    output = export_labels_pdf(project, result, tmp_path/'qr-labels.pdf', qr=True)
    assert sent == [('ÖLÇÜ-1  1/1\nS235JR  1,5 mm\nİş 51', {'encoding': 'utf-8', 'eci': True})]
    page, = PdfReader(output).pages
    assert 'ÖLÇÜ-1' in page.extract_text()
    assert page.get_contents().get_data().count(b' re') > 100
