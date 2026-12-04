"""Sparrow is the primary seed; actual NFP refinement improves that same plan."""
from copy import deepcopy
from contextlib import contextmanager
from dataclasses import asdict, replace
from random import Random
from threading import Event
import time

import pytest
from shapely.geometry import box, MultiPolygon, Polygon

from modules.nesting import constructive, engine, packing_solver, sparrow, solver
from modules.nesting import ENGINE_VERSION
from modules.nesting.core import annealing
from modules.nesting.layout_score import layout_rank, layout_score
from modules.nesting.models import Part, Placement, Result
from modules.nesting.search_budget import SearchBudget
from modules.nesting.storage import save_project, load_project
from modules.nesting.validation import validate_result
from .test_hole_nesting import frame, setup


def project():
    p=setup([Part.create('Frame',frame()),Part.create('Insert',box(0,0,25,25),quantity=4)])
    p.options.seconds=6
    return p


def one_pass(seconds=2):
    start=time.monotonic()
    return SearchBudget(start,start+seconds,start+seconds,1)


def test_real_sparrow_seed_is_improved_in_place_using_holes_and_plate_evacuation():
    p=project(); source=deepcopy(asdict(p))
    seed=sparrow.nest(p); before=deepcopy(asdict(seed))
    assert not seed.unplaced and len({x.sheet_number for x in seed.placements})==2
    result=engine.nest(p,initial=seed,budget=one_pass())
    assert result.iterations==1 and validate_result(p,result)
    assert len({x.sheet_number for x in result.placements})==1
    host_before=next(x for x in seed.placements if x.part_id==p.parts[0].id)
    host_after=next(x for x in result.placements if x.part_id==p.parts[0].id)
    assert (host_before.part_id,host_before.instance)==(host_after.part_id,host_after.instance)
    assert layout_score(p,result)<layout_score(p,seed)
    assert asdict(p)==source and asdict(seed)==before


def test_published_plans_are_verified_and_improve_until_final_result():
    p = project()
    previews = []

    def observe(plan):
        assert validate_result(p,plan,complete=False)
        score = layout_rank(p,plan)
        assert not previews or score < previews[-1]
        previews.append(score)

    result = solver.nest(p,on_best=observe)
    assert previews and previews[-1] == layout_rank(p,result)
    assert validate_result(p,result) and previews[-1][2] == 1


def test_cancellation_preserves_an_earlier_native_snapshot(monkeypatch):
    p = project()
    p.parts = p.parts[:1]
    part, sheet = p.parts[0], p.sheets[0]
    plan = Result(p.fingerprint(),[Placement(part.id,1,sheet.id,1,5,5,0)],[],
                  'Sparrow','fixture',0.,1,'2026-12-04')
    stop = Event()

    @contextmanager
    def no_finite(*args):
        yield None

    def strip(*args,**kw):
        kw['on_candidate'](plan)
        stop.set()
        return replace(plan,placements=[],unplaced=[part.id],stopped=True)

    monkeypatch.setattr(sparrow,'nest',strip)
    monkeypatch.setattr(packing_solver,'search',no_finite)
    previews = []
    result = solver.nest(p,stop=stop,on_best=previews.append)
    assert len(previews)==1 and not previews[0].stopped
    assert result.stopped and validate_result(p,result)
    assert result.placements == previews[0].placements


def test_annealing_is_run_inside_the_existing_search_budget(monkeypatch):
    p = project()
    p.options.rotation = False
    visits = []
    propose = annealing.neighbour

    def neighbour(*args):
        visits.append(True)
        return propose(*args)

    monkeypatch.setattr(annealing,'neighbour',neighbour)
    start = time.monotonic()
    budget = SearchBudget(start,start+8,start+8,4)
    result = engine.nest(p,budget=budget)
    assert len(visits)==2 and result.iterations==4 and validate_result(p,result)


def test_annealing_cools_uphill_moves_but_rejects_extra_plates():
    current = ((),0,1,100.,80.)
    uphill = ((),0,1,100.,81.)
    assert annealing.accept(current,uphill,0,Random(0))
    assert not annealing.accept(current,uphill,20,Random(0))
    assert not annealing.accept(current,((),0,2,100.,80.),0,Random(0))


def test_partial_seed_is_completed_without_opening_another_sheet():
    p=project();p.sheets[0].stock=1
    seed=sparrow.nest(p)
    assert seed.unplaced and len(seed.placements)==1
    result=engine.nest(p,initial=seed,budget=one_pass())
    assert validate_result(p,result) and len(result.placements)==5
    assert {(x.sheet_id,x.sheet_number) for x in result.placements}=={(p.sheets[0].id,1)}


