"""Finite-stock certificates must reproduce the project's physical constraints."""

import json
from threading import Event
import time
from types import SimpleNamespace

import pytest
from shapely import affinity
from shapely.geometry import MultiPolygon, Polygon, box

from modules.nesting import local_repair, packing_solver, solver
from modules.nesting.geometry import placed
from modules.nesting.layout_score import layout_score
from modules.nesting.materials import new_project
from modules.nesting.models import Part, Placement, Result, Sheet
from modules.nesting.stock_selection import minimum_stock_plan
from modules.nesting.validation import validate_result


def project(parts, sheets):
    order = new_project()
    order.parts = parts
    order.sheets = sheets
    return order


def result(order, rows):
    remaining = [(part.id,index) for part in order.parts for index in range(1,part.quantity+1)]
    used = {(row.part_id,row.instance) for row in rows}
    return Result(order.fingerprint(),rows,[key for key,index in remaining if (key,index) not in used],
                  'test','1',0,1,'')


def pose(x=12,y=12,angle=0):
    return dict(id=0,x=x,y=y,angle=angle,mirror=False)


def wait_for_single_group(job):
    if isinstance(job,packing_solver._Portfolio):
        followup = job.followup.result(timeout=8)
        if followup is not None:
            followup.process.wait(timeout=8)
    elif isinstance(job,packing_solver._GroupPortfolio):
        for task in job.probe_tasks:
            task.result(timeout=8)
        for worker in job.workers:
            worker.process.wait(timeout=8)
    else:
        job.process.wait(timeout=8)


def test_request_preserves_holes_grain_and_disconnected_shapes_with_variable_stock():
    frame = box(0,0,30,25).difference(box(6,6,24,19))
    grouped = MultiPolygon([frame,box(40,0,50,10)])
    part = Part.create('Host',grouped,grain_locked=True,curve_tolerance=.2)
    job = project([part],[Sheet('a','Offcut',60,60,stock=1),Sheet('b','Full',100,100,stock=1)])
    job.options.kerf = 4; job.options.gap = 1
    request,stocks,origins = packing_solver._request(job,job.parts,job.sheets)
    assert request['objective']=='variable-sized-bin-packing'
    assert request['parameters']['item_item_minimum_spacing']>4
    assert [bin['copies'] for bin in request['bin_types']]==[1,1]
    assert request['bin_types'][0]['cost']<request['bin_types'][1]['cost']
    item, = request['item_types']
    assert item['allowed_rotations']==[dict(start=0,end=0),dict(start=180,end=180)]
    assert len(item['shapes'])==2 and sum(len(shape.get('holes',[])) for shape in item['shapes'])==1
    assert stocks==[[job.sheets[0]],[job.sheets[1]]] and origins==[(0,0)]


def test_certificate_maps_rotated_offset_geometry_and_reserves_each_physical_stock():
    part = Part.create('A',box(10,15,30,25),quantity=3)
    job = project([part],[Sheet('one','Plate 1',100,80,stock=1),Sheet('two','Plate 2',100,80,stock=1),
                           Sheet('tail','Offcut',80,80,stock=1)])
    _,stocks,origins = packing_solver._request(job,job.parts,job.sheets)
    certificate = dict(bins=[dict(id=0,copies=2,items=[pose(24,15,90)]),
                             dict(id=1,copies=1,items=[pose(30,20)])])
    rows,counts = packing_solver._placements(certificate,job.parts,stocks,origins)
    assert counts=={part.id:3} and validate_result(job,result(job,rows))
    assert [(row.sheet_id,row.sheet_number) for row in rows]==[('one',1),('two',1),('tail',1)]
    assert placed(part,rows[0]).bounds==pytest.approx((14,15,24,35))


@pytest.mark.parametrize('axis',['x','y'])
def test_reflected_stock_frame_recovers_the_original_handed_contour_and_angle(axis):
    part = Part.create('Offset',Polygon([(5,7),(25,7),(25,13),(12,13),(12,22),(5,22)]))
    sheet = Sheet('s','Stock',90,240,stock=1)
    order = project([part],[sheet])
    order.options.angles = [90]
    request,stocks,origins = packing_solver._request(order,[part],[sheet],reflected_axis=axis)
    assert request['item_types'][0]['allowed_rotations']==[dict(start=270,end=270)]
    native = pose(sheet.width-43,55,270) if axis=='x' else pose(28,sheet.height-35,270)
    certificate = dict(bins=[dict(id=0,copies=1,items=[native])])
    placements,_ = packing_solver._placements(certificate,[part],stocks,origins,reflected_axis=axis)
    row, = placements
    assert (row.x,row.y,row.angle)==pytest.approx((50,30,90))
    assert placed(part,row).bounds==pytest.approx((28,35,43,55))
    assert validate_result(order,result(order,placements))


