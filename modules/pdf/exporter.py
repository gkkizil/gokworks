"""Çizim dosyalarını, dosya bazında sonuç bildirerek PDF dosyalarına aktarır."""

import os
from pathlib import Path
from uuid import uuid4

try:
    import pythoncom
    import win32com.client
    import win32com.client.dynamic
except ImportError:
    pythoncom = None
    win32com = None

from solidworks.connection import connect_to_solidworks

DRAWING = 3
SILENT = 1
SAVE_REFERENCED = 4  # swSaveAsOptions_SaveReferenced: parts changed with the drawing
PDF_DATA = 1
ALL_SHEETS = 1
SPECIFIED_SHEETS = 3
DONT_REBUILD = 1
ALREADY_OPEN = 128  # swFileLoadWarning_e.swFileLoadWarning_AlreadyOpen


def read_com_value(document, member_name):
    value = getattr(document, member_name)
    if hasattr(value, "_oleobj_"):
        return value
    return value() if callable(value) else value


def _late_bound(value):
    # Cached makepy wrappers infer BYREF types; explicit VARIANT outputs
    # require dynamic calls, including the nested ModelDocExtension.SaveAs.
    return win32com.client.dynamic.DumbDispatch(value) if hasattr(value, "_oleobj_") else value


def _document_name(model):
    return read_com_value(model, "GetPathName") or read_com_value(model, "GetTitle")


def _path_key(path):
    return os.path.abspath(str(path)).replace("\\", "/").lower() if path else ""


def _drawing_api(model):
    if hasattr(model, "GetSheetNames"):
        return model
    for interface in ("IDrawingDoc", "DrawingDoc"):
        try:
            drawing = win32com.client.CastTo(model, interface)
            if hasattr(drawing, "GetSheetNames"):
                return drawing
        except Exception:
            continue
    raise RuntimeError("SolidWorks teknik resim API'sine (IDrawingDoc) erişilemiyor.")


def find_drawings(source_folder, include_subfolders, stop_event=None):
    source = Path(source_folder)
    if not source.is_dir():
        raise ValueError("Kaynak klasörü bulunamadı.")
    drawings = []

    def scan_error(error):
        raise OSError(f"Klasör okunamadı: {error.filename}") from error

    for current, folders, filenames in os.walk(source, onerror=scan_error):
        if stop_event is not None and stop_event.is_set():
            break
        folders.sort(key=str.casefold)
        for filename in filenames:
            if filename.casefold().endswith(".slddrw") and not filename.startswith("~$"):
                drawings.append(str(Path(current) / filename))
        if not include_subfolders:
            break
    return sorted(drawings, key=str.casefold)


def pdf_destination(drawing, source, output):
    return Path(output) / Path(drawing).relative_to(source).with_suffix(".pdf")


def _com_success(value):
    return bool(value[0] if isinstance(value, tuple) else value)


def _out_integer():
    return win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)


def _save_error(errors, warnings):
    # swFileSaveError_e is a bit mask, distinct from the file-load error enum.
    meanings = {
        1: 'genel kayıt hatası (swGenericSaveError)', 2: 'salt okunur kayıt',
        4: 'boş dosya adı', 8: 'dosya adında @ işareti', 16: 'dosya kilitli',
        32: 'kayıt biçimi kullanılamıyor', 64: 'yeniden oluşturma hatası',
        128: 'üzerine yazmaya izin verilmedi', 256: 'geçersiz dosya uzantısı',
        512: 'kayıt seçimi yok', 1024: 'uyumsuz eDrawings sürümü',
        2048: 'dosya yolu çok uzun; çıktı yolunu kısaltın',
        4096: 'bu belge için kayıt desteklenmiyor',
        8192: 'önce model referanslarının kaydedilmesi gerekiyor',
        16384: 'ayrılmış teknik resim kaydı desteklenmiyor',
    }
    descriptions = [text for bit, text in meanings.items() if errors & bit]
    return f'hata kodu: {errors} ({", ".join(descriptions) or "nedeni bildirilmedi"}); uyarı kodu: {warnings}'


def _save_drawing(model):
    """Save a drawing this export opened, with its referenced models, silently (Save3).

    Opening/rebuilding a drawing for PDF often marks it (and its parts) modified; closing it
    then shows SolidWorks' modal "Save Modified Documents" dialog and blocks the batch.
    Only used when the user leaves "save drawings after export" on. Returns True if saved.
    """
    model = _late_bound(model)
    if not read_com_value(model, 'GetSaveFlag'):
        return False
    if read_com_value(model, 'IsOpenedReadOnly'):
        raise RuntimeError('teknik resim salt okunur açıldı')
    errors, warnings = _out_integer(), _out_integer()
    if hasattr(model, '_FlagAsMethod'):
        model._FlagAsMethod('Save3')
    result = model.Save3(SILENT | SAVE_REFERENCED, errors, warnings)
    if isinstance(result, tuple) and len(result) == 3:
        ok, error_code, warning_code = result
    else:
        ok, error_code, warning_code = _com_success(result), errors.value, warnings.value
    if not ok or error_code:
        raise RuntimeError(_save_error(error_code or 0, warning_code or 0))
    if read_com_value(model, 'GetSaveFlag'):
        raise RuntimeError('kayıttan sonra belge hâlâ değiştirilmiş görünüyor')
    return True


