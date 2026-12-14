"""S2: every DXF/DWG export keeps a transfer list outside the output folder; Nesting prefers it over the file name."""
import json
from pathlib import Path
from queue import Queue

import pytest

from modules.dxf_dwg.exporter import export_selection, named_destinations
from shared.order_quantity import OrderQuantity
from shared import transfer_list
from .test_multibody_refresh_and_names import case, scan, install_access  # noqa: F401


def test_export_writes_the_list_with_hash_quantity_and_material(case, tmp_path, monkeypatch):
    app, session, model = case; install_access(case, monkeypatch)
    rows, _ = scan(case)
    material = rows[0]['material']             # as read from the (fake) SOLIDWORKS part
    assert material
    out = tmp_path/'out'; events = Queue()
    export_selection(rows, tmp_path, out, ('dxf',), events, session_factory=session,
                     order=OrderQuantity(2, 0, 1), material_map={material: '304'})
    summary = events.queue[-1][1]
    assert summary['succeeded'] == 3 and Path(summary['transfer_list']) == transfer_list.location(out)
    assert transfer_list.location(out).parent == Path(transfer_list.STORE)
    assert not (out/transfer_list.NAME).exists() and all(path.suffix == '.dxf' for path in out.rglob('*') if path.is_file())
    data = json.loads(transfer_list.location(out).read_text(encoding='utf-8'))
    assert Path(data['folder']) == out.resolve()
    assert data['schema'] == 'gokworks.sheet_export' and data['version'] == 1 and len(data['files']) == 3
    entry = next(e for e in data['files'] if e['path'].startswith('ORHAN-01'))
    assert entry['path'] == 'ORHAN-01 - 1 mm - 3 adet.dxf'           # 1 · 2 + 1 = 3
    assert entry['quantity'] == 3 and entry['assembly_quantity'] == 1 and entry['thickness_mm'] == 1
    assert entry['order'] == {'sets': 2, 'spare_percent': 0, 'spare_fixed': 1}
    assert entry['material'] == material and entry['catalog_material'] == '1.4301 (AISI 304)'
    assert entry['configuration'] == 'Default' and entry['sha256'] == transfer_list.sha256(out/entry['path'])
    # A second export of one body keeps the other entries.
    events = Queue(); export_selection(rows[:1], tmp_path, out, ('dxf',), events, session_factory=session, overwrite=True,
                                       order=OrderQuantity(2, 0, 1), material_map={material: '304'})
    assert len(json.loads(transfer_list.location(out).read_text(encoding='utf-8'))['files']) == 3


def test_thickness_folder_matches_the_file_name_spelling(tmp_path):
    part = tmp_path/'BRAKET.SLDPRT'
    [target] = named_destinations(part, tmp_path, tmp_path/'out', ('dxf',), 1.5, 4, True)
    assert target == tmp_path/'out'/'1.5 mm'/'BRAKET - 1.5 mm - 4 adet.dxf'


def test_list_validation_and_hash_lookup(tmp_path):
    (tmp_path/'a.dxf').write_text('x'); (tmp_path/'b.dxf').write_text('y')
    base = dict(source='s', configuration='c', body='b', code='A', material='S235JR', catalog_material='S235JR',
                format='dxf', thickness_mm=2, quantity=5, assembly_quantity=5)
    transfer_list.write(tmp_path, [dict(base, path='a.dxf', sha256=transfer_list.sha256(tmp_path/'a.dxf')),
                                   dict(base, path='b.dxf', sha256='0'*64),
                                   dict(base, path='gone.dxf', sha256='1'*64)])
    assert set(transfer_list.read(tmp_path)) == {'a.dxf', 'b.dxf'}           # missing files dropped
    assert 'order' not in transfer_list.read(tmp_path)['a.dxf']
    found, warnings = transfer_list.lookup(tmp_path, [tmp_path/'a.dxf', tmp_path/'b.dxf'])
    assert list(found) == [str(tmp_path/'a.dxf')] and 'SHA-256 tutmuyor' in warnings[0]
    for bad in (dict(base, path='../x.dxf', sha256='0'*64), dict(base, path='a.dxf', sha256='x'),
                dict(base, path='a.dxf', sha256='0'*64, quantity=0),
                dict(base, path='a.dxf', sha256='0'*64, order={'sets': 2})):
        with pytest.raises(ValueError):
            transfer_list.write(tmp_path, [bad])


