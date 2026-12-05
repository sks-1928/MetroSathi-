"""MetroSaathi Rider App (Emergency SOS, Metro Guide & Missed Metro Recovery)."""

from __future__ import annotations

import hashlib
import html
import re
import time
import uuid
from datetime import datetime

import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv

from gemini_utils import (
    analyze_sos_audio,
    ask_metro_guide,
    interpret_metro_voice_status,
    plan_route,
    text_to_speech_bytes,
)
from journey_utils import (
    accept_recovered_route,
    confirm_metro_station,
    confirm_next_expected_station,
    end_metro_trip,
    format_metro_recovery_speech,
    report_missed_metro_event,
    request_metro_staff_help,
    set_live_data_availability,
    start_metro_trip,
    update_metro_alert_status,
)
from storage import (
    get_alert_by_id,
    load_journey_state,
    load_stations,
    save_alert,
    update_alert,
)
from ui_theme import HERO_METRO_SVG, ICONS, inject_theme

load_dotenv()

COUNTDOWN_SECONDS = 10
SOS_COOLDOWN_SECONDS = 30

st.set_page_config(
    page_title="MetroSaathi - Rider Assistant",
    page_icon="M",
    layout="centered",
    initial_sidebar_state="collapsed",
)


def _init_session_state() -> None:
    """Initialize all session state keys used by SOS, Metro Guide, and Recovery."""
    defaults = {
        "sos_state": "idle",  # idle | counting_down | sent
        "sos_deadline": 0.0,
        "sos_pending_nonce": None,
        "sos_sent_nonces": set(),
        "last_sos_sent_at": 0.0,
        "active_alert_id": None,
        "sos_station_snapshot": None,
        "sos_direction_snapshot": None,
        "sos_cancelled_notice": False,
        "sos_voice_feedback": None,
        "guide_reply": None,
        "guide_reply_lang": "English",
        "guide_audio_bytes": None,
        "guide_autoplay": False,
        "guide_error": None,
        "guide_last_audio_hash": None,
        "guide_audio_nonce": 0,
        "last_planned_route": None,
        "sos_offline_pending": False,
        "metro_notice": None,
        "metro_voice_nonce": 0,
        "metro_voice_audio_bytes": None,
        "metro_voice_autoplay": False,
        "metro_voice_text": None,
        "metro_voice_transcript": None,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _send_basic_sos_once(nonce: str, station: str, direction: str) -> dict | None:
    """Persist the initial SOS alert exactly once per countdown nonce."""
    sent_nonces: set = st.session_state["sos_sent_nonces"]
    if not nonce or nonce in sent_nonces:
        return None

    now_epoch = time.time()
    j_state = load_journey_state()
    active_trip = j_state.get("active_metro_trip")

    alert: dict = {
        "id": f"SOS-{uuid.uuid4().hex[:8].upper()}",
        "nonce": nonce,
        "alert_type": "sos",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "station": station,
        "direction": direction,
        "status": "Sent",
        "urgency": "high",
        "category": "unknown",
        "summary_en": "Rider pressed SOS. Details pending.",
        "ai_status": "not_processed",
    }
    if active_trip and active_trip.get("active"):
        alert["destination"] = active_trip.get("destination")
        alert["journey"] = {
            "last_confirmed_station": active_trip.get("last_confirmed_station"),
            "next_station": active_trip.get("expected_next_station"),
            "direction": active_trip.get("expected_direction"),
            "minutes_since_confirmation": 0,
            "confidence": "Confirmed",
        }

    try:
        save_alert(alert)
    except OSError:
        st.session_state["sos_offline_pending"] = True
        st.session_state["sos_state"] = "idle"
        st.session_state["sos_pending_nonce"] = None
        return None

    st.session_state["sos_offline_pending"] = False
    sent_nonces.add(nonce)
    st.session_state["sos_sent_nonces"] = sent_nonces
    st.session_state["last_sos_sent_at"] = now_epoch
    st.session_state["active_alert_id"] = alert["id"]
    st.session_state["sos_state"] = "sent"
    st.session_state["sos_pending_nonce"] = None
    st.session_state["sos_voice_feedback"] = None
    return alert


def _status_color(status: str) -> str:
    """Return high-contrast badge color for rider alert status."""
    mapping = {
        "Sent": "#C8102E",
        "Acknowledged": "#8A4500",
        "Help on the way": "#0F5257",
        "Resolved": "#115E34",
    }
    return mapping.get(status, "#424242")


def _status_badge_html(status: str) -> str:
    """Render status badge pairing icon + label + accessible colour."""
    icon = ICONS["check"] if status == "Resolved" else (ICONS["clock"] if status in {"Acknowledged", "Help on the way"} else ICONS["alert"])
    cls = {
        "Sent": "ms-badge ms-badge-sos",
        "Acknowledged": "ms-badge ms-badge-warn",
        "Help on the way": "ms-badge ms-badge-info",
        "Resolved": "ms-badge ms-badge-success",
    }.get(status, "ms-badge ms-badge-neutral")
    return f'<span class="{cls}">{icon}<span>{html.escape(status)}</span></span>'


@st.fragment(run_every=1)
def render_countdown_fragment() -> None:
    """Render 10-second SOS countdown ring and Cancel button without blocking loops."""
    if st.session_state.get("sos_state") != "counting_down":
        return

    remaining = int(max(0, round(st.session_state["sos_deadline"] - time.monotonic())))
    station = st.session_state.get("sos_station_snapshot") or "Unknown station"
    direction = st.session_state.get("sos_direction_snapshot") or "Unknown direction"
    nonce = st.session_state.get("sos_pending_nonce")

    if remaining <= 0:
        _send_basic_sos_once(nonce, station, direction)
        st.rerun()
        return

    radius = 54
    circumference = 2 * 3.14159265 * radius
    dashoffset = circumference * (1 - (remaining / float(COUNTDOWN_SECONDS)))

    st.markdown(
        f"""
        <div class="ms-countdown-card" role="alert" aria-live="assertive">
            <div style="font-size: 1.15rem; font-weight: 800; color: #111111;">
                Sending emergency SOS in
            </div>
            <div class="ms-ring-wrap">
                <svg width="128" height="128" viewBox="0 0 128 128" aria-hidden="true">
                    <circle cx="64" cy="64" r="{radius}" fill="none" stroke="#F6CCD2" stroke-width="10"/>
                    <circle cx="64" cy="64" r="{radius}" fill="none" stroke="#C8102E" stroke-width="10"
                        stroke-linecap="round"
                        stroke-dasharray="{circumference:.1f}"
                        stroke-dashoffset="{dashoffset:.1f}"
                        transform="rotate(-90 64 64)"/>
                </svg>
                <div class="ms-ring-num">{remaining}</div>
            </div>
            <div style="font-size: 1rem; font-weight: 700; color: #424242;">
                Station: {html.escape(station)} &bull; Direction: {html.escape(direction)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="ms-outline-btn-zone">', unsafe_allow_html=True)
    if st.button(
        "CANCEL SOS",
        key="cancel_sos_btn",
        type="secondary",
        use_container_width=True,
    ):
        st.session_state["sos_state"] = "idle"
        st.session_state["sos_pending_nonce"] = None
        st.session_state["sos_deadline"] = 0.0
        st.session_state["sos_cancelled_notice"] = True
        st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)


@st.fragment(run_every=2)
def render_live_status_fragment() -> None:
    """Poll alerts.json every 2 seconds and show current staff response status."""
    alert_id = st.session_state.get("active_alert_id")
    if not alert_id:
        return

    alert = get_alert_by_id(alert_id)
    if not alert:
        st.info("No active alert record found (alerts may have been cleared by staff).")
        return

    status = alert.get("status", "Sent")
    station = html.escape(str(alert.get("station", "")))
    direction = html.escape(str(alert.get("direction", "")))
    created_at = html.escape(str(alert.get("created_at", "")))
    summary = html.escape(str(alert.get("summary_en", "")))
    ai_status = html.escape(str(alert.get("ai_status", "not_processed")))

    steps = ["Sent", "Acknowledged", "Help on the way", "Resolved"]
    cur_step = steps.index(status) if status in steps else 0
    step_html_parts = []
    for idx, label in enumerate(steps):
        cls = "done" if idx < cur_step else ("active" if idx == cur_step else "")
        step_icon = ICONS["check"] if idx < cur_step else (ICONS["clock"] if idx == cur_step else ICONS["info"])
        step_html_parts.append(
            f'<div class="ms-step-dot {cls}">'
            f'<div style="display:flex;align-items:center;justify-content:center;gap:4px;">{step_icon}<span>{html.escape(label)}</span></div>'
            f"</div>"
        )

    st.markdown(
        f"""
        <div class="ms-status-card" role="status" aria-live="polite">
            <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;">
                <div style="font-size: 1.2rem; font-weight: 800; color:#111111;">
                    Live Alert Status &mdash; {html.escape(alert_id)}
                </div>
                {_status_badge_html(status)}
            </div>
            <div class="ms-steps-4" aria-label="Alert progress steps">
                {''.join(step_html_parts)}
            </div>
            <div style="color:#111111;"><strong>Station:</strong> {station} &nbsp;|&nbsp; <strong>Direction:</strong> {direction}</div>
            <div style="color:#424242;"><strong>Sent at:</strong> {created_at} &nbsp;|&nbsp; <strong>Voice analysis:</strong> {ai_status}</div>
            <div style="margin-top:6px;color:#111111;"><strong>Summary:</strong> {summary}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_sos_voice_followup(active_alert_id: str) -> None:
    """Optional voice recording after SOS is sent to enrich alert via Gemini."""
    alert = get_alert_by_id(active_alert_id)
    if not alert:
        return

    st.markdown(
        f'<div class="ms-section-kicker">{ICONS["mic"]}<span>Voice details (optional)</span></div>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Speak in Marathi, Hindi, English, or Hinglish (coach number, issue, or assistance needed). "
        "Staff are already notified even if you skip this."
    )
    st.markdown(
        '<div class="ms-rec-hint"><span class="ms-pulse-dot" aria-hidden="true"></span>'
        "<span>Tap microphone below to add voice details</span></div>",
        unsafe_allow_html=True,
    )

    audio_input = st.audio_input(
        "Add details by voice (optional)",
        sample_rate=16000,
        key=f"sos_voice_input_{active_alert_id}",
        label_visibility="collapsed",
    )

    if audio_input is not None:
        audio_bytes = audio_input.getvalue()
        audio_hash = hashlib.sha256(audio_bytes).hexdigest()
        done_key = f"sos_audio_done_{active_alert_id}"

        if st.session_state.get(done_key) != audio_hash:
            st.session_state[done_key] = audio_hash
            if not audio_bytes:
                update_alert(active_alert_id, {"ai_status": "failed"})
                st.session_state["sos_voice_feedback"] = (
                    "warning",
                    "Audio recording was empty. Metro staff have still been notified of your SOS.",
                )
                st.rerun()
            else:
                mime_type = getattr(audio_input, "type", None) or "audio/wav"
                with st.spinner("Sending voice details to metro staff..."):
                    structured = analyze_sos_audio(
                        audio_bytes=audio_bytes,
                        mime_type=mime_type,
                        selected_station=str(alert.get("station", "")),
                        selected_direction=str(alert.get("direction", "")),
                    )

                if structured.get("ai_status") == "processed":
                    update_alert(active_alert_id, structured)
                    st.session_state["sos_voice_feedback"] = (
                        "success",
                        "Voice details analyzed and shared with metro staff.",
                    )
                else:
                    update_alert(active_alert_id, {"ai_status": "failed"})
                    st.session_state["sos_voice_feedback"] = (
                        "warning",
                        "Could not process voice details automatically, but metro staff have still been notified of your SOS.",
                    )
                st.rerun()

    feedback = st.session_state.get("sos_voice_feedback")
    if feedback:
        level, msg = feedback
        if level == "success":
            st.success(msg)
        else:
            st.warning(msg)

    if alert.get("ai_status") == "processed":
        needs = alert.get("passenger_needs") or []
        needs_txt = ", ".join(str(x) for x in needs) if isinstance(needs, list) and needs else "None noted"
        coach_txt = html.escape(str(alert.get("coach") or "Not stated"))
        cat_txt = html.escape(str(alert.get("category") or "unknown"))
        urg_txt = html.escape(str(alert.get("urgency") or "high").upper())
        sum_txt = html.escape(str(alert.get("summary_en") or ""))
        st.markdown(
            f"""
            <div class="ms-structured-card" role="region" aria-label="Processed voice details">
                <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:8px;">
                    <span class="ms-badge ms-badge-pink">{ICONS["check"]}<span>Category: {cat_txt}</span></span>
                    <span class="ms-badge ms-badge-warn"><span>Urgency: {urg_txt}</span></span>
                    <span class="ms-badge ms-badge-neutral"><span>Coach: {coach_txt}</span></span>
                </div>
                <div><strong>Passenger needs:</strong> {html.escape(needs_txt)}</div>
                <div><strong>Summary for staff:</strong> {sum_txt}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_non_ai_route_fallback(stations: list[str], default_origin: str) -> None:
    """Plain deterministic route planner using plan_route directly."""
    st.markdown('<div class="ms-structured-card">', unsafe_allow_html=True)
    st.markdown("**Offline / Non-AI Route Planner (Sample Pune Metro)**")
    fcol1, fcol2 = st.columns(2)
    default_idx = stations.index(default_origin) if default_origin in stations else 0
    with fcol1:
        fb_origin = st.selectbox("From station", stations, index=default_idx, key="fb_origin")
    with fcol2:
        fb_dest = st.selectbox(
            "To station",
            stations,
            index=len(stations) - 1 if len(stations) > 1 else 0,
            key="fb_dest",
        )

    route = plan_route(fb_origin, fb_dest)
    if route.get("ok"):
        st.session_state["last_planned_route"] = route
        legs = route.get("legs") or []
        if legs:
            step = 1
            for leg in legs:
                between = leg.get("stops_between") or []
                st.markdown(
                    f'<div class="ms-guide-step-card">'
                    f"<strong>Step {step}: {html.escape(leg['line_name'])}</strong> &mdash; Board at "
                    f"<strong>{html.escape(leg['from_station'])}</strong> ({html.escape(leg['platform'])}) "
                    f"<strong>{html.escape(leg['direction'])}</strong>."
                    f"</div>",
                    unsafe_allow_html=True,
                )
                step += 1
                st.markdown(
                    f'<div class="ms-guide-step-card">'
                    f"<strong>Step {step}:</strong> Ride <strong>{leg['num_stops']} stop(s)</strong> "
                    f"(~{leg['estimated_minutes']} min) to <strong>{html.escape(leg['to_station'])}</strong>. "
                    f"In-between: {html.escape(', '.join(between) if between else 'None')}."
                    f"</div>",
                    unsafe_allow_html=True,
                )
                step += 1
                if leg.get("interchange_note"):
                    st.markdown(
                        f'<div class="ms-guide-step-card"><strong>Step {step}: Interchange</strong> &mdash; '
                        f"{html.escape(leg['interchange_note'])}</div>",
                        unsafe_allow_html=True,
                    )
                    step += 1
        else:
            st.markdown(
                f'<div class="ms-guide-step-card">1. You are already at <strong>{html.escape(route["origin"])}</strong>.</div>',
                unsafe_allow_html=True,
            )
    else:
        st.warning(route.get("error", "Could not plan route."))
    st.markdown("</div>", unsafe_allow_html=True)


def _split_reply_steps(reply: str) -> list[str]:
    """Split a Metro Guide reply into clean readable cards."""
    lines = [ln.strip() for ln in reply.splitlines() if ln.strip()]
    if len(lines) > 1:
        return lines
    parts = [p.strip() for p in re.split(r"(?<=[.!?।])\s+(?=\d+[).])", reply.strip()) if p.strip()]
    if len(parts) > 1:
        return parts
    sentences = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", reply.strip()) if s.strip()]
    return sentences or [reply.strip()]


def _render_metro_guide(stations: list[str], selected_station: str) -> None:
    """Voice & text Metro Guide with Gemini function calling and gTTS playback."""
    st.markdown('<div id="metro-guide"></div>', unsafe_allow_html=True)
    with st.expander("Metro Guide — Voice & Text Route Assistant", expanded=True):
        st.caption(
            "Ask about Pune Metro routes (Pink, Purple, Aqua), lifts, exits, help points, or accessibility (sample data)."
        )
        guide_lang = st.session_state.get("guide_language", "English")

        st.markdown(
            f'<div class="ms-section-kicker">{ICONS["mic"]}<span>1. Ask by voice (speak again immediately after each reply)</span></div>',
            unsafe_allow_html=True,
        )
        guide_audio = st.audio_input(
            "Ask Metro Guide by voice",
            sample_rate=16000,
            key=f"guide_audio_input_{st.session_state['guide_audio_nonce']}",
            label_visibility="collapsed",
        )

        st.markdown(
            f'<div class="ms-section-kicker" style="margin-top:12px;">{ICONS["compass"]}<span>2. Or type your question</span></div>',
            unsafe_allow_html=True,
        )
        text_query = st.text_input(
            "Type your question",
            key="guide_text_input",
            placeholder="e.g., How do I travel from Civil Court to Wakad Chowk? Where is the lift at Aundh?",
            label_visibility="collapsed",
        )

        ask_clicked = st.button(
            "Ask Metro Guide",
            key="guide_ask_btn",
            type="secondary",
            use_container_width=True,
        )

        if ask_clicked:
            if not text_query.strip() and guide_audio is None:
                st.warning("Please type a question or record a voice message first.")
            elif not text_query.strip() and guide_audio is not None:
                st.session_state["guide_last_audio_hash"] = None
            else:
                with st.spinner("Finding metro info..."):
                    res = ask_metro_guide(
                        language=guide_lang,
                        text_query=text_query,
                        current_station=selected_station,
                    )
                if res.get("ok"):
                    reply_text = res["reply"]
                    st.session_state["guide_reply"] = reply_text
                    st.session_state["guide_reply_lang"] = guide_lang
                    st.session_state["guide_error"] = None
                    st.session_state["guide_audio_bytes"] = text_to_speech_bytes(
                        reply_text, guide_lang
                    )
                    st.session_state["guide_autoplay"] = True
                    if res.get("route"):
                        st.session_state["last_planned_route"] = res["route"]
                else:
                    st.session_state["guide_error"] = (
                        "Metro Guide could not reach Gemini right now. "
                        "Use the direct route finder below or ask metro staff."
                    )
                    st.session_state["guide_reply"] = None
                    st.session_state["guide_audio_bytes"] = None

        if guide_audio is not None:
            g_bytes = guide_audio.getvalue()
            g_hash = hashlib.sha256(g_bytes).hexdigest()
            if st.session_state.get("guide_last_audio_hash") != g_hash:
                st.session_state["guide_last_audio_hash"] = g_hash
                if not g_bytes:
                    st.warning("Voice recording was empty. Please try speaking again.")
                else:
                    g_mime = getattr(guide_audio, "type", None) or "audio/wav"
                    with st.spinner("Listening and finding metro info..."):
                        res = ask_metro_guide(
                            language=guide_lang,
                            text_query=None,
                            audio_bytes=g_bytes,
                            mime_type=g_mime,
                            current_station=selected_station,
                        )
                    if res.get("ok"):
                        reply_text = res["reply"]
                        st.session_state["guide_reply"] = reply_text
                        st.session_state["guide_reply_lang"] = guide_lang
                        st.session_state["guide_error"] = None
                        st.session_state["guide_audio_bytes"] = text_to_speech_bytes(
                            reply_text, guide_lang
                        )
                        st.session_state["guide_autoplay"] = True
                        if res.get("route"):
                            st.session_state["last_planned_route"] = res["route"]
                    else:
                        st.session_state["guide_error"] = (
                            "Metro Guide could not reach Gemini right now. "
                            "Use the direct route finder below or ask metro staff. "
                            f"({res.get('error', 'Unknown error')})"
                        )
                        st.session_state["guide_reply"] = None
                        st.session_state["guide_audio_bytes"] = None
                st.session_state["guide_audio_nonce"] += 1
                st.rerun()

        if st.session_state.get("guide_error"):
            st.error(st.session_state["guide_error"])
            _render_non_ai_route_fallback(stations, selected_station)

        reply = st.session_state.get("guide_reply")
        if reply:
            st.markdown('<div role="region" aria-live="polite">', unsafe_allow_html=True)
            for idx, step_txt in enumerate(_split_reply_steps(reply), start=1):
                st.markdown(
                    f'<div class="ms-guide-step-card">{html.escape(step_txt)}</div>',
                    unsafe_allow_html=True,
                )
            st.markdown("</div>", unsafe_allow_html=True)

            tts_bytes = st.session_state.get("guide_audio_bytes")
            autoplay = bool(st.session_state.get("guide_autoplay", False))
            st.session_state["guide_autoplay"] = False

            if tts_bytes:
                st.audio(tts_bytes, format="audio/mp3", autoplay=autoplay)
            else:
                st.caption("Audio playback unavailable; showing text reply only.")

            st.markdown('<div class="ms-outline-btn-zone">', unsafe_allow_html=True)
            if st.button("Repeat", key="guide_repeat_btn", use_container_width=True):
                reply_lang = st.session_state.get("guide_reply_lang", guide_lang)
                if not st.session_state.get("guide_audio_bytes"):
                    st.session_state["guide_audio_bytes"] = text_to_speech_bytes(
                        reply, reply_lang
                    )
                st.session_state["guide_autoplay"] = True
                st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)
        elif not st.session_state.get("guide_error"):
            st.markdown(
                f'<div class="ms-empty-state">{ICONS["info"]} '
                "Ask a voice or text question above to get step-by-step boarding, platform, interchange, lift, and exit guidance."
                "</div>",
                unsafe_allow_html=True,
            )


def _set_metro_voice_output(result: dict, voice_lang: str) -> None:
    """Generate and queue spoken voice feedback for metro station confirmations and recovery alerts."""
    spoken = format_metro_recovery_speech(result, language=voice_lang)
    st.session_state["metro_voice_text"] = spoken
    st.session_state["metro_voice_audio_bytes"] = text_to_speech_bytes(spoken, voice_lang)
    st.session_state["metro_voice_autoplay"] = True


def _render_missed_metro_recovery(stations: list[str], selected_station: str) -> None:
    """Feasible Missed Metro / Wrong Train Detection & Route Recovery with Voice I/O (No GPS)."""
    j_state = load_journey_state()
    trip = j_state.get("active_metro_trip")
    live_avail = bool(j_state.get("live_data_available", False))
    metro_alerts = list(reversed(j_state.get("metro_alerts") or []))

    if st.session_state.get("metro_notice"):
        st.success(st.session_state["metro_notice"])
        st.session_state["metro_notice"] = None

    st.markdown('<div id="plan-journey"></div>', unsafe_allow_html=True)
    status_suffix = f" — {trip.get('status')}" if (trip and trip.get("active")) else ""
    with st.expander(
        f"Plan Journey & Missed Metro Recovery (Voice + Text, No GPS){status_suffix}",
        expanded=True,
    ):
        st.caption(
            "Uses Pune Metro sample topology (stations.json) and voice/manual station confirmation — "
            "no GPS or fabricated live train tracking."
        )

        voice_lang = st.radio(
            "Voice alert & recovery language",
            options=["English", "Hindi", "Marathi"],
            horizontal=True,
            key="metro_voice_lang",
        )

        new_live = st.checkbox(
            "Simulate verified live operational schedule available (uncheck to test topology-only fallback)",
            value=live_avail,
            key="metro_live_data_chk",
        )
        if new_live != live_avail:
            set_live_data_availability(new_live)
            st.rerun()

        if not (trip and trip.get("active")):
            planned = st.session_state.get("last_planned_route")
            def_orig_name = (planned or {}).get("origin") or selected_station
            def_dest_name = (planned or {}).get("destination") or (stations[-1] if stations else selected_station)
            orig_idx = stations.index(def_orig_name) if def_orig_name in stations else 0
            dest_idx = stations.index(def_dest_name) if def_dest_name in stations else (len(stations) - 1)

            mcol1, mcol2 = st.columns(2)
            with mcol1:
                m_origin = st.selectbox("Metro Origin Station", stations, index=orig_idx, key="metro_orig_sel")
            with mcol2:
                m_dest = st.selectbox("Metro Destination Station", stations, index=dest_idx, key="metro_dest_sel")

            preview = plan_route(m_origin, m_dest)
            if preview.get("ok"):
                stops_seq = preview.get("all_stops") or []
                st.markdown(
                    f"""
                    <div class="ms-structured-card">
                        <div><strong>Planned Route ({html.escape(str(preview.get('direction')))}):</strong>
                        {html.escape(' -> '.join(stops_seq))}</div>
                        <div style="color:#424242;margin-top:4px;">
                        {preview.get('num_stops', 0)} stops &bull; ~{preview.get('estimated_minutes', 0)} min estimated
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                st.warning(preview.get("error", "Could not plan route."))

            boarded = st.checkbox("Confirm boarding at origin station", value=True, key="metro_board_chk")
            if st.button("Start Planned Metro Trip", key="start_metro_trip_btn", use_container_width=True):
                started = start_metro_trip(
                    origin=m_origin,
                    destination=m_dest,
                    boarding_confirmed=boarded,
                    live_data_available=new_live,
                )
                if started.get("ok"):
                    st.session_state["metro_voice_transcript"] = None
                    st.session_state["metro_notice"] = (
                        f"Metro trip started: {started['trip']['origin']} -> {started['trip']['destination']}."
                    )
                    _set_metro_voice_output({"trip": started["trip"]}, voice_lang)
                    st.rerun()
                else:
                    st.error(started.get("error", "Could not start metro trip."))
        else:
            interchanges = trip.get("interchange_stations") or []
            ic_txt = ", ".join(interchanges) if interchanges else "None"
            expected_stops = trip.get("expected_stops") or []
            cur_idx_num = int(trip.get("current_index", 0) or 0)
            total_segs = max(1, len(expected_stops) - 1)
            pct = min(100, max(0, round((cur_idx_num / total_segs) * 100)))
            trip_status = str(trip.get("status", "In Progress"))
            is_dev = trip_status == "Deviation Detected"
            conf_cls = "ms-badge-warn" if is_dev else "ms-badge-success"
            conf_icon = ICONS["alert"] if is_dev else ICONS["check"]
            conf_label = "Deviation Detected" if is_dev else "Confirmed"

            # High-contrast Next-Stop Hero Card (Journey screen)
            st.markdown(
                f"""
                <div class="ms-next-stop-hero" role="region" aria-label="Active metro journey status">
                    <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;">
                        <span style="font-size:0.85rem;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;color:#FFEBC8;">
                            {html.escape(str(trip.get('origin')))} &rarr; {html.escape(str(trip.get('destination')))} &bull; {html.escape(str(trip.get('expected_direction')))}
                        </span>
                        <span class="ms-badge {conf_cls}">{conf_icon}<span>{conf_label}</span></span>
                    </div>
                    <div class="ms-next-stop-grid">
                        <div>
                            <div style="font-size:0.82rem;text-transform:uppercase;letter-spacing:0.08em;color:#D9D4CA;font-weight:700;">
                                Next Expected Stop
                            </div>
                            <div class="ms-next-stop-name">{html.escape(str(trip.get('expected_next_station')))}</div>
                        </div>
                        <div style="text-align:right;">
                            <div class="ms-stops-num">{html.escape(str(trip.get('stops_remaining')))}</div>
                            <div style="font-size:0.82rem;text-transform:uppercase;letter-spacing:0.06em;color:#D9D4CA;font-weight:700;">
                                Stops Left
                            </div>
                        </div>
                    </div>
                    <div class="ms-progress-track" aria-hidden="true">
                        <div class="ms-progress-fill" style="width:{pct}%;"></div>
                    </div>
                    <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;font-size:0.9rem;color:#F1EFEA;">
                        <span><strong>Last confirmed:</strong> {html.escape(str(trip.get('last_confirmed_station')))}</span>
                        <span><strong>Interchanges:</strong> {html.escape(ic_txt)}</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.caption(f"Expected stops: {' -> '.join(expected_stops)}")

            # Full-width takeover deviation alert banner when triggered
            active_aid = trip.get("active_alert_id")
            active_alert = next((a for a in metro_alerts if a.get("id") == active_aid), None) if active_aid else None
            if active_alert:
                st.markdown(
                    f"""
                    <div class="ms-takeover-alert" role="alert" aria-live="assertive">
                        <div style="display:flex;align-items:center;gap:10px;font-size:1.25rem;font-weight:900;">
                            {ICONS["alert"]}
                            <span>ROUTE ALERT ({html.escape(str(active_alert['id']))}) &mdash; {html.escape(str(active_alert.get('alert_type', '')).upper())}</span>
                        </div>
                        <div style="font-size:1.1rem;font-weight:700;margin-top:6px;">
                            {html.escape(str(active_alert.get('message', '')))}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

            # Voice Output Player
            if st.session_state.get("metro_voice_transcript"):
                st.caption(f"Heard: {st.session_state['metro_voice_transcript']}")
            if st.session_state.get("metro_voice_text"):
                st.info(f"Voice Guidance: {st.session_state['metro_voice_text']}")
                m_tts = st.session_state.get("metro_voice_audio_bytes")
                m_auto = bool(st.session_state.get("metro_voice_autoplay", False))
                st.session_state["metro_voice_autoplay"] = False
                if m_tts:
                    st.audio(m_tts, format="audio/mp3", autoplay=m_auto)
                st.markdown('<div class="ms-outline-btn-zone">', unsafe_allow_html=True)
                if st.button("Repeat Voice Guidance", key="metro_repeat_voice_btn"):
                    if not st.session_state.get("metro_voice_audio_bytes"):
                        st.session_state["metro_voice_audio_bytes"] = text_to_speech_bytes(
                            st.session_state["metro_voice_text"], voice_lang
                        )
                    st.session_state["metro_voice_autoplay"] = True
                    st.rerun()
                st.markdown("</div>", unsafe_allow_html=True)

            # Voice Input for Station Check / Missed Metro
            st.markdown(
                f'<div class="ms-section-kicker">{ICONS["mic"]}<span>Speak the station signboard or tell us if you missed your metro</span></div>',
                unsafe_allow_html=True,
            )
            metro_audio = st.audio_input(
                "Speak station signboard or missed metro issue",
                sample_rate=16000,
                key=f"metro_voice_input_{st.session_state['metro_voice_nonce']}",
                label_visibility="collapsed",
            )
            if metro_audio is not None:
                m_bytes = metro_audio.getvalue()
                if m_bytes:
                    m_mime = getattr(metro_audio, "type", None) or "audio/wav"
                    with st.spinner("Checking your station by voice..."):
                        v_res = interpret_metro_voice_status(m_bytes, mime_type=m_mime, current_trip=trip)
                    if v_res.get("ok"):
                        st.session_state["metro_voice_transcript"] = (
                            f"({v_res.get('language_detected', '')}): \"{v_res.get('transcript', '')}\""
                        )
                        intent = v_res.get("intent", "unknown")
                        st_name = v_res.get("station_mentioned")
                        if intent == "station_reached" and st_name:
                            chk_res = confirm_metro_station(st_name)
                            _set_metro_voice_output(chk_res, voice_lang)
                            if chk_res.get("arrived"):
                                st.session_state["metro_notice"] = f"Arrived at destination {trip.get('destination')}!"
                        elif intent in {"missed_metro", "wrong_direction", "missed_interchange", "wrong_station_exit"}:
                            rep_res = report_missed_metro_event(intent, current_station=st_name)
                            _set_metro_voice_output(rep_res, voice_lang)
                        elif st_name:
                            chk_res = confirm_metro_station(st_name)
                            _set_metro_voice_output(chk_res, voice_lang)
                        else:
                            msg_unclear = (
                                "Could not recognize a metro station from your voice. Please say the station name or select it below."
                            )
                            st.session_state["metro_voice_text"] = msg_unclear
                            st.session_state["metro_voice_audio_bytes"] = text_to_speech_bytes(msg_unclear, voice_lang)
                            st.session_state["metro_voice_autoplay"] = True
                    else:
                        st.warning(f"Voice check could not process audio ({v_res.get('error', 'error')}). Use station selector below.")
                st.session_state["metro_voice_nonce"] += 1
                st.rerun()

            # Station Confirmation
            if st.button("I've reached the next station", key="metro_confirm_next_btn", use_container_width=True):
                res = confirm_next_expected_station()
                _set_metro_voice_output(res, voice_lang)
                if res.get("arrived"):
                    st.session_state["metro_notice"] = f"Arrived at destination {trip.get('destination')}!"
                st.rerun()

            cur_st = trip.get("last_confirmed_station")
            cur_idx = stations.index(cur_st) if cur_st in stations else 0
            p2, p3 = st.columns([2, 1])
            with p2:
                picked_station = st.selectbox(
                    "Or confirm actual station reached (checks direction and interchange)",
                    options=stations,
                    index=cur_idx,
                    key="metro_confirm_station_sel",
                )
            with p3:
                st.write("")
                st.write("")
                st.markdown('<div class="ms-outline-btn-zone">', unsafe_allow_html=True)
                if st.button("Confirm Station", key="metro_confirm_station_btn", use_container_width=True):
                    res = confirm_metro_station(picked_station)
                    _set_metro_voice_output(res, voice_lang)
                    if res.get("arrived"):
                        st.session_state["metro_notice"] = f"Arrived at destination {trip.get('destination')}!"
                    st.rerun()
                st.markdown("</div>", unsafe_allow_html=True)

            # Explicit Deviation Controls
            st.markdown("**Need help or took a wrong train?**")
            sim_no_route = st.checkbox(
                "Test edge case: simulate no alternate metro route available",
                value=False,
                key="metro_sim_no_route_chk",
            )
            st.markdown('<div class="ms-outline-btn-zone">', unsafe_allow_html=True)
            d1, d2 = st.columns(2)
            with d1:
                if st.button("I missed my metro", key="rep_missed_metro_btn", use_container_width=True):
                    res = report_missed_metro_event("missed_metro", current_station=picked_station, simulate_no_alternate=sim_no_route)
                    _set_metro_voice_output(res, voice_lang)
                    st.rerun()
            with d2:
                if st.button("I took the wrong train", key="rep_wrong_dir_btn", use_container_width=True):
                    res = report_missed_metro_event("wrong_direction", current_station=picked_station, simulate_no_alternate=sim_no_route)
                    _set_metro_voice_output(res, voice_lang)
                    st.rerun()
            d3, d4 = st.columns(2)
            with d3:
                if st.button("I missed my interchange", key="rep_missed_ic_btn", use_container_width=True):
                    res = report_missed_metro_event("missed_interchange", current_station=picked_station, simulate_no_alternate=sim_no_route)
                    _set_metro_voice_output(res, voice_lang)
                    st.rerun()
            with d4:
                if st.button("I got off at wrong station", key="rep_wrong_exit_btn", use_container_width=True):
                    res = report_missed_metro_event("wrong_station_exit", current_station=picked_station, simulate_no_alternate=sim_no_route)
                    _set_metro_voice_output(res, voice_lang)
                    st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)

            # Pending Recovery Panel
            rec = trip.get("pending_recovery")
            if rec:
                if rec.get("ok"):
                    st.markdown(
                        f"""
                        <div class="ms-structured-card" style="border-left:5px solid #8A4500;">
                            <div style="font-size:1.15rem;font-weight:800;">
                                Recovered Route &mdash; {html.escape(rec['from_station'])} to {html.escape(rec['destination'])} ({html.escape(rec['direction'])})
                            </div>
                            <div style="margin-top:6px;"><strong>Revised Stops:</strong> {html.escape(' -> '.join(rec.get('revised_stops') or []))}</div>
                            <div><strong>Remaining Stops:</strong> {rec.get('remaining_stops', 0)} &bull;
                            <strong>Interchanges:</strong> {html.escape(', '.join(rec.get('interchanges') or []) or 'Direct (no interchange)')}</div>
                            <div><strong>Duration:</strong> {html.escape(str(rec.get('duration_display')))}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    st.caption(f"Data source: {rec.get('data_source')}")
                    for idx, step in enumerate(rec.get("steps") or [], start=1):
                        st.markdown(
                            f'<div class="ms-guide-step-card"><strong>Step {idx}:</strong> {html.escape(step)}</div>',
                            unsafe_allow_html=True,
                        )
                    st.info(
                        f"Help Point: {rec.get('help_point_info')} | Lift Info: {rec.get('lift_info')}"
                    )
                    if st.button(
                        "Accept Recovered Route & Update Journey",
                        key="accept_metro_recovery_btn",
                        use_container_width=True,
                    ):
                        applied = accept_recovered_route()
                        if applied.get("ok"):
                            st.session_state["metro_notice"] = (
                                f"Journey updated to recovered route: {applied['route']['origin']} -> {applied['route']['destination']}."
                            )
                            _set_metro_voice_output({"trip": applied["trip"]}, voice_lang)
                        st.rerun()
                else:
                    st.error(rec.get("limitation", "No alternate route available."))
                    st.info(f"Recommended Next Step: {rec.get('next_step')}")

            st.markdown('<div class="ms-outline-btn-zone">', unsafe_allow_html=True)
            if st.button("End Metro Trip", key="end_metro_trip_btn", use_container_width=True):
                end_metro_trip()
                st.session_state["metro_voice_text"] = None
                st.session_state["metro_voice_audio_bytes"] = None
                st.session_state["metro_voice_transcript"] = None
                st.session_state["metro_notice"] = "Metro trip ended."
                st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)

        # Missed Metro Alerts Feed
        if metro_alerts:
            st.divider()
            st.markdown("**Route Deviation & Missed Metro Alerts**")
            for ma in metro_alerts[:5]:
                aid = ma["id"]
                st.markdown(
                    f"""
                    <div class="ms-structured-card">
                        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;">
                            <strong>{html.escape(aid)} &bull; {html.escape(str(ma.get('alert_type')))}</strong>
                            <span class="ms-badge ms-badge-neutral">{html.escape(str(ma.get('status')))}</span>
                        </div>
                        <div style="margin-top:4px;">{html.escape(str(ma.get('message')))}</div>
                        <div style="font-size:0.9rem;color:#424242;margin-top:4px;">
                            {html.escape(str(ma.get('timestamp')))} &bull; Expected: {html.escape(str(ma.get('expected_station')))}
                            &bull; Last confirmed: {html.escape(str(ma.get('last_confirmed_station')))}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.markdown('<div class="ms-outline-btn-zone">', unsafe_allow_html=True)
                ac1, ac2, ac3 = st.columns(3)
                with ac1:
                    if st.button("Acknowledge", key=f"ma_ack_{aid}", use_container_width=True):
                        update_metro_alert_status(aid, "Acknowledged")
                        st.rerun()
                with ac2:
                    if st.button("Dismiss", key=f"ma_dis_{aid}", use_container_width=True):
                        update_metro_alert_status(aid, "Dismissed")
                        st.rerun()
                with ac3:
                    if st.button("Send to Staff", key=f"ma_staff_{aid}", use_container_width=True):
                        sres = request_metro_staff_help(aid)
                        if sres.get("ok"):
                            st.session_state["metro_notice"] = (
                                f"Assistance alert {sres['staff_alert']['id']} shared with Staff Dashboard."
                            )
                        st.rerun()
                st.markdown("</div>", unsafe_allow_html=True)


def _render_top_bar_and_hero() -> None:
    """Render CYCRA-inspired slim top bar, offline indicator, and editorial hero."""
    top_l, top_r = st.columns([1.1, 1.3])
    with top_l:
        st.markdown(
            '<div class="ms-wordmark" style="padding:8px 0;">'
            '<span class="ms-pink-dot" aria-hidden="true"></span>'
            "<span>MetroSaathi</span>"
            "</div>",
            unsafe_allow_html=True,
        )
    with top_r:
        st.radio(
            "Language",
            options=["English", "Hindi", "Marathi"],
            horizontal=True,
            key="guide_language",
            label_visibility="collapsed",
        )

    # Lightweight offline-only status pill via browser navigator.onLine (no external assets).
    components.html(
        """
        <div id="offlinePill" role="status" aria-live="polite" style="display:none;align-items:center;gap:6px;padding:6px 14px;border-radius:999px;background:#FEF5E7;border:1px solid #8A4500;color:#8A4500;font-family:Montserrat,-apple-system,sans-serif;font-weight:800;font-size:14px;">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><line x1="1" y1="1" x2="23" y2="23"/><path d="M16.72 11.06A10.94 10.94 0 0 1 19 12.55"/><path d="M5 12.55a10.94 10.94 0 0 1 5.17-2.39"/><path d="M8.53 16.11a6 6 0 0 1 6.95 0"/><line x1="12" y1="20" x2="12.01" y2="20"/></svg>
          <span>Offline — cached guidance active</span>
        </div>
        <script>
          const el = document.getElementById("offlinePill");
          function syncOnline() {
            el.style.display = navigator.onLine ? "none" : "inline-flex";
          }
          window.addEventListener("online", syncOnline);
          window.addEventListener("offline", syncOnline);
          syncOnline();
        </script>
        """,
        height=40,
    )

    st.markdown(
        '<div class="ms-disclaimer-line">'
        "Prototype with sample data. In a real emergency, contact official metro staff or emergency services."
        "</div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        f"""
        <section class="ms-hero" aria-label="MetroSaathi introduction">
            <div>
                <h1 class="ms-headline">
                    Your metro, made <span class="ms-serif-accent">for everyone</span>.
                </h1>
                <p class="ms-subtitle">
                    Calm voice-first guidance, instant station-aware emergency SOS, and reliable route recovery for Pune Metro riders.
                </p>
                <div class="ms-hero-actions">
                    <a href="#plan-journey" class="ms-pill-primary">
                        <span>Plan my journey</span>
                        <span class="ms-pill-circle-arrow">{ICONS["arrow_right"]}</span>
                    </a>
                    <a href="#metro-guide" class="ms-pill-outline">
                        <span>Ask Metro Guide</span>
                    </a>
                </div>
            </div>
            <div class="ms-hero-visual">
                {HERO_METRO_SVG}
            </div>
        </section>
        """,
        unsafe_allow_html=True,
    )


def main() -> None:
    _init_session_state()
    inject_theme("rider")

    station_data = load_stations()
    stations = [s["name"] for s in station_data.get("stations", []) if "name" in s]
    if not stations:
        stations = ["Civil Court"]
    directions = station_data.get("directions") or ["towards Maan", "towards Civil Court"]

    _render_top_bar_and_hero()

    # Dominant SOS & Location Block
    st.markdown('<div class="ms-sos-card">', unsafe_allow_html=True)
    st.markdown(
        f'<div class="ms-section-kicker">{ICONS["shield"]}<span>Emergency Assistance</span></div>'
        '<h2 class="ms-section-title">Where are you right now?</h2>',
        unsafe_allow_html=True,
    )
    col1, col2 = st.columns(2)
    with col1:
        selected_station = st.selectbox(
            "Station",
            options=stations,
            key="selected_station",
        )
    with col2:
        selected_direction = st.selectbox(
            "Direction",
            options=directions,
            key="selected_direction",
        )

    if st.session_state.get("sos_cancelled_notice"):
        st.info("SOS cancelled. No alert was sent.")
        st.session_state["sos_cancelled_notice"] = False

    elapsed_since_last = time.time() - st.session_state.get("last_sos_sent_at", 0.0)
    cooldown_remaining = (
        max(0, int(SOS_COOLDOWN_SECONDS - elapsed_since_last + 0.999))
        if st.session_state.get("last_sos_sent_at", 0.0) > 0
        else 0
    )

    if st.session_state.get("sos_offline_pending"):
        st.error(
            "Could not save SOS right now. Use the in-coach emergency intercom or alert the nearest metro staff now."
        )
        if st.button("Retry SOS", key="sos_offline_retry_btn", use_container_width=True):
            _send_basic_sos_once(
                uuid.uuid4().hex,
                selected_station,
                selected_direction,
            )
            st.rerun()

    if st.session_state["sos_state"] == "counting_down":
        render_countdown_fragment()
    else:
        if cooldown_remaining > 0:
            st.warning(
                f"SOS cooldown active ({cooldown_remaining}s remaining) to prevent accidental duplicate alerts."
            )

        sos_clicked = st.button(
            "PRESS FOR SOS EMERGENCY",
            key="sos_trigger_btn",
            type="primary",
            use_container_width=True,
            disabled=cooldown_remaining > 0,
            help="Starts a 10-second cancelable countdown before notifying Pune Metro control room staff.",
        )
        st.caption(
            "Pressing SOS starts a 10-second countdown you can cancel anytime. Staff are alerted immediately at zero."
        )
        if sos_clicked and cooldown_remaining == 0:
            st.session_state["sos_state"] = "counting_down"
            st.session_state["sos_deadline"] = time.monotonic() + COUNTDOWN_SECONDS
            st.session_state["sos_pending_nonce"] = uuid.uuid4().hex
            st.session_state["sos_station_snapshot"] = selected_station
            st.session_state["sos_direction_snapshot"] = selected_direction
            st.session_state["sos_cancelled_notice"] = False
            st.rerun()

    # Clean placeholder slot for Shake-to-SOS accessibility feature
    st.markdown(
        f"""
        <div class="ms-shake-slot" aria-label="Shake to SOS status">
            <div style="display:flex;align-items:center;gap:8px;">
                {ICONS["info"]}
                <span><strong>Shake to SOS</strong> &mdash; Placeholder slot (unavailable in this browser build; use SOS button above)</span>
            </div>
            <span class="ms-badge ms-badge-neutral">Off</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("</div>", unsafe_allow_html=True)

    active_alert_id = st.session_state.get("active_alert_id")
    if active_alert_id:
        render_live_status_fragment()
        _render_sos_voice_followup(active_alert_id)

    _render_missed_metro_recovery(stations, selected_station)
    _render_metro_guide(stations, selected_station)


if __name__ == "__main__":
    main()