def test_cancelling_compaction_keeps_inserts_placed_in_existing_holes(monkeypatch):
    p = project()
    sheet = p.sheets[0]
    host, insert = p.parts
    row = Placement(host.id,1,sheet.id,1,95.5,95.5,180)
    seed = Result(p.fingerprint(),[row],[insert.id]*insert.quantity,'test','',0.,0,'')

    def interrupt(*args):
        raise engine.SearchEnded()

    monkeypatch.setattr(engine,'plate_strip_area',interrupt)
    result = engine.nest(p,initial=seed,budget=one_pass())
    assert validate_result(p,result) and len(result.placements)==1+insert.quantity
    assert {row.sheet_number for row in result.placements}=={1}


@pytest.mark.parametrize('gap',[0.,2.])
def test_partial_seed_fills_gap_bounded_by_different_parts(monkeypatch,gap):
    blockers = [(0,35,30,65),(35,70,65,30),(70,0,30,65),(0,0,65,30)]
    parts = [Part.create(str(i),box(0,0,width,height))
             for i,(_,_,width,height) in enumerate(blockers)]
    insert = Part.create('Insert',box(0,0,40-2*gap,40-2*gap))
    p = setup([*parts,insert],width=100,height=100)
    sheet = p.sheets[0]
    sheet.stock = 1
    p.options.margin = p.options.kerf = 0.
    p.options.gap = gap
    rows = [Placement(part.id,1,sheet.id,1,x,y,0)
            for part,(x,y,_,_) in zip(parts,blockers)]
    seed = Result(p.fingerprint(),rows,[insert.id],'test','',0.,0,'')
    validate_result(p,seed,complete=False)

    def interrupt(*args):
        raise engine.SearchEnded()

    monkeypatch.setattr(engine,'plate_strip_area',interrupt)
    result = engine.nest(p,initial=seed,budget=one_pass())
    assert validate_result(p,result)
    placed = next(row for row in result.placements if row.part_id==insert.id)
    assert (placed.x,placed.y)==pytest.approx((30+gap,30+gap))
    assert result.placements[:4]==rows


def test_verified_layout_arriving_during_refinement_becomes_the_next_seed():
    p = project()
    frame_part,insert = p.parts
    sheet = p.sheets[0]
    frame_pose = Placement(frame_part.id,1,sheet.id,1,5,5,0)
    seed = Result(p.fingerprint(),[frame_pose],[insert.id]*4,'test','',0.,0,'')
    inserts = [Placement(insert.id,index,sheet.id,2,x,y,0)
               for index,(x,y) in enumerate(((5,5),(35,5),(5,35),(35,35)),1)]
    incoming = replace(seed,placements=[frame_pose]+inserts,unplaced=[])
    assert validate_result(p,incoming)
    observed = []

    def refresh(incumbent):
        if observed:
            return incumbent
        observed.append(len(incumbent.placements))
        return incoming

    budget = one_pass()
    budget.max_attempts = 2
    result = engine.nest(p,initial=seed,budget=budget,native_update=refresh)
    assert observed==[1] and validate_result(p,result)
    assert layout_score(p,result)[1]==1


def test_better_strip_from_native_does_not_interrupt_a_stock_repair():
    p = setup([Part.create('Part',box(0,0,20,20))])
    row = Placement(p.parts[0].id,1,p.sheets[0].id,1,50,50,0)
    seed = Result(p.fingerprint(),[row],[],'test','',0.,0,'')
    incoming = replace(seed,placements=[replace(row,x=35,y=35)])
    result = engine.nest(p,initial=seed,budget=one_pass(),native_update=lambda _: incoming)
    assert validate_result(p,result)
    assert layout_score(p,result)<layout_score(p,incoming)


def test_incomplete_seed_uses_other_stock_before_compacting(monkeypatch):
    p = setup([Part.create('First',box(0,0,20,20),thickness=2),
               Part.create('Second',box(0,0,20,20),thickness=3)])
    p.sheets[0].thickness = 2
    p.sheets.append(replace(p.sheets[0],id='other',thickness=3))
    first,second = p.parts
    seed = Result(p.fingerprint(),[Placement(first.id,1,p.sheets[0].id,1,50,50,0)],
                  [second.id],'test','',0.,0,'')

    def out_of_time(*args):
        raise engine.SearchEnded()

    monkeypatch.setattr(engine,'plate_strip_area',out_of_time)
    result = engine.nest(p,initial=seed,budget=one_pass())
    assert validate_result(p,result)
    assert {row.sheet_id for row in result.placements}=={p.sheets[0].id,'other'}


