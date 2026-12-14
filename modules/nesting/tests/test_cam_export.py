"""Measure the emitted cutter path and its accounting independently of nesting."""

import csv
import math
from threading import Event

import ezdxf
import pytest
from shapely.geometry import Polygon, box

from modules.nesting.accounting import estimate_toolpath
from modules.nesting.cam_export import export_cam
from modules.nesting.core.toolpath import CutSettings, plan_cutting
from modules.nesting.dxf_export import export_dxf
from modules.nesting.dxf_import import read_dxf
from modules.nesting.geometry import placed
from modules.nesting.models import Part, Placement

from .test_cut_advice import fixture


def refresh(project,result):
    project.options.kerf = 1
    project.options.gap = 1
    result.digest = project.fingerprint()


def test_analytic_hole_and_outer_offset_leave_the_source_and_nominal_export_intact(tmp_path):
    source = tmp_path/'frame.dxf'
    doc = ezdxf.new(); doc.units = ezdxf.units.MM
    model = doc.modelspace()
    model.add_lwpolyline([(0,0),(100,0),(100,100),(0,100)],close=True)
    model.add_circle((50,50),10)
    doc.saveas(source)
    before = source.read_bytes()
    part, = read_dxf(source)
    project,result = fixture(part)
    refresh(project,result)

    cut, = export_cam(project,result,tmp_path/'cam',CutSettings())
    nominal, = export_dxf(project,result,tmp_path/'nominal')
    actual = ezdxf.readfile(cut).modelspace()
    published = ezdxf.readfile(nominal).modelspace()
    hole, = actual.query('CIRCLE[layer=="CUT_INNER"]')
    outline, = actual.query('LWPOLYLINE[layer=="CUT_OUTER"]')
    xs,ys = zip(*outline.get_points('xy'))
    assert (max(xs)-min(xs),max(ys)-min(ys)) == (101.,101.)
    assert hole.dxf.radius == 9.5
    assert hole.dxf.center.isclose((80,80,0))
    assert published.query('CIRCLE[layer=="PART_INNER"]')[0].dxf.radius == 10
    assert source.read_bytes() == before
    assert [e.dxf.layer for e in actual if e.dxf.layer.startswith('CUT_')] == ['CUT_INNER','CUT_OUTER']
    assert not ezdxf.readfile(cut).audit().has_errors
    with pytest.raises(ValueError,match='nominal parça DXF'):
        read_dxf(cut)

    directed, = export_cam(project,result,tmp_path/'arc',CutSettings(lead_in='arc',lead_out='arc'))
    model = ezdxf.readfile(directed).modelspace()
    first_lead = model.query('LWPOLYLINE[layer=="LEAD_IN"]')[0]
    circular, = model.query('LWPOLYLINE[layer=="CUT_INNER"]')
    assert circular.closed and circular.has_arc
    assert list(circular.get_points('xy'))[0] == pytest.approx(list(first_lead.get_points('xy'))[-1])
    assert all(segment.dxf.radius == pytest.approx(9.5) for segment in circular.virtual_entities())


@pytest.mark.parametrize('style',['line','arc'])
def test_leads_and_bridge_width_change_the_emitted_cut_and_pierce_count(tmp_path,style):
    project,result = fixture(Part.create('Frame',Polygon(box(0,0,100,100).exterior,[box(30,30,70,70).exterior])))
    refresh(project,result)
    config = CutSettings(lead_in=style,lead_out=style,lead_size=2,tabs=2,tab_width=1.5,rapid_speed=12)
    _,plain = next(plan_cutting(project,result,CutSettings()))
    _,plan = next(plan_cutting(project,result,config))
    assert plan.tab_count == 2 and len(plan.passes) == 4
    leads = [curve for cut in plan.passes for kind,curve in cut.strokes if kind!='cut']
    assert len(leads) == 4 and all(bool(curve.arc)==(style=='arc') for curve in leads)
    assert plan.cut_mm == pytest.approx(plain.cut_mm-2*(1.5+1.)+sum(curve.length for curve in leads))
    material = placed(project.parts[0],result.placements[0])
    assert all(curve.line.distance(material)>=.499 for curve in leads)
    for cut in plan.passes:
        assert all(math.dist(a.end,b.start)<=1e-7 for (_,a),(_,b) in zip(cut.strokes,cut.strokes[1:]))

    project.operations.price_table = [dict(material='S235JR',thickness=2,cut_price_m=10.,piercing_price=.5,
                                           speed_m_min=3.,pierce_seconds=2.)]
    result.digest = project.fingerprint()
    cut, = export_cam(project,result,tmp_path/'cam',config)
    exported = ezdxf.readfile(cut).modelspace()
    assert sum(e.dxf.layer == 'LEAD_IN' for e in exported) == 2
    if style=='arc':
        assert all(e.has_arc for e in exported.query('LWPOLYLINE[layer=="LEAD_IN"]'))
    with (cut.parent/'KESIM-HESABI.csv').open(encoding='utf-8-sig',newline='') as stream:
        summary, = csv.DictReader(stream,delimiter=';')
    assert int(summary['Delme']) == 4
    assert float(summary['Kesim yolu mm']) == pytest.approx(plan.cut_mm)
    assert float(summary['Boş hareket mm']) == pytest.approx(plan.rapid_mm)
    assert float(summary['Toplam sn']) == pytest.approx(plan.cut_mm/50+plan.rapid_mm/200+8)
    assert float(summary['Kesim + delme TL']) == round(plan.cut_mm/100+2,2)


