"""Shared CYCRA-inspired accessible design system, tokens, SVG icons, and theme CSS."""

from __future__ import annotations

import streamlit as st

FONT_LINKS_HTML = """
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@1&family=Montserrat:wght@500;600;700;800;900&display=swap" rel="stylesheet">
"""

DESIGN_TOKENS_CSS = """
:root {
  /* Core Palette */
  --ms-bg: #F1EFEA;
  --ms-frame: #FFEBC8;
  --ms-surface: #FFFFFF;
  --ms-surface-subtle: #F7F5F0;
  --ms-ink: #111111;
  --ms-muted: #424242;
  --ms-border: #D9D4CA;
  --ms-border-strong: #111111;

  /* Brand & Semantic Accents */
  --ms-pink: #D6246E;
  --ms-pink-ink: #96144A;
  --ms-pink-soft: #FDF0F5;
  --ms-sos: #C8102E;
  --ms-sos-hover: #A50D26;
  --ms-sos-soft: #FFF1F3;

  --ms-success-bg: #ECFDF3;
  --ms-success-ink: #115E34;
  --ms-warning-bg: #FEF5E7;
  --ms-warning-ink: #8A4500;
  --ms-info-bg: #EDF7F7;
  --ms-info-ink: #0F5257;

  /* Typography */
  --ms-font-sans: 'Montserrat', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
  --ms-font-serif: 'Instrument Serif', Georgia, 'Times New Roman', serif;

  /* Shape & Elevation */
  --ms-radius-pill: 999px;
  --ms-radius-card: 22px;
  --ms-radius-inner: 14px;
  --ms-shadow-soft: 0 8px 28px rgba(17, 17, 17, 0.06);
  --ms-shadow-card: 0 2px 12px rgba(17, 17, 17, 0.04);

  /* 8px Spacing Grid */
  --ms-sp-1: 8px;
  --ms-sp-2: 16px;
  --ms-sp-3: 24px;
  --ms-sp-4: 32px;
  --ms-sp-5: 40px;

  /* Motion */
  --ms-ease: 180ms cubic-bezier(0.2, 0.8, 0.2, 1);
}
"""

