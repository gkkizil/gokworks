from dataclasses import replace
from pathlib import Path
import subprocess
import time

import ezdxf
import pytest
from shapely import affinity
from shapely.geometry import Polygon, box

from modules.nesting import packing_solver, solver
from modules.nesting.accounting import calculate
from modules.nesting.dxf_export import export_dxf
from modules.nesting.dxf_import import read_stock_dxf
from modules.nesting.geometry import rings
from modules.nesting.materials import new_project
from modules.nesting.models import Part, Placement, Result, Sheet
from modules.nesting.storage import load_project, save_project
from modules.nesting.validation import validate_result


# Technodweep, CutNesting Benchmarks v1.1.0, 2d-irregular-remnant-with-void (CC BY 4.0).
OUTLINE = Polygon([(0,0),(100,0),(100,40),(40,40),(40,100),(0,100)],
                  [[(10,10),(20,10),(20,20),(10,20)]])


def order(sheet=None):
    job = new_project()
    job.sheets = [sheet or Sheet('remnant','Artık',stock=1).with_outline(OUTLINE)]
    job.parts = [Part.create('Kare',box(0,0,20,20),quantity=4)]
    job.options.margin = 1
    job.options.gap = 2
    job.options.kerf = 0
    job.options.seconds = 2
    job.options.angles = [0,90]
    return job


def write_dxf(path, outline, *, unit=4):
    doc = ezdxf.new('R2000')
    doc.units = unit
    for _,coords in rings(outline):
        doc.modelspace().add_lwpolyline(coords[:-1],close=True)
    doc.saveas(path)


def test_remnant_from_dxf_through_contour_fallback_saved_project_and_cut_export(tmp_path,monkeypatch):
    source = tmp_path/'artık sac.dxf'
    write_dxf(source,affinity.translate(OUTLINE,245,-312))
    imported = read_stock_dxf(source,Sheet('remnant','Artık',stock=1))
    assert imported.polygon.equals(OUTLINE)
    job = order(imported)
    monkeypatch.setattr(packing_solver,'executable_path',lambda:None)
    job.sheets.append(Sheet('full','Tam sac',width=100,height=100,stock=1))
    result = solver.nest(job)
    assert validate_result(job,result)
    assert {row.sheet_id for row in result.placements}=={'remnant'}
    assert calculate(job,result)['gross_area']==6300
    path = tmp_path/'project.goknest.json'
    save_project(job,path,result)
    source.unlink()
    saved_job,saved_result = load_project(path)
    assert saved_job.fingerprint()==job.fingerprint() and saved_result==result
    assert saved_job.sheets[0].polygon.equals(OUTLINE)
    drawing, = export_dxf(saved_job,saved_result,tmp_path/'output')
    doc = ezdxf.readfile(drawing)
    boundaries = doc.modelspace().query('LWPOLYLINE[layer=="SHEET_BOUNDARY"]')
    outer,hole = boundaries
    assert Polygon(outer.get_points('xy'),[list(hole.get_points('xy'))]).equals(OUTLINE)
    assert doc.layers.get('SHEET_BOUNDARY').dxf.plot==0


@pytest.mark.parametrize('x,y,stock_error',[(60,60,0.),(12,12,0.),(20.5,5,0.),(21.25,5,.4)])
def test_verifier_rejects_outside_material_void_and_short_clearance(x,y,stock_error):
    job = order()
    job.sheets[0].geometry_error = stock_error
    part = job.parts[0]
    # Use a smaller part to isolate boundary clearance at the edge of a void.
    job.parts = [replace(Part.create('Small',box(0,0,5,5)),quantity=1,id=part.id)]
    invalid = Result(job.fingerprint(),[Placement(part.id,1,'remnant',1,x,y,0)],[],'','',0.,1,'')
    with pytest.raises(ValueError,match='sac sınırı veya boşluğu'):
        validate_result(job,invalid)


def test_pinned_solver_uses_remnant_geometry_and_preserves_stock_identity():
    if packing_solver.executable_path() is None:
        pytest.skip('Pinned PackingSolver executable is required.')
    job = order()
    job.sheets.append(Sheet('same size','Tam sac',width=100,height=100,stock=1))
    part = job.parts[0]
    empty = Result(job.fingerprint(),[],[part.id]*part.quantity,'','',0.,0,'')
    with packing_solver.search(job,time.monotonic()+6) as worker:
        worker.process.wait(timeout=8)
        result = worker.contender(empty,None)
    assert result and validate_result(job,result)
    assert {row.sheet_id for row in result.placements}=={'remnant'}


def test_remnant_from_real_dwg_preserves_shape_and_original_file(tmp_path,monkeypatch):
    tools = Path(__file__).resolve().parents[3]/'packaging'/'vendor'/'libredwg'
    if not (tools/'dxf2dwg.exe').is_file():
        pytest.skip('The LibreDWG Windows round-trip tools are required.')
    monkeypatch.setenv('GOKWORKS_LIBREDWG_DWG2DXF',str(tools/'dwg2dxf.exe'))
    dxf = tmp_path/'stok.dxf'; dwg = tmp_path/'stok.dwg'
    write_dxf(dxf,OUTLINE)
    subprocess.run([str(tools/'dxf2dwg.exe'),'--as','r2000','-y','-o',str(dwg),str(dxf)],
                   cwd=tools,capture_output=True,check=False,timeout=15)
    before = dwg.read_bytes()
    sheet = read_stock_dxf(dwg,Sheet('remnant','Artık',stock=1))
    assert sheet.polygon.equals(OUTLINE) and dwg.read_bytes()==before
