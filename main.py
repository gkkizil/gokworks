"""GOKWORKS uygulamasını başlatır."""

from solidworks.runtime import configure_libraries

# Reapply the explicit library/plugin selection after built-in Qt runtime hooks.
configure_libraries()

def main():
    # The internal PDF worker must start without importing Qt or creating a GUI.
    from gui_qt.app import main as run
    return run()


if __name__ == "__main__":
    import os
    import sys
    # Helper processes re-run this EXE: they must not show the opening image again.
    os.environ['PYINSTALLER_SUPPRESS_SPLASH_SCREEN'] = '1'
    if len(sys.argv) > 1:
        try:
            import pyi_splash          # only in the packaged EXE
            pyi_splash.close()
        except Exception:
            pass
    if len(sys.argv) == 6 and sys.argv[1] == '--process-exit-watch':
        from solidworks.process_watch import run_watch
        raise SystemExit(run_watch(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]))
    if len(sys.argv) == 3 and sys.argv[1] == '--pdf-export-worker':
        from modules.pdf.process import run_worker
        raise SystemExit(run_worker(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == '--gear-worker':
        from modules.gear_calculator.worker import run_worker
        raise SystemExit(run_worker(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == '--unfold-worker':
        from core.unfolding.cad_process import run_worker
        raise SystemExit(run_worker(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == '--sparrow-worker':
        from modules.nesting.sparrow_worker import run_worker
        raise SystemExit(run_worker(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == '--self-check':
        from gui_qt.package_check import run
        raise SystemExit(run(sys.argv[2]))
    main()
