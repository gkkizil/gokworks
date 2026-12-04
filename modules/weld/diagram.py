"""Fillet weld sketches: the weld in section and from above with its loads, and the verdict.

The section is illustrative: the drawn proportions are fixed, only the entered
and calculated values are labelled.
"""

from gui_qt.theme import COLORS


def number(value):
    """Readable Turkish number: thousands grouped with dots, small values with a decimal comma."""
    if abs(value) >= 1e12:
        return f'{value:.3g}'.replace('.', ',')
    if abs(value) >= 100:
        return f'{value:,.0f}'.replace(',', '.')
    return f'{value:.3g}'.replace('.', ',')


def force_text(result, force_n):
    """A force in the unit the user chose, e.g. '10 kN' or '1.020 kg'."""
    return f'{number(result.force(force_n))} {result.force_unit}'


def _helpers(scene, c):
    def text(x, y, value, *, color=None, size=13, bold=False, anchor='center', tag='labels', width=None):
        options = dict(text=value, fill=color or c['text'], anchor=anchor, tags=tag,
                       font=('Segoe UI', -size, 'bold') if bold else ('Segoe UI', -size))
        if width:
            options.update(width=width, justify='left')
        return scene.create_text(x, y, **options)

    def arrow(x0, y0, x1, y1, color, tag, width=2.6):
        return scene.create_line(x0, y0, x1, y1, fill=color, width=width, arrow='last',
                                 arrowshape=(10, 12, 6), tags=tag)

    def dimension(x0, x1, y, caption):
        scene.create_line(x0, y, x1, y, fill=c['muted'], width=1, arrow='both', arrowshape=(6, 7, 3),
                          tags='dimensions')
        for x in (x0, x1):
            scene.create_line(x, y-7, x, y+7, fill=c['muted'], width=1, tags='dimensions')
        text((x0+x1)/2, y+14, caption, color=c['muted'], size=12)
    return text, arrow, dimension


def verdict_color(c, ratio):
    return c['danger'] if ratio > 1 else c['warning'] if ratio > .9 else c['success']


def remedy(result):
    """What to change so the weld passes, in shop-floor words."""
    longer = f'her dikişi en az {number(result.required_length_mm)} mm yapın'
    if result.throat_fits:
        return (f'boğazı a = {number(result.required_throat_mm)} mm '
                f'(bacak z ≈ {number(result.required_throat_mm*2**.5)} mm) yapın ya da {longer}.')
    return (f'{number(result.thin_plate_mm)} mm levhaya en fazla a = {number(result.maximum_throat_mm)} mm '
            f'kaynak sığar; {longer} ya da dikiş sayısını artırın.')


def draw_weld(scene, result, appearance):
    """Section through a T-joint with the fillet's leg z and throat a, and the weld from above with F∥ / F⊥."""
    c = COLORS[appearance]
    scene.delete('all')
    scene.configure(background=c['canvas'])
    text, arrow, dimension = _helpers(scene, c)
    if result is None:
        text(325, 150, 'Geçerli değerler girildiğinde kaynak ve yükler burada görünür.', color=c['muted'])
        return

    # Section: the standing plate on the base plate with the fillet in the corner.
    text(40, 22, 'Kesit', bold=True, anchor='w', size=14)
    scene.create_rectangle(30, 210, 300, 240, fill=c['input'], outline=c['border_strong'], width=1.2,
                           tags='plates')
    scene.create_rectangle(140, 60, 172, 210, fill=c['input'], outline=c['border_strong'], width=1.2,
                           tags='plates')
    sides = (1, -1) if result.count > 1 else (1,)
    for sign in sides:
        root = 172 if sign > 0 else 140
        scene.create_polygon(root, 210, root+sign*64, 210, root, 146, fill=c['selected'], outline=c['accent'],
                             width=1.6, tags='weld_section')
    # Throat: from the root perpendicular to the weld face (45°, to the face's midpoint).
    scene.create_line(172, 210, 204, 178, fill=c['accent'], width=2.2, tags='throat')
    text(210, 168, f'a = {number(result.throat_mm)} mm', color=c['accent'], bold=True, anchor='sw')
    dimension(172, 236, 256, f'z = {number(result.leg_mm)} mm')
    text(130, 72, f't = {number(result.thin_plate_mm)} mm', color=c['muted'], size=12, anchor='e')
    text(40, 44, f'{result.process} · ISO 4063 {result.process_code}', color=c['muted'], size=12, anchor='w',
         tag=('labels', 'process'))
    welds = f'{result.count} dikiş · ' if result.count > 1 else ''
    text(30, 286, f'{welds}şematik kesit, ölçekli değildir', color=c['muted'], size=12, anchor='w')

    # From above: the weld bead with its length and the two load directions.
    left, right, middle = 380, 600, 172
    text(left, 22, 'Üstten görünüş', bold=True, anchor='w', size=14)
    scene.create_rectangle(left-20, middle-44, right+20, middle+44, fill=c['input'], outline=c['border_strong'],
                           width=1.2, tags='plates')
    scene.create_rectangle(left, middle-7, right, middle+7, fill=c['selected'], outline=c['accent'],
                           width=1.6, tags='weld_bead')
    for x in range(left+10, right, 14):
        scene.create_arc(x-8, middle-6, x+8, middle+6, start=-60, extent=120, outline=c['accent'], width=1,
                         tags='weld_bead')
    dimension(left, right, middle+62, f'L = {number(result.length_mm)} mm'
              + (f' · {result.count} dikiş, toplam {number(result.total_length_mm)} mm' if result.count > 1 else ''))
    across = c['warning'] if result.across_n else c['muted']
    arrow(left+40, 40, left+40, middle-10, across, 'across_load')
    text(left+52, 46, f'F⊥ = {force_text(result, result.across_n)}', color=across, bold=True, anchor='w')
    text(left+52, 66, 'dikişe dik', color=c['muted'], size=12, anchor='w')
    along = c['accent'] if result.along_n else c['muted']
    arrow(left+80, middle-24, left+180, middle-24, along, 'along_load')
    text(left+186, middle-24, f'F∥ = {force_text(result, result.along_n)}', color=along, bold=True, anchor='w')
    text(left+80, middle-60, 'dikiş boyunca', color=c['muted'], size=12, anchor='w')


