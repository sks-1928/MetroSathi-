# MetroSaathi (Pune Metro Pink Line Prototype)

> **Prototype Disclaimer:** This application uses **sample, non-official data** for hackathon demonstration purposes only. It does **not** contact any real phone number, helpline, or emergency service, and does not store real personal data. In a real emergency, contact official metro staff or emergency services.

MetroSaathi is a voice-first emergency alert and accessible travel guide prototype for Pune Metro Pink Line riders, built with Python, Streamlit, the `google-genai` SDK, `gTTS`, `pydantic`, and JSON file storage.

## Project Structure

- `app.py` — Rider UI (SOS button with 10s cancel countdown, live status polling, optional voice SOS enrichment, and voice/text Metro Guide with TTS playback).
- `pages/Staff.py` — Control-room staff dashboard (auto-refreshing newest-first alert feed, urgency/status badges, Acknowledge / Help on the way / Resolve actions, sidebar demo reset).
- `storage.py` — Thread-safe atomic JSON file storage (`alerts.json` and `stations.json`).
- `gemini_utils.py` — Gemini structured-output SOS analyzer, automatic function-calling Metro Guide (`plan_route`, `get_station_info`), and `gTTS` audio synthesis.
- `prompts.py` — Tunable system prompts for SOS alert structuring and the Metro Guide.
- `stations.json` — Sample Pink Line station data (7 stations from Civil Court to Maan).
- `requirements.txt` — Minimal Python dependencies.
- `.env.example` — Environment template (`GEMINI_API_KEY`, `GEMINI_MODEL`).
- `sample_tests.md` — Hackathon demo and edge-case test inputs.

## Setup & Run (Windows)

1. Copy `.env.example` to `.env` and add your Gemini API key:
   ```powershell
   Copy-Item .env.example .env
   ```
   Edit `.env` to set `GEMINI_API_KEY` and `GEMINI_MODEL` (default: `gemini-3.5-flash-lite`).

2. Ensure dependencies are installed in `venv`:
   ```powershell
   .\venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. Start the Streamlit app:
   ```powershell
   .\venv\Scripts\streamlit.exe run app.py
   ```

4. Open **two browser tabs**:
   - **Tab 1 (Rider):** `http://localhost:8501`
   - **Tab 2 (Staff Control Room):** Open **Staff** from the left sidebar navigation (`http://localhost:8501/Staff`).

## Journey Mode (Offline & Optional GPS)

- After planning a route in Metro Guide (or picking stations directly under **Journey Mode**), click **Start journey**.
- Python pre-packs the route stops, multilingual announcements, and `gTTS` audio into an offline journey pack passed to `frontend/index.html` (no build step required).
- Once started, station confirmation, timer estimates, confidence labels (`Confirmed`, `GPS fix`, `Estimated`, `Stale`), and audio alerts continue working in airplane mode, with state saved in `localStorage`.
- Optional GPS is **OFF by default**. Set `ENABLE_GPS=true` in `.env` to show the **Use GPS if available** toggle and **Simulate GPS** test mode. Stations with `lat: null` / `lng: null` in `stations.json` never snap by GPS.
- Use **Developer: show raw GPS reading** at the bottom of `app.py` to read raw `lat`, `lng`, and `accuracy` for copying into `stations.json`.
