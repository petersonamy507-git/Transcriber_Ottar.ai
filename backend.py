"""
FastAPI backend for Audio Transcription.
Runs main5.py in a subprocess; exposes APIs for the frontend:
start/stop/status/log, file upload and list, transcripts and optional login.
Run: uvicorn backend:app --reload --host 0.0.0.0 --port 8000
"""
import os
import re
import sys
import shutil
import subprocess
import tempfile
import threading
import time
from collections import deque
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from pydantic import BaseModel

from env_loader import load_env

load_env()  # before the imports below, which read their settings when imported

import api_auth
import api_files
import api_uploads
import timings

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MAIN5_PATH = os.path.join(SCRIPT_DIR, "main5.py")
PRIORITY_FILE = os.path.join(SCRIPT_DIR, "next_file.txt")  # name main5.py should process first
# Start processing by itself when a file is uploaded (and for files waiting at startup)
AUTO_START = os.getenv("AUTO_START", "1").lower() not in ("0", "false", "no")

# Uploads are first received into a temporary file. By default that is the system
# drive's temp folder, which a large upload can fill. Use a folder in the project.
UPLOAD_TMP = os.path.join(SCRIPT_DIR, "tmp_uploads")
shutil.rmtree(UPLOAD_TMP, ignore_errors=True)  # leftovers of a crash
os.makedirs(UPLOAD_TMP, exist_ok=True)
tempfile.tempdir = UPLOAD_TMP
api_uploads.clean_stale_parts()

# Shared state (thread-safe via lock)
# Only the newest lines are kept, so a long run cannot use up memory or make
# every /api/log answer huge. _log_total counts all lines ever written.
MAX_LOG_LINES = int(os.getenv("MAX_LOG_LINES", "5000"))
_log_lines: deque[str] = deque(maxlen=MAX_LOG_LINES)
_log_total = 0
_log_epoch = 0  # changes when the log is cleared (a fresh Start), so clients know to reload it
# If the processor dies by itself it is started again, at most this many times
# within RESTART_WINDOW seconds, waiting longer before each try.
MAX_AUTO_RESTARTS = int(os.getenv("MAX_AUTO_RESTARTS", "3"))
RESTART_WINDOW = 600
_restart_times: list[float] = []
_notice: str | None = None  # last problem, shown in /api/status
_lock = threading.Lock()
_start_lock = threading.Lock()  # only one start request at a time
_process_handle = None
_stop_requested = False
_paused = False  # the user pressed Stop: new uploads do not start the processor again
_running = False


def _add_log(text: str) -> None:
    """Append a log line. Call while holding _lock."""
    global _log_total
    _log_lines.append(text)
    _log_total += 1


def _idle_progress(stage: str = "idle") -> dict:
    return {"stage": stage, "current_file": None, "chunk_current": None, "chunk_total": None}


_progress = _idle_progress()


def _update_progress(line: str) -> None:
    """Work out progress from main5.py log lines. Call while holding _lock."""
    if line.startswith("Processing: "):
        _progress.update(_idle_progress("preparing"))
        _progress["current_file"] = line[len("Processing: "):].strip()
        timings.mark_started(os.path.splitext(_progress["current_file"])[0])
        return
    if line.startswith(
        ("[  Status  ]", "[  Failed  ]", "Output saved to:", "[  Error  ] Failed to process")
    ):
        # The file is done (or failed): note when. A "[  Status  ]" line is not about a file.
        if _progress["current_file"] and not line.startswith("[  Status  ]"):
            timings.mark_finished(os.path.splitext(_progress["current_file"])[0])
        _progress.update(_idle_progress())
        return
    if _progress["current_file"] is None:
        return
    chunk = re.match(r"(Transcribing|Processing) chunk (\d+)/(\d+)", line)
    if chunk:
        _progress["stage"] = "transcribing" if chunk.group(1) == "Transcribing" else "formatting"
        _progress["chunk_current"] = int(chunk.group(2))
        _progress["chunk_total"] = int(chunk.group(3))
        return
    for prefix, stage in (
        ("[  Alignment  ] Aligning", "aligning"),
        ("[  500-word Chunks  ]", "formatting"),
        ("[  Unified Conversation  ]", "summarizing"),
        ("Completed processing:", "saving"),
    ):
        if line.startswith(prefix):
            _progress.update(stage=stage, chunk_current=None, chunk_total=None)
            return


