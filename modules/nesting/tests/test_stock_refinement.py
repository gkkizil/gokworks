"""Finite-stock quality and independent geometry checks around real layouts."""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from threading import Event
from types import SimpleNamespace
import time

import pytest
from shapely.geometry import box, Polygon

from modules.nesting import engine
from modules.nesting.accounting import calculate
from modules.nesting.geometry import placed
from modules.nesting.materials import new_project
from modules.nesting.models import Part, Sheet, Placement, Result
from modules.nesting.search_budget import SearchBudget
from modules.nesting.validation import validate_result


def project(parts, sheets):
    p=new_project(); p.parts=parts; p.sheets=sheets
    p.options.margin=1; p.options.gap=3; p.options.kerf=.2
    p.options.rotation=False
    return p


def seed(p, positions):
    rows=[Placement(p.parts[i].id,instance,p.sheets[s].id,n,x,y,angle)
          for i,instance,s,n,x,y,angle in positions]
    result=Result(p.fingerprint(),rows,[],'fixture','1',0.,0,'')
    assert validate_result(p,result)
    return result


def refine(p, initial=None, stop=None):
    start=time.monotonic()
    return engine.nest(p,initial=initial,stop=stop,budget=SearchBudget(start,start+5,start+5,1))


def test_an_earlier_small_offcut_can_evacuate_into_a_later_large_plate():
    p=project([Part.create('Small bracket',box(0,0,20,80)),Part.create('Large bracket',box(0,0,70,80))],
              [Sheet('small','Offcut',30,100,stock=1),Sheet('large','Plate',100,100,stock=1)])
    initial=seed(p,[(0,1,0,1,1.1,1.1,0),(1,1,1,1,1.1,1.1,0)])
    before=deepcopy(asdict(initial)); source=deepcopy(asdict(p))
    result=refine(p,initial)
    assert validate_result(p,result) and not result.unplaced
    assert {(r.sheet_id,r.sheet_number) for r in result.placements}=={('large',1)}
    assert calculate(p,result)['waste_area']==2800
    assert asdict(p)==source and asdict(initial)==before


def test_small_blocker_relocation_removes_the_tail_plate_without_rebuilding_the_large_parts():
    sizes = [(6,4),(3,6),(2,5),(6,2),(4,2)]
    p = project([Part.create(str(i),box(0,0,w,h)) for i,(w,h) in enumerate(sizes)],
                [Sheet('s','Plate',10,10,stock=2)])
    p.options.margin = p.options.gap = p.options.kerf = 0
    initial = seed(p,[(0,1,0,1,0,0,0),(1,1,0,1,6,0,0),
                      (3,1,0,1,0,4,0),(4,1,0,1,5,6,0),(2,1,0,2,0,0,0)])
    before = deepcopy(asdict(initial)); source = deepcopy(asdict(p))
    result = refine(p,initial)
    assert validate_result(p,result) and len({r.sheet_number for r in result.placements}) == 1
    assert asdict(initial) == before and asdict(p) == source
    # The expensive large poses stay fixed; moving one small blocker is enough.
    for index in (0,1):
        assert next(r for r in result.placements if r.part_id==p.parts[index].id) == initial.placements[index]
    assert {(r.part_id,r.instance) for r in result.placements} == {(r.part_id,r.instance) for r in initial.placements}


def competing_plate_assignments(gap=0):
    # Full-height parts must partition as 5+3+2 and 4+2+2+2. Filling or
    # balancing greedily leaves a third plate, and small local exchanges stall.
    widths = (5, 4, 3, 2, 2, 2, 2)
    scale, height = 100., 160.
    margin, kerf = (10., .2) if gap else (0., 0.)
    edge = margin + kerf/2
    p = project([Part.create(str(i), box(0, 0, w*scale-gap, height)) for i, w in enumerate(widths)],
                [Sheet('s','Plate',10*scale-gap+2*edge+(.001 if gap else 0),height+2*edge,stock=3)])
    p.options.margin, p.options.gap, p.options.kerf = margin, gap, kerf
    initial = seed(p, [(i, 1, 0, n, edge+x*scale, edge, 0)
                       for i, n, x in ((0,1,0),(1,1,5),(2,2,0),(3,2,3),
                                       (4,2,5),(5,2,7),(6,3,0))])
    return p, initial