def _save_pdf(app, model, drawing, temporary, names, mark, stop_event):
    """Prefer SaveAs3; retry a generic failure once with explicit named sheets.

    Both routes export every sheet. Never fall back to an unconfigured SaveAs4
    or a current-sheet-only export. No native CAD save or global preference edit.
    """
    extension = data = save = None
    try:
        extension = _late_bound(read_com_value(model, 'Extension'))
        modern = getattr(extension, 'SaveAs3', None)
        attempts = [(modern, 'SaveAs3' if modern is not None else 'SaveAs', ALL_SHEETS),
                    (None, 'SaveAs', SPECIFIED_SHEETS)]
        failures = []
        for index, (save, method, scope) in enumerate(attempts, 1):
            if index > 1:
                if stop_event is not None and stop_event.is_set():
                    break
                mark('retry_pdf', method=method, attempt=index)
                temporary.unlink(missing_ok=True)  # Only our unpublished partial PDF.
            mark('pdf_options', method=method, attempt=index)
            data = _late_bound(app.GetExportFileData(PDF_DATA))
            if data is None:
                raise RuntimeError('PDF dışa aktarma ayarları alınamadı.')
            sheets = win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_BSTR, tuple(names))
            if not _com_success(data.SetSheets(scope, sheets)):
                failures.append(f'{method}: teknik resmin tüm sayfaları seçilemedi')
                continue
            data.ViewPdfAfterSaving = False
            data.ExportAs3D = False
            active = read_com_value(app, 'ActiveDoc')
            active_path = read_com_value(active, 'GetPathName') if active is not None else ''
            active = None
            if _path_key(active_path) != _path_key(drawing):
                raise RuntimeError('Aktif SolidWorks belgesi kaynak teknik resim değil; aktarım yapılmadı.')
            errors, warnings = _out_integer(), _out_integer()
            mark('save_pdf', method=method, attempt=index)
            try:
                if save is not None:
                    advanced = win32com.client.VARIANT(pythoncom.VT_DISPATCH, None)
                    saved = save(str(temporary), 0, SILENT, data, advanced, errors, warnings)
                else:
                    saved = extension.SaveAs(str(temporary), 0, SILENT, data, errors, warnings)
            except Exception as error:
                code = getattr(error, 'hresult', 0)
                hresult = code & 0xffffffff if isinstance(code, int) else 0
                if save is None or hresult not in (0x80004001, 0x80020003, 0x80020006):
                    raise
                failures.append(f'{method}: API bu sürümde kullanılamıyor (0x{hresult:08X})')
                continue
            if _com_success(saved) and not errors.value:
                return warnings.value, index > 1
            failures.append(f'{method}: {_save_error(errors.value, warnings.value)}')
            # Permission/lock/format/path errors need their actual cause fixed.
            # Repeating them cannot make a valid PDF and can delay cancellation.
            if errors.value not in (0, 1):
                break
        raise RuntimeError('PDF kaydedilemedi. '+ '; '.join(failures)+f'. Kayıt yolu: {temporary.parent}')
    finally:
        # Bound methods also hold their owning COM extension alive.
        extension = data = save = modern = model = app = None
        attempts = []


def _validate_pdf(path):
    if not path.is_file():
        raise RuntimeError("SolidWorks PDF dosyasını oluşturmadı.")
    with path.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            raise RuntimeError("Oluşturulan dosya geçerli bir PDF başlığı içermiyor.")
        size = path.stat().st_size
        stream.seek(max(0, size - 1024))
        if size < 16 or not stream.read().rstrip().endswith(b"%%EOF"):
            raise RuntimeError("PDF dosyası eksik veya dosya sonu bulunamadı.")


