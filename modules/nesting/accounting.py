"""Area/mass conservation and purchasing/operation costs from verified geometry."""

from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from modules.nesting.geometry import polygons
from modules.nesting.models import price_pierce_seconds
from modules.nesting.validation import validate_result


def mass(area, thickness, density):
    return area*thickness*density/1_000_000_000


def money(value):
    return Decimal(str(value)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)


def _allocate(total, weights):
    """Split a rounded amount by weights; the last share takes the remainder (kuruş exact)."""
    shares, assigned, whole = [], Decimal(0), sum(weights)
    for index, weight in enumerate(weights):
        if index == len(weights)-1:
            share = total-assigned
        else:
            share = min(total-assigned, money(total*Decimal(str(weight/whole)))) if whole else Decimal(0)
        shares.append(share); assigned += share
    return shares


def _price_groups(project, entries):
    """Cut and piercing costs per price row (M1).

    `entries` are (material, thickness, cut_mm, piercings) per placed instance.
    Parts without a table row share one group with the single project prices, so a
    project without a table is priced exactly as before. Returns the group rows and,
    per entry, its (cut, piercing) share.
    """
    operations = project.operations
    groups = {}
    for index, (material, thickness, cut_mm, piercings) in enumerate(entries):
        row = operations.price_row((material.id, material.name), thickness)
        key = (material.name, row['thickness']) if row else None
        group = groups.setdefault(key, dict(row=row, members=[], cut_mm=0., piercings=0,
                                            materials=set()))
        group['members'].append(index); group['cut_mm'] += cut_mm; group['piercings'] += piercings
        group['materials'].add(f'{material.name} · {thickness:g} mm')
    shares = [None]*len(entries); rows = []
    for key, group in groups.items():
        row = group['row']
        cut_rate = row['cut_price_m'] if row else operations.cut_price_m
        pierce_rate = row['piercing_price'] if row else operations.piercing_price
        cut_cost = money(group['cut_mm']/1000*cut_rate)
        piercing_cost = money(group['piercings']*pierce_rate)
        members = group['members']
        cuts = _allocate(cut_cost, [entries[i][2] for i in members])
        pierces = _allocate(piercing_cost, [entries[i][3] for i in members])
        for index, cut, pierce in zip(members, cuts, pierces):
            shares[index] = (cut, pierce)
        rows.append(dict(material=key[0] if key else 'Tek fiyat', thickness=key[1] if key else None,
                         source='tablo' if row else 'tek fiyat', parts=', '.join(sorted(group['materials'])),
                         cut_length_m=group['cut_mm']/1000, piercing_count=group['piercings'],
                         cut_price_m=cut_rate, piercing_price=pierce_rate,
                         speed_m_min=row['speed_m_min'] if row else None,
                         piercing_seconds=price_pierce_seconds(row) if row else None,
                         cut_cost=float(cut_cost), piercing_cost=float(piercing_cost)))
    return rows, shares


def preview_areas(project):
    """Measure independently verified plans against one fixed project snapshot."""
    part_areas = {p.id:p.area for p in project.parts}
    sheet_areas = {s.id:s.area for s in project.sheets}

    def measure(plan):
        keys = list(dict.fromkeys((p.sheet_id,p.sheet_number) for p in plan.placements))
        gross = sum(sheet_areas[key[0]] for key in keys)
        net = sum(part_areas[p.part_id] for p in plan.placements)
        return keys,100*net/gross,gross-net

    return measure


def estimate_toolpath(project, sheet, plan, rapid_speed):
    """Price the emitted torch-on and rapid moves of one physical sheet."""
    ops = project.operations
    material = project.material(sheet.material)
    row = ops.price_row((material.id,material.name),sheet.thickness)
    cut_rate = row['cut_price_m'] if row else ops.cut_price_m
    pierce_rate = row['piercing_price'] if row else ops.piercing_price
    cut_speed = row['speed_m_min'] if row else None
    dwell = price_pierce_seconds(row,None) if row else None
    cut = plan.cut_mm
    rapid = plan.rapid_mm
    pierces = len(plan.passes)
    cut_seconds = 60*cut/(1000*cut_speed) if cut_speed else None
    rapid_seconds = 60*rapid/(1000*rapid_speed) if rapid_speed else (0. if not rapid else None)
    pierce_seconds = pierces*dwell if dwell is not None else None
    seconds = (cut_seconds,rapid_seconds,pierce_seconds)
    return dict(cut_mm=cut,rapid_mm=rapid,pierces=pierces,cut_speed=cut_speed,rapid_speed=rapid_speed,
                dwell=dwell,cut_seconds=cut_seconds,rapid_seconds=rapid_seconds,pierce_seconds=pierce_seconds,
                total_seconds=sum(seconds) if None not in seconds else None,
                cut_cost=money(cut/1000*cut_rate),pierce_cost=money(pierces*pierce_rate))


