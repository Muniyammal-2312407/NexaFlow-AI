"""NexaFlow AI — Midnight Indigo & Electric Violet CSS design system."""

from __future__ import annotations

import streamlit as st

from config import THEME


def inject_premium_css() -> None:
    """Inject refined Midnight Indigo & Electric Violet styling and typography."""
    st.markdown(
        f"""
        <style>
          @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

          /* Clean up non-essential Streamlit chrome while preserving sidebar toggle */
          #MainMenu {{ visibility: hidden; }}
          footer {{ visibility: hidden; }}
          header[data-testid="stHeader"] {{
              background: transparent;
          }}

          /* Global typography & surface */
          .stApp {{
              background-color: {THEME['background']};
              color: {THEME['text']};
              font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif;
              font-size: 15.5px;
              line-height: 1.58;
          }}
          .block-container {{
              max-width: 1120px;
              padding-top: 1.5rem;
              padding-bottom: 2.4rem;
          }}

          /* Typography scale */
          h1, .nf-page-title {{
              font-size: 32px !important;
              font-weight: 700 !important;
              line-height: 1.2 !important;
              letter-spacing: -0.02em;
              color: {THEME['text']} !important;
              margin: 0 0 6px 0 !important;
          }}
          h2, h3, .nf-section-title {{
              font-size: 21px !important;
              font-weight: 600 !important;
              line-height: 1.3 !important;
              color: {THEME['text']} !important;
          }}
          .nf-page-desc {{
              font-size: 15.5px;
              color: {THEME['muted']};
              margin: 0 0 18px 0;
          }}
          .nf-meta {{
              font-size: 13px;
              color: {THEME['muted']};
          }}

          /* Left Sidebar (#191F38) */
          section[data-testid="stSidebar"] {{
              background-color: {THEME['sidebar']};
              border-right: 1px solid {THEME['border']};
              min-width: 272px;
              max-width: 294px;
          }}
          section[data-testid="stSidebar"] * {{
              color: {THEME['text']};
          }}
          section[data-testid="stSidebar"] .stRadio > div {{
              gap: 3px;
          }}
          section[data-testid="stSidebar"] .stRadio label {{
              padding: 8px 12px;
              border-radius: 10px;
              border: 1px solid transparent;
              font-size: 14.5px;
              font-weight: 500;
              transition: background-color 180ms ease, border-color 180ms ease;
          }}
          section[data-testid="stSidebar"] .stRadio label:hover {{
              background-color: rgba(118, 87, 246, 0.12);
              border-color: rgba(118, 87, 246, 0.28);
          }}

          /* Brand header */
          .nf-brand {{
              display: flex;
              align-items: center;
              gap: 11px;
              padding: 4px 2px 12px 2px;
          }}
          .nf-brand-title {{
              font-size: 18px;
              font-weight: 700;
              color: {THEME['text']};
              line-height: 1.15;
              letter-spacing: -0.01em;
          }}
          .nf-brand-sub {{
              font-size: 12.5px;
              color: {THEME['muted']};
              font-weight: 500;
              margin-top: 2px;
          }}

          /* App header inside main area */
          .nf-app-header {{
              display: flex;
              align-items: center;
              justify-content: space-between;
              flex-wrap: wrap;
              gap: 12px;
              padding-bottom: 12px;
              margin-bottom: 12px;
              border-bottom: 1px solid {THEME['border']};
          }}
          .nf-app-header-left {{
              display: flex;
              align-items: center;
              gap: 12px;
          }}

          /* Buttons */
          .stButton > button[kind="primary"],
          .stDownloadButton > button {{
              background: linear-gradient(135deg, {THEME['primary']} 0%, #5F42E6 100%) !important;
              color: #FFFFFF !important;
              border: 1px solid rgba(167, 139, 250, 0.35) !important;
              border-radius: 10px !important;
              font-weight: 600 !important;
              font-size: 14.5px !important;
              box-shadow: 0 4px 12px rgba(118, 87, 246, 0.22);
              transition: transform 180ms ease, box-shadow 180ms ease, filter 180ms ease;
          }}
          .stButton > button[kind="primary"]:hover,
          .stDownloadButton > button:hover {{
              filter: brightness(1.07);
              box-shadow: 0 6px 18px rgba(118, 87, 246, 0.32);
          }}
          .stButton > button:not([kind="primary"]) {{
              background-color: {THEME['card']};
              color: {THEME['text']};
              border: 1px solid {THEME['border']};
              border-radius: 10px;
              font-size: 14px;
              transition: border-color 180ms ease, background-color 180ms ease, transform 160ms ease;
          }}
          .stButton > button:not([kind="primary"]):hover {{
              border-color: {THEME['secondary_accent']};
              background-color: #232C4D;
          }}

          /* Cards & KPIs */
          .nf-card {{
              background: {THEME['card']};
              border: 1px solid {THEME['border']};
              border-radius: 14px;
              padding: 18px 20px;
              margin-bottom: 14px;
              box-shadow: 0 4px 14px rgba(6, 9, 22, 0.20);
              transition: border-color 180ms ease;
          }}
          .nf-kpi-label {{
              font-size: 12.5px;
              font-weight: 600;
              color: {THEME['muted']};
              text-transform: uppercase;
              letter-spacing: 0.04em;
          }}
          .nf-kpi-value {{
              font-size: 28px;
              font-weight: 700;
              color: {THEME['text']};
              margin-top: 6px;
              line-height: 1.15;
          }}
          .nf-kpi-sub {{
              font-size: 12.5px;
              color: {THEME['muted']};
              margin-top: 4px;
          }}

          /* Empty state card */
          .nf-empty-state {{
              background: {THEME['chat_surface']};
              border: 1px dashed {THEME['border']};
              border-radius: 14px;
              padding: 26px 20px;
              text-align: center;
              color: {THEME['muted']};
              font-size: 15px;
              margin: 8px 0 14px 0;
          }}

          /* Badges */
          .nf-badge {{
              display: inline-flex;
              align-items: center;
              gap: 6px;
              padding: 4px 11px;
              border-radius: 999px;
              font-size: 12.5px;
              font-weight: 600;
          }}
          .nf-badge-success {{ background: rgba(34, 201, 147, 0.14); color: {THEME['success']}; border: 1px solid rgba(34, 201, 147, 0.35); }}
          .nf-badge-warning {{ background: rgba(245, 184, 75, 0.14); color: {THEME['warning']}; border: 1px solid rgba(245, 184, 75, 0.35); }}
          .nf-badge-info {{ background: rgba(118, 87, 246, 0.16); color: {THEME['secondary_accent']}; border: 1px solid rgba(118, 87, 246, 0.40); }}
          .nf-badge-danger {{ background: rgba(240, 120, 120, 0.14); color: {THEME['danger']}; border: 1px solid rgba(240, 120, 120, 0.35); }}

          /* Welcome hero (34-40px welcome heading) */
          .nf-welcome-hero {{
              max-width: 760px;
              margin: 22px auto 20px auto;
              text-align: center;
              padding: 30px 28px 24px 28px;
              background: linear-gradient(180deg, rgba(28, 36, 64, 0.90) 0%, rgba(20, 26, 48, 0.96) 100%);
              border: 1px solid {THEME['border']};
              border-radius: 18px;
              box-shadow: 0 10px 28px rgba(6, 9, 22, 0.28);
          }}
          .nf-welcome-heading {{
              font-size: 36px;
              font-weight: 700;
              line-height: 1.18;
              letter-spacing: -0.025em;
              color: {THEME['text']};
              margin: 12px 0 10px 0;
          }}
          .nf-welcome-sub {{
              font-size: 16px;
              color: {THEME['muted']};
              max-width: 580px;
              margin: 0 auto;
              line-height: 1.55;
          }}

          /* Chat message bubbles */
          .nf-msg-row {{
              display: flex;
              flex-direction: column;
              margin-bottom: 10px;
          }}
          .nf-msg-user {{
              align-self: flex-end;
              max-width: 78%;
              background: linear-gradient(135deg, rgba(118, 87, 246, 0.24) 0%, rgba(167, 139, 250, 0.14) 100%);
              border: 1px solid rgba(118, 87, 246, 0.45);
              color: {THEME['text']};
              border-radius: 16px 16px 4px 16px;
              padding: 13px 17px;
              font-size: 15.5px;
              line-height: 1.55;
          }}
          .nf-msg-assistant-head {{
              display: flex;
              align-items: center;
              gap: 9px;
              margin-bottom: 6px;
          }}
          .nf-msg-meta {{
              font-size: 12.5px;
              color: {THEME['muted']};
          }}
          .nf-file-chip {{
              display: inline-flex;
              align-items: center;
              gap: 6px;
              background: {THEME['card']};
              border: 1px solid {THEME['border']};
              border-radius: 8px;
              padding: 4px 10px;
              font-size: 13px;
              color: {THEME['secondary_accent']};
              font-weight: 600;
              margin-top: 6px;
          }}

          /* Compact Activity Stages */
          .nf-stage-grid {{
              display: grid;
              grid-template-columns: repeat(auto-fit, minmax(125px, 1fr));
              gap: 8px;
              margin-top: 8px;
          }}
          .nf-stage-pill {{
              border-radius: 10px;
              padding: 8px 10px;
              font-size: 12.5px;
              border: 1px solid {THEME['border']};
              background: {THEME['chat_surface']};
              color: {THEME['muted']};
          }}
          .nf-st-completed {{ background: rgba(34, 201, 147, 0.11); border-color: rgba(34, 201, 147, 0.42); color: {THEME['success']}; font-weight: 600; }}
          .nf-st-running {{ background: rgba(118, 87, 246, 0.16); border-color: {THEME['primary']}; color: {THEME['secondary_accent']}; font-weight: 600; }}
          .nf-st-approval {{ background: rgba(245, 184, 75, 0.14); border-color: rgba(245, 184, 75, 0.45); color: {THEME['warning']}; font-weight: 600; }}
          .nf-st-failed {{ background: rgba(240, 120, 120, 0.14); border-color: rgba(240, 120, 120, 0.45); color: {THEME['danger']}; font-weight: 600; }}
          .nf-st-waiting {{ background: {THEME['chat_surface']}; border-color: {THEME['border']}; color: {THEME['muted']}; }}

          .nf-pulse-dot {{
              display: inline-block;
              width: 8px;
              height: 8px;
              border-radius: 50%;
              background: {THEME['primary']};
              margin-right: 6px;
          }}

          /* Floating chat composer */
          div[data-testid="stChatInput"] {{
              background: {THEME['chat_surface']} !important;
              border: 1px solid {THEME['border']} !important;
              border-radius: 16px !important;
              box-shadow: 0 6px 22px rgba(6, 9, 22, 0.30);
              transition: border-color 180ms ease, box-shadow 180ms ease;
          }}
          div[data-testid="stChatInput"]:focus-within {{
              border-color: {THEME['primary']} !important;
              box-shadow: 0 0 0 3px rgba(118, 87, 246, 0.24), 0 8px 26px rgba(6, 9, 22, 0.40) !important;
          }}
          div[data-testid="stChatInput"] textarea {{
              color: {THEME['text']} !important;
              font-size: 15.5px !important;
          }}

          /* Containers, expanders, footer */
          div[data-testid="stVerticalBlockBorderWrapper"] {{
              background-color: {THEME['chat_surface']};
              border: 1px solid {THEME['border']} !important;
              border-radius: 14px !important;
              padding: 8px 12px;
              margin-bottom: 10px;
          }}
          div[data-testid="stExpander"] {{
              background-color: {THEME['card']};
              border: 1px solid {THEME['border']};
              border-radius: 12px;
          }}
          .nf-user-footer {{
              border-top: 1px solid {THEME['border']};
              padding-top: 10px;
              margin-top: 12px;
              font-size: 13px;
              color: {THEME['muted']};
              line-height: 1.5;
          }}
          .nf-check-pop {{
              display: inline-block;
          }}

          /* Subtle 150-300ms animations respecting reduced-motion preference */
          @media (prefers-reduced-motion: no-preference) {{
              @keyframes nfFadeUp {{
                  from {{ opacity: 0; transform: translateY(6px); }}
                  to {{ opacity: 1; transform: translateY(0); }}
              }}
              @keyframes nfPulseDot {{
                  0%, 100% {{ opacity: 1; transform: scale(1); }}
                  50% {{ opacity: 0.45; transform: scale(1.22); }}
              }}
              @keyframes nfCheckPop {{
                  0% {{ opacity: 0; transform: scale(0.82); }}
                  100% {{ opacity: 1; transform: scale(1); }}
              }}
              .nf-msg-row, .nf-card {{
                  animation: nfFadeUp 200ms ease-out;
              }}
              .nf-pulse-dot {{
                  animation: nfPulseDot 1.4s ease-in-out infinite;
              }}
              .nf-check-pop {{
                  animation: nfCheckPop 220ms ease-out;
              }}
              .stButton > button:active {{
                  transform: scale(0.985);
              }}
          }}

          @media (max-width: 768px) {{
              .block-container {{
                  padding-left: 1rem;
                  padding-right: 1rem;
              }}
              .nf-msg-user {{
                  max-width: 92%;
              }}
              .nf-welcome-heading {{
                  font-size: 28px;
              }}
          }}
        </style>
        """,
        unsafe_allow_html=True,
    )
