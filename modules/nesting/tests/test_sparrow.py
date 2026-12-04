"""Actual native Sparrow, finite stock, independent geometry and worker lifecycle."""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
import hashlib
import json
import subprocess
import sys
from threading import Event, Timer
import time

import pytest
from shapely import affinity
from shapely.geometry import box, Point, MultiPolygon, Polygon

from modules.nesting import sparrow
from modules.nesting.accounting import calculate
from modules.nesting.dxf_export import export_dxf
from modules.nesting.geometry import placed
from modules.nesting.materials import new_project
from modules.nesting.models import Part, Sheet, uid
from modules.nesting.sparrow import nest
from modules.nesting.storage import save_project, load_project
from modules.nesting.validation import validate_result


def project(shape=None, quantity=4, width=150, height=100):
    p=new_project(); p.parts=[Part.create('A',box(0,0,30,20) if shape is None else shape,quantity=quantity)]
    p.sheets=[Sheet(uid(),'Test sac',width,height,stock=20)]
    p.options.engine='Sparrow'; p.options.quality='Hızlı'; p.options.seconds=12
    return p


@pytest.mark.parametrize('geometry',[
    box(0,0,30,20),box(-1000,200, -970,220),
    Polygon(list(box(0,0,30,20).exterior.coords)[::-1]),
    box(0,0,30,20).difference(Point(15,10).buffer(4)),
    Polygon([(0,0),(30,0),(30,8),(10,8),(10,20),(0,20)])])
def test_native_contours_quantities_clearance_and_source_survive(geometry):
    p=project(geometry); before=deepcopy(asdict(p)); reports=[]
    r=nest(p,progress=lambda *args:reports.append(args))
    assert validate_result(p,r) and len(r.placements)==4
    assert r.engine=='Sparrow' and 'spyrrow 0.10.0' in r.engine_version
    assert asdict(p)==before and reports
    assert calculate(p,r)['part_count']==4


def test_multiple_finite_plates_and_exhausted_stock_are_explicit():
    p=project(quantity=5,width=65,height=55); p.sheets[0].stock=2
    p.options.rotation=False
    r=nest(p)
    assert validate_result(p,r,complete=False)
    assert len(r.placements)==2 and len(r.unplaced)==3
    assert {x.sheet_number for x in r.placements}=={1,2}
    with pytest.raises(ValueError,match='yerleşmedi'): validate_result(p,r)


@pytest.mark.parametrize('transposed',[False,True])
def test_native_clearance_combines_only_the_two_involved_part_errors(transposed):
    plate_size = (29, 104) if transposed else (104, 29)
    part_size = (20, 45) if transposed else (45, 20)
    geometry = box(0, 0, *part_size)
    p = project(geometry, quantity=1, width=plate_size[0], height=plate_size[1])
    p.parts[0].curve_tolerance = 2.25
    p.parts[0].endpoint_error = .75
    p.parts.append(Part.create('Straight', geometry))
    p.options.rotation = False
    p.options.margin = 1
    p.options.seconds = 6
    p.sheets[0].stock = 1
    before = deepcopy(asdict(p))

    result = nest(p)
    assert validate_result(p,result) and len(result.placements) == 2
    assert {r.sheet_number for r in result.placements} == {1}
    contours = []
    for r in result.placements:
        part = p.part(r.part_id)
        contour = placed(part, r)
        edge = p.options.margin + p.options.kerf/2 + part.geometry_error
        assert box(edge,edge,plate_size[0]-edge,plate_size[1]-edge).covers(contour)
        contours.append(contour)
    assert contours[0].distance(contours[1]) >= 6
    assert asdict(p) == before


def test_dense_native_outline_keeps_the_original_padded_contour(monkeypatch):
    shape = Point(250,100).buffer(70,quad_segs=256).difference(Point(305,99).buffer(38,quad_segs=128))
    p = project(shape,quantity=1,width=3000,height=1500)
    p.parts[0].curve_tolerance = .12
    original = p.parts[0].polygon
    before = deepcopy(asdict(p))
    requests = []
    monkeypatch.setattr(sparrow, '_available', lambda: None)
    monkeypatch.setattr(sparrow, '_run', lambda request, *_: requests.append(request))

    nest(p)

    clearance = max(p.options.gap,p.options.kerf)/2 + .006 + p.parts[0].geometry_error
    padded = Polygon(original.exterior).buffer(clearance,join_style=2)
    left,bottom,*_ = original.bounds
    expected = affinity.scale(affinity.translate(padded,-left,-bottom),1/3000,1/3000,origin=(0,0))
    proposed = Polygon(requests[0]['items'][0]['shape'])
    assert len(proposed.exterior.coords) < .75 * len(padded.exterior.coords)
    assert proposed.buffer(1e-12).covers(expected)
    assert asdict(p) == before


