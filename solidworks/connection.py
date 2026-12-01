"""Açık SolidWorks oturumuna bağlanma yardımcıları.

"SldWorks.Application" yalnız en son kaydedilen SolidWorks sürümünü gösterir. Birden fazla
sürüm kuruluysa ya da kayıt eski kaldıysa açık oturum (ör. 2023 = sürüm 31) bu adla
bulunamaz (MK_E_UNAVAILABLE, -2147221021). Bu yüzden sırayla:

1. seçili süreç varsa SolidWorks_PID kayıt adı,
2. sürümsüz ProgID,
3. Running Object Table'da süreç veya SldWorks.Application(.NN) sınıf kayıtları

denenir. Hiçbiri yoksa neden kullanıcıya açıkça söylenir: SolidWorks kapalı, hâlâ açılıyor
ya da biri yönetici olarak çalıştığı için Windows iki programı birbirinden ayırıyor.
"""

import re

from .compatibility import TARGET_YEARS, release

PROGID = 'SldWorks.Application'
SESSION_PREFIX = 'SolidWorks_PID_'      # each running SolidWorks registers this item moniker in the ROT

# Birden fazla SolidWorks açıkken kullanıcının seçtiği oturum (süreç kimliği); None = otomatik.
_chosen_pid = None


def choose_session(pid):
    """Sonraki bütün bağlantılar bu SolidWorks sürecine gitsin; None otomatik seçime döner."""
    global _chosen_pid
    _chosen_pid = int(pid) if pid else None


def chosen_session():
    return _chosen_pid


def connect_to_solidworks(*, raw=False, process_id=None, year=None):
    """Use the chosen session, or an explicitly requested process/release."""
    if process_id is not None and (type(process_id) is not int or process_id <= 0):
        raise ValueError('SolidWorks işlem kimliği pozitif bir tamsayı olmalı.')
    if year is not None and (type(year) is not int or year not in TARGET_YEARS):
        raise ValueError('SolidWorks sürümü 2022–2026 arasında olmalı.')
    if _chosen_pid is not None and process_id is None:
        chosen = _connect_chosen(raw)
        if chosen is not None:
            if not _matches(chosen, None, year):
                raise RuntimeError('Seçilen SolidWorks oturumunun sürümü istenen sürümle eşleşmiyor.')
            return chosen
        # A still-running selection without an item moniker must also constrain
        # the generic/CLSID fallback (older installations can omit the item).
        process_id = _chosen_pid
    try:
        if raw:
            import pythoncom
        else:
            import win32com.client
    except ImportError as error:
        raise RuntimeError(
            "SolidWorks bağlantısı için pywin32 paketi gerekli. "
            "PyCharm terminalinde .venv\\Scripts\\python.exe -m pip install pywin32 komutunu çalıştırın."
        ) from error

    try:
        if raw:
            # Avoid win32com's automatic MakePy/type-info wrapping for callers
            # that invoke the published dual interfaces explicitly.
            application = pythoncom.GetActiveObject(PROGID).QueryInterface(pythoncom.IID_IDispatch)
        else:
            application = win32com.client.GetActiveObject(PROGID)
        if _matches(application, process_id, year):
            return application
        first_error = RuntimeError('Sürümsüz COM kaydı istenen SolidWorks oturumuna ait değil.')
    except Exception as error:
        first_error = error
    # The generic ProgID may name another installed version: any running SolidWorks class.
    try:
        import pythoncom
        active = (_from_running_object_table(pythoncom, process_id=process_id, year=year)
                  if process_id is not None or year is not None else _from_running_object_table(pythoncom))
    except Exception:
        active = None
    if active is not None:
        return _wrap(active, raw)
    if process_id is not None or year is not None:
        target = (' '+str(year) if year is not None else '')+(' · PID '+str(process_id) if process_id is not None else '')
        raise RuntimeError('İstenen açık SolidWorks oturumu bulunamadı'+target+'.') from first_error
    raise RuntimeError(
        'SolidWorks açık değil veya oturuma bağlanılamadı. ' + diagnose() + '\n' + str(first_error)
    ) from first_error


