"""Dimensions and text: exact values, DXF layers, and never part of the cut geometry."""

import ezdxf
import pytest
from PySide6.QtCore import Qt

from modules.nesting.dxf_import import read_dxf
from modules.nesting.sketch import Circle, Line, drawn_part, rectangle, save_sketch_dxf
from modules.nesting.sketch_annotation import (DIMENSION_LAYER, POINT_LAYER, TEXT_LAYER, AngularDimension, Mark, Note, RadialDimension,
                                               angular_dimension, label, layout, linear_dimension,
                                               measured)
from .test_nesting_gui import window  # noqa: F401
from .test_sketch_drafting import send_command
from .test_sketch_trim_ui import click, start

approx = pytest.approx
PLATE = [*rectangle((0., 0.), (100., 60.)), Circle((50., 30.), 10.)]


def test_dimension_values_and_layout_without_qt():
    slanted = linear_dimension((0, 0), (30, 40), (-8, 6))
    assert measured(slanted) == approx(50) and label(slanted) == '50'
    assert measured(linear_dimension((0, 0), (30, 40), (0, 50), 'horizontal')) == approx(30)
    assert label(linear_dimension((0, 0), (30, 40.5), (50, 0), 'vertical')) == '40,5'
    assert label(RadialDimension((0, 0), 10, 45)) == 'R10' and label(RadialDimension((0, 0), 10, 45, True)) == 'Ø20'
    segments, anchor, angle, text = layout(linear_dimension((0, 0), (100, 0), (50, -12), 'horizontal'))
    assert segments[0] == ((0, -12), (100, -12)) and anchor == approx((50, -11)) and angle == 0 and text == '100'
    assert layout(linear_dimension((0, 0), (0, 40), (-10, 0), 'vertical'))[2] == 90
    with pytest.raises(ValueError, match='farklı noktalar'):
        linear_dimension((0, 0), (0, 40), (5, 5), 'horizontal')


def test_annotations_go_to_their_own_dxf_layers_and_never_into_the_part(tmp_path):
    notes = [linear_dimension((0, 0), (100, 0), (50, -12), 'horizontal'),
             linear_dimension((100, 0), (100, 60), (112, 30), 'vertical'),
             RadialDimension((50, 30), 10, 45, True), Note((5, 65), 'S235JR · 2 mm')]
    path = save_sketch_dxf(PLATE, tmp_path / 'Ölçülü.dxf', annotations=notes)
    space = ezdxf.readfile(path).modelspace()
    dimensions = space.query('DIMENSION')
    assert len(dimensions) == 3 and {d.dxf.layer for d in dimensions} == {DIMENSION_LAYER}
    assert sorted(round(d.get_measurement(), 6) for d in dimensions) == [20, 60, 100]
    text, = space.query('TEXT')
    assert text.dxf.layer == TEXT_LAYER and text.dxf.text == 'S235JR · 2 mm'
    assert {e.dxf.layer for e in space.query('LINE CIRCLE')} == {'0'}
    part, = read_dxf(path, material='S235JR', thickness=2., quantity=1)
    plain = drawn_part(PLATE, 'Plaka', 'S235JR', 2., 1)
    assert part.polygon.area == approx(plain.polygon.area) and len(part.polygon.interiors) == 1
    assert part.polygon.bounds == approx((0, 0, 100, 60))


