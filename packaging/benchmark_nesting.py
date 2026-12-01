"""Compare verified sheet layouts from two source checkouts on the same machine."""
import argparse
from collections import Counter
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


LOCAL = ('repair', 'stock-limit', 'stock-reassignment', 'variable-stock', 'native-clearance', 'example')
PUBLIC = ('gardeyn0', 'gardeyn1', 'gardeyn4', 'gardeyn7')
PUBLIC_CONTINUOUS = ('gardeyn4_c', 'gardeyn7_c')
MIXED = 'gardeyn_mixed_c'
MIXED_VARIABLE = 'gardeyn_mixed_variable_stock'
MIXED_TWO_PLATES = 'gardeyn_mixed_two_plates'
THREE_STOCK_GROUPS = 'gardeyn_three_stock_groups'
THREE_TWO_PLATES = 'gardeyn_three_two_plates'
MIXED_RECTANGLE = 'gardeyn4_variable_stock_stainless'
VARIABLE_STOCK = {'gardeyn4_variable_stock':'gardeyn4_c', 'gardeyn7_variable_stock':'gardeyn7_c',
                  MIXED_RECTANGLE:'gardeyn4_c'}
TWO_PLATES = {'gardeyn4_two_plates':('gardeyn4_c','S235JR'), 'gardeyn7_two_plates':('gardeyn7_c','AISI 304')}
REMNANT = '2d-irregular-remnant-with-void'
CUTNESTING_2D = ('2d-exact-square-grid', '2d-steel-plate-grid', '2d-wood-panel-grid',
                 REMNANT, '2d-stock-exhausted')
MATERIAL_GROUPS = (MIXED,MIXED_VARIABLE,MIXED_TWO_PLATES,THREE_STOCK_GROUPS,THREE_TWO_PLATES)
EXTERNAL = (*PUBLIC, *PUBLIC_CONTINUOUS, *MATERIAL_GROUPS, *VARIABLE_STOCK, *TWO_PLATES, *CUTNESTING_2D)
CASES = (*LOCAL, *EXTERNAL)


