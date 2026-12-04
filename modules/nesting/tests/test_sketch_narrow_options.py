"""At 820 × 560 every tool's options, the status buttons and the ribbon stay inside the drawing tab."""

from PySide6.QtWidgets import QToolButton

from .test_nesting_gui import window  # noqa: F401
from .test_sketch_drafting import send_command

COMMANDS = ('L', 'PL', 'C', 'A', 'REC', 'PO', 'EA', 'F', 'CH', 'TM', 'EX', 'LE', 'MO', 'PE', 'DI', 'MV', 'RO', 'SZ',
            'BI', 'LR', 'DH', 'TX', 'LD', 'HA', 'IP', 'IB', 'BC', 'EI', 'SEÇ')


def inside(sketch, control):
    corner = control.mapTo(sketch, control.rect().bottomRight())
    return sketch.rect().contains(corner)


def test_every_tool_fits_at_820_by_560_in_both_themes(window, qtbot):
    page = window.pages['nesting']
    page.work_tabs.setCurrentIndex(1)
    sketch = page.drawing_page
    for theme in ('light', 'dark'):
        window.set_theme(theme)
        window.resize(820, 560)
        qtbot.wait(60)
        for command in COMMANDS:
            send_command(qtbot, sketch, command)
            qtbot.wait(5)
            controls = [c for c in sketch.findChildren(QToolButton) if c.isVisible()]
            controls += [c for widgets in sketch.option_widgets.values() for c in widgets if c.isVisible()]
            outside = [getattr(c, 'text', lambda c=c: c.accessibleName())() or c.accessibleName()
                       for c in controls if not inside(sketch, c)]
            assert not outside, (theme, command, outside)
            assert sketch.view.height() >= 105, (theme, command)
            send_command(qtbot, sketch, 'ESC')