def draw_verdict(scene, result, appearance):
    """Use of the weld's capacity by both methods against the 100 % limit, in plain words."""
    c = COLORS[appearance]
    scene.delete('all')
    scene.configure(background=c['canvas'])
    text, _, _ = _helpers(scene, c)
    if result is None:
        text(325, 150, 'Geçerli değerler girildiğinde sonuç burada görünür.', color=c['muted'])
        return
    text(40, 24, 'Dikişin gücü ne kadar kullanılıyor?', bold=True, anchor='w', size=14)
    left, right = 220, 600
    top_ratio = max(1.25, result.directional_ratio, result.simplified_ratio)*1.05
    scale = (right-left)/top_ratio
    rows = (('Ayrıntılı yöntem', result.directional_ratio, 'directional_bar'),
            ('Basit yöntem', result.simplified_ratio, 'simplified_bar'))
    for index, (caption, ratio, tag) in enumerate(rows):
        y = 64+index*46
        text(40, y+11, caption, anchor='w', bold=index == 0)
        scene.create_rectangle(left, y, right, y+22, fill=c['grid'], outline='', tags='bar_track')
        if ratio > 0:
            scene.create_rectangle(left, y, left+ratio*scale, y+22, fill=verdict_color(c, ratio), outline='',
                                   tags=tag)
        text(min(left+ratio*scale, right)+(-6 if ratio*scale > right-left-60 else 6), y+11,
             f'%{number(ratio*100)}', anchor='e' if ratio*scale > right-left-60 else 'w', bold=True, size=12,
             color=c['on_accent'] if ratio*scale > right-left-60 else c['text'])
    limit = left+scale
    scene.create_line(limit, 54, limit, 142, fill=c['text'], width=1.6, dash=(5, 3), tags='limit')
    text(limit, 154, 'Sınır %100', color=c['muted'], size=12)

    color = verdict_color(c, result.directional_ratio)
    if not result.total_force_n:
        lines = ('Kuvvet girilmedi: dikiş yüksüz.',)
    elif result.ok:
        lines = (f'Dikiş YETERLİ. Bu dikiş aynı yönde yaklaşık {force_text(result, result.capacity_n)} taşır; '
                 f'uygulanan yük {force_text(result, result.total_force_n)}.',
                 f'Dikişin gücünün %{number(result.directional_ratio*100)} kadarı kullanılıyor, '
                 f'%{number(max(0, 100-result.directional_ratio*100))} pay kalıyor.')
    else:
        lines = (f'Dikiş YETERSİZ. Bu dikiş yaklaşık {force_text(result, result.capacity_n)} taşır; '
                 f'uygulanan yük {force_text(result, result.total_force_n)}.', 'Çözüm: '+remedy(result))
    text(40, 176, lines[0], color=color, bold=True, anchor='nw', width=570, tag='verdict')
    for index, line in enumerate(lines[1:]):
        text(40, 216+index*26, line, anchor='nw', width=570, tag='verdict')
    text(40, 292, 'Ayrıntılı yöntem kararı verir; basit yöntem daha temkinlidir.', color=c['muted'], size=12,
         anchor='w')
