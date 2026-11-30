"""Compare verified finite-stock and strip-based plans under one job budget."""
from datetime import datetime, timezone
import time

from . import ENGINE_VERSION
from .layout_score import layout_score
from .models import Result, uid
from .search_budget import for_project
from .validation import validate_result

ENGINE = 'Sparrow + GOKWORKS'


def nest(project, *, stop=None, progress=None):
    project.validate()
    from . import sparrow, engine, constructive, packing_solver
    started = time.monotonic(); budget = for_project(project,started)
    seed = None; iterations = 0

    def report(phase, offset, span):
        def update(percent, text):
            if progress: progress(offset+span*min(100,max(0,percent))/100,phase+' · '+text)
        return update

    if stop is not None and stop.is_set():
        final = Result(project.fingerprint(),[],[p.id for p in project.parts for _ in range(p.quantity)],
                       ENGINE,'İptal · native arama başlatılmadı',0.,0,datetime.now(timezone.utc).isoformat(),True)
    else:
        # Reserve contour refinement time even when strip optimization is difficult.
        cap = {'Hızlı':3.,'Dengeli':12.,'Yüksek':30.}[project.options.quality]
        first_deadline = min(budget.hard_deadline,started+min(cap,.7*(budget.deadline-started)))
        native_won = False
        with packing_solver.search(project,budget.deadline,stop) as finite:
            seed = sparrow.nest(project,stop=stop,progress=report('İlk yerleşim',0,40),
                                deadline=first_deadline,allow_disconnected=True)
            validate_result(project,seed,complete=False)
            iterations = seed.iterations
            if stop is not None and stop.is_set():
                final = seed
            else:
                # Repair a fragmented finite prefix before detailed contour work.
                now = time.monotonic()
                allowance = min({'Hızlı':.25,'Dengeli':.6,'Yüksek':1.2}[project.options.quality],
                                max(0.,budget.deadline-now)*.25)
                incumbent = constructive.nest(project,initial=seed,stop=stop,deadline=now+allowance,
                                               progress=report('Başlangıç yerleşimleri',40,8))
                iterations += incumbent.iterations
                final = engine.nest(project,stop=stop,initial=incumbent,budget=budget,
                                    progress=report('Kontur ve levha iyileştirme',48,51))
                validate_result(project,final,complete=False)
                iterations += final.iterations
                if layout_score(project,final) > layout_score(project,incumbent): final = incumbent
            if finite is not None:
                iterations += 1
                candidate = finite.contender(final,stop)
                if candidate is not None and layout_score(project,candidate) < layout_score(project,final):
                    final = candidate
                    native_won = True
                    if progress: progress(99,'Sonlu stok yerleşimi doğrulandı')
        final.engine = ENGINE
        final.engine_version = (f'{sparrow.VERSION}; GOKWORKS NFP {ENGINE_VERSION}; '
                                f'Sparrow denemeleri {seed.iterations}')
        if native_won:
            final.engine_version += f'; PackingSolver {packing_solver.REVISION[:7]}'
    final.iterations = iterations
    final.production_id = uid()
    final.elapsed = time.monotonic()-started
    final.stopped = stop is not None and stop.is_set()
    if final.stopped: final.timed_out = False
    validate_result(project,final,complete=False)
    if progress: progress(100,f'Kontrol tamamlandı · {len(final.placements)} yerleşti · {len(final.unplaced)} yerleşmedi')
    return final
