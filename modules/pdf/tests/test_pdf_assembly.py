"""Aktif montajdan teknik resim bulma ve montaj kaynaklı PDF aktarımı (canlı SolidWorks yok)."""
from pathlib import Path
from queue import Queue
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from modules.pdf import assembly
from modules.pdf import exporter as ex


class Component:
    def __init__(self, path, children=(), suppressed=False):
        self.path, self.children, self.suppressed = str(path), list(children), suppressed
    def GetSuppression(self): return 0 if self.suppressed else 2
    def GetPathName(self): return self.path
    def GetChildren(self): return self.children


def application(top, children, kind=assembly.ASSEMBLY):
    root = Component('', children)
    configuration = SimpleNamespace(GetRootComponent3=lambda resolve: root)
    document = SimpleNamespace(GetType=lambda: kind, GetPathName=lambda: str(top),
                               ConfigurationManager=SimpleNamespace(ActiveConfiguration=configuration))
    return SimpleNamespace(ActiveDoc=document)


@pytest.fixture
def project(tmp_path):
    folder = tmp_path / 'Proje'; parts = folder / 'Parçalar'; drawings = folder / 'Teknik resimler'
    for f in (parts, drawings): f.mkdir(parents=True)
    files = dict(top=folder / 'Ana montaj.SLDASM', sub=parts / 'Alt montaj.SLDASM',
                 plate=parts / 'Sac.SLDPRT', bolt=parts / 'Cıvata.SLDPRT', shaft=parts / 'Mil.SLDPRT',
                 hidden=parts / 'Bastırılmış.SLDPRT')
    for f in files.values(): f.touch()
    (parts / 'sac.slddrw').touch()                         # next to the part, case differs
    (drawings / 'Mil.SLDDRW').touch()                      # elsewhere under the assembly folder
    (folder / 'Ana montaj.SLDDRW').touch()
    (parts / 'Bastırılmış.SLDDRW').touch()
    tree = [Component(files['plate']),
            Component(files['sub'], [Component(files['shaft']), Component(files['bolt']), Component(files['plate'])]),
            Component(files['hidden'], suppressed=True)]
    return SimpleNamespace(folder=folder, files=files, app=application(files['top'], tree))


def test_drawings_of_every_model_in_the_active_assembly_are_found(project):
    top, models = assembly.assembly_models(project.app)
    names = [Path(m).name for m in models]
    assert names == ['Ana montaj.SLDASM', 'Sac.SLDPRT', 'Alt montaj.SLDASM', 'Mil.SLDPRT', 'Cıvata.SLDPRT']
    drawings, missing = assembly.match_drawings(top, models)
    assert [Path(d).name for d in drawings] == ['Ana montaj.SLDDRW', 'sac.slddrw', 'Mil.SLDDRW']
    assert sorted(Path(m).name for m in missing) == ['Alt montaj.SLDASM', 'Cıvata.SLDPRT']   # suppressed one is not asked for


@pytest.mark.parametrize('kind, message', [(1, 'montaj değil'), (None, 'açık bir belge yok')])
def test_a_part_or_nothing_open_is_explained(kind, message, tmp_path):
    app = SimpleNamespace(ActiveDoc=None) if kind is None else application(tmp_path / 'p.SLDPRT', [], kind)
    with pytest.raises(RuntimeError, match=message):
        assembly.assembly_models(app)


def test_listed_drawings_are_saved_side_by_side_without_a_name_clash(tmp_path):
    a, b = tmp_path / 'A' / 'Sac.SLDDRW', tmp_path / 'B' / 'Sac.SLDDRW'
    places = assembly.flat_destinations([str(a), str(b), str(tmp_path / 'Mil.SLDDRW')], tmp_path / 'out')
    assert [p.name for p in places.values()] == ['Sac (A).pdf', 'Sac (B).pdf', 'Mil.pdf']


def test_export_with_a_drawing_list_skips_the_folder_scan(project, tmp_path):
    top, models = assembly.assembly_models(project.app)
    drawings, _ = assembly.match_drawings(top, models)
    output, events, calls = tmp_path / 'PDF', Queue(), []
    def one(app, drawing, target, overwrite, **kw):
        calls.append((Path(drawing).name, target)); return 'success', 'tamam'
    with patch.object(ex, 'connect_to_solidworks', return_value=object()), \
         patch.object(ex, 'export_one_drawing', side_effect=one), \
         patch.object(ex, 'find_drawings', side_effect=AssertionError('klasör taranmamalı')), \
         patch.object(ex, 'pythoncom', SimpleNamespace(CoInitialize=lambda: None, CoUninitialize=lambda: None)), \
         patch.object(ex, 'win32com', object()):
        ex.export_drawings(str(project.folder), str(output), False, False, events, drawings=drawings)
    done = [v for k, v in events.queue if k == 'done'][0]
    assert done['state'] == 'completed' and done['succeeded'] == 3
    assert [(name, target.parent, target.name) for name, target in calls] == [
        ('Ana montaj.SLDDRW', output.resolve(), 'Ana montaj.pdf'), ('sac.slddrw', output.resolve(), 'sac.pdf'),
        ('Mil.SLDDRW', output.resolve(), 'Mil.pdf')]


def test_pdf_page_scans_the_active_assembly_and_exports_its_drawings(qtbot, tmp_path, monkeypatch, project):
    import gc
    from PySide6.QtCore import QCoreApplication, QEvent
    from gui_qt.app import MainWindow, create_application
    create_application([])
    window = MainWindow(tmp_path / 'settings.json')
    window.resize(1366, 768); window.show(); window.navigate('pdf')
    page = window.pages['pdf']
    top, models = assembly.assembly_models(project.app)
    drawings, missing = assembly.match_drawings(top, models)

    def scan(events, stop):
        events.put(('files', drawings))
        events.put(('assembly_scan', dict(assembly=top, models=len(models), drawings=drawings, missing=missing)))
        events.put(('done', dict(state='assembly', total=len(drawings))))
    monkeypatch.setattr(assembly, 'scan_active_assembly', scan)
    assert page.assembly_button.isVisible()
    actions = [page.actions.itemAt(i).widget() for i in range(page.actions.count())]
    assert actions.index(page.assembly_button) == actions.index(page.scan_button) + 1
    page.assembly_button.click(); qtbot.waitUntil(lambda: not window.jobs.busy, timeout=8000)
    assert page.assembly_scan['drawings'] == drawings
    assert 'Ana montaj.SLDASM' in page.assembly_info.text() and '3 teknik resim' in page.assembly_info.text()
    assert '2 modelin teknik resmi yok' in page.status_text

    calls = []
    def export(*args, **kwargs):
        calls.append((args[1:4], kwargs)); args[4].put(('done', dict(state='completed', succeeded=3, skipped=0, failed=0)))
    monkeypatch.setattr('gui_qt.export.export_drawings', export)
    page.source.setText(str(tmp_path)); page.output.setText(str(tmp_path / 'PDF'))
    assert page.assembly_scan is None                      # changing the folder returns to folder mode
    page.assembly_scan = dict(assembly=top, models=len(models), drawings=drawings, missing=missing)
    page.start_button.click(); qtbot.waitUntil(lambda: not window.jobs.busy, timeout=8000)
    assert calls == [((str(tmp_path / 'PDF'), False, False), dict(drawings=drawings, save_drawings=True))]
    window.settings.flush(); window.close(); window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete); gc.collect()
