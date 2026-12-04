"""Compare verified finite-stock and strip-based plans under one job budget."""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
import time

from . import ENGINE_VERSION
from .layout_score import layout_rank, layout_score
from .models import Result, uid
from .search_budget import for_project, reaches_stock_floor, stock_floor
from .validation import validate_result

ENGINE = 'Sparrow + GOKWORKS'


class _EarlyNative:
    """Check completed native results while Sparrow is still searching."""

    def __init__(self,project,finite,floor,stop):
        self.project, self.finite, self.floor, self.stop = project,finite,floor,stop
        missing = [p.id for p in project.parts for _ in range(p.quantity)]
        self.best = Result(project.fingerprint(),[],missing,ENGINE,'',0.,0,'')
        self.rank = layout_rank(project, self.best)
        self.score = self.rank[1:]
        self.sparrow_has_plan = False
        self.seen = set()
        self.completed = []
        self.next_poll = 0.

    def poll(self, *, force=False):
        now = time.monotonic()
        if not force and now<self.next_poll:
            return
        self.next_poll = now+.2
        for worker in self.finite.completed_workers():
            key = id(worker)
            if key in self.seen:
                continue
            self.seen.add(key)
            self.completed.append(worker)
            candidate = worker.contender(self.best,self.stop)
            if candidate is not None:
                rank = layout_rank(self.project,candidate)
                if rank<self.rank:
                    self.best,self.rank,self.score = candidate,rank,rank[1:]

    def is_set(self):
        if self.stop is not None and self.stop.is_set():
            return True
        if not self.sparrow_has_plan:
            return False
        self.poll()
        return reaches_stock_floor(self.score,self.floor)

    def improve(self,incumbent):
        self.poll(force=True)
        winner,score = incumbent,layout_rank(self.project,incumbent)
        # Apply each completed stock group to the incoming plan before comparing
        # the native-only winner. It can use more stock in an already good group.
        if incumbent.placements:
            for worker in self.completed:
                candidate = worker.contender(winner,self.stop)
                if candidate is not None:
                    rank = layout_rank(self.project,candidate)
                    if rank<score:
                        winner,score = candidate,rank
        if self.rank<score:
            return replace(incumbent,placements=self.best.placements,unplaced=self.best.unplaced)
        return winner

    def refresh(self,incumbent):
        previous = len(self.completed)
        self.poll()
        return self.improve(incumbent) if len(self.completed)!=previous else incumbent