@pytest.mark.parametrize('cpus,free_angles',[(4,False),(8,False),(8,True)])
def test_long_single_stock_keeps_primary_budget_and_uses_spare_capacity(monkeypatch,tmp_path,cpus,free_angles):
    order = project([Part.create('A',box(0,0,20,15))],[Sheet('s','Strip',600,120,stock=1)])
    order.options.quality = 'Dengeli'
    order.options.seconds = 10
    if free_angles:
        order.options.angles = None
    use_reflected = cpus==8 and not free_angles
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')
    monkeypatch.setattr(packing_solver,'_logical_cpus_available',lambda:cpus)
    monkeypatch.setattr(packing_solver,'REFLECTED_STOCK_DELAY',0.)
    launches = {}
    priorities = {}

    class Exited:
        returncode = 0
        def poll(self): return self.returncode
        def wait(self,timeout=None): return self.returncode

    def start(command, *, cwd, **options):
        name = command[command.index('--input')+1]
        launches[name] = float(command[command.index('--time-limit')+1])
        priorities[name] = options['creationflags']
        item = pose(12,93) if name=='reflected-input.json' else pose(50,12)
        certificate = cwd/command[command.index('--certificate')+1]
        certificate.write_text(json.dumps(dict(bins=[dict(id=0,copies=1,items=[item])])),encoding='utf-8')
        return Exited()

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with packing_solver.search(order,time.monotonic()+10) as worker:
        if use_reflected:
            worker.future.result(timeout=3)
            assert len(worker.completed_workers())==1
        layout = worker.contender(result(order,[]),None)
    assert layout and validate_result(order,layout)
    assert launches['full-input.json']>6.5
    if use_reflected:
        assert launches['reflected-input.json']<=4.000001
        assert priorities['reflected-input.json']==(
            priorities['full-input.json']|getattr(packing_solver.subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0))
        assert layout.placements[0].x==12
    else:
        assert 'reflected-input.json' not in launches and layout.placements[0].x==50


@pytest.mark.parametrize('quantity,stock,shortage',[(1,1,False),(2,1,True),(2,2,False)])
def test_single_stock_shortage_prioritizes_the_number_of_parts(monkeypatch,tmp_path,quantity,stock,shortage):
    order = project([Part.create('A',box(0,0,49,43),quantity=quantity)],
                    [Sheet('s','Stock',100,50,stock=stock)])
    order.options.margin = 3.
    requests = []
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')

    def start(command, *, cwd, **options):
        name = command[command.index('--input')+1]
        requests.append(json.loads((cwd/name).read_text(encoding='utf-8')))
        return SimpleNamespace(poll=lambda:0,wait=lambda:0)

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with packing_solver.search(order,time.monotonic()+10) as worker:
        assert worker is not None
    request, = requests
    assert request['objective']==('knapsack' if shortage else 'bin-packing-with-leftovers')
    assert request['item_types'][0].get('profit')==(1 if shortage else None)


def test_fixed_stock_repack_preserves_rotated_origin_and_copy_identity():
    part = Part.create('A',box(5,7,25,17),quantity=3)
    a = Sheet('a','A',100,90,stock=1)
    b = Sheet('b','B',100,90,stock=1)
    job = project([part],[a,b])
    on_other_sheet = Placement(part.id,1,a.id,1,20,12,0)
    locked = Placement(part.id,3,b.id,1,55,15,90)
    request,stocks,origins = packing_solver._fixed_stock_request(job,[part],b,[locked],lambda:None)
    fixed, = request['bin_types'][0]['fixed_items']
    assert fixed['bl_corner']==pytest.approx(dict(x=48,y=20))
    assert fixed['angle']==90 and request['objective']=='knapsack'
    certificate = dict(bins=[dict(id=0,copies=1,items=[pose(48,20,90),pose(15,15)])])
    proposal,_ = packing_solver._placements(certificate,[part],stocks,origins)
    recovered = packing_solver._keep_fixed_copies([part],[on_other_sheet],[locked],proposal)
    assert recovered[:2]==[on_other_sheet,locked]
    assert recovered[2].instance==2 and validate_result(job,result(job,recovered))
    assert packing_solver._keep_fixed_copies([part],[on_other_sheet],[locked],proposal[1:]) is None


@pytest.mark.parametrize('bad_pose',[{'mirror':True},{'id':-1},{'id':False},{'angle':float('nan')},{'x':'12'}])
def test_certificate_rejects_invalid_identifiers_reflection_and_coordinates(bad_pose):
    part = Part.create('A',box(0,0,20,20))
    sheet = Sheet('s','Plate',100,80)
    item = {**pose(),**bad_pose}
    certificate = dict(bins=[dict(id=0,copies=1,items=[item])])
    with pytest.raises(ValueError):
        packing_solver._placements(certificate,[part],[[sheet]],[(0,0)])


@pytest.mark.parametrize('copies,expected',[(3,'quantity'),(2,'sheet stock')])
def test_certificate_cannot_expand_beyond_copy_or_sheet_stock(copies,expected):
    part = Part.create('A',box(0,0,20,20),quantity=2)
    sheet = Sheet('s','Plate',100,80,stock=1)
    certificate = dict(bins=[dict(id=0,copies=copies,items=[pose()])])
    with pytest.raises(ValueError,match=expected):
        packing_solver._placements(certificate,[part],[[sheet]],[(0,0)])


