"""Bearing life sketches: a schematic half section with the applied loads, and life per reliability.

The section is illustrative: ring and rolling-element proportions are not
catalogue dimensions. Only the entered loads and calculated values are labelled.
"""

from gui_qt.theme import COLORS
from . import rules


def number(value):
    """Readable Turkish number: thousands grouped with dots, small values with a decimal comma."""
    if abs(value) >= 1e12:
        return f'{value:.3g}'.replace('.', ',')
    if abs(value) >= 100:
        return f'{value:,.0f}'.replace(',', '.')
    return f'{value:.3g}'.replace('.', ',')


def _helpers(scene, c):
    def text(x, y, value, *, color=None, size=13, bold=False, anchor='center', tag='labels'):
        return scene.create_text(x, y, text=value, fill=color or c['text'], anchor=anchor, tags=tag,
                                 font=('Segoe UI', -size, 'bold') if bold else ('Segoe UI', -size))

    def arrow(x0, y0, x1, y1, color, tag):
        return scene.create_line(x0, y0, x1, y1, fill=color, width=2.6, arrow='last',
                                 arrowshape=(10, 12, 6), tags=tag)
    return text, arrow


def draw_loads(scene, result, appearance):
    """Half section of the bearing on its shaft with Fr / Fa, and P compared with C."""
    c = COLORS[appearance]
    scene.delete('all')
    scene.configure(background=c['canvas'])
    text, arrow = _helpers(scene, c)
    if result is None:
        text(325, 150, 'Geçerli değerler girildiğinde rulman ve yükler burada görünür.', color=c['muted'])
        return

    roller = rules.is_roller(result.kind)
    axis = 170
    # Shaft and centre line.
    scene.create_rectangle(52, axis-22, 306, axis+22, fill=c['input'], outline=c['border_strong'], width=1.2,
                           tags='shaft')
    scene.create_line(36, axis, 322, axis, fill=c['muted'], width=1, dash=(10, 4, 2, 4), tags='axis')
    text(60, axis-11, 'Mil', color=c['muted'], size=12, anchor='w')
    # Rings above and below the axis (mirrored), with the rolling element between them.
    for sign in (-1, 1):
        inner = sorted((axis+sign*22, axis+sign*48))
        outer = sorted((axis+sign*78, axis+sign*104))
        scene.create_rectangle(140, inner[0], 222, inner[1], fill=c['selected'], outline=c['accent'],
                               width=1.4, tags='inner_ring')
        scene.create_rectangle(140, outer[0], 222, outer[1], fill=c['selected'], outline=c['accent'],
                               width=1.4, tags='outer_ring')
        middle = axis+sign*63
        if roller:
            scene.create_rectangle(164, middle-15, 198, middle+15, fill=c['panel'], outline=c['text'],
                                   width=1.4, tags='rolling_element')
        else:
            scene.create_oval(166, middle-15, 196, middle+15, fill=c['panel'], outline=c['text'],
                              width=1.4, tags='rolling_element')
    text(232, axis-91, 'Dış bilezik', color=c['muted'], size=12, anchor='w')
    text(232, axis-35, 'İç bilezik', color=c['muted'], size=12, anchor='w')
    text(232, axis-63, 'Bilya' if not roller else 'Makara', color=c['muted'], size=12, anchor='w')

    # Applied loads: radial from above onto the outer ring, axial along the shaft.
    radial_color = c['accent'] if result.radial_n > 0 else c['muted']
    arrow(181, 18, 181, axis-108, radial_color, 'radial_load')
    text(194, 30, f'Fr = {number(result.radial_n)} N', color=radial_color, bold=True, anchor='w')
    axial_color = c['warning'] if result.axial_n > 0 else c['muted']
    arrow(372, axis, 310, axis, axial_color, 'axial_load')
    text(342, axis+20, f'Fa = {number(result.axial_n)} N', color=axial_color, bold=True)
    text(181, 290, f'{result.kind} rulman · şematik kesit, ölçekli değildir', color=c['muted'], size=12)

    # Equivalent load composition against the dynamic rating C.
    left, right = 412, 628
    text(left, 34, 'Eşdeğer dinamik yük', bold=True, anchor='w', size=14)
    text(left, 60, 'P = X·Fr + Y·Fa', anchor='w')
    radial_part, axial_part = result.x*result.radial_n, result.y*result.axial_n
    text(left, 84, f'= {number(radial_part)} + {number(axial_part)} = {number(result.equivalent_load_n)} N',
         anchor='w', color=c['muted'], size=12)
    scale = (right-left)/max(result.dynamic_rating_n, result.equivalent_load_n)
    top = 116
    scene.create_rectangle(left, top, left+result.dynamic_rating_n*scale, top+22, fill=c['grid'],
                           outline=c['border_strong'], width=1.2, tags='rating_bar')
    text(left, top+36, f'C = {number(result.dynamic_rating_n)} N (katalog)', anchor='w', size=12)
    top = 176
    end = left+radial_part*scale
    if radial_part > 0:
        scene.create_rectangle(left, top, end, top+22, fill=c['accent'], outline='', tags='load_bar')
    if axial_part > 0:
        scene.create_rectangle(end, top, end+axial_part*scale, top+22, fill=c['warning'], outline='',
                               tags='load_bar')
    scene.create_rectangle(left, top, left+result.equivalent_load_n*scale, top+22, outline=c['text'],
                           width=1, tags='load_bar')
    text(left, top+36, f'P = {number(result.equivalent_load_n)} N', anchor='w', size=12)
    for x, color, caption in ((left+120, c['accent'], 'X·Fr'), (left+172, c['warning'], 'Y·Fa')):
        scene.create_rectangle(x, top+30, x+10, top+40, fill=color, outline='', tags='legend')
        text(x+14, top+36, caption, anchor='w', size=12, color=c['muted'])
    ratio = result.dynamic_rating_n/result.equivalent_load_n
    text(left, 252, f'C / P = {number(ratio)}', anchor='w', bold=True, size=14)
    text(left, 276, f'Ömür (C/P) üssü {number(result.p)} ile artar.', anchor='w', color=c['muted'], size=12)


