"""Feasible Missed Metro / Wrong Train Detection & Route Recovery (No GPS)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from gemini_utils import get_station_info, plan_route
from storage import (
    has_alert_with_nonce,
    load_journey_state,
    load_stations,
    mutate_journey_state,
    save_alert,
)


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _extract_interchanges(route: dict[str, Any]) -> list[str]:
    """Return interchange station names between consecutive legs of a planned route."""
    legs = route.get("legs") or []
    return [str(leg.get("to_station")) for leg in legs[:-1] if leg.get("to_station")]


def _planned_route_summary(route: dict[str, Any]) -> str:
    if not route or not route.get("ok"):
        return "Unavailable"
    stops = route.get("all_stops") or []
    return (
        f"{route.get('origin')} -> {route.get('destination')} "
        f"({route.get('direction', '')}, {len(stops)} stops)"
    )


def calculate_metro_recovery(
    from_station: str,
    destination: str,
    live_data_available: bool = False,
    excluded_stations: set[str] | None = None,
) -> dict[str, Any]:
    """Recalculate a feasible metro route from from_station to destination using stations.json.

    Never fabricates live train arrivals, schedules, or nonexistent connections.
    """
    data = load_stations()
    if excluded_stations and from_station in excluded_stations:
        return {
            "ok": False,
            "from_station": from_station,
            "destination": destination,
            "live_data_available": live_data_available,
            "data_source": "Static Pune Metro prototype topology (stations.json)",
            "limitation": f"No alternate metro route is available from '{from_station}' to '{destination}'.",
            "next_step": "Exit to concourse, consult station Help Point / metro staff, or check last-mile road options.",
        }

    route = plan_route(from_station, destination)
    st_info = get_station_info(from_station)
    help_point = st_info.get("help_point_info") or "Ask metro platform staff or use station Help Point."
    lift_info = st_info.get("lift_info") or "Check concourse lift signage."

    if not route.get("ok"):
        return {
            "ok": False,
            "from_station": from_station,
            "destination": destination,
            "live_data_available": live_data_available,
            "data_source": "Static Pune Metro prototype topology (stations.json)",
            "limitation": route.get("error") or f"No alternate metro route found from '{from_station}' to '{destination}'.",
            "next_step": f"Stay at {from_station}, use Help Point ({help_point}), or ask metro staff.",
            "help_point_info": help_point,
            "lift_info": lift_info,
        }

    legs = route.get("legs") or []
    all_stops = route.get("all_stops") or [route.get("origin", from_station)]
    num_stops = int(route.get("num_stops", max(0, len(all_stops) - 1)))
    est_min = int(route.get("estimated_minutes", 0))
    interchanges = _extract_interchanges(route)

    steps: list[str] = []
    if not legs:
        steps.append(f"You are already at {route['origin']}, which is your destination station.")
    else:
        for idx, leg in enumerate(legs, start=1):
            between = leg.get("stops_between") or []
            via_txt = f" (via {', '.join(between)})" if between else ""
            steps.append(
                f"Leg {idx} — {leg.get('line_name', '')}: Go to {leg.get('platform', 'platform')} "
                f"and board {leg.get('direction', '')} at {leg.get('from_station', '')}."
            )
            steps.append(
                f"Ride {leg.get('num_stops', 0)} stop(s) to {leg.get('to_station', '')}{via_txt}."
            )
            if leg.get("interchange_note"):
                steps.append(f"Interchange at {leg.get('to_station', '')}: {leg['interchange_note']}")

    if live_data_available:
        duration_display = f"~{est_min} min (live schedule source)"
        data_source = "Verified live operational data + Pune Metro topology"
    else:
        duration_display = (
            f"~{est_min} min (estimated from sample ~2.5 min/stop topology; "
            "live train schedule/arrival times unavailable)"
        )
        data_source = "Fallback: static Pune Metro topology (stations.json) — live operational feed unavailable"

    return {
        "ok": True,
        "from_station": route.get("origin", from_station),
        "destination": route.get("destination", destination),
        "direction": route.get("direction", ""),
        "revised_stops": all_stops,
        "remaining_stops": num_stops,
        "interchanges": interchanges,
        "estimated_minutes": est_min,
        "duration_display": duration_display,
        "live_data_available": live_data_available,
        "data_source": data_source,
        "legs": legs,
        "steps": steps,
        "help_point_info": help_point,
        "lift_info": lift_info,
        "route": route,
        "stations_count": len(data.get("stations") or []),
    }


def _create_or_reuse_alert_unlocked(
    data: dict[str, Any],
    trip: dict[str, Any],
    alert_type: str,
    message: str,
    expected_station: str,
    last_confirmed_station: str,
    recovery: dict[str, Any] | None,
) -> tuple[dict[str, Any], bool]:
    """Create a unique, deduplicated missed-metro / route-deviation alert."""
    trip_id = trip["trip_id"]
    incident_key = f"{trip_id}:{alert_type}:{expected_station}:{last_confirmed_station}"

    alerts = list(data.get("metro_alerts") or [])
    for existing in alerts:
        if (
            existing.get("incident_key") == incident_key
            and existing.get("status") in {"Active", "Acknowledged"}
        ):
            return existing, True

    alert_id = f"MM-{uuid.uuid4().hex[:8].upper()}"
    alert = {
        "id": alert_id,
        "incident_key": incident_key,
        "trip_id": trip_id,
        "alert_type": alert_type,
        "timestamp": _now_str(),
        "planned_route": trip.get("planned_route_summary", ""),
        "expected_station": expected_station,
        "last_confirmed_station": last_confirmed_station,
        "destination": trip.get("destination", ""),
        "journey_status": trip.get("status", "Deviation Detected"),
        "message": message,
        "status": "Active",
        "recovery": recovery,
    }
    alerts.append(alert)
    if len(alerts) > 50:
        alerts = alerts[-50:]
    data["metro_alerts"] = alerts
    return alert, False


def start_metro_trip(
    origin: str,
    destination: str,
    boarding_confirmed: bool = True,
    live_data_available: bool = False,
) -> dict[str, Any]:
    """Initialize and persist a planned metro trip (user-confirmed, no GPS)."""
    route = plan_route(origin, destination)
    if not route.get("ok"):
        return {"ok": False, "error": route.get("error", "Could not plan metro trip.")}

    all_stops = list(route.get("all_stops") or [route.get("origin", origin)])
    first_st = all_stops[0]
    next_st = all_stops[1] if len(all_stops) > 1 else "Arrived"
    trip_id = f"MTRIP-{uuid.uuid4().hex[:8].upper()}"

    def _mut(data: dict[str, Any]) -> dict[str, Any]:
        data["live_data_available"] = bool(live_data_available)
        trip: dict[str, Any] = {
            "trip_id": trip_id,
            "active": True,
            "status": "In Progress" if boarding_confirmed else "Planned",
            "origin": route.get("origin", origin),
            "destination": route.get("destination", destination),
            "expected_direction": route.get("direction", ""),
            "expected_stops": all_stops,
            "interchange_stations": _extract_interchanges(route),
            "planned_route": route,
            "planned_route_summary": _planned_route_summary(route),
            "boarding_confirmed": bool(boarding_confirmed),
            "current_index": 0,
            "last_confirmed_station": first_st,
            "expected_next_station": next_st,
            "stops_remaining": max(0, len(all_stops) - 1),
            "last_confirmed_at": _now_str(),
            "started_at": _now_str(),
            "pending_recovery": None,
            "active_alert_id": None,
        }
        data["active_metro_trip"] = trip
        return trip

    trip = mutate_journey_state(_mut)
    return {"ok": True, "trip": trip, "route": route}


def set_live_data_availability(available: bool) -> bool:
    """Toggle whether verified live operational metro data is simulated as available."""

    def _mut(data: dict[str, Any]) -> bool:
        data["live_data_available"] = bool(available)
        return data["live_data_available"]

    return mutate_journey_state(_mut)


def _check_missed_interchange(
    trip: dict[str, Any],
    resolved_station: str,
) -> tuple[bool, str | None]:
    """Detect if the user stayed on the pre-interchange line past an expected interchange."""
    route = trip.get("planned_route") or {}
    legs = route.get("legs") or []
    if len(legs) < 2:
        return False, None

    cur_idx = int(trip.get("current_index", 0))
    expected_stops = list(trip.get("expected_stops") or [])
    data = load_stations()
    lines = data.get("lines") or {}

    # Check each upcoming interchange leg transition.
    for leg_idx in range(len(legs) - 1):
        ic_station = legs[leg_idx].get("to_station")
        prev_line_id = legs[leg_idx].get("line_id")
        if not ic_station or ic_station not in expected_stops:
            continue
        ic_idx = expected_stops.index(ic_station)
        if cur_idx <= ic_idx and resolved_station not in expected_stops:
            prev_line_stops = (lines.get(prev_line_id) or {}).get("stations") or []
            if resolved_station in prev_line_stops:
                # Rider is still on prev_line_id at a station beyond the interchange!
                return True, ic_station
    return False, None


def confirm_metro_station(confirmed_station: str) -> dict[str, Any]:
    """Confirm reaching a station and detect direction mismatch, missed interchange, or off-route exit."""

    def _mut(data: dict[str, Any]) -> dict[str, Any]:
        trip = data.get("active_metro_trip")
        if not trip or not trip.get("active"):
            return {"ok": False, "error": "No active planned metro trip."}

        live_avail = bool(data.get("live_data_available", False))
        expected_stops = list(trip.get("expected_stops") or [])
        cur_idx = int(trip.get("current_index", 0))
        expected_next = str(trip.get("expected_next_station") or expected_stops[min(cur_idx + 1, len(expected_stops) - 1)])
        dest = str(trip.get("destination") or "")

        probe = plan_route(confirmed_station, dest)
        if not probe.get("ok"):
            recovery = calculate_metro_recovery(confirmed_station, dest, live_data_available=live_avail)
            trip["status"] = "Deviation Detected"
            trip["pending_recovery"] = recovery
            alert, dup = _create_or_reuse_alert_unlocked(
                data,
                trip,
                alert_type="route_inconsistency",
                message=f"Could not match '{confirmed_station}' to your planned journey.",
                expected_station=expected_next,
                last_confirmed_station=str(trip.get("last_confirmed_station") or ""),
                recovery=recovery,
            )
            trip["active_alert_id"] = alert["id"]
            return {"ok": True, "deviation": True, "alert": alert, "duplicate": dup, "recovery": recovery, "trip": trip}

        resolved = probe["origin"]
        resolved_dest = probe["destination"]

        if resolved == resolved_dest:
            trip["current_index"] = len(expected_stops) - 1
            trip["last_confirmed_station"] = resolved
            trip["expected_next_station"] = "Arrived"
            trip["stops_remaining"] = 0
            trip["last_confirmed_at"] = _now_str()
            trip["status"] = "Completed"
            trip["active"] = False
            trip["pending_recovery"] = None
            return {"ok": True, "deviation": False, "arrived": True, "trip": trip}

        # On-track forward progression
        if resolved in expected_stops:
            new_idx = expected_stops.index(resolved)
            if new_idx >= cur_idx:
                nxt = expected_stops[new_idx + 1] if new_idx < len(expected_stops) - 1 else "Arrived"
                trip["current_index"] = new_idx
                trip["last_confirmed_station"] = resolved
                trip["expected_next_station"] = nxt
                trip["stops_remaining"] = max(0, len(expected_stops) - 1 - new_idx)
                trip["last_confirmed_at"] = _now_str()
                trip["status"] = "In Progress"
                trip["pending_recovery"] = None
                return {"ok": True, "deviation": False, "arrived": False, "trip": trip}

            # Backward along expected sequence -> wrong direction!
            alert_type = "wrong_direction"
            msg = "Your current direction doesn't match your planned journey."
        else:
            missed_ic, ic_name = _check_missed_interchange(trip, resolved)
            if missed_ic:
                alert_type = "missed_interchange"
                msg = f"Your interchange at {ic_name} may have been missed. Recalculating your route."
            else:
                prev_probe = plan_route(str(trip.get("last_confirmed_station") or ""), resolved_dest)
                prev_dist = int(prev_probe.get("num_stops", 0)) if prev_probe.get("ok") else None
                new_dist = int(probe.get("num_stops", 0))
                if prev_dist is not None and new_dist > prev_dist:
                    alert_type = "wrong_direction"
                    msg = "Your current direction doesn't match your planned journey."
                else:
                    alert_type = "route_inconsistency"
                    msg = (
                        f"Your confirmed station ({resolved}) is inconsistent with your planned route to "
                        f"{resolved_dest}. Recalculating your route."
                    )

        trip["last_confirmed_station"] = resolved
        trip["last_confirmed_at"] = _now_str()
        trip["status"] = "Deviation Detected"
        recovery = calculate_metro_recovery(resolved, resolved_dest, live_data_available=live_avail)
        trip["pending_recovery"] = recovery
        alert, dup = _create_or_reuse_alert_unlocked(
            data,
            trip,
            alert_type=alert_type,
            message=msg,
            expected_station=expected_next,
            last_confirmed_station=resolved,
            recovery=recovery,
        )
        trip["active_alert_id"] = alert["id"]
        return {"ok": True, "deviation": True, "alert": alert, "duplicate": dup, "recovery": recovery, "trip": trip}

    return mutate_journey_state(_mut)


def confirm_next_expected_station() -> dict[str, Any]:
    """Advance one station along the expected metro route sequence."""
    state = load_journey_state()
    trip = state.get("active_metro_trip")
    if not trip or not trip.get("active"):
        return {"ok": False, "error": "No active planned metro trip."}
    stops = list(trip.get("expected_stops") or [])
    idx = int(trip.get("current_index", 0))
    if idx >= len(stops) - 1:
        return confirm_metro_station(stops[-1])
    return confirm_metro_station(stops[idx + 1])


def report_missed_metro_event(
    event_type: str,
    current_station: str | None = None,
    simulate_no_alternate: bool = False,
) -> dict[str, Any]:
    """User-confirmed missed metro, wrong direction, missed interchange, or wrong exit."""

    def _mut(data: dict[str, Any]) -> dict[str, Any]:
        trip = data.get("active_metro_trip")
        if not trip or not trip.get("active"):
            return {"ok": False, "error": "No active planned metro trip."}

        live_avail = bool(data.get("live_data_available", False))
        st_used = current_station or str(trip.get("last_confirmed_station") or trip.get("origin"))
        dest = str(trip.get("destination") or "")
        expected_st = str(trip.get("expected_next_station") or trip.get("origin"))

        messages = {
            "missed_metro": "You may have missed your intended metro. Let's find another route.",
            "wrong_direction": "Your current direction doesn't match your planned journey.",
            "missed_interchange": "Your interchange may have been missed. Recalculating your route.",
            "wrong_station_exit": (
                f"You confirmed getting off at {st_used} instead of {dest}. Recalculating your route."
            ),
        }
        msg = messages.get(event_type, "Route deviation reported. Recalculating your route.")
        excluded = {st_used} if simulate_no_alternate else None
        recovery = calculate_metro_recovery(
            st_used,
            dest,
            live_data_available=live_avail,
            excluded_stations=excluded,
        )

        trip["last_confirmed_station"] = recovery.get("from_station", st_used)
        trip["last_confirmed_at"] = _now_str()
        trip["status"] = "Deviation Detected"
        trip["pending_recovery"] = recovery

        alert, dup = _create_or_reuse_alert_unlocked(
            data,
            trip,
            alert_type=event_type,
            message=msg,
            expected_station=expected_st,
            last_confirmed_station=str(trip["last_confirmed_station"]),
            recovery=recovery,
        )
        trip["active_alert_id"] = alert["id"]
        return {"ok": True, "alert": alert, "duplicate": dup, "recovery": recovery, "trip": trip}

    return mutate_journey_state(_mut)


def update_metro_alert_status(alert_id: str, new_status: str) -> dict[str, Any] | None:
    """Update status of a missed-metro alert (Active -> Acknowledged / Dismissed / Resolved)."""
    if new_status not in {"Active", "Acknowledged", "Dismissed", "Resolved"}:
        return None

    def _mut(data: dict[str, Any]) -> dict[str, Any] | None:
        alerts = list(data.get("metro_alerts") or [])
        updated = None
        for idx, a in enumerate(alerts):
            if a.get("id") == alert_id:
                a = {**a, "status": new_status, "status_updated_at": _now_str()}
                alerts[idx] = a
                updated = a
                break
        data["metro_alerts"] = alerts
        trip = data.get("active_metro_trip")
        if trip and trip.get("active_alert_id") == alert_id and new_status in {"Dismissed", "Resolved"}:
            trip["active_alert_id"] = None
            if new_status == "Dismissed" and trip.get("status") == "Deviation Detected":
                trip["status"] = "In Progress"
                trip["pending_recovery"] = None
        return updated

    return mutate_journey_state(_mut)


def accept_recovered_route(alert_id: str | None = None) -> dict[str, Any]:
    """Apply the pending recovered route to the active metro trip and resolve the alert."""

    def _mut(data: dict[str, Any]) -> dict[str, Any]:
        trip = data.get("active_metro_trip")
        if not trip or not trip.get("active"):
            return {"ok": False, "error": "No active metro trip."}
        rec = trip.get("pending_recovery")
        if not rec or not rec.get("ok") or not rec.get("route"):
            return {"ok": False, "error": "No valid recovered route available to accept."}

        route = rec["route"]
        stops = list(route.get("all_stops") or [route.get("origin", "")])
        trip["origin"] = route["origin"]
        trip["destination"] = route["destination"]
        trip["expected_direction"] = route.get("direction", "")
        trip["expected_stops"] = stops
        trip["interchange_stations"] = _extract_interchanges(route)
        trip["planned_route"] = route
        trip["planned_route_summary"] = _planned_route_summary(route)
        trip["current_index"] = 0
        trip["last_confirmed_station"] = stops[0]
        trip["expected_next_station"] = stops[1] if len(stops) > 1 else "Arrived"
        trip["stops_remaining"] = max(0, len(stops) - 1)
        trip["last_confirmed_at"] = _now_str()
        trip["status"] = "Recovered — In Progress"
        trip["pending_recovery"] = None

        target_aid = alert_id or trip.get("active_alert_id")
        if target_aid:
            alerts = list(data.get("metro_alerts") or [])
            for idx, a in enumerate(alerts):
                if a.get("id") == target_aid:
                    alerts[idx] = {**a, "status": "Resolved", "status_updated_at": _now_str()}
            data["metro_alerts"] = alerts
            trip["active_alert_id"] = None
        return {"ok": True, "trip": trip, "route": route}

    return mutate_journey_state(_mut)


def request_metro_staff_help(alert_id: str) -> dict[str, Any]:
    """Optionally forward a missed-metro alert to the Staff Control Room (deduplicated)."""
    existing = has_alert_with_nonce(alert_id)
    if existing is not None:
        return {"ok": True, "duplicate": True, "staff_alert": existing}

    state = load_journey_state()
    trip = state.get("active_metro_trip") or {}
    m_alert = next((a for a in state.get("metro_alerts", []) if a.get("id") == alert_id), None)
    if not m_alert:
        return {"ok": False, "error": "Missed metro alert not found."}

    rec = m_alert.get("recovery") or {}
    rec_summary = (
        f"{rec.get('from_station')} -> {rec.get('destination')} ({rec.get('direction')}, {rec.get('remaining_stops')} stops)"
        if rec.get("ok")
        else rec.get("limitation", "No alternate route available")
    )
    staff_alert = save_alert(
        {
            "id": f"MA-{uuid.uuid4().hex[:8].upper()}",
            "nonce": alert_id,
            "alert_type": m_alert.get("alert_type", "missed_metro"),
            "created_at": _now_str(),
            "station": m_alert.get("last_confirmed_station", "Unknown"),
            "destination": m_alert.get("destination", "Unknown"),
            "direction": trip.get("expected_direction", "Unknown"),
            "status": "Sent",
            "urgency": "medium",
            "category": "stuck_or_lost",
            "summary_en": f"{m_alert.get('message')} Recovery: {rec_summary}",
            "recommended_staff_action": (
                f"Guide rider at {m_alert.get('last_confirmed_station')} toward {m_alert.get('destination')}."
            ),
            "recovery_route_summary": rec_summary,
            "ai_status": "not_processed",
            "journey": {
                "last_confirmed_station": m_alert.get("last_confirmed_station"),
                "next_station": m_alert.get("expected_station"),
                "direction": trip.get("expected_direction"),
                "minutes_since_confirmation": 0,
                "confidence": "Confirmed",
            },
        }
    )
    return {"ok": True, "duplicate": False, "staff_alert": staff_alert}


def end_metro_trip() -> dict[str, Any]:
    """Complete and archive the active metro trip."""

    def _mut(data: dict[str, Any]) -> dict[str, Any]:
        trip = data.get("active_metro_trip")
        if not trip:
            return {"ok": False, "error": "No active metro trip."}
        trip["active"] = False
        trip["status"] = "Completed"
        trip["ended_at"] = _now_str()
        hist = list(data.get("metro_trip_history") or [])
        hist.append(trip)
        if len(hist) > 20:
            hist = hist[-20:]
        data["metro_trip_history"] = hist
        data["active_metro_trip"] = None
        return {"ok": True, "completed_trip": trip}

    return mutate_journey_state(_mut)


def format_metro_recovery_speech(result: dict[str, Any], language: str = "English") -> str:
    """Build concise, natural spoken feedback for metro station confirmations and recovery alerts."""
    trip = result.get("trip") or {}
    if result.get("arrived"):
        dest = trip.get("destination") or trip.get("last_confirmed_station") or ""
        if language == "Marathi":
            return f"तुम्ही तुमचे गंतव्य स्थानक {dest} येथे पोहोचला आहात."
        if language == "Hindi":
            return f"आप अपने गंतव्य स्टेशन {dest} पहुँच गए हैं।"
        return f"You have arrived at your destination {dest}."

    alert = result.get("alert")
    rec = result.get("recovery") or {}
    if alert or result.get("deviation"):
        from_st = rec.get("from_station") or (alert or {}).get("last_confirmed_station") or ""
        dest = rec.get("destination") or (alert or {}).get("destination") or ""
        if not rec.get("ok"):
            if language == "Marathi":
                return (
                    f"सावधान, तुमचा मार्ग चुकला आहे. {from_st} येथून {dest} साठी पर्यायी मेट्रो मार्ग सापडला नाही. "
                    "कृपया स्थानकावरील हेल्प पॉइंट किंवा मेट्रो कर्मचाऱ्यांची मदत घ्या."
                )
            if language == "Hindi":
                return (
                    f"चेतावनी, आपका मार्ग बदल गया है। {from_st} से {dest} के लिए वैकल्पिक मेट्रो मार्ग नहीं मिला। "
                    "कृपया स्टेशन हेल्प पॉइंट या मेट्रो स्टाफ की मदद लें।"
                )
            return (
                f"Alert. Route deviation at {from_st}. No alternate metro route was found to {dest}. "
                "Please use the station Help Point or ask metro staff."
            )

        direction = rec.get("direction") or ""
        rem = rec.get("remaining_stops", 0)
        ics = rec.get("interchanges") or []
        if language == "Marathi":
            ic_txt = f" वाटेत {', '.join(ics)} येथे मार्ग बदला." if ics else ""
            return (
                f"सावधान, तुमचा मार्ग बदलला आहे. {from_st} येथे उतरा आणि {dest} कडे जाण्यासाठी "
                f"{direction} दिशेची मेट्रो पकडा. {rem} थांबे बाकी आहेत.{ic_txt}"
            )
        if language == "Hindi":
            ic_txt = f" रास्ते में {', '.join(ics)} पर लाइन बदलें।" if ics else ""
            return (
                f"चेतावनी, आपका मार्ग बदल गया है। {from_st} पर उतरें और {dest} जाने के लिए "
                f"{direction} दिशा की मेट्रो लें। {rem} स्टॉप बाकी हैं।{ic_txt}"
            )
        ic_txt = f" Change lines at {', '.join(ics)}." if ics else ""
        return (
            f"Alert. {alert.get('message', 'Route deviation detected.')} "
            f"Get off at {from_st} and board {direction} toward {dest}, {rem} stops remaining.{ic_txt}"
        )

    cur_st = trip.get("last_confirmed_station") or ""
    nxt_st = trip.get("expected_next_station") or ""
    rem = trip.get("stops_remaining", 0)
    dest = trip.get("destination") or ""
    if language == "Marathi":
        return f"{cur_st} स्थानक निश्चित झाले. पुढील स्थानक {nxt_st}. {dest} साठी {rem} थांबे बाकी आहेत."
    if language == "Hindi":
        return f"{cur_st} स्टेशन की पुष्टि हो गई। अगला स्टेशन {nxt_st} है। {dest} तक {rem} स्टॉप बाकी हैं।"
    return f"Confirmed at {cur_st}. Next station {nxt_st}. {rem} stops remaining to {dest}."
