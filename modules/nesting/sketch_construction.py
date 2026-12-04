"""Drafting commands for the existing exact line, arc and circle primitives."""

from dataclasses import dataclass
from math import acos, atan2, cos, degrees, hypot, isfinite, pi, radians, sin, sqrt, tan

from .sketch import (EPS, Arc, Circle, Line, arc_through, distance, ellipse, endpoints, ellipse_param, fillet, line_projection,
                     on_curve, rectangle, spline_through)
from .sketch_snap import intersections


@dataclass(frozen=True)
class Method:
    title: str
    steps: tuple[str, ...]


METHODS = {
    # LibreCAD 2.2.1 line tools: l, aline, lh, lv, bi, lt, or/lo.
    'line': {
        'chain': Method('İki nokta (zincir)', (
            'Başlangıç noktasını belirtin.',
            'Sonraki noktayı tıklayın, uzunluk girin veya C ile kapatın.',
        )),
        'angle': Method('Açılı', (
            'Açıyı ayarlayın ve başlangıç noktasını belirtin.',
            'Uzunluğu yazın veya bitişi tıklayın.',
        )),
        'horizontal': Method('Yatay', (
            'Başlangıç noktasını belirtin.',
            'Uzunluğu yazın veya bitişi tıklayın.',
        )),
        'vertical': Method('Dikey', (
            'Başlangıç noktasını belirtin.',
            'Uzunluğu yazın veya bitişi tıklayın.',
        )),
        'orthogonal': Method('Çizgiye dik', (
            'Dik çizilecek çizgiyi seçin.',
            'Dik çizginin başlayacağı noktayı belirtin.',
        )),
        'construction': Method('Yardımcı çizgi (sonsuz, kesilmez)', (
            'Yardımcı çizginin geçtiği ilk noktayı belirtin.',
            'Yönü veren ikinci noktayı belirtin; çizgi yakalanır ama kesime girmez.',
        )),
        'relative': Method('Çizgiye göre açılı', (
            'Temel çizgiyi seçin; açı ve uzunluğu alanlara yazın.',
            'Çizginin temel çizgi üzerindeki başlangıç yerini tıklayın.',
        )),
        'bisector': Method('Açıortay', (
            'Uzunluğu ve sayıyı ayarlayın. Birinci çizginin açı içindeki tarafını seçin.',
            'İkinci çizginin açı içindeki tarafını seçin.',
        )),
        'tangent_point': Method('Noktadan daireye teğet', (
            'Teğetin başlayacağı noktayı belirtin.',
            'Yay veya daireyi teğetin değeceği taraftan tıklayın.',
        )),
        'orth_tangent': Method('Çizgiye dik, daireye teğet', (
            'Teğetin dik olacağı çizgiyi seçin.',
            'Yay veya daireyi teğetin değeceği taraftan tıklayın.',
        )),
        # LibreCAD 2.2.1.6 p2l and fh.
        'point_to_line': Method('Noktadan çizgiye (açılı)', (
            'Çizginin başlangıç noktasını belirtin.',
            'Hedef çizgiyi seçin; çizgi ona açıyla uzanır.',
        )),
        'freehand': Method('Serbest çizim', (
            'Başlangıcı tıklayın; imleç izi çizgi olur.',
            'Bitirmek için yeniden tıklayın.',
        )),
        'tangent_circles': Method('İki daireye teğet', (
            'Birinci daire veya yayı teğetin değeceği yerden tıklayın.',
            'İkinci daire veya yayı tıklayın; dış veya çapraz teğet tıklanan yerlere en yakın olandır.',
        )),
        'polyline': Method('Çoklu çizgi (çizgi ve teğet yay)', (
            'Başlangıç noktasını belirtin.',
            'Sonraki noktayı tıklayın; "Yay" işaretliyse parça öncekine teğet yay olur. C kapatır.',
        )),
    },
    'circle': {
        'center_point': Method('Merkez ve çevre', (
            'Dairenin merkezini belirtin.',
            'Çevreyi tıklayın veya yarıçapı yazın. Çap için D yazın.',
        )),
        'center_diameter': Method('Merkez ve çap', (
            'Dairenin merkezini belirtin.',
            'Çapı yazın veya çevrede bir nokta belirtin.',
        )),
        'fixed_radius': Method('Merkez ve sabit yarıçap', (
            'Radyüsü ayarlayın ve dairenin merkezini belirtin.',
        )),
        'diameter_points': Method('Çap üzerinden 2 nokta', (
            'Çapın ilk ucunu belirtin.',
            'Çapın karşı ucunu belirtin.',
        )),
        'through_points': Method('Çevreden 3 nokta', (
            'Çevrede ilk noktayı belirtin.',
            'Çevrede ikinci noktayı belirtin.',
            'Çevrede üçüncü noktayı belirtin.',
        )),
        'tangent': Method('Teğet, teğet, yarıçap', (
            'Radyüsü ayarlayın. İlk teğet nesneyi seçin.',
            'İkinci teğet nesneyi seçin.',
        )),
        'two_points_radius': Method('2 nokta ve yarıçap', (
            'Radyüsü ayarlayın. Çevrede ilk noktayı belirtin.',
            'Çevrede ikinci noktayı belirtin.',
            'Merkezin hangi tarafta olacağını tıklayın.',
        )),
        'tangent_two_points': Method('Teğet ve 2 nokta', (
            'Dairenin değeceği çizgi, yay veya daireyi değeceği yerden tıklayın.',
            'Dairenin geçeceği ilk noktayı belirtin.',
            'Dairenin geçeceği ikinci noktayı belirtin.',
        )),
        'tangent_two_point': Method('İki teğet ve nokta', (
            'Birinci teğet öğeyi değeceği yerden tıklayın.',
            'İkinci teğet öğeyi değeceği yerden tıklayın.',
            'Dairenin geçeceği noktayı belirtin.',
        )),
        'tangent_three': Method('Üç öğeye teğet', (
            'Birinci teğet öğeyi değeceği yerden tıklayın.',
            'İkinci teğet öğeyi tıklayın.',
            'Üçüncü teğet öğeyi tıklayın; tıklanan yerlere en yakın çözüm çizilir.',
        )),
        'by_arc': Method('Yaydan daire', (
            'Tam daireye çevrilecek yayı tıklayın.',
        )),
    },
    'arc': {
        'through_points': Method('3 nokta', (
            'Yayın başlangıcını belirtin.',
            'Yayın üzerinden geçeceği noktayı belirtin.',
            'Yayın bitişini belirtin.',
        )),
        'center_ccw': Method('Merkez, başlangıç, bitiş', (
            'Yayın merkezini belirtin.',
            'Başlangıçla yarıçapı belirtin.',
            'Bitiş yönünü tıklayın veya açıyı yazın.',
        )),
        'center_cw': Method('Merkez, başlangıç, bitiş (saat yönü)', (
            'Yayın merkezini belirtin.',
            'Başlangıçla yarıçapı belirtin.',
            'Bitiş yönünü tıklayın veya açıyı yazın.',
        )),
        'tangential': Method('Teğet yay (uçtan devam)', (
            'Yayın teğet devam edeceği çizgi veya yayı ucuna yakın tıklayın.',
            'Yayın bitiş noktasını belirtin.',
        )),
    },
    # LibreCAD 2.2.1 ellipse (ea / ei) and spline (spl / stp) tools.
    'curve': {
        'ellipse_axes': Method('Elips (merkez, iki eksen)', (
            'Elipsin merkezini belirtin.',
            'Ana eksenin ucunu belirtin.',
            'İkinci eksenin uzunluğunu veren noktayı belirtin.',
        )),
        'ellipse_arc': Method('Eliptik yay', (
            'Elipsin merkezini belirtin.',
            'Ana eksenin ucunu belirtin.',
            'İkinci eksenin uzunluğunu veren noktayı belirtin.',
            'Yayın başlangıç yönünü tıklayın.',
            'Yayın bitiş yönünü tıklayın (saat yönünün tersine).',
        )),
        'ellipse_foci': Method('Elips (iki odak ve nokta)', (
            'Birinci odağı belirtin.',
            'İkinci odağı belirtin.',
            'Elipsin üzerinden geçeceği noktayı belirtin.',
        )),
        'ellipse_center3': Method('Elips (merkez ve 3 nokta)', (
            'Elipsin merkezini belirtin.',
            'Elips üzerinde ilk noktayı belirtin.',
            'Elips üzerinde ikinci noktayı belirtin.',
            'Elips üzerinde üçüncü noktayı belirtin.',
        )),
        'ellipse_points4': Method('Elips (4 nokta, eksenler X/Y)', (
            'Elips üzerinde ilk noktayı belirtin.',
            'İkinci noktayı belirtin.',
            'Üçüncü noktayı belirtin.',
            'Dördüncü noktayı belirtin.',
        )),
        'ellipse_lines': Method('Dört çizgiye teğet elips', (
            'Birinci çizgiyi seçin (dörtgenin bir kenarı).',
            'İkinci çizgiyi seçin.',
            'Üçüncü çizgiyi seçin.',
            'Dördüncü çizgiyi seçin; dört kenara teğet elips çizilir (LibreCAD yapısı).',
        )),
        'ellipse_box': Method('Kutuya oturan elips', (
            'Kutunun ilk köşesini belirtin.',
            'Karşı köşeyi tıklayın veya @en,boy girin.',
        )),
        'spline_points': Method('Noktalardan geçen spline', (
            "Spline'ın ilk noktasını belirtin.",
            'Sonraki noktayı tıklayın; Enter bitirir, ilk noktaya tıklamak kapatır.',
        )),
        'spline_control': Method('Kontrol noktalı spline', (
            'İlk kontrol noktasını belirtin.',
            'Sonraki kontrol noktasını tıklayın; en az dört nokta, Enter bitirir.',
        )),
        # LibreCAD 2.2.1.6 parabolas: pl4 and plfd (kept as exact quadratic splines).
        'parabola4': Method('Parabol (4 nokta)', (
            'Parabolün ilk noktasını belirtin.',
            'İkinci noktayı belirtin.',
            'Üçüncü noktayı belirtin.',
            'Dördüncü noktayı belirtin (noktalar dışbükey dörtgen olmalı).',
            'İki parabol var: eksenine yakın bir yeri tıklayarak birini seçin.',
        )),
        'parabola_focus': Method('Parabol (odak ve doğrultman)', (
            'Odak noktasını belirtin.',
            'Doğrultman çizgisini seçin.',
            'Parabol yayının başlangıç noktasını belirtin.',
            'Bitiş noktasını belirtin.',
        )),
    },
    'rectangle': {
        'corners': Method('Karşılıklı köşeler', (
            'İlk köşeyi belirtin.',
            'Karşı köşeyi tıklayın veya @en,boy girin.',
        )),
        'rotated': Method('Döndürülmüş, 3 nokta', (
            'İlk köşeyi belirtin.',
            'İlk kenarın bitişini belirtin.',
            'Yüksekliği ve tarafı belirlemek için bir nokta seçin.',
        )),
        # LibreCAD 2.2.1.6 Rectangle 1 point (re1).
        'one_point': Method('Tek noktadan ölçülü', (
            'Genişlik, yükseklik, köşe ve tutamağı ayarlayın; yerleştirme noktasını belirtin.',
        )),
    },
    # LibreCAD 2.2.1 Polygon (Cen, Cor) pp, Polygon (Cen, Tan) pv, Polygon (Cor, Cor) p2.
    'polygon': {
        'center_corner': Method('Merkez ve köşe', (
            'Kenar sayısını ayarlayın ve çokgenin merkezini belirtin.',
            'Bir köşeyi belirtin.',
        )),
        'center_side': Method('Merkez ve kenar ortası', (
            'Kenar sayısını ayarlayın ve çokgenin merkezini belirtin.',
            'Bir kenarın ortasını belirtin.',
        )),
        'two_corners': Method('İki komşu köşe', (
            'Kenar sayısını ayarlayın ve ilk köşeyi belirtin.',
            'Saat yönünün tersindeki komşu köşeyi belirtin.',
        )),
        # LibreCAD 2.2.1.6 Star (st).
        'star': Method('Yıldız', (
            'Kol sayısını ayarlayın ve yıldızın merkezini belirtin.',
            'Bir kolun ucunu (dış nokta) belirtin.',
            'İç köşenin uzaklığını (iç nokta) belirtin.',
        )),
    },
    'fillet': {
        'two_lines': Method('İki öğe (çizgi, yay, daire)', (
            'Radyüsü ayarlayın. Birinci öğenin korunacak tarafını seçin.',
            'İkinci öğenin korunacak tarafını seçin.',
        )),
        'shared_corner': Method('Ortak köşe', (
            'Radyüsü ayarlayın ve ortak köşeyi seçin.',
        )),
        'bevel': Method('Pah (iki çizgi)', (
            'Pah uzunluklarını ayarlayın. Birinci çizginin korunacak tarafını seçin.',
            'İkinci çizginin korunacak tarafını seçin.',
        )),
    },
    # LibreCAD 2.2.1 Trim / Trim Two / Lengthen; Extend to a boundary is a GOKWORKS addition.
    'trim': {
        'single': Method('Sınıra göre kırp', (
            'Sınır öğesini seçin.',
            'Kırpılacak öğenin kalacak tarafını tıklayın. Esc sınırı bırakır.',
        )),
        'both': Method('İki öğeyi birbirine kırp', (
            'Birinci öğenin kalacak tarafını tıklayın.',
            'İkinci öğenin kalacak tarafını tıklayın.',
        )),
        # LibreCAD 2.2.1.6 Line join (lj): per-line edge mode, collinear lines become one.
        'join': Method('Çizgileri birleştir', (
            'Birinci çizgiyi korunacak tarafından seçin.',
            'İkinci çizgiyi korunacak tarafından seçin; iki çizgi kesişimde buluşur.',
        )),
    },
    'extend': {
        'boundary': Method('Sınıra kadar uzat', (
            'Sınır öğesini seçin.',
            'Uzatılacak öğeyi değişecek ucuna yakın tıklayın. Esc sınırı bırakır.',
        )),
        'amount': Method('Mesafe kadar uzat / kısalt', (
            'Mesafeyi yazın (eksi kısaltır) ve öğeyi değişecek ucuna yakın tıklayın.',
        )),
        'total': Method('Toplam uzunluğa getir', (
            'Toplam uzunluğu yazın ve öğeyi değişecek ucuna yakın tıklayın.',
        )),
    },
    # LibreCAD 2.2.1 Move/Copy, Rotate, Scale, Mirror and Stretch. The entities come from the
    # selection made before the tool or are clicked first and confirmed with Enter.
    'transform': {
        'move': Method('Taşı / kopyala', (
            'Taban noktasını belirtin.',
            'Hedef noktayı belirtin veya @X,Y girin.',
        )),
        'rotate': Method('Döndür', (
            'Döndürme merkezini belirtin.',
            'Açıyı yazın (ör. 90 veya A 22,5) ya da referans noktasını belirtin.',
            'Hedef yönü belirtin.',
        )),
        'move_rotate': Method('Taşı ve döndür', (
            'Taban noktasını belirtin; açıyı alana veya A 30 diye yazın.',
            'Hedef noktayı belirtin veya @X,Y girin; öğeler hedefte açı kadar döner.',
        )),
        'rotate_two': Method('İki merkezli döndür', (
            'Birinci döndürme merkezini belirtin; açıları alanlara veya "30 15" diye yazın.',
            'İkinci döndürme merkezini belirtin; öğeler önce birinci, sonra ikinci merkez çevresinde döner.',
        )),
        'scale': Method('Ölçekle', (
            'Ölçek merkezini belirtin.',
            'Çarpanı yazın (ör. 2, F 1,5 ya da X ve Y ayrı: F 2;0,5) veya referans noktasını belirtin.',
            'Hedef noktayı belirtin.',
        )),
        'mirror': Method('Aynala', (
            'Ayna ekseninin ilk noktasını belirtin.',
            'Ayna ekseninin ikinci noktasını belirtin.',
        )),
        'stretch': Method('Gerdir', (
            'Gerdirme penceresinin ilk köşesini belirtin.',
            'Pencerenin karşı köşesini belirtin.',
            'Taban noktasını belirtin.',
            'Hedef noktayı belirtin veya @X,Y girin.',
        )),
        # LibreCAD 2.2.1.6 Duplicate (dup): a click copies the entity by ΔX, ΔY at once.
        'duplicate': Method('Çoğalt', (
            'ΔX ve ΔY ayarlayın; çoğaltılacak öğeyi tıklayın (seçim varken DUP hepsini çoğaltır).',
        )),
    },
    'offset': {
        'side': Method('Mesafe ve taraf', (
            'Mesafeyi yazın ve öğeyi ötelenecek tarafından tıklayın.',
        )),
        'through': Method('Noktadan geçen', (
            'Ötelenecek öğeyi seçin.',
            'Kopyanın geçeceği noktayı belirtin.',
        )),
        'chain': Method('Konturu ötele (çoklu çizgi)', (
            'Mesafeyi yazın ve zincirdeki bir parçayı ötelenecek tarafından tıklayın.',
        )),
    },
    # LibreCAD 2.2.1 dimensions da / dh / dv / dr / dd and text tx / mt. They are not cut.
    'dimension': {
        'aligned': Method('Hizalı', (
            'Ölçünün ilk noktasını belirtin.',
            'İkinci noktayı belirtin.',
            'Ölçü çizgisinin yerini belirtin.',
        )),
        'horizontal': Method('Yatay', (
            'Ölçünün ilk noktasını belirtin.',
            'İkinci noktayı belirtin.',
            'Ölçü çizgisinin yerini belirtin.',
        )),
        'vertical': Method('Dikey', (
            'Ölçünün ilk noktasını belirtin.',
            'İkinci noktayı belirtin.',
            'Ölçü çizgisinin yerini belirtin.',
        )),
        'radius': Method('Yarıçap', (
            'Yay veya daireyi ölçünün duracağı yerden tıklayın.',
        )),
        'diameter': Method('Çap', (
            'Yay veya daireyi ölçünün duracağı yerden tıklayın.',
        )),
        'angular': Method('Açı', (
            'Birinci çizgiyi tıklayın.',
            'İkinci çizgiyi tıklayın.',
            'Ölçü yayının yerini belirtin; yayın bulunduğu bölgedeki açı ölçülür.',
        )),
    },
    'text': {
        'place': Method('Yazı ekle', (
            'Yazıyı alana veya komut satırına yazın, gerekirse açıyı ayarlayın ve yerini tıklayın.',
        )),
        'leader': Method('Kılavuz (ok ve yazı)', (
            'Yazıyı alana yazın ve okun ucunu tıklayın.',
            'Kırılma noktasını tıklayın.',
            'Sonraki noktayı tıklayın veya Enter ile bitirin.',
        )),
        'hatch': Method('Tarama', (
            'Açı ve aralığı ayarlayın; taranacak kapalı bölgenin içine tıklayın (delikler boş kalır).',
        )),
        'erase': Method('Ölçü veya yazıyı sil', (
            'Silinecek ölçüyü veya yazıyı tıklayın.',
        )),
        # LibreCAD 2.2.1.6 Explode text into letters (xt).
        'explode': Method('Yazıyı harflere ayır', (
            'Harflerine ayrılacak yazıyı tıklayın.',
        )),
    },
    'info': {
        'distance': Method('İki nokta arası mesafe', (
            'İlk noktayı tıklayın.',
            'İkinci noktayı tıklayın; mesafe, ΔX, ΔY ve açı gösterilir.',
        )),
        'point_entity': Method('Nokta ile öğe arası mesafe', (
            'Çizgi, yay, daire veya eğriyi tıklayın.',
            'Noktayı tıklayın veya X,Y girin; en kısa mesafe ve en yakın nokta gösterilir.',
        )),
        'length': Method('Öğe uzunluğu', (
            'Ölçülecek çizgi, yay veya daireyi tıklayın.',
        )),
        'angle': Method('İki çizgi arası açı', (
            'Birinci çizgiyi tıklayın.',
            'İkinci çizgiyi tıklayın.',
        )),
        'area': Method('Çokgen alanı', (
            'Alanın ilk köşesini tıklayın.',
            'Sonraki köşeyi tıklayın.',
            'Sonraki köşeyi tıklayın; Enter veya ilk köşe alanı hesaplar.',
        )),
    },
    'point': {
        'single': Method('Nokta', (
            'Noktanın yerini tıklayın veya X,Y girin. Nokta kesime girmez.',
        )),
        # LibreCAD 2.2.1.6 lpoints and cx: marks and helper lines, never cut.
        'line_points': Method('Çizgi üstünde noktalar', (
            'İlk noktayı belirtin.',
            'İkinci noktayı belirtin; aradaki noktalar eşit aralıkla konur.',
        )),
        'cross': Method('Merkez artısı', (
            'Daire, yay veya elips seçin; merkez çizgileri yardımcı katmana çizilir.',
        )),
    },
    # LibreCAD Block list: create a block from the selection, insert it (exploded).
    'block': {
        'create': Method('Blok oluştur', (
            'Blok adını yazın ve seçili öğelerin taban noktasını belirtin.',
        )),
        'insert': Method('Blok ekle', (
            'Bloğu ve açıyı seçin; yerleştirme noktasını belirtin (Esc bitirir).',
        )),
        'edit': Method('Blok düzenle', (
            'Bloğu seçin; seçili öğeler ve taban noktası tanımı değiştirir, bütün ekleri güncellenir.',
        )),
    },
    'divide': {
        'point': Method('Noktadan böl / düğüm ekle', (
            'Bölünecek çizgi veya yayı bölme noktasından tıklayın.',
        )),
        # LibreCAD polyline editing on chains of lines and arcs: pd, pr, pt.
        'node_delete': Method('Düğüm sil', (
            'Silinecek düğümü (iki parçanın birleştiği ucu) tıklayın.',
        )),
        'node_between': Method('İki düğüm arasını sil', (
            'İlk düğümü tıklayın.',
            'İkinci düğümü tıklayın; aradaki parçalar tek doğruya döner.',
        )),
        'segments': Method('Parçaları kırp', (
            'Zincirdeki ilk çizgi parçasını seçin.',
            'İkinci çizgi parçasını seçin; kesişimde birleşir, aradakiler silinir.',
        )),
        # LibreCAD 2.2.1.6 Break/Divide (bd, gl) and Slice/Divide (sll, slc).
        'break': Method('Kesişimlerden kır / boşluk', (
            'Çizgi, yay veya dairenin kesişimler arasındaki parçasını tıklayın.',
        )),
        'slice': Method('Çizgi veya yayı eşit dilimle (SLL)', (
            'Çizgi veya yay seçin; çentikler yardımcı katmana çizilir.',
        )),
        'slice_circle': Method('Daireyi eşit dilimle (SLC)', (
            'Daire seçin; çentikler başlangıç açısından eşit aralıkla yardımcı katmana çizilir.',
        )),
    },
}