@pytest.mark.parametrize('gap',[0.,3.])
def test_beam_rebuild_compares_alternative_assignments_to_remove_a_plate(gap):
    p, initial = competing_plate_assignments(gap)
    before = deepcopy(asdict(initial))
    result = refine(p, initial)
    assert validate_result(p, result)
    assert {r.sheet_number for r in result.placements} == {1, 2}
    assert len(result.placements) == 7 and asdict(initial) == before
    assert calculate(p, result)['gross_area'] == 2*p.sheets[0].width*p.sheets[0].height


@pytest.mark.parametrize('gap',[0.,3.])
def test_exhausted_stock_can_reassign_parts_to_complete_the_order(gap):
    p, _ = competing_plate_assignments(gap)
    p.sheets[0].stock = 2
    result = refine(p)
    assert validate_result(p, result) and not result.unplaced
    assert {r.sheet_number for r in result.placements} == {1, 2}
    assert len(result.placements) == 7


def test_cancel_inside_plate_assignment_search_retains_the_verified_seed(monkeypatch):
    p, initial = competing_plate_assignments()
    before = deepcopy(asdict(initial))
    stop = Event()
    original = engine.refine_stock

    def cancel_during_beam(project, plates, place, bounds, checkpoint, commit):
        def stop_after_placement(part,sheet,previous,precise,guard):
            point = place(part,sheet,previous,precise,guard)
            if isinstance(previous, tuple) and point is not None:
                stop.set()
            return point
        return original(project, plates, stop_after_placement, bounds, checkpoint, commit)

    monkeypatch.setattr(engine, 'refine_stock', cancel_during_beam)
    result = refine(p, initial, stop)
    assert stop.is_set() and result.stopped and validate_result(p, result)
    assert {r.sheet_number for r in result.placements} == {1, 2, 3}
    assert len(result.placements) == 7 and asdict(initial) == before


def test_material_area_proves_twenty_large_copies_cannot_evacuate_without_search():
    from modules.nesting.stock_refinement import refine_stock
    p = project([Part.create('Large',box(0,0,35,35),quantity=20)],
                [Sheet('s','Plate',60,60,stock=20)])
    p.options.margin=10
    initial = seed(p,[(0,i,0,i,10.1,10.1,0) for i in range(1,21)])
    plates = [(p.sheets[0],r.sheet_number,[r]) for r in initial.placements]
    def forbidden(*args):raise AssertionError('Impossible consolidation must be rejected before geometric work')
    result,counts = refine_stock(p,plates,forbidden,lambda *args:(0,0,35,35),lambda:None,forbidden)
    assert result==plates and counts=={'s':20}


@pytest.mark.parametrize('interruption', ['failed-reinsert','cancel','local-deadline'])
def test_exchange_drafts_cannot_lose_displaced_instances_or_mutate_the_input(monkeypatch,interruption):
    from modules.nesting import stock_refinement
    p = project([Part.create('Small',box(0,0,20,20)),Part.create('Tail',box(0,0,60,60))],
                [Sheet('small','Plate A',100,100,stock=1),Sheet('big','Plate B',100,100,stock=1)])
    initial = seed(p,[(0,1,0,1,20,20,0),(1,1,1,1,1.1,1.1,0)])
    plates = [(p.sheets[0],1,[initial.placements[0]]),(p.sheets[1],1,[initial.placements[1]])]
    before = deepcopy(plates); completed = []; inserted = []; cancelled = [False]; clock = [0.]
    monkeypatch.setattr(stock_refinement,'time',SimpleNamespace(monotonic=lambda:clock[0]))
    def checkpoint():
        if cancelled[0]: raise InterruptedError('Caller cancelled')
    def place(part,sheet,previous,precise,guard):
        if part.id==p.parts[1].id and sheet.id=='small' and not previous:
            inserted.append(part.id)
            if interruption=='cancel':cancelled[0]=True
            if interruption=='local-deadline':clock[0]+=10
            return (1.1,1.1,0)
        return None  # Small blocker cannot be reinserted: never drop it.
    def run():
        return stock_refinement.refine_stock(p,plates,place,lambda *args:(0,0,20,20),
                                            checkpoint,lambda rows:completed.append(deepcopy(rows)))
    if interruption=='cancel':
        with pytest.raises(InterruptedError,match='Caller cancelled'):run()
    else:
        unchanged,counts = run()
        assert unchanged == plates and counts == {'small':1,'big':1}
    assert inserted and plates == before and completed == []