def export_one_drawing(app, drawing, destination, overwrite, *, checkpoint=None, stop_event=None,
                       save_drawing=False):
    """Tüm sayfaları geçici PDF dosyasına aktar; başarılı dosyayı hedefe taşı."""
    destination = Path(destination)
    if destination.exists():
        if not destination.is_file():
            return "error", "PDF çıktı yolu bir dosya değil."
        if not overwrite:
            return "skipped", "PDF zaten var."
    # Use an ordinary short PDF basename, including for native PDF translators.
    temporary = destination.with_name(f"gokworks-{uuid4().hex}.pdf")
    temporary_owned = False
    opened_here = False
    model = None
    previous_name = None
    activated_here = False
    data = extension = active = activated = drawing_api = previous = None
    notes = []
    mark = checkpoint or (lambda *args, **kwargs: None)
    try:
        mark('prepare_pdf', output=str(destination))
        destination.parent.mkdir(parents=True, exist_ok=True)
        # Diagnose filesystem failures before entering SolidWorks. Do not leave
        # an empty file for the native exporter to treat as an existing output.
        with temporary.open('xb'):
            temporary_owned = True
            mark('prepare_pdf', temporary=str(temporary), output=str(destination))
        temporary.unlink()
        app = _late_bound(app)
        previous = read_com_value(app, "ActiveDoc")
        if previous is not None:
            previous_name = _document_name(previous)
        previous = None
        mark('open_document')
        model = app.GetOpenDocumentByName(str(drawing))
        if model is None:
            errors, warnings = _out_integer(), _out_integer()
            model = app.OpenDoc6(str(drawing), DRAWING, SILENT, "", errors, warnings)
            # Warning 128 is swFileLoadWarning_AlreadyOpen: retain user ownership.
            opened_here = model is not None and not (warnings.value & ALREADY_OPEN)
            activated_here = model is not None  # Opening may also change ActiveDoc.
            if model is None or errors.value:
                raise RuntimeError(f"Çizim açılamadı. SolidWorks hata kodu: {errors.value}")
            if warnings.value:
                notes.append(f"Açma uyarısı: {warnings.value}")
        if read_com_value(model, "GetType") != DRAWING:
            raise RuntimeError("Dosya bir teknik resim değil.")
        if _path_key(read_com_value(model, "GetPathName")) != _path_key(drawing):
            raise RuntimeError("SolidWorks istenen teknik resim yerine farklı belge döndürdü; aktarım yapılmadı.")

        drawing_api = _drawing_api(model)
        names = read_com_value(drawing_api, "GetSheetNames")
        if isinstance(names, str):
            names = (names,)
        if not names:
            raise RuntimeError("Çizimde PDF dosyasına aktarılacak sayfa bulunamadı.")
        mark('activate_document')
        active = read_com_value(app, "ActiveDoc")
        model_name = _document_name(model)
        if active is None or os.path.normcase(_document_name(active)) != os.path.normcase(model_name):
            errors = _out_integer()
            activated = app.ActivateDoc3(model_name, False, DONT_REBUILD, errors)
            activated_here = True
            if activated is None or errors.value:
                raise RuntimeError(f"Teknik resim etkinleştirilemedi. SolidWorks hata kodu: {errors.value}")
            if _path_key(read_com_value(activated, "GetPathName")) != _path_key(drawing):
                raise RuntimeError("SolidWorks farklı bir belgeyi etkinleştirdi; aktarım yapılmadı.")
        active = read_com_value(app, "ActiveDoc")
        if active is None or _path_key(read_com_value(active, "GetPathName")) != _path_key(drawing):
            raise RuntimeError("Aktif SolidWorks belgesi kaynak teknik resim değil; aktarım yapılmadı.")
        save_warning, retried = _save_pdf(app, model, drawing, temporary, names, mark, stop_event)
        mark('validate_pdf')
        _validate_pdf(temporary)
        if save_warning:
            notes.append(f"Kaydetme uyarısı: {save_warning}")
        if retried:
            notes.append('Uyumlu PDF kayıt yöntemi kullanıldı.')
        try:
            mark('publish_pdf')
            if overwrite:
                os.replace(temporary, destination)
            elif os.name == "nt":
                # Windows rename mevcut dosyanın üzerine yazmaz.
                os.rename(temporary, destination)
            else:
                os.link(temporary, destination)
                temporary.unlink()
            status, detail = "success", "Tüm sayfalar aktarıldı."
        except FileExistsError:
            status, detail = "skipped", "Aktarım sırasında aynı isimli PDF oluşturuldu."
    except Exception as error:
        status, detail = "error", str(error)
    finally:
        # Yalnızca bu çağrının ürettiği benzersiz geçici dosya temizlenir.
        try:
            if temporary_owned:
                temporary.unlink(missing_ok=True)
        except OSError as error:
            notes.append(f"Geçici PDF temizlenemedi: {error}")
        keep_open = False
        if opened_here and model is not None and save_drawing:
            try:
                mark('save_drawing')
                if _save_drawing(model):
                    notes.append('Teknik resim kaydedildi.')
            except Exception as error:
                # A dirty document must not reach CloseDoc: it would open the modal save dialog.
                keep_open = True
                notes.append(f'Teknik resim kaydedilemedi ({error}); SolidWorks\'te açık bırakıldı.')
        if opened_here and model is not None and not keep_open:
            try:
                title = read_com_value(model, "GetTitle")
                # Drop child interfaces while the document and COM apartment
                # still exist. No wrapper should outlive our CloseDoc call.
                data = extension = active = activated = drawing_api = model = None
                mark('close_document')
                app.CloseDoc(title)
            except Exception as error:
                notes.append(f"Çizim kapatılamadı: {error}")
        data = extension = active = activated = drawing_api = model = previous = None
        if previous_name and (opened_here or activated_here):
            try:
                mark('restore_document')
                errors = _out_integer()
                restored = app.ActivateDoc3(previous_name, False, DONT_REBUILD, errors)
                if restored is None or errors.value:
                    raise RuntimeError(f"SolidWorks hata kodu: {errors.value}")
                restored = None
            except Exception as error:
                notes.append(f"Önceki belge etkinleştirilemedi: {error}")
    if notes:
        detail = "; ".join([detail, *notes])
    return status, detail