def scalar(text):
    value = float(text.strip().replace(',','.'))
    if not isfinite(value):
        raise ValueError('Sonlu bir sayı girin.')
    return value


def coordinate(text, reference):
    """Read absolute/relative Cartesian and polar coordinates in millimetres."""
    text = text.strip()
    relative = text.startswith('@')
    if relative or text.startswith('#'):
        text = text[1:].strip()
    polar = '<' in text
    if polar:
        fields = text.split('<')
    elif ';' in text:
        fields = text.split(';')
    elif len(text.split()) == 2:
        fields = text.split()
        if fields[0].endswith(','):
            fields[0] = fields[0][:-1]
    else:
        fields = text.split(',')
    if len(fields) != 2:
        raise ValueError('Koordinatı X,Y, @X,Y veya @mesafe<açı biçiminde girin.')
    try:
        x,y = map(scalar,fields)
    except ValueError as error:
        raise ValueError('Koordinat değerlerini sayı olarak girin.') from error
    if polar:
        angle = radians(y%360)
        x,y = x*cos(angle),x*sin(angle)
    if relative:
        x,y = x+reference[0],y+reference[1]
    if max(abs(x),abs(y)) > 100000:
        raise ValueError('Koordinatlar ±100.000 mm aralığında olmalı.')
    return x,y