def measure(case, seconds, datasets, quality='Dengeli'):
    from shapely import affinity
    from shapely.geometry import Polygon, box
    from modules.nesting import engine, solver, sparrow
    from modules.nesting.layout_score import layout_score
    from modules.nesting.materials import new_project
    from modules.nesting.models import Material, Part, Placement, Result, Sheet
    from modules.nesting.search_budget import SearchBudget
    from modules.nesting.storage import load_project
    from modules.nesting.validation import validate_result

    project = new_project()
    initial = None
    source_hash = None
    source_files = None
    seed = 42
    method = 'integrated'
    if case == 'example':
        project, _ = load_project(Path('docs/nesting-example/Ornek.goknest.json'))
    elif case in ('repair', 'stock-limit'):
        widths = (5, 4, 3, 2, 2, 2, 2)
        project.parts = [Part.create(str(i), box(0, 0, w*100-3, 160)) for i, w in enumerate(widths)]
        project.sheets = [Sheet('s', 'Levha', 1017.201, 180.2, stock=3 if case == 'repair' else 2)]
        project.options.rotation = False
        method = 'contour'
    elif case == 'stock-reassignment':
        project.parts = [Part.create('Short',box(0,0,37,21)),Part.create('Long',box(0,0,60,14))]
        project.sheets = [Sheet('large','Levha',82,35,stock=2),Sheet('narrow','Dar artık',63,24,stock=1),
                          Sheet('tall','Uzun artık',32,56,stock=1)]
        project.options.margin = 1.
        method = 'contour'
    elif case == 'native-clearance':
        geometry = box(0, 0, 45, 20)
        project.parts = [Part.create('Curved', geometry, curve_tolerance=2.25, endpoint_error=.75),
                         Part.create('Straight', geometry)]
        project.sheets = [Sheet('s', 'Levha', 104, 29, stock=2)]
        project.options.margin = 1
        project.options.rotation = False
        method = 'native'
    elif case == 'variable-stock':
        project.parts = [Part.create('Square',box(0,0,98,98),quantity=196)]
        project.sheets = [Sheet(key,key,width,1035,stock=2)
                          for key,width in (('small',830),('medium',1035),('large',1285))]
        project.options.rotation = False
    elif case in CUTNESTING_2D:
        raw = (datasets / f'{case}.json').read_bytes()
        source_hash = hashlib.sha256(raw).hexdigest()
        reference = json.loads(raw)
        data = reference['input']
        part, = data['parts']
        sheet, = data['sheets']
        if (reference['schemaVersion']!='cutnesting.benchmark.case.2d.v1' or reference['id']!=case
                or data['unit']!='mm' or sheet['isRemnant']!=(case==REMNANT)
                or part['materialGroup']!=sheet['materialGroup'] or data['lockedPlacements'] or part['priority']):
            raise ValueError('CutNesting ölçüm verisi beklenen biçimde değil.')
        def outline(record):
            geometry = record['geometry']
            shell = [(p['x'],p['y']) for p in geometry['outer']]
            holes = [[(p['x'],p['y']) for p in ring] for ring in geometry['holes']]
            return Polygon(shell,holes)
        material = sheet['materialGroup']
        thickness = float(material.rsplit('::',1)[-1])
        project.materials = [Material(material,material,7850)]
        project.parts = [Part.create(part['name'],outline(part),material,thickness,quantity=part['quantity'])]
        stock = Sheet(sheet['id'],sheet['name'],sheet['width'],sheet['height'],
                      material=material,thickness=thickness,stock=sheet['quantity'])
        geometry = outline(sheet)
        if sheet['isRemnant']:
            stock = stock.with_outline(geometry)
            if (stock.width,stock.height)!=(sheet['width'],sheet['height']):
                raise ValueError('Artık sac konturu ve zarf ölçüsü uyuşmuyor.')
        elif not stock.polygon.equals(geometry):
            raise ValueError('Dikdörtgen stok konturu ve levha ölçüsü uyuşmuyor.')
        project.sheets = [stock]
        seed = data['deterministicSeed']
        project.options.angles = part['allowedRotations']
        project.options.margin = data['options']['edgeMargin']
        project.options.gap = data['options']['partGap']
        project.options.kerf = 0
    else:
        variable_mixed = case in MATERIAL_GROUPS and case!=MIXED
        two_plates = case in TWO_PLATES or case in (MIXED_TWO_PLATES,THREE_TWO_PLATES)
        continuous = case in PUBLIC_CONTINUOUS or case==MIXED or variable_mixed or case in VARIABLE_STOCK or two_plates
        if continuous:
            project.options.angles = None
        if case==MIXED or variable_mixed:
            groups = (('gardeyn4_c','S235JR'),('gardeyn7_c','AISI 304'))
        elif two_plates:
            groups = (TWO_PLATES[case],)
        else:
            groups = ((VARIABLE_STOCK.get(case,case),'S235JR'),)
        project.sheets = []
        source_files = {}
        for source,material in groups:
            raw = (datasets / f'{source}.json').read_bytes()
            source_files[source] = hashlib.sha256(raw).hexdigest()
            data = json.loads(raw)
            height = min(1500., data['strip_height'])
            scale = height / data['strip_height']
            stainless = (variable_mixed or two_plates) and material=='AISI 304'
            thickness = 3 if stainless else 2
            if case in VARIABLE_STOCK or variable_mixed or two_plates:
                prefix = 'stainless-' if stainless else ''
                formats = (('medium',1.6),('large',2.))
                if not two_plates:
                    formats = (('small',1.3),*formats)
                project.sheets.extend(Sheet(prefix+key,key,height*ratio,height,material=material,
                                            thickness=thickness,stock=1 if two_plates else 2)
                                      for key,ratio in formats)
            else:
                sheet_id,title,stock = (source,material,4) if case==MIXED else ('s','Levha',40)
                project.sheets.append(Sheet(sheet_id,title,height*2,height,material=material,stock=stock))
            expected = None if continuous else [0.,90.,180.,270.]
            for item in data['items']:
                shape = item['shape']
                if shape['type'] != 'simple_polygon' or item.get('allowed_orientations') != expected:
                    raise ValueError(f'{source} verisinin konturları veya dönüş kısıtları beklenen biçimde değil.')
                contour = affinity.scale(Polygon(shape['data']),scale,scale,origin=(0,0))
                left,bottom,*_ = contour.bounds
                contour = affinity.translate(contour,-left,-bottom)
                project.parts.append(Part.create(str(item['id']),contour,material=material,
                                                 thickness=thickness,quantity=item['demand']))
        if case in (THREE_STOCK_GROUPS,THREE_TWO_PLATES):
            project.parts += [replace(row,thickness=4) for row in project.parts if row.material=='S235JR']
            project.sheets += [replace(row,id='steel-4mm-'+row.id,thickness=4)
                               for row in project.sheets if row.material=='S235JR']
        if case==MIXED_RECTANGLE:
            project.parts.append(Part.create('Square',box(0,0,200,100),material='AISI 304',thickness=3,quantity=10))
            project.sheets.append(Sheet('stainless','Stainless',1250,1500,material='AISI 304',thickness=3,stock=1))
        source_hash = (hashlib.sha256(json.dumps(source_files,sort_keys=True).encode()).hexdigest()
                       if len(source_files)>1 else next(iter(source_files.values())))

    project.options.seconds = seconds
    project.options.seed = seed
    project.options.quality = quality
    if case != 'example':
        project.name = case
        if case not in CUTNESTING_2D:
            project.options.gap = 3.
            project.options.kerf = .2
        for i, part in enumerate(project.parts):
            part.id = f'part{i}'
    if case == 'repair':
        rows = [Placement(project.parts[i].id, 1, 's', number, 10.1+100*x, 10.1, 0)
                for i,number,x in ((0,1,0),(1,1,5),(2,2,0),(3,2,3),(4,2,5),(5,2,7),(6,3,0))]
        initial = Result(project.fingerprint(), rows, [], 'seed', '1', 0., 0, '')
        validate_result(project, initial)
    elif case == 'stock-reassignment':
        rows = [Placement(part.id,1,'large',index,1.1,1.1,0)
                for index,part in enumerate(project.parts,1)]
        initial = Result(project.fingerprint(), rows, [], 'seed', '1', 0., 0, '')
        validate_result(project, initial)
    if method == 'contour':
        started = time.monotonic()
        budget = None if seconds is None else SearchBudget(started,started+seconds,started+seconds,1)
        result = engine.nest(project,initial=initial,budget=budget)
    elif method == 'native':
        result = sparrow.nest(project)
    else:
        result = solver.nest(project)
    validate_result(project, result, complete=False)
    placed = Counter(row.part_id for row in result.placements)
    missing = Counter(result.unplaced)
    if any(placed[p.id]+missing[p.id] != p.quantity for p in project.parts):
        raise ValueError(f'{case}: parça adetleri uyuşmuyor.')
    report = dict(case=case,method=method,source_sha256=source_hash,fingerprint=project.fingerprint(),
                  demand=sum(p.quantity for p in project.parts),
                  score=layout_score(project,result),elapsed=result.elapsed,timeout=result.timed_out,
                  engine_version=result.engine_version)
    if (case in MATERIAL_GROUPS or case in ('variable-stock','stock-reassignment')
            or case in VARIABLE_STOCK or case in TWO_PLATES):
        sheet_keys = {(p.sheet_id,p.sheet_number) for p in result.placements}
        report['sheets_by_stock'] = dict(Counter(key for key,_ in sheet_keys))
        if source_files is not None:
            report['source_files'] = source_files
    if case in MATERIAL_GROUPS:
        report['parts_by_material'] = {}
        for part in project.parts:
            key = f'{part.material} {part.thickness:g} mm'
            counts = report['parts_by_material'].setdefault(key,dict(demand=0,placed=0))
            counts['demand'] += part.quantity
            counts['placed'] += placed[part.id]
    return report


