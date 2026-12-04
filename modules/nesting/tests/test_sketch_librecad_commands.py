"""LibreCAD 2.2.1.6 command names (rs_commands.cpp) and the drawing rows of docs/nesting-cizim-librecad.md:
the same input by mouse and command line gives the same entity; Esc cancels; undo / redo."""

import pytest
from PySide6.QtCore import Qt
from pytest import approx

from modules.nesting.sketch import Arc, Circle, Line
from modules.nesting.sketch_construction import orthogonal_tangent
from modules.nesting.sketch_ui import SketchPage
from .test_nesting_gui import window  # noqa: F401
from .test_sketch_drafting import at, send_command
from .test_sketch_trim_ui import click, start

# LibreCAD alias → (GOKWORKS tool, method); taken from v2.2.1.6 cmd/rs_commands.cpp.
LIBRECAD = {
    'line2p': ('line', 'chain'), 'li': ('line', 'chain'), 'l': ('line', 'chain'), 'lineang': ('line', 'angle'),
    'linehor': ('line', 'horizontal'), 'lh': ('line', 'horizontal'), 'linever': ('line', 'vertical'), 'lv': ('line', 'vertical'),
    're': ('rectangle', 'corners'), 'rect': ('rectangle', 'corners'), 'rect2': ('rectangle', 'corners'),
    'rect3': ('rectangle', 'rotated'), 'pa': ('offset', 'side'), 'll': ('offset', 'side'), 'lineoff': ('offset', 'side'),
    'lp': ('offset', 'through'), 'lineparthro': ('offset', 'through'), 'bi': ('line', 'bisector'), 'bisect': ('line', 'bisector'),
    'lt': ('line', 'tangent_point'), 'tanpc': ('line', 'tangent_point'), 'lc': ('line', 'tangent_circles'),
    'or': ('line', 'orth_tangent'), 'linetancper': ('line', 'orth_tangent'), 'lo': ('line', 'orthogonal'),
    'lineperp': ('line', 'orthogonal'), 'lr': ('line', 'relative'), 'pp': ('polygon', 'center_corner'),
    'pcp': ('polygon', 'center_corner'), 'pv': ('polygon', 'center_side'), 'p2': ('polygon', 'two_corners'),
    'ci': ('circle', 'center_point'), 'c': ('circle', 'center_point'), 'c2': ('circle', 'diameter_points'),
    'c2p': ('circle', 'diameter_points'), 'c3': ('circle', 'through_points'), 'c3p': ('circle', 'through_points'),
    'cr': ('circle', 'fixed_radius'), 'ccr': ('circle', 'fixed_radius'), 'ar': ('arc', 'center_ccw'),
    'a3': ('arc', 'through_points'), 'arc3p': ('arc', 'through_points'), 'at': ('arc', 'tangential'),
    'arctan': ('arc', 'tangential'), 'ds': ('dimension', 'aligned'), 'dimaligned': ('dimension', 'aligned'),
    'dl': ('dimension', 'horizontal'), 'dh': ('dimension', 'horizontal'), 'dv': ('dimension', 'vertical'),
    'dr': ('dimension', 'radius'), 'dd': ('dimension', 'diameter'), 'da': ('dimension', 'angular'),
    'dan': ('dimension', 'angular'), 'ld': ('text', 'leader'), 'tx': ('text', 'place'), 'mt': ('text', 'place'),
    'mv': ('transform', 'move'), 'modmove': ('transform', 'move'), 'ro': ('transform', 'rotate'), 'sz': ('transform', 'scale'),
    'mi': ('transform', 'mirror'), 'mr': ('transform', 'move_rotate'), 'r2': ('transform', 'rotate_two'),
    'mo': ('offset', 'side'), 'ch': ('fillet', 'bevel'), 'bev': ('fillet', 'bevel'), 'fi': ('fillet', 'two_lines'),
    'di': ('divide', 'point'), 'cut': ('divide', 'point'), 'ss': ('transform', 'stretch'), 'tm': ('trim', 'single'),
    't2': ('trim', 'both'), 'lj': ('trim', 'join'), 'linejoin': ('trim', 'join'), 'le': ('extend', 'amount'), 'ha': ('text', 'hatch'), 'id': ('info', 'distance'),
    'dist': ('info', 'distance'), 'ii': ('info', 'point_entity'), 'dep': ('info', 'point_entity'), 'ia': ('info', 'angle'),
    'aa': ('info', 'area'), 'pi': ('divide', 'point'), 'pd': ('divide', 'node_delete'), 'pr': ('divide', 'node_between'),
    'pt': ('divide', 'segments'), 'pe': ('offset', 'chain'), 'ib': ('block', 'insert'), 'bc': ('block', 'create'),
}
SELECTION = {'sa': 'all', 'selectall': 'all', 'is': 'invert', 'invertselect': 'invert', 'tn': 'none', 'deselectall': 'none',
             'er': 'delete', 'del': 'delete', 'moddelete': 'delete', 'md': 'revert', 'rev': 'revert', 'mp': 'properties',
             'prop': 'properties', 'ma': 'attributes', 'attr': 'attributes', 'xp': 'explode', 'modexplode': 'explode'}


