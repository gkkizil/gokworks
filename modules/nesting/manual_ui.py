"""Interactive editing of an ordinary, exportable nesting result."""

from dataclasses import replace
from math import inf

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QDialog

from .accounting import calculate
from .manual_layout import layout, new_copy, plate_choices, rotated_copy
from .models import number
from .remnants import cut_key
from .ui_widgets import Editor


class ManualLayout:
    def __init__(self, page, menu, button):
        self.page = page
        self.button = button
        self.active = False
        self.key = self.selected = self.placing = None
        self.past, self.future = [],[]
        self.signature = None
        self.toggle = menu.addAction('Elle yerleşim')
        for control in (button,self.toggle):
            control.setCheckable(True)
            control.toggled.connect(self.set_active)
        self.plate = menu.addAction('Çalışılacak levhayı seç…',self.choose_plate)
        self.add = menu.addAction('Seçili parçanın kopyasını yerleştir (P)',self.arm_copy)
        self.position = menu.addAction('Kopyanın konumu ve levhası…',self.edit_pose)
        self.rotate = menu.addAction('Kopyayı döndür (R)',self.rotate_copy)
        self.remove = menu.addAction('Kopyayı yerleşimden al (Del)',self.remove_copy)
        self.undo_action = menu.addAction('Yerleşimi geri al',self.undo)
        self.redo_action = menu.addAction('Yerleşimi yinele',self.redo)
        page.canvas.copySelected.connect(self.select)
        page.canvas.copyMoved.connect(self.move)
        page.canvas.copyBlocked.connect(lambda error: page.set_status(error,True))
        page.canvas.copyLocation.connect(self.place)
        page.canvas.copyCommand.connect(self.command)

    def _recorded(self):
        page = self.page
        return page.result is not None and page.stock_library.has_cut(cut_key(page.result))

    def update_controls(self):
        page = self.page
        if self.active and self._recorded():
            self.reset()
            page.render_sheet()
        idle = not (page.busy or page.jobs.busy)
        ready = idle and self.active
        for control in (self.button,self.toggle):
            with QSignalBlocker(control):
                control.setChecked(self.active)
                control.setEnabled(idle and bool(page.project.parts) and any(s.stock for s in page.project.sheets))
        self.plate.setEnabled(ready)
        self.add.setEnabled(ready and len(page.selected_part_ids())==1)
        for action in (self.position,self.rotate,self.remove):
            action.setEnabled(ready and self.selected is not None)
        self.undo_action.setEnabled(ready and bool(self.past))
        self.redo_action.setEnabled(ready and bool(self.future))
        page.canvas.set_manual(ready,self.selected,placing=ready and bool(self.placing))

    def reset(self):
        self.active = False
        self.key = self.selected = self.placing = None
        self.past.clear(); self.future.clear()
        self.signature = None
        self.page.canvas.set_manual(False)
        self.sync_tabs()

    def set_active(self, enabled):
        page = self.page
        if enabled and not self.active:
            try:
                if not page.can_start() or (hasattr(page,'inspector') and not page.inspector.apply_sheet()):
                    return
                if self._recorded():
                    raise ValueError('Bu plan stoğa işlendi. Elle yerleşim için yeni bir plan açın.')
                if page.result is None:
                    page.read_parameters(preserve_duration=True)
                page.project.validate()
                choices = list(plate_choices(page.project,page.result))
                if not choices:
                    raise ValueError('Elle yerleşim için kullanılabilir bir sac tanımlayın.')
                key = page.selected_sheet_key()
                stock = page.preview_target[1] if page.preview_target and page.preview_target[0]=='stock' else None
                ids = page.selected_part_ids()
                part = page.project.part(next(iter(ids))) if len(ids)==1 else None
                compatible = next((choice for choice in choices if part and choice[0].material==part.material
                                   and abs(choice[0].thickness-part.thickness)<=1e-7),choices[0])
                current = next((choice for choice in choices if choice[0].id==stock),compatible)
                sheet,number,_ = next((choice for choice in choices if (choice[0].id,choice[1])==key),current)
                self.active = True
                self.key = sheet.id,number
                signature = page.project.fingerprint()
                if self.signature!=signature:
                    self.past.clear(); self.future.clear()
                self.signature = signature
                page.set_status('Elle yerleşim açık. Sürükleyin, Alt ile yakalamayı geçici kapatın veya P ile kopya ekleyin.')
            except ValueError as error:
                page.set_status(str(error),True)
            finally:
                self.update_controls()
            if self.active:
                page.preview_target = None
                page.canvas.setFocus()
        elif not enabled:
            self.active = False
            self.selected = self.placing = None
            page.preview_target = None
            self.sync_tabs()
        self.update_controls()
        page.render_sheet()

    def render(self):
        page = self.page
        sheet = page.project.sheet(self.key[0])
        self.sync_tabs()
        if hasattr(page,'inspector'):
            page.inspector.follow_plate()
        page.canvas.render(page.project,page.result,self.key,keep_view=True)
        page.current_note.setText(f'Elle yerleşim · {sheet.name} / {self.key[1]} · {sheet.width:g} × {sheet.height:g} mm')
        page.current_note.setToolTip('Sürükle: taşı · P: kopya ekle · R: döndür · Del: yerleşimden al\n'
                                     'Alt basılıyken kenara ve parça aralığına yakalama kapalı\n'
                                     'Ok: 1 mm · Shift+Ok: 10 mm · Ctrl+Z: geri al · Ctrl+Y: yinele')
        page.update_technical_status()
        self.update_controls()

    def sync_tabs(self):
        page = self.page
        tabs = page.sheet_tabs
        used = {(row['id'],row['number']) for row in page.sheet_totals}
        allowed = used|{self.key} if self.active else used
        with QSignalBlocker(tabs):
            for index in reversed(range(tabs.count())):
                if tabs.tabData(index) not in allowed:
                    tabs.removeTab(index)
            if self.active:
                index = next((i for i in range(tabs.count()) if tabs.tabData(i)==self.key),-1)
                if index<0:
                    index = tabs.addTab('Boş levha')
                    tabs.setTabData(index,self.key)
                    tabs.setTabToolTip(index,'Yerleşim eklendiğinde stok hesabına girer.')
                tabs.setCurrentIndex(index)
        tabs.setEnabled(self.active or bool(used))

    def switch_plate(self, key):
        if key!=self.key:
            self.key = key
            self.selected = self.placing = None
        self.page.render_sheet()

    def select_stock(self, stock):
        if stock==self.key[0]:
            return
        choice = next(((sheet.id,number) for sheet,number,_ in plate_choices(self.page.project,self.page.result)
                       if sheet.id==stock),None)
        if choice is not None:
            self.switch_plate(choice)
        else:
            self.page.set_status('Bu sac için kullanılabilir levha yok.',True)

    def choices(self, row=None):
        page = self.page
        part = page.project.part(row.part_id) if row is not None else None
        return {f'{sheet.name} · {sheet.width:g} × {sheet.height:g} · {sheet.thickness:g} mm · '
                f'{number}. levha {"(boş)" if not used else ""} [{sheet.id[:8]}]':(sheet.id,number)
                for sheet,number,used in plate_choices(page.project,page.result)
                if part is None or (sheet.material==part.material and abs(sheet.thickness-part.thickness)<=1e-7)}

    def _ask(self, title, build, parse):
        dialog = Editor(self.page,title,build,parse)
        dialog.resize(470,310)
        try:
            return dialog.value if dialog.exec()==QDialog.Accepted else None
        finally:
            dialog.deleteLater()

    def choose_plate(self):
        choices = self.choices()
        if not choices:
            return
        default = next((label for label,key in choices.items() if key==self.key),next(iter(choices)))
        selected = self._ask('Çalışılacak levha',lambda form:form.combo('plate','Levha',list(choices),default),
                             lambda form:choices[form.value('plate')])
        if selected is not None:
            self.switch_plate(selected)

    def select(self, key):
        self.selected = key
        if key is not None:
            self.page.select_canvas_part(key[0])
        self.update_controls()

    def selected_row(self):
        result = self.page.result
        return next((row for row in result.placements if (row.part_id,row.instance)==self.selected),None) if result else None

    def arm_copy(self):
        page = self.page
        ids = page.selected_part_ids()
        if len(ids)!=1:
            return page.set_status('Soldaki listeden yerleştirilecek bir parça seçin.',True)
        self.placing = next(iter(ids))
        self.selected = None
        self.update_controls()
        page.canvas.setFocus()
        page.set_status('Kopyanın merkezini levhada tıklayın. Esc ile vazgeçebilirsiniz.')

    def place(self, x, y):
        if not self.placing:
            return
        try:
            page = self.page
            row = new_copy(page.project,page.result,self.placing,self.key,x,y)
            self.apply(row)
        except ValueError as error:
            self.page.set_status(str(error),True)

    def move(self, key, dx, dy):
        if key!=self.selected:
            return
        row = self.selected_row()
        if row is not None:
            self.apply(replace(row,x=row.x+dx,y=row.y+dy),previous=row)

    def edit_pose(self):
        row = self.selected_row()
        if row is None:
            return
        choices = self.choices(row)
        part = self.page.project.part(row.part_id)
        current = next(label for label,key in choices.items() if key==(row.sheet_id,row.sheet_number))
        def build(form):
            form.combo('plate','Levha',list(choices),current)
            form.text('x','Parça orijini X (mm)',str(row.x))
            form.text('y','Parça orijini Y (mm)',str(row.y))
            form.text('angle','Dönüş (°)',str(row.angle))
            if part.allow_mirror:
                form.check('mirrored','Aynalı yerleşim',row.mirrored)

        def parse(form):
            sheet,number_on_sheet = choices[form.value('plate')]
            return replace(row,sheet_id=sheet,sheet_number=number_on_sheet,
                           x=number(form.value('x'),'X',minimum=-inf),y=number(form.value('y'),'Y',minimum=-inf),
                           angle=number(form.value('angle'),'Dönüş',minimum=-inf)%360,
                           mirrored=form.value('mirrored') if part.allow_mirror else False)

        candidate = self._ask('Kopyanın konumu',build,parse)
        if candidate is not None:
            self.apply(candidate,previous=row)

    def rotate_copy(self):
        row = self.selected_row()
        if row is not None:
            try:
                self.apply(rotated_copy(self.page.project,row),previous=row)
            except ValueError as error:
                self.page.set_status(str(error),True)

    def remove_copy(self):
        row = self.selected_row()
        if row is not None:
            self.apply(None,previous=row)

    def command(self, command):
        actions = {'rotate':self.rotate_copy,'remove':self.remove_copy,'add':self.arm_copy,
                   'undo':self.undo,'redo':self.redo}
        if command in actions:
            actions[command]()
        elif command=='cancel':
            self.placing = None
            self.update_controls()
            self.page.set_status('Yerleştirme aracı kapatıldı.')
        else:
            steps = {'left':(-1,0),'right':(1,0),'up':(0,1),'down':(0,-1)}
            dx,dy = steps[command.removesuffix('10')]
            scale = 10 if command.endswith('10') else 1
            self.move(self.selected,dx*scale,dy*scale)

    def apply(self, row, *, previous=None):
        page = self.page
        if not self.active or page.busy or page.jobs.busy or row==previous or self._recorded():
            return
        if page.project.fingerprint()!=self.signature:
            self.past.clear(); self.future.clear()
            self.signature = page.project.fingerprint()
        old = page.result or layout(page.project,[])
        rows = list(old.placements)
        if previous is None:
            rows.append(row)
        elif row is None:
            rows.remove(previous)
        else:
            rows[rows.index(previous)] = row
        candidate = layout(page.project,rows)
        try:
            totals = calculate(page.project,candidate,complete=False)
        except ValueError as error:
            return page.set_status(str(error),True)
        self.past.append((old,self.key,self.selected))
        self.past = self.past[-50:]
        self.future.clear()
        page.price_candidate = None
        page.price_timer.stop()
        key = (row.sheet_id,row.sheet_number) if row is not None else self.key
        selected = (row.part_id,row.instance) if row is not None else None
        self._show(candidate,key,selected,totals)

    def _show(self, result, key, selected, totals=None):
        self.key,self.selected,self.placing = key,selected,None
        self.page.preferred_sheet = key
        self.page.show_result(result,totals)
        self.page.canvas.setFocus()

    def _restore(self, history, other):
        page = self.page
        if not history or page.busy or not self.active:
            return
        if self.signature!=page.project.fingerprint() or self._recorded():
            self.past.clear(); self.future.clear()
            self.update_controls()
            return page.set_status('Proje değiştiği için yerleşim geçmişi sıfırlandı.')
        other.append((page.result,self.key,self.selected))
        self._show(*history.pop())

    def undo(self):
        self._restore(self.past,self.future)

    def redo(self):
        self._restore(self.future,self.past)
