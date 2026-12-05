"""Gemini SDK helpers, Pydantic alert schema, station tools, and gTTS audio output."""

from __future__ import annotations

import io
import json
import os
import re
import threading
from functools import lru_cache
from typing import Any, Literal

from dotenv import load_dotenv
from google import genai
from google.genai import types
from gtts import gTTS
from pydantic import BaseModel, Field, ValidationError

from prompts import ALERT_SYSTEM_PROMPT, GUIDE_SYSTEM_PROMPT
from storage import has_valid_coords, load_stations

load_dotenv()

DEFAULT_MODEL = "gemini-3.5-flash-lite"
REQUEST_TIMEOUT_MS = 30000

LANGUAGE_CODES = {
    "English": "en",
    "Hindi": "hi",
    "Marathi": "mr",
}


class StructuredAlert(BaseModel):
    """Structured emergency alert extracted from rider voice audio."""

    transcript: str
    language_detected: str
    category: Literal[
        "harassment",
        "medical",
        "theft",
        "stuck_or_lost",
        "accessibility_help",
        "other",
        "unknown",
    ]
    urgency: Literal["low", "medium", "high", "critical"]
    summary_en: str
    station_mentioned: str | None = None
    direction: str | None = None
    coach: str | None = None
    passenger_needs: list[str] = Field(default_factory=list)
    confidence: Literal["low", "medium", "high"]
    missing_info: list[str] = Field(default_factory=list)
    recommended_staff_action: str


def _get_model_name() -> str:
    """Read GEMINI_MODEL from environment (.env), falling back to default."""
    load_dotenv(override=False)
    model = (os.getenv("GEMINI_MODEL") or "").strip()
    return model or DEFAULT_MODEL


_CLIENT_LOCK = threading.Lock()
_CACHED_CLIENTS: dict[str, genai.Client] = {}


def _get_client() -> genai.Client:
    """Return a cached Gemini client using GEMINI_API_KEY from environment (.env)."""
    load_dotenv(override=False)
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise ValueError("GEMINI_API_KEY is not configured in .env.")
    with _CLIENT_LOCK:
        client = _CACHED_CLIENTS.get(api_key)
        if client is None:
            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS),
            )
            _CACHED_CLIENTS[api_key] = client
        return client


