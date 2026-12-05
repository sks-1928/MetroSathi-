"""Thread-safe JSON file storage for MetroSaathi alerts, stations, and journey recovery state."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
ALERTS_FILE = BASE_DIR / "alerts.json"
STATIONS_FILE = BASE_DIR / "stations.json"
JOURNEY_STATE_FILE = BASE_DIR / "journey_state.json"

# Module-level lock so concurrent Streamlit threads/tabs serialize file updates.
_FILE_LOCK = threading.Lock()


def _ensure_alerts_file() -> None:
    """Create alerts.json with an empty list if it does not exist."""
    if not ALERTS_FILE.exists():
        _atomic_write_json(ALERTS_FILE, [])


def _atomic_write_json(path: Path, data: Any) -> None:
    """Write JSON to a temp file in the same directory and atomically replace target."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        dir=str(path.parent),
        prefix=f".{path.stem}_",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
            json.dump(data, tmp_file, ensure_ascii=False, indent=2)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        raise


def load_alerts() -> list[dict[str, Any]]:
    """Load all alerts from alerts.json, returning [] if missing, empty, or invalid."""
    with _FILE_LOCK:
        _ensure_alerts_file()
        try:
            raw = ALERTS_FILE.read_text(encoding="utf-8").strip()
            if not raw:
                return []
            data = json.loads(raw)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []


def save_alert(alert: dict[str, Any]) -> dict[str, Any]:
    """Append a new alert to alerts.json (or replace if same id exists) and return it."""
    with _FILE_LOCK:
        _ensure_alerts_file()
        try:
            raw = ALERTS_FILE.read_text(encoding="utf-8").strip()
            alerts = json.loads(raw) if raw else []
            if not isinstance(alerts, list):
                alerts = []
        except (OSError, json.JSONDecodeError):
            alerts = []

        alert_copy = dict(alert)
        if "status_history" not in alert_copy:
            alert_copy["status_history"] = [
                {
                    "status": alert_copy.get("status", "Sent"),
                    "at": alert_copy.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "by": "system",
                }
            ]
        if "staff_notes" not in alert_copy:
            alert_copy["staff_notes"] = []

        alert_id = alert_copy.get("id")
        if alert_id and any(a.get("id") == alert_id for a in alerts):
            alerts = [alert_copy if a.get("id") == alert_id else a for a in alerts]
        else:
            alerts.append(alert_copy)

        _atomic_write_json(ALERTS_FILE, alerts)
        return alert_copy


