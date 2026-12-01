from copy import deepcopy
import json
import time

import pytest
from shapely.geometry import box

from modules.nesting import packing_solver
from modules.nesting.local_repair import repair_unplaced
from modules.nesting.materials import new_project
from modules.nesting.models import Part, Placement, Result, Sheet
from modules.nesting.validation import validate_result


def order_and_seed(has_room=True,dense=False):
    order = new_project()
    finish = Part.create('Wide',box(0,0,86,78))
    blocker = Part.create('Blocker',box(0,0,14 if dense else 15,15))
    edge = Part.create('Edge',box(0,0,6,75))
    reserve_width = (34 if dense else 17) if has_room else 50
    reserve = Part.create('Reserve',box(0,0,reserve_width,86))
    order.parts = [finish,blocker,edge,reserve]
    order.sheets = [Sheet('large','Large',100,87,stock=1),
                    Sheet('small','Small',54,90,stock=1)]
    order.options.rotation = False
    order.options.margin = order.options.gap = 2
    order.options.kerf = 0
    rows = [Placement(blocker.id,1,'large',1,43,33,0),
            Placement(edge.id,1,'large',1,92,2,0),
            Placement(reserve.id,1,'small',1,2,2,0)]
    return order,Result(order.fingerprint(),rows,[finish.id],'test','',0.,0,'')


@pytest.mark.parametrize('has_room',[True,False])
def test_local_repair_relocates_only_if_every_displaced_copy_still_fits(has_room):
    order,seed = order_and_seed(has_room)
    rows = seed.placements
    before = deepcopy(seed)
    assert validate_result(order,seed,complete=False)
    improved = list(repair_unplaced(order,seed,lambda:None))
    assert seed==before
    if has_room:
        result, = improved
        assert validate_result(order,result)
        assert rows[1] in result.placements and rows[2] in result.placements
        moved, = [row for row in result.placements if row.part_id==rows[0].part_id]
        assert moved.sheet_id=='small' and moved.instance==1
    else:
        assert not improved


@pytest.mark.parametrize('dense',[True,False])
def test_native_partition_offers_the_verified_local_repair(monkeypatch,tmp_path,dense):
    order,seed = order_and_seed(dense=dense)
    order.options.quality = 'Dengeli'
    monkeypatch.setattr(packing_solver,'executable_path',lambda:tmp_path/'testing.exe')
    launches = []
    weighted = {}
    first_widths = {}

    class Completed:
        returncode = 0
        def poll(self): return self.returncode
        def wait(self): return self.returncode

    def start(command, *, cwd, **options):
        name = command[command.index('--input')+1]
        launches.append(name)
        if name in ('partition-0-first-input.json','partition-1-first-input.json',
                    'partition-2-first-input.json'):
            request = json.loads((cwd/name).read_text(encoding='utf-8'))
            weighted[name] = [item['profit'] for item in request['item_types']]
            first_widths[name] = request['bin_types'][0]['width']
        if name=='partition-0-first-input.json':
            rows = zip((1,2),seed.placements[:2])
        elif name=='partition-0-second-input.json':
            rows = [(1,seed.placements[2])]
        elif name=='partition-1-first-input.json':
            rows = [(3,seed.placements[2])]
        elif name=='partition-1-second-input.json':
            rows = zip((1,2),seed.placements[:2])
        else:
            return Completed()
        items = [dict(id=index,x=row.x,y=row.y,angle=row.angle,mirror=False) for index,row in rows]
        output = cwd/command[command.index('--certificate')+1]
        output.write_text(json.dumps({'bins':[dict(id=0,copies=1,items=items)]}),encoding='utf-8')
        return Completed()

    monkeypatch.setattr(packing_solver.subprocess,'Popen',start)
    empty = Result(order.fingerprint(),[],[p.id for p in order.parts],'test','',0.,0,'')
    with packing_solver.search(order,time.monotonic()+30) as worker:
        worker.future.result(timeout=5)
        result = worker.contender(empty,None)
    assert validate_result(order,result)
    first = weighted['partition-1-first-input.json' if dense else 'partition-0-first-input.json']
    retry = weighted['partition-2-first-input.json']
    assert retry==pytest.approx([first[0]*1.35,*first[1:]])
    assert first_widths['partition-2-first-input.json']==54
    if dense:
        assert launches[:3]==['partition-1-first-input.json','partition-1-second-input.json',
                              'partition-2-first-input.json']
        assert 'partition-0-first-input.json' not in launches
    else:
        assert {'partition-0-first-input.json','partition-0-second-input.json'}<=set(launches)
