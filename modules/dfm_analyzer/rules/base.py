"""Rule registry and evaluation. Rules are plain functions of a Context.

A rule returns a list of findings (empty = passed) or raises NotEvaluated with
the reason. Limits come only from the selected profile.
"""

from dataclasses import dataclass, field
from math import isfinite

from ..models import Finding, Mark, RuleOutcome, ERROR, WARNING, INFO, SEVERITIES, PASSED, FAILED, NOT_EVALUATED

REGISTRY = {}


class NotEvaluated(Exception):
    """The rule could not be checked; the message says why."""


@dataclass(frozen=True)
class Rule:
    id: str
    name: str
    process: str              # 'geometry', 'laser', ...
    description: str
    uses: str                 # geometry the rule reads
    default_severity: str
    needs_limit: bool
    reference: str
    assumptions: str
    function: object = field(compare=False, repr=False)
    inputs: tuple = ()
    requires_parts: bool = False


def rule(id, name, process, *, description, uses, severity, needs_limit=True, reference='', assumptions='',
         inputs=(), requires_parts=False):
    def register(function):
        if id in REGISTRY:
            raise ValueError(f'Yinelenen kural kimliği: {id}')
        REGISTRY[id] = Rule(id, name, process, description, uses, severity, needs_limit, reference, assumptions,
                            function, inputs, requires_parts)
        return function
    return register


@dataclass
class Context:
    topology: object
    drawing: object
    profile: object
    thickness: float | None
    material: str
    accuracy: float = .01                 # mm, measurement / flattening accuracy
    stop: object = None

    def config(self, rule_id):
        return self.profile.rules.get(rule_id, {})

    def severity(self, rule):
        value = self.config(rule.id).get('severity', rule.default_severity)
        return value if value in SEVERITIES else rule.default_severity

    def limit(self, rule):
        """max(min_mm, factor_t * t). A thickness factor needs a thickness."""
        cfg = self.config(rule.id)
        minimum, factor = cfg.get('min_mm'), cfg.get('factor_t')
        values = []
        if factor:
            if self.thickness is None:
                raise NotEvaluated('Bu kontrol için sac kalınlığı gerekiyor. Kalınlığı girip kontrolü yeniden başlatın.')
            values.append(float(factor) * self.thickness)
        if minimum is not None:
            values.append(float(minimum))
        if not values:
            raise NotEvaluated('Seçili kontrol ayarlarında bu ölçü için sınır yok.')
        limit = max(values)
        if not isfinite(limit):
            raise NotEvaluated('Sac kalınlığı ile profil katsayısından geçerli bir sınır hesaplanamadı.')
        return limit

    def material_in_profile(self):
        return self.material.casefold() in {m.strip().casefold() for m in self.profile.materials}

    def check_profile_scope(self):
        if self.profile.thickness_range:
            if self.thickness is None:
                raise NotEvaluated('Bu kontrol için sac kalınlığı gerekiyor. Kalınlığı girip kontrolü yeniden başlatın.')
            low, high = self.profile.thickness_range
            if not low - 1e-6 <= self.thickness <= high + 1e-6:
                raise NotEvaluated('Sac kalınlığı ayarlardaki aralığın dışında. Uygun kontrol ayarlarını seçin.')
        if self.profile.materials:
            if not self.material:
                raise NotEvaluated('Bu ayarlarda malzeme listesi var. Ayrıntılı ayarlardan malzemeyi girin.')
            if not self.material_in_profile():
                raise NotEvaluated('Malzeme ayarlardaki listede bulunamadı. Uygun kontrol ayarlarını seçin.')

    def evidence(self, rule, limit):
        from ..geometry.topology import JOIN

        def mm(value):
            return 'girilmedi' if value is None else f'{value:g}'.replace('.', ',') + ' mm'

        profile, cfg = self.profile, self.config(rule.id)
        pairs = {
            'units': ('Çizim birimi', self.drawing.source_unit or self.drawing.unit),
            'join': ('Aynı sayılan uçların mesafesi', mm(JOIN)),
            'closure': ('Birleşik sayılacak en büyük açıklık', mm(profile.closure_tolerance)),
            'short': ('Kısa çizgi sınırı', mm(profile.short_segment)),
            'accuracy': ('Eğri toleransı', mm(self.accuracy)),
            'bends': ('Çizimde okunan büküm çizgisi', len(self.drawing.bend_lines)),
            'thickness': ('Girilen sac kalınlığı', mm(self.thickness)),
            'material': ('Girilen malzeme', self.material or 'girilmedi'),
            'materials': ('Ayarlardaki malzemeler', ', '.join(profile.materials) or 'tanımlı değil'),
            'range': ('Ayarlardaki kalınlık aralığı', ' – '.join(map(mm, profile.thickness_range))
                      if profile.thickness_range else 'tanımlı değil'),
            'table': ('Ayarlardaki tabla ölçüsü', ' × '.join(map(mm, profile.envelope))
                      if profile.envelope else 'tanımlı değil'),
        }
        inputs = list(rule.inputs)
        terms = []
        if rule.needs_limit:
            if rule.process in ('laser', 'bending'):
                if profile.thickness_range:
                    inputs.extend(('thickness', 'range'))
                if profile.materials:
                    inputs.extend(('material', 'materials'))
            if cfg.get('min_mm') is not None:
                terms.append(mm(cfg['min_mm']))
            if factor := cfg.get('factor_t'):
                inputs.append('thickness')
                scale = f'{factor:g}'.replace('.', ',')
                terms.append(f'{scale} × sac kalınlığı')
        measured = [f'{pairs[key][0]}: {pairs[key][1]}' for key in dict.fromkeys(inputs)]
        if terms:
            formula = terms[0] if len(terms) == 1 else f'{terms[0]} ve {terms[1]} arasındaki büyük değer'
            measured.append(f'Sınır hesabı: {formula}' + (f' = {mm(limit)}' if limit is not None else ''))
        return '\n'.join(([rule.assumptions] if rule.assumptions else []) + measured)

    def finding(self, rule, message, suggestion, *, measured=None, limit=None, marks=(), entities=(), part=''):
        return Finding(rule.id, rule.name, rule.process, self.severity(rule), message, suggestion,
                       None if measured is None else round(float(measured), 6),
                       None if limit is None else round(float(limit), 6),
                       entities=list(entities), marks=list(marks), part=part)

    def checkpoint(self):
        if self.stop is not None and self.stop.is_set():
            raise InterruptedError('Analiz durduruldu.')


