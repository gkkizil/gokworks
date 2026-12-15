"""Güç–devir hesabı, makine seçimi ve hareketli şemalar."""

import re
import time

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QCheckBox, QComboBox, QFormLayout, QFrame,
                               QGridLayout, QHBoxLayout, QScrollArea, QSizePolicy, QWidget)

from gui_qt.calculations import CalculationPage
from gui_qt.components import Disclosure, card, label, section_header
from gui_qt.theme import COLORS
from gui_qt.models import Column, TableModel
from . import rules
from .sketches import annotations, paint

STATIC_T = 1.3     # Hareket kapalıyken ve bekleyen kartlarda gösterilen kare
GUIDE = ('<b>1. Uygulamayı seçin.</b> Üstteki kartlardan makinenize en yakın olanı tıklayın; '
         'sol tarafta yalnız o uygulamanın değerleri görünür.<br>'
         '<b>2. Değerleri girin.</b> Alanın üzerinde durunca değerin ne olduğu ve nereden alınacağı yazar.<br>'
         '<b>3. Sonucu okuyun.</b> Gereken motor gücü, redüktör çıkış devri ve momenti, önerilen motor ve '
         'devir düşürme oranı sağda çıkar. Kalkış, fren ve atalet değerleri <i>Hesap ayrıntıları</i> tablosundadır.<br>'
         '<b>4. Motoru ve freni isterseniz kendiniz seçin.</b> <i>Motor ve fren</i> bölümünde otomatik seçimi '
         'değiştirerek kalkış süresini ve duruş yolunu karşılaştırın.')
COMMON = ('<b>Motor seçimi:</b> gereken gücü karşılayan en küçük standart motor (0,18–37 kW).<br>'
          '<b>Çıkış momenti:</b> <b>M2 = 9550·P/n2</b>, <b>devir oranı:</b> <b>i = ns/n2</b><br>'
          '<b>Kalkış:</b> <b>ta = (Jm + Jx/η)·ns / (9,55·(Mk − Ml))</b>, '
          '<b>Jx = 91,2·m·v²/ns²</b> (doğrusal hareket)<br>'
          '<b>Atalet faktörü:</b> <b>Fi = Jx/Jm</b> → U &lt; 0,25 ≤ M &lt; 3 ≤ H<br>'
          '<b>Fren:</b> <b>Mb ≥ 2·Ml</b>; duruşta <b>Δn = 9,55·Ml·η²·tf/(Jt + Jx·η)</b>')


SYMBOLS = {
    'conveyor': ('V bant hızı, L hat boyu, D tambur çapı, i ara aktarım oranı, a parça aralığı, '
                 'mp parça, mb metre başına bant ve m′ metre başına yük ağırlığı. '
                 'α eğim, c ortam katsayısı, dm makara ve dy yatak çapı, f yuvarlanma kolu, μ sürtünme. '
                 'A yük kesiti, b yüklü genişlik, lm orta makara boyu, λ yan makara açısı, β yığılma açısı, '
                 'φ yükleme düzeni, k eğim düzeltmesi, γ birim hacim ağırlığı, Q saatlik yük.'),
    'bucket_elevator': ('Q saatlik yük, φ doluluk, v kova hızı, a kova aralığı, L ağız boyu, '
                        'k doldurma katsayısı, K doldurma direnci, h yükseklik, w bir metre kolun ağırlığı, '
                        'Fg ilk gergi kuvveti.'),
    'screw_conveyor': ('Q saatlik yük, D dış çap, S kapasitede vida adımı, güçte emniyet katsayısı, '
                       'φ doluluk, γ birim hacim ağırlığı, L boy, β eğim, n0 yatay ve n90 dik konumdaki devir.'),
    'rotary_table': ('J dönmeye karşı direnç (atalet), mt tabla ve ml yük ağırlığı, nt tabla devri, '
                     'd1 tabla, dl yük, d4 alt yatak, d7 teker, d8 mil ve d9 teker izi çapı. '
                     'μ sürtünme katsayısı, f yuvarlanma kolu, Pa hızlanma ve Ps sürtünme gücü.'),
    'drum': ('mc silindir ve ml yük ağırlığı, β destek açısı, f yuvarlanma kolu, ff yüzey pürüzü payı, '
             'μ yatak sürtünmesi, c doluluk katsayısı, D silindir, d1 teker ve d2 mil çapı, n1 mil devri.'),
    'hoist': 'k taşıyan kol sayısı, D sarım çapı, V kanca hızı, ηd halat düzeninin verimi.',
    'travel': ('α eğim, f yuvarlanma kolu, c yol katsayısı, Dt teker, dm mil ve D tambur veya pinyon çapı, '
               'μ sürtünme, Cw hava direnci katsayısı, ρ hava yoğunluğu, A ön alan, k halat kolu sayısı.'),
    'screw_jack': ('α dişin yükselme açısı, ρ sürtünme açısı, μ sürtünme katsayısı, β diş açısı, '
                   's vida adımı, z ağız sayısı, d2 vida orta çapı.'),
    'mixer': ('Da kanat çapı, ρ yoğunluk, μ kıvam (dinamik viskozite), a ve b sıvıya özgü katsayılar. '
              'Kıvam hesabında n dakikadaki, diğer iki formülde saniyedeki tur sayısıdır.'),
    'wire_drawing': ('A0 ve A1 telin giriş ve çıkış kesitleri, d0 ve d1 çapları, h ortalama çap, '
                     'Rm çekme dayanımı, α kalıp yarım açısı, Q biçim katsayısı.'),
    'cold_rolling': ('D merdane çapı, h0 giriş, h1 çıkış ve h ortalama kalınlık, b sac eni, '
                     'Q biçim katsayısı, σf ortalama akma gerilmesi.'),
}
COMMON_SYMBOLS = (
    'P gereken güç, S güç payı, η verim, g yerçekimi ivmesi, m kütle, v veya V hız, F kuvvet, '
    'M moment (çevirme kuvveti × kol uzunluğu), n devir.<br>'
    'ns motor, n2 redüktör çıkış devri, i bu iki devrin oranı, M2 çıkış momenti. '
    'ta kalkış süresi, Mk kalkış, Ml yük ve Mb fren momenti, tf fren kapanma süresi, Δn devir değişimi.<br>'
    'Jm motorun, Jx motora aktarılan yükün, Jt motor ve fren grubunun ataleti. '
    'Fi kalkışta yükün motora göre ne kadar zor döndüğünü gösterir. '
    'U düzgün, M orta darbeli, H darbeli yüktür.')