@pytest.mark.parametrize('newline',['\n','\r\n'])
def test_large_certificate_retains_poses_and_rejects_an_unfinished_outline(monkeypatch,tmp_path,newline):
    part = Part.create('A',box(0,0,20,20),quantity=2)
    sheet = Sheet('s','Plate',100,80,stock=1)
    order = project([part],[sheet])
    detail = [dict(shape=[dict(type='LineSegment',xs=i,xe=i+1) for i in range(80)])]
    items = [dict(pose(),item_shapes=detail),dict(pose(42,12),item_shapes=[])]
    data = json.dumps(dict(bins=[dict(id=0,copies=1,items=items)]),indent=4,sort_keys=True)
    certificate = tmp_path/'certificate.json'
    certificate.write_bytes(data.replace('\n',newline).encode())
    monkeypatch.setattr(packing_solver,'CERTIFICATE_LIMIT',1024)
    worker = packing_solver._Search(order,[part],[[sheet]],[(0,0)],certificate,None)
    rows,count = worker._certificate_result()
    assert count[part.id]==2 and [row.x for row in rows]==[12,42]
    assert validate_result(order,result(order,rows))
    broken = data[:data.index('\n                    ],')]
    certificate.write_bytes(broken.replace('\n',newline).encode())
    assert worker._certificate_result() is None


def test_part_in_part_pair_keeps_exact_identities_rotation_and_clearance():
    from modules.nesting.opening_pairs import build_pairs, expand_pairs

    host = Part.create('Frame',box(10,8,90,88).difference(box(30,28,70,68)),quantity=2)
    insert = Part.create('Insert',box(3,4,21,21))
    restricted = Part.create('Grain locked',box(0,0,35,28),grain_locked=True)
    sheet = Sheet('s','Plate',160,140,stock=1)
    order = project([host,insert,restricted],[sheet])
    paired,templates = build_pairs(order.options,order.parts,lambda:None)
    identifier, = templates
    assert (templates[identifier].host_id,templates[identifier].insert_id)==(host.id,insert.id)
    assert {part.id:part.quantity for part in paired}=={host.id:1,restricted.id:1,identifier:1}
    rows,counts = expand_pairs([Placement(identifier,1,sheet.id,1,110,20,90)],templates,lambda:None)
    assert counts=={host.id:1,insert.id:1}
    assert all(row.angle==90 and row.sheet_number==1 for row in rows)
    assert validate_result(order,result(order,rows),complete=False)


def test_part_in_part_strip_uses_the_most_compact_physical_sheet_and_axis():
    part = Part.create('Bracket',box(0,0,40,80),quantity=3)
    sheet = Sheet('s','Plate',300,200,stock=2)
    order = project([part],[sheet])
    rows = [Placement(part.id,1,sheet.id,1,220,95,0),
            Placement(part.id,2,sheet.id,1,40,70,0),
            Placement(part.id,3,sheet.id,2,130,20,90)]
    assert validate_result(order,result(order,rows))
    chosen = packing_solver._shortest_occupied_strip(order,order.parts,rows,lambda:None)
    assert chosen == (sheet,2,'y',rows[-1:])
    assert packing_solver._shortest_occupied_strip(order,order.parts,rows[-1:],lambda:None) is None


def test_replacing_the_loaded_group_preserves_other_materials_and_rejects_invalid_geometry(tmp_path):
    part = Part.create('A',box(0,0,60,40),quantity=1)
    other = Part.create('B',box(0,0,10,10),material='AISI 304')
    steel = Sheet('steel','Steel',100,90,stock=1)
    stainless = Sheet('stainless','Stainless',100,90,stock=1,material='AISI 304')
    order = project([part,other],[steel,stainless])
    (selected,sheets), (later,supply) = packing_solver._groups(order)
    assert selected==[part] and sheets==[steel]
    assert later==[other] and supply==[stainless]
    other_row = Placement(other.id,1,stainless.id,1,12,12,0)
    incumbent = result(order,[other_row])
    certificate = tmp_path/'certificate.json'

    class Exited:
        returncode = 0
        def poll(self): return self.returncode

    worker = packing_solver._Search(order,selected,[[steel]],[(0,0)],certificate,Exited())
    certificate.write_text(json.dumps(dict(bins=[dict(id=0,copies=1,items=[pose()])])),encoding='utf-8')
    improved = worker.contender(incumbent,None)
    assert improved.placements[0]==other_row and validate_result(order,improved)
    assert incumbent.unplaced==[part.id]
    certificate.write_text(json.dumps(dict(bins=[dict(id=0,copies=1,items=[pose(x=0)])])),encoding='utf-8')
    assert worker.contender(incumbent,None) is None


def test_groups_reserve_shared_thickness_stock_for_the_joint_search():
    a = Part.create('A',box(0,0,25,15),thickness=2)
    b = Part.create('B',box(0,0,25,15),thickness=2.00000005)
    c = Part.create('C',box(0,0,25,15),thickness=3)
    shared = Sheet('shared','Shared stock',100,90,thickness=2,stock=1)
    own = Sheet('own','Independent stock',100,90,thickness=3,stock=1)
    assert packing_solver._groups(project([a,b,c],[shared,own]))==[([c],[own])]