def calculate(project, result, *, complete=True, stop=None):
    validate_result(project, result, complete=complete, stop=stop)
    groups = defaultdict(list)
    for p in result.placements:
        groups[(p.sheet_id, p.sheet_number)].append(p)
    part_by_id = {p.id:p for p in project.parts}
    sheet_by_id = {s.id:s for s in project.sheets}
    material_by_id = {m.id:m for m in project.materials}
    part_rows = defaultdict(list)
    # Invocation-local only: edited geometry/materials are re-read on the next
    # calculation. Never retain or share an NFP/validation cache here.
    metrics = {}
    def details(part_id):
        if part_id not in metrics:
            geometry = part_by_id[part_id].polygon
            components = polygons(geometry)
            metrics[part_id] = dict(area=geometry.area, perimeter=geometry.length,
                bounds=geometry.bounds, holes=sum(len(p.interiors) for p in components),
                outer_count=len(components), outer_perimeter=sum(p.exterior.length for p in components),
                inner_perimeter=sum(r.length for p in components for r in p.interiors))
        return metrics[part_id]
    sheets = []; parts = []; material_total = Decimal(0)
    operations = project.operations
    cut_mm = 0.; piercings = 0; entries = []
    for plate, ((sheet_id, number), placements) in enumerate(groups.items(),1):
        sheet = sheet_by_id[sheet_id]; material = material_by_id[sheet.material]
        gross_area = sheet.area
        gross_mass = mass(gross_area, sheet.thickness, material.density)
        net_area = sum(details(p.part_id)['area'] for p in placements)
        net_mass = mass(net_area, sheet.thickness, material.density)
        cost = money(sheet.price_sheet if sheet.pricing == 'sheet' else gross_mass*sheet.price_kg)
        material_total += cost; assigned = Decimal(0)
        minutes = 0.
        for index, placement in enumerate(placements):
            part = part_by_id[placement.part_id]; metric = details(part.id)
            area = metric['area']
            allocation = cost-assigned if index == len(placements)-1 else min(cost-assigned, money(cost*Decimal(str(area/net_area))))
            assigned += allocation
            length = metric['perimeter']
            holes, outer_count = metric['holes'], metric['outer_count']
            pierce_count = holes+outer_count
            cut_mm += length; piercings += pierce_count
            entries.append((material, part.thickness, length, pierce_count))
            if minutes is not None:
                row = operations.price_row((material.id, material.name), part.thickness)
                if row is None or row['speed_m_min'] is None:
                    minutes = None
                else:
                    # Nominal contour / commanded speed + one dwell per contour.
                    minutes += length/1000/row['speed_m_min'] + pierce_count*price_pierce_seconds(row)/60
            parts.append(dict(id=part.id, code=part.code, description=part.description, instance=placement.instance,
                              material=material.name, density=material.density, thickness=part.thickness,
                              area=area, weight=mass(area, part.thickness, material.density),
                              sheet=f'{plate}. plaka · {sheet.name}', plate=plate, sheet_id=sheet_id, sheet_number=number,
                              allocation=float(allocation), perimeter=length,
                              outer_perimeter=metric['outer_perimeter'], inner_perimeter=metric['inner_perimeter'],
                              holes=holes, piercings=holes+outer_count, source=part.source, sha256=part.source_sha256))
            part_rows[part.id].append(parts[-1])
        if net_area > gross_area+1e-6 or net_mass > gross_mass+1e-9:
            raise ValueError('Brüt / net alan veya ağırlık tutarsızlığı.')
        sheets.append(dict(id=sheet_id, number=number, plate=plate, name=sheet.name, material=material.name,
                           width=sheet.width, height=sheet.height, thickness=sheet.thickness, density=material.density,
                           gross_area=gross_area, net_area=net_area, waste_area=gross_area-net_area,
                           gross_weight=gross_mass, net_weight=net_mass, waste_weight=gross_mass-net_mass,
                           efficiency=100*net_area/gross_area, material_cost=float(cost),
                           net_material_value=float(cost)*net_area/gross_area,
                           waste_material_value=float(cost)*(1-net_area/gross_area),
                           pricing='TL/levha' if sheet.pricing == 'sheet' else 'TL/kg',
                           price=sheet.price_sheet if sheet.pricing == 'sheet' else sheet.price_kg,
                           cut_minutes=minutes))
    gross_area = sum(s['gross_area'] for s in sheets); net_area = sum(s['net_area'] for s in sheets)
    gross = sum(s['gross_weight'] for s in sheets); net = sum(s['net_weight'] for s in sheets)
    price_rows, shares = _price_groups(project, entries)
    for part, (cut, pierce) in zip(parts, shares):
        part.update(cut_cost=float(cut), piercing_cost=float(pierce))
    # M3: bends per piece × TL/bend, plus one press-brake setup per bent part type
    # shared by its placed pieces. Pieces with an unknown bend count are not charged.
    bend_total = Decimal(0)
    by_part = defaultdict(list)
    for part in parts:
        by_part[part['id']].append(part)
    unknown_bends = []
    for part_id, rows in by_part.items():
        count = part_by_id[part_id].bend_count
        if count is None:
            unknown_bends.append(part_by_id[part_id].code)
        each = money((count or 0)*operations.bend_price)
        setup_cost = money(operations.bend_setup) if count else Decimal(0)
        for row, share in zip(rows, _allocate(setup_cost, [1]*len(rows))):
            row.update(bend_count=count, bend_cost=float(each+share))
            bend_total += each+share
    cut_cost = sum((money(r['cut_cost']) for r in price_rows), Decimal(0))
    piercing_cost = sum((money(r['piercing_cost']) for r in price_rows), Decimal(0))
    setup = money(operations.setup); fixed = money(operations.fixed)
    base = material_total+cut_cost+piercing_cost+bend_total+setup+fixed
    profit = money(base*Decimal(str(operations.profit_percent/100)))
    vat = money((base+profit)*Decimal(str(operations.vat_percent/100)))
    if sum(money(p['allocation']) for p in parts) != material_total:
        raise ValueError('Dağıtılan malzeme maliyetleri toplamı tutarsız.')
    # M2: setup and fixed costs are shared per placed piece (by quantity); profit
    # and VAT follow each piece's cost. Every column adds up to the project total.
    for part, share in zip(parts, _allocate(setup+fixed, [1]*len(parts))):
        subtotal = money(part['allocation'])+money(part['cut_cost'])+money(part['piercing_cost'])+money(part['bend_cost'])+share
        part.update(setup_share=float(share), subtotal=float(subtotal))
    weights = [p['subtotal'] for p in parts]
    for part, profit_share, vat_share in zip(parts, _allocate(profit, weights), _allocate(vat, weights)):
        part.update(profit_share=float(profit_share), vat_share=float(vat_share),
                    total=float(money(part['subtotal'])+profit_share+vat_share))
    if parts and sum(money(p['total']) for p in parts) != base+profit+vat:
        raise ValueError('Parça fiyatlarının toplamı proje toplamıyla eşleşmiyor.')
    summaries = []
    for part in project.parts:
        rows = part_rows[part.id]
        if rows:
            metric = details(part.id); bounds = metric['bounds']
            sums = {key: sum((money(r[key]) for r in rows), Decimal(0))
                    for key in ('allocation','cut_cost','piercing_cost','bend_cost','setup_share','subtotal','profit_share','vat_share','total')}
            summaries.append(dict(id=part.id,code=part.code,description=part.description,material=rows[0]['material'],
                                  thickness=part.thickness,quantity=len(rows),requested=part.quantity,area=metric['area'],
                                  weight=rows[0]['weight'],total_weight=sum(r['weight'] for r in rows),
                                  **{key: float(value) for key, value in sums.items()},
                                  unit_price=float(money(sums['total']/len(rows))), bend_count=part.bend_count,
                                  width=bounds[2]-bounds[0],height=bounds[3]-bounds[1],
                                  sheets=', '.join(dict.fromkeys(r['sheet'] for r in rows))))
    fallback = [r['parts'] for r in price_rows if r['source'] == 'tek fiyat'] if operations.price_table else []
    timed = [s['cut_minutes'] for s in sheets]
    return dict(sheets=sheets, parts=parts, part_summary=summaries, sheet_count=len(sheets), part_count=len(parts), unplaced=len(result.unplaced),
                price_rows=price_rows, price_fallback=fallback, bend_cost=float(bend_total),
                bend_unknown=unknown_bends if (operations.bend_price or operations.bend_setup) else [],
                cut_minutes=sum(timed) if timed and None not in timed else None,
                pierce_time=any(price_pierce_seconds(row) for row in operations.price_table),
                gross_area=gross_area, net_area=net_area, waste_area=gross_area-net_area,
                gross_weight=gross, net_weight=net, waste_weight=gross-net,
                efficiency=100*net_area/gross_area if gross_area else 0,
                material_cost=float(material_total), net_material_value=sum(s['net_material_value'] for s in sheets),
                waste_material_value=sum(s['waste_material_value'] for s in sheets), cut_length_m=cut_mm/1000,
                piercing_count=piercings, cut_cost=float(cut_cost), piercing_cost=float(piercing_cost),
                setup=float(setup), fixed=float(fixed), profit=float(profit), vat=float(vat), total=float(base+profit+vat))
