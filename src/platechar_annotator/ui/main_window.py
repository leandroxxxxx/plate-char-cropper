"""Main application window."""

import re
from pathlib import Path

from PySide6.QtCore import QRegularExpression, QSize, Qt
from PySide6.QtGui import (
    QFontDatabase,
    QPaintEvent,
    QPainter,
    QRegularExpressionValidator,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from platechar_annotator.models.selection import (
    CHARACTER_COUNT,
    DEFAULT_SIZE_FRACTION,
    MAX_SIZE_FRACTION,
    MIN_SIZE_FRACTION,
    CharacterRect,
    create_rectangles_in_region,
)
from platechar_annotator.services.aspect_ratio import parse_aspect_ratio
from platechar_annotator.services.crop_service import CropError
from platechar_annotator.services.image_service import (
    ImageLoadError,
    LoadedImage,
    load_image,
)
from platechar_annotator.services.local_config import (
    load_default_aspect_ratio,
    load_default_rectangle_size_fraction,
    load_group_pan_range_fraction,
    load_last_destination_folder,
    load_last_image_directory,
    save_last_destination_folder,
    save_last_opened_image,
)
from platechar_annotator.services.save_service import (
    SaveError,
    prepare_save,
    save_crops,
)
from platechar_annotator.ui import dialogs
from platechar_annotator.ui.image_view import ImagePreview, ImageView


class ElidedLabel(QLabel):
    """A label that elides text in the middle when there is insufficient space,
    preventing long paths from forcing the window to expand horizontally.
    """

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._full_text = text
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        if text:
            self.setToolTip(text)

    def setText(self, text: str) -> None:  # noqa: N802
        self._full_text = text
        self.setToolTip(text)
        super().setText(text)
        self.update()

    def text(self) -> str:
        return self._full_text

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setFont(self.font())
        metrics = painter.fontMetrics()
        elided = metrics.elidedText(
            self._full_text, Qt.TextElideMode.ElideMiddle, max(0, self.width())
        )
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(
            self.rect(), self.alignment() | Qt.AlignmentFlag.AlignVCenter, elided
        )


class MainWindow(QMainWindow):
    """Main window: image view, plate character input, destination folder."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("PlateChar Annotator")
        self.resize(1000, 700)

        self._current_image: LoadedImage | None = None
        self._last_directory: Path | None = load_last_image_directory()
        self._destination_folder: Path | None = load_last_destination_folder()
        self._image_paths: list[Path] = []
        self._image_index: int | None = None
        self._processed_images: set[Path] = set()
        self._rectangles: list[CharacterRect] = []
        self._rectangles_visible = False
        self._size_anchor_rectangles: list[CharacterRect] = []
        self._size_anchor_value = round(DEFAULT_SIZE_FRACTION * 100)

        self._image_view = ImageView()
        self._image_view.rectangle_changed.connect(self._on_rectangle_changed)
        self._image_view.rectangle_toggled.connect(self._on_rectangle_toggled)
        self._image_view.view_changed.connect(self._update_preview_view_rect)

        self._preview = ImagePreview()
        self._preview.setToolTip("Full image overview with current visible region")

        self._open_button = QPushButton("Open image…")
        self._open_button.clicked.connect(self._on_open_image)

        self._previous_image_button = QPushButton("Previous image")
        self._previous_image_button.setEnabled(False)
        self._previous_image_button.clicked.connect(lambda: self._navigate_image(-1))
        self._next_image_button = QPushButton("Next image")
        self._next_image_button.setEnabled(False)
        self._next_image_button.clicked.connect(lambda: self._navigate_image(1))

        self._place_button = QPushButton("Place rectangles")
        self._place_button.setToolTip(
            "Place the seven character rectangles inside the currently visible area"
        )
        self._place_button.clicked.connect(self._on_place_rectangles)

        self._rect_checkboxes: list[QCheckBox] = []
        for position in range(1, CHARACTER_COUNT + 1):
            checkbox = QCheckBox(str(position))
            checkbox.setChecked(True)
            checkbox.setEnabled(False)
            checkbox.setToolTip(
                f"Enable or disable rectangle {position} "
                "(disabled rectangles are skipped when saving)"
            )
            checkbox.toggled.connect(
                lambda checked, idx=position: self._on_rectangle_checkbox_toggled(
                    idx, checked
                )
            )
            self._rect_checkboxes.append(checkbox)

        self._size_slider = QSlider(Qt.Orientation.Horizontal)
        self._size_slider.setRange(
            round(MIN_SIZE_FRACTION * 100), round(MAX_SIZE_FRACTION * 100)
        )
        self._size_slider.setValue(round(load_default_rectangle_size_fraction() * 100))
        self._size_slider.setToolTip(
            "Size of the seven rectangles (they stay side by side)"
        )
        self._size_slider.valueChanged.connect(self._on_size_changed)

        self._pan_horizontal_slider = self._create_pan_slider("Move all rectangles horizontally")
        self._pan_vertical_slider = self._create_pan_slider("Move all rectangles vertically")
        self._pan_range_fraction = load_group_pan_range_fraction()
        self._pan_horizontal_slider.valueChanged.connect(
            lambda value: self._on_group_pan_changed("x", value)
        )
        self._pan_vertical_slider.valueChanged.connect(
            lambda value: self._on_group_pan_changed("y", value)
        )
        self._pan_last_values = {"x": 0, "y": 0}

        self._save_button = QPushButton("Save characters…")
        self._save_button.clicked.connect(self._on_save)

        self._path_label = ElidedLabel("No image loaded.")
        self._processed_label = QLabel("")
        self._processed_label.setStyleSheet("color: #4da6ff; font-weight: bold;")
        self._status_label = ElidedLabel("")

        self._plate_input = QLineEdit()
        self._plate_input.setPlaceholderText(
            "Plate characters, e.g. ABC1D23 (use spaces for empty positions)"
        )
        self._plate_input.setFont(
            QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        )

        self._ratio_width_input = self._create_ratio_input("W")
        self._ratio_height_input = self._create_ratio_input("H")
        default_width, default_height = load_default_aspect_ratio()
        self._ratio_width_input.setText(f"{default_width:g}")
        self._ratio_height_input.setText(f"{default_height:g}")
        self._ratio_width_input.textChanged.connect(self._on_aspect_ratio_changed)
        self._ratio_height_input.textChanged.connect(self._on_aspect_ratio_changed)
        self._on_aspect_ratio_changed()

        self._environment_combo = QComboBox()
        self._environment_combo.addItem("Light (l)", "l")
        self._environment_combo.addItem("Dark (d)", "d")
        self._environment_combo.setToolTip(
            "Choose whether the scene was captured in light or dark conditions."
        )
        self._brightness_combo = QComboBox()
        self._brightness_combo.addItem("Normal (n)", "n")
        self._brightness_combo.addItem("Bright (b)", "b")
        self._brightness_combo.setToolTip(
            "Choose Bright when strong light is falling on the plate."
        )

        self._folder_button = QPushButton("Select destination folder…")
        self._folder_button.clicked.connect(self._on_select_folder)

        self._folder_label = (
            ElidedLabel(str(self._destination_folder))
            if self._destination_folder is not None
            else ElidedLabel("No destination folder selected.")
        )

        toolbar = QHBoxLayout()
        toolbar.addWidget(self._open_button)
        toolbar.addWidget(self._previous_image_button)
        toolbar.addWidget(self._next_image_button)
        toolbar.addWidget(self._place_button)
        toolbar.addWidget(self._save_button)
        toolbar.addWidget(self._path_label, stretch=1)
        toolbar.addWidget(self._processed_label)

        adjustment_row = QHBoxLayout()
        adjustment_row.addWidget(QLabel("Zoom (wheel):"))
        size_label = QLabel("Size:")
        size_label.setFixedWidth(48)
        pan_h_label = QLabel("Pan H:")
        pan_h_label.setFixedWidth(48)
        pan_v_label = QLabel("Pan V:")
        pan_v_label.setFixedWidth(48)
        adjustment_row.addWidget(size_label)
        adjustment_row.addWidget(self._size_slider, stretch=1)
        adjustment_row.addWidget(pan_h_label)
        adjustment_row.addWidget(self._pan_horizontal_slider, stretch=1)
        adjustment_row.addWidget(pan_v_label)
        adjustment_row.addWidget(self._pan_vertical_slider, stretch=1)

        plate_row = QHBoxLayout()
        plate_row.addWidget(QLabel("Plate:"))
        plate_row.addWidget(self._plate_input, stretch=1)
        plate_row.addWidget(QLabel("Aspect ratio W:H"))
        plate_row.addWidget(self._ratio_width_input)
        plate_row.addWidget(QLabel(":"))
        plate_row.addWidget(self._ratio_height_input)

        conditions_row = QHBoxLayout()
        conditions_row.addWidget(QLabel("Environment:"))
        conditions_row.addWidget(self._environment_combo)
        conditions_row.addWidget(QLabel("Plate brightness:"))
        conditions_row.addWidget(self._brightness_combo)
        conditions_row.addWidget(QLabel("Active:"))
        for checkbox in self._rect_checkboxes:
            conditions_row.addWidget(checkbox)
        conditions_row.addStretch(1)

        folder_row = QHBoxLayout()
        folder_row.addWidget(self._folder_button)
        folder_row.addWidget(self._folder_label, stretch=1)

        status_row = QHBoxLayout()
        status_row.addWidget(self._status_label, stretch=1)

        middle_controls = QVBoxLayout()
        middle_controls.addLayout(plate_row)
        middle_controls.addLayout(conditions_row)
        middle_controls.addLayout(folder_row)
        middle_controls.addLayout(status_row)

        middle_section = QHBoxLayout()
        middle_section.addLayout(middle_controls, stretch=1)
        middle_section.addWidget(self._preview, alignment=Qt.AlignmentFlag.AlignTop)

        layout = QVBoxLayout()
        layout.addLayout(toolbar)
        layout.addLayout(adjustment_row)
        layout.addLayout(middle_section)
        layout.addWidget(self._image_view, stretch=1)

        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)

    @property
    def current_image(self) -> LoadedImage | None:
        """The loaded image with its original pixel data, if any."""
        return self._current_image

    @property
    def rectangles(self) -> list[CharacterRect]:
        """Character rectangles in original-image pixel coordinates."""
        return self._rectangles

    @property
    def plate_text(self) -> str:
        """Raw plate field text; not stripped, since blank positions matter."""
        return self._plate_input.text()

    @property
    def destination_folder(self) -> Path | None:
        """The selected destination folder, if any."""
        return self._destination_folder

    def _create_ratio_input(self, placeholder: str) -> QLineEdit:
        """Create one aspect-ratio field (positive number, '.' or ',' decimals)."""
        field = QLineEdit()
        field.setPlaceholderText(placeholder)
        field.setFixedWidth(60)
        pattern = QRegularExpression(r"[0-9]*[.,]?[0-9]*")
        field.setValidator(QRegularExpressionValidator(pattern, field))
        field.setToolTip(
            "Locks the rectangle aspect ratio while resizing. "
            "Fill both W and H; leave either empty for free resizing."
        )
        return field

    @staticmethod
    def _create_pan_slider(tooltip: str) -> QSlider:
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(-1000, 1000)
        slider.setValue(0)
        slider.setSingleStep(1)
        slider.setPageStep(10)
        slider.setToolTip(tooltip)
        return slider

    def _on_open_image(self) -> None:
        path = dialogs.ask_image_path(self, self._last_directory)
        if path is None:
            return  # User cancelled.

        self._load_and_show_image(path)

    def _load_and_show_image(self, path: Path, preserve_zoom: bool = False) -> None:
        """Load an image and refresh the current-folder navigation state."""

        try:
            loaded = load_image(path)
        except ImageLoadError as exc:
            # Keep the previously loaded image untouched.
            dialogs.show_error(self, "Cannot open image", str(exc))
            return

        self._current_image = loaded
        self._last_directory = path.parent
        save_last_opened_image(path)
        self._image_paths = self._images_in_folder(path.parent)
        if path not in self._image_paths:
            self._image_paths.append(path)
            self._image_paths.sort(key=self._image_sort_key)
        self._image_index = self._image_paths.index(path)
        self._update_image_navigation()
        self._reset_pan_sliders()
        self._image_view.set_image(
            loaded.pixels, preserve_zoom=preserve_zoom
        )
        if self._rectangles_visible and self._rectangles:
            self._image_view.set_rectangles(self._rectangles)
            self._capture_size_anchor()
            self._place_button.setText("Re-place rectangles")
        else:
            self._rectangles = []
            self._rectangles_visible = False
            self._size_anchor_rectangles = []
            self._size_anchor_value = self._size_slider.value()
            self._place_button.setText("Place rectangles")
        self._sync_rectangle_checkboxes()
        self._path_label.setText(f"{path}  ({loaded.width} × {loaded.height} px)")
        self._update_processed_indicator()
        self._status_label.setText("")
        self._preview.set_image(loaded.pixels)
        self._update_preview_view_rect()

    def _update_preview_view_rect(self) -> None:
        self._preview.set_view_rect(self._image_view.visible_image_rect())

    def _update_processed_indicator(self) -> None:
        """Show a blue marker when the current image was processed this session."""
        image = self._current_image
        is_processed = image is not None and image.path.resolve() in self._processed_images
        self._processed_label.setText("Already processed" if is_processed else "")

    @staticmethod
    def _image_sort_key(path: Path) -> tuple[tuple[int, str | int], ...]:
        """Return an ascending natural key (A0 before A1, image2 before image10)."""
        parts = re.split(r"(\d+)", path.name.casefold())
        return tuple(
            (1, int(part)) if part.isdigit() else (0, part) for part in parts
        )

    @classmethod
    def _images_in_folder(cls, folder: Path) -> list[Path]:
        supported = {".png", ".jpg", ".jpeg", ".webp"}
        try:
            images = [
                path
                for path in folder.iterdir()
                if path.is_file() and path.suffix.casefold() in supported
            ]
        except OSError:
            return []
        return sorted(images, key=cls._image_sort_key, reverse=False)

    def _navigate_image(self, offset: int) -> None:
        if self._image_index is None:
            return
        target_index = self._image_index + offset
        if 0 <= target_index < len(self._image_paths):
            self._load_and_show_image(
                self._image_paths[target_index], preserve_zoom=True
            )

    def _update_image_navigation(self) -> None:
        index = self._image_index
        self._previous_image_button.setEnabled(index is not None and index > 0)
        self._next_image_button.setEnabled(
            index is not None and index < len(self._image_paths) - 1
        )

    def _on_place_rectangles(self) -> None:
        """Place the seven rectangles inside the currently visible area.

        The rectangles form a row of touching rectangles, sized by the size
        slider and shaped by the W:H fields when both are filled. The zoom
        level is left untouched, so zooming into the part of interest and
        then clicking the button yields seven complete rectangles fitted into
        that zoomed view, ready to be rearranged. Clicking the button again
        re-places them in the current view.
        """
        image = self._current_image
        if image is None:
            dialogs.show_error(
                self, "Cannot place rectangles", "Open an image first."
            )
            return

        region = self._image_view.visible_image_rect()
        if region is None:
            # Nothing of the image is on screen (should not normally happen);
            # fall back to the whole image.
            region = (0.0, 0.0, float(image.width), float(image.height))
        x, y, width, height = region
        self._rectangles = create_rectangles_in_region(
            x,
            y,
            width,
            height,
            aspect_ratio=self._current_aspect_ratio(),
            size_fraction=self._size_slider.value() / 100,
        )
        self._reset_pan_sliders()
        self._image_view.set_rectangles(self._rectangles)
        self._rectangles_visible = True
        self._sync_rectangle_checkboxes()
        self._capture_size_anchor()
        self._place_button.setText("Re-place rectangles")

    def _on_size_changed(self) -> None:
        """Scale the group around rectangle 1's upper-left corner."""
        if not self._rectangles_visible or not self._size_anchor_rectangles:
            return

        image = self._current_image
        if image is None or self._size_anchor_value <= 0:
            return

        requested_scale = self._size_slider.value() / self._size_anchor_value
        anchor = next(
            (rect for rect in self._size_anchor_rectangles if rect.index == 1),
            self._size_anchor_rectangles[0],
        )
        max_scale = float("inf")
        min_scale = 0.0
        for rect in self._size_anchor_rectangles:
            min_scale = max(min_scale, 2 / rect.width, 2 / rect.height)
            for coordinate, fixed, bound in (
                (rect.x, anchor.x, image.width),
                (rect.x + rect.width, anchor.x, image.width),
                (rect.y, anchor.y, image.height),
                (rect.y + rect.height, anchor.y, image.height),
            ):
                offset = coordinate - fixed
                if offset < 0:
                    max_scale = min(max_scale, fixed / -offset)
                elif offset > 0:
                    max_scale = min(max_scale, (bound - fixed) / offset)

        scale = (
            min(max(requested_scale, min_scale), max_scale)
            if min_scale <= max_scale
            else max_scale
        )
        for index, rect in enumerate(self._size_anchor_rectangles):
            self._rectangles[index].x = anchor.x + (rect.x - anchor.x) * scale
            self._rectangles[index].y = anchor.y + (rect.y - anchor.y) * scale
            self._rectangles[index].width = rect.width * scale
            self._rectangles[index].height = rect.height * scale

        effective_value = round(self._size_anchor_value * scale)
        if effective_value != self._size_slider.value():
            self._size_slider.blockSignals(True)
            self._size_slider.setValue(effective_value)
            self._size_slider.blockSignals(False)
        self._image_view.set_rectangles(self._rectangles)
        self._capture_size_anchor()

    def _capture_size_anchor(self) -> None:
        """Save current geometry as the basis for the next size adjustment."""
        self._size_anchor_rectangles = [
            CharacterRect(
                rect.index,
                rect.x,
                rect.y,
                rect.width,
                rect.height,
                enabled=rect.enabled,
            )
            for rect in self._rectangles
        ]
        self._size_anchor_value = self._size_slider.value()

    def _reset_pan_sliders(self) -> None:
        self._pan_horizontal_slider.blockSignals(True)
        self._pan_vertical_slider.blockSignals(True)
        self._pan_horizontal_slider.setValue(0)
        self._pan_vertical_slider.setValue(0)
        self._pan_horizontal_slider.blockSignals(False)
        self._pan_vertical_slider.blockSignals(False)
        self._pan_last_values = {"x": 0, "y": 0}

    def _on_group_pan_changed(self, axis: str, value: int) -> None:
        """Translate every rectangle together, keeping the group in the image."""
        if not self._rectangles or self._current_image is None:
            self._pan_last_values[axis] = value
            return

        image = self._current_image
        dimension = image.width if axis == "x" else image.height
        step = dimension * self._pan_range_fraction / 1000
        delta = (value - self._pan_last_values[axis]) * step
        low = min(rect.x if axis == "x" else rect.y for rect in self._rectangles)
        high = max(
            (rect.x + rect.width) if axis == "x" else (rect.y + rect.height)
            for rect in self._rectangles
        )
        limit = dimension
        delta = min(max(delta, -low), limit - high)
        for rect in self._rectangles:
            if axis == "x":
                rect.x += delta
            else:
                rect.y += delta
        actual_steps = round(delta / step) if step else 0
        effective_value = self._pan_last_values[axis] + actual_steps
        slider = self._pan_horizontal_slider if axis == "x" else self._pan_vertical_slider
        if effective_value != value:
            slider.blockSignals(True)
            slider.setValue(effective_value)
            slider.blockSignals(False)
        self._pan_last_values[axis] = effective_value
        self._image_view.set_rectangles(self._rectangles)
        self._capture_size_anchor()

    def _on_select_folder(self) -> None:
        folder = dialogs.ask_directory(self, self._destination_folder)
        if folder is None:
            return  # User cancelled; keep the current selection.

        self._destination_folder = folder
        self._folder_label.setText(str(folder))
        self._folder_label.setToolTip(str(folder))
        save_last_destination_folder(folder)

    def _current_aspect_ratio(self) -> float | None:
        """The locked width / height from the W:H fields, or None if free."""
        return parse_aspect_ratio(
            self._ratio_width_input.text(), self._ratio_height_input.text()
        )

    def _on_aspect_ratio_changed(self) -> None:
        """Apply the W:H fields to the rectangles' resize behaviour."""
        self._image_view.set_aspect_ratio(self._current_aspect_ratio())

    def _on_rectangle_changed(
        self, index: int, x: float, y: float, width: float, height: float
    ) -> None:
        """Keep the stored rectangle in sync with its overlay."""
        for rect in self._rectangles:
            if rect.index == index:
                rect.x, rect.y, rect.width, rect.height = x, y, width, height
                self._capture_size_anchor()
                break

    def _on_rectangle_checkbox_toggled(self, index: int, checked: bool) -> None:
        """Enable or disable a rectangle and update its overlay."""
        for rect in self._rectangles:
            if rect.index == index:
                rect.enabled = checked
                self._image_view.set_rectangle_enabled(index, checked)
                break

    def _on_rectangle_toggled(self, index: int) -> None:
        """Toggle the matching checkbox when a rectangle is toggled on canvas."""
        if 1 <= index <= len(self._rect_checkboxes):
            checkbox = self._rect_checkboxes[index - 1]
            if checkbox.isEnabled():
                checkbox.setChecked(not checkbox.isChecked())

    def _sync_rectangle_checkboxes(self) -> None:
        """Synchronize checkbox enabled and checked states with current rectangles."""
        enabled_by_index = {rect.index: rect.enabled for rect in self._rectangles}
        for position, checkbox in enumerate(self._rect_checkboxes, start=1):
            checkbox.blockSignals(True)
            checkbox.setEnabled(self._rectangles_visible)
            checkbox.setChecked(enabled_by_index.get(position, True))
            checkbox.blockSignals(False)

    def _on_save(self) -> None:
        """Validate everything, then save the non-empty character crops."""
        if self._current_image is None:
            dialogs.show_error(self, "Cannot save", "Open an image first.")
            return

        try:
            planned = prepare_save(
                self._current_image,
                self.plate_text,
                self._rectangles,
                self._destination_folder,
                environment_flag=self._environment_combo.currentData(),
                brightness_flag=self._brightness_combo.currentData(),
            )
        except SaveError as exc:
            dialogs.show_error(self, "Cannot save", str(exc))
            return
        except CropError as exc:
            dialogs.show_error(self, "Invalid crop region", str(exc))
            return

        existing = [crop for crop in planned if crop.exists]
        overwrite = False
        if existing:
            names = [crop.destination.name for crop in existing]
            answer = dialogs.ask_overwrite(self, names)
            if answer is None:
                return  # User cancelled.
            overwrite = answer

        try:
            saved = save_crops(planned, overwrite)
        except OSError as exc:
            dialogs.show_error(self, "Save failed", f"Could not write the files: {exc}")
            return

        if planned and all(crop.destination.exists() for crop in planned):
            self._processed_images.add(self._current_image.path.resolve())
            self._update_processed_indicator()

        if saved:
            self._status_label.setText(
                f"Saved {len(saved)} crop(s) to {self._destination_folder}"
            )
        else:
            self._status_label.setText("Nothing was saved: all files already exist.")
