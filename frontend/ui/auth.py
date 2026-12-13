"""Authentication helper utilities for Streamlit pages."""
import os

import streamlit as st


def get_api_base_url() -> str:
    """
    Backend URL, in priority order: session override, API_BASE_URL env var
    (set by docker-compose), .streamlit/secrets.toml, then localhost.
    """
    url = st.session_state.get("api_base_url") or os.getenv("API_BASE_URL")
    if not url:
        try:
            url = st.secrets.get("API_BASE_URL") or st.secrets.get("API_URL")
        except Exception:
            url = None
    return (url or "http://127.0.0.1:8000").rstrip("/")


def require_role(*allowed_roles: str) -> tuple[str, dict]:
    """
    Require user to be authenticated and have one of the allowed roles.
    
    Args:
        *allowed_roles: One or more role names (e.g., "admin", "master", "staff")
    
    Returns:
        tuple: (token, user_dict)
    
    Redirects to login page if not authenticated or role not allowed.
    """
    # check if authenticated
    if not st.session_state.get("is_authenticated", False):
        st.warning("Please log in first.")
        st.switch_page("pages/0_Login.py")
        st.stop()
    
    # get user info
    token = st.session_state.get("token")
    user = st.session_state.get("user") or {}
    role = (user.get("role") or "").lower()
    
    # check if user has required role
    allowed_roles_lower = [r.lower() for r in allowed_roles]
    if role not in allowed_roles_lower:
        st.error(f"Access denied. Required role: {', '.join(allowed_roles)}")
        st.switch_page("pages/1_Chat.py")
        st.stop()
    
    return token, user
