"""Sürüm 1.0, 1.1 …: every published EXE takes the next number of the series."""

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location('gokworks_release_version',
    Path(__file__).resolve().parents[1]/'packaging/release_version.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def test_first_release_of_a_series_is_zero():
    assert release.next_version([], series=1) == '1.0'
    assert release.next_version(['refs/tags/windows-onefile-123-1'], series=1) == '1.0'


def test_next_number_is_numeric_not_alphabetical_and_ignores_other_series():
    tags = ['refs/tags/v1.0', 'refs/tags/v1.9', 'refs/tags/v1.10', 'refs/tags/v1.10^{}', 'refs/tags/v2.3', 'v1.x']
    assert release.next_version(tags, series=1) == '1.11'
    assert release.next_version(tags, series=2) == '2.4'
    assert release.next_version(tags, series=3) == '3.0'


def test_workflow_numbers_the_release_and_keeps_the_number_after_publishing():
    workflow = (Path(__file__).resolve().parents[1]/'.github/workflows/windows-exe.yml').read_text(encoding='utf-8')
    assign, build = workflow.index('release_version.py next'), workflow.index('packaging/build_windows.py')
    publish, keep = workflow.index('gh release create'), workflow.index('release_version.py tag')
    assert assign < build < publish < keep
    assert 'GOKWORKS Sürüm $env:GOKWORKS_VERSION' in workflow


def test_status_block_names_the_release_number():
    spec = importlib.util.spec_from_file_location('gokworks_publish',
        Path(__file__).resolve().parents[1]/'packaging/publish_status.py')
    publisher = importlib.util.module_from_spec(spec); spec.loader.exec_module(publisher)
    report = dict(distribution='onefile', download_url='https://example.invalid/GOKWORKS.exe', commit='a'*40,
                  run_url='https://github.com/x/y/actions/runs/5', version='1.2')
    assert '**Son başarılı Windows EXE · Sürüm 1.2:**' in publisher.release_block(report)
    report.pop('version')
    assert '**Son başarılı Windows EXE:**' in publisher.release_block(report)