def update_alert(alert_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
    """Update fields on an existing alert by id. Returns updated alert or None if not found."""
    if not alert_id or not isinstance(fields, dict):
        return None

    with _FILE_LOCK:
        _ensure_alerts_file()
        try:
            raw = ALERTS_FILE.read_text(encoding="utf-8").strip()
            alerts = json.loads(raw) if raw else []
            if not isinstance(alerts, list):
                alerts = []
        except (OSError, json.JSONDecodeError):
            return None

        updated: dict[str, Any] | None = None
        for idx, item in enumerate(alerts):
            if item.get("id") == alert_id:
                merged = {**item, **fields}
                if "status" in fields and fields["status"] != item.get("status"):
                    history = list(item.get("status_history") or [])
                    history.append(
                        {
                            "status": fields["status"],
                            "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "by": fields.get("updated_by", "staff"),
                        }
                    )
                    merged["status_history"] = history
                alerts[idx] = merged
                updated = merged
                break

        if updated is not None:
            _atomic_write_json(ALERTS_FILE, alerts)
        return updated


def add_alert_staff_note(alert_id: str, note: str, author: str = "Staff") -> dict[str, Any] | None:
    """Append a timestamped staff note to an alert."""
    clean_note = (note or "").strip()
    if not alert_id or not clean_note:
        return None
    with _FILE_LOCK:
        _ensure_alerts_file()
        try:
            raw = ALERTS_FILE.read_text(encoding="utf-8").strip()
            alerts = json.loads(raw) if raw else []
            if not isinstance(alerts, list):
                alerts = []
        except (OSError, json.JSONDecodeError):
            return None

        updated: dict[str, Any] | None = None
        for idx, item in enumerate(alerts):
            if item.get("id") == alert_id:
                notes = list(item.get("staff_notes") or [])
                notes.append(
                    {
                        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "by": author,
                        "note": clean_note,
                    }
                )
                merged = {**item, "staff_notes": notes}
                alerts[idx] = merged
                updated = merged
                break
        if updated is not None:
            _atomic_write_json(ALERTS_FILE, alerts)
        return updated


def has_alert_with_nonce(nonce: str) -> dict[str, Any] | None:
    """Return existing alert matching a client nonce, if already logged."""
    if not nonce:
        return None
    for alert in load_alerts():
        if alert.get("nonce") == nonce:
            return alert
    return None


def clear_alerts() -> None:
    """Remove all alerts from alerts.json (used for demo resets on the staff dashboard)."""
    with _FILE_LOCK:
        _atomic_write_json(ALERTS_FILE, [])


def get_alert_by_id(alert_id: str) -> dict[str, Any] | None:
    """Fetch a single alert by id, or None if not found."""
    if not alert_id:
        return None
    for alert in load_alerts():
        if alert.get("id") == alert_id:
            return alert
    return None


def load_stations() -> dict[str, Any]:
    """Load sample station metadata and directions from stations.json safely."""
    fallback: dict[str, Any] = {
        "line_name": "Pune Metro Network (Sample Data)",
        "is_sample_data": True,
        "disclaimer": "SAMPLE DATA FOR HACKATHON PROTOTYPE ONLY - NOT OFFICIAL PUNE METRO DATA.",
        "directions": ["towards Maan", "towards Civil Court"],
        "lines": {},
        "non_metro_destinations": [],
        "stations": [],
    }
    if not STATIONS_FILE.exists():
        return fallback
    try:
        data = json.loads(STATIONS_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return fallback
        stations = data.get("stations", [])
        if isinstance(stations, list):
            data["stations"] = sorted(stations, key=lambda s: s.get("order", 999))
        return data
    except (OSError, json.JSONDecodeError):
        return fallback


def has_valid_coords(station_obj: dict[str, Any]) -> bool:
    """Return True only when a station has numeric lat and lng coordinates."""
    if not isinstance(station_obj, dict):
        return False
    lat = station_obj.get("lat")
    lng = station_obj.get("lng")
    if isinstance(lat, bool) or isinstance(lng, bool):
        return False
    return isinstance(lat, (int, float)) and isinstance(lng, (int, float))


# ---------------------------------------------------------------------------
# Metro Recovery State Storage (No GPS)
# ---------------------------------------------------------------------------


def _default_journey_state() -> dict[str, Any]:
    """Return default structure for journey_state.json."""
    return {
        "active_metro_trip": None,
        "metro_trip_history": [],
        "metro_alerts": [],
        "live_data_available": False,
    }


def _read_journey_unlocked() -> dict[str, Any]:
    """Read journey_state.json safely (caller must hold _FILE_LOCK)."""
    defaults = _default_journey_state()
    if not JOURNEY_STATE_FILE.exists():
        _atomic_write_json(JOURNEY_STATE_FILE, defaults)
        return defaults
    try:
        raw = JOURNEY_STATE_FILE.read_text(encoding="utf-8").strip()
        if not raw:
            return defaults
        data = json.loads(raw)
        if not isinstance(data, dict):
            return defaults
        for k, v in defaults.items():
            if k not in data:
                data[k] = v
            elif v is not None and not isinstance(data[k], type(v)):
                data[k] = v
            elif k == "active_metro_trip" and data[k] is not None and not isinstance(data[k], dict):
                data[k] = None
        return data
    except (OSError, json.JSONDecodeError):
        return defaults


def load_journey_state() -> dict[str, Any]:
    """Load persisted Metro recovery trip and alerts state."""
    with _FILE_LOCK:
        return _read_journey_unlocked()


def mutate_journey_state(mutator: Any) -> Any:
    """Atomically read, mutate, and persist journey_state.json under _FILE_LOCK."""
    with _FILE_LOCK:
        data = _read_journey_unlocked()
        result = mutator(data)
        _atomic_write_json(JOURNEY_STATE_FILE, data)
        return result


def clear_journey_state() -> None:
    """Reset journey_state.json to defaults."""
    with _FILE_LOCK:
        _atomic_write_json(JOURNEY_STATE_FILE, _default_journey_state())
