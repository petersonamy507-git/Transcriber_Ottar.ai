"""
FastAPI backend for Audio Transcription.
Runs main5.py in a subprocess; exposes start/stop/status/log APIs for the frontend.
Run: uvicorn backend:app --reload --host 0.0.0.0 --port 8000
"""
import os
import sys
import subprocess
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MAIN5_PATH = os.path.join(SCRIPT_DIR, "main5.py")

# Shared state (thread-safe via lock)
_log_lines: list[str] = []
_lock = threading.Lock()
_process_handle = None
_stop_requested = False
_running = False


def _reader_thread():
    """Read subprocess stdout and append to _log_lines."""
    global _process_handle, _running, _stop_requested
    if not _process_handle or _process_handle.stdout is None:
        return
    try:
        for line in iter(_process_handle.stdout.readline, ""):
            if _stop_requested:
                break
            if line:
                with _lock:
                    _log_lines.append(line.rstrip("\r\n"))
    finally:
        _running = False
        _process_handle = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    # Shutdown: stop subprocess if running
    global _stop_requested, _process_handle
    _stop_requested = True
    if _process_handle is not None and _process_handle.poll() is None:
        try:
            _process_handle.terminate()
            _process_handle.wait(timeout=5)
        except Exception:
            try:
                _process_handle.kill()
            except Exception:
                pass


app = FastAPI(
    title="Audio Transcription API",
    description="Start/stop main5.py processing and stream log output.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class StartResponse(BaseModel):
    ok: bool
    message: str


class StopResponse(BaseModel):
    ok: bool
    message: str


class StatusResponse(BaseModel):
    running: bool
    log_line_count: int


class LogResponse(BaseModel):
    text: str
    line_count: int


@app.post("/api/start", response_model=StartResponse)
def api_start():
    """Start the processing loop (main in a subprocess). Idempotent if already running."""
    global _process_handle, _running, _stop_requested, _log_lines
    with _lock:
        if _running and _process_handle is not None and _process_handle.poll() is None:
            return StartResponse(ok=True, message="Already running")
        _log_lines.clear()
        _stop_requested = False
    if not os.path.exists(MAIN5_PATH):
        with _lock:
            _log_lines.append(f"[API] Error: main5.py not found at {MAIN5_PATH}")
        return StartResponse(ok=False, message="main5.py not found")
    try:
        proc = subprocess.Popen(
            [sys.executable, "-u", MAIN5_PATH],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            cwd=SCRIPT_DIR,
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
        with _lock:
            _process_handle = proc
            _running = True
            _log_lines.append("Loading.....")
        t = threading.Thread(target=_reader_thread, daemon=True)
        t.start()
        return StartResponse(ok=True, message="Started")
    except Exception as e:
        with _lock:
            _log_lines.append(f"Failed to start: {e}")
        return StartResponse(ok=False, message=str(e))


@app.post("/api/stop", response_model=StopResponse)
def api_stop():
    """Request stop: terminates the main subprocess."""
    global _stop_requested, _process_handle
    _stop_requested = True
    if _process_handle is not None and _process_handle.poll() is None:
        try:
            _process_handle.terminate()
            _process_handle.wait(timeout=10)
        except Exception:
            try:
                _process_handle.kill()
            except Exception:
                pass
    return StopResponse(ok=True, message="Stop requested")


@app.get("/api/status", response_model=StatusResponse)
def api_status():
    """Return whether the processor is running and current log line count."""
    with _lock:
        n = len(_log_lines)
    return StatusResponse(running=_running, log_line_count=n)


@app.get("/api/log", response_model=LogResponse)
def api_log():
    """Return full log output (all lines joined)."""
    with _lock:
        text = "\n".join(_log_lines)
        n = len(_log_lines)
    return LogResponse(text=text, line_count=n)


@app.get("/api/health")
def api_health():
    """Health check."""
    return {"status": "ok"}
