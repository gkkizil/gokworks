import threading
import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtPdf import QPdfDocument
from gui_qt.app import MainWindow, create_application
from gui_qt.workspace import WORKSPACES


@pytest.fixture
def window(qtbot, tmp_path):
    create_application([]); w = MainWindow(tmp_path/'settings.json'); qtbot.addWidget(w)
    w.resize(1366, 900); w.show(); w.navigate('press_brake')
    w.pages['press_brake'].library_path = tmp_path/'tools.json'
    yield w
    if w.jobs.busy:
        w.jobs.cancel(); qtbot.waitUntil(lambda: not w.jobs.busy, timeout=20000)
    w.close(); w.deleteLater(); QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def finish(w, qtbot, timeout=60000):
    qtbot.waitUntil(lambda: not w.jobs.busy and not w.pages['press_brake'].preview_pending, timeout=timeout)


def test_source_catalog_download_is_saved_and_does_not_recalculate_a_solved_plan(window, qtbot, monkeypatch):
    from modules.press_brake import sources
    from modules.press_brake.tooling import load_catalog
    from modules.press_brake.tests.test_sources import catalog
    import json
    page = window.pages['press_brake']; page.load_demo('L120'); finish(window, qtbot)
    page.calculate(); finish(window, qtbot)
    solved, revision = page.result, page.plan.revision
    assert solved is not None
    monkeypatch.setattr(sources, 'download_starter', lambda stop: sources.parse_starter(json.dumps(catalog()), stop))
    page.catalog_button.click(); finish(window, qtbot)
    saved = load_catalog(page.library_path)
    assert len(saved) == 5 and any(t.code == 'GOK-TEST-R1' for t in saved)
    assert page.plan.tool('source:original-test').section is not None
    assert page.result is solved and page.plan.revision == revision and page.pdf_button.isEnabled()


def test_navigation_demo_reorder_assignment_and_compact_themes(window, qtbot):
    w = window; p = w.pages['press_brake']
    assert 'press_brake' in dict(WORKSPACES)['Üretim']
    p.load_demo('U'); finish(w, qtbot)
    assert p.plan.part.demo and p.viewer.frame is not None
    assert p.plan.steps[0].bend == 'B01'
    p.down.click(); finish(w, qtbot)
    assert p.plan.steps[0].bend == 'B02' and p.bends.currentRow() == 1
    p.punch.setCurrentIndex(p.punch.findData('demo-wide')); finish(w, qtbot)
    assert p.plan.steps[1].punch == 'demo-wide'
    assert 'Takım değişimi' in p.bends.item(1).text()
    p.channel.setCurrentIndex(p.channel.findData('V24')); finish(w, qtbot)
    assert p.plan.steps[1].channel == 'V24'
    for theme in ('light', 'dark'):
        w.set_theme(theme)
        for size in ((1366, 900), (1024, 700), (820, 560)):
            w.resize(*size); qtbot.wait(30)
            assert p.check_button.isVisible() and p.demo_button.isVisible() and p.play.isVisible()
            assert p.width() >= 550 and p.viewer.width() >= 100
    w.navigate('pdf'); w.navigate('press_brake')
    assert w.pages['press_brake'] is p and p.plan.steps[1].channel == 'V24'


