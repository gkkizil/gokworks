"""Açılış penceresi: çizim, EXE görseli ve uygulamaya bağlantı (canlı ekran gerekmez)."""
from PySide6.QtGui import QImage

from gui_qt import splash


def test_every_design_draws_at_the_window_size(qapp):
    for style in ('grafit', 'cizim', 'blok'):
        image = splash.render_image(style, 'Modüller hazırlanıyor…', 0.5, 'sürüm 1a2b3c4d')
        assert (image.width(), image.height()) == (splash.WIDTH, splash.HEIGHT)
        assert image.pixelColor(splash.WIDTH // 2, splash.HEIGHT // 2).alpha() == 255


def test_boot_image_has_hard_transparent_corners_for_the_exe(qapp, tmp_path):
    path = splash.save_boot_image(tmp_path / 'splash.png')
    image = QImage(str(path))
    assert (image.width(), image.height()) == (splash.BOOT_WIDTH, splash.BOOT_HEIGHT)
    alphas = {image.pixelColor(x, y).alpha() for x in range(16) for y in range(16)}
    assert alphas <= {0, 255}                  # no half-transparent pixels: no magenta fringe in the EXE


def test_window_steps_and_closing_the_exe_image_is_safe_outside_the_exe(qapp):
    window = splash.SplashWindow(version='sürüm 1a2b3c4d')
    window.step('Arayüz hazırlanıyor…', 0.35)
    assert (window.status, window.progress) == ('Arayüz hazırlanıyor…', 0.35)
    splash.close_boot_splash()                 # no pyi_splash module here: must not raise
    window.close()


def test_exe_opening_image_is_in_the_repository_and_used_by_the_builder():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    image = QImage(str(root / 'assets/splash.png'))
    assert (image.width(), image.height()) == (splash.BOOT_WIDTH, splash.BOOT_HEIGHT)
    assert image.width() <= 760 and image.height() <= 480   # PyInstaller would resample (blur) a larger one
    assert image.pixelColor(0, 0).alpha() == 0 and image.pixelColor(splash.WIDTH // 2, 5).alpha() == 255
    assert "splash=ROOT/'assets/splash.png'" in (root / 'packaging/build_windows.py').read_text(encoding='utf-8')


def test_window_has_the_physical_size_of_the_exe_image(qapp):
    """The Qt window replaces the EXE image without a jump: same size in device pixels."""
    window = splash.SplashWindow()
    ratio = window.screen().devicePixelRatio()
    assert abs(window.width() * ratio - splash.BOOT_WIDTH) <= 1
    assert abs(window.height() * ratio - splash.BOOT_HEIGHT) <= 1
    window.close()


def test_exe_manifest_is_dpi_aware_so_the_opening_image_is_not_stretched():
    """Without DPI awareness Windows stretches the bootloader's opening image and blurs it."""
    import xml.dom.minidom
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    with xml.dom.minidom.parseString((root / 'packaging/windows-manifest.xml').read_bytes()) as dom:
        assembly = dom.documentElement                     # the checks PyInstaller makes before embedding
        assert assembly.tagName == 'assembly' and assembly.namespaceURI == 'urn:schemas-microsoft-com:asm.v1'
        assert assembly.getAttribute('manifestVersion') == '1.0'
        settings = {node.tagName: node.firstChild.data for node in assembly.getElementsByTagName('*')
                    if node.tagName in ('dpiAware', 'dpiAwareness', 'longPathAware')}
    assert settings == {'dpiAware': 'true/pm', 'dpiAwareness': 'PerMonitorV2, PerMonitor', 'longPathAware': 'true'}
    builder = (root / 'packaging/build_windows.py').read_text(encoding='utf-8')
    assert "'--manifest', str(ROOT/'packaging/windows-manifest.xml')" in builder