def test_group_portfolio_maximizes_count_only_in_the_short_group(monkeypatch,tmp_path):
    short = Part.create('Short',box(0,0,49,43),quantity=2,thickness=2)
    full = Part.create('Full',box(0,0,30,20),thickness=3)
    stock = [Sheet('a','Short stock',100,50,thickness=2,stock=1),
             Sheet('b','Full stock',100,50,thickness=3,stock=1)]
    job = project([short,full],stock)
    job.options.margin = 3.
    requests = []
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')

    def start(command, *, cwd, **options):
        request = cwd/command[command.index('--input')+1]
        requests.append(json.loads(request.read_text(encoding='utf-8')))
        certificate = cwd/command[command.index('--certificate')+1]
        certificate.write_text(json.dumps(dict(bins=[dict(id=0,copies=1,items=[pose(y=3.25)])])),
                               encoding='utf-8')
        return SimpleNamespace(returncode=0,poll=lambda:0,wait=lambda:0)

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with packing_solver.search(job,time.monotonic()+10) as worker:
        worker.future.result(timeout=2)
        improved = worker.contender(result(job,[]),None)
    assert [item['objective'] for item in requests]==['knapsack','bin-packing-with-leftovers']
    assert requests[0]['item_types'][0]['profit']==1
    assert improved and validate_result(job,improved,complete=False)
    assert improved.unplaced==[short.id]
    assert {(p.part_id,p.sheet_id) for p in improved.placements}=={(short.id,'a'),(full.id,'b')}


def test_group_portfolio_combines_verified_results_and_keeps_valid_fallback_on_bad_certificate(
        monkeypatch,tmp_path):
    parts = [Part.create(str(i),box(0,0,30-i*2,20),thickness=i+1) for i in range(3)]
    stock = [Sheet(str(i),str(i),100,90,thickness=i+1,stock=1) for i in range(3)]
    job = project(parts,stock)
    fallback = Placement(parts[2].id,1,stock[2].id,1,13,13,0)
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')
    certificates = []

    class Exited:
        returncode = 0
        def poll(self): return self.returncode
        def wait(self): pass

    def start(command, *, cwd, **options):
        certificate = cwd/command[command.index('--certificate')+1]
        certificates.append(certificate)
        item = pose(x=0) if len(certificates)==3 else pose()
        certificate.write_text(json.dumps(dict(bins=[dict(id=0,copies=1,items=[item])])),encoding='utf-8')
        return Exited()

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with packing_solver.search(job,time.monotonic()+6) as worker:
        worker.future.result(timeout=2)
        improved = worker.contender(result(job,[fallback]),None)
    assert improved and validate_result(job,improved)
    assert fallback in improved.placements
    assert len(set(certificates))==3 and not certificates[0].parent.exists()


def test_cancelling_group_portfolio_reaps_active_child_without_launching_next(monkeypatch,tmp_path):
    parts = [Part.create(str(i),box(0,0,30,20),thickness=i+1) for i in range(2)]
    stock = [Sheet(str(i),str(i),100,90,thickness=i+1,stock=1) for i in range(2)]
    job = project(parts,stock)
    stop,launched = Event(),Event()
    processes = []
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')

    class Running:
        returncode = None
        def poll(self): return self.returncode
        def kill(self): self.returncode = 1
        def wait(self): pass

    def start(command, *, cwd, **options):
        process = Running()
        processes.append((process,cwd))
        launched.set()
        return process

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with packing_solver.search(job,time.monotonic()+6,stop) as worker:
        assert launched.wait(timeout=2)
        stop.set()
        assert worker.contender(result(job,[]),stop) is None
    [(process,folder)] = processes
    assert process.returncode==1 and not folder.exists()


def test_slow_primary_group_releases_its_slot_and_keeps_its_certificate(monkeypatch,tmp_path):
    parts = [Part.create(str(i),box(0,0,30,20),thickness=i+1) for i in range(2)]
    stock = [Sheet(str(i),str(i),100,90,thickness=i+1,stock=1) for i in range(2)]
    order = project(parts,stock)
    order.options.quality = 'Hızlı'
    now = [0.]
    launches = []
    monkeypatch.setattr(packing_solver,'time',SimpleNamespace(monotonic=lambda:now[0]))
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')

    class Process:
        def __init__(self,active):
            self.returncode = None if active else 0
        def poll(self):
            if self.returncode is None:
                now[0] += .5
            return self.returncode
        def kill(self): self.returncode = 1
        def wait(self): return self.returncode

    def start(command, *, cwd, **options):
        if launches:
            assert launches[0].returncode==1 and now[0]<7.
        child = Process(not launches)
        launches.append(child)
        certificate = cwd/command[command.index('--certificate')+1]
        certificate.write_text(json.dumps(dict(bins=[dict(id=0,copies=1,items=[pose()])])),encoding='utf-8')
        return child

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with packing_solver.search(order,9.) as worker:
        worker.future.result(timeout=2)
        improved = worker.contender(result(order,[]),None)
    assert len(launches)==2 and validate_result(order,improved)


