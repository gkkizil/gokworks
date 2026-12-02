import json

import pytest

from shared import app_info


@pytest.mark.parametrize('kind',['loose','packed','detached','worktree'])
def test_revision_reads_the_actual_git_layout_without_a_git_executable(tmp_path,kind):
    root=tmp_path/'project';root.mkdir();git=root/'.git';git.mkdir();revision='a'*40
    if kind=='detached':(git/'HEAD').write_text(revision)
    else:
        ref='refs/heads/üretim'
        (git/'HEAD').write_text('ref: '+ref,encoding='utf-8')
        if kind=='packed':(git/'packed-refs').write_text(revision+' '+ref+'\n',encoding='utf-8')
        elif kind=='worktree':
            actual=tmp_path/'git-dir';git.rename(actual);(root/'.git').write_text('gitdir: '+str(actual))
            common=tmp_path/'common';common.mkdir();(actual/'commondir').write_text('../common')
            (common/'packed-refs').write_text(revision+' '+ref,encoding='utf-8')
        else:
            path=git/ref;path.parent.mkdir(parents=True);path.write_text(revision)
    assert app_info.source_revision(root)==revision


def test_source_version_does_not_use_metadata_from_an_old_exe_release(monkeypatch):
    monkeypatch.setattr(app_info,'source_revision',lambda:'b'*40)
    assert app_info.version_text()=='Kaynak revizyonu bbbbbbbb'


def test_packaged_version_comes_from_its_embedded_build_revision(tmp_path,monkeypatch):
    monkeypatch.setattr(app_info,'ROOT',tmp_path);monkeypatch.setattr(app_info.sys,'frozen',True,raising=False)
    (tmp_path/'build').mkdir();(tmp_path/'build/application-info.json').write_text(json.dumps(dict(schema=1,revision='c'*40)))
    assert app_info.version_text()=='Derleme revizyonu cccccccc'
    (tmp_path/'build/application-info.json').unlink()
    assert app_info.version_text()=='Paket sürüm bilgisi bulunamadı'


def test_packaged_version_names_build_commit_application_code_and_build_number(tmp_path,monkeypatch):
    monkeypatch.setattr(app_info,'ROOT',tmp_path);monkeypatch.setattr(app_info.sys,'frozen',True,raising=False)
    (tmp_path/'build').mkdir()
    (tmp_path/'build/application-info.json').write_text(json.dumps(dict(schema=1,revision='a'*40,source_commit='e'*40,build='43607242134')))
    assert app_info.version_text()=='Derleme revizyonu aaaaaaaa · uygulama kodu eeeeeeee · derleme 43607242134'
    (tmp_path/'build/application-info.json').write_text(json.dumps(dict(schema=1,revision='a'*40,source_commit='a'*40,build=None)))
    assert app_info.version_text()=='Derleme revizyonu aaaaaaaa'


def test_numbered_exe_shows_only_its_release_number_and_keeps_build_detail_aside(tmp_path,monkeypatch):
    monkeypatch.setattr(app_info,'ROOT',tmp_path);monkeypatch.setattr(app_info.sys,'frozen',True,raising=False)
    (tmp_path/'build').mkdir()
    (tmp_path/'build/application-info.json').write_text(json.dumps(dict(schema=1,revision='a'*40,build='12',version='1.4')))
    assert app_info.release_version()=='1.4'
    assert app_info.version_text()=='Sürüm 1.4'
    assert app_info.revision_text()=='Derleme revizyonu aaaaaaaa · derleme 12'
    (tmp_path/'build/application-info.json').write_text(json.dumps(dict(schema=1,revision='a'*40,version=None)))
    assert app_info.release_version() is None and app_info.version_text()=='Derleme revizyonu aaaaaaaa'


def test_source_run_has_no_release_number(monkeypatch):
    monkeypatch.setattr(app_info.sys,'frozen',False,raising=False)
    assert app_info.release_version() is None
