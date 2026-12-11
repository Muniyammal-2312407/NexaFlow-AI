"""Midnight Indigo & Electric Violet CSS theme and subtle accessible animations."""

from __future__ import annotations

import streamlit as st

from config import THEME


def inject_premium_css() -> None:
    """Inject Midnight Indigo & Electric Violet workspace styling into Streamlit."""
    st.markdown(
        f"""
        <style>
          /* Hide unnecessary Streamlit chrome while keeping sidebar toggle usable */
          #MainMenu {{ visibility: hidden; }}
          footer {{ visibility: hidden; }}
          header[data-testid="stHeader"] {{
              background: transparent;
          }}

          /* Global dark surface & typography */
          .stApp {{
              background-color: {THEME['background']};
              color: {THEME['text']};
              font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif;
          }}
          .block-container {{
              max-width: 1060px;
              padding-top: 1.6rem;
              padding-bottom: 2.2rem;
          }}

          /* Compact dark sidebar */
          section[data-testid="stSidebar"] {{
              background-color: {THEME['sidebar']};
              border-right: 1px solid {THEME['border']};
              min-width: 268px;
              max-width: 288px;
          }}
          section[data-testid="stSidebar"] * {{
              color: {THEME['text']};
          }}
          section[data-testid="stSidebar"] .stRadio > div {{
              gap: 2px;
          }}
          section[data-testid="stSidebar"] .stRadio label {{
              padding: 7px 11px;
              border-radius: 10px;
              border: 1px solid transparent;
              font-size: 13.5px;
              transition: background-color 160ms ease, border-color 160ms ease;
          }}
          section[data-testid="stSidebar"] .stRadio label:hover {{
              background-color: rgba(118, 87, 246, 0.12);
              border-color: rgba(118, 87, 246, 0.28);
          }}

          /* Brand block */
          .tp-brand {{
              display: flex;
              align-items: center;
              gap: 11px;
              padding: 2px 2px 12px 2px;
          }}
          .tp-brand-icon {{
              width: 36px;
              height: 36px;
              border-radius: 11px;
              background: linear-gradient(135deg, {THEME['primary']} 0%, #5B3EE6 100%);
              color: #FFFFFF !important;
              display: flex;
              align-items: center;
              justify-content: center;
              font-size: 17px;
              font-weight: 700;
              box-shadow: 0 4px 14px rgba(118, 87, 246, 0.35);
          }}
          .tp-brand-title {{
              font-size: 16px;
              font-weight: 700;
              color: {THEME['text']};
              line-height: 1.15;
          }}
          .tp-brand-sub {{
              font-size: 11px;
              color: {THEME['muted']};
              font-weight: 500;
              margin-top: 2px;
          }}

          /* Buttons & subtle violet gradient for primary CTA */
          .stButton > button[kind="primary"],
          .stDownloadButton > button {{
              background: linear-gradient(135deg, {THEME['primary']} 0%, #6042E8 100%) !important;
              color: #FFFFFF !important;
              border: 1px solid rgba(167, 139, 250, 0.35) !important;
              border-radius: 10px !important;
              font-weight: 600 !important;
              box-shadow: 0 4px 14px rgba(118, 87, 246, 0.25);
              transition: transform 160ms ease, box-shadow 180ms ease, filter 180ms ease;
          }}
          .stButton > button[kind="primary"]:hover,
          .stDownloadButton > button:hover {{
              filter: brightness(1.08);
              box-shadow: 0 6px 18px rgba(118, 87, 246, 0.38);
          }}
          .stButton > button[kind="secondary"],
          .stButton > button:not([kind="primary"]) {{
              background-color: {THEME['card']};
              color: {THEME['text']};
              border: 1px solid {THEME['border']};
              border-radius: 10px;
              transition: border-color 160ms ease, background-color 160ms ease, transform 160ms ease;
          }}
          .stButton > button:not([kind="primary"]):hover {{
              border-color: {THEME['secondary_accent']};
              background-color: #232C4D;
          }}

          /* Cards & KPIs */
          .tp-card {{
              background: {THEME['card']};
              border: 1px solid {THEME['border']};
              border-radius: 14px;
              padding: 16px 18px;
              margin-bottom: 12px;
              box-shadow: 0 4px 16px rgba(6, 9, 22, 0.22);
          }}
          .tp-kpi-label {{
              font-size: 11px;
              font-weight: 700;
              color: {THEME['muted']};
              text-transform: uppercase;
              letter-spacing: 0.06em;
          }}
          .tp-kpi-value {{
              font-size: 25px;
              font-weight: 700;
              color: {THEME['text']};
              margin-top: 6px;
          }}

          /* Badges */
          .tp-badge {{
              display: inline-flex;
              align-items: center;
              gap: 6px;
              padding: 3px 10px;
              border-radius: 999px;
              font-size: 11.5px;
              font-weight: 600;
          }}
          .tp-badge-success {{ background: rgba(34, 201, 147, 0.14); color: {THEME['success']}; border: 1px solid rgba(34, 201, 147, 0.35); }}
          .tp-badge-warning {{ background: rgba(245, 184, 75, 0.14); color: {THEME['warning']}; border: 1px solid rgba(245, 184, 75, 0.35); }}
          .tp-badge-info {{ background: rgba(118, 87, 246, 0.16); color: {THEME['secondary_accent']}; border: 1px solid rgba(118, 87, 246, 0.42); }}
          .tp-badge-danger {{ background: rgba(240, 120, 120, 0.14); color: {THEME['danger']}; border: 1px solid rgba(240, 120, 120, 0.35); }}

          /* Welcome hero */
          .tp-welcome-hero {{
              max-width: 720px;
              margin: 26px auto 18px auto;
              text-align: center;
              padding: 28px 24px 18px 24px;
              background: linear-gradient(180deg, rgba(28, 36, 64, 0.88) 0%, rgba(20, 26, 48, 0.92) 100%);
              border: 1px solid {THEME['border']};
              border-radius: 18px;
              box-shadow: 0 10px 30px rgba(6, 9, 22, 0.30);
          }}
          .tp-welcome-title {{
              font-size: 28px;
              font-weight: 700;
              color: {THEME['text']};
              margin: 0 0 8px 0;
              letter-spacing: -0.02em;
          }}
          .tp-welcome-lead {{
              font-size: 16px;
              font-weight: 500;
              color: {THEME['secondary_accent']};
              margin: 0 0 8px 0;
          }}
          .tp-welcome-sub {{
              font-size: 14px;
              color: {THEME['muted']};
              margin: 0;
          }}

          /* Chat messages */
          .tp-msg-row {{
              display: flex;
              flex-direction: column;
              margin-bottom: 12px;
          }}
          .tp-msg-user {{
              align-self: flex-end;
              max-width: 78%;
              background: linear-gradient(135deg, rgba(118, 87, 246, 0.24) 0%, rgba(167, 139, 250, 0.14) 100%);
              border: 1px solid rgba(118, 87, 246, 0.48);
              color: {THEME['text']};
              border-radius: 16px 16px 4px 16px;
              padding: 12px 16px;
              line-height: 1.5;
          }}
          .tp-msg-assistant-head {{
              display: flex;
              align-items: center;
              gap: 9px;
              margin-bottom: 6px;
          }}
          .tp-ai-avatar {{
              width: 24px;
              height: 24px;
              border-radius: 7px;
              background: linear-gradient(135deg, {THEME['primary']} 0%, {THEME['secondary_accent']} 100%);
              color: #FFFFFF;
              display: inline-flex;
              align-items: center;
              justify-content: center;
              font-size: 13px;
              font-weight: 700;
          }}
          .tp-msg-assistant-body {{
              background: {THEME['chat_surface']};
              border: 1px solid {THEME['border']};
              border-radius: 4px 16px 16px 16px;
              padding: 14px 18px;
              margin-bottom: 8px;
              color: {THEME['text']};
          }}
          .tp-msg-meta {{
              font-size: 11px;
              color: {THEME['muted']};
              margin-bottom: 4px;
          }}
          .tp-file-chip {{
              display: inline-flex;
              align-items: center;
              gap: 5px;
              background: {THEME['card']};
              border: 1px solid {THEME['border']};
              border-radius: 8px;
              padding: 3px 9px;
              font-size: 12px;
              color: {THEME['secondary_accent']};
              font-weight: 600;
              margin-top: 6px;
          }}

          /* Compact Activity Stages */
          .tp-stage-grid {{
              display: grid;
              grid-template-columns: repeat(auto-fit, minmax(125px, 1fr));
              gap: 8px;
              margin-top: 8px;
          }}
          .tp-stage-pill {{
              border-radius: 10px;
              padding: 8px 10px;
              font-size: 12px;
              border: 1px solid {THEME['border']};
              background: {THEME['chat_surface']};
              color: {THEME['muted']};
          }}
          .tp-st-completed {{ background: rgba(34, 201, 147, 0.11); border-color: rgba(34, 201, 147, 0.42); color: {THEME['success']}; font-weight: 600; }}
          .tp-st-running {{ background: rgba(118, 87, 246, 0.16); border-color: {THEME['primary']}; color: {THEME['secondary_accent']}; font-weight: 600; }}
          .tp-st-approval {{ background: rgba(245, 184, 75, 0.14); border-color: rgba(245, 184, 75, 0.45); color: {THEME['warning']}; font-weight: 600; }}
          .tp-st-failed {{ background: rgba(240, 120, 120, 0.14); border-color: rgba(240, 120, 120, 0.45); color: {THEME['danger']}; font-weight: 600; }}
          .tp-st-waiting {{ background: {THEME['chat_surface']}; border-color: {THEME['border']}; color: {THEME['muted']}; }}

          .tp-pulse-dot {{
              display: inline-block;
              width: 8px;
              height: 8px;
              border-radius: 50%;
              background: {THEME['primary']};
              margin-right: 6px;
          }}

          /* Floating chat input with subtle violet focus glow */
          div[data-testid="stChatInput"] {{
              background: {THEME['chat_surface']} !important;
              border: 1px solid {THEME['border']} !important;
              border-radius: 16px !important;
              box-shadow: 0 6px 24px rgba(6, 9, 22, 0.35);
              transition: border-color 180ms ease, box-shadow 180ms ease;
          }}
          div[data-testid="stChatInput"]:focus-within {{
              border-color: {THEME['primary']} !important;
              box-shadow: 0 0 0 3px rgba(118, 87, 246, 0.25), 0 8px 26px rgba(6, 9, 22, 0.45) !important;
          }}
          div[data-testid="stChatInput"] textarea {{
              color: {THEME['text']} !important;
          }}

          /* Dark inputs, expanders, bordered containers, and sidebar footer */
          div[data-testid="stVerticalBlockBorderWrapper"] {{
              background-color: {THEME['chat_surface']};
              border: 1px solid {THEME['border']} !important;
              border-radius: 14px !important;
              padding: 6px 10px;
              margin-bottom: 10px;
          }}
          div[data-testid="stExpander"] {{
              background-color: {THEME['card']};
              border: 1px solid {THEME['border']};
              border-radius: 12px;
          }}
          .tp-user-footer {{
              border-top: 1px solid {THEME['border']};
              padding-top: 10px;
              margin-top: 12px;
              font-size: 12px;
              color: {THEME['muted']};
              line-height: 1.45;
          }}
          .tp-check-pop {{
              display: inline-block;
          }}

          /* Subtle, lightweight animations respecting reduced motion */
          @media (prefers-reduced-motion: no-preference) {{
              @keyframes tpFadeUp {{
                  from {{ opacity: 0; transform: translateY(6px); }}
                  to {{ opacity: 1; transform: translateY(0); }}
              }}
              @keyframes tpPulseDot {{
                  0%, 100% {{ opacity: 1; transform: scale(1); }}
                  50% {{ opacity: 0.45; transform: scale(1.25); }}
              }}
              @keyframes tpCheckPop {{
                  0% {{ opacity: 0; transform: scale(0.8); }}
                  100% {{ opacity: 1; transform: scale(1); }}
              }}
              .tp-msg-row, .tp-card {{
                  animation: tpFadeUp 200ms ease-out;
              }}
              .tp-pulse-dot {{
                  animation: tpPulseDot 1.4s ease-in-out infinite;
              }}
              .tp-check-pop {{
                  animation: tpCheckPop 220ms ease-out;
              }}
              .stButton > button:active {{
                  transform: scale(0.98);
              }}
          }}

          @media (max-width: 768px) {{
              .block-container {{
                  padding-left: 1rem;
                  padding-right: 1rem;
              }}
              .tp-msg-user {{
                  max-width: 92%;
              }}
          }}
        </style>
        """,
        unsafe_allow_html=True,
    )