@pytest.mark.parametrize('incomplete',[False,True])
def test_two_sheet_groups_keep_separate_certificates_and_stock(monkeypatch,tmp_path,incomplete):
    parts = [Part.create(str(i),box(0,0,35,34),quantity=4,thickness=i+1) for i in range(2)]
    stock = [Sheet(f'{i}-{j}',f'{i}-{j}',width,height,thickness=i+1,stock=1)
             for i in range(2) for j,(width,height) in enumerate(((80,56),(90,52)))]
    order = project(parts,stock)
    order.options.margin = 2
    order.options.gap = 2
    order.options.kerf = 0
    order.options.angles = [0]
    order.options.quality = 'Dengeli'
    launched = []
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')
    monkeypatch.setattr(local_repair,'repair_unplaced',lambda *args:iter(()))

    class Exited:
        returncode = 0
        def poll(self): return self.returncode
        def wait(self): return self.returncode

    def start(command, *, cwd, **options):
        certificate = cwd/command[command.index('--certificate')+1]
        name = certificate.stem.removesuffix('-solution')
        launched.append(name)
        if 'partition' in name:
            items = [pose(x=3,y=3),pose(x=40,y=3)]
            if incomplete and name=='g1-partition-0-second':
                return Exited()
            if incomplete and name=='g0-partition-0-second':
                items.pop()
            certificate.write_text(json.dumps(dict(bins=[dict(id=0,copies=1,items=items)])),encoding='utf-8')
        return Exited()

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with packing_solver.search(order,time.monotonic()+30) as worker:
        worker.future.result(timeout=2)
        layout = worker.contender(result(order,[]),None)
    expected = [
        'g0-partition-0-first','g0-partition-0-second','g1-partition-0-first','g1-partition-0-second']
    if incomplete:
        expected += [
            'g1-partition-2-first','g1-partition-2-second','g0-partition-2-first','g0-partition-2-second']
    assert [name for name in launched if 'partition' in name]==expected
    assert layout and validate_result(order,layout)
    assert {row.sheet_id for row in layout.placements}=={sheet.id for sheet in stock}
    for part in parts:
        assert sorted(row.instance for row in layout.placements if row.part_id==part.id)==[1,2,3,4]


def test_automatic_portfolio_retries_incomplete_cardinal_group_after_serving_each_group(monkeypatch,tmp_path):
    parts = [Part.create(str(i),box(0,0,50,32),quantity=4,thickness=i+1) for i in range(2)]
    stock = [Sheet(str(i),str(i),100,80,thickness=i+1,stock=2) for i in range(2)]
    job = project(parts,stock)
    job.options.angles = None
    job.options.seconds = None
    command_names = []
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')

    class Exited:
        returncode = 0
        def poll(self): return self.returncode
        def wait(self): pass

    def start(command, *, cwd, **options):
        name = command[command.index('--input')+1]
        command_names.append(name)
        return Exited()

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with packing_solver.search(job,time.monotonic()+15) as worker:
        worker.future.result(timeout=2)
    assert command_names[:4]==['g0-cardinal-input.json','g1-cardinal-input.json',
                              'g0-cardinal-retry-input.json','g1-cardinal-retry-input.json']
    assert command_names[4:]==['g0-full-input.json','g1-full-input.json']


def test_pre_cancel_does_not_check_or_start_an_executable(monkeypatch):
    stop = Event(); stop.set()
    def forbidden(): raise AssertionError('Cancelled solver was invoked')
    monkeypatch.setattr(packing_solver,'executable_path',forbidden)
    with packing_solver.search(new_project(),time.monotonic()+10,stop) as worker:
        assert worker is None


@pytest.mark.parametrize('continuous,first_exits',[(False,False),(True,False),(True,True)])
def test_failed_primary_search_reaps_all_finite_workers_and_cleans_the_directory(
        monkeypatch,tmp_path,continuous,first_exits):
    job = project([Part.create('A',box(0,0,50,32),quantity=4)],
                  [Sheet('s','Plate',100,80,stock=2)])
    job.options.angles = None if continuous else [17,197]
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')
    processes = []

    class Running:
        returncode = None
        waited = False
        def poll(self): return self.returncode
        def kill(self): self.returncode = 1
        def wait(self): self.waited = True

    def start(command, *, cwd, **options):
        process = Running()
        certificate = cwd/command[command.index('--certificate')+1]
        processes.append((process,certificate))
        return process

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with pytest.raises(RuntimeError,match='primary failure'):
        with packing_solver.search(job,time.monotonic()+6) as worker:
            assert len(processes)==1
            if first_exits:
                processes[0][0].returncode = 0
                assert worker.followup.result(timeout=2) is not None
            assert worker and len({path for _,path in processes})==len(processes)
            assert all(path.parent.is_dir() for _,path in processes)
            raise RuntimeError('primary failure')
    assert [p.returncode for p,_ in processes]==([0,1] if first_exits else [1])
    assert all(p.waited and not path.parent.exists() for p,path in processes)


def test_full_rotation_and_cardinal_certificates_are_independently_compared(monkeypatch,tmp_path):
    wide = Part.create('Free',box(0,0,50,32),quantity=4)
    locked = Part.create('Grain',box(0,0,12,10),grain_locked=True)
    job = project([wide,locked],[Sheet('s','Plate',100,80,stock=2)])
    job.options.angles = None
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')
    requests = []

    class Exited:
        returncode = 0
        def poll(self): return self.returncode
        def wait(self): pass

    def start(command, *, cwd, **options):
        request = cwd/command[command.index('--input')+1]
        certificate = cwd/command[command.index('--certificate')+1]
        requests.append(json.loads(request.read_text(encoding='utf-8')))
        items = [pose(x=12,y=12)]
        if len(requests)==1:
            items.append(dict(pose(x=12,y=50),id=1))
        certificate.write_text(json.dumps(dict(bins=[dict(id=0,copies=1,items=items)])),encoding='utf-8')
        return Exited()

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with packing_solver.search(job,time.monotonic()+6) as worker:
        assert worker.followup.result(timeout=2) is not None
        best = worker.contender(result(job,[]),None)
    cardinal, full = (request['item_types'] for request in requests)
    assert full[0]['allowed_rotations']==[dict(start=0,end=360)]
    assert cardinal[0]['allowed_rotations']==[dict(start=a,end=a) for a in (0,90,180,270)]
    assert full[1]==cardinal[1]
    assert cardinal[1]['allowed_rotations']==[dict(start=0,end=0),dict(start=180,end=180)]
    assert job.options.angles is None
    assert best and validate_result(job,best,complete=False)
    assert {row.part_id for row in best.placements}=={wide.id,locked.id}


