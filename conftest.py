"""Test-wide defaults shared by Linux and native Windows runs."""

import os

# Tests measure geometry and grab windows right after navigation. Keep page
# transitions off so results do not depend on animation timing; the dedicated
# transition tests opt in explicitly.
os.environ.setdefault('GOKWORKS_PAGE_TRANSITIONS', '0')

# Offscreen Qt on Windows finds no fonts unless told where they are and falls back to a much wider face, so
# narrow-window layout tests would measure a font no user sees. Use the Windows fonts, as the real platform does.
if os.name == 'nt' and os.environ.get('QT_QPA_PLATFORM') == 'offscreen':
    os.environ.setdefault('QT_QPA_FONTDIR', os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts'))


import pytest


@pytest.fixture(autouse=True)
def _unanswered_unsaved_question_fails_fast(monkeypatch):
    """A test must answer the Save / Continue / Cancel question itself; a modal box would hang."""
    try:
        from gui_qt import projects
    except ImportError:          # PySide6 missing: no Qt pages in this run
        yield; return
    def unanswered(page, action):
        raise AssertionError(f'Kaydedilmemiş çalışma sorusu cevaplanmadı: {page.project_title} / {action}. '
                             'Testte gui_qt.projects.ask yerine bir cevap verin.')
    monkeypatch.setattr(projects, 'ask', unanswered)
    yield


@pytest.fixture(autouse=True)
def _transfer_lists_stay_in_the_test_folder(tmp_path_factory, monkeypatch):
    """DXF/DWG transfer lists live in %APPDATA%; tests must never write there."""
    from shared import transfer_list
    monkeypatch.setattr(transfer_list, 'STORE', tmp_path_factory.mktemp('aktarim'))
