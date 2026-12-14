# 01 - Disable Rectangles Instead of Deleting

Status: Done

## Goal
Replace destructive rectangle deletion with a non-destructive disable/enable toggle so users can skip character positions when saving crops without losing rectangle geometry or row alignment.

## Decisions & Assumptions
- Applies the permanent assumptions in `specs/README.md` (English-only specs/code/comments, GUI-free `models/` and `services/`, 1:1 original-image coordinates, fixed 1-based positions `1..7`, smallest-change approach).
- **UI controls:** remove the **Delete selected** button from the toolbar and add 7 numbered checkboxes (`Active: 1..7`) in `conditions_row` next to **Environment** and **Plate brightness**. Checkboxes are disabled until rectangles are placed and reset to all-checked on **Place rectangles** / **Re-place rectangles**.
- **Keyboard shortcut:** pressing `Delete` or `Backspace` while a rectangle is selected toggles that rectangle's enabled state and updates its checkbox instead of deleting it.
- **Visual distinction:** disabled rectangles render with a dashed border (`Qt.PenStyle.DashLine`), opacity `0.4`, and a diagonal **X** across the rectangle, while remaining on the canvas and following group **Size**, **Pan H**, and **Pan V** adjustments.
- **Save behavior:** `save_service.prepare_save()` skips rectangles where `rect is None or not rect.enabled` without shifting later character positions.

## Scope (What to Do)
1. Add `enabled: bool = True` to `CharacterRect` in `src/platechar_annotator/models/selection.py`.
2. Update `prepare_save()` in `src/platechar_annotator/services/save_service.py` to skip disabled rectangles and refine the empty-crops `SaveError` message.
3. Update `RectOverlayItem` in `src/platechar_annotator/ui/rect_item.py` to support `enabled`, `set_enabled()`, dashed border, opacity `0.4`, and diagonal **X** child lines.
4. Update `ImageView` in `src/platechar_annotator/ui/image_view.py` to replace deletion with `rectangle_toggled` / `toggle_selected_rectangle()` and add `set_rectangle_enabled()`.
5. Update `MainWindow` in `src/platechar_annotator/ui/main_window.py` to replace **Delete selected** with 7 synchronized **Active** checkboxes and preserve `enabled` across size-anchor captures.
6. Update `README.md`, `tests/test_save_service.py`, and `tests/test_selection.py`.

## Out of Scope
- Modifying `src/platechar_annotator/services/crop_service.py` (it operates on individual rectangles; filtering belongs in `save_service.py`).
- Fixing the 4 pre-existing unrelated filename-format test failures in `tests/test_filename_service.py` and `tests/test_save_repeated_characters.py`.
- Persisting enabled/disabled state across application restarts.

## How to Validate
1. Run `.venv/bin/python -m pytest tests/test_save_service.py tests/test_selection.py tests/test_crop_service.py tests/test_rect_resize.py tests/test_aspect_ratio.py` and confirm all tests pass.
2. Run a headless Qt smoke test (`QT_QPA_PLATFORM=offscreen`) instantiating `MainWindow`, placing rectangles, toggling checkboxes and `toggle_selected_rectangle()`, and verifying overlay and checkbox synchronization.
3. Manually inspect in the GUI: disabled rectangles show dashed outline, `0.4` opacity, and a diagonal **X**, move with group sliders, and are skipped when saving.

## Notes & Results
- Verified with `.venv/bin/python -m pytest tests/test_save_service.py tests/test_selection.py tests/test_crop_service.py tests/test_rect_resize.py tests/test_aspect_ratio.py` (132 passed).
- Verified with a headless Qt smoke test (`PYTHONPATH=src QT_QPA_PLATFORM=offscreen .venv/bin/python ...`) checking initial disabled checkboxes, placement enabling, checkbox unchecking/checking, overlay opacity (`0.4`) and diagonal X visibility, canvas selection toggling, and re-placement reset.