def _normalize_text(value: str | None) -> str:
    """Normalize station or text strings for safe comparison."""
    if not value:
        return ""
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _resolve_station(query: str, stations: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Match a station name or alias case-insensitively (exact, then partial substring)."""
    norm_q = _normalize_text(query)
    if not norm_q:
        return None

    # Exact match on name or aliases first.
    for st_obj in stations:
        candidates = [st_obj.get("name", "")] + list(st_obj.get("aliases") or [])
        if any(_normalize_text(c) == norm_q for c in candidates):
            return st_obj

    # Substring match on name or aliases.
    for st_obj in stations:
        candidates = [st_obj.get("name", "")] + list(st_obj.get("aliases") or [])
        for cand in candidates:
            norm_cand = _normalize_text(cand)
            if norm_cand and (norm_q in norm_cand or norm_cand in norm_q):
                return st_obj
    return None


def _resolve_non_metro(query: str, areas: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Match a non-metro Pune locality by name or alias."""
    norm_q = _normalize_text(query)
    if not norm_q:
        return None

    for area in areas:
        candidates = [area.get("name", "")] + list(area.get("aliases") or [])
        if any(_normalize_text(c) == norm_q for c in candidates):
            return area

    for area in areas:
        candidates = [area.get("name", "")] + list(area.get("aliases") or [])
        for cand in candidates:
            norm_cand = _normalize_text(cand)
            if norm_cand and (norm_q in norm_cand or norm_cand in norm_q):
                return area
    return None


def _find_shortest_metro_path(
    origin_name: str,
    dest_name: str,
    lines: dict[str, Any],
) -> list[tuple[str, str]] | None:
    """Find shortest path of (station_name, via_line_id) using BFS across all metro lines."""
    from collections import deque

    if origin_name == dest_name:
        return [(origin_name, "")]

    adj: dict[str, list[tuple[str, str]]] = {}
    for line_id, line_info in lines.items():
        seq = line_info.get("stations") or []
        for idx in range(len(seq) - 1):
            a, b = seq[idx], seq[idx + 1]
            adj.setdefault(a, []).append((b, line_id))
            adj.setdefault(b, []).append((a, line_id))

    queue = deque([(origin_name, [(origin_name, "")])])
    visited = {origin_name}

    while queue:
        curr, path = queue.popleft()
        for nxt, line_id in adj.get(curr, []):
            if nxt in visited:
                continue
            new_path = path + [(nxt, line_id)]
            if nxt == dest_name:
                return new_path
            visited.add(nxt)
            queue.append((nxt, new_path))
    return None


def _leg_direction(line_info: dict[str, Any], from_station: str, next_station: str) -> str:
    """Determine 'towards <terminal>' string for a consecutive step on a line."""
    seq = line_info.get("stations") or []
    terminals = line_info.get("terminals") or []
    if from_station in seq and next_station in seq and len(terminals) >= 2:
        if seq.index(next_station) > seq.index(from_station):
            return f"towards {terminals[-1]}"
        return f"towards {terminals[0]}"
    return "Check platform display"


def _match_platform_info(station_obj: dict[str, Any], direction: str) -> str:
    """Look up platform guidance matching a direction string."""
    platforms = station_obj.get("platforms") or {}
    if direction in platforms:
        return platforms[direction]
    norm_dir = _normalize_text(direction)
    for k, v in platforms.items():
        if _normalize_text(k) in norm_dir or norm_dir in _normalize_text(k):
            return v
    return "Follow overhead platform direction signage at concourse."


# ---------------------------------------------------------------------------
# Phase 3 Python tools for Gemini automatic function calling (read stations.json)
# ---------------------------------------------------------------------------


def plan_route(origin: str, destination: str) -> dict[str, Any]:
    """Plan a Pune Metro route between two stations or Pune localities (with last-mile options).

    Args:
        origin: Starting metro station or Pune locality name.
        destination: Target metro station or Pune locality name.

    Returns:
        Detailed route dictionary including entry/boarding, platform, direction,
        in-between stations, estimated travel time, interchange notes, exits, and
        last-mile transport options when a place has no metro station.
    """
    data = load_stations()
    stations = data.get("stations", [])
    lines = data.get("lines") or {}
    non_metro_areas = data.get("non_metro_destinations") or []
    station_map = {s.get("name"): s for s in stations if s.get("name")}
    available = [s.get("name", "") for s in stations]

    origin_obj = _resolve_station(origin, stations)
    origin_area = None if origin_obj else _resolve_non_metro(origin, non_metro_areas)
    if origin_area:
        origin_obj = _resolve_station(origin_area.get("nearest_station", ""), stations)

    dest_obj = _resolve_station(destination, stations)
    dest_area = None if dest_obj else _resolve_non_metro(destination, non_metro_areas)
    if dest_area:
        dest_obj = _resolve_station(dest_area.get("nearest_station", ""), stations)

    if not origin_obj or not dest_obj:
        missing = []
        if not origin_obj:
            missing.append(f"origin '{origin}'")
        if not dest_obj:
            missing.append(f"destination '{destination}'")
        return {
            "ok": False,
            "is_sample_data": True,
            "error": f"Could not find {', '.join(missing)} in Pune Metro stations or known Pune areas.",
            "available_stations": available,
            "available_non_metro_areas": [a.get("name", "") for a in non_metro_areas],
        }

    origin_name = origin_obj["name"]
    dest_name = dest_obj["name"]

    first_mile_info = None
    if origin_area:
        first_mile_info = {
            "requested_origin": origin_area["name"],
            "nearest_metro_station": origin_name,
            "options": origin_area.get("last_mile_options", []),
            "notes": origin_area.get("notes", ""),
        }

    last_mile_info = None
    if dest_area:
        last_mile_info = {
            "requested_destination": dest_area["name"],
            "nearest_metro_station": dest_name,
            "recommended_exit": dest_area.get("recommended_exit", ""),
            "last_mile_options": dest_area.get("last_mile_options", []),
            "notes": dest_area.get("notes", ""),
        }

    if origin_name == dest_name:
        return {
            "ok": True,
            "is_sample_data": True,
            "origin": origin_name,
            "destination": dest_name,
            "direction": "Already at destination station",
            "num_stops": 0,
            "stops_between": [],
            "all_stops": [origin_name],
            "estimated_minutes": 0,
            "legs": [],
            "first_mile_info": first_mile_info,
            "last_mile_info": last_mile_info,
            "origin_exits": origin_obj.get("exits", []),
            "destination_exits": dest_obj.get("exits", []),
        }

    raw_path = _find_shortest_metro_path(origin_name, dest_name, lines)
    if not raw_path or len(raw_path) < 2:
        return {
            "ok": False,
            "is_sample_data": True,
            "error": f"No connected metro path found between '{origin_name}' and '{dest_name}'.",
        }

    # Group consecutive edges sharing the same line_id into clean journey legs.
    legs: list[dict[str, Any]] = []
    cur_line = raw_path[1][1]
    cur_stops = [raw_path[0][0], raw_path[1][0]]

    for st_name, line_id in raw_path[2:]:
        if line_id == cur_line:
            cur_stops.append(st_name)
        else:
            legs.append({"line_id": cur_line, "all_stops": cur_stops})
            cur_line = line_id
            cur_stops = [cur_stops[-1], st_name]
    legs.append({"line_id": cur_line, "all_stops": cur_stops})

    total_minutes = 0.0
    for idx, leg in enumerate(legs):
        line_info = lines.get(leg["line_id"], {})
        stops = leg["all_stops"]
        from_st = stops[0]
        to_st = stops[-1]
        from_obj = station_map.get(from_st, {})
        to_obj = station_map.get(to_st, {})
        direction = _leg_direction(line_info, from_st, stops[1])
        avg_min = float(line_info.get("avg_minutes_per_stop", 2.5))
        leg_minutes = round((len(stops) - 1) * avg_min)
        total_minutes += leg_minutes

        leg["line_name"] = line_info.get("name", leg["line_id"])
        leg["from_station"] = from_st
        leg["to_station"] = to_st
        leg["direction"] = direction
        leg["platform"] = _match_platform_info(from_obj, direction)
        leg["entry_and_boarding"] = from_obj.get("entry_and_boarding", "")
        leg["num_stops"] = len(stops) - 1
        leg["stops_between"] = stops[1:-1]
        leg["estimated_minutes"] = leg_minutes
        leg["exit_info"] = to_obj.get("exits", [])
        if idx < len(legs) - 1:
            leg["interchange_note"] = to_obj.get(
                "interchange_notes",
                f"Get down at {to_st} and follow signage to change lines.",
            )

    all_stops = [raw_path[0][0]] + [s for s, _ in raw_path[1:]]
    first_leg = legs[0]
    summary_direction = (
        first_leg["direction"]
        if len(legs) == 1
        else f"{first_leg['direction']} (then interchange at {first_leg['to_station']})"
    )

    return {
        "ok": True,
        "is_sample_data": True,
        "origin": origin_name,
        "destination": dest_name,
        "direction": summary_direction,
        "num_stops": len(all_stops) - 1,
        "stops_between": all_stops[1:-1],
        "all_stops": all_stops,
        "estimated_minutes": int(round(total_minutes)),
        "legs": legs,
        "first_mile_info": first_mile_info,
        "last_mile_info": last_mile_info,
        "origin_exits": origin_obj.get("exits", []),
        "destination_exits": dest_obj.get("exits", []),
        "origin_exit_data_verified": bool(origin_obj.get("exit_data_verified", False)),
        "destination_exit_data_verified": bool(dest_obj.get("exit_data_verified", False)),
        "signboard_notice": (
            "Please confirm on the station signboard."
            if not (origin_obj.get("exit_data_verified", False) and dest_obj.get("exit_data_verified", False))
            else None
        ),
    }


def get_station_info(station: str, need: str = "general") -> dict[str, Any]:
    """Look up sample entry, platform, lift, exit, help point, and accessibility info for a station.

    Args:
        station: Name of the Pune Metro station or nearby locality.
        need: Rider need such as wheelchair, visually_impaired, elderly, or general.

    Returns:
        Dictionary containing platforms, entry_and_boarding, lift_info, exits,
        help_point_info, nearby_landmarks, and accessibility_notes.
    """
    data = load_stations()
    stations = data.get("stations", [])
    non_metro_areas = data.get("non_metro_destinations") or []
    st_obj = _resolve_station(station, stations)

    if not st_obj:
        area = _resolve_non_metro(station, non_metro_areas)
        if area:
            nearest = _resolve_station(area.get("nearest_station", ""), stations)
            return {
                "ok": True,
                "is_sample_data": True,
                "has_metro_station": False,
                "requested_place": area["name"],
                "nearest_station": area.get("nearest_station"),
                "recommended_exit": area.get("recommended_exit"),
                "last_mile_options": area.get("last_mile_options", []),
                "notes": area.get("notes", ""),
                "nearest_station_info": {
                    "lift_info": nearest.get("lift_info") if nearest else None,
                    "exits": nearest.get("exits") if nearest else [],
                    "help_point_info": nearest.get("help_point_info") if nearest else None,
                },
            }
        return {
            "ok": False,
            "is_sample_data": True,
            "error": f"Station '{station}' was not found in Pune Metro sample data.",
            "available_stations": [s.get("name", "") for s in stations],
        }

    exit_verified = bool(st_obj.get("exit_data_verified", False))
    gps_ok = has_valid_coords(st_obj)
    return {
        "ok": True,
        "is_sample_data": True,
        "has_metro_station": True,
        "station": st_obj["name"],
        "lines": st_obj.get("lines", []),
        "is_interchange": st_obj.get("is_interchange", False),
        "interchange_notes": st_obj.get("interchange_notes", ""),
        "entry_and_boarding": st_obj.get("entry_and_boarding", ""),
        "platforms": st_obj.get("platforms", {}),
        "need_requested": need or "general",
        "lift_info": st_obj.get("lift_info", "Not available"),
        "exits": st_obj.get("exits", []),
        "help_point_info": st_obj.get("help_point_info", "Not available"),
        "nearby_landmarks": st_obj.get("nearby_landmarks", []),
        "accessibility_notes": st_obj.get("accessibility_notes", "Not available"),
        "exit_data_verified": exit_verified,
        "signboard_notice": None if exit_verified else "Please confirm on the station signboard.",
        "has_gps_data": gps_ok,
        "gps_note": "gps_ready" if gps_ok else "no GPS data for this station",
    }


# ---------------------------------------------------------------------------
# Phase 2: SOS Voice Alert Structuring
# ---------------------------------------------------------------------------


def analyze_sos_audio(
    audio_bytes: bytes,
    mime_type: str,
    selected_station: str,
    selected_direction: str,
) -> dict[str, Any]:
    """Send SOS voice audio to Gemini and return structured alert fields or failure status.

    Retries once if Gemini returns invalid JSON. Never raises to callers.
    """
    if not audio_bytes:
        return {"ai_status": "failed", "error": "Empty audio recording."}

    safe_mime = (mime_type or "audio/wav").strip() or "audio/wav"

    try:
        client = _get_client()
        model_name = _get_model_name()
    except Exception as exc:
        return {"ai_status": "failed", "error": str(exc)}

    user_context = (
        f"Context from rider's screen (do not copy unless needed for comparison; "
        f"extract only what is spoken in the audio): "
        f"selected_station='{selected_station}', selected_direction='{selected_direction}'."
    )
    audio_part = types.Part.from_bytes(data=audio_bytes, mime_type=safe_mime)

    parsed: StructuredAlert | None = None
    last_error = "Unknown AI error."

    # Retry once only when the model returns invalid JSON / schema validation error.
    for attempt in range(2):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=[user_context, audio_part],
                config=types.GenerateContentConfig(
                    system_instruction=ALERT_SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=StructuredAlert,
                    temperature=0.1,
                ),
            )
            raw_text = (response.text or "").strip()
            if not raw_text:
                raise json.JSONDecodeError("Empty response text", "", 0)
            payload = json.loads(raw_text)
            parsed = StructuredAlert.model_validate(payload)
            break
        except (json.JSONDecodeError, ValidationError) as exc:
            last_error = f"Invalid structured output from Gemini: {exc}"
            if attempt == 0:
                continue
            return {"ai_status": "failed", "error": last_error}
        except Exception as exc:
            return {"ai_status": "failed", "error": str(exc)}

    if parsed is None:
        return {"ai_status": "failed", "error": last_error}

    missing_info = list(parsed.missing_info)

    # Keep the rider-selected station as official; flag any spoken station mismatch for staff.
    if parsed.station_mentioned and parsed.station_mentioned.strip():
        mentioned_norm = _normalize_text(parsed.station_mentioned)
        selected_norm = _normalize_text(selected_station)
        if mentioned_norm and mentioned_norm != selected_norm and (
            mentioned_norm not in selected_norm and selected_norm not in mentioned_norm
        ):
            mismatch_note = (
                f"Station mismatch: audio mentioned '{parsed.station_mentioned}', "
                f"but selected station is '{selected_station}' — staff to confirm."
            )
            if mismatch_note not in missing_info:
                missing_info.append(mismatch_note)

    return {
        "ai_status": "processed",
        "transcript": parsed.transcript,
        "language_detected": parsed.language_detected,
        "category": parsed.category,
        "urgency": parsed.urgency,
        "summary_en": parsed.summary_en,
        "station_mentioned": parsed.station_mentioned,
        "direction_mentioned": parsed.direction,
        "coach": parsed.coach,
        "passenger_needs": parsed.passenger_needs,
        "confidence": parsed.confidence,
        "missing_info": missing_info,
        "recommended_staff_action": parsed.recommended_staff_action,
    }