def nest(project, *, stop=None, progress=None, on_best=None):
    """Return the best verified plan and optionally publish strictly improving copies."""
    project.validate()
    from . import sparrow, engine, constructive, packing_solver
    started = time.monotonic(); budget = for_project(project,started)
    seed = None; iterations = 0
    preview, preview_rank = None, None

    def publish(plan):
        nonlocal preview, preview_rank
        if not plan.placements:
            return
        rank = layout_rank(project,plan)
        if preview_rank is None or rank<preview_rank:
            preview, preview_rank = deepcopy(plan), rank
            on_best(deepcopy(preview))

    preview_callback = {'on_best': publish} if on_best is not None else {}
    native_callback = {'on_candidate': publish} if on_best is not None else {}

    def report(phase, offset, span):
        def update(percent, text):
            if progress: progress(offset+span*min(100,max(0,percent))/100,phase+' · '+text)
        return update

    if stop is not None and stop.is_set():
        final = Result(project.fingerprint(),[],[p.id for p in project.parts for _ in range(p.quantity)],
                       ENGINE,'İptal · native arama başlatılmadı',0.,0,datetime.now(timezone.utc).isoformat(),True)
    else:
        fallback = None
        if (budget.automatic and project.options.quality=='Hızlı'
                and len({(p.material,p.thickness) for p in project.parts})>1):
            # Establish a finite stock layout before native processes compete
            # for CPU. Missing demand has priority over yield improvements.
            limit = started+min(2.5,(budget.deadline-started)*.3)
            fallback = constructive.nest(project,deadline=limit,stop=stop,cardinal_only=True,
                                         progress=report('Stok başlangıcı',0,8))
            iterations = fallback.iterations
        # Reserve contour refinement time even when strip optimization is difficult.
        cap = {'Hızlı':3.,'Dengeli':12.,'Yüksek':30.}[project.options.quality]
        now = time.monotonic() if fallback is not None else started
        remaining = max(0.,budget.deadline-now)
        first_deadline = now+min(cap,max(.7*remaining,min(2.8,remaining-.15)))
        native_won = False
        with packing_solver.search(project,budget.deadline,stop) as finite:
            floor = None
            if budget.automatic and project.options.quality!='Yüksek':
                def check_bound():
                    if time.monotonic()>=first_deadline or (stop is not None and stop.is_set()):
                        raise InterruptedError()
                try:
                    floor = stock_floor(project,checkpoint=check_bound)
                except InterruptedError:
                    pass
            early = _EarlyNative(project,finite,floor,stop) if finite is not None else None
            report_sparrow = report('Sparrow ana yerleşim',8 if fallback is not None else 0,
                                     32 if fallback is not None else 40)

            def first_plan(percent, text):
                if early is not None:
                    early.sparrow_has_plan = True
                report_sparrow(percent,text)

            seed = sparrow.nest(project,stop=early if early is not None and floor is not None else stop,
                                progress=first_plan,
                                deadline=first_deadline,allow_disconnected=True,**native_callback)
            validate_result(project,seed,complete=False)
            iterations += seed.iterations
            if preview_rank is not None and preview_rank<layout_rank(project,seed):
                seed = replace(seed,placements=preview.placements,unplaced=preview.unplaced)
            initial = (fallback if fallback is not None and layout_rank(project,fallback)<layout_rank(project,seed)
                       else seed)
            if on_best is not None:
                publish(initial)
            if stop is not None and stop.is_set():
                final = initial
            else:
                if early is not None:
                    improved = early.improve(initial)
                    native_won = improved is not initial
                    initial = improved
                # Repair a fragmented finite prefix before detailed contour work.
                now = time.monotonic()
                cap = {'Hızlı':.25,'Dengeli':.6,'Yüksek':1.2}[project.options.quality]
                if fallback is not None and initial.unplaced:
                    # Native workers may complete only one stock group under
                    # load. Reserve time to open stock for the missing copies.
                    cap = 2.
                allowance = min(cap,max(0.,budget.deadline-now)*.25)
                incumbent = constructive.nest(project,initial=initial,stop=stop,deadline=now+allowance,
                                               progress=report('Başlangıç yerleşimleri',40,8))
                iterations += incumbent.iterations
                if early is not None:
                    improved = early.improve(incumbent)
                    native_won = native_won or improved is not incumbent
                    incumbent = improved
                if on_best is not None:
                    publish(incumbent)
                if floor is not None:
                    budget.arm_polish(layout_score(project,incumbent),floor,time.monotonic(),project.options.quality)
                    if budget.polish_until is not None and progress:
                        progress(48,'En az levha sayısı doğrulandı · artık alan iyileştiriliyor')
                def accept_native_update(plan):
                    nonlocal native_won
                    candidate = early.refresh(plan)
                    native_won = native_won or candidate is not plan
                    return candidate

                final = engine.nest(project,stop=stop,initial=incumbent,budget=budget,
                                    native_update=accept_native_update if early is not None else None,
                                    progress=report('Kontur ve levha iyileştirme',48,51),**preview_callback)
                validate_result(project,final,complete=False)
                iterations += final.iterations
                if layout_rank(project,final) > layout_rank(project,incumbent): final = incumbent
            if finite is not None:
                iterations += 1
                candidate = finite.contender(final,stop)
                if candidate is not None and layout_rank(project,candidate) < layout_rank(project,final):
                    final = candidate
                    native_won = True
                    if progress: progress(99,'Sonlu stok yerleşimi doğrulandı')
        if preview_rank is not None and preview_rank<layout_rank(project,final):
            final = replace(final,placements=preview.placements,unplaced=preview.unplaced)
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
    if on_best is not None:
        publish(final)
    if progress: progress(100,f'Kontrol tamamlandı · {len(final.placements)} yerleşti · {len(final.unplaced)} yerleşmedi')
    return final