def test_exact_concave_repair_removes_a_plate_when_corner_moves_cannot():
    bracket=Polygon([(0,0),(100,0),(100,20),(20,20),(20,80),(100,80),(100,100),(0,100)])
    p=project([Part.create('C bracket',bracket),Part.create('Insert',box(0,0,50,40))],
              [Sheet('s','Plate',100,100,stock=2)])
    p.options.margin=p.options.gap=p.options.kerf=0
    initial=seed(p,[(0,1,0,1,0,0,0),(1,1,0,2,0,0,0)])
    result=refine(p,initial)
    assert validate_result(p,result) and {r.sheet_number for r in result.placements}=={1}
    shapes=[placed(p.part(r.part_id),r) for r in result.placements]
    assert shapes[0].intersection(shapes[1]).area<1e-6
    assert calculate(p,result)['waste_area']==2800


@pytest.mark.parametrize('locked',[False,True])
def test_smaller_stock_requires_a_real_allowed_rotation(locked):
    p=project([Part.create('Bar',box(0,0,60,20),grain_locked=locked)],
              [Sheet('large','Plate',100,100,stock=1),Sheet('small','Offcut',30,70,stock=1)])
    p.options.rotation=True
    initial=seed(p,[(0,1,0,1,1.1,1.1,0)])
    result=refine(p,initial)
    assert validate_result(p,result)
    assert result.placements[0].sheet_id==('large' if locked else 'small')
    assert result.placements[0].angle in ((0,180) if locked else (90,270))


def test_smaller_stock_translates_a_verified_layout_by_its_per_part_clearance():
    from modules.nesting.stock_refinement import refine_stock
    outline = box(0, 0, 45, 20)
    p = project([Part.create('Straight', outline),
                 Part.create('Curved', outline, curve_tolerance=2.25, endpoint_error=.75)],
                [Sheet('large', 'Plate', 130, 55, stock=1),
                 Sheet('small', 'Offcut', 101.3, 29, stock=1)])
    initial = seed(p, [(0, 1, 0, 1, 14, 15, 0), (1, 1, 0, 1, 65, 18, 0)])
    def require_rigid_translation(*args):
        raise AssertionError('The verified layout fits without rebuilding')
    draft, counts = refine_stock(p, [(p.sheets[0], 1, initial.placements)],
                                 require_rigid_translation, lambda *args: outline.bounds,
                                 lambda: None, lambda rows: None)
    assert counts == {'small': 1}
    rows = draft[0][2]
    assert validate_result(p, Result(p.fingerprint(), rows, [], 'fixture', '1', 0., 0, ''))
    assert rows[1].x - rows[0].x == pytest.approx(51)
    assert rows[1].y - rows[0].y == pytest.approx(3)


def test_stock_assignment_saves_the_only_narrow_slot_for_the_long_layout():
    p = project([Part.create('Short',box(0,0,37,21)),Part.create('Long',box(0,0,60,14))],
                [Sheet('large','Plate',82,35,stock=2),Sheet('narrow','Offcut',63,24,stock=1),
                 Sheet('tall','Offcut',32,56,stock=1)])
    p.options.rotation = True
    initial = seed(p,[(0,1,0,1,1.1,1.1,0),(1,1,0,2,1.1,1.1,0)])
    result = refine(p,initial)
    assert validate_result(p,result)
    short, long = (next(row for row in result.placements if row.part_id==part.id) for part in p.parts)
    assert short.sheet_id=='tall' and short.angle in (90,270)
    assert long.sheet_id=='narrow'
    assert calculate(p,result)['gross_area']==63*24+32*56