def test_real_pinned_solver_retains_off_axis_parts_in_loaded_continuous_stock():
    if packing_solver.executable_path() is None:
        pytest.skip('The pinned native Windows solver is required for the live test.')
    tilted = affinity.translate(affinity.rotate(box(0,0,84,15),23,origin=(0,0)),312,-150)
    part = Part.create('Off-axis',tilted,quantity=2,curve_tolerance=.02)
    job = project([part],[Sheet('s','Strip',100,25,stock=2)])
    job.options.angles = None
    job.options.margin = 4
    with packing_solver.search(job,time.monotonic()+6) as worker:
        worker.process.wait(timeout=8)
        layout = worker.contender(result(job,[]),None)
    assert layout and validate_result(job,layout)
    assert all(abs(row.angle/90-round(row.angle/90))>1e-5 for row in layout.placements)


def test_real_pinned_solver_assigns_finite_and_mixed_dimensions_when_available():
    if packing_solver.executable_path() is None:
        pytest.skip('The pinned native Windows solver is required for the live test.')
    part = Part.create('Square',box(0,0,55,45),quantity=3)
    order = project([part],[Sheet('small','Offcut',85,75,stock=1),Sheet('large','Full',145,75,stock=1)])
    order.options.rotation = False
    with packing_solver.search(order,time.monotonic()+6) as worker:
        assert worker is not None
        wait_for_single_group(worker)
        layout = worker.contender(result(order,[]),None)
    assert layout and validate_result(order,layout)
    assert {row.sheet_id for row in layout.placements}=={'small','large'}


@pytest.mark.parametrize('quantity,expected',[(1,'offcut'),(2,'full')])
def test_real_pinned_solver_prioritizes_sheet_count_then_gross_used_area(quantity,expected):
    if packing_solver.executable_path() is None:
        pytest.skip('The pinned native Windows solver is required for the live test.')
    part = Part.create('Bracket',box(0,0,40,40),quantity=quantity)
    order = project([part],[Sheet('offcut','Offcut',65,65,stock=2),Sheet('full','Full',140,100,stock=1)])
    order.options.rotation = False
    with packing_solver.search(order,time.monotonic()+6) as worker:
        assert worker is not None
        wait_for_single_group(worker)
        layout = worker.contender(result(order,[]),None)
    assert layout and validate_result(order,layout)
    assert {row.sheet_id for row in layout.placements}=={expected}


def test_limited_stock_certificate_preserves_original_ids_and_caps_each_alias():
    part = Part.create('Square',box(0,0,98,98),quantity=196)
    order = project([part],[Sheet('small','Small',830,1035,stock=2),
                            Sheet('mid1','Medium 1',1035,1035,stock=1),
                            Sheet('mid2','Medium 2',1035,1035,stock=2),
                            Sheet('large','Large',1285,1035,stock=2)])
    full,stock,origins = packing_solver._request(order,order.parts,order.sheets)
    plan = minimum_stock_plan(order.options,order.parts,stock)
    assert plan.copies==(0,2,0) and plan.largest_first==(0,0,2)
    target,selected = packing_solver._stock_request(full,stock,plan.copies)
    assert target['objective']=='bin-packing-with-leftovers'
    assert [spec['copies'] for spec in target['bin_types']]==[2]
    assert [(s.id,s.stock) for s in selected[0]]==[('mid1',1),('mid2',1)]
    assert full['bin_types'][1]['copies']==3 and order.sheets[2].stock==2
    certificate = dict(bins=[dict(id=0,copies=2,items=[pose()])])
    rows,_ = packing_solver._placements(certificate,order.parts,selected,origins)
    assert [(r.sheet_id,r.sheet_number) for r in rows]==[('mid1',1),('mid2',1)]


def test_infeasible_area_candidate_still_uses_full_stock_search():
    if packing_solver.executable_path() is None:
        pytest.skip('The pinned native Windows solver is required for the live test.')
    order = project([Part.create('Long',box(0,0,70,15))],
                    [Sheet('small','Too narrow',55,55,stock=1),Sheet('large','Wide',105,65,stock=1)])
    order.options.rotation = False
    with packing_solver.search(order,time.monotonic()+6) as worker:
        assert isinstance(worker,packing_solver._GroupPortfolio)
        wait_for_single_group(worker)
        assert [child.certificate.name for child in worker.workers]==[
            'full-solution.json','stock-solution.json','stock-larger-solution.json']
        wider = worker.workers[-1].contender(result(order,[]),None)
        layout = worker.contender(result(order,[]),None)
    assert wider and validate_result(order,wider)
    assert layout and validate_result(order,layout)
    assert {row.sheet_id for row in layout.placements}=={'large'}