def test_fast_mixed_job_retains_early_stock_layout_after_native_time_is_used(monkeypatch):
    p = setup([Part.create('First',box(0,0,20,20),thickness=2,quantity=3),
               Part.create('Second',box(0,0,20,20),thickness=3,quantity=4)])
    p.sheets[0].thickness = 2
    p.sheets.append(replace(p.sheets[0],id='other',thickness=3))
    p.options.seconds = None
    now = time.monotonic()
    clock = [now]
    monkeypatch.setattr(time,'monotonic',lambda:clock[0])
    monkeypatch.setattr(solver,'for_project',lambda project,started:SearchBudget(now,now+8,now+8,4,3,2))

    @contextmanager
    def finite(*args):
        yield None

    def strip(*args,**kw):
        clock[0] = now+8
        return Result(p.fingerprint(),[],[part.id for part in p.parts for _ in range(part.quantity)],
                      'test','',0.,0,'',timed_out=True)

    monkeypatch.setattr(packing_solver,'search',finite)
    monkeypatch.setattr(sparrow,'nest',strip)
    result = solver.nest(p)
    assert result.timed_out and validate_result(p,result)
    assert len(result.placements)==7


def test_early_native_keeps_the_better_seed_layout_for_an_already_placed_stock_group():
    p = setup([Part.create('First',box(0,0,20,20),thickness=2,quantity=2),
               Part.create('Second',box(0,0,20,20),thickness=3)])
    p.sheets[0].thickness = 2
    p.sheets.append(replace(p.sheets[0],id='other',thickness=3))
    first,second = p.parts
    one_plate = [Placement(first.id,i,p.sheets[0].id,1,x,5,0) for i,x in ((1,5),(2,35))]
    seed = Result(p.fingerprint(),one_plate,[second.id],'test','',0.,0,'')
    split = [one_plate[0],replace(one_plate[1],sheet_number=2,x=5)]
    new_group = Placement(second.id,1,'other',1,5,5,0)

    class Completed:
        def __init__(self,part,rows):
            self.part_id, self.rows = part.id, rows

        def contender(self,incumbent,stop):
            rows = [row for row in incumbent.placements if row.part_id!=self.part_id]+self.rows
            missing = [key for key in incumbent.unplaced if key!=self.part_id]
            result = replace(incumbent,placements=rows,unplaced=missing)
            validate_result(p,result,complete=False)
            return result

    class Portfolio:
        def completed_workers(self):
            return workers

    workers = (Completed(first,split),Completed(second,[new_group]))
    early = solver._EarlyNative(p,Portfolio(),None,None)
    result = early.improve(seed)
    assert early.score[:2]==(0,3)
    assert validate_result(p,result)
    assert result.placements==one_plate+[new_group]


@pytest.mark.parametrize('legacy_engine',['GOKWORKS NFP','Sparrow','Sparrow + GOKWORKS'])
def test_default_pipeline_uses_sparrow_for_all_legacy_metadata_and_never_regresses(monkeypatch,legacy_engine):
    p=project();p.options.engine=legacy_engine
    real=sparrow.nest;seeds=[];reports=[]
    def record(*args,**kwargs):
        seed=real(*args,**kwargs);seeds.append(deepcopy(seed));return seed
    monkeypatch.setattr(sparrow,'nest',record)
    result=solver.nest(p,progress=lambda *row:reports.append(row))
    assert len(seeds)==1 and seeds[0].iterations>0
    assert result.engine=='Sparrow + GOKWORKS' and validate_result(p,result)
    assert layout_score(p,result)<=layout_score(p,seeds[0])
    assert len({x.sheet_number for x in result.placements})==1
    assert reports[-1][0]==100


def test_disconnected_geometry_is_refined_exactly_without_native_convex_hull():
    geometry=MultiPolygon([box(0,0,10,10),box(20,0,30,10)])
    p=setup([Part.create('Grouped',geometry,quantity=2)]);p.options.seconds=3
    before=deepcopy(p.parts[0].geometry)
    result=solver.nest(p)
    assert validate_result(p,result) and len(result.placements)==2
    assert p.parts[0].geometry==before and 'Sparrow denemeleri 0' in result.engine_version


def test_acute_clearance_footprint_uses_exact_contour_refinement_without_native_panic():
    p=setup([Part.create('Acute',Polygon([(0,0),(1,50),(0,100)]))])
    p.options.rotation=False;p.options.seconds=3;p.sheets[0].stock=1
    result=solver.nest(p)
    assert validate_result(p,result) and len(result.placements)==1
    assert p.parts[0].area==50