class ResultModel(TableModel):
    def data(self, index, role=Qt.DisplayRole):
        if role == Qt.TextAlignmentRole and index.isValid():
            return Qt.AlignVCenter | (Qt.AlignRight if index.column() == 1 else Qt.AlignLeft)
        return super().data(index, role)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.TextAlignmentRole and orientation == Qt.Horizontal and section == 1:
            return Qt.AlignRight | Qt.AlignVCenter
        return super().headerData(section, orientation, role)


def _row_title(name):
    # Hesap katmanındaki rapor anahtarlarını değiştirmeden sembolleri sadeleştir.
    name = re.sub(r' (?:F|M[123]|n1|Q|k|K|c|w|J|Re|Np|L|φ|σf|α|ρ)(?= · |$)', '', name)
    name = name.replace(' ≈ 1,5·P', ' (tahmini)').replace('ataleti', 'ataleti (kalkış yükü)')
    return (name.replace('Matris temas boyu', 'Kalıba değen tel boyu')
            .replace('Viskozite', 'Sıvı kıvamı')
            .replace('Helis açısı', 'Vida dişinin yükselme açısı')
            .replace('Gerçek şekil değiştirme', 'Telin uzama ölçüsü (logaritmik)')
            .replace('Yatak + flanş momenti', 'Yatak ve teker kenarı sürtünme momenti'))