def test_shrinking_one_sheet_moves_only_the_parts_outside_the_smaller_stock():
    p = project([Part.create('Wide',box(0,0,60,30)),Part.create('Short',box(0,0,20,18)),
                 Part.create('Long',box(0,0,80,20))],
                [Sheet('large','Plate',100,50,stock=2),Sheet('medium','Offcut',65,35,stock=1)])
    initial = seed(p,[(0,1,0,1,1.1,1.1,0),(1,1,0,1,64.1,1.1,0),(2,1,0,2,1.1,1.1,0)])
    result = refine(p,initial)
    assert validate_result(p,result)
    assert [next(row.sheet_id for row in result.placements if row.part_id==part.id)
            for part in p.parts]==['medium','large','large']
    assert calculate(p,result)['gross_area']==65*35+100*50


@pytest.mark.parametrize('unusable',['empty','material','thickness','dimensions'])
def test_ineligible_smaller_stocks_cannot_replace_the_source(unusable):
    p=project([Part.create('Bar',box(0,0,60,20))],
              [Sheet('large','Plate',100,100,stock=1),Sheet('small','Offcut',70,40,stock=1)])
    s=p.sheets[1]
    if unusable=='empty':s.stock=0
    elif unusable=='material':s.material='AISI 304'
    elif unusable=='thickness':s.thickness=3
    else:s.width=5;s.height=500
    result=refine(p,seed(p,[(0,1,0,1,1.1,1.1,0)]))
    assert validate_result(p,result) and result.placements[0].sheet_id=='large'


def test_small_stock_quantity_is_reserved_once_and_numbering_stays_unique():
    p=project([Part.create('Bracket',box(0,0,60,60),quantity=2)],
              [Sheet('large','Plate',100,100,stock=2),Sheet('small','Offcut',70,70,stock=1)])
    initial=seed(p,[(0,1,0,1,1.1,1.1,0),(0,2,0,2,1.1,1.1,0)])
    result=refine(p,initial)
    assert validate_result(p,result)
    assert Counter(r.sheet_id for r in result.placements)=={'small':1,'large':1}
    assert {r.instance for r in result.placements}=={1,2}
    assert {r.sheet_number for r in result.placements}=={1}


def test_rebuilding_drops_unused_target_plates_from_stock_reservations():
    from modules.nesting.stock_refinement import refine_stock
    p=project([Part.create('Bracket',box(0,0,5,5),quantity=3)],
              [Sheet(k,k,100,100,stock=1) for k in ('source','a','b')])
    initial=seed(p,[(0,1,0,1,2,2,0),(0,2,1,1,2,2,0),(0,3,2,1,2,2,0)])
    plates=[(s,1,[r for r in initial.placements if r.sheet_id==s.id]) for s in p.sheets]
    rebuilding=False; committed=[]
    def place(part,sheet,previous,precise,guard):
        nonlocal rebuilding
        if sheet.id!='a':return None
        if not previous:rebuilding=True
        if rebuilding:return (2+10*len(previous),2,0)
        return None  # Simulate a failed heuristic move before a full rebuild.
    result,counts=refine_stock(p,plates,place,lambda *args:(0,0,5,5),lambda:None,
                              lambda rows:committed.append(deepcopy(rows)))
    assert counts=={'a':1} and len(result)==1 and len(result[0][2])==3
    assert all(rows for _,_,rows in committed[-1])
    assert validate_result(p,Result(p.fingerprint(),result[0][2],[],'fixture','1',0.,0,''))