# ---------------------------------------------------------------------------
# Phase 3: Metro Guide (Function Calling + gTTS)
# ---------------------------------------------------------------------------


class StructuredMetroVoice(BaseModel):
    """Structured station/deviation check extracted from rider voice input."""

    transcript: str
    language_detected: str
    intent: Literal[
        "station_reached",
        "missed_metro",
        "wrong_direction",
        "missed_interchange",
        "wrong_station_exit",
        "unknown",
    ]
    station_mentioned: str | None = None


def interpret_metro_voice_status(
    audio_bytes: bytes,
    mime_type: str = "audio/wav",
    current_trip: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Extract station or missed-metro intent from rider voice (Marathi, Hindi, English, Hinglish)."""
    if not audio_bytes:
        return {"ok": False, "error": "Empty voice recording."}

    try:
        client = _get_client()
        model_name = _get_model_name()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    data = load_stations()
    station_names = [s.get("name", "") for s in data.get("stations", []) if s.get("name")]
    trip_ctx = ""
    if current_trip:
        trip_ctx = (
            f"Active trip: {current_trip.get('origin')} to {current_trip.get('destination')}, "
            f"last confirmed: {current_trip.get('last_confirmed_station')}, "
            f"expected next: {current_trip.get('expected_next_station')}."
        )

    prompt = (
        "Listen to the Pune Metro rider's short voice note (may be Marathi, Hindi, English, or Hinglish). "
        "Extract: 1) transcript in the spoken script/language, 2) language_detected, "
        "3) intent: 'station_reached' if they say which station they see/are at/reached, "
        "'missed_metro' if they missed the train, 'wrong_direction' if they say wrong train/direction, "
        "'missed_interchange' if they missed changing lines, 'wrong_station_exit' if they exited at the wrong stop, "
        "else 'unknown', 4) station_mentioned matched if possible to one of: "
        f"{', '.join(station_names)}. {trip_ctx}"
    )
    safe_mime = (mime_type or "audio/wav").strip() or "audio/wav"
    audio_part = types.Part.from_bytes(data=audio_bytes, mime_type=safe_mime)

    for lvl in ("minimal", "low"):
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=[prompt, audio_part],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=StructuredMetroVoice,
                    temperature=0.0,
                    max_output_tokens=180,
                    thinking_config=types.ThinkingConfig(thinking_level=lvl),
                ),
            )
            raw = (resp.text or "").strip()
            parsed = StructuredMetroVoice.model_validate(json.loads(raw))
            resolved_name = None
            if parsed.station_mentioned:
                st_obj = _resolve_station(parsed.station_mentioned, data.get("stations", []))
                resolved_name = st_obj["name"] if st_obj else parsed.station_mentioned.strip()
            return {
                "ok": True,
                "transcript": parsed.transcript,
                "language_detected": parsed.language_detected,
                "intent": parsed.intent,
                "station_mentioned": resolved_name,
            }
        except Exception as exc:
            err_s = str(exc)
            if lvl == "minimal" and any(t in err_s for t in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED")):
                continue
            return {"ok": False, "error": err_s}
    return {"ok": False, "error": "Voice check unavailable."}


def _extract_local_metro_context(
    text_query: str,
    current_station: str | None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Pre-match stations/localities locally in <1ms so text Metro Guide avoids tool roundtrips."""
    nq = _normalize_text(text_query)
    if not nq:
        return None, None

    data = load_stations()
    stations = data.get("stations", [])
    areas = data.get("non_metro_destinations", [])

    # Find all station/area mentions ordered by position in the query string.
    found: list[tuple[int, str]] = []
    seen_names: set[str] = set()
    for item in stations + areas:
        canonical = item.get("name", "")
        if not canonical:
            continue
        best_pos = None
        for cand in [canonical] + list(item.get("aliases") or []):
            nc = _normalize_text(cand)
            if len(nc) < 3:
                continue
            idx = nq.find(nc)
            if idx != -1 and (best_pos is None or idx < best_pos):
                best_pos = idx
        if best_pos is not None and canonical not in seen_names:
            seen_names.add(canonical)
            found.append((best_pos, canonical))

    found.sort(key=lambda x: x[0])
    places = [name for _, name in found]

    route_res = None
    info_res = None
    if len(places) >= 2:
        route_res = plan_route(places[0], places[1])
        info_res = get_station_info(places[1])
    elif len(places) == 1:
        target = places[0]
        info_res = get_station_info(target)
        route_keywords = (
            "how", "go", "travel", "route", "reach", "metro", "to ", "from ",
            "kase", "jayche", "jana", "jaun", "kaise", "pahunch",
        )
        if current_station and target != current_station and any(k in nq for k in route_keywords):
            route_res = plan_route(current_station, target)
        elif any(k in text_query for k in ("कसे", "जायचे", "जावे", "पहुंच", "जाना", "कैसे")) and current_station and target != current_station:
            route_res = plan_route(current_station, target)

    return route_res, info_res


def _clean_text_for_tts(text: str, language: str) -> str:
    """Strip Markdown and punctuation symbols so gTTS (especially Marathi) speaks smoothly."""
    if not text:
        return ""
    s = text.strip()

    to_word = {"Marathi": " ते ", "Hindi": " से ", "English": " to "}.get(language, " to ")
    or_word = {"Marathi": " किंवा ", "Hindi": " या ", "English": " or "}.get(language, " or ")

    # Remove Markdown bold/italic/code/headings and bullet glyphs.
    s = re.sub(r"[*_`#•●▪►]", "", s)
    s = s.replace("→", to_word).replace("->", to_word).replace("&rarr;", to_word)
    s = re.sub(r"\s*/\s*", or_word, s)
    # Turn parentheses, pipes, colons, semicolons, and em-dashes into gentle commas.
    s = re.sub(r"[()\[\]{}|:—–]+", ", ", s)
    # Convert "1)" or "1." list prefixes into "1, " so gTTS doesn't pronounce bracket/dot.
    s = re.sub(r"(?m)^\s*(\d+)[).]\s*", r"\1, ", s)
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"(\s*,\s*)+", ", ", s)
    s = s.strip(" ,")
    return s