def _connect_chosen(raw):
    """Seçili oturuma bağlan. Oturum kapandıysa ve tek SolidWorks kaldıysa otomatiğe dön (None);
    başka biri yerine yanlış montajda çalışmamak için birden fazla oturum varken hata ver."""
    global _chosen_pid
    pid = _chosen_pid
    running = _solidworks_pids()
    if pid not in running:
        if len(running) > 1:
            raise RuntimeError('Seçtiğiniz SolidWorks oturumu kapanmış. Sağ alttaki SolidWorks düğmesinden '
                               'çalışmak istediğiniz oturumu yeniden seçin.')
        _chosen_pid = None
        return None
    import pythoncom
    table = pythoncom.GetRunningObjectTable()
    context = pythoncom.CreateBindCtx(0)
    wanted = f'{SESSION_PREFIX}{pid}'
    for moniker in table.EnumRunning():
        try:
            name = moniker.GetDisplayName(context, None)
        except Exception:
            continue
        if name.lstrip('!') == wanted:
            return _wrap(table.GetObject(moniker), raw)
    if len(running) == 1:
        return None                     # older versions may not register per-process; the only one is the right one
    raise RuntimeError(f'Seçtiğiniz SolidWorks oturumu (PID {pid}) bağlantıyı kabul etmedi. SolidWorks henüz '
                       'açılıyorsa bekleyin; sürerse sağ alttan başka bir oturum seçin. ' + diagnose())


# ---- running sessions for the picker ----------------------------------------------------------
def list_sessions():
    """Açık SolidWorks süreçleri: [{'pid', 'title', 'document', 'version'}], COM kullanmadan (pencere başlığından)."""
    pids = _solidworks_pids()
    titles = _window_titles(set(pids))
    sessions = []
    for pid in pids:
        title = titles.get(pid, '')
        sessions.append(dict(pid=pid, title=title, **_describe(title)))
    return sessions


def session_label(session):
    """Menüde ve durum çubuğunda gösterilecek kısa ad."""
    name = session.get('document') or 'Belge açık değil'
    version = session.get('version')
    return f"{name} · SolidWorks {version}" if version else name


def _describe(title):
    """'SOLIDWORKS Professional 2023 SP1.0 - [MONTAJ.SLDASM *]' -> belge ve sürüm."""
    import re
    document = ''
    head, separator, tail = title.partition(' - [')
    if separator and tail.rstrip().endswith(']'):
        document = tail.rstrip()[:-1].replace(' *', '').strip()   # '*' = kaydedilmemiş değişiklik işareti
    version = re.search(r'\b(20\d\d)\b', title)
    return dict(document=document, version=version.group(1) if version else '')


def _window_titles(pids):
    """Her SolidWorks sürecinin en uzun görünür üst pencere başlığı (ana pencere)."""
    titles = {}
    if not pids:
        return titles
    try:
        import ctypes
        from ctypes import wintypes
        user = ctypes.windll.user32
    except Exception:
        return titles
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def visit(hwnd, _):
        if not user.IsWindowVisible(hwnd) or user.GetWindow(hwnd, 4):     # 4 = GW_OWNER: skip dialogs
            return True
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids:
            length = user.GetWindowTextLengthW(hwnd)
            if length:
                buffer = ctypes.create_unicode_buffer(length + 1)
                user.GetWindowTextW(hwnd, buffer, length + 1)
                if len(buffer.value) > len(titles.get(pid.value, '')):
                    titles[pid.value] = buffer.value
        return True

    try:
        user.EnumWindows(callback_type(visit), 0)
    except Exception:
        pass
    return titles


def _wrap(active, raw):
    import pythoncom
    dispatch = active.QueryInterface(pythoncom.IID_IDispatch)
    if raw:
        # Avoid win32com's automatic MakePy/type-info wrapping for callers
        # that invoke the published dual interfaces explicitly.
        return dispatch
    import win32com.client
    return win32com.client.Dispatch(dispatch)


def _progid_of(clsid):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, f'CLSID\\{clsid}\\ProgID') as key:
            return str(winreg.QueryValue(key, None) or '')
    except OSError:
        return ''


