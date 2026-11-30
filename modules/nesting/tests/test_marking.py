"""Production marks are model-space strokes whose positions survive sheet export."""

from dataclasses import replace
import csv

import ezdxf
import pytest
from shapely import affinity
from shapely.geometry import MultiLineString, box

from modules.nesting.dxf_export import export_dxf
from modules.nesting.dxf_import import read_dxf
from modules.nesting.geometry import placed
from modules.nesting.marking import LAYER, part_mark, placement_mark
from modules.nesting.materials import new_project
from modules.nesting.models import Marking, Part, Placement, Result, Sheet
from modules.nesting.storage import load_project, save_project
from modules.nesting.validation import validate_result


def marked_project():
    project = new_project()
    project.name = 'İş 51'
    shape = box(0,0,100,60).difference(box(32,15,68,45))
    part = Part.create('ÖLÇÜ-ŞĞİı',shape,quantity=2,curve_tolerance=.1,
                       marking=Marking('={parca}-{sira}',height=3,clearance=2))
    project.parts = [part]
    project.sheets = [Sheet('s','Sac',200,150,stock=2)]
    rows = [Placement(part.id,1,'s',1,12,12,0),Placement(part.id,2,'s',2,95,15,90)]
    result = Result(project.fingerprint(),rows,[],'test','1',0,1,'')
    return project,part,result


@pytest.mark.parametrize('separate',[True,False])
def test_automatic_mark_avoids_holes_and_exports_per_copy_on_its_own_layer(tmp_path,separate):
    project,part,result = marked_project()
    assert validate_result(project,result)
    paths = export_dxf(project,result,tmp_path/'out',separate=separate)
    assert len(paths)==(2 if separate else 1)
    for index,placement in enumerate(result.placements):
        doc = ezdxf.readfile(paths[index if separate else 0])
        original = placement_mark(project,part,placement)
        panel = placed(part,placement).buffer(-(2+.1+project.options.kerf/2))
        assert panel.covers(original.strokes)
        entities = [item for item in doc.modelspace().query('LWPOLYLINE')
                    if item.dxf.layer==LAYER and item.get_xdata('GOKWORKS_MARK')[0].value==index+1]
        assert entities and all(not item.closed for item in entities)
        expected = affinity.translate(original.strokes,0 if separate else index*300,0)
        paths_as_lines = MultiLineString([list(item.get_points('xy')) for item in entities])
        assert paths_as_lines.equals_exact(expected,1e-8)
    with (tmp_path/'out'/'MARKALAMA.csv').open(encoding='utf-8-sig',newline='') as stream:
        rows = list(csv.DictReader(stream,delimiter=';'))
    assert [(row['Örnek'],row['Metin']) for row in rows]==[('1',"'=ÖLÇÜ-ŞĞİı-1"),('2',"'=ÖLÇÜ-ŞĞİı-2")]
    assert LAYER not in (tmp_path/'out'/'KESIM-SIRASI.csv').read_text(encoding='utf-8-sig')
    assert 'Markalamayı kesimden önce' in (tmp_path/'out'/'KESIM-NOTLARI.txt').read_text(encoding='utf-8')


def test_an_invalid_manual_mark_does_not_publish_a_partial_export(tmp_path):
    project,part,result = marked_project()
    part.marking = Marking('A',height=3,x=50,y=30)
    result = replace(result,digest=project.fingerprint())
    assert validate_result(project,result)
    with pytest.raises(ValueError,match='parça içine sığmıyor'):
        export_dxf(project,result,tmp_path/'out')
    assert not (tmp_path/'out').exists()


def test_marking_settings_are_saved_without_changing_the_placement_signature(tmp_path):
    project,part,result = marked_project()
    signature = project.placement_fingerprint()
    part.marking = Marking('{proje} {sira}/{adet}',height=4,angle=90,x=15,y=30)
    assert project.placement_fingerprint()==signature
    result = replace(result,digest=project.fingerprint())
    path = tmp_path/'marked.goknest.json'
    save_project(project,path,result)
    loaded,saved = load_project(path)
    assert saved==result and loaded.parts[0].marking==part.marking
    before = part_mark(project,part,2)
    after = part_mark(loaded,loaded.parts[0],2)
    assert after.text==before.text=='İş 51 2/2'
    assert after.strokes.equals_exact(before.strokes,1e-8)


@pytest.mark.parametrize('drawing_layout',[False,True])
def test_imported_marking_layers_keep_vectors_out_of_cut_geometry(tmp_path,drawing_layout):
    source = tmp_path/'engraved.dxf'
    doc = ezdxf.new('R2018'); doc.units = ezdxf.units.MM
    doc.layers.new('SCRIBE')
    msp = doc.modelspace()
    if drawing_layout:
        msp.add_lwpolyline([(0,0),(155,0),(155,120),(0,120)],close=True)
        msp.add_text('2 adet',dxfattribs={'insert':(15,15),'height':5})
    msp.add_lwpolyline([(25,30),(125,30),(125,100),(25,100)],close=True)
    msp.add_line((35,40),(45,48),dxfattribs={'layer':'SCRIBE'})
    msp.add_line((45,40),(35,48),dxfattribs={'layer':'SCRIBE'})
    doc.saveas(source)
    before = source.read_bytes()

    part, = read_dxf(source,marking_layers=['scribe'],drawing_layout=drawing_layout)

    assert source.read_bytes()==before and part.polygon.equals(box(0,0,100,70))
    assert part.quantity == (2 if drawing_layout else 1)
    project = new_project(); project.parts = [part]
    preview = part_mark(project,part,1)
    assert preview.text=='DXF izleri'
    assert preview.strokes.equals(MultiLineString([[(10,10),(20,18)],[(20,10),(10,18)]]))
    assert ezdxf.readfile(source).modelspace().query('LINE')
    checked_path = tmp_path/'source-mark.goknest.json'
    save_project(project,checked_path)
    saved,_ = load_project(checked_path)
    assert part_mark(saved,saved.parts[0],1).strokes.equals(preview.strokes)


def test_source_mark_must_belong_to_material_and_cannot_cross_a_hole(tmp_path):
    source = tmp_path/'bad-mark.dxf'
    doc = ezdxf.new(); doc.units = ezdxf.units.MM
    doc.layers.new(LAYER)
    doc.modelspace().add_lwpolyline([(0,0),(40,0),(40,40),(0,40)],close=True)
    doc.modelspace().add_circle((20,20),5)
    doc.modelspace().add_line((10,20),(30,20),dxfattribs={'layer':LAYER})
    doc.saveas(source)
    with pytest.raises(ValueError,match='tek bir parçanın malzemesi'):
        read_dxf(source)


def test_rotated_text_fits_an_angled_strip_without_using_its_axis_aligned_envelope():
    project = new_project()
    strip = affinity.rotate(box(-25,-4,25,4),35,origin=(0,0))
    part = Part.create('A',strip,marking=Marking('MARK-001',height=3,angle=35))
    mark = part_mark(project,part,1)
    assert strip.buffer(-1.1).covers(mark.strokes)
    assert not strip.covers(mark.strokes.envelope)


@pytest.mark.parametrize('template',['{parca.upper}', '{sira:04}', '{}', '{proje!r}', '{sira'])
def test_marking_templates_accept_only_explicit_traceability_fields(template):
    project,part,_ = marked_project()
    part.marking = Marking(template)
    with pytest.raises(ValueError,match='Markalama'):
        project.validate()