def position(center, radius, angle):
    direction = radians(angle%360)
    return center[0]+radius*cos(direction),center[1]+radius*sin(direction)


def circle_with_radius(center, radius):
    if not EPS < radius <= 100000.:
        raise ValueError('Daire için 0 ile 100.000 mm arasında pozitif bir yarıçap belirtin.')
    return Circle(center,radius)


def centered_arc(center, start, end, clockwise=False):
    radius = distance(center,start)
    if radius <= EPS or distance(center,end) <= EPS:
        raise ValueError('Başlangıç ve bitiş yönleri merkezden farklı olmalı.')
    a = degrees(atan2(start[1]-center[1],start[0]-center[0]))%360
    b = degrees(atan2(end[1]-center[1],end[0]-center[0]))%360
    sweep = (b-a)%360
    if min(sweep,360-sweep) <= 1e-8:
        raise ValueError('Yayın başlangıç ve bitiş yönleri farklı olmalı.')
    if clockwise:
        sweep -= 360
    return Arc(start,position(center,radius,b),center,radius,a,sweep)


def angled_line(start, point, angle):
    """Line from ``start`` along ``angle`` (degrees) to the projection of ``point``."""
    ux, uy = cos(radians(angle)), sin(radians(angle))
    reach = (point[0]-start[0])*ux+(point[1]-start[1])*uy
    if abs(reach) <= EPS:
        raise ValueError('Bitişi çizginin yönünde seçin veya uzunluğu yazın.')
    return Line(start, (start[0]+reach*ux, start[1]+reach*uy))


