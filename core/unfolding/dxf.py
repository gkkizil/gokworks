"""1:1 planar DXF. Cutting wires are closed bulge polylines, annotations separate."""
import math
from .models import Line2D,Arc2D,Circle2D,Polyline2D
from .geometry import arc_point,guide_label_points

LAYERS=('CUT_OUTER','CUT_INNER','BEND_UP','BEND_DOWN','CONSTRUCTION','SEAM','DIMENSIONS','LABELS','BEND',
        'NOMINAL_OUTER','NOMINAL_INNER','NOMINAL_BEND','COMPENSATED_OUTER','COMPENSATED_INNER')


def _cut(model,contour,layer):
    if len(contour)==1 and isinstance(contour[0],Circle2D):
        c=contour[0];model.add_circle(c.center,c.radius,dxfattribs={'layer':layer});return
    model.add_lwpolyline(fit_arcs(contour_vertices(contour)),format='xyb',close=True,dxfattribs={'layer':layer,'elevation':0.})


def contour_vertices(contour):
    """Engine contour → closed (x, y, bulge) vertices exactly as calculated, before refitting."""
    vertices=[]
    for curve in contour:
        if isinstance(curve,Line2D):vertices.append((*curve.start,0.))
        elif isinstance(curve,Arc2D):
            # <=180° bulges avoid ambiguity in older CAM readers.
            count=max(1,math.ceil(abs(curve.sweep_deg)/180))
            for i in range(count):
                vertices.append((*arc_point(curve,curve.start_angle_deg+curve.sweep_deg*i/count),
                                 math.tan(math.radians(curve.sweep_deg/count)/4)))
        elif isinstance(curve,Polyline2D):
            points=curve.points if curve.closed else curve.points[:-1]
            vertices.extend((*p,0.) for p in points)
        else:raise ValueError('Kesim konturunda desteklenmeyen eleman.')
    return vertices


# ---- dense sampled curves -> true lines and arcs ---------------------------------------------
# Developed curves (sine-like cylinder cuts, cone edges...) arrive as hundreds of tiny segments.
# CAD shows them as "spline-like" and CAM machines slow down on them, so runs of sampled points
# are replaced by the fewest straight segments and circular arcs (bulges) that stay within
# FIT_TOLERANCE of every sample and of every original segment. Existing arcs are kept as they are.
FIT_TOLERANCE=0.02   # mm


def _circle(a,b,c):
    (ax,ay),(bx,by),(cx,cy)=a,b,c
    d=2*(ax*(by-cy)+bx*(cy-ay)+cx*(ay-by))
    if abs(d)<1e-12:return None
    ux=((ax*ax+ay*ay)*(by-cy)+(bx*bx+by*by)*(cy-ay)+(cx*cx+cy*cy)*(ay-by))/d
    uy=((ax*ax+ay*ay)*(cx-bx)+(bx*bx+by*by)*(ax-cx)+(cx*cx+cy*cy)*(bx-ax))/d
    return ux,uy,math.hypot(ax-ux,ay-uy)


def _line_fits(points,i,j,tol):
    (ax,ay),(bx,by)=points[i],points[j]
    length=math.hypot(bx-ax,by-ay)
    if length<1e-9:return False
    return all(abs((bx-ax)*(ay-py)-(ax-px)*(by-ay))/length<=tol for px,py in points[i+1:j])