@pytest.mark.parametrize('quantity',[1,3])
def test_sparse_small_parts_on_a_large_stock_do_not_collapse_the_native_strip(quantity):
    p=project(Polygon([(0,0),(0,30),(50,30),(50,0)]),quantity=quantity,width=1250,height=2500)
    result=nest(p)
    assert len(result.placements)==quantity and validate_result(p,result)


def test_material_thickness_and_allowed_angles_are_retained():
    p=project(box(0,0,80,10),quantity=2,width=45,height=110)
    p.options.angles=[90,270]
    other=deepcopy(p.sheets[0]); other.id=uid(); other.material='AISI 304'; p.sheets.insert(0,other)
    r=nest(p)
    assert validate_result(p,r)
    assert all(x.sheet_id==p.sheets[1].id and x.angle in (90,270) for x in r.placements)
    p.parts[0].grain_locked=True
    r=nest(p)
    assert not r.placements and len(r.unplaced)==2 and validate_result(p,r,complete=False)


def test_oversized_or_disconnected_parts_do_not_get_resized_or_hulled():
    p=project(box(0,0,200,300))
    r=nest(p); assert not r.placements and len(r.unplaced)==4
    p.parts[0].geometry=Part.create('group',MultiPolygon([box(0,0,10,10),box(20,0,30,10)])).geometry
    with pytest.raises(ValueError,match='tek bağlı'): nest(p)


