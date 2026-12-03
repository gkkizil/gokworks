"""P1: drawing PDFs merged in BOM order behind a cover page (pypdf)."""

from dataclasses import replace
import os

import pytest
from pypdf import PdfReader, PdfWriter

from modules.bom import exporter as bom
from modules.bom.drawing_set import plan, build


def pdf(path, pages=1):
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(595, 842)
    with open(path, 'wb') as stream:
        writer.write(stream)
    return path


def result():
    node = lambda number, parent, level, name, kind: bom.Node(number, parent, level, name, name+'-1', kind,
                                                             rf'C:\iş\{name}.SLD{"ASM" if kind == "Montaj" else "PRT"}', 'Default')
    tree = (node('1', '', 1, 'Şase', 'Montaj'), node('1.1', '1', 2, 'Profil', 'Parça'), node('1.2', '1', 2, 'Kapak', 'Parça'),
            node('2', '', 1, 'Kapak', 'Parça'), node('3', '', 1, 'Cıvata', 'Parça'))
    return bom.Result(r'C:\iş\Ana.SLDASM', 'Default', (), tree, 0, 0, False, False)


def test_plan_follows_the_tree_once_per_part(tmp_path):
    folder = tmp_path/'pdf'
    pdf(folder/'Ana.pdf'); pdf(folder/'alt'/'Profil.pdf'); pdf(folder/'Kapak.pdf')
    items = plan(result(), folder)
    assert [(i.position, i.name) for i in items] == [('0', 'Ana'), ('1', 'Şase'), ('1.1', 'Profil'), ('1.2', 'Kapak'), ('3', 'Cıvata')]
    assert [i.pdf is not None for i in items] == [True, False, True, True, False]
    with pytest.raises(ValueError):
        plan(result(), tmp_path/'yok')


def test_build_writes_cover_then_drawings_with_bookmarks(qapp, tmp_path):
    folder = tmp_path/'pdf'
    pdf(folder/'Ana.pdf', 2); pdf(folder/'Profil.pdf'); pdf(folder/'Kapak.pdf', 3)
    target = tmp_path/'set.pdf'
    items, missing = build(result(), folder, target)
    reader = PdfReader(target)
    assert missing == 2 and len(reader.pages) == 1 + 2 + 1 + 3
    titles = [entry.title for entry in reader.outline]
    assert titles == ['Kapak · içindekiler', '0 · Ana', '1.1 · Profil', '1.2 · Kapak']
    cover = ' '.join(reader.pages[0].extract_text().split())          # extraction uses tabs between words
    assert 'Teknik resim seti' in cover and 'PDF yok' in cover and 'Cıvata' in cover
    assert not list(tmp_path.glob('.gokworks-*'))


def test_cover_only_marks_pdfs_older_than_the_matching_drawing(qapp, tmp_path):
    source = tmp_path/'model'
    source.mkdir()
    folder = tmp_path/'pdf'
    assembly_pdf = pdf(folder/'Ana.pdf')
    profile_pdf = pdf(folder/'Profil.pdf')
    pdf(folder/'Kapak.pdf')  # The model has no corresponding drawing.
    assembly_drawing = source/'ANA.SLDDRW'
    profile_drawing = folder/'Profil.slddrw'  # Drawing placed next to its PDF.
    for drawing in (assembly_drawing, profile_drawing):
        drawing.touch()
        os.utime(drawing, (200, 200))
    os.utime(assembly_pdf, (100, 100))
    os.utime(profile_pdf, (200, 200))
    model = replace(result(), assembly=str(source/'Ana.SLDASM'))
    target = tmp_path/'set.pdf'

    items, _ = build(model, folder, target)
    assert [item.name for item in items if item.stale] == ['Ana']
    cover = ' '.join(PdfReader(target).pages[0].extract_text().split())
    assert cover.count('PDF eski') == 1


def test_nothing_to_merge_and_bad_target_keep_the_old_file(qapp, tmp_path):
    (tmp_path/'pdf').mkdir(); target = tmp_path/'set.pdf'; target.write_bytes(b'eski')
    with pytest.raises(ValueError, match='hiçbir'):
        build(result(), tmp_path/'pdf', target)
    with pytest.raises(ValueError):
        build(result(), tmp_path/'pdf', tmp_path/'set.txt')
    assert target.read_bytes() == b'eski'


def test_page_runs_the_set_in_a_job(qtbot, tmp_path):
    from gui_qt.app import MainWindow, create_application
    create_application([]); w = MainWindow(tmp_path/'settings.json'); qtbot.addWidget(w); w.navigate('bom')
    page = w.pages['bom']; folder = tmp_path/'pdf'; pdf(folder/'Profil.pdf')
    page.result = result(); page.set_busy(False)
    assert page.set_button.isEnabled()
    page.export_drawing_set(str(folder), str(tmp_path/'set.pdf'))
    qtbot.waitUntil(lambda: not w.jobs.busy, timeout=20000)
    assert (tmp_path/'set.pdf').is_file() and 'Resim seti kaydedildi' in page.status_text
    w.close()