def test_dimension_and_text_tools_by_mouse_and_command_line(window, qtbot):
    sketch = start(qtbot, window, PLATE)
    send_command(qtbot, sketch, 'DH')
    assert sketch.text_height.isVisibleTo(sketch) and not sketch.radius.isVisibleTo(sketch)
    for text in ('0,0', '100,0', '50,-12'):
        send_command(qtbot, sketch, text)
    assert sketch.entities == PLATE and len(sketch.annotations) == 1
    assert measured(sketch.annotations[0]) == approx(100)
    assert not sketch.view.annotation_text.path().isEmpty()

    send_command(qtbot, sketch, 'DD')
    click(qtbot, sketch, (60., 30.))
    radial = sketch.annotations[-1]
    assert isinstance(radial, RadialDimension) and label(radial) == 'Ø20'

    send_command(qtbot, sketch, 'TX')
    assert sketch.note_text.isVisibleTo(sketch)
    send_command(qtbot, sketch, 'Delik Ø20')                 # not a point: becomes the text
    assert sketch.note_text.text() == 'Delik Ø20'
    send_command(qtbot, sketch, '5,65')
    assert sketch.annotations[-1] == Note((5., 65.), 'Delik Ø20', 3.5)
    assert sketch.entities == PLATE                           # nothing added to the cut geometry

    sketch.undo()
    assert len(sketch.annotations) == 2
    sketch.redo()
    sketch.method_actions['text']['erase'].trigger()
    click(qtbot, sketch, (50., -12.))
    assert len(sketch.annotations) == 2
    assert not any(getattr(a, 'kind', None) == 'horizontal' for a in sketch.annotations)

    sketch.code.setText('Ölçülü plaka')
    sketch.transfer()
    part = window.pages['nesting'].project.parts[-1]
    assert part.polygon.area == approx(drawn_part(PLATE, 'x', 'S235JR', 2., 1).polygon.area)
    sketch.view.setFocus()
    qtbot.keyClick(sketch.view, Qt.Key_Escape)
    sketch.clear()
    assert not sketch.entities and not sketch.annotations
    sketch.undo()
    assert sketch.entities == PLATE and len(sketch.annotations) == 2
    assert isinstance(sketch.entities[0], Line)


def test_points_are_dxf_points_on_their_own_layer_and_not_cut(window, qtbot, tmp_path):
    sketch = start(qtbot, window, PLATE)
    send_command(qtbot, sketch, 'PO')
    assert sketch.active_tool == 'point'
    send_command(qtbot, sketch, '20,20')
    click(qtbot, sketch, (80., 40.))
    assert sketch.entities == PLATE and sketch.annotations[0] == Mark((20., 20.)) and len(sketch.annotations) == 2
    assert sketch.annotations[1].position == approx((80., 40.), abs=.2)            # mouse pixel rounding
    assert not sketch.view.annotation_lines.path().isEmpty()
    path = save_sketch_dxf(sketch.entities, tmp_path / 'Noktalı.dxf', annotations=sketch.annotations)
    points = ezdxf.readfile(path).modelspace().query('POINT')
    assert [(p.dxf.location.x, p.dxf.location.y) for p in points] == [(20, 20), sketch.annotations[1].position]
    assert {p.dxf.layer for p in points} == {POINT_LAYER}
    part, = read_dxf(path, material='S235JR', thickness=2., quantity=1)
    assert part.polygon.area == approx(drawn_part(PLATE, 'x', 'S235JR', 2., 1).polygon.area)
    sketch.undo()
    assert sketch.annotations == [Mark((20., 20.))]
    sketch.method_actions['text']['erase'].trigger()
    click(qtbot, sketch, (20., 20.))
    assert not sketch.annotations