def _compact_context(pre_route: dict[str, Any] | None, pre_info: dict[str, Any] | None) -> dict[str, Any]:
    """Shrink pre-matched route/station dicts to essential fields for ultra-fast Gemini prompt."""
    out: dict[str, Any] = {}
    if pre_route and pre_route.get("ok"):
        out["route"] = {
            "origin": pre_route.get("origin"),
            "destination": pre_route.get("destination"),
            "direction": pre_route.get("direction"),
            "num_stops": pre_route.get("num_stops"),
            "estimated_minutes": pre_route.get("estimated_minutes"),
            "legs": [
                {
                    "line": lg.get("line_name"),
                    "from": lg.get("from_station"),
                    "to": lg.get("to_station"),
                    "direction": lg.get("direction"),
                    "platform": lg.get("platform"),
                    "stops": lg.get("num_stops"),
                    "stops_between": lg.get("stops_between"),
                    "interchange_note": lg.get("interchange_note"),
                }
                for lg in (pre_route.get("legs") or [])
            ],
            "last_mile": pre_route.get("last_mile_info"),
            "signboard_notice": pre_route.get("signboard_notice"),
        }
    if pre_info and pre_info.get("ok"):
        out["station_info"] = {
            "station": pre_info.get("station") or pre_info.get("requested_place"),
            "lift_info": pre_info.get("lift_info"),
            "exits": pre_info.get("exits"),
            "help_point_info": pre_info.get("help_point_info"),
            "accessibility_notes": pre_info.get("accessibility_notes"),
            "signboard_notice": pre_info.get("signboard_notice"),
        }
    return out