def _current_file() -> str | None:
    with _lock:
        return _progress["current_file"] if _running else None


def _stop_process(proc: subprocess.Popen) -> None:
    """Make sure a processor is really gone (a stuck one would hold the models in memory)."""
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
    except Exception:
        pass


def _reader_thread(proc: subprocess.Popen):
    """Read subprocess stdout and append to the log.

    The pipe must always be emptied: if nobody reads it, the processor blocks
    as soon as the pipe is full and looks frozen. So a problem with one line
    never stops the loop."""
    global _process_handle, _running, _notice
    try:
        for line in iter(proc.stdout.readline, ""):
            if proc is not _process_handle:
                break
            if _stop_requested:
                continue  # keep emptying the pipe until the process is gone
            if line:
                try:
                    with _lock:
                        text = line.rstrip("\r\n")
                        _add_log(text)
                        _update_progress(text.lstrip())
                except Exception:
                    pass
    except Exception:
        pass
    finally:
        _stop_process(proc)  # the output is finished, so the process is too
        code = proc.returncode
        restart = False
        with _lock:
            # An old reader must not reset the state of a newer run
            if proc is _process_handle:
                _progress.update(_idle_progress())
                _running = False
                _process_handle = None
                if not _stop_requested:
                    _add_log(f"[API] Processing stopped unexpectedly (exit code {code})")
                    _notice = f"Processing stopped unexpectedly (exit code {code})"
                    restart = True
        if restart:
            threading.Thread(target=_auto_restart, daemon=True).start()


def _auto_restart() -> None:
    """Start the processor again after it died by itself. Gives up after repeated failures."""
    global _notice
    now = time.time()
    with _lock:
        _restart_times[:] = [t for t in _restart_times if now - t < RESTART_WINDOW]
        attempt = len(_restart_times) + 1
        if attempt > MAX_AUTO_RESTARTS:
            _add_log("[API] Giving up: the processor keeps stopping. Fix the problem, then press Start.")
            _notice = "Processing keeps stopping. Check the log, then press Start."
            return
        _restart_times.append(now)
        _add_log(f"[API] Starting it again (attempt {attempt} of {MAX_AUTO_RESTARTS})...")
    time.sleep(5 * attempt)
    with _start_lock:
        if _stop_requested:
            return
        _start_process(clear_log=False)


def _wait_until_stopped(timeout: float = 30) -> None:
    """Wait until the reader thread has noticed that the processor is gone."""
    end = time.time() + timeout
    while time.time() < end:
        with _lock:
            if not _running:
                return
        time.sleep(0.1)


def _stop_and_wait() -> None:
    """Stop the processor and wait until it is gone (without marking it as paused)."""
    global _stop_requested
    _stop_requested = True
    proc = _process_handle  # the reader thread may clear the global meanwhile
    if proc is not None:
        _stop_process(proc)
    _wait_until_stopped()


def queue_changed() -> None:
    """A file was added or removed: make sure waiting files get processed.
    Does nothing while the user has stopped processing, or when nothing waits."""
    try:
        if _paused or not api_files.has_pending():
            return
        with _start_lock:
            _start_process()  # does nothing when it is already running
    except Exception as e:
        with _lock:
            _add_log(f"[API] Could not start processing: {e}")


def stop_if_current(name: str) -> bool:
    """Stop the processor if it is working on this file (used before deleting it)."""
    with _lock:
        current = _progress["current_file"] if _running else None
    if current and os.path.splitext(current)[0] == name:
        with _lock:
            _add_log(f"[API] Stopping, because {current} is being deleted")
        _stop_and_wait()
        return True
    return False