def test_angular_dimension_measures_the_sector_of_the_location(window, qtbot, tmp_path):
    base, slope = Line((0., 0.), (50., 0.)), Line((0., 0.), (30., 30.))
    inside = angular_dimension(base, slope, (20., 5.))
    assert isinstance(inside, AngularDimension) and inside.vertex == approx((0., 0.))
    assert (inside.start, inside.sweep, label(inside)) == (0, 45, '45°') and inside.radius == approx(20.6155, abs=1e-4)
    assert label(angular_dimension(base, slope, (0., 20.))) == '135°'
    assert label(angular_dimension(base, slope, (-20., -5.))) == '45°'
    segments, anchor, angle, text = layout(inside)
    assert len(segments) > 8 and text == '45°' and -90 < angle <= 90
    with pytest.raises(ValueError, match='Paralel'):
        angular_dimension(base, Line((0., 5.), (10., 5.)), (5., 3.))

    path = save_sketch_dxf([base, slope], tmp_path / 'Açı.dxf', annotations=[inside])
    dimension, = ezdxf.readfile(path).modelspace().query('DIMENSION')
    assert dimension.dxf.layer == DIMENSION_LAYER and dimension.get_measurement() == approx(45.)

    sketch = start(qtbot, window, (base, slope))
    send_command(qtbot, sketch, 'DA')
    assert sketch.method == 'angular'
    click(qtbot, sketch, (40., 0.))
    click(qtbot, sketch, (20., 20.))
    send_command(qtbot, sketch, '0,25')
    assert label(sketch.annotations[-1]) == '135°' and sketch.entities == [base, slope]



def test_leader_by_command_line_is_an_annotation_and_a_dxf_leader(window, qtbot, tmp_path):
    sketch = start(qtbot, window, PLATE)
    send_command(qtbot, sketch, 'LD')
    assert sketch.method == 'leader' and sketch.note_text.isVisibleTo(sketch)
    send_command(qtbot, sketch, 'Ø20 delik')
    for text in ('60,30', '75,45', '90,45'):
        send_command(qtbot, sketch, text)
    send_command(qtbot, sketch, '')                               # Enter finishes the leader
    item = sketch.annotations[-1]
    assert item.points == ((60., 30.), (75., 45.), (90., 45.)) and item.text == 'Ø20 delik'
    assert sketch.entities == PLATE and not sketch.pending
    path = save_sketch_dxf(sketch.entities, tmp_path / 'Kılavuz.dxf', annotations=sketch.annotations)
    space = ezdxf.readfile(path).modelspace()
    assert len(space.query('LEADER')) == 1 and space.query('TEXT')[0].dxf.text == 'Ø20 delik'
    part, = read_dxf(path, material='S235JR', thickness=2., quantity=1)
    assert len(part.polygon.interiors) == 1


def test_fit_keeps_dimensions_and_text_in_view(window, qtbot):
    sketch = start(qtbot, window, PLATE)
    sketch.commit(sketch.entities, annotations=[Note((0., 140.), 'Uzak not'), Mark((-80., 30.))])
    sketch.view.fit()
    visible = sketch.view.mapToScene(sketch.view.viewport().rect()).boundingRect()
    assert visible.contains(0., -140.) and visible.contains(-80., -30.) and visible.contains(100., 0.)


def test_construction_lines_snap_but_never_reach_the_cut_or_the_fit(window, qtbot, tmp_path):
    sketch = start(qtbot, window, PLATE)
    send_command(qtbot, sketch, 'XL')
    assert sketch.method == 'construction'
    send_command(qtbot, sketch, '0,0')
    send_command(qtbot, sketch, '100,60')                         # the plate diagonal, infinite
    guide = sketch.annotations[-1]
    assert guide.point == (0., 0.) and guide.angle == approx(30.9637565, abs=1e-6)
    assert sketch.entities == PLATE and not sketch.view.guide_lines.path().isEmpty()
    assert any(isinstance(e, Line) and abs(e.start[0]) > 1000 for e in sketch.snap_entities())
    sketch.view.fit()
    visible = sketch.view.mapToScene(sketch.view.viewport().rect()).boundingRect()
    assert visible.width() < 600                                  # the 4 m construction line is not fitted
    path = save_sketch_dxf(sketch.entities, tmp_path / 'Yardımcı.dxf', annotations=sketch.annotations)
    xline, = ezdxf.readfile(path).modelspace().query('XLINE')
    assert xline.dxf.layer == 'GOKWORKS-YARDIMCI'
    part, = read_dxf(path, material='S235JR', thickness=2., quantity=1)
    assert part.polygon.area == approx(drawn_part(PLATE, 'x', 'S235JR', 2., 1).polygon.area)
    sketch.code.setText('Yardımcılı')
    sketch.transfer()
    transferred = window.pages['nesting'].project.parts[-1]
    assert transferred.polygon.bounds == approx((0, 0, 100, 60))