@pytest.mark.parametrize('interruption',['cancel','timeout'])
def test_a_completed_stock_repair_survives_interruption_of_the_next_draft(monkeypatch,interruption):
    p=project([Part.create('Steel',box(0,0,20,20)),Part.create('Stainless',box(0,0,20,20),material='AISI 304')],
              [Sheet('steel','Plate',100,100,stock=1),Sheet('stainless','Plate',100,100,material='AISI 304',stock=1),
               Sheet('steel-small','Offcut',50,50,stock=1),Sheet('stainless-small','Offcut',50,50,material='AISI 304',stock=1)])
    initial=seed(p,[(0,1,0,1,1.1,1.1,0),(1,1,1,1,1.1,1.1,0)])
    before=deepcopy(asdict(initial)); stop=Event(); original=engine.refine_stock
    def repair(project,plates,place,bounds,checkpoint,commit):
        def committed(draft):
            commit(draft)
            if interruption=='cancel':stop.set()
            else:monkeypatch.setattr(engine,'time',SimpleNamespace(monotonic=lambda:time.monotonic()+100))
        return original(project,plates,place,bounds,checkpoint,committed)
    monkeypatch.setattr(engine,'refine_stock',repair)
    result=refine(p,initial,stop)
    assert validate_result(p,result) and not result.unplaced
    assert calculate(p,result)['gross_area']==12500
    assert asdict(initial)==before
    assert result.stopped if interruption=='cancel' else not result.stopped
    assert result.timed_out==(interruption=='timeout')


def test_incomplete_demand_opens_needed_stock_before_expensive_plate_repairs(monkeypatch):
    p=project([Part.create('Bracket',box(0,0,60,60),quantity=2)],[Sheet('s','Plate',100,100,stock=2)])
    initial=Result(p.fingerprint(),[Placement(p.parts[0].id,1,'s',3,1.1,1.1,0)],
                   [p.parts[0].id],'fixture','1',0.,0,'')
    assert validate_result(p,initial,complete=False)
    def forbidden(*args):raise AssertionError('Finish demand before plate repair')
    monkeypatch.setattr(engine,'refine_stock',forbidden)
    result=refine(p,initial)
    assert validate_result(p,result) and not result.unplaced
    assert {r.sheet_number for r in result.placements}=={1,2}


def test_bounds_filter_matches_unfiltered_search_with_different_curve_allowances(monkeypatch):
    p=project([Part.create('A',box(0,0,12,8),quantity=40,curve_tolerance=.03),
               Part.create('B',box(0,0,9,7),quantity=40,curve_tolerance=.08)],
              [Sheet('s','Plate',250,250,stock=1)])
    indexed=refine(p)
    class Unfiltered:
        T=None
    monkeypatch.setattr(engine,'asarray',lambda rows:Unfiltered())
    brute=refine(p)
    assert indexed.placements==brute.placements and not indexed.unplaced
    assert validate_result(p,indexed)
    shapes=[(r,p.part(r.part_id),placed(p.part(r.part_id),r)) for r in indexed.placements]
    for i,(a,part,shape) in enumerate(shapes):
        edge=p.options.margin+p.options.kerf/2+part.geometry_error
        assert box(edge-1e-6,edge-1e-6,250-edge+1e-6,250-edge+1e-6).covers(shape)
        for b,other,g in shapes[i+1:]:
            assert shape.intersection(g).area<1e-6
            assert shape.distance(g)+1e-6>=3+part.geometry_error+other.geometry_error


def test_bounds_filter_keeps_the_material_hole_available_in_a_dense_layout():
    frame=Polygon(box(0,0,600,600).exterior,[box(30,30,570,570).exterior])
    p=project([Part.create('Frame',frame),Part.create('Insert',box(0,0,20,20),quantity=70)],
              [Sheet('s','Plate',610,610,stock=1)])
    result=refine(p)
    assert validate_result(p,result) and not result.unplaced
    host=next(placed(p.part(r.part_id),r) for r in result.placements if r.part_id==p.parts[0].id)
    hole=Polygon(host.interiors[0])
    for row in result.placements:
        if row.part_id==p.parts[1].id:
            g=placed(p.part(row.part_id),row)
            assert hole.covers(g) and host.distance(g)+1e-6>=3