def orthogonal_line(base, point):
    """From ``point`` to its perpendicular foot on the (infinite) line ``base``."""
    foot = line_projection(Line(base.start, base.end), point, clamp=False)
    if foot is None:                                     # beyond the ends: use the support line
        dx, dy = base.end[0]-base.start[0], base.end[1]-base.start[1]
        t = ((point[0]-base.start[0])*dx+(point[1]-base.start[1])*dy)/(dx*dx+dy*dy)
        foot = base.start[0]+t*dx, base.start[1]+t*dy
    if distance(foot, point) <= EPS:
        raise ValueError('Nokta çizginin üzerinde; dik çizgi için çizgi dışında bir nokta seçin.')
    return Line(point, foot)


def relative_line(base, point, angle, length):
    """LibreCAD ``lr``: from the foot of ``point`` on ``base``, ``angle`` degrees from the base direction."""
    dx, dy = base.end[0]-base.start[0], base.end[1]-base.start[1]
    t = ((point[0]-base.start[0])*dx+(point[1]-base.start[1])*dy)/(dx*dx+dy*dy)
    foot = base.start[0]+t*dx, base.start[1]+t*dy
    if not length > EPS:
        raise ValueError('Çizgi uzunluğu sıfırdan büyük olmalı.')
    direction = atan2(dy, dx)+radians(angle)
    return Line(foot, (foot[0]+length*cos(direction), foot[1]+length*sin(direction)))


def bisector_line(first, first_pick, second, second_pick, length):
    from .sketch_transform import _kept_end, corner_of
    if not length > 0:
        raise ValueError('Açıortay uzunluğu sıfırdan büyük olmalı.')
    corner = corner_of(first, second)
    units = []
    for line, pick in ((first, first_pick), (second, second_pick)):
        far = _kept_end(line, pick, corner)
        size = distance(corner, far)
        if size <= EPS:
            raise ValueError('Seçilen taraf köşeden farklı olmalı.')
        units.append(((far[0]-corner[0])/size, (far[1]-corner[1])/size))
    bx, by = units[0][0]+units[1][0], units[0][1]+units[1][1]
    size = hypot(bx, by)
    if size <= EPS:
        raise ValueError('Seçilen taraflar zıt yönde; açıortay tanımsız.')
    return Line(corner, (corner[0]+bx/size*length, corner[1]+by/size*length))


def bisector_lines(first, first_pick, second, second_pick, length, number=1):
    """LibreCAD açıortay "Number": ``number`` lines dividing the picked angle into number+1 equal parts."""
    if not isinstance(number, int) or not 1 <= number <= 200:
        raise ValueError('Açıortay sayısı 1 ile 200 arasında olmalı.')
    middle = bisector_line(first, first_pick, second, second_pick, length)
    if number == 1:
        return [middle]
    corner = middle.start
    heading = atan2(middle.end[1]-corner[1], middle.end[0]-corner[0])
    from .sketch_transform import _kept_end
    far = _kept_end(first, first_pick, corner)
    start = atan2(far[1]-corner[1], far[0]-corner[0])
    half = (heading-start+pi) % (2*pi)-pi                # signed half angle, first side → bisector
    return [Line(corner, (corner[0]+length*cos(start+2*half*k/(number+1)),
                          corner[1]+length*sin(start+2*half*k/(number+1)))) for k in range(1, number+1)]


