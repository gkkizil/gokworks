"""S4: bend-line layers never break the contour; optional engraving uses the marking path."""
import ezdxf
import pytest

from modules.dfm_analyzer.importers import dxf as dfm_dxf
from modules.nesting.dxf_import import read_dxf
from modules.nesting.import_plan import normalize_options
from modules.nesting.storage import validate_imports
from shared import dxf_layers


def flat_pattern(tmp_path, layer='BEND_LINES'):
    """100 × 60 plate with a bend line touching both edges, as SOLIDWORKS exports it."""
    doc = ezdxf.new('R2018'); doc.units = 4; m = doc.modelspace()
    doc.layers.add(layer)
    m.add_lwpolyline([(0, 0), (100, 0), (100, 60), (0, 60)], close=True)
    m.add_line((40, 0), (40, 60), dxfattribs={'layer': layer})
    path = tmp_path/'BRAKET - 2 mm - 3 adet.dxf'; doc.saveas(path); return path


def test_one_rule_is_shared_by_dfm_and_nesting():
    assert dfm_dxf.is_bend_layer is dxf_layers.is_bend_layer
    assert all(dxf_layers.is_bend_layer(name) for name in ('BEND', 'bend_lines', 'Büküm', 'BUKUM-UP'))
    assert not dxf_layers.is_bend_layer('0') and not dxf_layers.is_bend_layer('KESIM')


@pytest.mark.parametrize('layer', ['BEND_LINES', 'Büküm'])
def test_bend_layer_is_left_out_of_the_cut_contour(tmp_path, layer):
    path = flat_pattern(tmp_path, layer); before = path.read_bytes()
    parts = read_dxf(path)
    assert len(parts) == 1 and parts[0].area == pytest.approx(6000)
    assert parts[0].source_marking is None
    assert any('kesim konturuna alınmadı' in note and layer.casefold() in note for note in parts[0].notes)
    assert path.read_bytes() == before


def test_bend_lines_can_be_engraved_as_marking(tmp_path):
    parts = read_dxf(flat_pattern(tmp_path), bend_marking=True)
    assert len(parts) == 1 and parts[0].area == pytest.approx(6000)
    assert parts[0].source_marking is not None
    assert any('markalama olarak işlendi' in note for note in parts[0].notes)


def test_option_is_validated_and_saved_with_import_records():
    assert normalize_options({})['bend_marking'] is False
    assert normalize_options({'bend_marking': True})['bend_marking'] is True
    with pytest.raises(ValueError):
        normalize_options({'bend_marking': 'evet'})
    entry = dict(id='a', source='x.dxf', detail='', status='success', options={'bend_marking': True})
    assert validate_imports([entry])[0]['options']['bend_marking'] is True
    with pytest.raises(ValueError):
        validate_imports([dict(entry, options={'bend_marking': 1})])
