"""Mouse and keyboard editing for the Nesting drawing canvas."""

from dataclasses import dataclass

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication

from .sketch import Arc, Curve, Line, Point, connected_contour, distance, distance_to_entity, grip_points, move_grip, translated


@dataclass
class SelectionGesture:
    start: QPoint
    anchor: Point
    mode: str
    additive: bool = False
    grip: tuple[int, str, Point] | None = None


class SketchSelection:
    """Preview a single edit while dragging and add one history entry on release."""

    def __init__(self, page):
        self.page = page
        self.view = page.view
        self.indices = set()
        self.gesture = None
        self.pointer = None
        self.view.selectionPressed.connect(self.press)
        self.view.selectionMoved.connect(self.move)
        self.view.selectionReleased.connect(self.release)
        self.view.selectionDoubleClicked.connect(self.select_contour)

    @property
    def entities(self):
        return self.page.entities

    def sync(self, indices):
        hidden = self.page.hidden_indices()                # hidden layers cannot be selected
        self.indices = {i for i in indices if 0 <= i < len(self.entities) and i not in hidden}
        selected = [self.entities[i] for i in sorted(self.indices)]
        points = dict.fromkeys(point for entity in selected for _, point in grip_points(entity))
        self.view.set_selection(selected, tuple(points))

    def select(self, indices):
        self.sync(indices)
        self.page.update_tools()

    def note(self):
        if not self.indices:
            return 'Öğeyi seçin, kontur için çift tıklayın veya boş alanda seçim kutusu çizin.'
        if len(self.indices) != 1:
            return f'{len(self.indices)} öğe seçili · Sürükleyin veya ΔX / ΔY girin.'
        entity = self.entities[next(iter(self.indices))]
        if isinstance(entity, Curve):
            description = 'Elips' if entity.kind == 'ellipse' else 'Spline'
        elif isinstance(entity, Line):
            description = f'Çizgi · {distance(entity.start, entity.end):g} mm'
        else:
            kind = 'Yay' if isinstance(entity, Arc) else 'Daire'
            description = f'{kind} · R {entity.radius:g} mm'
        return f'{description} · Sürükleyin veya tutamacı çekin.'

    def hit(self, point):
        tolerance = 7 / self.view.transform().m11()
        hidden = self.page.hidden_indices()
        candidates = ((i,distance_to_entity(self.entities[i],point))
                      for i in reversed(range(len(self.entities))) if i not in hidden)
        index,gap = min(candidates,key=lambda pair:pair[1],default=(None,float('inf')))
        return index if gap <= tolerance else None

    def handle(self, point):
        handles = ((i, key, anchor) for i in sorted(self.indices)
                   for key, anchor in grip_points(self.entities[i]))
        closest = min(handles, key=lambda row: distance(row[2], point), default=None)
        if closest is not None and distance(closest[2], point) <= 7 / self.view.transform().m11():
            return closest
        return None

    def press(self, pos, modifiers):
        if self.gesture is not None:
            self.cancel()
        point = self.view.world_at(pos)
        if self.page.crossing_points is not None:          # SI: the clicks define the crossing line
            try:
                self.page.accept_crossing(self.page.acquire_snap(point, self.entities))
            except ValueError as error:
                self.page.note.setText(str(error))
            return
        additive = bool(modifiers & Qt.ControlModifier)
        handle = None if additive else self.handle(point)
        hit = self.hit(point) if handle is None else None
        if handle is not None:
            self.gesture = SelectionGesture(pos, point, 'grip', grip=handle)
        elif hit is None:
            self.gesture = SelectionGesture(pos, point, 'window', additive)
        elif additive:
            self.select(self.indices ^ {hit})
        else:
            if hit not in self.indices:
                self.select({hit})
            self.gesture = SelectionGesture(pos, point, 'move')

    def select_contour(self, pos, modifiers):
        self.cancel()
        hit = self.hit(self.view.world_at(pos))
        if hit is None:
            return
        contour = connected_contour(self.entities, hit)
        self.select(self.indices | contour if modifiers & Qt.ControlModifier else contour)

    def dragged(self, pos):
        if self.gesture is None:
            return False
        threshold = 3 if self.gesture.mode == 'grip' else QApplication.startDragDistance()
        return (pos - self.gesture.start).manhattanLength() >= threshold

    def geometry_at(self, point, shift):
        gesture = self.gesture
        dx, dy = point[0] - gesture.anchor[0], point[1] - gesture.anchor[1]
        fixed_axis = None
        if self.page.ortho.isChecked() != shift:
            fixed_axis = 1 if abs(dx) >= abs(dy) else 0
            dx, dy = (dx, 0.) if fixed_axis == 1 else (0., dy)
        if gesture.grip is None:
            origin = gesture.anchor
            targets = [entity for i,entity in enumerate(self.entities) if i not in self.indices]
            target = self.page.acquire_snap((origin[0]+dx,origin[1]+dy),targets,axis=fixed_axis)
            return self.translation(target[0]-origin[0],target[1]-origin[1])
        index, key, origin = gesture.grip
        target = origin[0] + dx, origin[1] + dy
        targets = [entity for i,entity in enumerate(self.entities) if i!=index]
        target = self.page.acquire_snap(target,targets,reference=origin,axis=fixed_axis,excluded=(origin,))
        return move_grip(self.entities, index, key, target)

    def move(self, pos, modifiers):
        self.pointer = pos, modifiers
        point = self.view.world_at(pos)
        if self.gesture is None and self.page.crossing_points:
            point = self.page.acquire_snap(point, self.entities)
            self.page.show_coordinates(point)
            if distance(self.page.crossing_points[0], point) > 1e-9:
                self.view.show_edit_preview((Line(self.page.crossing_points[0], point),))
            return
        if self.gesture is None:
            self.page.clear_snap()
            self.page.show_coordinates(point)
            if self.handle(point) is not None:
                cursor = Qt.SizeAllCursor
            else:
                cursor = Qt.OpenHandCursor if self.hit(point) is not None else Qt.ArrowCursor
            self.view.viewport().setCursor(cursor)
            return
        if not self.dragged(pos):
            self.page.clear_snap()
            self.page.show_coordinates(point)
            self.view.clear_edit_preview()
            return
        if self.gesture.mode == 'window':
            self.page.clear_snap()
            self.page.show_coordinates(point)
            self.view.show_selection_window(self.gesture.start, pos)
            return
        self.view.viewport().setCursor(Qt.ClosedHandCursor)
        try:
            updated = self.geometry_at(point, bool(modifiers & Qt.ShiftModifier))
        except ValueError as error:
            self.page.clear_snap()
            self.page.show_coordinates(point)
            self.view.clear_edit_preview()
            self.page.note.setText(str(error))
            return
        marker = self.page.current_snap
        self.page.show_coordinates(marker.point if marker is not None else point)
        self.view.show_edit_preview(after for before, after in zip(self.entities, updated) if before != after)

    def release(self, pos, modifiers):
        gesture = self.gesture
        if gesture is None:
            return
        if not self.dragged(pos):
            self.cancel()
            if gesture.mode == 'window' and not gesture.additive:
                self.select(set())
            return
        if gesture.mode == 'window':
            hit = self.view.entities_in_window(self.entities, gesture.start, pos)
            self.cancel()
            self.select(self.indices | hit if gesture.additive else hit)
            return
        try:
            updated = self.geometry_at(self.view.world_at(pos), bool(modifiers & Qt.ShiftModifier))
        except ValueError as error:
            self.cancel()
            self.page.note.setText(str(error))
        else:
            self.cancel()
            self.page.commit(updated, self.indices)

    def refresh_preview(self, shift=None):
        if self.gesture is not None and self.pointer is not None:
            pos, modifiers = self.pointer
            if shift is not None:
                modifiers = (modifiers | Qt.ShiftModifier) if shift else (modifiers & ~Qt.ShiftModifier)
            self.move(pos, modifiers)

    def cancel(self):
        was_dragging = self.gesture is not None
        self.gesture = self.pointer = None
        self.page.clear_snap()
        self.view.clear_edit_preview()
        self.view.set_selecting(self.view.selecting)
        if was_dragging:
            self.page.update_tools()
        return was_dragging

    def translation(self, dx, dy):
        return [translated(entity, dx, dy) if index in self.indices else entity
                for index, entity in enumerate(self.entities)]

    def translate(self, dx, dy):
        if self.indices and (dx or dy):
            self.cancel()
            self.page.commit(self.translation(dx, dy), self.indices)

    def delete(self):
        if self.indices:
            self.cancel()
            self.page.commit([entity for i, entity in enumerate(self.entities) if i not in self.indices])
