"""Three linked native Qt panes: folded mesh / native flat output / properties."""

from gui_qt.components import fit_columns
from PySide6.QtCore import Qt, QRectF, Signal
from PySide6.QtGui import QPainterPath, QPen, QColor, QPainter
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QLabel,
    QComboBox, QCheckBox, QPushButton, QGraphicsView, QGraphicsScene, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QScrollArea, QFrame)

from gui_qt.theme import COLORS, ROW_HEIGHT
from .viewer import MeshView, VIEWS

# DXF ACI 7 ("white") is stored as a dark slate for white paper (flat.py).
# On a dark canvas it is drawn in the theme's text colour instead; the Flat
# data and exported DXF stay unchanged.
from gui_qt.theme import PAPER_INK


def stroke_color(color, appearance):
    """Display colour of a DXF stroke on the current theme canvas."""
    if str(color).lower() == PAPER_INK:
        return COLORS[appearance]['text']
    return color


class FlatView(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.appearance = 'dark'
        self.setFrameShape(QFrame.NoFrame)
        self.setBackgroundBrush(QColor(COLORS[self.appearance]['canvas']))
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setAccessibleName('Seçili parçanın DXF açınımı')
        self.empty_message = QLabel('Açınımı görmek için listeden bir sac parçası seçin.', self.viewport())
        self.empty_message.setWordWrap(True)
        self.empty_message.setAlignment(Qt.AlignCenter)
        self.empty_message.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.empty_message.setProperty('role', 'muted')  # theme stylesheet colour
        self.empty_message.setContentsMargins(12, 12, 12, 12)
        self._flat = None
        self._strokes = []  # (path item, source colour) for theme recolouring

    def show_flat(self, flat, empty_text='Açınımı görmek için listeden bir sac parçası seçin.'):
        if flat is not None and flat is self._flat:
            return
        self._flat = flat
        self.scene().clear(); self._strokes = []
        self.empty_message.setText(empty_text)
        self.empty_message.setVisible(flat is None)
        if flat is not None:
            paths = {}
            for stroke in flat.strokes:
                path = paths.setdefault((stroke.color, stroke.bend), QPainterPath())
                path.moveTo(stroke.points[0][0], -stroke.points[0][1])
                for x, y in stroke.points[1:]: path.lineTo(x, -y)
            for (color, bend), path in paths.items():
                pen = QPen(QColor(stroke_color(color, self.appearance))); pen.setCosmetic(True)
                if bend: pen.setStyle(Qt.DashLine)
                self._strokes.append((self.scene().addPath(path, pen), color))
        self.scene().setSceneRect(self.scene().itemsBoundingRect().adjusted(-2, -2, 2, 2))
        self.fit()

    def set_appearance(self, appearance):
        """Canvas and ink follow the theme; scene items and camera are kept."""
        self.appearance = appearance
        self.setBackgroundBrush(QColor(COLORS[appearance]['canvas']))
        for item, color in self._strokes:
            pen = item.pen(); pen.setColor(QColor(stroke_color(color, appearance))); item.setPen(pen)
        self.viewport().update()

    def fit(self):
        self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)

    def resizeEvent(self, event):
        super().resizeEvent(event); self.fit()
        self.empty_message.setGeometry(self.viewport().rect())

    def wheelEvent(self, event):
        factor = 1.15 ** (event.angleDelta().y()/120)
        if .001 < self.transform().m11()*factor < 10000:
            self.scale(factor, factor)
        event.accept()


