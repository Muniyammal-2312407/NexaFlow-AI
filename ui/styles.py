"""Premium enterprise AI SaaS CSS styling using config.THEME."""

from __future__ import annotations

import streamlit as st

from config import THEME


def inject_premium_css() -> None:
    """Inject consistent modern SaaS styling into Streamlit."""
    st.markdown(
        f"""
        <style>
          .stApp {{
              background-color: {THEME['background']};
              color: {THEME['text']};
              font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif;
          }}
          section[data-testid="stSidebar"] {{
              background-color: {THEME['sidebar']};
              border-right: 1px solid {THEME['border']};
          }}
          section[data-testid="stSidebar"] * {{
              color: {THEME['text']};
          }}
          .tp-brand {{
              display: flex;
              align-items: center;
              gap: 10px;
              padding: 4px 2px 10px 2px;
          }}
          .tp-brand-icon {{
              width: 34px;
              height: 34px;
              border-radius: 10px;
              background: {THEME['primary']};
              color: #FFFFFF !important;
              display: flex;
              align-items: center;
              justify-content: center;
              font-size: 18px;
              font-weight: 700;
          }}
          .tp-brand-title {{
              font-size: 17px;
              font-weight: 700;
              color: {THEME['text']};
              line-height: 1.1;
          }}
          .tp-brand-sub {{
              font-size: 11px;
              color: {THEME['muted']};
              font-weight: 600;
              letter-spacing: 0.03em;
          }}
          .tp-card {{
              background: {THEME['card']};
              border: 1px solid {THEME['border']};
              border-radius: 14px;
              padding: 18px 20px;
              margin-bottom: 14px;
              box-shadow: 0 1px 3px rgba(23, 32, 51, 0.04);
          }}
          .tp-kpi-label {{
              font-size: 11px;
              font-weight: 700;
              color: {THEME['muted']};
              text-transform: uppercase;
              letter-spacing: 0.05em;
          }}
          .tp-kpi-value {{
              font-size: 26px;
              font-weight: 700;
              color: {THEME['text']};
              margin-top: 6px;
          }}
          .tp-badge {{
              display: inline-flex;
              align-items: center;
              gap: 6px;
              padding: 4px 11px;
              border-radius: 999px;
              font-size: 12px;
              font-weight: 600;
          }}
          .tp-badge-success {{ background: #ECFDF3; color: #166534; border: 1px solid #BBF7D0; }}
          .tp-badge-warning {{ background: #FFFBEB; color: #92400E; border: 1px solid #FDE68A; }}
          .tp-badge-info {{ background: #EEF2FF; color: {THEME['primary']}; border: 1px solid #C7D2FE; }}
          .tp-badge-danger {{ background: #FEF2F2; color: #991B1B; border: 1px solid #FECACA; }}

          /* Chat message bubbles */
          .tp-msg-row {{
              display: flex;
              flex-direction: column;
              margin-bottom: 14px;
          }}
          .tp-msg-user {{
              align-self: flex-end;
              max-width: 82%;
              background: #EEF2FF;
              border: 1px solid #C7D2FE;
              color: {THEME['text']};
              border-radius: 16px 16px 4px 16px;
              padding: 12px 16px;
              box-shadow: 0 1px 2px rgba(23, 32, 51, 0.03);
          }}
          .tp-msg-assistant {{
              align-self: flex-start;
              width: 100%;
              background: {THEME['card']};
              border: 1px solid {THEME['border']};
              color: {THEME['text']};
              border-radius: 16px 16px 16px 4px;
              padding: 14px 18px;
              box-shadow: 0 1px 3px rgba(23, 32, 51, 0.04);
          }}
          .tp-msg-meta {{
              font-size: 11px;
              color: {THEME['muted']};
              margin-bottom: 4px;
              display: flex;
              align-items: center;
              gap: 8px;
          }}
          .tp-file-chip {{
              display: inline-block;
              background: #FFFFFF;
              border: 1px solid {THEME['border']};
              border-radius: 8px;
              padding: 3px 9px;
              font-size: 12px;
              color: {THEME['primary']};
              font-weight: 600;
              margin-top: 6px;
          }}

          /* Activity panel */
          .tp-activity-panel {{
              background: {THEME['card']};
              border: 1px solid {THEME['border']};
              border-radius: 14px;
              padding: 16px;
              box-shadow: 0 1px 3px rgba(23, 32, 51, 0.04);
          }}
          .tp-stage-row {{
              display: flex;
              justify-content: space-between;
              align-items: center;
              padding: 8px 10px;
              border-radius: 10px;
              margin-bottom: 6px;
              font-size: 13px;
              border: 1px solid {THEME['border']};
              background: #FAFBFF;
          }}
          .tp-st-completed {{ background: #ECFDF3; border-color: #BBF7D0; color: #166534; }}
          .tp-st-running {{ background: #EEF2FF; border-color: #C7D2FE; color: {THEME['primary']}; font-weight: 600; }}
          .tp-st-approval {{ background: #FFFBEB; border-color: #FDE68A; color: #92400E; font-weight: 600; }}
          .tp-st-failed {{ background: #FEF2F2; border-color: #FECACA; color: #991B1B; font-weight: 600; }}
          .tp-st-waiting {{ background: #F8FAFC; border-color: {THEME['border']}; color: {THEME['muted']}; }}

          .tp-welcome-box {{
              background: {THEME['card']};
              border: 1px solid {THEME['border']};
              border-radius: 16px;
              padding: 28px 28px 22px 28px;
              margin-bottom: 18px;
              text-align: center;
              box-shadow: 0 2px 6px rgba(23, 32, 51, 0.04);
          }}
          .tp-user-footer {{
              border-top: 1px solid {THEME['border']};
              padding-top: 12px;
              margin-top: 10px;
              font-size: 12px;
              color: {THEME['muted']};
          }}
        </style>
        """,
        unsafe_allow_html=True,
    )