def export_drawings(source_folder, output_folder, include_subfolders,
                    overwrite_existing, events, stop_event=None, *, checkpoint=None, drawings=None, process_id=None,
                    save_drawings=False):
    """Arayüz kuyruğuna durum, sonuç ve bitiş olayları gönder.

    drawings verilirse (aktif montaj taraması) klasör taranmaz; bu teknik resimler çıktı
    klasörüne yan yana kaydedilir.
    """
    summary = {"state": "completed", "total": 0, "processed": 0,
               "succeeded": 0, "skipped": 0, "failed": 0, "error": ""}
    initialized = False
    app = None
    mark = checkpoint or (lambda *args, **kwargs: None)
    try:
        mark('scan')
        source = Path(source_folder).resolve()
        output = Path(output_folder).resolve()
        listed = drawings is not None
        if listed:
            from .assembly import flat_destinations
            drawings = [str(Path(d)) for d in drawings]
            missing = [d for d in drawings if not Path(d).is_file()]
            if missing:
                raise ValueError(f"Teknik resim artık bulunamıyor: {missing[0]}. Aktif montajı yeniden tarayın.")
            destinations = flat_destinations(drawings, output)
        else:
            events.put(("phase", "Teknik resimler taranıyor…"))
            drawings = find_drawings(source, include_subfolders, stop_event)
        summary["total"] = len(drawings)
        events.put(("files", drawings))
        events.put(("total", len(drawings)))
        if stop_event is not None and stop_event.is_set():
            summary["state"] = "cancelled"
            return
        if not drawings:
            summary["state"] = "empty"
            events.put(("log", "Aktarılacak teknik resim yok." if listed else "Kaynak klasörde .SLDDRW dosyası bulunamadı."))
            return
        if pythoncom is None or win32com is None:
            raise RuntimeError("pywin32 kurulu değil. Projenin bağımlılıklarını yükleyin.")
        output.mkdir(parents=True, exist_ok=True)
        if not output.is_dir():
            raise ValueError("PDF kayıt yolu bir klasör değil.")
        pythoncom.CoInitialize()
        initialized = True
        events.put(("phase", "SolidWorks'e bağlanılıyor…"))
        mark('connect')
        app = connect_to_solidworks(process_id=process_id) if process_id is not None else connect_to_solidworks()
        events.put(("log", f"{len(drawings)} teknik resim bulundu. Her teknik resmin tüm sayfaları tek PDF dosyasına aktarılacak."))

        for index, drawing in enumerate(drawings, 1):
            if stop_event is not None and stop_event.is_set():
                summary["state"] = "cancelled"
                break
            target = destinations[drawing] if listed else pdf_destination(drawing, source, output)
            mark('drawing', index=index)
            events.put(("current", drawing))
            options = {'save_drawing': True} if save_drawings else {}
            if checkpoint is not None:
                options['checkpoint'] = checkpoint
            if stop_event is not None:
                options['stop_event'] = stop_event
            status, detail = export_one_drawing(app, drawing, target, overwrite_existing, **options)
            counter = {"success": "succeeded", "skipped": "skipped", "error": "failed"}[status]
            summary[counter] += 1
            summary["processed"] = index
            events.put(("result", {"source": drawing, "output": str(target),
                                    "status": status, "detail": detail}))
            events.put(("counts", dict(summary)))
            events.put(("progress", (index, len(drawings))))
    except Exception as error:
        summary["state"] = "error"
        summary["error"] = str(error)
        events.put(("log", f"İşlem durdu: {error}"))
    finally:
        try:
            if initialized:
                mark('release_application')
                app = None
                mark('uninitialize_com')
                pythoncom.CoUninitialize()
        except Exception as error:
            message = f"SolidWorks bağlantısı temizlenemedi: {error}"
            summary["state"] = "error"
            summary["error"] = "; ".join(filter(None, (summary["error"], message)))
            events.put(("log", message))
        finally:
            events.put(("done", summary))