def test_old_nfp_hashes_and_sparrow_project_results_round_trip(tmp_path):
    p=project(); p.options.engine='GOKWORKS NFP'
    legacy=asdict(p); legacy['options'].pop('engine')
    legacy.pop('order')                       # sets/spares and price rows (version 2) are absent in old files
    for key in ('price_table', 'bend_price', 'bend_setup'):
        legacy['operations'].pop(key)
    for part in legacy['parts']:
        part.pop('marking')
        part.pop('source_marking')
        part.pop('base_quantity')
        part.pop('bend_count')
        part.pop('quantity_is_total')
        for key in ('priority', 'rotation_mode', 'allow_mirror', 'grain_angle'):
            part.pop(key)
    for sheet in legacy['sheets']:
        sheet.pop('geometry')
        sheet.pop('geometry_error')
        sheet.pop('grain_angle')
    expected=hashlib.sha256(json.dumps(legacy,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()
    assert p.fingerprint()==expected
    path=tmp_path/'old.goknest.json'
    save_project(p,path)
    data=json.loads(path.read_text())
    assert data['project']['sheets']==legacy['sheets']
    data['project']=legacy
    path.write_text(json.dumps(data)); old,_=load_project(path)
    assert old.fingerprint()==expected and old.options.engine=='GOKWORKS NFP'
    old.options.engine='Sparrow'; assert old.fingerprint()!=expected
    r=nest(old); path=tmp_path/'new.goknest.json'; save_project(old,path,r)
    loaded,saved=load_project(path)
    assert saved==r and loaded.options.engine=='Sparrow' and validate_result(loaded,saved)
    files=export_dxf(loaded,saved,tmp_path/'dxf-output')
    assert files and all(f.stat().st_size>1000 for f in files)


def test_pre_cancel_returns_a_valid_unplaced_result():
    p=project(); stop=Event(); stop.set(); r=nest(p,stop=stop)
    assert r.stopped and not r.placements and len(r.unplaced)==4
    assert validate_result(p,r,complete=False)


def test_estimated_stock_count_does_not_starve_the_first_worker(monkeypatch):
    p = project(box(0,0,45,20),quantity=2,width=104,height=29)
    p.parts[0].curve_tolerance = 2.25
    p.parts[0].endpoint_error = .75
    p.options.margin = 1
    p.options.rotation = False
    p.options.seconds = 5
    attempts = []

    def capture(request, deadline, stop):
        attempts.append(deadline-time.monotonic())
        return None

    monkeypatch.setattr(sparrow,'_run',capture)
    nest(p)
    assert attempts[0] > sparrow.WORKER_STARTUP_SECONDS + 1.6


def test_single_sparrow_strip_supplies_two_identical_finite_sheets():
    p = project(box(0,0,20,15),quantity=4,width=50,height=25)
    part = p.parts[0]
    specs = {part.id:dict(part=part,demand=4,angles=[0],origin=(0,0))}
    rows = [dict(id=part.id,x=x,y=0,angle=0) for x in (0,25,60,85)]
    poses = sparrow._poses(rows,specs,1,0,0,p.sheets[0],1,Counter(),copies=2)
    assert [(row.sheet_number,row.x) for row in poses] == [(1,0),(1,25),(2,0),(2,25)]
    assert [row.instance for row in poses] == [1,2,3,4]


@pytest.mark.parametrize('cancel',[False,True])
def test_missing_short_strip_snapshots_retry_only_with_time_and_no_cancellation(monkeypatch,cancel):
    p = project(box(-1000,200,-970,220))
    stop = Event()
    native = sparrow._run
    calls = []

    def short_startup(request,deadline,signal):
        calls.append((request['seed'],deadline-time.monotonic()))
        if len(calls)<=2:
            if cancel and len(calls)==2:
                stop.set()
            return None
        return native(request,deadline,signal)

    monkeypatch.setattr(sparrow,'_run',short_startup)
    result = nest(p,stop=stop)
    if cancel:
        assert result.stopped and len(calls)==2 and not result.placements
        assert validate_result(p,result,complete=False)
    else:
        assert validate_result(p,result)
        assert [seed for seed,_ in calls]==[p.options.seed,p.options.seed+1,p.options.seed]
        assert calls[2][1]>max(duration for _,duration in calls[:2])


@pytest.mark.parametrize('cancel',[False,True])
def test_worker_is_killed_and_reaped_on_deadline_or_cancel(monkeypatch,cancel):
    original=subprocess.Popen; children=[]
    def blocking(*args,**kwargs):
        child=original([sys.executable,'-c','import time; time.sleep(30)'],**kwargs)
        children.append(child); return child
    monkeypatch.setattr(sparrow.subprocess,'Popen',blocking)
    stop=Event(); timer=Timer(.15,stop.set) if cancel else None
    if timer: timer.start()
    started=time.monotonic()
    try: assert sparrow._run({},started+(3 if cancel else .15),stop) is None
    finally:
        if timer: timer.cancel(); timer.join()
    assert time.monotonic()-started<2 and len(children)==1 and children[0].poll() is not None


def test_first_snapshot_can_arrive_after_the_soft_slice(monkeypatch):
    original = subprocess.Popen
    def delayed_worker(command,**kwargs):
        code = ('import pathlib,sys,time; time.sleep(.28); '
                'pathlib.Path(sys.argv[1]).with_name("result.json").write_text('
                '\'{"ok": true, "placements": []}\', encoding="utf-8")')
        return original([sys.executable,'-c',code,command[-1]],**kwargs)

    monkeypatch.setattr(sparrow.subprocess,'Popen',delayed_worker)
    started = time.monotonic()
    assert sparrow._run({'first_snapshot_deadline':started+3},started+.08,None) == []


def test_native_snapshot_is_available_while_worker_is_still_running(monkeypatch):
    original = subprocess.Popen
    children = []
    stop = Event()

    def worker(command,**kwargs):
        code = ('import pathlib,sys,time; '
                'pathlib.Path(sys.argv[1]).with_name("result.json").write_text('
                '\'{"ok": true, "placements": []}\', encoding="utf-8"); time.sleep(30)')
        child = original([sys.executable,'-c',code,command[-1]],**kwargs)
        children.append(child)
        return child

    def preview(rows):
        assert rows == [] and children[0].poll() is None
        stop.set()

    monkeypatch.setattr(sparrow.subprocess,'Popen',worker)
    assert sparrow._run({},time.monotonic()+8,stop,on_snapshot=preview) == []
    assert stop.is_set() and children[0].poll() is not None


@pytest.mark.parametrize('bad',[
    [dict(id='unknown',x=1,y=1,angle=0)],
    [dict(id='a',x=float('nan'),y=1,angle=0)],
    [dict(id='a',x=1,y=1,angle=45)],
    [dict(id='a',x=1,y=1,angle=0)]*2])
def test_native_identity_angles_and_nonfinite_poses_are_rejected(bad):
    p=project(quantity=1); part=p.parts[0]; part.id='a'
    specs={'a':dict(part=part,demand=1,angles=[0],origin=(0,0))}
    with pytest.raises(ValueError): sparrow._poses(bad,specs,1,0,0,p.sheets[0],1,Counter())


def test_native_failure_does_not_silently_switch_engine(monkeypatch):
    p=project()
    def fail(*args): raise ValueError('native failure')
    monkeypatch.setattr(sparrow,'_run',fail)
    with pytest.raises(ValueError,match='native failure'): nest(p)