def parse_seconds(value):
    if value == 'auto':
        return None
    try:
        seconds = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError('auto veya pozitif bir saniye değeri gerekli.') from None
    if not 0 < seconds <= 600:
        raise argparse.ArgumentTypeError('Süre 0–600 saniye arasında olmalı.')
    return seconds


def main():
    script = Path(__file__).resolve()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=script.parents[1])
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--datasets', type=Path)
    parser.add_argument('--seconds', type=parse_seconds, default=6., help='Saniye cinsinden bütçe veya auto.')
    parser.add_argument('--quality', choices=('Hızlı','Dengeli','Yüksek'), default='Dengeli')
    parser.add_argument('--repeat', type=int, default=3)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--cases', nargs='+', choices=CASES)
    parser.add_argument('--worker', choices=CASES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    root = args.root.resolve()
    datasets = args.datasets.resolve() if args.datasets else None
    if args.worker:
        sys.path.insert(0, str(root))
        print(json.dumps(measure(args.worker,args.seconds,datasets,args.quality), ensure_ascii=True))
        return
    if not args.output or not 1 <= args.repeat <= 20:
        parser.error('--output ve 1–20 tekrar gerekli.')
    cases = args.cases or [*LOCAL, *(PUBLIC if datasets else ())]
    if any(c in EXTERNAL for c in cases) and datasets is None:
        parser.error('Halka açık örnekler için --datasets gerekli.')
    roots = [('current',root)]
    if args.baseline:
        roots.insert(0,('baseline',args.baseline.resolve()))
    rows = []
    seconds = 'auto' if args.seconds is None else str(args.seconds)
    timeout = 150 if args.seconds is None else args.seconds+60
    for repetition in range(1,args.repeat+1):
        for case in cases:
            fingerprints = set()
            for revision, checkout in (roots if repetition%2 else reversed(roots)):
                command = [sys.executable, str(script), '--root', str(checkout),
                           '--seconds', seconds, '--quality', args.quality, '--worker', case]
                if datasets:
                    command += ['--datasets',str(datasets)]
                run = subprocess.run(command,cwd=checkout,capture_output=True,
                                     text=True,encoding='utf-8',timeout=timeout)
                if run.returncode:
                    raise RuntimeError(f'{case} ({revision}):\n{run.stderr.strip()}')
                row = json.loads(run.stdout.splitlines()[-1])
                row.update(revision=revision,repetition=repetition)
                fingerprints.add(row['fingerprint'])
                rows.append(row)
                print(f'{case} {revision} {repetition}: {row["score"]} / {row["elapsed"]:.2f}s', flush=True)
            if len(fingerprints) != 1:
                raise ValueError(f'{case}: karşılaştırılan girdiler farklı.')
    args.output.write_text(json.dumps(dict(seconds=args.seconds,quality=args.quality,results=rows),
                                     indent=2,ensure_ascii=False),encoding='utf-8')


if __name__ == '__main__':
    main()
