"""MetroSaathi Staff Control-Room Dashboard."""

from __future__ import annotations

import html
from typing import Any

import streamlit as st

from storage import (
    add_alert_staff_note,
    clear_alerts,
    load_alerts,
    update_alert,
)
from ui_theme import ICONS, inject_theme

st.set_page_config(
    page_title="MetroSaathi Staff Control",
    page_icon="M",
    layout="wide",
)

inject_theme("staff")

URGENCY_BADGES = {
    "critical": ("ms-badge-warn", "clock", "CRITICAL"),
    "high": ("ms-badge-warn", "clock", "HIGH"),
    "medium": ("ms-badge-info", "info", "MEDIUM"),
    "low": ("ms-badge-neutral", "info", "LOW"),
}

STATUS_BADGES = {
    "Sent": ("ms-badge-warn", "clock", "Sent"),
    "Acknowledged": ("ms-badge-info", "check", "Acknowledged"),
    "Help on the way": ("ms-badge-pink", "arrow_right", "Help on the way"),
    "Resolved": ("ms-badge-success", "check", "Resolved"),
    "Active": ("ms-badge-neutral", "info", "Active"),
}

TYPE_BADGES = {
    "sos": ("ms-badge-sos", "alert", "SOS EMERGENCY"),
    "missed_metro": ("ms-badge-pink", "clock", "MISSED METRO"),
    "wrong_direction": ("ms-badge-warn", "compass", "WRONG DIRECTION"),
    "missed_interchange": ("ms-badge-pink", "train", "MISSED INTERCHANGE"),
    "wrong_station_exit": ("ms-badge-warn", "train", "WRONG STATION"),
    "route_inconsistency": ("ms-badge-warn", "compass", "ROUTE MISMATCH"),
}


def _format_list(value: Any, empty_label: str = "None") -> str:
    if not value:
        return empty_label
    if isinstance(value, list):
        cleaned = [str(item).strip() for item in value if str(item).strip()]
        return ", ".join(cleaned) if cleaned else empty_label
    return str(value)


def _badge_html(cls: str, icon_key: str, text: str) -> str:
    icon_svg = ICONS.get(icon_key, "")
    return f'<span class="ms-badge {cls}">{icon_svg}{html.escape(text)}</span>'