def test_multi_line_note_is_written_as_mtext_and_typed_with_backslash_p(window, qtbot, tmp_path):
    import ezdxf
    from modules.nesting.sketch import save_sketch_dxf
    from modules.nesting.sketch_annotation import Note
    from .test_sketch_drafting import send_command as typed
    from .test_sketch_trim_ui import start as begin
    sketch = begin(qtbot, window, [Line((0., 0.), (100., 0.)), Line((100., 0.), (100., 60.)),
                                   Line((100., 60.), (0., 60.)), Line((0., 60.), (0., 0.))])
    typed(qtbot, sketch, 'tx')
    sketch.note_text.setText(r'S235 2 mm\PAdet 4')
    typed(qtbot, sketch, '10,30')
    note = sketch.annotations[-1]
    assert isinstance(note, Note) and note.text == 'S235 2 mm\nAdet 4'
    path = tmp_path/'yazi.dxf'
    save_sketch_dxf(sketch.entities, path, annotations=sketch.annotations)
    [mtext] = ezdxf.readfile(path).modelspace().query('MTEXT')
    assert mtext.text == r'S235 2 mm\PAdet 4' and mtext.dxf.layer == 'GOKWORKS-YAZI'


def test_text_angle_field_rotates_the_note_and_dxf_text(window, qtbot, tmp_path):
    import ezdxf
    from modules.nesting.sketch import save_sketch_dxf
    from modules.nesting.sketch_annotation import Note
    from .test_sketch_drafting import send_command as typed
    from .test_sketch_trim_ui import start as begin
    sketch = begin(qtbot, window, [Line((0., 0.), (100., 0.))])
    typed(qtbot, sketch, 'tx')
    assert sketch.text_angle.isVisibleTo(sketch) and sketch.note_text.isVisibleTo(sketch)
    sketch.note_text.setText('Kaynak yok')
    sketch.text_angle.setValue(30.)
    typed(qtbot, sketch, '10,20')
    note = sketch.annotations[-1]
    assert isinstance(note, Note) and note.angle == 30. and note.position == (10., 20.)
    path = tmp_path/'aci.dxf'
    save_sketch_dxf(sketch.entities, path, annotations=sketch.annotations)
    [text] = ezdxf.readfile(path).modelspace().query('TEXT')
    assert text.dxf.rotation == 30.


def test_left_turning_leader_ends_its_text_at_the_leader(tmp_path):
    from modules.nesting.sketch import save_sketch_dxf
    from modules.nesting.sketch_annotation import Leader
    from modules.nesting.sketch_ui import annotation_paths
    left = Leader(((60., 30.), (45., 45.), (30., 45.)), 'Pah 2x45')
    right = Leader(((60., 30.), (75., 45.), (90., 45.)), 'Pah 2x45')
    _lines, text = annotation_paths([left])
    box = text.boundingRect()
    assert box.right() <= 30. and box.right() > 25.                    # text runs left, ends by the leader
    _lines, text = annotation_paths([right])
    assert text.boundingRect().left() >= 90.
    path = save_sketch_dxf(list(PLATE), tmp_path/'sol.dxf', annotations=[left])
    [entity] = ezdxf.readfile(path).modelspace().query('TEXT')
    assert entity.dxf.halign == 2 and entity.dxf.align_point[0] < 30.     # right-aligned at the end


