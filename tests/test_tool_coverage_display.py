"""Automatic drawing and press brake name what they cover; PASS states what it means (Ö4)."""
import pytest
from PySide6.QtCore import QCoreApplication, QEvent

from gui_qt.app import MainWindow, create_application
from gui_qt.coverage import LEVELS, PARTIAL, SUPPORTED, UNSUPPORTED, CoverageList
from modules.automatic_drawing import coverage as drawing
from modules.press_brake import coverage as brake


@pytest.fixture
def window(qtbot, tmp_path):
    create_application([]); w = MainWindow(tmp_path/'settings.json'); qtbot.addWidget(w)
    w.show(); yield w
    w.close(); w.deleteLater(); QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def levels(items):
    return {topic: level for topic, level, _ in items}


def test_drawing_coverage_names_every_requested_topic_honestly():
    table = levels(drawing.COVERAGE)
    assert table['Kesit görünüşü'] == PARTIAL and table['Detay görünüşü'] == PARTIAL
    assert table['Yardımcı görünüş'] == UNSUPPORTED
    assert table['Diş / havşa açıklaması'] == PARTIAL and table['PCD (bölüm dairesi)'] == UNSUPPORTED
    assert table['Delik ölçüleri'] == PARTIAL and table['Ölçülendirme'] == PARTIAL
    assert table['Büyük BOM’u paftalara bölme'] == UNSUPPORTED
    assert table['Çok gövdeli sac açınımı'] == PARTIAL
    assert table['Gerçek SolidWorks kabulü'] == PARTIAL


def test_press_brake_coverage_separates_sampled_from_continuous_and_lists_machine_items():
    table = levels(brake.COVERAGE)
    assert table['Sac – takım çarpışması'] == PARTIAL
    for topic in ('Tezgâh gövdesi (üst kiriş, alt ray)', 'Arka dayama', 'Yeniden tutuş / parça çevirme',
                  'CNC strok / eksen değerleri'):
        assert table[topic] == UNSUPPORTED, topic
    # K2/K3: a general force estimate and a springback estimate from user data, never full support.
    assert table['Büküm kuvveti (tonaj)'] == PARTIAL and table['Geri yaylanma'] == PARTIAL
    assert 'sürekli kanıtlanmaz' in brake.PASS_MEANING


@pytest.mark.parametrize('items', [drawing.COVERAGE, brake.COVERAGE])
def test_every_row_has_a_known_level_and_a_reason(items):
    assert all(level in LEVELS and note.strip() for _, level, note in items)
    assert any(level == SUPPORTED for _, level, _ in items)


def test_pages_show_coverage_and_pass_meaning(window):
    page = window.pages['automatic_drawing']
    window.navigate('automatic_drawing')
    # Coverage is one click away on every step: "Bu araç neyi yapar?" opens it.
    assert page.help_button.isVisible() and page.help_button.text() == 'Bu araç neyi yapar?'
    assert isinstance(page.coverage, CoverageList) and page.coverage.items == drawing.COVERAGE
    assert page.pass_meaning.text() == drawing.PASS_MEANING
    press = window.pages['press_brake']
    assert isinstance(press.coverage, CoverageList) and press.coverage.items == brake.COVERAGE
    assert press.result_badge.toolTip()                         # scope is visible before any check
    from types import SimpleNamespace
    press.result = SimpleNamespace(status='clear'); press.show_result_badge()
    assert press.result_badge.toolTip() == brake.PASS_MEANING


def test_empty_message_follows_a_table_filled_while_its_tab_is_hidden(qtbot):
    from PySide6.QtWidgets import QTabWidget, QTableView
    from gui_qt.components import configure_view, empty_state
    from gui_qt.models import TableModel, Column
    tabs = QTabWidget(); qtbot.addWidget(tabs)
    first, second = QTableView(), configure_view(QTableView())
    model = TableModel((Column('A', 'a'),)); second.setModel(model)
    state = empty_state(second, 'Boş')
    tabs.addTab(first, '1'); tabs.addTab(second, '2'); tabs.show()
    tabs.setCurrentIndex(1); qtbot.waitUntil(lambda: state.isVisible())
    tabs.setCurrentIndex(0)
    model.replace([dict(a=1)])                       # filled while its tab is hidden
    tabs.setCurrentIndex(1); qtbot.wait(10)
    assert not state.isVisible()