def test_limited_stock_probe_keeps_full_budget_and_reaps_both_children(monkeypatch,tmp_path):
    order = project([Part.create('Long',box(0,0,70,15))],
                    [Sheet('small','Small',55,55,stock=1),Sheet('large','Large',105,65,stock=1)])
    stop = Event()
    launches = []
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')

    class Running:
        returncode = None
        def poll(self): return self.returncode
        def kill(self): self.returncode = 1
        def wait(self): pass

    def start(command, *, cwd, **options):
        process = Running()
        filename = command[command.index('--input')+1]
        limit = float(command[command.index('--time-limit')+1])
        launches.append((filename,limit,process))
        return process

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with packing_solver.search(order,time.monotonic()+8,stop) as worker:
        assert [name for name,_,_ in launches]==['full-input.json','stock-input.json']
        assert launches[0][1]>5.5 and .9<=launches[1][1]<=1.8
        assert all(process.poll() is None for _,_,process in launches)
        stop.set()
        assert worker.contender(result(order,[]),stop) is None
    assert all(process.poll()==1 for _,_,process in launches)


@pytest.mark.parametrize('cancel',[False,True])
def test_two_stock_partition_carries_remaining_copies_and_reaps_workers(monkeypatch,tmp_path,cancel):
    part = Part.create('Repeated',box(0,0,40,30),quantity=6)
    order = project([part],
                    [Sheet('small','Small',65,90,stock=1),Sheet('large','Large',100,66,stock=1)])
    order.options.rotation = False
    order.options.margin = order.options.gap = 1
    order.options.kerf = 0
    order.options.quality = 'Dengeli'
    started = Event()
    stopped = Event()
    launches = []
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')

    class Process:
        def __init__(self,running):
            self.returncode = None if running else 0
        def poll(self): return self.returncode
        def kill(self): self.returncode = 1
        def wait(self): pass

    def start(command, *, cwd, **options):
        name = command[command.index('--input')+1]
        process = Process(cancel and name.startswith('partition-'))
        launches.append((name,process))
        if name.startswith('partition-'):
            request = json.loads((cwd/name).read_text(encoding='utf-8'))
            assert request['objective']=='knapsack'
            sheet, = request['bin_types']
            assert sheet['copies']==1
            repetitions = request['item_types'][0]['copies']
            positions = [(2,2),(44,2),(2,34),(44,34)] if sheet['width']==100 else [(2,2),(2,34)]
            assert repetitions==(6 if sheet['width']==100 else 2)
            started.set()
            if not cancel:
                output = cwd/command[command.index('--certificate')+1]
                output.write_text(json.dumps({'bins':[dict(id=0,copies=1,
                                          items=[pose(x,y) for x,y in positions])]}),encoding='utf-8')
        return process

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with packing_solver.search(order,time.monotonic()+30,stopped) as worker:
        assert started.wait(3)
        if cancel:
            stopped.set()
            assert worker.contender(result(order,[]),stopped) is None
        else:
            worker.future.result(timeout=3)
            assert [name for name,_ in launches]==[
                'partition-0-first-input.json','partition-0-second-input.json','full-input.json']
            proposal = worker.contender(result(order,[]),stopped)
            assert validate_result(order,proposal)
            assert sorted(row.instance for row in proposal.placements)==list(range(1,7))
            assert {row.sheet_id for row in proposal.placements}=={'small','large'}
    assert all(process.poll() is not None for _,process in launches)


@pytest.mark.parametrize('valid',[False,True])
def test_only_verified_complete_small_stock_skips_the_larger_attempt(monkeypatch,tmp_path,valid):
    order = project([Part.create('Square',box(0,0,40,40))],
                    [Sheet('small','Small',65,65,stock=1),Sheet('wide','Wide',100,80,stock=1)])
    launched = []
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')

    class Exited:
        returncode = 0
        def poll(self): return self.returncode
        def wait(self,timeout=None): pass

    def start(command, *, cwd, **options):
        name = command[command.index('--input')+1]
        launched.append(name)
        certificate = cwd/command[command.index('--certificate')+1]
        if name!='full-input.json':
            item = pose(x=0) if name=='stock-input.json' and not valid else pose()
            certificate.write_text(json.dumps(dict(bins=[dict(id=0,copies=1,items=[item])])),encoding='utf-8')
        return Exited()

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with packing_solver.search(order,time.monotonic()+8) as worker:
        wait_for_single_group(worker)
        layout = worker.contender(result(order,[]),None)
    assert len(launched)==(2 if valid else 3)
    assert layout and validate_result(order,layout)
    assert {row.sheet_id for row in layout.placements}=={'small' if valid else 'wide'}


def test_integrated_solver_uses_less_gross_area_at_the_same_sheet_count():
    if packing_solver.executable_path() is None:
        pytest.skip('The pinned native Windows solver is required for the live test.')
    order = project([Part.create('Square',box(0,0,98,98),quantity=196)],
                    [Sheet(key,key,width,1035,stock=2)
                     for key,width in (('small',830),('medium',1035),('large',1285))])
    order.options.rotation = False
    order.options.seconds = 8
    layout = solver.nest(order)
    assert validate_result(order,layout)
    assert layout_score(order,layout)[:3]==(0,2,2142450)
    assert {row.sheet_id for row in layout.placements}=={'medium'}