def draw_life(scene, result, appearance):
    """Life at each reliability level of the a1 table; the selected level is highlighted."""
    c = COLORS[appearance]
    scene.delete('all')
    scene.configure(background=c['canvas'])
    text, _ = _helpers(scene, c)
    if result is None:
        text(325, 150, 'Geçerli değerler girildiğinde ömür grafiği burada görünür.', color=c['muted'])
        return
    text(40, 24, 'Güvenilirliğe göre ömür · saat', bold=True, anchor='w', size=14)
    text(40, 46, 'Örneğin %90: aynı koşuldaki rulmanların %90\'ı bu süreye ulaşır (a1 × L₁₀h).',
         color=c['muted'], anchor='w', size=12)
    levels = tuple(rules.RELIABILITY.items())
    base, height, left, width = 250, 160, 60, 560
    scene.create_line(left-10, base, left+width, base, fill=c['border_strong'], width=1.2, tags='axis')
    slot = width/len(levels)
    for index, (percent, a1) in enumerate(levels):
        hours = a1*result.basic_hours
        x0 = left+index*slot+slot*.2
        x1 = x0+slot*.6
        top = base-height*a1
        selected = percent == result.reliability_percent
        scene.create_rectangle(x0, top, x1, base, fill=c['accent'] if selected else c['selected'],
                               outline=c['accent'], width=1.2, tags='selected_bar' if selected else 'bars')
        middle = (x0+x1)/2
        text(middle, top-12, number(hours), bold=selected, size=12,
             color=c['text'] if selected else c['muted'])
        text(middle, base+16, f'%{percent}', bold=selected, size=13)
        text(middle, base+34, f'a1 = {number(a1)}', color=c['muted'], size=11)