def process_now(name: str, now: bool) -> str:
    """Make this file the next one. With now=True a running job is stopped for it."""
    global _paused
    with open(PRIORITY_FILE, "w", encoding="utf-8") as f:
        f.write(name)
    _paused = False
    with _lock:
        running = _running
        current = _progress["current_file"] if running else None
    if running and current and os.path.splitext(current)[0] == name:
        return "Already processing this file"
    if running and not now:
        return "This file will be processed next"
    with _start_lock:
        if running:
            with _lock:
                _add_log(f"[API] Stopping {current or 'the current job'} to process {name} first")
            _stop_and_wait()
        _start_process()
    return "Processing this file now" if running else "Started"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Files that were waiting when the server stopped are processed again
    if AUTO_START:
        queue_changed()
    yield
    # Shutdown: stop subprocess if running
    global _stop_requested
    _stop_requested = True
    if _process_handle is not None:
        _stop_process(_process_handle)


app = FastAPI(
    title="Audio Transcription API",
    description="Control main5.py processing, upload audio and read transcripts.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

# Compress big JSON answers (transcripts, log, file list). On a slow or lossy link this
# makes them several times smaller. Audio is left alone: compressing would break seeking.
class _GZipExceptAudio:
    def __init__(self, app):
        self.plain = app
        self.gzip = GZipMiddleware(app, minimum_size=1024)

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "") if scope["type"] == "http" else ""
        target = self.plain if path.endswith("/audio") else self.gzip
        await target(scope, receive, send)


app.add_middleware(_GZipExceptAudio)

# Applied to every endpoint except /api/health and /api/login
PROTECTED = [Depends(api_auth.require_auth)]

_hooks = api_files.Hooks(
    queue_changed=queue_changed if AUTO_START else (lambda: None),
    stop_if_current=stop_if_current,
    process_now=process_now,
)
app.include_router(api_auth.router)
app.include_router(api_files.create_router(_current_file, _hooks), dependencies=PROTECTED)
app.include_router(
    api_uploads.create_router(queue_changed if AUTO_START else None), dependencies=PROTECTED
)
app.include_router(
    api_files.create_audio_router(),
    dependencies=[Depends(api_auth.require_auth_or_query)],
)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    """Any unexpected error becomes a JSON answer, so the frontend can show a message
    instead of failing on a plain-text page."""
    print(f"[API] Unexpected error on {request.method} {request.url.path}: {exc!r}", flush=True)
    return JSONResponse(status_code=500, content={"detail": "Server error. Try again"})


class StartResponse(BaseModel):
    ok: bool
    message: str


class StopResponse(BaseModel):
    ok: bool
    message: str


class StatusResponse(BaseModel):
    running: bool
    log_line_count: int
    stage: str
    current_file: str | None
    chunk_current: int | None
    chunk_total: int | None
    notice: str | None = None  # set when processing stopped by itself or keeps failing
    paused: bool = False  # the user pressed Stop: uploads wait until Start is pressed
    percent: int | None = None  # how much of the current file is done (0 to 99), null when idle


class LogResponse(BaseModel):
    text: str
    line_count: int
    # With ?since=N: reset=false means `text` holds only the lines after N, to be appended.
    # reset=true means `text` is the whole log and replaces what the client has.
    reset: bool = True
    epoch: int = 0  # pass it back as ?epoch=, so a cleared log is noticed


@app.post("/api/start", response_model=StartResponse, dependencies=PROTECTED)
def api_start():
    """Start the processing loop (main in a subprocess). Idempotent if already running."""
    global _paused
    _paused = False
    with _start_lock:
        return _start_process()


def _start_process(clear_log: bool = True) -> StartResponse:
    global _process_handle, _running, _stop_requested, _log_total, _log_epoch, _notice
    with _lock:
        if _running and _process_handle is not None and _process_handle.poll() is None:
            return StartResponse(ok=True, message="Already running")
        if clear_log:
            _log_lines.clear()
            _log_total = 0
            _log_epoch += 1
            _restart_times.clear()
        _notice = None
        _progress.update(_idle_progress("loading"))
        _stop_requested = False
    if not os.path.exists(MAIN5_PATH):
        with _lock:
            _progress.update(_idle_progress())
            _add_log(f"[API] Error: main5.py not found at {MAIN5_PATH}")
        return StartResponse(ok=False, message="main5.py not found")
    try:
        proc = subprocess.Popen(
            [sys.executable, "-u", MAIN5_PATH],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            cwd=SCRIPT_DIR,
            env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"},
            # Transcription uses all CPU cores. Lower priority keeps the API responsive.
            creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0),
        )
        with _lock:
            _process_handle = proc
            _running = True
            _add_log("Loading.....")
        t = threading.Thread(target=_reader_thread, args=(proc,), daemon=True)
        t.start()
        return StartResponse(ok=True, message="Started")
    except Exception as e:
        with _lock:
            _add_log(f"Failed to start: {e}")
            _progress.update(_idle_progress())
        return StartResponse(ok=False, message=str(e))