def tangent_from_point(point, curve, pick):
    """Tangent from ``point`` to a circle or arc, touching on the side nearer ``pick``."""
    cx, cy = curve.center
    gap = distance(point, curve.center)
    if gap <= curve.radius+EPS:
        raise ValueError('Nokta dairenin dışında olmalı.')
    base = atan2(point[1]-cy, point[0]-cx)
    spread = acos(curve.radius/gap)
    touches = [(cx+curve.radius*cos(base+sign*spread), cy+curve.radius*sin(base+sign*spread)) for sign in (1, -1)]
    touch = min(touches, key=lambda candidate: distance(candidate, pick))
    if not on_curve(curve, touch):
        raise ValueError('Teğet noktası yayın dışında kalıyor; yayın diğer tarafını seçin.')
    return Line(point, touch)


def orthogonal_tangent(line, curve, pick):
    """LibreCAD ``or`` (linetancper): perpendicular to ``line``, tangent to ``curve`` at the side nearer ``pick``.

    The line runs from the tangent point to the (extended) picked line, like ``createLineOrthTan``.
    """
    dx,dy = line.end[0]-line.start[0],line.end[1]-line.start[1]
    size = hypot(dx,dy)
    ux,uy = dx/size,dy/size
    cx,cy = curve.center
    touches = [(cx+s*curve.radius*ux,cy+s*curve.radius*uy) for s in (1,-1)]
    if isinstance(curve,Arc):
        touches = [touch for touch in touches if on_curve(curve,touch)]
        if not touches:
            raise ValueError('Bu yayda çizgiye dik teğet yok; yayın çizgi yönündeki ucu gerekir.')
    touch = min(touches,key=lambda point:distance(point,pick))
    along = (touch[0]-line.start[0])*ux+(touch[1]-line.start[1])*uy
    foot = line.start[0]+along*ux,line.start[1]+along*uy
    if distance(touch,foot)<=EPS:
        raise ValueError('Teğet noktası çizginin üzerinde; dik teğet sıfır uzunlukta olur.')
    return Line(touch,foot)


def tangent_between(first, first_pick, second, second_pick):
    """Line tangent to two circles or arcs (LibreCAD ``lc``): of the outer and crossing
    tangents, the one whose contact points are nearest the two picks."""
    (ax, ay), (bx, by) = first.center, second.center
    span = distance(first.center, second.center)
    if span <= EPS:
        raise ValueError('Eş merkezli dairelerin ortak teğeti yok.')
    base = atan2(by-ay, bx-ax)
    options = []
    for sign in (1, -1):                          # 1: outer tangent, -1: crossing tangent
        ratio = (first.radius-sign*second.radius)/span
        if abs(ratio) > 1+EPS:
            continue
        spread = acos(max(-1., min(1., ratio)))
        for turn in (spread, -spread):
            nx, ny = cos(base+turn), sin(base+turn)
            touch_a = ax+first.radius*nx, ay+first.radius*ny
            touch_b = bx+sign*second.radius*nx, by+sign*second.radius*ny
            if distance(touch_a, touch_b) > EPS and on_curve(first, touch_a) and on_curve(second, touch_b):
                options.append((distance(touch_a, first_pick)+distance(touch_b, second_pick), touch_a, touch_b))
    if not options:
        raise ValueError('Bu iki öğeye ortak teğet bulunamadı (iç içe daireler veya yay dışında kalan teğet).')
    _gap, start, end = min(options)
    return Line(start, end)


def tangent_arc(entity, pick, end):
    """Arc continuing tangentially from the end of a line or arc nearer ``pick`` (LibreCAD ``at``)."""
    if isinstance(entity, Line):
        at_start = distance(pick, entity.start) <= distance(pick, entity.end)
        start, other = (entity.start, entity.end) if at_start else (entity.end, entity.start)
        span = distance(start, other)
        tx, ty = (start[0]-other[0])/span, (start[1]-other[1])/span
    elif isinstance(entity, Arc):
        at_start = distance(pick, entity.start) <= distance(pick, entity.end)
        theta = radians(entity.angle if at_start else entity.angle+entity.sweep)
        travel = 1 if entity.sweep > 0 else -1
        if at_start:
            travel = -travel
        start = entity.start if at_start else entity.end
        tx, ty = -sin(theta)*travel, cos(theta)*travel
    else:
        raise ValueError('Teğet yay bir çizginin veya yayın ucundan başlar.')
    dx, dy = end[0]-start[0], end[1]-start[1]
    across = -ty*dx+tx*dy                          # d·n, n = t turned 90° to the left
    if abs(across) <= EPS*max(1., hypot(dx, dy)):
        raise ValueError('Bitiş noktası teğet doğrultusunda; yay için yandan bir nokta seçin.')
    signed = (dx*dx+dy*dy)/(2*across)
    center = start[0]-ty*signed, start[1]+tx*signed
    initial = degrees(atan2(start[1]-center[1], start[0]-center[0])) % 360
    final = degrees(atan2(end[1]-center[1], end[0]-center[0])) % 360
    sweep = (final-initial) % 360 if signed > 0 else -((initial-final) % 360)
    return Arc(start, end, center, abs(signed), initial, sweep)


def line_construction(method, points, angle):
    if method == 'horizontal':
        return [angled_line(*points, 0.)]
    if method == 'vertical':
        return [angled_line(*points, 90.)]
    return [angled_line(*points, angle)]


def polygon(method, points, sides):
    """Regular polygon edges, counter-clockwise, as closed lines."""
    if not isinstance(sides, int) or not 3 <= sides <= 360:
        raise ValueError('Kenar sayısı 3 ile 360 arasında olmalı.')
    first, second = points
    span = distance(first, second)
    if span <= EPS:
        raise ValueError('Çokgen için iki farklı nokta seçin.')
    step = 2*pi/sides
    if method == 'two_corners':
        apothem = span/2/tan(step/2)
        middle = (first[0]+second[0])/2, (first[1]+second[1])/2
        center = (middle[0]-(second[1]-first[1])/span*apothem, middle[1]+(second[0]-first[0])/span*apothem)
        radius = distance(center, first)
        start = atan2(first[1]-center[1], first[0]-center[0])
    else:
        center = first
        start = atan2(second[1]-center[1], second[0]-center[0])
        radius = span
        if method == 'center_side':
            radius = span/cos(step/2)
            start -= step/2
    corners = [(center[0]+radius*cos(start+k*step), center[1]+radius*sin(start+k*step)) for k in range(sides)]
    if method == 'two_corners':
        corners[0], corners[1] = first, second
    corners.append(corners[0])
    return [Line(a, b) for a, b in zip(corners, corners[1:])]


def _solve(matrix, values):
    """Gaussian elimination with partial pivoting; ValueError for a singular system."""
    size = len(values)
    rows = [list(row)+[value] for row, value in zip(matrix, values)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda r: abs(rows[r][column]))
        if abs(rows[pivot][column]) <= 1e-12:
            raise ValueError('Bu noktalardan geçen bir elips yok; noktaları değiştirin.')
        rows[column], rows[pivot] = rows[pivot], rows[column]
        for r in range(size):
            if r != column:
                factor = rows[r][column]/rows[column][column]
                rows[r] = [a-factor*b for a, b in zip(rows[r], rows[column])]
    return [rows[r][size]/rows[r][r] for r in range(size)]