@pytest.mark.parametrize('complete_worker',[None,'stock-larger-input.json','full-input.json'])
def test_fast_stock_count_retry_only_follows_an_unproven_wider_plan(monkeypatch,tmp_path,complete_worker):
    order = project([Part.create('Long',box(0,0,70,15))],
                    [Sheet('small','Small',55,55,stock=1),Sheet('large','Large',105,65,stock=1)])
    order.options.quality = 'Hızlı'
    order.options.seconds = None
    launched = {}
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')

    class Exited:
        returncode = 0
        def poll(self): return self.returncode
        def wait(self,timeout=None): pass

    def start(command, *, cwd, **options):
        name = command[command.index('--input')+1]
        launched[name] = json.loads((cwd/name).read_bytes())['objective']
        certificate = cwd/command[command.index('--certificate')+1]
        if name=='stock-larger-count-input.json' or name==complete_worker:
            bin_id = 1 if name=='full-input.json' else 0
            certificate.write_text(json.dumps(dict(bins=[dict(id=bin_id,copies=1,items=[pose()])])),encoding='utf-8')
        return Exited()

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with packing_solver.search(order,time.monotonic()+9) as worker:
        wait_for_single_group(worker)
        layout = worker.contender(result(order,[]),None)
    assert launched['stock-larger-input.json']=='bin-packing-with-leftovers'
    assert launched.get('stock-larger-count-input.json')==(None if complete_worker else 'bin-packing')
    assert layout and validate_result(order,layout)
    assert {row.sheet_id for row in layout.placements}=={'large'}


@pytest.mark.parametrize('snapshot',['valid','damaged','cancel'])
def test_fast_group_probe_frees_its_slot_and_keeps_verified_work(monkeypatch,tmp_path,snapshot):
    order = project([Part.create(str(t),box(0,0,40,40),thickness=t) for t in (2,3)],
                    [Sheet(f'{kind}-{t}',kind,w,h,thickness=t,stock=1) for t in (2,3)
                     for kind,w,h in (('small',65,65),('large',105,65))])
    order.options.quality = 'Hızlı'
    order.options.seconds = None
    launched = []; retired = []
    stop = Event(); next_group = Event()
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')
    monkeypatch.setattr(packing_solver,'_single_logical_cpu',lambda:False)
    monkeypatch.setattr(packing_solver,'STOCK_PROBE_EXIT_GRACE',.01)

    class Process:
        def __init__(self,name):
            self.name = name
            self.returncode = None if name=='g0-stock-input.json' else 0
        def poll(self): return self.returncode
        def kill(self):
            retired.append(self.name)
            self.returncode = 1
        def wait(self,timeout=None): return self.returncode

    def start(command, *, cwd, **options):
        name = command[command.index('--input')+1]
        launched.append(name)
        if name=='g1-full-input.json':
            next_group.set()
        if name=='g1-stock-input.json':
            assert retired==['g0-stock-input.json']
        certificate = cwd/command[command.index('--certificate')+1]
        if name=='g0-stock-input.json' and snapshot=='damaged':
            certificate.write_text('{"bins":[',encoding='utf-8')
        elif '-stock-' in name:
            certificate.write_text(json.dumps(dict(bins=[dict(id=0,copies=1,items=[pose()])])),encoding='utf-8')
        return Process(name)

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with packing_solver.search(order,time.monotonic()+9,stop) as job:
        assert next_group.wait(timeout=2) and not retired
        if snapshot=='cancel':
            stop.set()
        job.future.result(timeout=6)
        for task in job.probe_tasks:
            task.result(timeout=6)
        layout = job.contender(result(order,[]),stop)
    assert retired==['g0-stock-input.json']
    if snapshot=='cancel':
        assert layout is None and 'g1-stock-input.json' not in launched
    else:
        assert layout and validate_result(order,layout)
        assert {'small-3','small-2' if snapshot=='valid' else 'large-2'}=={
            p.sheet_id for p in layout.placements}
        assert ('g0-stock-larger-input.json' in launched)==(snapshot=='damaged')


def test_fast_single_cpu_runs_main_groups_before_optional_probes(monkeypatch,tmp_path):
    order = project([Part.create(str(t),box(0,0,40,40),thickness=t) for t in (2,3)],
                    [Sheet(f'{kind}-{t}',kind,w,h,thickness=t,stock=1) for t in (2,3)
                     for kind,w,h in (('small',65,65),('large',105,65))])
    order.options.quality = 'Hızlı'
    order.options.seconds = None
    launched = []
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'test.exe')
    monkeypatch.setattr(packing_solver,'_single_logical_cpu',lambda:True)

    class Exited:
        returncode = 0
        def poll(self): return self.returncode
        def wait(self,timeout=None): return self.returncode

    def start(command, *, cwd, **options):
        name = command[command.index('--input')+1]
        launched.append(name)
        if '-stock-' in name:
            certificate = cwd/command[command.index('--certificate')+1]
            certificate.write_text(json.dumps(dict(bins=[dict(id=0,copies=1,items=[pose()])])),encoding='utf-8')
        return Exited()

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    with packing_solver.search(order,time.monotonic()+9) as job:
        job.future.result(timeout=6)
        for task in job.probe_tasks:
            task.result(timeout=6)
        layout = job.contender(result(order,[]),None)
    assert launched==['g0-full-input.json','g1-full-input.json','g0-stock-input.json','g1-stock-input.json']
    assert layout and validate_result(order,layout)
