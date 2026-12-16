"""
Streamlit frontend for Audio Transcription.
Uses FastAPI backend: start/stop processing and stream log via APIs.
Run backend:  uvicorn backend:app --host 0.0.0.0 --port 8000
Run frontend: streamlit run front.py
"""
import html
import os
import time
import streamlit as st
import requests

# Backend URL (same machine by default). Set BACKEND_URL to use another address or port.
DEFAULT_BACKEND = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")


def backend_request(method: str, path: str, **kwargs) -> requests.Response | None:
    base = st.session_state.get("backend_url", DEFAULT_BACKEND).strip().rstrip("/")
    url = f"{base}{path}"
    headers = {}
    if st.session_state.get("token"):
        headers["Authorization"] = f"Bearer {st.session_state['token']}"
    try:
        # Stop can take more than 10 seconds
        response = requests.request(method, url, timeout=20, headers=headers, **kwargs)
    except requests.RequestException as e:
        st.error(f"Backend request failed: {e}")
        return None
    if response.status_code == 401 and path != "/api/login" and st.session_state.get("token"):
        del st.session_state["token"]
        st.rerun()
    return response


def require_login():
    """Show the login form and stop the page until the user has a token."""
    health = backend_request("GET", "/api/health")
    if not (health and health.ok and health.json().get("auth_required")):
        return
    if st.session_state.get("token"):
        return
    with st.form("login"):
        username = st.text_input("Username", value="admin")
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Log in"):
            r = backend_request(
                "POST", "/api/login", json={"username": username, "password": password}
            )
            if r is not None and r.ok:
                st.session_state["token"] = r.json()["token"]
                st.rerun()
            else:
                st.error("Login failed")
    st.stop()


def main():
    st.set_page_config(
        page_title="Audio Transcription",
        page_icon="🎙️",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    st.markdown("""
        <style>
        .main-header { font-size: 2rem; font-weight: 700; color: #1f77b4; margin-bottom: 0.5rem; }
        .sub-header { color: #666; margin-bottom: 2rem; }
        .stButton > button { width: 100%; font-weight: 600; padding: 0.5rem 1rem; }
        </style>
    """, unsafe_allow_html=True)

    if "backend_url" not in st.session_state:
        st.session_state["backend_url"] = DEFAULT_BACKEND
    if "running" not in st.session_state:
        st.session_state["running"] = False
    if "log_text" not in st.session_state:
        st.session_state["log_text"] = ""

    st.markdown('<p class="main-header">🎙️ Audio Transcription Service</p>', unsafe_allow_html=True)
    st.markdown(
        '<p class="sub-header"> <code>voices</code> folder have the audio files to transcribe. </p>',
        unsafe_allow_html=True,
    )

    require_login()

    # Sidebar
    with st.sidebar:
        # st.header("Backend")
        # backend_url = st.text_input(
        #     "API Connected",
        #     # value=st.session_state["backend_url"],
        #     key="backend_url_input",
        #     help="FastAPI backend URL (e.g. http://127.0.0.1:8000)",
        # )
        # st.session_state["backend_url"] = backend_url or DEFAULT_BACKEND

        st.markdown("""
         **Backend Info:** 
        - Successfully connected to the backend.
        - Backend runs until you click **Stop**
        """)


        # Health check
        health = backend_request("GET", "/api/health")
        if health and health.status_code == 200:
            st.success("✅ Backend connected")
        else:
            st.warning("⚠️ Backend not reachable. Start it with: uvicorn backend:app --host 0.0.0.0 --port 8000")

        st.markdown("---")
        st.header("Controls")
        st.markdown("---")

        if st.button("▶️ Start processing", type="primary", key="btn_start"):
            r = backend_request("POST", "/api/start")
            if r and r.status_code == 200:
                data = r.json()
                if data.get("ok"):
                    st.session_state["running"] = True
                    st.success("Started")
                else:
                    st.error(data.get("message", "Start failed"))
            else:
                st.error("Could not start backend")
            st.rerun()

        if st.button("⏹️ Stop processing", type="secondary", key="btn_stop"):
            backend_request("POST", "/api/stop")
            st.session_state["running"] = False
            st.info("Stop requested")
            st.rerun()

        st.markdown("---")
        st.subheader("Info")
        st.markdown("""
        - **voices:** audio to transcribe  
        - **DocFiles:** output transcripts  
                """)
        st.caption("`")

    # Poll status when we think we're running
    status = backend_request("GET", "/api/status")
    if status and status.status_code == 200:
        data = status.json()
        st.session_state["running"] = data.get("running", False)

    # Fetch log and show
    log_resp = backend_request("GET", "/api/log")
    if log_resp and log_resp.status_code == 200:
        data = log_resp.json()
        st.session_state["log_text"] = data.get("text", "") or "(No output yet)"

    # Status message
    if st.session_state["running"]:
        st.success("🟢 Processing is running. Log updates below. Use sidebar to Stop.")
    else:
        st.info("👆 Ensure backend is running, then click **Start processing** in the sidebar.")

    # Log output: scrollable container, auto-scroll to bottom so new lines stay in view
    st.subheader("Output")
    log_content = st.session_state["log_text"] or "(No output yet)"
    escaped = html.escape(log_content)
    log_html = f"""
    <div id="log-console" style="
        height: 800px;
        overflow-y: auto;
        overflow-x: auto;
        border: 1px solid #ccc;
        border-radius: 4px;
        padding: 12px;
        background: #1e1e1e;
        color: #d4d4d4;
        font-family: Consolas, 'Courier New', monospace;
        font-size: 13px;
        line-height: 1.4;
        white-space: pre-wrap;
        word-break: break-all;
    ">
    <pre style="margin: 0;">{escaped}</pre>
    </div>
    <script>
    (function() {{
        var el = document.getElementById('log-console');
        if (el) el.scrollTop = el.scrollHeight;
    }})();
    </script>
    """
    st.html(log_html, unsafe_allow_javascript=True)

    # Auto-refresh while backend reports running
    if st.session_state["running"]:
        time.sleep(1.5)
        st.rerun()


if __name__ == "__main__":
    main()