def ask_metro_guide(
    language: str,
    text_query: str | None = None,
    audio_bytes: bytes | None = None,
    mime_type: str = "audio/wav",
    current_station: str | None = None,
) -> dict[str, Any]:
    """Query the MetroSaathi Guide with fast single-turn pre-routing or minimal-thinking tools."""
    cleaned_text = (text_query or "").strip()
    if not cleaned_text and not audio_bytes:
        return {"ok": False, "error": "Please type a question or record your voice first."}

    try:
        client = _get_client()
        model_name = _get_model_name()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    station_ctx = f" | Current selected station: {current_station}" if current_station else ""

    # Fast single-turn path for text queries when stations/places resolve locally (~1-2s).
    if cleaned_text and not audio_bytes:
        pre_route, pre_info = _extract_local_metro_context(cleaned_text, current_station)
        context_payload = _compact_context(pre_route, pre_info)
        if context_payload:
            fast_prompt = (
                f"Selected reply language: {language}{station_ctx}\n"
                f"Question: {cleaned_text}\n"
                f"Verified sample metro data (use ONLY these facts): "
                f"{json.dumps(context_payload, ensure_ascii=False)}"
            )
            for lvl in ("minimal", "low"):
                try:
                    resp = client.models.generate_content(
                        model=model_name,
                        contents=fast_prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=GUIDE_SYSTEM_PROMPT,
                            temperature=0.1,
                            max_output_tokens=180,
                            thinking_config=types.ThinkingConfig(thinking_level=lvl),
                        ),
                    )
                    reply = (resp.text or "").strip()
                    if reply:
                        return {"ok": True, "reply": reply, "route": pre_route if (pre_route and pre_route.get("ok")) else None}
                except Exception as exc:
                    if lvl == "minimal" and any(
                        t in str(exc) for t in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED")
                    ):
                        continue
                    break

    contents: list[Any] = [f"Selected reply language: {language}{station_ctx}"]
    if cleaned_text:
        contents.append(cleaned_text)
    if audio_bytes:
        safe_mime = (mime_type or "audio/wav").strip() or "audio/wav"
        contents.append(types.Part.from_bytes(data=audio_bytes, mime_type=safe_mime))

    captured_route: dict[str, Any] = {"val": None}

    def _plan_route_tool(origin: str, destination: str) -> dict[str, Any]:
        res = plan_route(origin, destination)
        if res.get("ok"):
            captured_route["val"] = res
        return res

    _plan_route_tool.__name__ = "plan_route"
    _plan_route_tool.__doc__ = plan_route.__doc__

    last_err = ""
    attempts = [(model_name, "minimal"), (model_name, "low")]
    if model_name != "gemini-3.5-flash":
        attempts.append(("gemini-3.5-flash", "minimal"))

    for candidate_model, lvl in attempts:
        try:
            chat = client.chats.create(
                model=candidate_model,
                config=types.GenerateContentConfig(
                    system_instruction=GUIDE_SYSTEM_PROMPT,
                    tools=[_plan_route_tool, get_station_info],
                    temperature=0.1,
                    max_output_tokens=280,
                    thinking_config=types.ThinkingConfig(thinking_level=lvl),
                ),
            )
            response = chat.send_message(contents)
            reply = (response.text or "").strip()
            if not reply:
                return {"ok": False, "error": "Metro Guide returned an empty response."}
            return {"ok": True, "reply": reply, "route": captured_route["val"]}
        except Exception as exc:
            last_err = str(exc)
            if any(tok in last_err for tok in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED")):
                continue
            return {"ok": False, "error": last_err}
    return {"ok": False, "error": last_err}


@lru_cache(maxsize=64)
def text_to_speech_bytes(text: str, language: str) -> bytes | None:
    """Convert reply text to MP3 bytes via gTTS after sanitizing punctuation/Markdown."""
    cleaned = _clean_text_for_tts(text, language)
    if not cleaned:
        return None
    lang_code = LANGUAGE_CODES.get(language, "en")
    try:
        tts = gTTS(text=cleaned, lang=lang_code)
        buf = io.BytesIO()
        tts.write_to_fp(buf)
        buf.seek(0)
        return buf.read()
    except Exception:
        return None