@app.post("/api/stop", response_model=StopResponse, dependencies=PROTECTED)
def api_stop():
    """Request stop: terminates the main subprocess."""
    global _stop_requested, _paused
    _paused = True  # uploads do not start it again; press Start (or Process on a file)
    _stop_requested = True
    proc = _process_handle  # the reader thread may clear the global meanwhile
    if proc is not None:
        _stop_process(proc)
    return StopResponse(ok=True, message="Stop requested")


# Share of the whole job that each stage covers (percent from, to). An estimate: the real
# split depends on the machine. Stages with chunk counts move smoothly inside their share.
_STAGE_SHARE = {
    "loading": (0, 5), "preparing": (5, 8), "transcribing": (8, 70), "aligning": (70, 78),
    "formatting": (78, 92), "summarizing": (92, 97), "saving": (97, 99),
}


def _percent(progress: dict) -> int | None:
    """How much of the current file is done, 0 to 99. None when nothing is being processed."""
    share = _STAGE_SHARE.get(progress["stage"])
    if share is None or progress["current_file"] is None:
        return None
    start, end = share
    cur, total = progress["chunk_current"], progress["chunk_total"]
    done = min(1.0, max(0.0, (cur - 1) / total)) if cur and total else 0.0  # chunk N is still running
    return int(start + (end - start) * done)


def _status() -> StatusResponse:
    with _lock:
        n = _log_total
        running = _running
        notice = _notice
        progress = dict(_progress) if running else _idle_progress()
    return StatusResponse(
        running=running, log_line_count=n, notice=notice, paused=_paused,
        percent=_percent(progress), **progress,
    )


def _log_view(since: int | None, epoch: int | None) -> LogResponse:
    """The whole log, or only the lines after `since` when the client has the rest."""
    with _lock:
        total, current_epoch, kept = _log_total, _log_epoch, len(_log_lines)
        first = total - kept  # number of the oldest line still held
        # Only the news can be sent when the client is on the same log and has not
        # missed lines that were already dropped.
        if since is not None and (epoch is None or epoch == current_epoch) and first <= since <= total:
            lines = list(_log_lines)[since - first:]
            return LogResponse(text="\n".join(lines), line_count=total, reset=False, epoch=current_epoch)
        return LogResponse(text="\n".join(_log_lines), line_count=total, reset=True, epoch=current_epoch)


@app.get("/api/status", response_model=StatusResponse, dependencies=PROTECTED)
def api_status():
    """Return whether the processor is running and current log line count."""
    return _status()


@app.get("/api/log", response_model=LogResponse, dependencies=PROTECTED)
def api_log(since: int | None = None, epoch: int | None = None):
    """Return the log (the newest MAX_LOG_LINES lines, joined).
    With ?since=<line_count you already have>&epoch=<epoch you got> only the new lines are sent."""
    return _log_view(since, epoch)


class OverviewResponse(BaseModel):
    status: StatusResponse
    files: api_files.FileListResponse
    log: LogResponse | None = None  # only when log_since is given


@app.get("/api/overview", response_model=OverviewResponse, dependencies=PROTECTED)
def api_overview(log_since: int | None = None, log_epoch: int | None = None):
    """Status, file list and (optionally) the new log lines in ONE request.
    Poll this instead of /api/status + /api/files + /api/log: three times fewer requests,
    which matters on a slow or lossy link (VPN, dev tunnel, mobile data)."""
    return OverviewResponse(
        status=_status(),
        files=api_files.list_files(_current_file()),
        log=_log_view(log_since, log_epoch) if log_since is not None else None,
    )


@app.get("/api/health")
def api_health():
    """Health check."""
    return {"status": "ok", "auth_required": api_auth.auth_enabled()}