SHARED_CSS = """
html, body, [class*="css"], [data-testid="stAppViewContainer"] {
  font-family: var(--ms-font-sans) !important;
  font-size: 18px !important;
  line-height: 1.55 !important;
  color: var(--ms-ink) !important;
  background-color: var(--ms-bg) !important;
}

/* Outer soft-cream frame around the warm light-neutral canvas */
[data-testid="stAppViewContainer"] {
  background-color: var(--ms-bg) !important;
  border: 10px solid var(--ms-frame);
  min-height: 100vh;
}

/* Hide non-essential Streamlit chrome while preserving sidebar toggle on Staff */
#MainMenu, footer, [data-testid="stStatusWidget"] {
  visibility: hidden !important;
  height: 0 !important;
}
[data-testid="stDeployButton"] {
  display: none !important;
}

/* Container spacing & zoom resilience */
[data-testid="stMainBlockContainer"] {
  padding-top: var(--ms-sp-3) !important;
  padding-bottom: var(--ms-sp-5) !important;
  padding-left: var(--ms-sp-2) !important;
  padding-right: var(--ms-sp-2) !important;
  max-width: 100% !important;
}

.ms-rider-mode [data-testid="stMainBlockContainer"] {
  max-width: 820px !important;
  margin: 0 auto !important;
}

.ms-staff-mode [data-testid="stMainBlockContainer"] {
  max-width: 1240px !important;
  margin: 0 auto !important;
}

/* Accessible visible focus rings everywhere */
*:focus-visible,
button:focus-visible,
a:focus-visible,
input:focus-visible,
select:focus-visible,
textarea:focus-visible,
[tabindex]:focus-visible {
  outline: 3px solid var(--ms-ink) !important;
  outline-offset: 3px !important;
}

/* Headings & serif accent */
.ms-headline {
  font-family: var(--ms-font-sans);
  font-weight: 800;
  font-size: clamp(2rem, 5.2vw, 3.15rem);
  line-height: 1.08;
  letter-spacing: -0.025em;
  color: var(--ms-ink);
  margin: 0 0 var(--ms-sp-2) 0;
}
.ms-serif-accent {
  font-family: var(--ms-font-serif);
  font-style: italic;
  font-weight: 400;
  letter-spacing: 0;
  font-size: 1.12em;
}
.ms-subtitle {
  color: var(--ms-muted);
  font-size: 1.02rem;
  line-height: 1.6;
  margin: 0 0 var(--ms-sp-3) 0;
  max-width: 52ch;
}

/* Top navigation bar */
.ms-topbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--ms-sp-2);
  padding: var(--ms-sp-2) var(--ms-sp-3);
  background: var(--ms-surface);
  border-radius: var(--ms-radius-card);
  box-shadow: var(--ms-shadow-card);
  margin-bottom: var(--ms-sp-3);
}
.ms-wordmark {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-weight: 900;
  font-size: 1.3rem;
  letter-spacing: -0.02em;
  color: var(--ms-ink);
  text-decoration: none;
}
.ms-pink-dot {
  width: 11px;
  height: 11px;
  border-radius: 50%;
  background: var(--ms-pink);
  display: inline-block;
  flex-shrink: 0;
}
.ms-disclaimer-line {
  background: var(--ms-surface-subtle);
  border-left: 4px solid var(--ms-pink);
  color: var(--ms-ink);
  padding: 10px 14px;
  border-radius: 10px;
  font-size: 0.92rem;
  font-weight: 600;
  margin-bottom: var(--ms-sp-3);
}

/* Language segmented pill styling for Streamlit radio */
div[data-testid="stRadio"] > div[role="radiogroup"] {
  display: inline-flex !important;
  flex-wrap: wrap !important;
  gap: 6px !important;
  background: var(--ms-surface-subtle) !important;
  padding: 6px !important;
  border-radius: var(--ms-radius-pill) !important;
  border: 1px solid var(--ms-border) !important;
}
div[data-testid="stRadio"] > div[role="radiogroup"] > label {
  min-height: 48px !important;
  padding: 8px 16px !important;
  border-radius: var(--ms-radius-pill) !important;
  margin: 0 !important;
  display: inline-flex !important;
  align-items: center !important;
  font-weight: 700 !important;
  color: var(--ms-ink) !important;
  cursor: pointer !important;
  transition: background-color var(--ms-ease), color var(--ms-ease);
}
div[data-testid="stRadio"] > div[role="radiogroup"] > label[data-checked="true"],
div[data-testid="stRadio"] > div[role="radiogroup"] > label:has(input:checked) {
  background: var(--ms-ink) !important;
  color: #FFFFFF !important;
}
div[data-testid="stRadio"] > div[role="radiogroup"] > label:has(input:checked) p {
  color: #FFFFFF !important;
}

/* Hero section (CYCRA layout: bottom-left copy, right visual; stacked on mobile) */
.ms-hero {
  display: grid;
  grid-template-columns: 1.15fr 0.85fr;
  gap: var(--ms-sp-3);
  align-items: end;
  background: var(--ms-surface);
  border-radius: var(--ms-radius-card);
  padding: var(--ms-sp-4) var(--ms-sp-3);
  box-shadow: var(--ms-shadow-soft);
  margin-bottom: var(--ms-sp-3);
}
.ms-hero-visual {
  background: linear-gradient(155deg, var(--ms-bg) 0%, var(--ms-frame) 100%);
  border-radius: var(--ms-radius-inner);
  padding: var(--ms-sp-2);
  display: flex;
  align-items: center;
  justify-content: center;
}
.ms-hero-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}

/* Pill CTA anchors */
.ms-pill-primary {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  min-height: 52px;
  padding: 12px 22px;
  border-radius: var(--ms-radius-pill);
  background: var(--ms-ink);
  color: #FFFFFF !important;
  font-weight: 800;
  font-size: 1rem;
  text-decoration: none !important;
  border: 2px solid var(--ms-ink);
  transition: transform var(--ms-ease), background-color var(--ms-ease);
}
.ms-pill-primary:hover {
  background: #262626;
  transform: translateY(-1px);
}
.ms-pill-circle-arrow {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: #FFFFFF;
  color: var(--ms-ink);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.ms-pill-outline {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 52px;
  padding: 12px 22px;
  border-radius: var(--ms-radius-pill);
  background: transparent;
  color: var(--ms-ink) !important;
  font-weight: 800;
  font-size: 1rem;
  text-decoration: none !important;
  border: 2px solid var(--ms-ink);
  transition: background-color var(--ms-ease);
}
.ms-pill-outline:hover {
  background: var(--ms-surface-subtle);
}

/* Cards */
.ms-card {
  background: var(--ms-surface);
  border-radius: var(--ms-radius-card);
  padding: var(--ms-sp-3);
  box-shadow: var(--ms-shadow-card);
  margin-bottom: var(--ms-sp-3);
}
.ms-sos-card {
  background: var(--ms-surface);
  border-radius: var(--ms-radius-card);
  padding: var(--ms-sp-3);
  box-shadow: var(--ms-shadow-soft);
  border-top: 6px solid var(--ms-sos);
  margin-bottom: var(--ms-sp-3);
}
.ms-section-kicker {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 0.85rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--ms-muted);
  margin-bottom: 6px;
}
.ms-section-title {
  font-size: 1.45rem;
  font-weight: 800;
  color: var(--ms-ink);
  margin: 0 0 var(--ms-sp-2) 0;
}

/* Primary SOS Button (ONLY alarm red element on Rider screen) */
div.stButton > button[kind="primary"] {
  background-color: var(--ms-sos) !important;
  color: #FFFFFF !important;
  border: none !important;
  min-height: 96px !important;
  font-size: 1.55rem !important;
  font-weight: 900 !important;
  border-radius: var(--ms-radius-card) !important;
  letter-spacing: 0.03em !important;
  box-shadow: 0 10px 24px rgba(200, 16, 46, 0.28) !important;
  transition: background-color var(--ms-ease), transform var(--ms-ease) !important;
}
div.stButton > button[kind="primary"]:hover:not(:disabled) {
  background-color: var(--ms-sos-hover) !important;
  transform: translateY(-1px);
}
div.stButton > button[kind="primary"]:disabled {
  background-color: #D6D1C9 !important;
  color: #3D3D3D !important;
  box-shadow: none !important;
  cursor: not-allowed !important;
  opacity: 1 !important;
}

/* Secondary / Default Streamlit Buttons -> Solid Black Pill */
div.stButton > button[kind="secondary"],
div.stButton > button:not([kind="primary"]) {
  background-color: var(--ms-ink) !important;
  color: #FFFFFF !important;
  border: 2px solid var(--ms-ink) !important;
  min-height: 50px !important;
  padding: 10px 20px !important;
  font-size: 1rem !important;
  font-weight: 700 !important;
  border-radius: var(--ms-radius-pill) !important;
  transition: background-color var(--ms-ease), transform var(--ms-ease) !important;
}
div.stButton > button[kind="secondary"]:hover,
div.stButton > button:not([kind="primary"]):hover {
  background-color: #2B2B2B !important;
}

/* Outlined pill wrapper hook */
.ms-outline-btn-zone div.stButton > button {
  background-color: transparent !important;
  color: var(--ms-ink) !important;
  border: 2px solid var(--ms-ink) !important;
}
.ms-outline-btn-zone div.stButton > button:hover {
  background-color: var(--ms-surface-subtle) !important;
}

/* Widget labels & inputs >= 48px touch target */
label[data-testid="stWidgetLabel"] p {
  font-size: 1rem !important;
  font-weight: 700 !important;
  color: var(--ms-ink) !important;
}
div[data-baseweb="select"] > div,
div[data-baseweb="input"] > div {
  min-height: 48px !important;
  border-radius: var(--ms-radius-inner) !important;
  border-color: var(--ms-border) !important;
  background-color: var(--ms-surface) !important;
}
div[data-testid="stCheckbox"] label {
  min-height: 48px !important;
  display: inline-flex !important;
  align-items: center !important;
}

/* Expanders styled as clean rounded white cards */
[data-testid="stExpander"] {
  background: var(--ms-surface) !important;
  border: 1px solid var(--ms-border) !important;
  border-radius: var(--ms-radius-card) !important;
  box-shadow: var(--ms-shadow-card) !important;
  margin-bottom: var(--ms-sp-3) !important;
  overflow: hidden;
}
[data-testid="stExpander"] summary {
  min-height: 56px !important;
  padding: 12px 20px !important;
  font-weight: 800 !important;
  color: var(--ms-ink) !important;
}

/* Countdown Ring Box */
.ms-countdown-card {
  background: var(--ms-sos-soft);
  border: 3px solid var(--ms-sos);
  border-radius: var(--ms-radius-card);
  padding: var(--ms-sp-3);
  text-align: center;
  margin: var(--ms-sp-2) 0;
}
.ms-ring-wrap {
  position: relative;
  width: 128px;
  height: 128px;
  margin: 12px auto;
}
.ms-ring-num {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 2.8rem;
  font-weight: 900;
  color: var(--ms-sos);
}

/* 4-Step Live Status Progress */
.ms-status-card {
  background: var(--ms-surface);
  border: 1px solid var(--ms-border);
  border-radius: var(--ms-radius-card);
  padding: var(--ms-sp-3);
  box-shadow: var(--ms-shadow-card);
  margin: var(--ms-sp-2) 0;
}
.ms-steps-4 {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  margin: 16px 0;
}
.ms-step-dot {
  padding: 10px 8px;
  border-radius: 12px;
  background: var(--ms-surface-subtle);
  border: 1px solid var(--ms-border);
  text-align: center;
  font-size: 0.84rem;
  font-weight: 700;
  color: var(--ms-muted);
}
.ms-step-dot.done {
  background: var(--ms-success-bg);
  border-color: var(--ms-success-ink);
  color: var(--ms-success-ink);
}
.ms-step-dot.active {
  background: var(--ms-ink);
  border-color: var(--ms-ink);
  color: #FFFFFF;
}

/* Badges (Icon + Label + Colour, never colour alone) */
.ms-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 13px;
  border-radius: var(--ms-radius-pill);
  font-weight: 800;
  font-size: 0.88rem;
  line-height: 1.2;
}
.ms-badge-sos { background: var(--ms-sos); color: #FFFFFF; }
.ms-badge-success { background: var(--ms-success-bg); color: var(--ms-success-ink); border: 1px solid #9AE6B4; }
.ms-badge-warn { background: var(--ms-warning-bg); color: var(--ms-warning-ink); border: 1px solid #F6C88F; }
.ms-badge-info { background: var(--ms-info-bg); color: var(--ms-info-ink); border: 1px solid #9ED8DC; }
.ms-badge-pink { background: var(--ms-pink-soft); color: var(--ms-pink-ink); border: 1px solid #F3B3CE; }
.ms-badge-neutral { background: var(--ms-surface-subtle); color: var(--ms-ink); border: 1px solid var(--ms-border); }

/* Metro Guide Step Cards (20px+ accessible text) */
.ms-guide-step-card {
  background: var(--ms-surface-subtle);
  border-left: 5px solid var(--ms-pink);
  border-radius: var(--ms-radius-inner);
  padding: 16px 18px;
  margin-bottom: 12px;
  font-size: 1.15rem;
  line-height: 1.65;
  color: var(--ms-ink);
}
.ms-empty-state {
  background: var(--ms-surface-subtle);
  border: 1px dashed var(--ms-border);
  border-radius: var(--ms-radius-inner);
  padding: 20px;
  color: var(--ms-muted);
  font-size: 1rem;
}

/* Journey / Next-Stop Hero Card */
.ms-next-stop-hero {
  background: var(--ms-ink);
  color: #FFFFFF;
  border-radius: var(--ms-radius-card);
  padding: var(--ms-sp-3);
  margin: var(--ms-sp-2) 0;
}
.ms-next-stop-grid {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-end;
  gap: 16px;
}
.ms-next-stop-name {
  font-size: clamp(1.65rem, 4.5vw, 2.35rem);
  font-weight: 900;
  line-height: 1.12;
  color: #FFFFFF;
  margin-top: 4px;
}
.ms-stops-num {
  font-size: 2.6rem;
  font-weight: 900;
  line-height: 1;
  color: var(--ms-frame);
}
.ms-progress-track {
  width: 100%;
  height: 8px;
  border-radius: var(--ms-radius-pill);
  background: rgba(255, 255, 255, 0.2);
  margin: 16px 0 12px 0;
  overflow: hidden;
}
.ms-progress-fill {
  height: 100%;
  border-radius: var(--ms-radius-pill);
  background: var(--ms-pink);
  transition: width var(--ms-ease);
}

/* Takeover Deviation Alert Banner */
.ms-takeover-alert {
  background: var(--ms-warning-bg);
  border: 3px solid var(--ms-warning-ink);
  color: var(--ms-ink);
  border-radius: var(--ms-radius-card);
  padding: var(--ms-sp-3);
  margin: var(--ms-sp-2) 0;
}

/* Structured Voice Result Card */
.ms-structured-card {
  background: var(--ms-surface-subtle);
  border: 1px solid var(--ms-border);
  border-radius: var(--ms-radius-inner);
  padding: 16px 18px;
  margin-top: 12px;
}

/* Staff Control Room Metrics */
.ms-kpi-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--ms-sp-2);
  margin-bottom: var(--ms-sp-3);
}
.ms-kpi-card {
  background: var(--ms-surface);
  border-radius: var(--ms-radius-card);
  padding: 18px 22px;
  box-shadow: var(--ms-shadow-card);
}
.ms-kpi-val {
  font-size: 2.2rem;
  font-weight: 900;
  color: var(--ms-ink);
  line-height: 1.1;
}
.ms-staff-card {
  background: var(--ms-surface);
  border-radius: var(--ms-radius-card);
  padding: var(--ms-sp-3);
  box-shadow: var(--ms-shadow-card);
  margin-bottom: var(--ms-sp-2);
  border-left: 6px solid var(--ms-ink);
}
.ms-staff-card.sos {
  border-left-color: var(--ms-sos);
}

/* Subtle Shake-to-SOS placeholder slot */
.ms-shake-slot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  background: var(--ms-surface-subtle);
  border-radius: var(--ms-radius-inner);
  border: 1px solid var(--ms-border);
  margin-top: 12px;
  font-size: 0.94rem;
  color: var(--ms-muted);
}

/* Recording pulse indicator */
.ms-rec-hint {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 0.94rem;
  font-weight: 700;
  color: var(--ms-pink-ink);
  margin-bottom: 6px;
}
.ms-pulse-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--ms-pink);
  animation: ms-pulse 1.4s infinite;
}
@keyframes ms-pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.45; transform: scale(1.25); }
}

/* Mobile-first 390px responsiveness */
@media (max-width: 680px) {
  [data-testid="stAppViewContainer"] {
    border-width: 6px;
  }
  .ms-hero {
    grid-template-columns: 1fr;
    padding: var(--ms-sp-3) var(--ms-sp-2);
  }
  .ms-hero-visual {
    order: -1;
  }
  .ms-steps-4 {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .ms-kpi-grid {
    grid-template-columns: 1fr;
  }
}

/* Reduced motion */
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation: none !important;
    transition: none !important;
  }
}
"""

