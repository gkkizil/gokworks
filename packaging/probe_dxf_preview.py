"""Windows probe: run the DXF page-switch preview test with parts of the UI change turned off.

Usage: python packaging/probe_dxf_preview.py <variant>
  current     - code as committed
  no_empty    - tables without the automatic empty-state overlay
  old_fonts   - previous type scale (title 15, section 12)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
variant = sys.argv[1]
if variant == 'no_empty':
    import gui_qt.components as components
    components.empty_state = lambda view, *args, **kwargs: None
    for name, module in list(sys.modules.items()):
        if name.startswith('modules.') and hasattr(module, 'empty_state'):
            module.empty_state = components.empty_state
elif variant == 'old_fonts':
    import gui_qt.theme as theme
    theme.FONT_SIZES.update(section=12, title=15, result=20)

import pytest
code = pytest.main(['-q', '-p', 'no:cacheprovider', '-x',
                    'modules/dxf_dwg/tests/test_preview_ui.py::test_late_previous_selection_is_discarded_and_capture_runs_off_gui_thread'])
print(f'PROBE {variant}: exit {int(code)}', flush=True)
sys.exit(0)