def _ellipse_from_conic(center, a, b, c):
    """Ellipse a·x² + b·xy + c·y² = 1 around ``center`` (LibreCAD e3 / e4)."""
    turn = atan2(b, a-c)/2
    first = a*cos(turn)**2+b*sin(turn)*cos(turn)+c*sin(turn)**2
    second = a*sin(turn)**2-b*sin(turn)*cos(turn)+c*cos(turn)**2
    if not (first > 1e-15 and second > 1e-15):
        raise ValueError('Bu noktalardan geçen bir elips yok; noktaları değiştirin.')
    major, minor = 1/sqrt(first), 1/sqrt(second)
    x, y = center
    return ellipse(center, (x+major*cos(turn), y+major*sin(turn)), (x-minor*sin(turn), y+minor*cos(turn)))


def curve_construction(method, points):
    """Ellipse or spline from the clicked points (see METHODS['curve'])."""
    if method=='ellipse_foci':
        first, second, through = points
        gap = distance(first, second)/2
        reach = (distance(through, first)+distance(through, second))/2
        if gap <= EPS or reach-gap <= EPS:
            raise ValueError('Odaklar farklı olmalı ve nokta odakların arasındaki doğrunun dışında kalmalı.')
        center = (first[0]+second[0])/2, (first[1]+second[1])/2
        ux, uy = (second[0]-first[0])/(2*gap), (second[1]-first[1])/(2*gap)
        minor = sqrt(reach*reach-gap*gap)
        return ellipse(center, (center[0]+reach*ux, center[1]+reach*uy), (center[0]-minor*uy, center[1]+minor*ux))
    if method=='ellipse_center3':
        center, *on = points
        rows = [((p[0]-center[0])**2, (p[0]-center[0])*(p[1]-center[1]), (p[1]-center[1])**2) for p in on]
        return _ellipse_from_conic(center, *_solve(rows, [1., 1., 1.]))
    if method=='ellipse_points4':
        a, c, d, e = _solve([(x*x, y*y, x, y) for x, y in points], [1.]*4)
        if not (a > 1e-15 and c > 1e-15):
            raise ValueError('Bu noktalardan geçen, eksenleri X/Y olan bir elips yok.')
        center = -d/(2*a), -e/(2*c)
        level = 1+a*center[0]**2+c*center[1]**2
        if level <= 1e-12:
            raise ValueError('Bu noktalardan geçen, eksenleri X/Y olan bir elips yok.')
        return _ellipse_from_conic(center, a/level, 0., c/level)
    if method.startswith('spline'):
        return spline_through(points, control=method=='spline_control')
    if method=='ellipse_box':
        (x1, y1), (x2, y2) = points
        center = (x1+x2)/2, (y1+y2)/2
        half_x, half_y = abs(x2-x1)/2, abs(y2-y1)/2
        if min(half_x, half_y) <= EPS:
            raise ValueError('Kutunun eni ve boyu sıfırdan büyük olmalı.')
        horizontal = (center[0]+half_x, center[1]), (center[0], center[1]+half_y)
        major, minor = horizontal if half_x >= half_y else horizontal[::-1]
        return ellipse(center, major, minor)
    center, major, minor = points[:3]
    whole = ellipse(center, major, minor)
    if method=='ellipse_axes':
        return whole
    start = ellipse_param(whole, points[3]) % (2*pi)
    end = ellipse_param(whole, points[4]) % (2*pi)
    sweep = (end-start) % (2*pi)
    if sweep <= 1e-9:
        raise ValueError('Yayın başlangıç ve bitiş yönleri farklı olmalı.')
    return ellipse(*whole.definition, (start, start+sweep))


def construction(tool, method, points, size, sides=6):
    """Build the same exact geometry for a cursor preview or a confirmed point."""
    if tool=='curve':
        return [curve_construction(method, points)]
    if tool=='polygon':
        return polygon(method, points, sides)
    if tool=='circle':
        first = points[0]
        if method=='fixed_radius':
            return [circle_with_radius(first,size)]
        if method=='diameter_points':
            second = points[1]
            center = ((first[0]+second[0])/2,(first[1]+second[1])/2)
            return [circle_with_radius(center,distance(first,second)/2)]
        if method=='two_points_radius':
            return [circle_two_points_radius(*points,size)]
        if method=='through_points':
            reference = arc_through(*points)
            return [circle_with_radius(reference.center,reference.radius)]
        return [circle_with_radius(first,distance(*points))]
    if tool=='arc':
        return [arc_through(*points) if method=='through_points'
                else centered_arc(*points,clockwise=method=='center_cw')]
    if method=='corners':
        return rectangle(*points)
    start,end,height_point = points
    dx,dy = end[0]-start[0],end[1]-start[1]
    length = hypot(dx,dy)
    if length <= EPS:
        raise ValueError('İlk kenarın iki ucu farklı olmalı.')
    normal = -dy/length,dx/length
    height = sum((height_point[i]-start[i])*normal[i] for i in range(2))
    if abs(height) <= EPS:
        raise ValueError('Dikdörtgenin yüksekliği sıfır olamaz.')
    ox,oy = height*normal[0],height*normal[1]
    corners = (start,end,(end[0]+ox,end[1]+oy),(start[0]+ox,start[1]+oy),start)
    return [Line(a,b) for a,b in zip(corners,corners[1:])]


def _loci(entity, radius):
    if isinstance(entity,Line):
        length = distance(entity.start,entity.end)
        if length <= EPS:
            return ()
        dx = (entity.start[1]-entity.end[1])*radius/length
        dy = (entity.end[0]-entity.start[0])*radius/length
        return [(Line((entity.start[0]+sign*dx,entity.start[1]+sign*dy),
                      (entity.end[0]+sign*dx,entity.end[1]+sign*dy)),1)
                for sign in (1,-1)]
    result = [(Circle(entity.center,entity.radius+radius),1)]
    if abs(entity.radius-radius)>EPS:
        result.append((Circle(entity.center,abs(entity.radius-radius)),1 if entity.radius>radius else -1))
    return result


def _contact(entity, center, sign):
    if isinstance(entity,Line):
        return line_projection(entity,center)
    separation = distance(entity.center,center)
    if separation <= EPS:
        return None
    factor = sign*entity.radius/separation
    point = tuple(entity.center[i]+factor*(center[i]-entity.center[i]) for i in range(2))
    return point if on_curve(entity,point) else None


def tangent_circle(first, first_pick, second, second_pick, radius):
    circle_with_radius(first_pick,radius)
    options = []
    for locus_a,sign_a in _loci(first,radius):
        for locus_b,sign_b in _loci(second,radius):
            for center in intersections(locus_a,locus_b):
                a,b = _contact(first,center,sign_a),_contact(second,center,sign_b)
                if a is not None and b is not None:
                    options.append((distance(a,first_pick)+distance(b,second_pick),center))
    if not options:
        raise ValueError('Bu yarıçapla iki nesneye teğet bir daire bulunamadı.')
    return Circle(min(options)[1],radius)