def evaluate(context, progress=None):
    """Run the profile's enabled rules. Returns (outcomes, findings)."""
    outcomes, findings = [], []
    enabled = [REGISTRY[rid] for rid, cfg in context.profile.rules.items()
               if rid in REGISTRY and cfg.get('enabled', True)]
    for index, r in enumerate(enabled, 1):
        context.checkpoint()
        if progress:
            progress(index, len(enabled), f'Kontrol ediliyor: {r.name}')
        limit = None
        reference = context.config(r.id).get('reference') or r.reference
        try:
            if r.requires_parts and not context.topology.parts:
                raise NotEvaluated('Kapalı parça hattı bulunamadı. Önce açık veya kesişen çizgileri düzeltin.')
            if r.needs_limit:
                if r.process in ('laser', 'bending'):
                    context.check_profile_scope()
                limit = context.limit(r)
            found = r.function(context, r, limit)
        except NotEvaluated as error:
            outcomes.append(RuleOutcome(r.id, r.name, r.process, NOT_EVALUATED,
                                        None if limit is None else round(limit, 6), reason=str(error),
                                        reference=reference, assumptions=context.evidence(r, limit)))
            continue
        findings.extend(found)
        outcomes.append(RuleOutcome(r.id, r.name, r.process, FAILED if found else PASSED,
                                    None if limit is None else round(limit, 6), reason=r.uses,
                                    reference=reference,
                                    assumptions=context.evidence(r, limit), findings=len(found)))
    return outcomes, findings


__all__ = ['rule', 'Rule', 'Context', 'NotEvaluated', 'evaluate', 'REGISTRY', 'Mark', 'ERROR', 'WARNING', 'INFO']