def test_librecad_command_names_reach_the_same_tool_and_method():
    for name, target in LIBRECAD.items():
        assert SketchPage.COMMANDS.get(name) == target, name
    for name, target in SELECTION.items():
        assert SketchPage.SELECTION_COMMANDS.get(name) == target, name
    # The GOKWORKS names from before the LibreCAD work stay: A / ARC / YAY draw the 3-point arc.
    assert SketchPage.COMMANDS['a'] == SketchPage.COMMANDS['arc'] == ('arc', 'through_points')


def test_orthogonal_tangent_line_like_librecad_or():
    line = Line((0., 0.), (100., 0.))
    circle = Circle((50., 30.), 10.)
    assert orthogonal_tangent(line, circle, (62., 30.)) == Line((60., 30.), (60., 0.))
    assert orthogonal_tangent(line, circle, (38., 35.)) == Line((40., 30.), (40., 0.))
    arc = Arc((60., 30.), (50., 40.), (50., 30.), 10., 0., 90.)        # only the right end is on this arc
    assert orthogonal_tangent(line, arc, (38., 30.)) == Line((60., 30.), (60., 0.))
    with pytest.raises(ValueError, match='sıfır uzunlukta'):
        orthogonal_tangent(line, Circle((50., 0.), 10.), (60., 0.))


def test_snap_restrict_kill_zoom_and_history_commands(window, qtbot):
    sketch = start(qtbot, window, [Line((0., 0.), (50., 0.))])
    before = sketch.snap_actions['center'].isChecked()
    send_command(qtbot, sketch, 'SC')
    assert sketch.snap_actions['center'].isChecked() != before and 'Merkez' in sketch.note.text()
    send_command(qtbot, sketch, 'SO')
    assert not sketch.snap.isChecked()
    send_command(qtbot, sketch, 'SE')
    assert sketch.snap.isChecked() or not sketch.snap_actions['endpoint'].isChecked()
    send_command(qtbot, sketch, 'RR')
    assert sketch.ortho.isChecked()
    send_command(qtbot, sketch, 'RN')
    assert not sketch.ortho.isChecked()
    send_command(qtbot, sketch, 'L')
    send_command(qtbot, sketch, '0,10')
    send_command(qtbot, sketch, 'K')                                   # kill: back to Seç, nothing drawn
    assert sketch.active_tool == 'select' and len(sketch.entities) == 1 and not sketch.pending
    send_command(qtbot, sketch, 'ZA')
    sketch.commit([*sketch.entities, Line((0., 20.), (50., 20.))])
    send_command(qtbot, sketch, 'UN')
    assert len(sketch.entities) == 1
    send_command(qtbot, sketch, 'R')                                   # LibreCAD r / rd = redo
    assert len(sketch.entities) == 2
    send_command(qtbot, sketch, 'U')
    send_command(qtbot, sketch, 'RD')
    assert len(sketch.entities) == 2
    send_command(qtbot, sketch, 'LA')                                  # bare LA: LibreCAD line by angle
    assert (sketch.active_tool, sketch.method) == ('line', 'angle')


def mouse_points(sketch, points):
    """The world points the mouse really produces at these places (pixel rounding included)."""
    return [sketch.view.world_at(at(sketch.view, point)) for point in points]