def fillet_curves(entities, first_index, first_pick, second_index, second_pick, radius, *, trim=True):
    """LibreCAD fillet where a line meets an arc or circle, or two arcs/circles meet.

    The rounding circle is the one tangent to both near the clicked places; the
    clicked pieces are kept and, with ``trim``, end at the contact points (a full
    circle is never cut, as in LibreCAD).
    """
    from .sketch_modify import trim_entity
    from .sketch_transform import _arc
    first,second = entities[first_index],entities[second_index]
    circle = tangent_circle(first,first_pick,second,second_pick,radius)
    contacts = []
    for entity in (first,second):
        sign = 1
        if not isinstance(entity,Line):
            gap = distance(entity.center,circle.center)
            sign = 1 if abs(gap-(entity.radius+radius))<=abs(gap-abs(entity.radius-radius)) else (
                1 if entity.radius>radius else -1)
        contacts.append(_contact(entity,circle.center,sign))
    if any(point is None for point in contacts):
        raise ValueError('Radyüs yayın açıklığına sığmıyor.')
    a,b = contacts
    start = degrees(atan2(a[1]-circle.center[1],a[0]-circle.center[0]))
    turn = (degrees(atan2(b[1]-circle.center[1],b[0]-circle.center[0]))-start+180)%360-180
    if abs(turn)<=1e-9:
        raise ValueError('Öğeler zaten bu radyüsle birleşiyor.')
    result = list(entities)
    if trim:
        for index,entity,pick,contact in ((first_index,first,first_pick,a),(second_index,second,second_pick,b)):
            if not isinstance(entity,Circle) and min(distance(contact,end) for end in (entity.start,entity.end))>1e-7:
                result[index] = trim_entity(entity,pick,[contact])
    result.append(_arc(circle.center,radius,start,turn))
    return result


def old_fillet(entities, first_index, second_index, tolerance=1e-3):
    """LibreCAD 2.2.1.6 ``isOldFillet``: an arc from an end of one entity to an end of the other, tangent to both."""
    first,second = entities[first_index],entities[second_index]

    def at_end(entity, point):
        return not isinstance(entity,Circle) and any(distance(end,point)<=tolerance for end in endpoints(entity))

    def tangent(entity, arc, point):
        rx,ry = point[0]-arc.center[0],point[1]-arc.center[1]
        size = hypot(rx,ry)
        if isinstance(entity,Line):
            dx,dy = entity.end[0]-entity.start[0],entity.end[1]-entity.start[1]
            return abs(rx*dx+ry*dy)/(size*hypot(dx,dy))<tolerance
        if isinstance(entity,(Arc,Circle)):
            cx,cy = point[0]-entity.center[0],point[1]-entity.center[1]
            return abs(rx*cy-ry*cx)/(size*hypot(cx,cy))<tolerance
        return False

    def joins(a, b, arc):
        return at_end(a,arc.start) and at_end(b,arc.end) and tangent(a,arc,arc.start) and tangent(b,arc,arc.end)

    for k,entity in enumerate(entities):
        if k not in (first_index,second_index) and isinstance(entity,Arc) and (
                joins(first,second,entity) or joins(second,first,entity)):
            return k
    return None


def fillet_pair(entities, first_index, first_pick, second_index, second_pick, radius, *, trim=True):
    """Round the corner of two entities; a previous fillet at this corner is replaced (LibreCAD 2.2.1.6)."""
    old = old_fillet(entities,first_index,second_index)
    result = _fillet_pair(entities,first_index,first_pick,second_index,second_pick,radius,trim=trim)
    return result if old is None else [entity for i,entity in enumerate(result) if i!=old]


def _fillet_pair(entities, first_index, first_pick, second_index, second_pick, radius, *, trim=True):
    """Round the corner of two lines; with ``trim`` off (LibreCAD's Trim box) the lines stay as they are."""
    first,second = entities[first_index],entities[second_index]
    if not (isinstance(first,Line) and isinstance(second,Line)):
        return fillet_curves(entities,first_index,first_pick,second_index,second_pick,radius,trim=trim)
    dx,dy = first.end[0]-first.start[0],first.end[1]-first.start[1]
    ux,uy = second.end[0]-second.start[0],second.end[1]-second.start[1]
    determinant = dx*uy-dy*ux
    if abs(determinant)<=EPS*max(hypot(dx,dy),hypot(ux,uy)):
        raise ValueError('Paralel veya üst üste binen çizgiler yuvarlanamaz.')
    sx,sy = second.start[0]-first.start[0],second.start[1]-first.start[1]
    t = (sx*uy-sy*ux)/determinant
    corner = first.start[0]+t*dx,first.start[1]+t*dy

    def retained(line,pick):
        projected = line_projection(line,pick,clamp=True)
        opposite = max((line.start,line.end),key=lambda end:(
            sum((end[i]-corner[i])*(projected[i]-corner[i]) for i in range(2)),
            distance(corner,end),
        ))
        return Line(corner,opposite) if opposite==line.end else Line(opposite,corner)

    line_a,line_b,curve = fillet([retained(first,first_pick),retained(second,second_pick)],corner,radius)
    result = list(entities)
    if trim:
        result[first_index],result[second_index] = line_a,line_b
    result.append(curve)
    return result


# ---------------------------------------------------------------- LibreCAD td / tr / t3 / cc / cba
def _det3(m):
    return (m[0][0]*(m[1][1]*m[2][2]-m[1][2]*m[2][1])-m[0][1]*(m[1][0]*m[2][2]-m[1][2]*m[2][0])
            + m[0][2]*(m[1][0]*m[2][1]-m[1][1]*m[2][0]))


def _apollonius(constraints):
    """Circles tangent to every constraint (line, circle, arc or point).

    Each circle/point gives (x-a)²+(y-b)² = (r+s·q)² and each line n·p-d = s·r for a
    side sign s. With w = x²+y²-r² every condition is linear in (x, y, r, w), so three
    of them leave a one-parameter line whose meeting with w = x²+y²-r² is a quadratic.
    """
    from itertools import product
    rows = []
    for item in constraints:
        if isinstance(item, Line):
            length = distance(item.start, item.end)
            if length <= EPS:
                raise ValueError('Sıfır uzunlukta çizgiye teğet daire çizilemez.')
            nx, ny = (item.start[1]-item.end[1])/length, (item.end[0]-item.start[0])/length
            rows.append([((nx, ny, -s, 0.), nx*item.start[0]+ny*item.start[1]) for s in (1, -1)])
        else:
            (a, b), q = (item, 0.) if isinstance(item, tuple) else (item.center, item.radius)
            rows.append([((-2*a, -2*b, -2*s*q, 1.), q*q-a*a-b*b) for s in ((1, -1) if q > EPS else (1,))])
    found = []
    for choice in product(*rows):
        matrix = [row for row, _ in choice]
        values = [value for _, value in choice]
        # Null vector of the 3×4 matrix from its signed 3×3 minors; a particular solution
        # sets the variable with the largest minor to zero and uses Cramer's rule.
        minors = [(-1)**j*_det3([[row[k] for k in range(4) if k != j] for row in matrix]) for j in range(4)]
        scale = max(abs(m) for m in minors)
        if scale <= 1e-12*max(1., max(abs(v) for row in matrix for v in row))**3:
            continue
        free = [m/scale for m in minors]
        k = max(range(4), key=lambda j: abs(minors[j]))
        columns = [j for j in range(4) if j != k]
        determinant = _det3([[row[j] for j in columns] for row in matrix])
        base = [0.]*4
        for position, j in enumerate(columns):
            replaced = [[values[i] if c == position else matrix[i][columns[c]] for c in range(3)] for i in range(3)]
            base[j] = _det3(replaced)/determinant
        px, py, pr, pw = base
        nx, ny, nr, nw = free
        a2 = nx*nx+ny*ny-nr*nr
        b1 = 2*(px*nx+py*ny-pr*nr)-nw
        c0 = px*px+py*py-pr*pr-pw
        if abs(a2) <= 1e-12:
            roots = [-c0/b1] if abs(b1) > 1e-12 else []
        else:
            disc = b1*b1-4*a2*c0
            if disc < -1e-9*max(1., b1*b1):
                continue
            disc = sqrt(max(0., disc))
            roots = [(-b1-disc)/(2*a2), (-b1+disc)/(2*a2)]
        for t in roots:
            x, y, r = px+t*nx, py+t*ny, pr+t*nr
            if r > EPS and r < 1e6 and all(distance((x, y), c.center) > 1e-6 or abs(r-c.radius) > 1e-6 for c in found):
                found.append(Circle((x, y), r))
    return found