def _arc_bulge(points,i,j,tol):
    """Bulge of one arc through points[i..j] within tol, or None."""
    circle=_circle(points[i],points[(i+j)//2],points[j])
    if circle is None:return None
    cx,cy,r=circle
    if r>1e6:return None
    sweep=0.;previous=math.atan2(points[i][1]-cy,points[i][0]-cx);sign=0
    for px,py in points[i+1:j+1]:
        if abs(math.hypot(px-cx,py-cy)-r)>tol:return None
        angle=math.atan2(py-cy,px-cx);step=(angle-previous+math.pi)%(2*math.pi)-math.pi;previous=angle
        if abs(step)<1e-12 or abs(step)>math.pi/2:return None
        if sign and (step>0)!=(sign>0):return None          # the samples must turn one way only
        sign=1 if step>0 else -1
        if r*(1-math.cos(step/2))>tol:return None           # the arc may not bulge away from a segment
        sweep+=step
    if abs(sweep)>math.pi:return None                      # <=180° bulges, as for engine arcs above
    return math.tan(sweep/4)


def _fit_run(points,tol):
    """[(x, y, bulge)] for an open run of sampled points (the last point is not emitted)."""
    out=[];i=0;n=len(points)
    while i<n-1:
        best_j,best_bulge=i+1,0.
        j=i+2
        while j<n:
            if _line_fits(points,i,j,tol):best_j,best_bulge=j,0.
            else:
                bulge=_arc_bulge(points,i,j,tol)
                if bulge is None:break
                best_j,best_bulge=j,bulge
            j+=1
        out.append((*points[i],best_bulge));i=best_j
    return out


def fit_arcs(vertices,tol=FIT_TOLERANCE):
    """Closed (x, y, bulge) vertex list with every run of straight samples refitted as lines/arcs."""
    if len(vertices)<4:return vertices
    out=[];run=[];count=len(vertices)
    for k in range(count):
        x,y,bulge=vertices[k]
        run.append((x,y))
        if bulge:                                          # an engine arc starts here: close the sampled run
            out.extend(_fit_run(run,tol))                  # emits up to (not including) this vertex
            out.append((x,y,bulge));run=[]
    if run:
        run.append(tuple(vertices[0][:2]))                 # the closing segment back to the first vertex
        out.extend(_fit_run(run,tol))
    return out


def write_dxf(part,path,result,*,bend_lines=True):
    """bend_lines=False leaves every bend line out (cut contours only for the workshop)."""
    import ezdxf
    doc=ezdxf.new('R2013');doc.units=4
    doc.header['$INSUNITS']=4;doc.header['$MEASUREMENT']=1
    for i,name in enumerate(LAYERS):doc.layers.new(name,dxfattribs={'color':7 if i<2 else 3+i%4})
    comparison=result.quality_metrics.get('export_development')=='comparison'
    model=doc.modelspace();_cut(model,part.geometry_2d.outer,'COMPENSATED_OUTER' if comparison else 'CUT_OUTER')
    for h in part.geometry_2d.holes:_cut(model,h,'COMPENSATED_INNER' if comparison else 'CUT_INNER')
    if comparison:
        nominal=part.nominal_part
        _cut(model,nominal.geometry_2d.outer,'NOMINAL_OUTER')
        for h in nominal.geometry_2d.holes:_cut(model,h,'NOMINAL_INNER')
        for line in (nominal.bending_lines if bend_lines else ()):model.add_line(line.start,line.end,dxfattribs={'layer':'NOMINAL_BEND'})
    # These are real fold locations. A signed bend direction is not yet part
    # of Line2D; putting all of them on BEND_UP would invent that direction.
    for layer,lines in (('CONSTRUCTION',part.construction_lines),('SEAM',part.seams),('BEND',part.bending_lines if bend_lines else ())):
        for line,anchor in zip(lines,guide_label_points(lines)):
            actual_layer=layer
            angles=part.forming_basis.get('angles_deg',()) if layer=='BEND' else ()
            if angles and line.id.startswith('B') and line.id[1:].isdigit():
                index=int(line.id[1:])-1
                if 0<=index<len(angles):actual_layer='BEND_UP' if angles[index]>0 else 'BEND_DOWN'
            model.add_line((*line.start,0),(*line.end,0),dxfattribs={'layer':actual_layer})
            if line.id and layer!='BEND':model.add_text(line.id,dxfattribs={'layer':'LABELS','height':2.}).dxf.insert=anchor
    for annotation in part.dimension_annotations:
        model.add_line((*annotation.start,0),(*annotation.end,0),dxfattribs={'layer':'DIMENSIONS'})
        model.add_text(f'{annotation.value:.6f} {annotation.unit}',dxfattribs={'layer':'DIMENSIONS','height':3.}).dxf.insert=annotation.text_position
    for text,point in part.labels:model.add_text(text,dxfattribs={'layer':'LABELS','height':4.}).dxf.insert=point
    y=part.metrics.bounds_mm[1]-20.
    model.add_text(f'Adet / Quantity: {part.quantity}',dxfattribs={'layer':'LABELS','height':3.}).dxf.insert=(part.metrics.bounds_mm[0],y)
    mode=result.quality_metrics.get('export_development','current')
    record=result.forming_report.get('parts',{}).get(part.id,{})
    title={'nominal':'Nominal / geometrik orta yüzey','compensated':'Telafili açınım','comparison':'Nominal / telafili karşılaştırma'}.get(mode)
    if title is None:title='Telafili açınım' if record.get('status')=='COMPENSATED' else 'Yaklaşık mesh açınımı' if record.get('status')=='MESH_OPTIMIZED' else 'Nominal / geometrik orta yüzey'
    y-=5.
    model.add_text(f'Açınım: {title}; mm; 1:1',dxfattribs={'layer':'LABELS','height':2.}).dxf.insert=(part.metrics.bounds_mm[0],y)
    if comparison:
        y-=5.
        model.add_text('KARŞILAŞTIRMA: İki kontur farklı katmanlardadır; CAM programı değildir.',
                       dxfattribs={'layer':'LABELS','height':2.}).dxf.insert=(part.metrics.bounds_mm[0],y)
    for warning in result.warnings:
        if warning.part_id not in (None,part.id):continue
        if warning.code in ('APPROXIMATION','MESH_APPROXIMATION','FORMING_SCOPE','FORMING_COMPENSATED','FORMING_NOT_EVALUATED'):
            y-=5.
            model.add_text(warning.message,dxfattribs={'layer':'LABELS','height':2.}).dxf.insert=(part.metrics.bounds_mm[0],y)
    doc.appids.new('GOKWORKS_UNFOLD')
    bend_entities=[e for e in model.query('LINE') if e.dxf.layer in ('BEND','BEND_UP','BEND_DOWN')]
    for entity,line in zip(bend_entities,part.bending_lines):
        direction={'BEND_UP':'up','BEND_DOWN':'down'}.get(entity.dxf.layer,'NOT_EVALUATED')
        entity.set_xdata('GOKWORKS_UNFOLD',[(1000,line.id),(1000,'direction='+direction),(1000,result.input_hash),(1071,result.revision)])
    for e in model.query('LWPOLYLINE CIRCLE'):
        e.set_xdata('GOKWORKS_UNFOLD',[(1000,result.input_hash),(1071,result.revision)])
    doc.saveas(path)
    check=ezdxf.readfile(path)
    if check.units!=4 or check.audit().errors:raise ValueError('DXF tekrar okuma/birim denetimi başarısız.')
    for entity in check.modelspace().query('LWPOLYLINE'):
        if entity.dxf.layer in ('CUT_OUTER','CUT_INNER','NOMINAL_OUTER','NOMINAL_INNER','COMPENSATED_OUTER','COMPENSATED_INNER') and not entity.closed:raise ValueError('Açık DXF kesim konturu.')
