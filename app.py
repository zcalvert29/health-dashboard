"""Streamlit entry point: Google sign-in, then the dashboard."""
import streamlit as st

import dashboard

st.set_page_config(page_title="Health dashboard", layout="centered")


def require_owner():
    """Show nothing unless the signed-in Google account is the allowed one."""
    allowed = str(st.secrets.get("ALLOWED_EMAIL", "")).strip().lower() if st.secrets.load_if_toml_exists() else ""
    if not allowed or "auth" not in st.secrets:
        st.error("Sign-in isn't set up yet. Add the secrets described in the README.")
        st.stop()
    if not st.user.is_logged_in:
        st.title("Health dashboard")
        st.button("Sign in with Google", on_click=st.login)
        st.stop()
    email = str(st.user.get("email", "")).lower()
    if email != allowed or not st.user.get("email_verified", False):
        st.error("This account doesn't have access.")
        st.button("Sign out", on_click=st.logout)
        st.stop()
    st.sidebar.button("Sign out", on_click=st.logout)


require_owner()
dashboard.render()
