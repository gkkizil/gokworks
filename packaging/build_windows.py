"""Build a standalone Windows executable; run on Windows with Python 3.13 x64."""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import importlib.metadata
import shutil
import argparse
import tempfile

ROOT = Path(__file__).resolve().parents[1]
# Running this file directly puts packaging/, rather than the checkout root,
# on sys.path. Local build metadata must work without a custom PYTHONPATH.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def collect_licenses():
    """Preserve wheel notices, including transitive dependencies, without code edits."""
    target = ROOT/'packaging/licenses/installed'
    target.mkdir(parents=True, exist_ok=True)
    inventory = []
    for distribution in importlib.metadata.distributions():
        name = distribution.metadata['Name']
        inventory.append(dict(name=name, version=distribution.version,
                              license=distribution.metadata.get('License-Expression') or distribution.metadata.get('License'),
                              homepage=distribution.metadata.get('Home-page')))
        for file in distribution.files or ():
            if name.lower()=='spyrrow' and file.name.endswith('.cyclonedx.json'):
                shutil.copy2(distribution.locate_file(file), target/('spyrrow-'+distribution.version+'-wheel-sbom.json'))
            if any(term in file.name.lower() for term in ('license', 'licence', 'copying', 'notice')) and file.suffix.lower() in ('', '.txt', '.md', '.rst'):
                source = distribution.locate_file(file)
                if source.is_file():
                    shutil.copy2(source, target/(name+'-'+str(file).replace('/', '_').replace('\\', '_')))
    for name in ('LICENSE.txt','LICENSE'):
        source = Path(sys.base_prefix)/name
        if source.is_file():
            shutil.copy2(source,target/('Python-'+name))
    (target/'dependency-inventory.json').write_text(json.dumps(inventory,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


# GNU LibreDWG, bundled so nesting reads DWG without any extra download for the user.
# Pinned release and checksum; only dwg2dxf.exe and its single DLL enter the package.
LIBREDWG_VERSION = '0.13.3'
LIBREDWG_URL = f'https://github.com/LibreDWG/libredwg/releases/download/{LIBREDWG_VERSION}/libredwg-{LIBREDWG_VERSION}-win64.zip'
LIBREDWG_SHA256 = 'b5133f8b6bd71b7e682a06ef5f99c93b40d628a791c30a31924a80d258c87173'
LIBREDWG_FILES = ('dwg2dxf.exe', 'libredwg-0.dll')
LIBREDWG_TEST_FILES = ('dxf2dwg.exe',)          # build-time verification only, never packaged


def fetch_libredwg():
    """Download (once), verify and unpack the pinned LibreDWG converter into packaging/vendor/libredwg."""
    import urllib.request, zipfile
    vendor = ROOT/'packaging/vendor'; target = vendor/'libredwg'; archive = vendor/f'libredwg-{LIBREDWG_VERSION}-win64.zip'
    vendor.mkdir(parents=True, exist_ok=True)
    if not archive.is_file() or hashlib.sha256(archive.read_bytes()).hexdigest() != LIBREDWG_SHA256:
        with urllib.request.urlopen(LIBREDWG_URL, timeout=180) as response:
            archive.write_bytes(response.read())
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if digest != LIBREDWG_SHA256:
        archive.unlink()
        raise SystemExit(f'LibreDWG arşivinin özeti beklenenden farklı: {digest}')
    target.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive) as zipped:
        for name in LIBREDWG_FILES + LIBREDWG_TEST_FILES:
            (target/name).write_bytes(zipped.read(name))
    return target


def verify_libredwg(target):
    """End-to-end on Windows: DXF → DWG (LibreDWG writer) → nesting.read_dwg via the bundled dwg2dxf."""
    import ezdxf
    from ezdxf import units
    folder = Path(tempfile.mkdtemp(prefix='gokworks-libredwg-'))
    document = ezdxf.new('R2000'); document.units = units.MM
    space = document.modelspace()
    space.add_lwpolyline([(0, 0), (120, 0), (120, 80), (0, 80)], close=True)
    space.add_circle((60, 40), 15)
    source = folder/'dogrulama.dxf'; document.saveas(source)
    dwg = folder/'Dogrulama - 2 mm - 1 adet.dwg'
    subprocess.run([str(target/'dxf2dwg.exe'), '--as', 'r2000', '-y', '-o', str(dwg), str(source)], check=False, cwd=target, timeout=120)
    if not dwg.is_file():
        raise SystemExit('LibreDWG doğrulaması: örnek DWG oluşturulamadı.')
    os.environ['GOKWORKS_LIBREDWG_DWG2DXF'] = str(target/'dwg2dxf.exe')
    try:
        from modules.nesting import dwg_import
        found = dwg_import.converters()
        parts = dwg_import.read_dwg(dwg)
    finally:
        os.environ.pop('GOKWORKS_LIBREDWG_DWG2DXF', None)
    # The DWG path must give exactly what the DXF reader gives for the original drawing
    # (arcs are polygonised the same way, so compare with that, not with the exact circle).
    from modules.nesting.dxf_import import read_dxf
    area = read_dxf(source)[0].polygon.area
    if len(parts) != 1 or abs(parts[0].polygon.area - area) > 0.01:
        raise SystemExit(f'LibreDWG doğrulaması başarısız: {len(parts)} parça, {[p.polygon.area for p in parts]} (DXF: {area})')
    print(f'LibreDWG {LIBREDWG_VERSION} doğrulandı: {[k for k, _ in found]} · alan {parts[0].polygon.area:.1f} mm² · {parts[0].notes[-1]}')


def main():
    if sys.platform != 'win32':
        raise SystemExit('Windows EXE oluşturmak için bu betiği Windows üzerinde çalıştırın.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--onedir', action='store_true', help='Developer option: unpacked distribution')
    options = parser.parse_args()
    mode = 'onedir' if options.onedir else 'onefile'
    collect_licenses()
    libredwg = fetch_libredwg()
    verify_libredwg(libredwg)
    from fetch_packingsolver import fetch_packingsolver
    finite_solver = fetch_packingsolver()
    from shared.app_info import source_revision
    info=ROOT/'build/application-info.json';info.parent.mkdir(parents=True,exist_ok=True)
    # revision: the commit actually compiled. source_commit: the application code it was
    # requested for (a build request may add packaging metadata on top). build: CI run.
    build_request=ROOT/'packaging/windows-build-request.json'
    requested=json.loads(build_request.read_text(encoding='utf-8')) if build_request.exists() else {}
    info.write_text(json.dumps(dict(schema=1,revision=source_revision(ROOT),source_commit=requested.get('source_commit'),
                                    build=os.environ.get('GITHUB_RUN_ID'),version=os.environ.get('GOKWORKS_VERSION') or None,
                                    validation_profile=requested.get('validation_profile','full'),
                                    # built: UTC time; the app's new-release check compares it with the site's upload time.
                                    built=datetime.now(timezone.utc).isoformat(timespec='seconds'))),encoding='utf-8')
    # Opening image shown by the EXE while it unpacks, before Python starts; drawn by gui_qt.splash.save_boot_image.
    splash=ROOT/'assets/splash.png'
    args = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--'+mode, '--windowed', '--noupx',
            '--name', 'GOKWORKS', '--icon', str(ROOT/'assets/GOK_app_windows.ico'), '--splash', str(splash),
            # DPI-aware manifest: the opening image is shown pixel for pixel, not stretched and blurred.
            '--manifest', str(ROOT/'packaging/windows-manifest.xml'),
            '--distpath', str(ROOT/'dist'), '--workpath', str(ROOT/'build/pyinstaller'),
            '--specpath', str(ROOT/'build'), '--paths', str(ROOT),
            '--runtime-hook', str(ROOT/'packaging/runtime_hook.py'),
            '--additional-hooks-dir', str(ROOT/'packaging/hooks'),
            '--collect-data', 'ezdxf',
            '--collect-submodules', 'core.unfolding',
            '--collect-all', 'shapely',
            '--collect-all', 'spyrrow', '--copy-metadata', 'spyrrow',
            '--collect-all', 'OCP', '--collect-all', 'cadquery_ocp_proxy',
            '--hidden-import', 'win32timezone', '--hidden-import', 'pythoncom',
            '--hidden-import', 'pywintypes', '--hidden-import', 'win32com.client',
            '--exclude-module', 'tkinter', '--exclude-module', '_tkinter',
            '--exclude-module', 'customtkinter', '--exclude-module', 'PySide6.QtQml',
            '--exclude-module', 'PySide6.QtQuick', '--exclude-module', 'PySide6.QtWebEngineCore',
            '--add-data', f'{info};build',
            '--add-data', f'{ROOT / "CHANGELOG.md"};.',
            '--add-binary', f'{libredwg / "dwg2dxf.exe"};tools/libredwg',
            '--add-binary', f'{libredwg / "libredwg-0.dll"};tools/libredwg',
            '--add-binary', f'{finite_solver};tools/packingsolver',
            '--add-data', f'{ROOT / "packaging/licenses"};licenses',
            '--add-data', f'{ROOT / "docs/THIRD_PARTY_NOTICES.md"};licenses',
            '--add-data', f'{ROOT / "modules/nesting/fonts/rowmans.jhf"};modules/nesting/fonts',
            '--add-data', f'{ROOT / "docs/unfolding/source_inventory.json"};docs/unfolding',
            '--add-data', f'{ROOT / "docs/unfolding/examples/source_models.json"};docs/unfolding/examples',
            '--add-data', f'{ROOT / "assets/GOK_logo_light_UI_1024.png"};assets',
            '--add-data', f'{ROOT / "assets/GOK_logo_dark_UI_1024.png"};assets',
            '--add-data', f'{ROOT / "assets/GOK_app_windows.ico"};assets',
            '--add-data', f'{ROOT / "assets/qt/chevron-dark.png"};assets/qt',
            '--add-data', f'{ROOT / "assets/qt/chevron-light.png"};assets/qt',
            '--add-data', f'{ROOT / "assets/qt/chevron-up-dark.png"};assets/qt',
            '--add-data', f'{ROOT / "assets/qt/chevron-up-light.png"};assets/qt',
            '--add-data', f'{ROOT / "modules/iso_fits/tables.json"};modules/iso_fits',
            '--add-data', f'{ROOT / "modules/weight/data/sections.json"};modules/weight/data',
            '--add-data', f'{ROOT / "modules/dfm_analyzer/profiles/geometry_basic.json"};modules/dfm_analyzer/profiles',
            '--add-data', f'{ROOT / "modules/dfm_analyzer/profiles/laser_generic.json"};modules/dfm_analyzer/profiles',
            '--add-data', f'{ROOT / "modules/belt_drive/catalog/data/tosyali-user-pdf.json"};modules/belt_drive/catalog/data',
            '--add-data', f'{ROOT / "modules/belt_drive/catalog/data/tosyali-import-audit.json"};modules/belt_drive/catalog/data',
            '--add-data', f'{ROOT / "modules/belt_drive/catalog/data/tosyali-v-reference.json"};modules/belt_drive/catalog/data',
            '--add-data', f'{ROOT / "modules/belt_drive/catalog/data/optibelt-sk-reference-2018.json"};modules/belt_drive/catalog/data',
            '--add-data', f'{ROOT / "modules/belt_drive/examples/automatic-synthetic-catalog.json"};modules/belt_drive/examples',
            '--add-data', f'{ROOT / "examples/ornek_pres_unitesi.gwhyd"};examples',
            '--add-data', f'{ROOT / "modules/naming/interop/PackAndGoHost.cs"};modules/naming/interop',
            '--add-data', f'{ROOT / "modules/shaft_generator/interop/ShaftHost.cs"};modules/shaft_generator/interop',
            '--add-data', f'{ROOT / "modules/shaft_generator/interop/ShaftDrawingHost.cs"};modules/shaft_generator/interop', str(ROOT/'main.py')]
    subprocess.run(args, cwd=ROOT, check=True)
    exe = ROOT/('dist/GOKWORKS/GOKWORKS.exe' if options.onedir else 'dist/GOKWORKS.exe')
    if exe.read_bytes()[:2] != b'MZ':
        raise RuntimeError('Üretilen dosya Windows yürütülebilir dosyası değil.')
    report = ROOT/'dist/windows-smoke.json'
    reports = []
    with tempfile.TemporaryDirectory(prefix='GOKWORKS dağıtım kontrolü ') as folder:
        deploy = Path(folder)
        runnable = exe if options.onedir else deploy/'GOKWORKS.exe'
        if not options.onedir:
            shutil.copy2(exe, runnable)
        for scale in ('1', '1.25', '1.5'):
            scaled_report = report if scale == '1' else report.with_name(f'windows-smoke-{scale}.json')
            env = {**os.environ, 'QT_SCALE_FACTOR': scale}
            env.pop('PYTHONPATH', None)
            env.pop('PYTHONHOME', None)
            env.pop('GOKWORKS_LIBRARY_DIR', None)
            env.pop('GOKWORKS_CAD_DIR', None)
            # Also prove compatible external Qt/PySide packages can replace
            # the bundled libraries without repacking the application.
            if scale == '1.5':
                import PySide6
                env['GOKWORKS_LIBRARY_DIR'] = str(Path(PySide6.__file__).resolve().parent.parent)
                env['GOKWORKS_CAD_DIR'] = str(Path(PySide6.__file__).resolve().parent.parent)
            subprocess.run([str(runnable), '--self-check', str(scaled_report)], cwd=deploy, check=True, timeout=240, env=env)
            result = json.loads(scaled_report.read_text(encoding='utf-8'))
            if result.get('status') != 'passed' or result.get('distribution') != mode:
                raise RuntimeError(f'Paket açılış kontrolü başarısız: {result}')
            if not result.get('packing_solver_verified'):
                raise RuntimeError('Paketlenmiş PackingSolver sonlu stok kontrolü başarısız.')
            if not result.get('packing_solver_variable_stock_verified'):
                raise RuntimeError('Paketlenmiş PackingSolver farklı ölçülü stok kontrolü başarısız.')
            if not result.get('packing_solver_larger_stock_verified'):
                raise RuntimeError('Paketlenmiş PackingSolver daha geniş stok kontrolü başarısız.')
            if not result.get('packing_solver_fast_group_stock_verified'):
                raise RuntimeError('Paketlenmiş PackingSolver hızlı stok grubu kontrolü başarısız.')
            if scale == '1.5' and not result.get('external_qt_verified'):
                raise RuntimeError('Harici Qt kitaplıklarıyla çalıştırma kontrolü başarısız.')
            if scale == '1.5' and not result.get('external_cad_verified'):
                raise RuntimeError('Harici OCP/OCCT kitaplıklarıyla CAD kontrolü başarısız.')
            if not options.onedir and list(deploy.iterdir()) != [runnable]:
                raise RuntimeError('Tek EXE dağıtımında yan dosya oluştu.')
            reports.append(result)
    # Exercise the actual bundled Rust extension via the frozen headless entry point.
    with tempfile.TemporaryDirectory(prefix='gokworks-sparrow-smoke-') as folder:
        request=Path(folder)/'request.json'
        request.write_text(json.dumps(dict(items=[dict(id='check',shape=[[0,0],[30,0],[30,20],[0,20]],
                           demand=2,angles=[0,90])],height=100,separation=3,seconds=1,seed=42)),encoding='utf-8')
        subprocess.run([str(exe),'--sparrow-worker',str(request)],check=True,timeout=30)
        native=json.loads(request.with_name('result.json').read_text(encoding='utf-8'))
        if native.get('ok') is not True or len(native.get('placements',[]))!=2:
            raise RuntimeError('Paketlenmiş Sparrow yerleşim kontrolü başarısız.')
    (ROOT/'dist/OKU.txt').write_text(
        'GOKWORKS · Windows 10/11 x64\n\n'+
        ('GOKWORKS klasöründeki GOKWORKS.exe dosyasını _internal ile birlikte taşıyın.\n' if options.onedir else
         'Yalnız GOKWORKS.exe dosyasını taşıyıp dağıtabilirsiniz. Yanında klasör gerekmez.\n')+
        'Python kurulumu gerekmez. Tek EXE kaynakları açılışta geçici klasöre açılır.\n'
        'Cıvata, ISO geçme ve geometrik tolerans ekranları SolidWorks olmadan açılır.\n'
        'Tolerans yığılması manuel analiz, Monte Carlo ve PDF/Excel raporları yerel çalışır.\n'
        'Teknik resim ölçü okuma/anotasyon işlemleri için açık SolidWorks oturumu gerekir.\n'
        'CAD aktarımı ve montaj işlemleri için SolidWorks kurulu ve açık olmalıdır.\n'
        '3D Dönüştürücü; STEP AP203/AP214, Parasolid, IGES ve STL aktarır. AP242 için MBD lisansı gerekir.\n'
        'Profil kesim manuel 1D stok planı çevrimdışı çalışır. Weldments taraması kurulu/açık SolidWorks gerektirir.\n'
        'PDF aktarımı ayrı yardımcı süreçte çalışır; hata kayıtları %LOCALAPPDATA%\\GOKWORKS\\logs altındadır.\n'
        'Ayarlar %APPDATA%\\GOKWORKS altında saklanır.\n'
        'Bu deneme paketi kod imzası taşımaz.\n\n'
        'PySide6/Qt dinamik DLL dosyaları LGPL v3 kapsamında dağıtılır.\n'
        'Geliştirici ve sürüm bilgileri Hakkında ekranındadır. E-posta ve LinkedIn bilgileri İletişim ekranındadır.\n'
        'Uyumlu Qt/PySide kitaplıkları GOKWORKS_LIBRARY_DIR ile değiştirilebilir.\n\n'
        f'Kaynak commit: {os.environ.get("GITHUB_SHA", "yerel derleme")}\n', encoding='utf-8')
    request_path = ROOT/'packaging/windows-build-request.json'
    request = json.loads(request_path.read_text(encoding='utf-8')) if request_path.exists() else {}
    validation_note = ('Kullanıcı isteğiyle tam regresyon test paketi çalıştırılmadı. '
                       'Paketlenmiş uygulamanın açılış ve CAD özdenetimleri yapıldı.\n\n'
                       if request.get('validation_profile') == 'package-only' else '')
    version = os.environ.get('GOKWORKS_VERSION')
    (ROOT/'dist/release-notes.md').write_text(
        (f'**GOKWORKS Sürüm {version}**\n\n' if version else '') +
        'Windows 10/11 x64 · Tek dosya GOKWORKS.exe. Yanında klasör veya Python kurulumu gerekmez.\n\n'
        'Uygulama ve geliştirici bilgileri Hakkında ekranındadır. CAD işlemleri kurulu ve açık SolidWorks gerektirir.\n\n'
        + validation_note + f'Derlenen commit: `{os.environ.get("GITHUB_SHA", "yerel derleme")}`'
        + (f'\n\nUygulama kodu: `{request["source_commit"]}`' if request.get('source_commit') else '') + '\n', encoding='utf-8')
    print(json.dumps({'exe': str(exe), 'bytes': exe.stat().st_size, 'smoke': reports}))


if __name__ == '__main__':
    main()