def _com_value(active, name):
    dispatch = getattr(active, '_oleobj_', active)
    # ROT.GetObject returns IUnknown. Query IDispatch before reading identity;
    # GetActiveObject wrappers and test objects may already expose the member.
    if not hasattr(dispatch, 'GetIDsOfNames') and not hasattr(active, name):
        import pythoncom
        dispatch = active.QueryInterface(pythoncom.IID_IDispatch)
    if hasattr(dispatch, 'GetIDsOfNames') and hasattr(dispatch, 'Invoke'):
        return dispatch.Invoke(dispatch.GetIDsOfNames(0, name), 0, 1, True)
    value = getattr(active, name)
    return value() if callable(value) else value


def _matches(active, process_id, year):
    try:
        return ((process_id is None or _com_value(active, 'GetProcessID') == process_id)
                and (year is None or release(_com_value(active, 'RevisionNumber')).year == year))
    except Exception:
        return False


def _from_running_object_table(pythoncom, *, process_id=None, year=None):
    """Any running SolidWorks, whatever version its COM class was registered under."""
    table = pythoncom.GetRunningObjectTable()
    context = pythoncom.CreateBindCtx(0)
    for moniker in table.EnumRunning():
        try:
            name = moniker.GetDisplayName(context, None)
        except Exception:
            continue
        pid_name = re.fullmatch(r'!?SolidWorks_PID_([1-9][0-9]*)', name, re.IGNORECASE)
        if pid_name:
            if process_id is not None and int(pid_name[1]) != process_id:
                continue
        elif name.startswith('!{'):
            clsid = name[1:39]
            if not re.fullmatch(r'SldWorks\.Application(?:\.[0-9]+)?', _progid_of(clsid), re.IGNORECASE):
                continue
        else:
            continue
        try:
            active = table.GetObject(moniker)
            if _matches(active, process_id, year):
                return active
        except Exception:
            continue
    return None


# ---- explanation when nothing is found ------------------------------------------------------
def diagnose():
    """One sentence the user can act on."""
    pids = _solidworks_pids()
    if not pids:
        return 'SolidWorks çalışmıyor; açın ve açılış tamamlanınca tekrar deneyin.'
    self_elevated, other_elevated = _is_elevated(), _process_elevated(pids[0])
    if other_elevated is not None and other_elevated != self_elevated:
        who = 'SolidWorks yönetici olarak, GOKWORKS normal' if other_elevated else 'GOKWORKS yönetici olarak, SolidWorks normal'
        return (f'SolidWorks açık ama bağlanılamadı: {who} çalışıyor; Windows bu iki programı birbirinden ayırır. '
                'İkisini de aynı şekilde açın (ikisi de normal ya da ikisi de "Yönetici olarak çalıştır").')
    return ('SolidWorks açık ama bağlantıyı kabul etmedi. SolidWorks henüz açılıyorsa bekleyin; açık bir lisans '
            've hoş geldiniz penceresi varsa kapatın. Sürerse SolidWorks\'ü kapatıp yeniden açın.')


def _solidworks_pids():
    import subprocess
    try:
        output = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq SLDWORKS.exe', '/FO', 'CSV', '/NH'],
                                capture_output=True, text=True, timeout=10,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
    except Exception:
        return []
    pids = []
    for line in output.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) > 1 and parts[0].casefold() == 'sldworks.exe' and parts[1].isdigit():
            pids.append(int(parts[1]))
    return pids


def _is_elevated():
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _process_elevated(pid):
    """True / False, or None when it cannot be told; denied token access from a normal process means elevated."""
    try:
        import ctypes
        from ctypes import wintypes
    except Exception:
        return None
    kernel, advapi = ctypes.windll.kernel32, ctypes.windll.advapi32
    process = kernel.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:
        return None
    try:
        token = wintypes.HANDLE()
        if not advapi.OpenProcessToken(process, 0x0008, ctypes.byref(token)):   # TOKEN_QUERY
            return True if not _is_elevated() else None
        try:
            elevation, size = wintypes.DWORD(), wintypes.DWORD()
            if not advapi.GetTokenInformation(token, 20, ctypes.byref(elevation), 4, ctypes.byref(size)):
                return None                                     # 20 = TokenElevation
            return bool(elevation.value)
        finally:
            kernel.CloseHandle(token)
    finally:
        kernel.CloseHandle(process)