ICONS: dict[str, str] = {
    "arrow_right": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14"/><path d="m12 5 7 7-7 7"/></svg>',
    "alert": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>',
    "check": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>',
    "clock": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>',
    "mic": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="22"/></svg>',
    "train": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="3" width="16" height="16" rx="3"/><path d="M4 11h16"/><path d="M12 3v8"/><path d="m8 19-2 3"/><path d="m18 22-2-3"/><circle cx="8" cy="15" r="1"/><circle cx="16" cy="15" r="1"/></svg>',
    "compass": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/></svg>',
    "shield": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
    "info": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>',
}

HERO_METRO_SVG = """
<svg viewBox="0 0 360 230" width="100%" role="img" aria-label="Illustration of a Pune Metro Pink Line train arriving at an accessible platform" xmlns="http://www.w3.org/2000/svg">
  <rect x="8" y="8" width="344" height="214" rx="18" fill="#F7F5F0" stroke="#111111" stroke-width="2"/>
  <!-- Overhead line canopy -->
  <path d="M36 52 H324" stroke="#111111" stroke-width="3" stroke-linecap="round"/>
  <circle cx="80" cy="52" r="5" fill="#D6246E"/>
  <circle cx="180" cy="52" r="5" fill="#111111"/>
  <circle cx="280" cy="52" r="5" fill="#D6246E"/>
  <!-- Metro train body -->
  <rect x="52" y="66" width="236" height="92" rx="22" fill="#FFFFFF" stroke="#111111" stroke-width="3"/>
  <!-- Pink Line stripe -->
  <rect x="54" y="122" width="232" height="14" fill="#D6246E"/>
  <!-- Windows & doors -->
  <rect x="74" y="82" width="46" height="30" rx="8" fill="#FFEBC8" stroke="#111111" stroke-width="2"/>
  <rect x="134" y="82" width="42" height="62" rx="6" fill="#F1EFEA" stroke="#111111" stroke-width="2"/>
  <line x1="155" y1="82" x2="155" y2="144" stroke="#111111" stroke-width="1.5"/>
  <rect x="190" y="82" width="46" height="30" rx="8" fill="#FFEBC8" stroke="#111111" stroke-width="2"/>
  <!-- Nose cab window & headlight -->
  <path d="M250 82 H274 C280 82 284 86 284 94 V112 H250 Z" fill="#111111"/>
  <circle cx="272" cy="144" r="5" fill="#FFEBC8" stroke="#111111" stroke-width="1.5"/>
  <!-- Platform & tactile strip -->
  <rect x="26" y="168" width="308" height="22" rx="8" fill="#111111"/>
  <line x1="38" y1="176" x2="322" y2="176" stroke="#FFEBC8" stroke-width="3" stroke-dasharray="10 8"/>
  <!-- Station label pill -->
  <rect x="108" y="24" width="144" height="22" rx="11" fill="#111111"/>
  <circle cx="122" cy="35" r="4" fill="#D6246E"/>
  <text x="134" y="39" fill="#FFFFFF" font-family="Montserrat, sans-serif" font-size="10" font-weight="700">PUNE METRO</text>
</svg>
"""


def inject_theme(mode: str = "rider") -> None:
    """Inject Google Fonts, shared design tokens, and mode-specific container rules."""
    body_cls = "ms-staff-mode" if mode == "staff" else "ms-rider-mode"
    st.markdown(
        f"""
        {FONT_LINKS_HTML}
        <style>
        {DESIGN_TOKENS_CSS}
        {SHARED_CSS}
        </style>
        <div class="{body_cls}" aria-hidden="true"></div>
        """,
        unsafe_allow_html=True,
    )
    # Apply mode class cleanly to main container using stable Streamlit root wrapper
    max_w = "1240px" if mode == "staff" else "820px"
    st.markdown(
        f"""
        <style>
        [data-testid="stMainBlockContainer"] {{
            max-width: {max_w} !important;
            margin: 0 auto !important;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
