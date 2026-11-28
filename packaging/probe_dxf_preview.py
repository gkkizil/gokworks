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
# The exact Windows CI batch, run with the CI's own pytest flags.
batch = ['test_selection_change_immediately_clears_previous_mesh_flat_and_information',
         'test_late_previous_selection_is_discarded_and_capture_runs_off_gui_thread',
         'test_preview_defers_to_existing_export_job_instead_of_starting_parallel_com',
         'test_3d_is_shown_before_flat_finishes_and_stop_does_not_restart_it',
         'test_known_restore_failure_blocks_export_until_a_verified_refresh',
         'test_connection_error_clears_stale_preview_and_refresh_can_recover',
         'test_output_result_provenance_updates_the_selected_request',
         'test_all_camera_controls_fit_rotate_pan_zoom_projection_and_edges']
code = pytest.main(['-vv', '--capture=tee-sys', '--timeout=60', '--timeout-method=thread',
                    '-o', 'faulthandler_timeout=60', '-p', 'no:cacheprovider', '--tb=line'] +
                   ['modules/dxf_dwg/tests/test_preview_ui.py::' + name for name in batch])
print(f'PROBE {variant}: exit {int(code)}', flush=True)
sys.exit(0)