def test_text_font_is_chosen_and_written_as_a_dxf_text_style(window, qtbot, tmp_path):
    from modules.nesting.sketch import save_sketch_dxf
    from modules.nesting.sketch_annotation import Note
    from .test_sketch_drafting import send_command as typed
    from .test_sketch_trim_ui import start as begin
    sketch = begin(qtbot, window, [Line((0., 0.), (100., 0.))])
    typed(qtbot, sketch, 'tx')
    assert sketch.text_font.isVisibleTo(sketch) and sketch.text_font.currentData() == 'standard'   # LibreCAD default
    sketch.note_text.setText('ISO yazı')
    sketch.text_font.setCurrentIndex(sketch.text_font.findData('iso'))
    typed(qtbot, sketch, '10,20')
    sketch.note_text.setText('Satır 1\PSatır 2')
    sketch.text_font.setCurrentIndex(sketch.text_font.findData('arial'))
    typed(qtbot, sketch, '10,40')
    iso, arial = sketch.annotations[-2:]
    assert isinstance(iso, Note) and (iso.font, arial.font) == ('iso', 'arial')
    assert Note((0, 0), 'x').font == 'standard'
    path = tmp_path/'font.dxf'
    save_sketch_dxf(sketch.entities, path, annotations=[*sketch.annotations, Note((0., 50.), 'Standart')])
    document = ezdxf.readfile(path)
    space = document.modelspace()
    styles = {entity.dxf.text: entity.dxf.style for entity in space.query('TEXT')}
    assert styles == {'ISO yazı': 'GOKWORKS-ISO', 'Standart': 'Standard'}
    assert space.query('MTEXT')[0].dxf.style == 'GOKWORKS-ARIAL'
    assert document.styles.get('GOKWORKS-ISO').dxf.font == 'isocp.shx'
    sketch.text_font.setCurrentIndex(0)


def test_text_alignment_on_screen_and_in_dxf(window, qtbot, tmp_path):
    from modules.nesting.sketch import save_sketch_dxf
    from modules.nesting.sketch_annotation import ALIGNMENTS, Note
    from modules.nesting.sketch_ui import annotation_paths
    from .test_sketch_drafting import send_command as typed
    from .test_sketch_trim_ui import start as begin

    def box(align, text='Hiza'):
        return annotation_paths([Note((50., 20.), text, 5., 0., 'standard', align)])[1].boundingRect()

    left, right, centre = box('bottom_left'), box('bottom_right'), box('bottom_center')
    assert left.left() == approx(50, abs=1.) and right.right() == approx(50, abs=1.)
    assert (centre.left()+centre.right())/2 == approx(50, abs=1.)
    top, middle = box('top_left'), box('middle_left')
    assert top.top() == approx(-20, abs=1.) and left.bottom() >= -20-.01      # scene y is -world y
    assert (middle.top()+middle.bottom())/2 == approx(-20, abs=1.)
    two = box('top_right', 'Bir\nİki satır')
    assert two.top() == approx(-20, abs=1.) and two.right() == approx(50, abs=1.)

    sketch = begin(qtbot, window, [Line((0., 0.), (100., 0.))])
    typed(qtbot, sketch, 'tx')
    assert sketch.text_align.isVisibleTo(sketch) and sketch.text_align.currentData() == 'bottom_left'
    sketch.note_text.setText('Sağ üst')
    sketch.text_align.setCurrentIndex(sketch.text_align.findData('top_right'))
    typed(qtbot, sketch, '80,30')
    assert sketch.annotations[-1].align == 'top_right'
    notes = [*sketch.annotations, Note((0., 50.), 'A\nB', 3.5, 0., 'standard', 'middle_center')]
    path = save_sketch_dxf(sketch.entities, tmp_path/'hiza.dxf', annotations=notes)
    space = ezdxf.readfile(path).modelspace()
    [text] = space.query('TEXT')
    assert (text.dxf.halign, text.dxf.valign) == (2, 3) and (text.dxf.align_point.x, text.dxf.align_point.y) == approx((80, 30))
    [mtext] = space.query('MTEXT')
    assert mtext.dxf.attachment_point == ALIGNMENTS['middle_center'][2] and (mtext.dxf.insert.x, mtext.dxf.insert.y) == approx((0, 50))
    sketch.text_align.setCurrentIndex(0)