@pytest.mark.parametrize('interruption',['timeout','cancel'])
def test_refinement_interruption_retains_every_seed_instance(interruption):
    p=project();seed=sparrow.nest(p);before=deepcopy(asdict(seed))
    stop=Event();budget=one_pass()
    if interruption=='cancel':stop.set()
    else:budget.deadline=budget.hard_deadline=time.monotonic()-1
    result=engine.nest(p,initial=seed,budget=budget,stop=stop)
    assert validate_result(p,result) and layout_score(p,result)==layout_score(p,seed)
    assert len(result.placements)==len(seed.placements) and asdict(seed)==before
    assert result.stopped if interruption=='cancel' else result.timed_out


def test_failed_plate_evacuation_is_transactional():
    p=setup([Part.create('Frame',frame()),Part.create('Small',box(0,0,25,50)),
             Part.create('Long',box(0,0,80,15))]);p.options.rotation=False
    seed=Result(p.fingerprint(),[Placement(p.parts[i].id,1,p.sheets[0].id,number,x,y,0)
        for i,number,x,y in ((0,1,5,5),(1,2,5,5),(2,2,5,65))],[],
        'fixture','1',0,1,'2026-11-09')
    assert validate_result(p,seed)
    result=engine.nest(p,initial=seed,budget=one_pass())
    assert validate_result(p,result) and len(result.placements)==3
    assert len({x.sheet_number for x in result.placements})==2


def test_pre_cancel_starts_neither_native_nor_refinement(monkeypatch):
    p=project();stop=Event();stop.set()
    def forbidden(*args,**kwargs):raise AssertionError('Cancelled work must not start')
    monkeypatch.setattr(sparrow,'nest',forbidden);monkeypatch.setattr(engine,'nest',forbidden)
    result=solver.nest(p,stop=stop)
    assert result.stopped and result.iterations==0 and validate_result(p,result,complete=False)


def test_native_failure_is_explicit_and_not_hidden_by_refinement(monkeypatch):
    p=project()
    def failed(*args,**kwargs):raise ValueError('controlled native failure')
    def forbidden(*args,**kwargs):raise AssertionError('Must not hide native failure')
    monkeypatch.setattr(sparrow,'nest',failed);monkeypatch.setattr(engine,'nest',forbidden)
    with pytest.raises(ValueError,match='native failure'):solver.nest(p)


@pytest.mark.parametrize('complete',[False,True])
@pytest.mark.parametrize('seconds',[None,6])
def test_handoff_preserves_verified_native_work_and_only_shortens_automatic_full_demand(
        monkeypatch,complete,seconds):
    p = setup([Part.create('A',box(0,0,24,20),quantity=2)])
    p.options.seconds = seconds
    shortened = complete and seconds is None
    part = p.parts[0]
    empty = Result(p.fingerprint(),[],[part.id]*2,'test','',0.,0,'')
    rows = [Placement(part.id,i,p.sheets[0].id,1,i*30,5,0) for i in range(1,3 if complete else 2)]
    proposal = replace(empty,placements=rows,unplaced=[] if complete else [part.id])
    validate_result(p,proposal,complete=False)
    stop = Event()

    class Completed:
        def completed_workers(self): return (self,)
        def contender(self,incumbent,stop): return proposal

    @contextmanager
    def finite(*args):
        yield Completed()

    def strip(*args,**kw):
        assert not kw['stop'].is_set()
        kw['progress'](20,'Sparrow ilk planı doğrulandı')
        assert kw['stop'].is_set() is shortened
        assert not stop.is_set()
        return replace(empty,stopped=shortened,timestamp='2026-11-30T14:00:00+00:00')

    def refine(*args,**kw):
        assert kw['initial'].placements==proposal.placements and kw['initial'].unplaced==proposal.unplaced
        assert (kw['budget'].polish_until is not None) is shortened
        assert kw['native_update'] is not None
        return replace(kw['initial'])

    monkeypatch.setattr(packing_solver,'search',finite)
    monkeypatch.setattr(sparrow,'nest',strip)
    monkeypatch.setattr(constructive,'nest',lambda *args,**kw:kw['initial'])
    monkeypatch.setattr(engine,'nest',refine)
    result = solver.nest(p,stop=stop)
    assert validate_result(p,result,complete=complete) and not result.stopped
    assert result.timestamp=='2026-11-30T14:00:00+00:00'
    assert 'PackingSolver' in result.engine_version


def test_integrated_result_saves_and_loads_with_its_provenance(tmp_path):
    p=project();result=solver.nest(p);path=tmp_path/'integrated.goknest.json'
    save_project(p,path,result);loaded,saved=load_project(path)
    assert loaded.options.engine=='Sparrow + GOKWORKS'
    assert saved==result and validate_result(loaded,saved)
    assert 'Sparrow 0.3.0' in saved.engine_version and f'GOKWORKS NFP {ENGINE_VERSION}' in saved.engine_version