def _touch(item, circle):
    """Contact point of ``circle`` with a line/circle/arc, or None when it misses an arc's span."""
    if isinstance(item, Line):
        return line_projection(item, circle.center, clamp=False) or line_projection(item, circle.center, clamp=True)
    gap = distance(item.center, circle.center)
    if gap <= EPS:
        return None
    candidates = [tuple(item.center[i]+k*item.radius*(circle.center[i]-item.center[i])/gap for i in range(2))
                  for k in (1, -1)]
    point = min(candidates, key=lambda p: abs(distance(p, circle.center)-circle.radius))
    return point if on_curve(item, point) else None


def tangent_circle_through(entities, picks, points=()):
    """LibreCAD t3 (three entities), tr (two entities and a point) or td (one entity, two points).

    The solution whose contact points lie nearest the clicked places is chosen.
    """
    if any(not isinstance(item, (Line, Arc, Circle)) for item in entities):
        raise ValueError('Teğet daire için çizgi, yay veya daire seçin.')
    if len(points) == 2 and distance(*points) <= EPS:
        raise ValueError('İki farklı nokta seçin.')
    options = []
    for circle in _apollonius([*entities, *points]):
        contacts = [_touch(item, circle) for item in entities]
        if all(contact is not None for contact in contacts):
            options.append((sum(distance(c, p) for c, p in zip(contacts, picks)), circle))
    if not options:
        raise ValueError('Bu seçimlere teğet bir daire bulunamadı.')
    return min(options, key=lambda option: option[0])[1]


def circle_two_points_radius(first, second, side, radius):
    """LibreCAD cc: circle of ``radius`` through two points, centre on the clicked side."""
    span = distance(first, second)
    if span <= EPS:
        raise ValueError('İki farklı nokta seçin.')
    if radius < span/2-EPS:
        raise ValueError(f'Yarıçap en az {span/2:.3f} mm olmalı.'.replace('.', ','))
    middle = (first[0]+second[0])/2, (first[1]+second[1])/2
    height = sqrt(max(0., radius*radius-span*span/4))
    nx, ny = -(second[1]-first[1])/span, (second[0]-first[0])/span
    centers = [(middle[0]+k*height*nx, middle[1]+k*height*ny) for k in (1, -1)]
    return Circle(min(centers, key=lambda c: distance(c, side)), radius)


def circle_by_arc(arc):
    """LibreCAD cba: the full circle of an arc."""
    if not isinstance(arc, Arc):
        raise ValueError('Yaydan daire için bir yay seçin.')
    return Circle(arc.center, arc.radius)


def _corner(first, second):
    (x1, y1), (x2, y2) = first.start, first.end
    (x3, y3), (x4, y4) = second.start, second.end
    det = (x1-x2)*(y3-y4)-(y1-y2)*(x3-x4)
    if abs(det) <= 1e-12*max(1., distance(first.start, first.end)*distance(second.start, second.end)):
        return None
    a, b = x1*y2-y1*x2, x3*y4-y3*x4
    return ((a*(x3-x4)-(x1-x2)*b)/det, (a*(y3-y4)-(y1-y2)*b)/det)


def _quadrilateral(lines):
    """Corners of the convex quadrilateral the four lines bound, the lines taken in any order."""
    from itertools import permutations
    for order in permutations(lines[1:]):
        ring = [lines[0], *order]
        corners = [_corner(ring[k], ring[(k+1) % 4]) for k in range(4)]
        if any(corner is None for corner in corners):
            continue
        turns = [(corners[(k+1) % 4][0]-corners[k][0])*(corners[(k+2) % 4][1]-corners[(k+1) % 4][1])
                 - (corners[(k+1) % 4][1]-corners[k][1])*(corners[(k+2) % 4][0]-corners[(k+1) % 4][0])
                 for k in range(4)]
        if all(turn > EPS for turn in turns) or all(turn < -EPS for turn in turns):
            return corners
    raise ValueError('Dört çizgi dışbükey bir dörtgen oluşturmuyor; elips belirlenemiyor.')


def _invert3(m):
    (a, b, c), (d, e, f), (g, h, i) = m
    det = a*(e*i-f*h)-b*(d*i-f*g)+c*(d*h-e*g)
    if abs(det) <= 1e-18:
        raise ValueError('Dört çizgi dışbükey bir dörtgen oluşturmuyor; elips belirlenemiyor.')
    return [[(e*i-f*h)/det, (c*h-b*i)/det, (b*f-c*e)/det],
            [(f*g-d*i)/det, (a*i-c*g)/det, (c*d-a*f)/det],
            [(d*h-e*g)/det, (b*g-a*h)/det, (a*e-b*d)/det]]


def ellipse_inscribed(lines):
    """LibreCAD "Ellipse inscribed" (``ei``, RS_Ellipse::createInscribeQuadrilateral in 2.2.1).

    LibreCAD finds the tangent point on each side where the line through the diagonals'
    intersection and the vanishing point of the other two sides meets it: the projective
    image of a square's incircle. Here the same ellipse is the incircle of the unit square
    mapped by the homography square → quadrilateral (any order of picking the lines).
    """
    if len(lines) != 4 or not all(isinstance(line, Line) for line in lines):
        raise ValueError('Dört çizgi seçin.')
    corners = _quadrilateral(lines)
    square = ((0., 0.), (1., 0.), (1., 1.), (0., 1.))
    rows, values = [], []
    for (u, v), (x, y) in zip(square, corners):           # x = (h0 u + h1 v + h2) / (h6 u + h7 v + 1)
        rows.append([u, v, 1., 0., 0., 0., -u*x, -v*x]); values.append(x)
        rows.append([0., 0., 0., u, v, 1., -u*y, -v*y]); values.append(y)
    h = _solve(rows, values)
    inverse = _invert3([[h[0], h[1], h[2]], [h[3], h[4], h[5]], [h[6], h[7], 1.]])
    circle = [[1., 0., -.5], [0., 1., -.5], [-.5, -.5, .25]]  # (u-½)² + (v-½)² = ¼
    mapped = [[sum(inverse[r][i]*circle[r][c]*inverse[c][j] for r in range(3) for c in range(3))
               for j in range(3)] for i in range(3)]
    (a, b, d), (_b, c, e), (_d, _e, f) = mapped
    det = a*c-b*b
    if det <= 1e-18:
        raise ValueError('Bu dört çizgiye teğet elips yok; bir dörtgenin dört kenarını seçin.')
    center = ((b*e-c*d)/det, (b*d-a*e)/det)
    k = -(a*center[0]**2+2*b*center[0]*center[1]+c*center[1]**2+2*d*center[0]+2*e*center[1]+f)
    if abs(k) <= 1e-18:
        raise ValueError('Bu dört çizgiye teğet elips yok; bir dörtgenin dört kenarını seçin.')
    return _ellipse_from_conic(center, a/k, 2*b/k, c/k)