def test_second_export_reports_which_files_changed(tmp_path):
    """Y2: the same assembly exported again lists the changed, new and unchanged files."""
    (tmp_path/'a.dxf').write_text('x'); (tmp_path/'b.dxf').write_text('y')
    base = dict(source='s', configuration='c', body='b', code='A', material='S235JR', catalog_material='S235JR',
                format='dxf', thickness_mm=2, quantity=5, assembly_quantity=5)
    first = [dict(base, path=name, sha256=transfer_list.sha256(tmp_path/name)) for name in ('a.dxf', 'b.dxf')]
    assert transfer_list.describe_changes(transfer_list.changes(tmp_path, first)) == ''     # first export
    transfer_list.write(tmp_path, first)
    (tmp_path/'b.dxf').write_text('y2'); (tmp_path/'c.dxf').write_text('z')
    second = [first[0], dict(base, path='b.dxf', sha256=transfer_list.sha256(tmp_path/'b.dxf')),
              dict(base, path='c.dxf', sha256=transfer_list.sha256(tmp_path/'c.dxf'))]
    found = transfer_list.changes(tmp_path, second)
    assert found == dict(new=['c.dxf'], changed=['b.dxf'], same=['a.dxf'])
    assert transfer_list.describe_changes(found) == ('Önceki aktarıma göre: 1 dosya değişti, 1 yeni, 1 aynı. '
                                                     'Değişenler: b.dxf')
    assert transfer_list.changes(tmp_path, [dict(first[0], quantity=6)])['changed'] == ['a.dxf']   # count changed


def test_older_list_in_the_output_folder_is_read_then_moved_out(tmp_path):
    (tmp_path/'a.dxf').write_text('x'); (tmp_path/'b.dxf').write_text('y')
    base = dict(source='C:/cad/x.SLDPRT', thickness_mm=2, quantity=4)
    legacy = dict(schema=transfer_list.SCHEMA, version=transfer_list.VERSION, unit='mm', created='2026-11-01T00:00:00+00:00',
                  files=[dict(base, path='a.dxf', sha256=transfer_list.sha256(tmp_path/'a.dxf'))])
    (tmp_path/transfer_list.NAME).write_text(json.dumps(legacy), encoding='utf-8')
    assert transfer_list.exists(tmp_path) and set(transfer_list.read(tmp_path)) == {'a.dxf'}
    transfer_list.write(tmp_path, [dict(base, path='b.dxf', sha256=transfer_list.sha256(tmp_path/'b.dxf'))])
    assert not (tmp_path/transfer_list.NAME).exists()                    # nothing left beside the drawings
    assert set(transfer_list.read(tmp_path)) == {'a.dxf', 'b.dxf'}        # older entries kept


def test_each_output_folder_has_its_own_list(tmp_path):
    for name in ('bir', 'iki'):
        (tmp_path/name).mkdir(); (tmp_path/name/'a.dxf').write_text(name)
        transfer_list.write(tmp_path/name, [dict(source='C:/cad/x.SLDPRT', thickness_mm=2, quantity=1, path='a.dxf',
                                                 sha256=transfer_list.sha256(tmp_path/name/'a.dxf'))])
    assert transfer_list.location(tmp_path/'bir') != transfer_list.location(tmp_path/'iki')
    assert transfer_list.read(tmp_path/'bir')['a.dxf']['sha256'] == transfer_list.sha256(tmp_path/'bir'/'a.dxf')
    assert transfer_list.read(tmp_path/'yok') == {} and not transfer_list.exists(tmp_path/'yok')
