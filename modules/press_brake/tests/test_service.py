from dataclasses import replace
import threading
import pytest
from modules.cad_converter.models import Cancelled
from modules.press_brake.demo import load_demo
from modules.press_brake.models import Mount
from modules.press_brake.service import run


@pytest.mark.timeout(120)
def test_missing_tool_geometry_and_generic_mount_cannot_return_clear():
    p = load_demo('L120')
    punch = replace(p.tools[0], section=None, holder_section=None, mount=Mount('WILA', 'WILA'))
    result = run(p.changed(tools=(punch,)+p.tools[1:]))
    assert result.status == 'unknown'
    assert any('kesit eksik' in note for note in result.steps[0].notes)
    assert any('bağlantısı' in note for note in result.steps[0].notes)
    assert any('tutucu' in note for note in result.steps[0].notes)


def test_cancel_before_geometry_and_during_native_sweep_returns_no_result():
    p = load_demo('L120'); stop = threading.Event(); stop.set()
    with pytest.raises(Cancelled):
        run(p, stop)
    stop.clear()
    def progress(index, phase, value):
        stop.set()
    with pytest.raises(Cancelled):
        run(p, stop, progress)


@pytest.mark.parametrize('a,b', [(0, 1), (1, 2), (16, 1)])
def test_invalid_sampling_intervals_rejected(a, b):
    with pytest.raises(ValueError):
        run(load_demo('L120'), max_angle=a, min_angle=b)


def test_target_angle_drives_the_motion_and_keeps_the_cad_bend_zone():
    from math import degrees
    from modules.press_brake.kinematics import step_angles
    plan = load_demo('L120'); bend = plan.part.bends[0]
    assert plan.inside(plan.steps[0]) == bend.inside_angle and plan.steps[0].target is None
    target = replace(plan, steps=(replace(plan.steps[0], target=bend.inside_angle+10),)+plan.steps[1:])
    assert target.validate() and target.turn(target.steps[0]) == bend.turn-10
    assert abs(abs(degrees(step_angles(target, 0, 1)[bend.id]))-(bend.turn-10)) < 1e-9
    assert target.part is plan.part                                  # CAD data untouched
    result = run(target, threading.Event())
    bending = [f for f in result.frames if f.step == 0 and f.phase == 'bend']
    assert abs(max(f.angle for f in bending)-(bend.turn-10)) < 1e-6
    assert any('Hedef iç açı' in note for note in result.steps[0].notes)


def test_retained_motion_callbacks_keep_their_step_and_phase(monkeypatch):
    from modules.press_brake import service

    callbacks = []

    def endpoints(sample, start, end, *, maximum, minimum):
        callbacks.append((sample, start))
        return [sample(start)[0], sample(end)[0]]

    monkeypatch.setattr(service, 'sample_interval', endpoints)
    plan = load_demo('U')
    run(plan)
    frames = [callback(start)[0] for callback, start in callbacks]
    assert len(plan.steps) == 2
    assert [(frame.step, frame.phase) for frame in frames] == [
        (step, phase) for step in range(2) for phase in ('approach', 'bend', 'retract')
    ]


@pytest.mark.parametrize('value', [0, 180, float('nan')])
def test_target_angle_outside_the_supported_range_is_rejected(value):
    plan = load_demo('L120')
    bad = replace(plan, steps=(replace(plan.steps[0], target=value),)+plan.steps[1:])
    with pytest.raises(ValueError, match='hedef'):
        bad.validate()