def _message(text):
    text = str(text)
    # Belirsiz sayı hatalarında kullanıcının yazdığı nokta ve virgülleri aynen göster.
    if '“' in text:
        return text
    text = re.sub(r'(?<=\d)\.(?=\d)', ',', text)
    if text.startswith('Seçilen ') and 'karşılamıyor' in text:
        return text + ' Motor gücünü Otomatik seçin veya yükü azaltın.'
    if text.startswith('Kalkış süresi'):
        return text.split(';')[0] + '. Motor ısınabilir. Daha güçlü motor seçin.'
    if text.startswith('Makine devri'):
        return 'Çıkış devri motor devrini aşıyor. Motor devrini ve ara aktarım oranını kontrol edin.'
    if text.startswith('Atalet faktörü'):
        return 'Kalkış yükü çok yüksek. Redüktörü üreticiyle seçin ve yumuşak kalkışı değerlendirin.'
    if text.startswith('Gereken güç 37'):
        return '37 kW üstünde kalkış hesabı yapılamıyor. Uygun motoru üreticiyle seçin.'
    if text.startswith('Fren momenti ') and 'iki katından küçük' in text:
        return text.split(';')[0] + '. Daha büyük fren seçin.'
    if text.startswith('Fren momenti ') and 'dört katından büyük' in text:
        return text.split(';')[0] + '. Sert duruşu önlemek için otomatik fren seçimini kontrol edin.'
    if text.startswith('Fren momenti yetersiz'):
        return 'Fren yükü tutamıyor. Daha büyük fren seçin.'
    if text.startswith('Reynolds sayısı'):
        return 'Sıvı bu devir için çok koyu. Kıvam birimini ve karıştırıcı devrini kontrol edin.'
    if text.startswith('Vida kendiliğinden'):
        return 'Yük vidayı geri çevirebilir. Fren veya mekanik kilit kullanın.'
    if text.startswith('Eğim malzemenin'):
        return 'Malzeme düz bantta geri kayar. Eğimi azaltın veya oluklu bant seçimini kontrol edin.'
    if text.startswith('Sonuç bir tahmin'):
        return 'Güç tahminidir. Kazan biçimini, sıvı seviyesini ve bölme levhalarını kontrol edin.'
    for part, advice in (
        ('üstü hız önerilmez', 'Kova hızını düşürün.'),
        ('kopmaya yol açabilir', 'Teli birkaç geçişte inceltin.'),
        ('Helezon devri', 'Devri veya saatlik yükü düşürün.'),
        ('doluluk bu malzeme', 'Doluluk oranını azaltın.'),
        ('yük aracı sürüklüyor', 'İniş yönündeki duruş yolunu kontrol edin.'),
        ('400 Nm', 'Freni üreticiyle seçin.'),
    ):
        if part in text:
            return f'{text} {advice}'
    return text


def short(value):
    return f'{value:g}'.replace('.', ',')


def table_number(value):
    """Readable table value: whole numbers bare, otherwise fewer decimals as the value grows."""
    if isinstance(value, str):
        return value
    if value and (abs(value) < .0005 or abs(value) >= 1e10):
        return num(value)
    size = abs(value)
    if float(value).is_integer():
        return num(value, 0)
    text = num(value, 0 if size >= 1000 else 1 if size >= 100 else 2 if size >= 1 else 3)
    return text.rstrip('0').rstrip(',') if ',' in text else text


def num(value, digits=None):
    if isinstance(value, str):
        return value
    if value and (abs(value) < .0005 or abs(value) >= 1e10):
        return f'{value:.3e}'.replace('.', ',')
    if digits is None:
        digits = 3 if abs(value) < 1 else 2
    return f'{value:,.{digits}f}'.replace(',', ' ').replace('.', ',')


class AppCard(QAbstractButton):
    """Hareketli önizlemeli makine kartı."""

    def __init__(self, app, gallery, parent):
        super().__init__(parent)
        self.app, self.gallery = app, gallery
        self.hovered = False
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(QSize(176, 106))
        self.setFixedHeight(106)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip(f'<b>{app.title}</b><br>{app.summary}')
        self.setAccessibleName(app.title)
        self.setAccessibleDescription(app.summary)

    def enterEvent(self, event):
        self.hovered = True
        self.gallery.wake()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = False
        self.update()
        super().leaveEvent(event)

    def moving(self):
        return self.gallery.animate and (self.isChecked() or self.hovered)

    def paintEvent(self, event):
        colors = COLORS.get(self.gallery.appearance, COLORS['dark'])
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        background = colors['selected'] if self.isChecked() else colors['hover'] if self.hovered else colors['panel']
        border = colors['accent'] if self.isChecked() else colors['border_strong'] if self.hovered else colors['border']
        p.setBrush(QColor(background))
        p.setPen(QPen(QColor(border), 1.5 if self.isChecked() else 1))
        p.drawRoundedRect(rect, 6, 6)
        if self.hasFocus():
            p.setPen(QPen(QColor(colors['focus']), 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect.adjusted(3, 3, -3, -3), 4, 4)
        t = self.gallery.clock() if self.moving() else STATIC_T
        paint(p, QRectF(8, 6, rect.width() - 14, 55), self.app.key, t, self.gallery.appearance)
        font = QFont(self.font())
        font.setBold(True)
        font.setPixelSize(13)
        p.setFont(font)
        p.setPen(QColor(colors['text']))
        p.drawText(QRectF(5, 62, self.width() - 10, 19), Qt.AlignCenter, self.app.title)
        font.setBold(False)
        font.setPixelSize(12)
        p.setFont(font)
        p.setPen(QColor(colors['text' if self.isChecked() or self.hovered else 'muted']))
        p.drawText(QRectF(5, 81, self.width() - 10, 19), Qt.AlignCenter, self.app.summary)


class Gallery(QScrollArea):
    """Yalnızca seçili kart ve işaretçinin altındaki kart hareket eder."""
    selected = Signal(str)

    def __init__(self, apps, parent=None):
        super().__init__(parent)
        self.appearance = 'dark'
        self.animate = True
        self._origin = time.monotonic()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        strip = QWidget()
        row = QGridLayout(strip)
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(8)
        self.group = QButtonGroup(self)
        self.cards = {}
        for app in apps:
            card_ = AppCard(app, self, strip)
            self.cards[app.key] = card_
            self.group.addButton(card_)
            card_.toggled.connect(lambda on, key=app.key: on and self.selected.emit(key))
        self.setWidget(strip)
        self.single_row = None
        self.arrange(False)
        self.setAccessibleName('Uygulama seçimi')
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._tick)

    def arrange(self, single_row):
        if self.single_row == single_row:
            return
        self.single_row = single_row
        columns = len(self.cards) if single_row else 6
        grid = self.widget().layout()
        for index, item in enumerate(self.cards.values()):
            grid.addWidget(item, *divmod(index, columns))
            grid.setColumnStretch(index, int(index < columns))
        self.setFixedHeight((112 if single_row else 226) + self.horizontalScrollBar().sizeHint().height())
        QTimer.singleShot(0, self, self.reveal_selected)

    def reveal_selected(self):
        if self.group.checkedButton():
            self.ensureWidgetVisible(self.group.checkedButton(), 16, 0)

    def clock(self):
        return time.monotonic() - self._origin

    def select(self, key):
        card_ = self.cards[key]
        card_.setChecked(True)
        self.ensureWidgetVisible(card_, 16, 0)

    def set_animate(self, on):
        self.animate = bool(on)
        if self.animate:
            self.wake()
        else:
            self.timer.stop()
        for card_ in self.cards.values():
            card_.update()

    def wake(self):
        if self.animate and self.isVisible() and not self.timer.isActive():
            self.timer.start()

    def _tick(self):
        moving = [c for c in self.cards.values() if c.moving()]
        if not moving or not self.isVisible():
            self.timer.stop()
        for card_ in moving:
            card_.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.wake()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)


