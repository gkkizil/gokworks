"""Worker-only geometry, independent collision sampling and immutable results."""
from dataclasses import dataclass
from math import degrees
import numpy as np
from .collision import check, Hit
from .geometry import Geometry, mesh, scene_mesh
from .kinematics import step_angles, station_transform
from .motion import sample_interval
from modules.cad_converter.models import checkpoint

STATUS = {'collision': 'Çarpışma var', 'clear': 'Kontrol edilen hareketlerde çarpışma yok', 'unknown': 'Kontrol edilemedi'}
PHASES = {'approach': 'Yaklaşma', 'bend': 'Büküm', 'retract': 'Geri çekilme'}
EXCLUDED = ('Tezgâh gövdesi ve arka dayama', 'Adımlar arası yeniden konumlandırma / parça çevirme',
            'Parça çıkarma rotası', 'Kuvvet, yaylanma ve CNC strok hesabı')


@dataclass(frozen=True)
class Frame:
    step: int
    phase: str
    angle: float
    mesh: object
    axis: tuple
    hits: tuple = ()
    tool_bounds: tuple = ()
    travel: float = 0.   # mm of the upper assembly above its working point (approach/retract)


@dataclass(frozen=True)
class StepResult:
    step: int
    status: str
    first_hit: Frame | None
    samples: int
    notes: tuple[str, ...]
    pairs: tuple[str, ...]
    min_angle_interval: float


@dataclass(frozen=True)
class Result:
    revision: int
    frames: tuple[Frame, ...]
    steps: tuple[StepResult, ...]
    flat_mesh: object
    formed_mesh: object
    excluded: tuple[str, ...] = EXCLUDED

    @property
    def status(self):
        return 'collision' if any(s.status == 'collision' for s in self.steps) else 'unknown' if any(s.status == 'unknown' for s in self.steps) else 'clear'


def holder_overlap(tool, tolerance=1e-3):
    """Area (mm²) where the holder section cuts into the tool section; both share the mounting datum."""
    if tool.section is None or tool.holder_section is None:
        return 0.
    area = tool.section.polygon().intersection(tool.holder_section.polygon()).area
    return area if area > tolerance else 0.


def step_scope(plan, step):
    notes = []
    die = plan.tool(step.die)
    for tool, segments in ((plan.tool(step.punch), step.punch_segments), (die, step.die_segments)):
        if tool.section is None:
            notes.append(f'{tool.code}: gerçek ölçekli kesit eksik')
        if holder_overlap(tool):
            notes.append(f'{tool.code}: tutucu kesiti takım kesitine {holder_overlap(tool):.3g} mm² giriyor; montaj geçersiz')
        if not tool.mount.compatible:
            notes.append(f'{tool.code}: takım–tutucu–adaptör bağlantısı doğrulanamadı')
        if tool.holder_section is None:
            notes.append(f'{tool.code}: tutucu geometrisi eksik')
        elif not tool.holder_segments:
            notes.append(f'{tool.code}: tutucu boyuna yerleşimi eksik')
        from .standard import default_segments
        segments = default_segments(tool, plan.bend(step.bend)) if segments is None else segments
        if not segments:
            notes.append(f'{tool.code}: segment atanmamış')
        ordered = sorted(segments, key=lambda s: s.start)
        if any(s.length <= 0 for s in ordered) or any(a.start+a.length > b.start+1e-6 for a, b in zip(ordered, ordered[1:])):
            notes.append(f'{tool.code}: segment boyları veya üst üste yerleşimi geçersiz')
    punch = plan.tool(step.punch)
    if punch.tip is None or punch.tip_radius is None or punch.tip_angle is None:
        notes.append(f'{punch.code}: uç çalışma referansı, uç R veya açı eksik')
    if not any(c.id == step.channel for c in die.channels):
        notes.append(f'{die.code}: seçili V kanalı bulunamadı')
    return notes


def upper(body):
    """The assembly that travels in approach/retract: the punch and its holder."""
    return body.kind == 'punch' or body.id.startswith('holder:punch')


def plan_notes(plan, step):
    """Informational notes on what the step was checked with (they do not make it uncheckable)."""
    from .standard import NOTE, is_generic
    notes, bend = [], plan.bend(step.bend)
    if any(is_generic(plan.tool(t)) for t in (step.punch, step.die)):
        notes.append(NOTE)
    if step.target is not None and step.target != bend.inside_angle:
        notes.append(f'Hedef iç açı {step.target:g}° (CAD {bend.inside_angle:g}°): CAD büküm bölgesi korunarak bu açıya '
                     'bükülmüş nominal geometri; geri yaylanma hesabı değildir.')
    return notes