@pytest.mark.parametrize(('spacing','saved'),[(1.,20.),(1.2,0.)])
def test_partial_common_line_is_counted_once_and_respects_spacing(spacing,saved):
    part = Part.create('Plate',box(0,0,30,40),quantity=2)
    project,result = fixture(part)
    result.placements.append(Placement(part.id,2,'s',1,60+spacing,50,0))
    refresh(project,result)
    _,plain = next(plan_cutting(project,result,CutSettings()))
    _,plan = next(plan_cutting(project,result,CutSettings(common_line=True)))
    assert plan.shared_mm == pytest.approx(saved)
    assert plain.cut_mm-plan.cut_mm == pytest.approx(saved)
    if saved:
        shared, = [cut for cut in plan.passes if cut.kind == 'shared']
        assert shared.owners == (0,1) and shared.length == pytest.approx(saved)
        assert plan.passes[0] is shared


def test_common_line_can_join_nearly_coincident_paths_with_checked_junctions():
    part = Part.create('Plate',box(0,0,30,40),quantity=2)
    project,result = fixture(part)
    result.placements.append(Placement(part.id,2,'s',1,61.006,50,0))
    refresh(project,result)
    _,strict = next(plan_cutting(project,result,CutSettings(common_line=True,common_shift=0.)))
    _,plan = next(plan_cutting(project,result,CutSettings(common_line=True,common_shift=.005)))
    assert strict.shared_mm == 0 and plan.shared_mm == pytest.approx(20)
    common, = [cut for cut in plan.passes if cut.kind=='shared']
    assert common.start == pytest.approx((60.503,50))
    assert common.end == pytest.approx((60.503,70))
    assert strict.cut_mm-plan.cut_mm == pytest.approx(20-4*.003)
    for cut in plan.passes:
        if cut.kind=='outer':
            assert [cut.start,cut.end]==[common.start,common.end] or [cut.end,cut.start]==[common.start,common.end]


def test_nested_part_releases_before_its_surrounding_hole():
    host = Part.create('Host',Polygon(box(0,0,100,100).exterior,[box(20,20,80,80).exterior]))
    small = Part.create('Insert',Polygon(box(0,0,30,30).exterior,[box(10,10,20,20).exterior]))
    project,result = fixture(host)
    project.parts.append(small)
    result.placements.append(Placement(small.id,1,'s',1,60,60,0))
    refresh(project,result)
    _,plan = next(plan_cutting(project,result,CutSettings()))
    assert [(cut.owners,cut.kind) for cut in plan.passes] == [((1,),'inner'),((1,),'outer'),((0,),'inner'),((0,),'outer')]


def test_heat_distance_prioritizes_a_distant_cut_over_a_nearby_cut():
    part = Part.create('Plate',box(0,0,20,20),quantity=3)
    project,result = fixture(part)
    result.placements.extend([Placement(part.id,2,'s',1,65,30,0),Placement(part.id,3,'s',1,160,30,0)])
    refresh(project,result)
    _,near = next(plan_cutting(project,result,CutSettings(heat_distance=0)))
    _,cool = next(plan_cutting(project,result,CutSettings(heat_distance=60)))
    assert [cut.owners for cut in near.passes] == [(0,),(1,),(2,)]
    assert [cut.owners for cut in cool.passes] == [(0,),(2,),(1,)]
    assert near.rapid_mm < cool.rapid_mm
    stats = estimate_toolpath(project,project.sheets[0],cool,None)
    assert stats['rapid_mm']>0 and stats['rapid_seconds'] is None and stats['total_seconds'] is None


def test_kerf_that_closes_the_hole_is_reported_without_publishing(tmp_path):
    small_hole = box(20,20,20.75,20.75)
    project,result = fixture(Part.create('Frame',Polygon(box(0,0,50,50).exterior,[small_hole.exterior])))
    refresh(project,result)
    target = tmp_path/'cam'
    with pytest.raises(ValueError,match='konturu kapatıyor'):
        export_cam(project,result,target,CutSettings())
    assert not target.exists()


def test_kerf_cannot_bridge_a_narrow_open_recess_without_reporting_it():
    outline = Polygon([(0,0),(30,0),(30,30),(16,30),(16,10),(15.2,10),(15.2,30),(0,30)])
    project,result = fixture(Part.create('Recess',outline))
    refresh(project,result)
    with pytest.raises(ValueError,match='dar girintide'):
        next(plan_cutting(project,result,CutSettings()))


def test_cancel_after_first_sheet_discards_the_whole_export(tmp_path):
    part = Part.create('Plate',box(0,0,30,40),quantity=2)
    project,result = fixture(part)
    result.placements.append(Placement(part.id,2,'s',2,30,30,0))
    refresh(project,result)
    target = tmp_path/'cam'
    stop = Event()

    def progress(done,*_):
        if done==1:
            stop.set()

    with pytest.raises(InterruptedError):
        export_cam(project,result,target,CutSettings(),stop=stop,progress=progress)
    assert not target.exists()