class LiveSketch(QWidget):
    """Seçilen makinenin hareketi ve temel sonuçları."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.key = 'conveyor'
        self.appearance = 'dark'
        self.animate = True
        self.values = ()
        self.parameters = None
        self._origin = time.monotonic()
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.update)
        self.setMinimumSize(280, 220)
        self.setToolTip('Şema sadeleştirilmiştir. Hat boyu, kesitler ve hız gösterime uyarlanır. '
                        'Kırmızı işaret frenin devreye girdiğini gösterir.')
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_state(self, key, values, appearance, animate, parameters=None):
        self.parameters = parameters
        self.key, self.values, self.appearance, self.animate = key, tuple(values), appearance, animate
        self.setAccessibleName('Canlı şema: ' + rules.BY_KEY[key].title)
        captions = annotations(key, parameters) if parameters else []
        self.setAccessibleDescription(' · '.join([*captions, *values]))
        self._sync()
        self.update()

    def _sync(self):
        if self.animate and self.isVisible():
            self.timer.start()
        else:
            self.timer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        colors = COLORS.get(self.appearance, COLORS['dark'])
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(colors['canvas']))
        area = QRectF(self.rect()).adjusted(14, 10, -14, -10)
        t = time.monotonic() - self._origin if self.animate else STATIC_T
        if self.parameters is not None:
            paint(p, area, self.key, t, self.appearance, self.parameters)
        else:
            p.setPen(QColor(colors['text']))
            p.drawText(area, Qt.AlignCenter, 'Değerleri kontrol edin')


GROUPS = {
    'conveyor': {'load': 'Yük', 'angle': 'Hat ölçüleri', 'part_mass': 'Parça yük',
                 'capacity': 'Dökme yük', 'roller_d': 'Makaralar', 'drum_d': 'Tahrik',
                 'rollers': 'Kalkış hesabı için', 'material': 'Dökme yük kapasitesi'},
    'bucket_elevator': {'type': 'Kova ve yük', 'source': 'Kapasite', 'speed': 'Hat ölçüleri', 'drum_d': 'Tahrik'},
    'screw_conveyor': {'material': 'Yük ve hat ölçüleri', 'mode': 'Devir ve kapasite'},
    'rotary_table': {'support': 'Tabla düzeni', 'load_m': 'Yük', 'table_n': 'Kalkış hesabı için',
                     'bearing': 'Yatak ve tekerler', 'ring_d': 'Çevre dişlisi'},
    'drum': {'drive': 'Silindir ölçüleri', 'load_m': 'Yük', 'wheel_d': 'Destek tekerleri'},
    'hoist': {'mass': 'Yük', 'drum_d': 'Tambur ve halat'},
    'travel': {'drive': 'Yürütme ve yük', 'wheel_d': 'Teker ve ray', 'drum_d': 'Ara tahrik',
               'area': 'Hava direnci'},
    'screw_jack': {'mass': 'Yük', 'thread': 'Vida ölçüleri', 'pair': 'Sürtünme'},
    'mixer': {'fluid': 'Sıvı', 'impeller': 'Kanat ve kazan'},
    'wire_drawing': {'material': 'Malzeme', 'd0': 'Tel ve kalıp', 'drum_d': 'Tahrik'},
    'cold_rolling': {'material': 'Malzeme', 'h0': 'Sac ölçüleri', 'speed': 'Tahrik'},
}


def inactive_fields(key, v):
    # Alanlar parse sözleşmesinde kalır. Hatalı bir giriş düzeltilebilsin.
    if key == 'conveyor':
        bulk = v['load'] == 'Dökme yük'
        off = {'type', 'part_mass', 'spacing'} if bulk else {
            'capacity', 'material', 'belt_w', 'trough', 'middle_l', 'trough_angle', 'fill'}
        if not bulk and 'makaralı' not in v['type']:
            off.update(('roller_d', 'roller_bearing_d', 'bearing', 'rollers', 'roller_m'))
        if not v['trough'].startswith('Üç'):
            off.add('middle_l')
        if v['trough'] == 'Düz bant':
            off.add('trough_angle')
        return off
    if key == 'bucket_elevator':
        return {'bucket_v', 'bucket_fill'} if v['source'] == 'Kapasiteyi gir' else {'capacity'}
    if key == 'screw_conveyor':
        return {'capacity'} if v['mode'] == 'Devir girilir' else {'screw_n'}
    if key == 'rotary_table':
        off = set() if v['drive'].startswith('Yandan') else {'ring_d', 'pinion_d'}
        if v['support'] == 'Eksenel yatak':
            off.update(('wheel_bearing_d', 'wheel_pair'))
            if not v['drive'].startswith('Destek'):
                off.update(('wheel_d', 'wheel_track_d'))
        else:
            off.add('axial_d')
        return off
    if key == 'travel':
        return {'drum_d', 'reeving'} if v['drive'].startswith('Teker') else (
            set() if v['drive'].startswith('Halat') else {'reeving'})
    if key == 'screw_jack':
        off = set() if v['pair'] == 'Kendi değerim' else {'mu'}
        if not v['thread'].startswith('Trapez'):
            off.add('flank')
        return off
    if key == 'mixer' and v['fluid'] != 'Kendi değerim':
        return {'density', 'viscosity'}
    if key in ('cold_rolling', 'wire_drawing') and v['material'] != 'Kendi değerim':
        return {'strength'}
    return set()


class ResultCards(QWidget):
    def __init__(self):
        super().__init__()
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(6)
        self.items = []
        for title in ('Gereken güç', 'Seçilen motor', 'Redüktör çıkış devri', 'Çıkış momenti'):
            box, layout = card()
            layout.setSpacing(2)
            layout.addWidget(label(title, 'muted'))
            value = label('—', 'result')
            value.setAccessibleName(title)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            layout.addWidget(value)
            self.items.append((box, value))
        self.columns = 0
        self.arrange(2)

    def arrange(self, columns):
        if columns == self.columns:
            return
        self.columns = columns
        for index, (box, _) in enumerate(self.items):
            self.grid.addWidget(box, *divmod(index, columns))
            self.grid.setColumnStretch(index, int(index < columns))

    def resizeEvent(self, event):
        self.arrange(4 if event.size().width() >= 656 else 2)
        super().resizeEvent(event)


class PowerDrivePage(CalculationPage):
    def __init__(self, context):
        super().__init__(context, 'Güç–devir hesabı',
                         'Makine uygulamasının gerektirdiği motor gücünü, redüktör devrini ve momentini '
                         'hesaplayın.', 'power_drive_')
        key = self.settings.get('power_drive_app', rules.APPS[0].key)
        self.app_key = key if key in rules.BY_KEY else rules.APPS[0].key
        animate = self.settings.get('power_drive_animate', True) is not False

        heading = section_header('Uygulama')
        self.animate_box = QCheckBox('Hareketli şemalar')
        self.animate_box.setChecked(animate)
        self.animate_box.setToolTip('Kartlardaki ve şemadaki hareketi açar ya da kapatır.')
        self.animate_box.toggled.connect(self.set_animate)
        heading.layout().addWidget(self.animate_box)
        self.gallery = Gallery(rules.APPS)
        self.gallery.appearance = context.appearance
        self.gallery.animate = animate
        index = self.layout.indexOf(self.compact_headline)
        self.layout.insertWidget(index, heading)
        self.layout.insertWidget(index + 1, self.gallery)

        self.cards = ResultCards()
        self.right.insertWidget(0, self.cards)
        self.summary.hide()
        self.result_rule.hide()
        self.warning_box, warning_layout = card()
        self.warning_text = label()
        self.warning_text.setTextFormat(Qt.PlainText)
        warning_layout.addWidget(self.warning_text)
        self.right.insertWidget(self.right.indexOf(self.report_disclosure), self.warning_box)
        self.report_disclosure.set_expanded(True)
        form = self.form
        self.field_groups = {}
        self.rows = {}       # Her makinenin görünür alanları
        for app in rules.APPS:
            header = section_header(app.title)
            form.form.addRow(header)
            widgets = [header]
            groups = dict(GROUPS[app.key])
            if 'Tahrik' not in groups.values():
                groups['ratio'] = 'Tahrik'
            self.field_groups[app.key] = {}
            for field in app.fields:
                if field.key in groups:
                    group = label(groups[field.key], 'section')
                    form.form.addRow(group)
                    widgets.append(group)
                    members = self.field_groups[app.key][group] = []
                members.append(field.key)
                name = f'{app.key}__{field.key}'
                widget = (form.combo(name, field.label, field.choices, field.default) if field.choices
                          else form.text(name, field.label, field.default.replace('.', ',')))
                if field.help:
                    widget.setToolTip(field.help)
                widgets.append(widget)
            self.rows[app.key] = widgets
        self.motor_header = section_header('Motor ve fren')
        form.form.addRow(self.motor_header)
        form.combo('motor_speed', 'Motor devri · 1/min', tuple(str(s) for s in rules.MOTOR_SPEEDS))
        form.fields['motor_speed'].setToolTip('Asenkron motorun anma devri: 1400 (4 kutup), 2800 (2 kutup), '
                                              '900 (6 kutup).')
        form.combo('motor_power', 'Motor gücü · kW',
                   (rules.AUTO,) + tuple(short(p) for p in rules.STANDARD_POWERS))
        form.fields['motor_power'].setToolTip('Otomatik: gereken gücü karşılayan en küçük standart motor. '
                                              'Kalkış süresini kısaltmak için bir üst gücü seçebilirsiniz.')
        form.combo('brake', 'Fren momenti · Nm', (rules.AUTO,) + tuple(short(b) for b in rules.BRAKES))
        form.fields['brake'].setToolTip('Otomatik: yük momentinin en az iki katı olan en küçük fren.')
        form.combo('braking', 'Frenleme', rules.BRAKING)
        form.fields['braking'].setToolTip('Ani frenleme: fren bobini doğru akım tarafından kesilir, fren '
                                          'daha çabuk kapanır.')

        for widget in form.fields.values():
            self.align_field(widget)

        form.installEventFilter(self)
        self.metric_model = ResultModel((Column('Özellik', 'key'), Column('Değer', 'value'),
                                         Column('Birim', 'unit')), parent=self.metrics)
        self.metrics.setModel(self.metric_model)
        self.metrics.column_fitter.elastic = 0
        self.metrics.column_fitter.autofit = {2}
        self.metrics.setColumnWidth(1, 156)
        self.metrics.column_fitter.minimum = 165
        self.metrics.column_fitter.attach_model()
        self.metrics.setWordWrap(True)
        self.metrics.setSortingEnabled(False)
        self.metrics.horizontalHeader().sectionResized.connect(self.metrics.resizeRowsToContents)
        self.report_disclosure.expandedChanged.connect(self.metrics.resizeRowsToContents)

        guide, guide_layout = card('Nasıl kullanılır?')
        guide_layout.addWidget(self.rich(GUIDE))
        self.extra_layout.addWidget(guide)
        self.formulas = self.rich('')
        self.extra_layout.addWidget(Disclosure('Formüller', self.formulas))
        self.scope = self.rich('')
        self.extra_layout.addWidget(Disclosure('Kabuller ve kapsam', self.scope))

        self.sketch = LiveSketch()
        self.sketch.setMaximumHeight(440)
        self.diagram_tabs.setMaximumHeight(480)
        self.diagram_tabs.addTab(self.sketch, 'Canlı şema')
        self.fit_button.hide()       # Şema kendiliğinden sığar
        self.details.setTextFormat(Qt.RichText)

        self.gallery.selected.connect(self.select_app)
        self.gallery.select(self.app_key)
        self.show_app_fields()
        self.update_result()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'gallery'):
            self.gallery.arrange(event.size().height() < 850)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize and obj is getattr(self, 'form', None):
            policy = QFormLayout.WrapAllRows if event.size().width() < 460 else QFormLayout.DontWrapRows
            if obj.form.rowWrapPolicy() != policy:
                obj.form.setRowWrapPolicy(policy)
        return super().eventFilter(obj, event)

    def align_field(self, widget):
        layout = self.form.form
        caption = layout.labelForField(widget)
        title, _, unit = caption.text().partition(' · ')
        caption.setText(title)
        caption.setBuddy(widget)
        group = QWidget()
        group.setFixedWidth(194)
        group.setToolTip(widget.toolTip())
        layout.replaceWidget(caption, group)
        row = QHBoxLayout(group)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(caption, 1)
        suffix = label(unit, 'muted', wrap=False)
        suffix.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        suffix.setFixedWidth(48)
        row.addWidget(suffix)
        if isinstance(widget, QComboBox):
            widest = max(widget.fontMetrics().horizontalAdvance(widget.itemText(i)) for i in range(widget.count()))
            widget.setMinimumWidth(widest + 44)

    @staticmethod
    def rich(text):
        widget = label(text, 'muted')
        widget.setTextFormat(Qt.RichText)
        return widget

    # ---- Seçim ------------------------------------------------------------
    def select_app(self, key):
        if key == self.app_key and self.rows[key][0].isVisible():
            return
        self.app_key = key
        self.settings.set('power_drive_app', key)
        self.show_app_fields()
        self.update_result()

    def show_app_fields(self):
        for key, widgets in self.rows.items():
            for widget in widgets:
                self.form.form.setRowVisible(widget, key == self.app_key)
        app = rules.BY_KEY[self.app_key]
        self.motor_header.caption.setText('Motor ve fren' if app.dynamics == 'braked' else 'Motor seçimi')
        braked = app.dynamics == 'braked'
        for name in ('brake', 'braking'):
            self.form.show_field(name, braked)
        self.formulas.setText(app.formulas + '<br><b>Simgeler</b><br>' + SYMBOLS[app.key] +
                              '<br><br>' + COMMON + '<br><b>Ortak simgeler</b><br>' + COMMON_SYMBOLS)
        self.scope.setText(app.scope + '<br><br>Hesap yöntemi redüktör üreticilerinin uygulama örnekleri '
                           've motor/fren tablolarıyla aynı yoldadır; sonuç ön boyutlandırmadır.')

    def set_animate(self, on):
        self.settings.set('power_drive_animate', bool(on))
        self.gallery.set_animate(on)
        self.sketch.animate = bool(on)
        self.sketch._sync()
        self.sketch.update()

    def theme_changed(self):
        self.gallery.appearance = self.context.appearance
        for card_ in self.gallery.cards.values():
            card_.update()
        super().theme_changed()

    # ---- Sonuç ---------------------------------------------------------------
    def app_values(self):
        values = self.form.values()
        prefix = self.app_key + '__'
        return {name[len(prefix):]: value for name, value in values.items() if name.startswith(prefix)}

    def update_result(self):
        values = self.form.values()
        raw = self.app_values()
        off = inactive_fields(self.app_key, raw)
        app = rules.BY_KEY[self.app_key]
        for field in app.fields:
            if field.key in off:
                try:
                    field.parse(raw[field.key])
                except ValueError:
                    off.remove(field.key)
            self.form.form.setRowVisible(self.form.fields[f'{self.app_key}__{field.key}'], field.key not in off)
        for group, members in self.field_groups[self.app_key].items():
            self.form.form.setRowVisible(group, any(name not in off for name in members))
        try:
            result = rules.evaluate(self.app_key, raw, values['motor_speed'],
                                    values['motor_power'], values['brake'], values['braking'])
        except (ValueError, ZeroDivisionError, OverflowError) as error:
            self.invalid(_message(error))
            self.cards.hide()
            self.warning_box.hide()
            self.headline.show()
            self.details.clear()
            self.sketch.set_state(self.app_key, (), self.context.appearance, self.gallery.animate)
            return
        self.result = result
        out = result.output
        self.headline.hide()
        self.cards.show()
        numbers = (f'{table_number(out.power_kw)} kW',
                   f'{table_number(result.selected_kw)} kW' if result.selected_kw is not None else '> 37 kW',
                   f'{table_number(out.speed_rpm)} 1/min', f'{table_number(result.output_torque_nm)} Nm')
        for (_, widget), text in zip(self.cards.items, numbers):
            widget.setText(text)
        self.headline.setText(f'{num(out.power_kw)} kW · {num(out.speed_rpm)} 1/min')
        motor = (f'Motor {short(result.selected_kw)} kW, {num(result.motor_speed, 0)} 1/min'
                 if result.selected_kw is not None else 'Motor tablosu dışında (> 37 kW)')
        self.summary.setText(f'{motor} · devir oranı ≈ {num(result.ratio)} · çıkış momenti '
                             f'{num(result.output_torque_nm)} Nm')
        lines = []
        if result.start is not None:
            lines.append(f'Kalkış süresi ≈ <b>{table_number(result.start.time_s)} s</b>')
        if result.braked is not None:
            up = result.braked.up
            lines.append(f'Fren <b>{table_number(result.braked.brake_nm)} Nm</b> · kalkış {table_number(up.accel_s)} s · '
                         f'duruş {table_number(up.brake_s)} s, {table_number(up.brake_mm)} mm')
        if result.load_class:
            lines.append(f'Yük sınıfı <b>{result.load_class}</b> (kalkış yükü oranı {table_number(result.inertia_factor)})')
        warn = COLORS.get(self.context.appearance, COLORS['dark'])['warning']
        self.warning_box.setVisible(bool(result.warnings))
        self.warning_text.setStyleSheet(f'color: {warn}')
        self.warning_text.setText('\n'.join(f'Uyarı · {_message(text)}' for text in result.warnings))
        self.details.setVisible(bool(lines))
        self.details.setText('<br>'.join(lines))
        self.set_status(_message(result.warnings[0]) if result.warnings else 'Hesap güncel.', False)
        chips = [f'P {num(out.power_kw)} kW', f'n₂ {num(out.speed_rpm)} 1/min',
                 f'M₂ {num(result.output_torque_nm)} Nm']
        if result.selected_kw is not None:
            chips.append(f'Motor {num(result.selected_kw)} kW')
        parameters = app.parse(raw)
        if app.key == 'screw_conveyor':
            parameters['rpm'] = out.speed_rpm / parameters['ratio']
        for name, value in out.rows:
            title, _, unit = name.partition(' · ')
            if title.endswith(' F') or title in ('Halat kuvveti', 'Yürüme direnci'):
                parameters['force_label'] = f'F  {table_number(value)} {unit}'
                break
        self.sketch.set_state(self.app_key, chips, self.context.appearance, self.gallery.animate, parameters)
        self.present(self.report_rows(result))

    def present(self, rows):
        self.compact_headline.setText(self.headline.text())
        self.report = rows
        cells = []
        for name, value in rows:
            title, sep, unit = name.rpartition(' · ')
            cells.append(dict(key=title if sep else name, value=value, unit=unit if sep else ''))
        self.metric_model.replace(cells)
        self.metrics.resizeRowsToContents()

    def report_rows(self, result):
        def number(value):
            return table_number(value)

        out = result.output
        rows = [('Uygulama', result.app.title)]
        rows += [(_row_title(name), number(value).replace("Var (α < ρ)", "Var")) for name, value in out.rows]
        rows += [('Gereken motor gücü · kW', number(out.power_kw)),
                 ('Redüktör çıkış devri · 1/min', number(out.speed_rpm)),
                 ('Redüktör çıkış momenti · Nm', number(result.output_torque_nm)),
                 ('Motor devri · 1/min', number(result.motor_speed)),
                 ('Motor / çıkış devir oranı', number(result.ratio)),
                 ('Seçilen motor · kW', number(result.selected_kw) if result.selected_kw is not None else '> 37')]
        if result.inertia_factor is not None:
            rows += [('Kalkış yükü oranı (yük / motor)', number(result.inertia_factor)), ('Yük sınıfı', result.load_class)]
        if result.start is not None:
            rows += [('Motor miline aktarılan yük ataleti · kg·m²', number(result.start.load_inertia_motor)),
                     ('Kalkış süresi · s', number(result.start.time_s))]
        braked = result.braked
        if braked is not None:
            rows += [('Fren momenti · Nm', number(braked.brake_nm)), ('Yük momenti (motor mili) · Nm',
                                                                     number(braked.load_torque_nm)),
                     ('Fren kapanma süresi · s', number(braked.switching_s))]
            names = ('Yukarı / ileri', 'Aşağı / geri')
            for name, motion in zip(names, (braked.up, braked.down)):
                if motion is None:
                    continue
                rows += [(f'{name} · kalkış süresi · s', number(motion.accel_s)),
                         (f'{name} · kalkış yolu · mm', number(motion.accel_mm)),
                         (f'{name} · duruş süresi · s', number(motion.brake_s)),
                         (f'{name} · duruş yolu · mm', number(motion.brake_mm))]
        rows += [('Uyarı', _message(text)) for text in result.warnings]
        return rows