def run(plan, stop=None, progress=None, *, max_angle=6., min_angle=2., travel_step=2.):
    """Sample approach/bend/retract independently of playback FPS.

    Nearby solids force subdivision down to min_angle / 0.5 mm travel. Remaining
    between-sample motion is explicitly uncertain, never a continuous clearance
    proof. All inspected frames are kept; first collision stops playback only,
    not the calculation of later steps.
    """
    if not 0 < min_angle <= max_angle <= 15 or not .1 <= travel_step <= 10:
        raise ValueError('Geçersiz hareket örnekleme aralığı.')
    plan.validate(); checkpoint(stop)
    geometry = Geometry(plan)
    flat = mesh(geometry.part_bodies({}), stop, geometry.mesh_cache)
    final_angles = step_angles(plan, len(plan.steps)-1, 1)
    formed = mesh(geometry.part_bodies(final_angles), stop, geometry.mesh_cache)
    frames, results = [], []
    sheet_cache = {}
    for index, step in enumerate(plan.steps):
        checkpoint(stop)
        bend = next(b for b in plan.part.bends if b.id == step.bend)
        turn = plan.turn(step)
        notes = step_scope(plan, step)+plan_notes(plan, step)
        first_hit, samples, checked_pairs, minimum = None, 0, set(), max_angle
        phase_cache = {}
        collision_cache = {}

        def sample(phase, value, *,
                bend=bend, checked_pairs=checked_pairs, collision_cache=collision_cache, index=index, phase_cache=phase_cache, turn=turn):
            nonlocal samples, first_hit
            key = phase, round(value, 9)
            if key in phase_cache:
                return phase_cache[key]
            checkpoint(stop)
            fraction = value/turn if phase == 'bend' else 0 if phase == 'approach' else 1
            angles = step_angles(plan, index, fraction)
            bodies, contacts = geometry.scene(index, angles, phase, value if phase != 'bend' else 0)
            # Self-intersection is invariant under station placement. Keep it
            # in the part's coordinates so unchanged flange pairs reuse their
            # solids/results while the station rotates around the active bend.
            self_hits, _ = check(geometry.part_bodies(angles), cache=sheet_cache)
            station = station_transform(plan, index, angles)
            self_hits = {h.pair: Hit(h.pair, tuple((station@np.r_[h.location, 1.])[:3]), h.volume) for h in self_hits}
            # Retain the original station AABBs for adaptive subdivision; the
            # sampling resolution is independent of the faster narrow phase.
            # Approach and retract only translate the upper assembly. Pairs on the same side of that
            # motion keep their distance, so they are still checked for overlap in every pose but do
            # not ask for denser travel samples.
            travelling = phase != 'bend'
            hits, near = check(bodies, contacts, near_margin=3., cache=collision_cache, sheet_hits=self_hits,
                               still=(lambda a, b: upper(a) == upper(b)) if travelling else None)
            samples += 1
            for a in bodies:
                for b in bodies:
                    if a.kind == 'sheet' and b.kind != 'sheet':
                        checked_pairs.add('sac–'+b.kind)
            checked_pairs.add('sac–sac')
            angle = degrees(angles.get(bend.id, 0))
            # Axis in the station is X, centre at origin by construction.
            frame = Frame(index, phase, angle, scene_mesh(bodies, stop, geometry.mesh_cache),
                          ((-bend.length/2, 0, 0), (bend.length/2, 0, 0)), hits,
                          tuple((b.id, b.bounds) for b in bodies if b.kind != 'sheet'), value if phase != 'bend' else 0.)
            phase_cache[key] = (frame, near)
            if progress:
                progress(index, phase, value)
            return phase_cache[key]

        try:
            step_frames = []
            for phase, a, b, limit in (('approach', 15., 0., travel_step), ('bend', 0., turn, max_angle), ('retract', 0., 15., travel_step)):
                sampled = sample_interval(
                    lambda value, *, phase=phase, sample=sample: sample(phase, value),
                    a, b, maximum=limit, minimum=min_angle if phase == 'bend' else .5)
                if phase == 'bend':
                    minimum = min(abs(b.angle-a.angle) for a, b in zip(sampled, sampled[1:]))
                step_frames.extend(sampled)
            for frame in step_frames:
                if frame.hits:
                    first_hit = frame
                    break
            # Discrete samples cannot establish a swept-volume certificate.
            notes.append(f'Ayrık katı kontrolü: açı ≤ {minimum:.3g}°, hareket ≤ 0,5–{travel_step:g} mm; aradaki hareket sürekli kanıtlanmadı.')
            result_status = 'collision' if first_hit else 'unknown' if step_scope(plan, step) else 'clear'
            frames.extend(step_frames)
        except (ValueError, RuntimeError) as error:
            from modules.cad_converter.models import Cancelled
            if isinstance(error, Cancelled):
                raise
            cached_items = sorted(phase_cache.items(), key=lambda item: (('approach', 'bend', 'retract').index(item[0][0]), -item[0][1] if item[0][0] == 'approach' else item[0][1]))
            cached = [value[0] for _, value in cached_items]
            first_hit = next((f for f in cached if f.hits), None)
            frames.extend(cached)
            notes.append(str(error)); result_status = 'collision' if first_hit else 'unknown'
        results.append(StepResult(index, result_status, first_hit, samples, tuple(notes), tuple(sorted(checked_pairs)), minimum))
    checkpoint(stop)
    return Result(plan.revision, tuple(frames), tuple(results), flat, formed)