class PreviewPanel(QWidget):
    refreshRequested = Signal()
    meshVisibilityChanged = Signal(bool)
    flatVisibilityChanged = Signal(bool)

    def __init__(self):
        super().__init__()
        self.setMinimumWidth(240)
        outer = QVBoxLayout(self); outer.setContentsMargins(4, 0, 0, 0)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget(); content.setMinimumHeight(460)
        self.scroll.setWidget(content); outer.addWidget(self.scroll)
        body = QVBoxLayout(content); body.setContentsMargins(0, 0, 0, 0); body.setSpacing(4)
        self.source_label = QLabel('Önizleme · listeden bir sac parçası seçin')
        self.source_label.setProperty('role', 'section')
        self.source_label.setWordWrap(True)
        # Always visible: hides the 3D model (its controls and drawing) and gives the room
        # to the flat pattern. The choice is the page's to remember.
        self.mesh_toggle = QPushButton('3D önizleme: Açık'); self.mesh_toggle.setCheckable(True)
        self.mesh_toggle.setChecked(True)
        self.mesh_toggle.setToolTip('3D model önizlemesini göster / gizle (açınım ve parça bilgileri kalır)')
        self.mesh_toggle.setAccessibleName('3D önizlemeyi aç veya kapat')
        # Same for the 2D flat pattern: only its drawing is hidden; the flat is still read,
        # because the export check and the part data depend on it.
        self.flat_toggle = QPushButton('2D açınım: Açık'); self.flat_toggle.setCheckable(True)
        self.flat_toggle.setChecked(True)
        self.flat_toggle.setToolTip('2D açınım çizimini göster / gizle (açınım yine okunur ve kontrol edilir)')
        self.flat_toggle.setAccessibleName('2D açınımı aç veya kapat')
        body.addWidget(self.source_label)
        toggles = QHBoxLayout(); toggles.setSpacing(6)
        toggles.addWidget(self.mesh_toggle); toggles.addWidget(self.flat_toggle); toggles.addStretch()
        body.addLayout(toggles)
        self.splitter = QSplitter(Qt.Vertical)
        self.splitter.setChildrenCollapsible(False)
        upper = QWidget(); layout = QVBoxLayout(upper); layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(3)
        upper.setMinimumHeight(185)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.views = QComboBox(); self.views.addItems(VIEWS); self.views.setAccessibleName('3D standart görünüş')
        self.views.setMinimumContentsLength(6); self.views.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.fit_button = QPushButton('Sığdır'); self.refresh_button = QPushButton('Yenile')
        self.fit_button.setProperty('flat', True); self.fit_button.setToolTip('3D görünümü sığdır')
        self.refresh_button.setToolTip('SolidWorks kaynak, konfigürasyon ve geometri güncelliğini yeniden kontrol et')
        self.perspective = QCheckBox('Perspektif'); self.edges = QCheckBox('Kenarlar'); self.edges.setChecked(True)
        row.addWidget(self.views, 1); row.addWidget(self.fit_button); row.addWidget(self.refresh_button)
        layout.addLayout(row)
        row = QHBoxLayout(); row.setSpacing(8)
        row.addWidget(self.perspective); row.addWidget(self.edges); row.addStretch()
        layout.addLayout(row)
        self.mesh_view = MeshView(); layout.addWidget(self.mesh_view, 1)
        self.message = QLabel('Gerçek SolidWorks geometrisi · görsel inceleme içindir')
        self.message.setProperty('role', 'subtitle')
        self.message.setWordWrap(True); layout.addWidget(self.message)
        self.splitter.addWidget(upper); self.mesh_section = upper
        middle = self.flat_section = QWidget(); layout = QVBoxLayout(middle); layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(3)
        middle.setMinimumHeight(125)
        row = QHBoxLayout(); self.flat_label = QLabel('Açınım · henüz okunmadı'); self.flat_label.setWordWrap(True)
        self.flat_label.setProperty('role', 'section')
        self.flat_fit = QPushButton('Sığdır'); self.flat_fit.setProperty('flat', True)
        self.flat_fit.setToolTip('Açınımı sığdır'); row.addWidget(self.flat_label, 1); row.addWidget(self.flat_fit)
        layout.addLayout(row); self.flat_view = FlatView(); layout.addWidget(self.flat_view)
        self.splitter.addWidget(middle)
        self.info = QTableWidget(0, 2)
        self.info.setHorizontalHeaderLabels(('Parça bilgisi', 'Değer'))
        self.info.verticalHeader().hide()
        self.info.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        self.info.setShowGrid(False); self.info.setAlternatingRowColors(True)
        self.info.setWordWrap(False); self.info.setTextElideMode(Qt.ElideMiddle)
        self.info.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.info.horizontalHeader().setHighlightSections(False)
        fit_columns(self.info, elastic=1, minimum=80, autofit=(0,))
        self.info.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.info.setMinimumHeight(85); self.info.setAccessibleName('Seçili sac parçasının teknik bilgileri')
        self.splitter.addWidget(self.info)
        self.splitter.setSizes([270, 190, 160]); body.addWidget(self.splitter, 1)
        self.views.currentTextChanged.connect(self.mesh_view.view)
        self.fit_button.clicked.connect(self.mesh_view.fit)
        self.flat_fit.clicked.connect(self.flat_view.fit)
        self.refresh_button.clicked.connect(self.refreshRequested)
        self.mesh_toggle.toggled.connect(self.set_mesh_visible)
        self.flat_toggle.toggled.connect(self.set_flat_visible)
        self.perspective.toggled.connect(self.camera_changed)
        self.edges.toggled.connect(self.camera_changed)

    def set_mesh_visible(self, visible):
        """Show or hide the 3D section; the flat pattern and part data stay."""
        visible = bool(visible)
        if self.mesh_toggle.isChecked() != visible:
            self.mesh_toggle.setChecked(visible)       # re-enters through toggled
            return
        self.mesh_toggle.setText('3D önizleme: ' + ('Açık' if visible else 'Kapalı'))
        self.mesh_section.setVisible(visible)
        if visible:
            self.mesh_view.fit()
        self.meshVisibilityChanged.emit(visible)

    def mesh_visible(self):
        return self.mesh_toggle.isChecked()

    def set_flat_visible(self, visible):
        """Show or hide the 2D flat drawing; the 3D model and part data stay."""
        visible = bool(visible)
        if self.flat_toggle.isChecked() != visible:
            self.flat_toggle.setChecked(visible)       # re-enters through toggled
            return
        self.flat_toggle.setText('2D açınım: ' + ('Açık' if visible else 'Kapalı'))
        self.flat_section.setVisible(visible)
        if visible:
            self.flat_view.fit()
        self.flatVisibilityChanged.emit(visible)

    def flat_visible(self):
        return self.flat_toggle.isChecked()

    def set_appearance(self, appearance):
        """Theme hook: both drawing surfaces use the ``canvas`` token."""
        self.appearance = appearance
        self.mesh_view.set_background(COLORS[appearance]['canvas'])
        self.flat_view.set_appearance(appearance)

    def camera_changed(self):
        projection_changed = self.mesh_view.camera.perspective != self.perspective.isChecked()
        self.mesh_view.camera.perspective = self.perspective.isChecked()
        self.mesh_view.camera.edges = self.edges.isChecked()
        if projection_changed: self.mesh_view.fit()
        else: self.mesh_view.changed()

    def clear(self, message='Listeden bir sac parçası seçin.'):
        self.mesh_view.set_mesh(None); self.flat_view.show_flat(None, message)
        self.info.setRowCount(0); self.source_label.setText('Önizleme')
        self.message.setText(message); self.message.setToolTip(message)
        self.flat_label.setText('Açınım · henüz okunmadı')

    def focus_flat(self):
        if not self.flat_visible():
            return                                     # the user chose not to see the 2D drawing
        self.scroll.ensureWidgetVisible(self.flat_section, 0, 8)
        self.flat_view.fit()

    def show_pending_mesh(self, mesh):
        """Provisional folded model, shown while the native flat export runs."""
        self.mesh_view.set_mesh(mesh)
        self.message.setText('3D model hazır. Açınım ve kaynak kontrolü tamamlanıyor…')

    def show_pending_flat(self, flat):
        self.flat_view.show_flat(flat)
        self.flat_label.setText('Açınım · kaynak kontrolü tamamlanıyor…')
        self.message.setText('Açınım görüntüsü hazır. ' + ('Kaynak kontrolü tamamlanıyor…' if self.mesh_view.mesh is not None
                                                          else '3D ve kaynak kontrolü tamamlanıyor…'))

    def show_payload(self, payload):
        from pathlib import Path
        body = dict(payload.info).get('Gövde','')
        self.source_label.setText(f'{Path(payload.source).name} · {payload.configuration}'+(' · '+body if body else ''))
        self.source_label.setToolTip(payload.source)
        self.mesh_view.set_mesh(payload.mesh)
        flat_error = next((w for w in payload.warnings if w.startswith('Açınım önizlemesi okunamadı:')), '')
        self.flat_view.show_flat(payload.flat, flat_error or 'Açınım okunuyor…')
        self.flat_label.setText(payload.flat.description if payload.flat else 'Açınım · okunamadı')
        self.info.setRowCount(len(payload.info))
        for row, (name, value) in enumerate(payload.info):
            self.info.setItem(row, 0, QTableWidgetItem(str(name)))
            item = QTableWidgetItem(str(value)); item.setToolTip(str(value))
            self.info.setItem(row, 1, item)
        text = '\n'.join(payload.warnings) if payload.warnings else f'{payload.mesh.triangles:,} üçgen · görsel inceleme · imalat ölçümü değildir'
        self.message.setText(text); self.message.setToolTip(text)
