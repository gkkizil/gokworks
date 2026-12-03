"""Shared sheet definitions in the existing atomic user-preference store.

Project files remain independent. Only explicit stock/material edits update
the library; loading a historical project never replaces it.
"""
from copy import deepcopy
from dataclasses import replace
import re

from shared.materials import same_material
from .materials import new_project
from .models import Material,Project,Sheet,number


KEY = 'nesting_stock_library'
_MISSING = object()


def receipts(value):
    keys = value.get('cut_receipts',[])
    if (not isinstance(keys,list) or any(not isinstance(key,str) or not re.fullmatch('[0-9a-f]{32}',key)
                                        for key in keys) or len(set(keys))!=len(keys)):
        raise ValueError('Kesim fişi listesi geçersiz.')
    return keys


def decode(value):
    try:
        if (not isinstance(value,dict) or type(value.get('version')) is not int or value['version']!=1
                or not isinstance(value.get('materials'),list) or not isinstance(value.get('sheets'),list)
                or len(value['materials'])>10000 or len(value['sheets'])>10000):
            raise ValueError('Stok kayıt biçimi geçersiz.')
        receipts(value)
        materials=[Material(**row) for row in value['materials']]
        sheets=[Sheet(**row) for row in value['sheets']]
        for material in materials:
            if not all(isinstance(v,str) and v for v in (material.id,material.name)) or not isinstance(material.source,str):
                raise ValueError('Malzeme adı/kimliği geçersiz.')
            material.density=number(material.density,'Yoğunluk',positive=True)
        for sheet in sheets:
            if not all(isinstance(v,str) and v for v in (sheet.id,sheet.name,sheet.material)):
                raise ValueError('Sac adı/kimliği geçersiz.')
            for key in ('width','height','thickness'):
                setattr(sheet,key,number(getattr(sheet,key),key,positive=True))
            for key in ('price_kg','price_sheet'):
                setattr(sheet,key,number(getattr(sheet,key),key))
        project=Project(materials=materials,sheets=sheets)
        project.validate(require_work=False)
        return project
    except (ValueError,TypeError,KeyError,AttributeError) as error:
        raise ValueError('Kalıcı sac stoğu okunamadı: '+str(error)) from error


class StockLibrary:
    def __init__(self,settings,ledger=None):
        # ledger: callable returning a SheetLedger (T1), opened on first use; None = no mirror.
        self.settings=settings;self._ledger_factory=ledger;self._ledger=None;self.ledger_error=''

    def ledger(self):
        if self._ledger is None and self._ledger_factory is not None:
            self._ledger=self._ledger_factory()
            try:self._ledger.migrate(self.read())
            except ValueError:self._ledger.migrate(None)
        return self._ledger

    def _mirror(self,action):
        """Write the ledger after the settings commit; a failure is reported, never hidden."""
        self.ledger_error=''
        try:
            ledger=self.ledger()
            if ledger is not None:action(ledger)
        except Exception as error:
            self.ledger_error=f'Sac stok defterine yazılamadı: {error}'

    def read(self):
        value=self.settings.current(KEY,_MISSING)
        return None if value is _MISSING else decode(value)

    def new_project(self):
        project=new_project();saved=self.read()
        if saved is None:return project
        materials={m.id:m for m in saved.materials}
        defaults={m.id for m in project.materials}
        project.materials=[materials.get(m.id,m) for m in project.materials]
        project.materials.extend(m for m in saved.materials if m.id not in defaults)
        project.sheets=saved.sheets
        return project

    def _snapshot(self,project):
        value = self.settings.current(KEY,_MISSING)
        if value is _MISSING:
            return Project(materials=deepcopy(project.materials),sheets=deepcopy(project.sheets)), []
        return decode(value),value.get('cut_receipts',[])

    def _payload(self,saved,keys):
        data = saved.to_data()
        value = dict(version=1,materials=data['materials'],sheets=data['sheets'])
        if keys:
            value['cut_receipts'] = keys
        decode(value)
        return value

    def remember(self,project,*,sheet=None,removed=None,material=None,previous=None):
        saved,keys = self._snapshot(project)
        if removed is not None:saved.sheets=[s for s in saved.sheets if s.id!=removed]
        if sheet is not None:
            for index,item in enumerate(saved.sheets):
                if item.id!=sheet.id:
                    continue
                if previous is not None:
                    changes = {name:value for name,value in vars(sheet).items()
                               if value!=getattr(previous,name)}
                    if 'stock' in changes and item.stock not in (previous.stock,sheet.stock):
                        raise ValueError('Stok adedi değişti. Güncel stoğu yeni projede açın.')
                    sheet = replace(item,**changes)
                saved.sheets[index] = deepcopy(sheet)
                break
            else:saved.sheets.append(deepcopy(sheet))
            material=project.material(sheet.material)
        if material is not None:
            for index,item in enumerate(saved.materials):
                if item.id==material.id:saved.materials[index]=deepcopy(material);break
            else:saved.materials.append(deepcopy(material))
        self.settings.set(KEY,self._payload(saved,keys))
        if not self.settings.flush():
            raise OSError(self.settings.last_error or 'Ayar dosyası kaydedilemedi.')
        self._mirror(lambda ledger:ledger.sync(saved.sheets))

    def has_cut(self,key,*,refresh=False):
        values = self.settings.current(KEY,{}) if refresh else self.settings.get(KEY,{})
        if not isinstance(values,dict):
            return False
        keys = receipts(values) if refresh else values.get('cut_receipts',[])
        return isinstance(keys,list) and key in keys

    def confirm_cut(self,project,plan,selected):
        """Debit occupied physical plates and add selected remnants in one write."""
        if plan.digest!=project.fingerprint():
            raise ValueError('Proje değişti. Kesim kaydını yeniden hazırlayın.')
        saved,keys = self._snapshot(project)
        if plan.key in keys:
            raise ValueError('Bu yerleşim stoğa işlendi.')
        candidates = {sheet.id:sheet for sheet in plan.remnants}
        selected = set(selected)
        if not selected.issubset(candidates):
            raise ValueError('Seçilen artık sac bulunamadı.')
        library = {sheet.id:sheet for sheet in saved.sheets}
        if selected.intersection(library):
            raise ValueError('Artık sac kimliği stokta zaten var.')
        consumed = []
        for sheet_id,quantity in plan.consumed:
            source = project.sheet(sheet_id)
            current = library.get(sheet_id)
            if (type(quantity) is not int or not 0<quantity<=source.stock or current is None
                    or current.stock<quantity
                    or (current.material != source.material and not same_material(
                        saved.material(current.material).name, project.material(source.material).name))
                    or current.thickness!=source.thickness or current.geometry_error!=source.geometry_error
                    or not current.polygon.equals(source.polygon)):
                raise ValueError(f'{source.name} · güncel stok adedi veya sac konturu kesim kaydıyla uyuşmuyor.')
            consumed.append((replace(current), quantity))
            current.stock -= quantity
        added = [sheet for sheet in plan.remnants if sheet.id in selected]
        known_materials = {material.id for material in saved.materials}
        for material in sorted({sheet.material for sheet in added} - known_materials):
            saved.materials.append(deepcopy(project.material(material)))
        saved.sheets.extend(deepcopy(added))
        updated = self._payload(saved,[*keys,plan.key])
        if not self.settings.commit(KEY,updated):
            raise OSError(self.settings.last_error or 'Kesim stoğa işlenemedi.')
        self._mirror(lambda ledger:ledger.record_cut(plan.key,consumed,added,project=project.name))
