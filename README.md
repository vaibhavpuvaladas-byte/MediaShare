# MediaShare

A full-stack media-sharing application built with **FastAPI**, **SQLAlchemy (async + SQLite)**, **ImageKit**, and **Streamlit**. Users can register and sign in with JWT authentication, upload images, videos, and audio files to ImageKit, browse and filter the community feed, and delete their own posts.

## Features

- **JWT Authentication & User Management** (`fastapi-users`): Sign up, sign in, password reset/verification routes, and protected endpoints.
- **Cloud Media Uploads (`ImageKit`)**: Streams uploaded files through FastAPI to ImageKit CDN and stores lightweight post metadata and URLs in SQLite (`test.db`).
- **Media Feed & Filtering**: Displays posts newest-first with author emails, timestamps, ownership badges, search, owner filter (`All posts` / `My posts`), and media-type filtering (`Images`, `Videos`, `Audio`).
- **Owner-Only Deletion**: Enforces `403 Forbidden` on the backend for non-owners and uses a two-step confirmation flow in the Streamlit UI.
- **Auto-Connected Streamlit UI**: Includes live media previews before upload, clear backend error handling, and automatic local FastAPI startup when targeting `127.0.0.1` / `localhost`.

## Tech Stack

- **Backend:** FastAPI, Uvicorn, FastAPI Users
- **Database:** SQLite (`test.db`) via Async SQLAlchemy + `aiosqlite`
- **Media Storage:** ImageKit (`imagekitio`)
- **Frontend:** Streamlit, Requests
- **Runtime:** Python 3.13+

## Project Structure

```text
Project1/
├── app/
│   ├── __init__.py
│   ├── app.py          # FastAPI app, lifespan startup, auth routers, /upload, /feed, /posts/{post_id}
│   ├── db.py           # Async SQLAlchemy engine, User & Post models, table creation/migration
│   ├── imagekit.py     # ImageKit client configured from .env
│   ├── schemas.py      # Pydantic schemas for users and posts
│   └── users.py        # FastAPI Users manager and JWT authentication backend
├── main.py             # Uvicorn entry point for the FastAPI server (port 8000)
├── frontend.py         # Streamlit web interface (port 8501)
├── pyproject.toml      # Project metadata and backend dependencies
└── .env                # Environment variables (not committed)
```

## Environment Variables

Create a `.env` file in the project root with your ImageKit credentials (and an optional JWT secret):

```env
imagekit_private_key=your_imagekit_private_key
imagekit_public_key=your_imagekit_public_key
imagekit_url_endpoint=https://ik.imagekit.io/your_imagekit_id
SECRET=your_32_plus_char_jwt_secret
```

Optional frontend environment variable:
- `API_BASE_URL` — Backend URL used by `frontend.py` (defaults to `http://127.0.0.1:8000`).

## Running Locally

### 1. Activate or use the virtual environment

If using `uv` to sync backend dependencies:

```powershell
uv sync
```

*(Note: `frontend.py` also requires `streamlit` and `requests`, which are already installed in `.venv`.)*

### 2. Start the FastAPI backend

```powershell
.\.venv\Scripts\python.exe main.py
```

- API server: `http://localhost:8000`
- Interactive Swagger docs: `http://localhost:8000/docs`

### 3. Start the Streamlit frontend

In a second terminal:

```powershell
.\.venv\Scripts\streamlit.exe run frontend.py
```

- Web UI: `http://localhost:8501`
- If the backend is not already running locally on port `8000`, `frontend.py` will attempt to launch `uvicorn app.app:app` automatically on the first request.

## API Overview

| Method | Endpoint | Auth Required | Description |
| --- | --- | --- | --- |
| `POST` | `/auth/register` | No | Register a new user (`email`, `password`) |
| `POST` | `/auth/jwt/login` | No | Obtain a Bearer JWT (`username`, `password` form data) |
| `GET` | `/users/me` | Yes | Get the currently signed-in user profile |
| `POST` | `/upload` | Yes | Upload a media file (`file`) + optional `caption` |
| `GET` | `/feed` | Yes | List all posts newest-first with `is_owner` and author `email` |
| `DELETE` | `/posts/{post_id}` | Yes | Delete a post owned by the current user |