def by_mouse_and_by_typing(qtbot, window, command, inputs, setup=()):
    """Draw once by clicks, once by typed coordinates; ``inputs`` are ('point' | 'pick', (x, y)) in order.

    Entity picks are clicks both times. Esc before the last input draws nothing new; undo / redo round-trip.
    """
    results = []
    for typed in (False, True):
        sketch = start(qtbot, window, list(setup))
        sketch.snap.setChecked(False)
        sketch.ortho.setChecked(False)

        def give(kind, value, original, mouse, sketch=sketch):
            if kind == 'pick':
                click(qtbot, sketch, value)
            elif mouse:
                qtbot.mouseClick(sketch.view.viewport(), Qt.LeftButton, pos=at(sketch.view, original))
            else:
                send_command(qtbot, sketch, f'{value[0]!r},{value[1]!r}')
        send_command(qtbot, sketch, command)
        qtbot.wait(10)                                  # the tool's options may wrap and resize the canvas first
        exact = [(kind, mouse_points(sketch, [value])[0] if kind == 'point' else value, value) for kind, value in inputs]
        if not typed:
            for item in exact[:-1]:
                give(*item, mouse=True)
            drawn = list(sketch.entities)                               # a chain keeps its finished edges
            send_command(qtbot, sketch, 'ESC')
            send_command(qtbot, sketch, 'ESC')
            assert sketch.entities == drawn and not sketch.pending and sketch.active_tool == 'select'
            while len(sketch.entities) > len(setup):
                sketch.undo()
            send_command(qtbot, sketch, command)
        for item in exact:
            give(*item, mouse=not typed)
        made = sketch.entities[len(setup):]
        assert made, command
        steps = 0
        while len(sketch.entities) > len(setup):                      # a line chain undoes edge by edge
            sketch.undo(); steps += 1
        assert sketch.entities == list(setup) and steps <= len(made)
        for _ in range(steps):
            sketch.redo()
        assert sketch.entities[len(setup):] == made
        results.append(made)
    return results


def points(*values):
    return [('point', value) for value in values]


FRAME = (Line((-60., -40.), (160., -40.)), Line((-60., 120.), (160., 120.)))      # keeps the fitted view fixed


@pytest.mark.parametrize('command, places', [
    ('REC', [(10., 10.), (70., 50.)]),
    ('RE', [(10., 10.), (70., 50.)]),
    ('RE3', [(10., 10.), (70., 30.), (60., 60.)]),
    ('CI', [(40., 40.), (55., 40.)]),
    ('C2', [(20., 20.), (60., 20.)]),
    ('C3', [(20., 20.), (60., 20.), (40., 50.)]),
    ('A3', [(10., 10.), (40., 40.), (70., 10.)]),
    ('AR', [(40., 40.), (60., 40.), (40., 70.)]),
    ('PP', [(40., 40.), (60., 40.)]),
])
def test_drawing_rows_mouse_equals_command_line(window, qtbot, command, places):
    mouse, typed = by_mouse_and_by_typing(qtbot, window, command, points(*places), setup=FRAME)
    assert mouse == typed


def test_line_chain_orthogonal_tangent_point_parallel_and_or_rows(window, qtbot):
    mouse, typed = by_mouse_and_by_typing(qtbot, window, 'LI', points((0., 0.), (50., 0.), (50., 30.)), setup=FRAME)
    assert mouse == typed and len(mouse) == 2
    base = (*FRAME, Line((0., 0.), (100., 0.)), Circle((50., 50.), 10.))
    mouse, typed = by_mouse_and_by_typing(qtbot, window, 'LO', [('pick', (70., 0.)), ('point', (30., 40.))], setup=base)
    assert mouse == typed and mouse[0].end == approx((mouse[0].start[0], 0.))
    mouse, typed = by_mouse_and_by_typing(qtbot, window, 'OR', [('pick', (70., 0.)), ('pick', (61., 50.))], setup=base)
    assert mouse == typed == [Line((60., 50.), (60., 0.))]
    mouse, typed = by_mouse_and_by_typing(qtbot, window, 'LT', [('point', (0., 50.)), ('pick', (50., 60.))], setup=base)
    assert mouse == typed
    copies = []
    for command in ('PA', 'MO'):                                        # LibreCAD parallel = GOKWORKS Ötele
        sketch = start(qtbot, window, base)
        send_command(qtbot, sketch, command)
        send_command(qtbot, sketch, '10')
        click(qtbot, sketch, (70., 1.))                                 # the side above the line
        copies.append(sketch.entities[-1])
    assert copies[0] == copies[1] and sorted((copies[0].start, copies[0].end)) == [(0., 10.), (100., 10.)]
