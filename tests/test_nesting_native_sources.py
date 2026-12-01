"""The distributed native core has matching source and original license notices."""
import hashlib
import json
from pathlib import Path
from runpy import run_path
import tomllib
from zipfile import ZipFile

import pytest


def test_sparrow_locked_sources_and_mpl_source_are_distributed_with_their_notices():
    root = Path(__file__).resolve().parents[1]
    folder = root / 'packaging/licenses/nesting/sparrow'
    inventory = json.loads((folder / 'source-inventory.json').read_text())
    lock = tomllib.loads((folder / 'spyrrow-0.10.0-Cargo.lock').read_text())
    assert {(p['name'], p['version']) for p in inventory} == {(p['name'], p['version']) for p in lock['package']}
    for package in inventory:
        assert package['notices'], package['name']
        assert all((folder / name).is_file() for name in package['notices'])
    jagua = next(p for p in inventory if p['name'] == 'jagua-rs')
    source = folder / f"jagua-rs-{jagua['version']}-source.crate"
    assert hashlib.sha256(source.read_bytes()).hexdigest() == jagua['sha256']
    wrapper = next(p for p in inventory if p['name'] == 'spyrrow')
    revision = wrapper['source'].rsplit('/', 1)[-1]
    requirements = (root / 'requirements.txt').read_text()
    assert '@'+revision in requirements and '--config-settings=build-args=--locked' in requirements


def test_windows_source_archive_stages_the_pinned_packing_solver(tmp_path):
    root = Path(__file__).resolve().parents[1]
    fetch = run_path(str(root/'packaging/fetch_packingsolver.py'))['fetch_packingsolver']
    binary = tmp_path/'packingsolver_irregular.exe'
    binary.write_bytes(b'stale')
    assert fetch(tmp_path)==binary
    from modules.nesting.packing_solver import EXECUTABLE_SHA256
    assert hashlib.sha256(binary.read_bytes()).hexdigest()==EXECUTABLE_SHA256


def test_packing_solver_archive_with_a_different_binary_stops_the_build(tmp_path):
    root = Path(__file__).resolve().parents[1]
    fetch = run_path(str(root/'packaging/fetch_packingsolver.py'))['fetch_packingsolver']
    bad_archive = tmp_path/'wrong-version.zip'
    with ZipFile(bad_archive,'w') as archive:
        archive.writestr('packingsolver_irregular.exe',b'other version')
    fetch.__globals__['ARCHIVE'] = bad_archive
    target = tmp_path/'output'
    with pytest.raises(ValueError,match='özeti uyuşmuyor'):
        fetch(target)
    assert not target.exists()
