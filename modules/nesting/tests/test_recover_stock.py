from copy import deepcopy
from dataclasses import replace

import pytest
from shapely.geometry import box

from gui_qt.settings import SettingsStore
from modules.nesting.geometry import placed
from modules.nesting.materials import new_project
from modules.nesting.models import Part, Placement, Result
from modules.nesting.remnants import cut_key, recover_stock
from modules.nesting.solver import nest
from modules.nesting.stock_library import KEY, StockLibrary
from modules.nesting.storage import load_project, save_project
from modules.nesting.validation import validate_result


def cut_order():
    project = new_project()
    source = project.sheets[0]
    source.width,source.height,source.stock = 120,90,1
    source.name = '120 × 90'
    source.pricing = 'sheet'; source.price_sheet = 1080
    part = Part.create('İlk kesim',box(0,0,66,42))
    project.parts = [part]
    project.options.margin = 2; project.options.angles = [0]
    result = Result(project.fingerprint(),[Placement(part.id,1,source.id,1,2.1,2.1,0)],
                    [],'test','1',0.,1,'2026-11-30T09:05:00+00:00')
    return project,result


def test_confirmed_cut_is_reused_by_the_next_job_and_survives_a_saved_plan(qapp,tmp_path):
    project,result = cut_order()
    source = project.sheets[0]
    plan = recover_stock(project,result,minimum_area=5000,minimum_width=40,extra_clearance=.2)
    remnant, = plan.remnants
    assert plan.consumed==((source.id,1),)
    assert remnant.stock==1 and remnant.material==source.material and remnant.thickness==source.thickness
    assert remnant.price_sheet==pytest.approx(1080*remnant.area/source.area)
    assert remnant.polygon.interiors
    assert remnant.polygon.distance(placed(project.parts[0],result.placements[0]))>=.4-1e-9

    path = tmp_path/'settings.json'
    stock = StockLibrary(SettingsStore(path))
    stock.confirm_cut(project,plan,[remnant.id])
    assert source.stock==1 and validate_result(project,result)
    job = StockLibrary(SettingsStore(path)).new_project()
    assert job.sheet(source.id).stock==0 and job.sheet(remnant.id).polygon.equals(remnant.polygon)
    job.parts = [Part.create('İkinci kesim',box(0,0,46,20),quantity=5)]
    job.options.margin=1.; job.options.seconds=2.
    second = nest(job)
    assert validate_result(job,second) and {p.sheet_id for p in second.placements}=={remnant.id}

    historical = tmp_path/'job.goknest.json'
    save_project(project,historical,result)
    saved,saved_result = load_project(historical)
    assert cut_key(saved_result)==plan.key
    # A reprice can change the timestamp once it materializes the old identity.
    repriced = replace(saved_result,production_id=cut_key(saved_result),timestamp='later')
    duplicate = recover_stock(saved,repriced,minimum_area=0,minimum_width=0)
    with pytest.raises(ValueError,match='stoğa işlendi'):
        stock.confirm_cut(saved,duplicate,[])


def test_failed_inventory_write_restores_memory_and_does_not_consume_or_duplicate(qapp,tmp_path,monkeypatch):
    project,result = cut_order()
    source = project.sheets[0]
    settings = SettingsStore(tmp_path/'settings.json')
    stock = StockLibrary(settings)
    stock.remember(project,sheet=source)
    before = settings.path.read_bytes()
    memory = deepcopy(settings.get(KEY))
    plan = recover_stock(project,result,minimum_area=5000,minimum_width=40)
    selected = [sheet.id for sheet in plan.remnants]

    def fail(*args):
        raise OSError('disk full')

    with monkeypatch.context() as fault:
        fault.setattr('gui_qt.settings.save_settings',fail)
        with pytest.raises(OSError,match='disk full'):
            stock.confirm_cut(project,plan,selected)
    assert settings.path.read_bytes()==before and settings.get(KEY)==memory
    assert not settings.dirty and not stock.has_cut(plan.key)
    stock.confirm_cut(project,plan,selected)
    assert stock.read().sheets[0].stock==0 and stock.has_cut(plan.key)


def test_concurrent_cuts_cannot_both_consume_the_same_plate(qapp,tmp_path,monkeypatch):
    project,result = cut_order()
    path = tmp_path/'settings.json'
    first = StockLibrary(SettingsStore(path))
    first.remember(project,sheet=project.sheets[0])
    other_settings = SettingsStore(path)
    other = StockLibrary(other_settings)
    plan = recover_stock(project,result,minimum_area=5000,minimum_width=40)
    competing = recover_stock(project,replace(result,production_id='1'*32),minimum_area=5000,minimum_width=40)
    original = other_settings.commit

    def interleave(key,value):
        first.confirm_cut(project,plan,[sheet.id for sheet in plan.remnants])
        return original(key,value)

    with monkeypatch.context() as patch:
        patch.setattr(other_settings,'commit',interleave)
        with pytest.raises(OSError,match='başka bir GOKWORKS'):
            other.confirm_cut(project,competing,[sheet.id for sheet in competing.remnants])
    with pytest.raises(ValueError,match='güncel stok adedi'):
        other.confirm_cut(project,competing,[])
    saved = other.read()
    assert len(saved.sheets)==2 and saved.sheet(project.sheets[0].id).stock==0
    assert other.has_cut(plan.key) and not other.has_cut(competing.key)
    # Editing a price in the pre-cut project preserves the live consumed count.
    previous = project.sheets[0]
    other.remember(project,sheet=replace(previous,price_sheet=500),previous=previous)
    assert other.read().sheet(previous.id).stock==0


def test_disconnected_hole_slug_is_recovered_and_width_filter_removes_it():
    project,result = cut_order()
    project.parts[0].geometry = Part.create('Frame',box(0,0,66,42).difference(box(6,6,60,36))).geometry
    result.digest = project.fingerprint()
    all_pieces = recover_stock(project,result,minimum_area=0,minimum_width=0)
    filtered = recover_stock(project,result,minimum_area=0,minimum_width=40)
    assert len(all_pieces.remnants)==2 and len(filtered.remnants)==1
    assert filtered.remnants[0].id==all_pieces.remnants[0].id