def _render_staff_header(alerts: list[dict[str, Any]]) -> None:
    """Render slim desktop header and live KPI counters."""
    active_count = sum(
        1 for a in alerts if str(a.get("status", "Sent")) in ("Sent", "Acknowledged", "Help on the way", "Active")
    )
    ack_count = sum(
        1 for a in alerts if str(a.get("status", "")) in ("Acknowledged", "Help on the way")
    )
    resolved_count = sum(
        1 for a in alerts if str(a.get("status", "")) == "Resolved"
    )

    st.markdown(
        f"""
        <div class="ms-topbar">
            <div class="ms-wordmark">
                <span class="ms-pink-dot" aria-hidden="true"></span>
                <span>MetroSaathi Staff</span>
            </div>
            <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                <span class="ms-badge ms-badge-info">{ICONS['shield']}Control Room</span>
                <span class="ms-badge ms-badge-neutral">{ICONS['clock']}Auto-refresh 2s</span>
            </div>
        </div>
        <div class="ms-disclaimer-line">
            Prototype with sample data. In a real emergency, contact official metro staff or emergency services.
        </div>
        <div class="ms-kpi-grid" role="region" aria-label="Live alert counts">
            <div class="ms-kpi-card">
                <div class="ms-kpi-label">Active Alerts</div>
                <div class="ms-kpi-val">{active_count}</div>
            </div>
            <div class="ms-kpi-card">
                <div class="ms-kpi-label">Acknowledged / Dispatched</div>
                <div class="ms-kpi-val">{ack_count}</div>
            </div>
            <div class="ms-kpi-card">
                <div class="ms-kpi-label">Resolved</div>
                <div class="ms-kpi-val">{resolved_count}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


@st.fragment(run_every=2)
def render_alerts_feed() -> None:
    """Refresh and display all alerts newest-first with staff response controls."""
    alerts = load_alerts()
    _render_staff_header(alerts)

    if not alerts:
        st.markdown(
            f"""
            <div class="ms-card" role="status">
                <div class="ms-step-row" style="margin-bottom:6px;">
                    <span class="ms-badge ms-badge-success">{ICONS['check']}All clear</span>
                </div>
                <p style="margin:0;">No active SOS or assistance alerts right now. Waiting for incoming rider alerts.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    newest_first = list(reversed(alerts))
    st.caption(f"Showing {len(newest_first)} alert(s) newest first")

    for alert in newest_first:
        alert_id = str(alert.get("id", "UNKNOWN"))
        urgency = str(alert.get("urgency", "high")).lower()
        status = str(alert.get("status", "Sent"))
        station = html.escape(str(alert.get("last_confirmed_station") or alert.get("station", "Unknown")))
        destination = html.escape(
            str(alert.get("destination") or (alert.get("journey") or {}).get("destination") or "Not specified")
        )
        direction = html.escape(str(alert.get("direction", "Unknown")))
        created_at = html.escape(str(alert.get("created_at", "")))
        category = html.escape(str(alert.get("category", "unknown")))
        summary_en = html.escape(str(alert.get("summary_en", "")))
        transcript = alert.get("transcript")
        language_detected = alert.get("language_detected")
        coach = alert.get("coach")
        passenger_needs = alert.get("passenger_needs")
        confidence = alert.get("confidence")
        missing_info = html.escape(_format_list(alert.get("missing_info"), "None reported"))
        recommended_action = html.escape(
            str(alert.get("recommended_staff_action") or "Contact rider / dispatch platform staff.")
        )
        ai_status = html.escape(str(alert.get("ai_status", "not_processed")))
        alert_type = str(alert.get("alert_type") or "sos")
        recovery_summary = alert.get("recovery_route_summary")
        user_details = alert.get("user_details")

        is_sos = alert_type == "sos"
        t_cls, t_icon, t_label = TYPE_BADGES.get(
            alert_type, ("ms-badge-neutral", "info", alert_type.upper())
        )
        type_badge_html = _badge_html(t_cls, t_icon, t_label)

        u_cls, u_icon, u_label = URGENCY_BADGES.get(
            urgency, ("ms-badge-warn", "clock", urgency.upper())
        )
        if is_sos and urgency in ("critical", "high"):
            u_cls = "ms-badge-sos"
            u_icon = "alert"
        urgency_badge_html = _badge_html(u_cls, u_icon, f"URGENCY: {u_label}")

        s_cls, s_icon, s_label = STATUS_BADGES.get(
            status, ("ms-badge-neutral", "info", status)
        )
        status_badge_html = _badge_html(s_cls, s_icon, f"STATUS: {s_label}")
        ai_badge_html = _badge_html("ms-badge-neutral", "info", f"AI: {ai_status}")

        extra_lines: list[str] = []
        if user_details:
            extra_lines.append(f"<div><strong>Rider note:</strong> {html.escape(str(user_details))}</div>")
        if recovery_summary:
            extra_lines.append(
                f"<div><strong>Recovery route:</strong> {html.escape(str(recovery_summary))}</div>"
            )
        if transcript:
            lang_note = f" ({html.escape(str(language_detected))})" if language_detected else ""
            extra_lines.append(
                f"<div><strong>Transcript{lang_note}:</strong> {html.escape(str(transcript))}</div>"
            )
        if coach:
            extra_lines.append(f"<div><strong>Coach mentioned:</strong> {html.escape(str(coach))}</div>")
        if passenger_needs:
            extra_lines.append(
                f"<div><strong>Passenger needs:</strong> {html.escape(_format_list(passenger_needs))}</div>"
            )
        if confidence:
            extra_lines.append(
                f"<div><strong>AI confidence:</strong> {html.escape(str(confidence))}</div>"
            )

        journey = alert.get("journey")
        if isinstance(journey, dict) and journey:
            j_confirmed = html.escape(str(journey.get("last_confirmed_station") or "Unknown"))
            j_next = html.escape(str(journey.get("next_station") or "Unknown"))
            j_dir = html.escape(str(journey.get("direction") or "Unknown"))
            j_conf = str(journey.get("confidence") or "")
            j_min = journey.get("minutes_since_update")
            if j_min is None:
                j_min = journey.get("age_minutes")
            stale_flag = (isinstance(j_min, (int, float)) and j_min > 8) or j_conf.lower() == "stale"
            stale_html = (
                f" {_badge_html('ms-badge-warn', 'clock', 'STALE (>8 min)')}"
                if stale_flag
                else ""
            )
            conf_note = f" | Confidence: {html.escape(j_conf)}" if j_conf else ""
            extra_lines.append(
                f"<div><strong>Journey context:</strong> Last confirmed: {j_confirmed}, "
                f"heading {j_dir}, next expected: {j_next}{conf_note}{stale_html}</div>"
            )

        staff_notes = alert.get("staff_notes") or []
        if staff_notes:
            notes_html = "<br>".join(
                f"&bull; [{html.escape(str(n.get('at', '')))}] {html.escape(str(n.get('by', 'Staff')))}: {html.escape(str(n.get('note', '')))}"
                for n in staff_notes
            )
            extra_lines.append(f"<div><strong>Staff notes:</strong><br>{notes_html}</div>")

        status_hist = alert.get("status_history") or []
        if status_hist:
            hist_str = " &rarr; ".join(
                f"{html.escape(str(h.get('status', '')))} ({html.escape(str(h.get('at', ''))[-8:])})"
                for h in status_hist
            )
            extra_lines.append(f"<div><strong>Lifecycle:</strong> {hist_str}</div>")

        extra_html = "\n".join(extra_lines)
        card_cls = "ms-staff-card sos" if is_sos else "ms-staff-card"

        st.markdown(
            f"""
            <article class="{card_cls}" aria-label="Alert {html.escape(alert_id)}">
                <div class="ms-staff-badges">
                    {type_badge_html}
                    {urgency_badge_html}
                    {status_badge_html}
                    {ai_badge_html}
                    <strong style="font-size: 1.1rem; margin-left: auto;">{html.escape(alert_id)}</strong>
                </div>
                <div style="margin-bottom: 6px;">
                    <strong>Station:</strong> {station} &nbsp;|&nbsp;
                    <strong>Destination:</strong> {destination} &nbsp;|&nbsp;
                    <strong>Direction:</strong> {direction} &nbsp;|&nbsp;
                    <strong>Time:</strong> {created_at}
                </div>
                <div style="margin-bottom: 4px;"><strong>Category:</strong> {category}</div>
                <div style="margin-bottom: 4px;"><strong>Summary:</strong> {summary_en}</div>
                {extra_html}
                <div style="margin-top: 6px;"><strong>Missing info:</strong> {missing_info}</div>
                <div style="margin-top: 4px;"><strong>Recommended action:</strong> {recommended_action}</div>
            </article>
            """,
            unsafe_allow_html=True,
        )

        with st.expander(f"Open Alert Details & Journey Context ({alert_id})", expanded=False):
            st.json(alert)

        bcol1, bcol2, bcol3 = st.columns(3)
        with bcol1:
            if st.button("Acknowledge", key=f"ack_{alert_id}", use_container_width=True):
                update_alert(alert_id, {"status": "Acknowledged"})
                st.rerun()
        with bcol2:
            if st.button("Help on the way", key=f"help_{alert_id}", use_container_width=True):
                update_alert(alert_id, {"status": "Help on the way"})
                st.rerun()
        with bcol3:
            if st.button("Resolve", key=f"res_{alert_id}", use_container_width=True):
                update_alert(alert_id, {"status": "Resolved"})
                st.rerun()

        ncol1, ncol2 = st.columns([3, 1])
        with ncol1:
            note_val = st.text_input(
                "Add staff note",
                key=f"note_input_{alert_id}",
                placeholder="e.g., Dispatched platform staff",
                label_visibility="collapsed",
            )
        with ncol2:
            if st.button("Save Note", key=f"save_note_{alert_id}", use_container_width=True):
                if note_val.strip():
                    add_alert_staff_note(alert_id, note_val)
                    st.rerun()

        st.divider()


def main() -> None:
    with st.sidebar:
        st.markdown("### Demo Controls")
        st.caption("Reset stored alerts for a clean demonstration run.")
        if st.button("Clear all alerts", key="clear_all_alerts_btn", use_container_width=True):
            clear_alerts()
            st.success("All alerts cleared.")
            st.rerun()

    render_alerts_feed()


if __name__ == "__main__":
    main()
