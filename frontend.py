import os
import socket
import subprocess
import sys
import time
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

import requests
import streamlit as st

DEFAULT_API_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
AUDIO_EXTENSIONS = (".mp3", ".wav", ".ogg", ".m4a", ".aac", ".flac")
VIDEO_EXTENSIONS = (".mp4", ".mov", ".webm", ".mkv", ".avi")

st.set_page_config(
    page_title="MediaShare",
    page_icon="📸",
    layout="centered",
)


def init_state() -> None:
    defaults: dict[str, Any] = {
        "api_url": DEFAULT_API_URL,
        "token": None,
        "user": None,
        "confirm_delete_id": None,
        "flash_success": None,
        "flash_error": None,
        "upload_nonce": 0,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def api_headers() -> dict[str, str]:
    token = st.session_state.get("token")
    return {"Authorization": f"Bearer {token}"} if token else {}


def extract_error_message(response: requests.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text or f"Request failed with status {response.status_code}."

    detail = payload.get("detail")
    if isinstance(detail, str):
        friendly = {
            "LOGIN_BAD_CREDENTIALS": "Invalid email or password.",
            "LOGIN_USER_NOT_VERIFIED": "Your account is not verified yet.",
            "REGISTER_USER_ALREADY_EXISTS": "An account with this email already exists.",
        }
        return friendly.get(detail, detail)
    if isinstance(detail, dict):
        return detail.get("reason") or detail.get("code") or str(detail)
    if isinstance(detail, list) and detail:
        messages = [item.get("msg", str(item)) for item in detail if isinstance(item, dict)]
        return "; ".join(messages) if messages else str(detail)
    return f"Request failed with status {response.status_code}."


def handle_unauthorized() -> None:
    st.session_state.token = None
    st.session_state.user = None
    st.session_state.confirm_delete_id = None
    st.session_state.flash_error = "Your session expired. Please sign in again."


@st.cache_resource
def _backend_process_holder() -> dict[str, Any]:
    return {"proc": None}


def _is_port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def ensure_local_backend(api_url: str) -> bool:
    parsed = urlparse(api_url)
    host = parsed.hostname
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if host not in ("localhost", "127.0.0.1") or parsed.scheme != "http":
        return False

    if _is_port_open("127.0.0.1", port):
        return True

    holder = _backend_process_holder()
    proc = holder.get("proc")
    if proc is None or proc.poll() is not None:
        project_dir = os.path.dirname(os.path.abspath(__file__))
        holder["proc"] = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.app:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=project_dir,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    deadline = time.monotonic() + 8.0
    while time.monotonic() < deadline:
        if _is_port_open("127.0.0.1", port):
            return True
        time.sleep(0.25)
    return False


def api_request(method: str, path: str, **kwargs: Any) -> requests.Response | None:
    url = f"{st.session_state.api_url.rstrip('/')}{path}"
    headers = {**api_headers(), **kwargs.pop("headers", {})}
    timeout = kwargs.pop("timeout", 30)
    try:
        response = requests.request(method, url, headers=headers, timeout=timeout, **kwargs)
    except requests.ConnectionError:
        if ensure_local_backend(st.session_state.api_url):
            try:
                response = requests.request(method, url, headers=headers, timeout=timeout, **kwargs)
            except requests.RequestException as exc:
                st.error(f"Network error: {exc}")
                return None
        else:
            st.error(
                f"Could not connect to the backend at `{st.session_state.api_url}`. "
                "Make sure the FastAPI server is running (`python main.py`)."
            )
            return None
    except requests.Timeout:
        st.error("The backend request timed out. Please try again.")
        return None
    except requests.RequestException as exc:
        st.error(f"Network error: {exc}")
        return None

    if response.status_code == 401 and st.session_state.get("token"):
        handle_unauthorized()
        st.rerun()
    return response


def fetch_current_user() -> dict[str, Any] | None:
    resp = api_request("GET", "/users/me")
    if resp is not None and resp.status_code == 200:
        return resp.json()
    return None


def login_user(email: str, password: str) -> tuple[bool, str | None]:
    resp = api_request(
        "POST",
        "/auth/jwt/login",
        data={"username": email.strip(), "password": password},
    )
    if resp is None:
        return False, None
    if resp.status_code != 200:
        return False, extract_error_message(resp)

    st.session_state.token = resp.json()["access_token"]
    st.session_state.user = fetch_current_user() or {"email": email.strip()}
    return True, None


def register_user(email: str, password: str) -> tuple[bool, str | None]:
    resp = api_request(
        "POST",
        "/auth/register",
        json={"email": email.strip(), "password": password},
    )
    if resp is None:
        return False, None
    if resp.status_code not in (200, 201):
        return False, extract_error_message(resp)
    return True, None


def infer_media_kind(post: dict[str, Any]) -> str:
    target = f"{post.get('file_name') or ''} {post.get('url') or ''}".lower().split("?")[0]
    if target.endswith(AUDIO_EXTENSIONS):
        return "audio"
    if post.get("file_type") == "video" or target.endswith(VIDEO_EXTENSIONS):
        return "video"
    return "image"


def format_timestamp(raw: str | None) -> str:
    if not raw:
        return "Unknown time"
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.strftime("%b %d, %Y · %I:%M %p")
    except ValueError:
        return raw


def render_media_preview(uploaded_file: Any) -> None:
    mime = (uploaded_file.type or "").lower()
    name = (uploaded_file.name or "").lower()
    if mime.startswith("video/") or name.endswith(VIDEO_EXTENSIONS):
        st.video(uploaded_file)
    elif mime.startswith("audio/") or name.endswith(AUDIO_EXTENSIONS):
        st.audio(uploaded_file)
    else:
        st.image(uploaded_file, width="stretch")


def render_auth_view() -> None:
    st.title("📸 MediaShare")
    st.caption("Share images, videos, and audio with your community.")

    if st.session_state.flash_error:
        st.error(st.session_state.flash_error)
        st.session_state.flash_error = None

    sign_in_tab, sign_up_tab = st.tabs(["Sign In", "Create Account"])

    with sign_in_tab:
        with st.form("login_form"):
            email = st.text_input("Email", placeholder="you@example.com")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign In", type="primary", width="stretch")

        if submitted:
            if not email.strip() or not password:
                st.warning("Please enter both your email and password.")
            else:
                ok, err = login_user(email, password)
                if ok:
                    st.session_state.flash_success = f"Welcome back, {email.strip()}!"
                    st.rerun()
                elif err:
                    st.error(err)

    with sign_up_tab:
        with st.form("register_form"):
            reg_email = st.text_input("Email", key="reg_email", placeholder="you@example.com")
            reg_password = st.text_input("Password", key="reg_password", type="password")
            reg_confirm = st.text_input("Confirm Password", key="reg_confirm", type="password")
            reg_submitted = st.form_submit_button("Create Account", type="primary", width="stretch")

        if reg_submitted:
            if not reg_email.strip() or not reg_password:
                st.warning("Please fill in your email and password.")
            elif reg_password != reg_confirm:
                st.error("Passwords do not match.")
            else:
                ok, err = register_user(reg_email, reg_password)
                if ok:
                    logged_in, login_err = login_user(reg_email, reg_password)
                    if logged_in:
                        st.session_state.flash_success = "Account created! You are now signed in."
                        st.rerun()
                    else:
                        st.success("Account created! Please sign in using the Sign In tab.")
                        if login_err:
                            st.info(login_err)
                elif err:
                    st.error(err)


def render_sidebar(posts: list[dict[str, Any]]) -> None:
    user = st.session_state.get("user") or {}
    email = user.get("email", "Signed-in user")

    with st.sidebar:
        st.markdown("### Account")
        st.write(f"**{email}**")

        col1, col2 = st.columns(2)
        col1.metric("Total Posts", len(posts))
        col2.metric("My Posts", sum(1 for p in posts if p.get("is_owner")))

        if st.button("Refresh Feed", width="stretch"):
            st.rerun()

        if st.button("Sign Out", type="secondary", width="stretch"):
            st.session_state.token = None
            st.session_state.user = None
            st.session_state.confirm_delete_id = None
            st.rerun()

        with st.expander("Backend Settings"):
            new_url = st.text_input("API Base URL", value=st.session_state.api_url)
            if new_url.strip().rstrip("/") != st.session_state.api_url:
                st.session_state.api_url = new_url.strip().rstrip("/")


def render_upload_tab() -> None:
    st.subheader("Upload a new post")
    nonce = st.session_state.upload_nonce

    uploaded_file = st.file_uploader(
        "Choose an image, video, or audio file",
        type=["png", "jpg", "jpeg", "webp", "gif", "mp4", "mov", "webm", "mkv", "mp3", "wav", "ogg", "m4a"],
        key=f"uploader_{nonce}",
    )
    if uploaded_file is not None:
        render_media_preview(uploaded_file)

    caption = st.text_area(
        "Caption",
        placeholder="Write something about this post...",
        key=f"caption_{nonce}",
    )

    if st.button("Publish Post", type="primary", width="stretch", disabled=uploaded_file is None):
        with st.spinner("Uploading to ImageKit..."):
            files = {
                "file": (
                    uploaded_file.name,
                    uploaded_file.getvalue(),
                    uploaded_file.type or "application/octet-stream",
                )
            }
            resp = api_request(
                "POST",
                "/upload",
                files=files,
                data={"caption": caption},
                timeout=60,
            )

        if resp is not None:
            if resp.status_code in (200, 201):
                st.session_state.upload_nonce += 1
                st.session_state.flash_success = "Post uploaded successfully!"
                st.rerun()
            else:
                st.error(extract_error_message(resp))


def render_post_card(post: dict[str, Any]) -> None:
    post_id = post["id"]
    media_kind = infer_media_kind(post)
    author = post.get("email") or "Legacy / Unknown author"
    timestamp = format_timestamp(post.get("created_at"))
    badge = {"image": "Image", "video": "Video", "audio": "Audio"}[media_kind]

    with st.container(border=True):
        header_left, header_right = st.columns([4, 1])
        with header_left:
            owner_tag = " · **You**" if post.get("is_owner") else ""
            st.markdown(f"**{author}**{owner_tag}")
            st.caption(f"{timestamp} · {badge}")
        with header_right:
            if post.get("is_owner"):
                if st.session_state.confirm_delete_id == post_id:
                    if st.button("Confirm", key=f"confirm_del_{post_id}", type="primary", width="stretch"):
                        del_resp = api_request("DELETE", f"/posts/{post_id}")
                        if del_resp is not None:
                            if del_resp.status_code == 200:
                                st.session_state.confirm_delete_id = None
                                st.session_state.flash_success = "Post deleted."
                                st.rerun()
                            else:
                                st.error(extract_error_message(del_resp))
                    if st.button("Cancel", key=f"cancel_del_{post_id}", width="stretch"):
                        st.session_state.confirm_delete_id = None
                        st.rerun()
                else:
                    if st.button("Delete", key=f"del_{post_id}", width="stretch"):
                        st.session_state.confirm_delete_id = post_id
                        st.rerun()

        url = post.get("url") or ""
        parsed_url = urlparse(url)
        has_valid_url = parsed_url.scheme in ("http", "https") and bool(parsed_url.netloc)
        if has_valid_url:
            try:
                if media_kind == "video":
                    st.video(url)
                elif media_kind == "audio":
                    st.audio(url)
                else:
                    st.image(url, width="stretch")
            except Exception as exc:
                st.warning(f"Could not load media preview ({exc}).")
        elif url:
            st.info(f"Media preview unavailable (`{url}` is not a valid URL).")

        if post.get("caption"):
            st.write(post["caption"])

        if has_valid_url:
            st.caption(f"[{post.get('file_name') or 'Open file'}]({url})")


def render_feed_tab(posts: list[dict[str, Any]]) -> None:
    col_search, col_owner, col_kind = st.columns([2, 1, 1])
    search_query = col_search.text_input("Search", placeholder="Caption, filename, or email", label_visibility="collapsed")
    owner_filter = col_owner.selectbox("Owner", ["All posts", "My posts"], label_visibility="collapsed")
    kind_filter = col_kind.selectbox("Type", ["All types", "Images", "Videos", "Audio"], label_visibility="collapsed")

    filtered = posts
    if owner_filter == "My posts":
        filtered = [p for p in filtered if p.get("is_owner")]

    kind_map = {"Images": "image", "Videos": "video", "Audio": "audio"}
    if kind_filter in kind_map:
        target_kind = kind_map[kind_filter]
        filtered = [p for p in filtered if infer_media_kind(p) == target_kind]

    if search_query.strip():
        q = search_query.strip().lower()
        filtered = [
            p
            for p in filtered
            if q in (p.get("caption") or "").lower()
            or q in (p.get("file_name") or "").lower()
            or q in (p.get("email") or "").lower()
        ]

    if not filtered:
        st.info("No posts match your current filters. Upload one in the Upload tab!")
        return

    for post in filtered:
        render_post_card(post)


def render_main_app() -> None:
    feed_resp = api_request("GET", "/feed")
    posts: list[dict[str, Any]] = []
    if feed_resp is not None:
        if feed_resp.status_code == 200:
            posts = feed_resp.json().get("posts", [])
        else:
            st.error(extract_error_message(feed_resp))

    render_sidebar(posts)

    st.title("📸 MediaShare")
    if st.session_state.flash_success:
        st.success(st.session_state.flash_success)
        st.session_state.flash_success = None
    if st.session_state.flash_error:
        st.error(st.session_state.flash_error)
        st.session_state.flash_error = None

    feed_tab, upload_tab = st.tabs([f"Feed ({len(posts)})", "Upload Post"])
    with feed_tab:
        render_feed_tab(posts)
    with upload_tab:
        render_upload_tab()


def main() -> None:
    init_state()
    if st.session_state.get("token"):
        if st.session_state.get("user") is None:
            st.session_state.user = fetch_current_user()
        render_main_app()
    else:
        render_auth_view()


if __name__ == "__main__":
    main()
