"""Açık SolidWorks oturumuna bağlanma yardımcıları.

"SldWorks.Application" yalnız en son kaydedilen SolidWorks sürümünü gösterir. Birden fazla
sürüm kuruluysa ya da kayıt eski kaldıysa açık oturum (ör. 2023 = sürüm 31) bu adla
bulunamaz (MK_E_UNAVAILABLE, -2147221021). Bu yüzden sırayla:

1. sürümsüz ProgID,
2. Running Object Table'da CLSID'i bir SldWorks.Application(.NN) ProgID'ine ait her kayıt

denenir. Hiçbiri yoksa neden kullanıcıya açıkça söylenir: SolidWorks kapalı, hâlâ açılıyor
ya da biri yönetici olarak çalıştığı için Windows iki programı birbirinden ayırıyor.
"""

PROGID = 'SldWorks.Application'


def connect_to_solidworks(*, raw=False):
    """Çalışan SolidWorks oturumuna bağlan."""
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
            return pythoncom.GetActiveObject(PROGID).QueryInterface(pythoncom.IID_IDispatch)
        return win32com.client.GetActiveObject(PROGID)
    except Exception as error:
        first_error = error
    # The generic ProgID may name another installed version: any running SolidWorks class.
    try:
        import pythoncom
        active = _from_running_object_table(pythoncom)
    except Exception:
        active = None
    if active is not None:
        return _wrap(active, raw)
    raise RuntimeError(
        'SolidWorks açık değil veya oturuma bağlanılamadı. ' + diagnose() + '\n' + str(first_error)
    ) from first_error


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


def _from_running_object_table(pythoncom):
    """Any running SolidWorks, whatever version its COM class was registered under."""
    table = pythoncom.GetRunningObjectTable()
    context = pythoncom.CreateBindCtx(0)
    for moniker in table.EnumRunning():
        try:
            name = moniker.GetDisplayName(context, None)
        except Exception:
            continue
        if not name.startswith('!{'):
            continue
        clsid = name[1:39]
        if _progid_of(clsid).casefold().startswith(PROGID.casefold()):
            return table.GetObject(moniker)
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