@pytest.mark.timeout(180)
def test_normal_entry_real_worker_playback_pdf_and_stale_result_invalidation(window, qtbot, tmp_path):
    p = window.pages['press_brake']; p.load_demo('L120'); finish(window, qtbot)
    p.channel.setCurrentIndex(p.channel.findData('V24')); finish(window, qtbot)
    p.check_button.click(); assert window.jobs.busy
    # The normal GUI event loop remains available while native solids are checked.
    window.set_theme('light'); qtbot.wait(40)
    finish(window, qtbot, 150000)
    assert p.result is not None, p.status_text
    assert p.result.status == 'clear' and p.pdf_button.isEnabled()
    assert {f.phase for f in p.result.frames} == {'approach', 'bend', 'retract'}
    assert p.result.steps[0].samples > 30
    p.play.click(); assert p.timer.isActive()
    before = p.frame_index; qtbot.waitUntil(lambda: p.frame_index > before, timeout=5000)
    p.pause(); p.formed_button.click(); assert p.viewer.mesh is p.formed_mesh
    p.flat_button.click(); assert p.viewer.mesh is p.flat_mesh
    path = tmp_path/'operator.pdf'; p.export_pdf(path); finish(window, qtbot)
    assert path.read_bytes().startswith(b'%PDF') and path.stat().st_size > 10000
    document = QPdfDocument()
    try:
        assert document.load(str(path)) == QPdfDocument.Error.None_
        assert document.pageCount() == 1
        text = ''.join(document.getAllText(0).text().split())
        for phrase in ('Hedef iç açı', '120°', 'Takım kurulumu', 'DEMO-NARROW', 'Kanal V24',
                       'İzometrik görünüş', 'Uçtan görünüş', 'Kontrol kapsamı dışında'):
            assert phrase.replace(' ', '') in text, phrase
    finally:
        document.close()
    p.punch.setCurrentIndex(p.punch.findData('demo-wide')); finish(window, qtbot)
    assert p.result is None and not p.pdf_button.isEnabled()
    p.calculate(); finish(window, qtbot, 150000)
    assert p.result.status == 'collision' and p.result.steps[0].first_hit
    p.slider.setValue(0); p.toggle_play()
    for _ in range(len(p.result.frames)+1):
        if not p.timer.isActive():
            break
        p.advance()
    assert not p.timer.isActive() and p.result.frames[p.frame_index].hits
    old = p.result
    p.direction.setCurrentIndex(1); finish(window, qtbot)
    assert p.result is None and not p.pdf_button.isEnabled() and p.formed_mesh is None
    p.accept_result(p.generation-1, old)
    assert p.result is None


def test_worker_cancellation_does_not_publish_completed_result(window, qtbot):
    from modules.cad_converter.models import checkpoint
    p = window.pages['press_brake']; started = threading.Event()
    def operation(sink, stop):
        started.set(); stop.wait(10); checkpoint(stop)
        sink.put(('press_result', 'must not publish'))
    assert p.start(operation); qtbot.waitUntil(started.is_set)
    window.jobs.cancel(); finish(window, qtbot)
    assert p.result is None and 'durduruldu' in p.status_text


def test_pdf_keeps_step_context_and_checks_on_continuation_pages(qapp, tmp_path):
    from modules.press_brake.demo import load_demo
    from modules.press_brake.report import export_pdf
    from modules.press_brake.service import Result, StepResult

    plan = load_demo('U')
    long_note = ' '.join(f'Kontrol kaydı {i:03} doğrulama bilgisi.' for i in range(150))
    checked = Result(plan.revision, (), (
        StepResult(0, 'unknown', None, 7, (long_note + ' Birinci adım son notu.',), (), 2),
        StepResult(1, 'clear', None, 8, ('İkinci adım kontrol notu.',), (), 2),
    ), None, None)
    path = tmp_path/'long.pdf'
    export_pdf(plan, checked, path)
    document = QPdfDocument()
    try:
        assert document.load(str(path)) == QPdfDocument.Error.None_
        pages = [''.join(document.getAllText(i).text().split()) for i in range(document.pageCount())]
        assert len(pages) >= 3
        assert 'Adım1/2' in pages[0] and 'Adım2/2' in pages[-1]
        assert all('Adım1/2' in page and 'Devam' in page for page in pages[1:-1])
        assert 'Kontrolkaydı149' in ''.join(pages[:-1])
        assert 'Birinciadımsonnotu.' in pages[-2]
        assert 'İkinciadımkontrolnotu.' in pages[-1]
    finally:
        document.close()


def test_live_com_is_not_required_to_open_workbench(window):
    p = window.pages['press_brake']
    assert p.plan is None and not p.check_button.isEnabled()
    assert p.sw_button.isVisible() and p.demo_button.isEnabled()


