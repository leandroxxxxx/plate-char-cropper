"""Optional, uncommitted per-checkout defaults."""

import json
import math
from pathlib import Path
from typing import Any

from platechar_annotator.models.selection import DEFAULT_SIZE_FRACTION

_CONFIG_PATH = Path(__file__).resolve().parents[3] / ".local_config.json"


def load_default_aspect_ratio() -> tuple[float, float]:
    """Read the local W:H default, falling back to 9:16 on bad/missing config."""
    try:
        config = json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
        ratio = config["aspect_ratio"]
        width, height = float(ratio["width"]), float(ratio["height"])
        if math.isfinite(width) and math.isfinite(height) and width > 0 and height > 0:
            return width, height
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return 9.0, 16.0


def load_group_pan_range_fraction() -> float:
    """Read max group-pan travel as a fraction of image size (default 0.1)."""
    try:
        config = json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
        value = float(config["group_pan_range_fraction"])
        if math.isfinite(value) and 0 < value <= 1:
            return value
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return 0.1


def load_zoom_step_fraction() -> float:
    """Read wheel zoom change per notch (default 0.05, or 5%)."""
    try:
        config = json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
        value = float(config["zoom_step_fraction"])
        if math.isfinite(value) and 0 < value <= 0.5:
            return value
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return 0.05


def load_default_rectangle_size_fraction() -> float:
    """Read initial rectangle size as a fraction of the available maximum."""
    try:
        config = json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
        value = float(config["rectangle_size_fraction"])
        if math.isfinite(value) and 0.1 <= value <= 1:
            return value
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return DEFAULT_SIZE_FRACTION


def _read_config() -> dict[str, Any]:
    try:
        return json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}


def _write_config(config: dict[str, Any]) -> None:
    try:
        _CONFIG_PATH.write_text(json.dumps(config, indent=2), encoding="utf-8")
    except OSError:
        pass


def load_last_image_directory() -> Path | None:
    """Read the directory of the last opened image, if valid on disk."""
    config = _read_config()
    val = config.get("last_opened_image") or config.get("last_image_directory")
    if isinstance(val, str) and val.strip():
        p = Path(val.strip())
        try:
            if p.is_file():
                return p.parent
            if p.is_dir():
                return p
        except OSError:
            pass
    return None


def load_last_destination_folder() -> Path | None:
    """Read the last destination folder, if valid on disk."""
    config = _read_config()
    val = config.get("destination_folder") or config.get("last_destination_folder")
    if isinstance(val, str) and val.strip():
        p = Path(val.strip())
        try:
            if p.is_dir():
                return p
        except OSError:
            pass
    return None


def save_last_opened_image(path: Path | str) -> None:
    """Save the last opened image path to .local_config.json."""
    config = _read_config()
    config["last_opened_image"] = str(path)
    _write_config(config)


def save_last_destination_folder(folder: Path | str) -> None:
    """Save the destination folder to .local_config.json."""
    config = _read_config()
    config["destination_folder"] = str(folder)
    _write_config(config)
