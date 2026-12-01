"""Adaptive search scheduling; geometry and placement acceptance stay exact."""

from collections import defaultdict
from dataclasses import dataclass
import math

from .geometry import polygons
from .stock_selection import minimum_stock_plan


@dataclass
class SearchBudget:
    started: float
    deadline: float
    hard_deadline: float
    max_attempts: int
    minimum_attempts: int = 0
    patience: int = 0
    completed: int = 0
    stale: int = 0
    reported_percent: int = 0
    polish_seconds: float = 0.
    polish_until: float | None = None
    polish_score: tuple | None = None

    @property
    def automatic(self):
        return self.patience > 0

    def exhausted(self, now):
        return now >= self.deadline

    def allow_work(self, now):
        if self.polish_until is not None and now>=self.polish_until:
            return False
        if not self.exhausted(now):
            return True
        if (self.automatic and now < self.hard_deadline
                and (self.completed < self.minimum_attempts or self.stale == 0)):
            # Bootstrap a complete plan and its first detailed passes even when
            # the initial estimate was too small for this machine/geometry.
            window = max(.25,self.deadline-self.started)
            self.deadline = min(self.hard_deadline,max(now+.25,self.started+window*1.5))
            return True
        return False

    def percent(self, now):
        value = int(100*(now-self.started)/max(.001,self.deadline-self.started))
        self.reported_percent = max(self.reported_percent,min(99,value))
        return self.reported_percent

    def continue_after_trial(self, now, duration, improved):
        """Allow useful work, but stop repeated non-improving complete passes."""
        self.completed += 1
        if self.polish_until is not None and now>=self.polish_until:
            return False
        if not self.automatic:
            return True
        self.stale = 0 if improved else self.stale+1
        if (now >= self.hard_deadline or self.completed >= self.max_attempts
                or (self.completed >= self.minimum_attempts and self.stale >= self.patience)):
            return False
        # Measured pass cost adapts the next allowance to the actual machine.
        # A fast initial pass is always followed by detailed contour passes.
        allowance = max(.25,duration*(1.5 if improved else 1.15))
        self.deadline = min(self.hard_deadline,max(self.deadline,now+allowance))
        return True

    def arm_polish(self, score, floor, now, quality):
        seconds = {'Hızlı':1.5,'Dengeli':3.}.get(quality,0.)
        if self.automatic and seconds and reaches_stock_floor(score,floor):
            self.polish_seconds = seconds
            self.note_polish_score(score,now)

    def note_polish_score(self, score, now):
        if self.polish_seconds and meaningful_improvement(score,self.polish_score):
            self.polish_score = score
            self.polish_until = min(self.hard_deadline,now+self.polish_seconds)


def meaningful_improvement(score, previous):
    if previous is None or score[:3] < previous[:3]:
        return True
    if score[:3] != previous[:3]:
        return False
    # Tiny floating-point changes in packed height must not prolong a plateau.
    return previous[3]-score[3] > max(1e-6,abs(previous[3])*1e-4)


def reaches_stock_floor(score, floor):
    return (floor is not None and score[0]==0 and score[1]==floor[0]
            and abs(score[2]-floor[1])<1e-6)


def uniform_stock_floor(project):
    return stock_floor(project, allow_mixed=False)


def stock_floor(project, *, allow_mixed=True, checkpoint=lambda: None):
    """An admissible count/area bound across independent stock pools."""
    groups = defaultdict(list)
    for part in project.parts:
        checkpoint()
        groups[part.material,part.thickness].append(part)
    count = 0; area = 0.
    for (material,thickness),parts in groups.items():
        checkpoint()
        # Nearly equal but distinct thickness groups can share a stock under
        # the engine's tolerance; decline the shortcut in that ambiguous case.
        if any(m==material and t!=thickness and abs(t-thickness)<=2e-7 for m,t in groups):
            return None
        choices = [s for s in project.sheets if s.stock>0 and s.material==material
                   and abs(s.thickness-thickness)<=1e-7]
        areas = {s.area for s in choices}
        if not areas:
            return None
        if len(areas)>1:
            if not allow_mixed:
                return None
            dimensions = defaultdict(list)
            for sheet in choices:
                dimensions[sheet.width,sheet.height].append(sheet)
            plan = minimum_stock_plan(project.options,parts,list(dimensions.values()),checkpoint)
            if plan is None:
                return None
            count += plan.count
            area += plan.area
            continue
        sheet_area = next(iter(areas))
        demands = [(p.area,p.quantity) for p in parts]
        net = sum(area*q for area,q in demands)
        quantity = sum(q for _,q in demands)
        # Ignore geometry error and pair gaps here to keep the bound relaxed.
        # Every material polygon must still lie inside the usable edge rectangle.
        edge = project.options.margin+project.options.kerf/2
        usable = max(min(s.area,max(0.,s.width-2*edge+2e-6)*max(0.,s.height-2*edge+2e-6)) for s in choices)
        if usable <= 0:return None
        large = sum(q for a,q in demands if a>usable/2+1e-6)
        minimum = max(1,large,math.ceil((net-quantity*1e-6)/sheet_area),
                      math.ceil((net-quantity*1e-6)/usable))
        count += minimum;area += minimum*sheet_area
    return count,area


def for_project(project, started):
    options = project.options
    attempts = {'Hızlı':4,'Dengeli':13,'Yüksek':41}[options.quality]
    if options.seconds is not None:
        # Existing numeric project/API budgets retain their original behavior.
        deadline = started+float(options.seconds)
        return SearchBudget(started,deadline,deadline,attempts)
    floor,ceiling,minimum,patience = {
        'Hızlı':(2.,15.,3,2),
        'Dengeli':(3.,45.,4,3),
        'Yüksek':(5.,90.,6,5),
    }[options.quality]
    work = 0.; unique_vertices = 0
    for part in project.parts:
        vertices = sum(len(p.exterior.coords)+sum(len(r.coords) for r in p.interiors)
                       for p in polygons(part.polygon))
        unique_vertices += vertices
        from .rotations import allowed_angles
        angles = allowed_angles(part, options)
        count = 64 if angles is None else len(set(angles))
        work += part.quantity*math.sqrt(max(1,count))*(1+math.log2(1+vertices/8))
    initial = min(ceiling,floor+.025*work+.0008*unique_vertices)
    return SearchBudget(started,started+initial,started+ceiling,attempts,minimum,patience)