def test_dxf_tool_card_and_library_add_before_loading_part_preserves_existing_cards(window, qtbot, tmp_path, monkeypatch):
    from dataclasses import replace
    from modules.press_brake import ui
    from modules.press_brake.demo import tools
    from modules.press_brake.tooling import load_catalog, save_catalog
    from .test_tooling import drawing
    p = window.pages['press_brake']
    existing = replace(tools()[0], id='user-existing', demo=False)
    save_catalog((existing,), p.library_path)
    path = tmp_path/'tool.dxf'; path.write_text(drawing(), encoding='utf-8')
    class Editor(ui.ToolDialog):
        def exec(self):
            data = dict(maker='Own test maker', code='TEST-IMPORT', height='80', mount='0,80', segments='-20:40',
                        tool_interface='tongue-10x8', holder_interface='tongue-10x8', tip='0,0', tip_angle='45', tip_radius='.2')
            for key, value in data.items():
                self.fields[key].setText(value)
            self.confirm.setChecked(True); self.accept()
            assert self.tool is not None
            return True
    monkeypatch.setattr(ui, 'ToolDialog', Editor)
    p.load_tool_dxf(path)
    qtbot.waitUntil(lambda: len(load_catalog(p.library_path)) == 2, timeout=15000)
    finish(window, qtbot)
    loaded = load_catalog(p.library_path)
    assert {t.code for t in loaded} == {existing.code, 'TEST-IMPORT'}
    imported = next(t for t in loaded if t.code == 'TEST-IMPORT')
    assert imported.section_dxf and imported.tip_radius == .2 and imported.mount.compatible
    assert imported.line_load is None and p.plan is None


@pytest.mark.timeout(240)
def test_smooth_playback_follows_real_time_at_the_chosen_speed_and_stops_on_a_checked_hit(window, qtbot):
    p = window.pages['press_brake']; p.load_demo('L120'); finish(window, qtbot)
    p.channel.setCurrentIndex(p.channel.findData('V24')); finish(window, qtbot)
    p.calculate(); finish(window, qtbot, 150000)
    assert p.result.status == 'clear'
    qtbot.waitUntil(lambda: p.timeline is not None, timeout=60000)
    assert [p.speed.itemData(i) for i in range(p.speed.count())] == [.25, .5, 1., 1.5, 2., 4.]
    assert p.speed.currentData() == 1. and p.speed.itemText(p.speed.findData(1.5)) == '1,5×'
    assert p.timer.interval() == 16
    rates = {}
    for speed in (1., 2.):
        p.speed.setCurrentIndex(p.speed.findData(speed)); p.slider.setValue(0)
        p.toggle_play(); start = p.play_time; qtbot.wait(600); p.pause()
        rates[speed] = (p.play_time-start)/.6
        assert p.viewer.frame is not None and not p.viewer.frame.hits   # an in-between pose: drawn, not reported
    assert rates[1.] > .3 and 1.4 < rates[2.]/rates[1.] < 2.8       # 2x moves the clock about twice as fast
    p.speed.setCurrentIndex(p.speed.findData(4.)); p.slider.setValue(0); p.toggle_play()
    qtbot.waitUntil(lambda: not p.timer.isActive(), timeout=15000)
    assert p.frame_index == len(p.result.frames)-1 and p.play.text() == '▶ Oynat'
    # A collision: playback stops exactly on the first checked frame with hits.
    p.punch.setCurrentIndex(p.punch.findData('demo-wide')); finish(window, qtbot)
    assert p.timeline is None
    p.calculate(); finish(window, qtbot, 150000)
    assert p.result.status == 'collision'
    qtbot.waitUntil(lambda: p.timeline is not None, timeout=60000)
    first = next(i for i, f in enumerate(p.result.frames) if f.hits)
    p.slider.setValue(0); p.toggle_play()
    qtbot.waitUntil(lambda: not p.timer.isActive(), timeout=15000)
    assert p.frame_index == first and p.viewer.frame.hits
    # Without the in-between poses the checked frames still play.
    p.timeline = None; p.slider.setValue(0); p.toggle_play()
    before = p.frame_index; qtbot.waitUntil(lambda: p.frame_index > before, timeout=5000); p.pause()
