"""
File upload, file list and transcript endpoints.

Reads the same folders main5.py uses: voices/ (input), DocFiles/ (output) and
voices_failed/ (audio that failed, with a report named <name>.txt).

  MAX_UPLOAD_MB  default: 500
"""
import mimetypes
import os
import re
import shutil
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

import timings

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
VOICES_DIR = os.path.join(SCRIPT_DIR, "voices")
DOCFILES_DIR = os.path.join(SCRIPT_DIR, "DocFiles")
FAILED_DIR = os.path.join(SCRIPT_DIR, "voices_failed")
ARCHIVE_DIR = os.path.join(SCRIPT_DIR, "voices_done")  # audio kept after a successful run
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "500")) * 1024 * 1024

# Same list as main5.py
AUDIO_EXTENSIONS = (".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".wma", ".mp4", ".m4v")

_upload_lock = threading.Lock()

# Uploads wait for a free slot, so a few big uploads cannot use up every worker
# thread and leave /api/status and /api/files without an answer.
MAX_PARALLEL_UPLOADS = int(os.getenv("MAX_PARALLEL_UPLOADS", "4"))
_upload_slots = threading.BoundedSemaphore(MAX_PARALLEL_UPLOADS)
MIN_FREE_BYTES = 1024 * 1024 * 1024  # keep 1 GB free on the disk


def _nothing(*args, **kwargs):
    return None


@dataclass
class Hooks:
    """Things only backend.py can do (it owns the processor)."""
    queue_changed: Callable[[], None] = _nothing          # a file was added: start the processor
    stop_if_current: Callable[[str], bool] = lambda name: False  # stop it if it works on this file
    process_now: Callable[[str, bool], str] = lambda name, now: "Queued"  # run this file first


class FileInfo(BaseModel):
    name: str
    filename: str | None
    status: str  # queued | processing | completed | failed
    size_bytes: int | None
    modified_at: str
    has_transcript: bool
    can_retry: bool = False
    has_audio: bool = False  # true: GET /api/files/{name}/audio can play it
    # Times (null when unknown, e.g. a file processed before times were recorded).
    queued_at: str | None = None    # when it joined the queue
    started_at: str | None = None   # when processing began
    finished_at: str | None = None  # when it finished (completed or failed)
    wait_seconds: float | None = None     # time spent waiting in the queue (still counting while queued)
    process_seconds: float | None = None  # time spent processing (still counting while processing)
    total_seconds: float | None = None    # queued to finished: only when finished


class FileListResponse(BaseModel):
    files: list[FileInfo]
    total: int


class ActionResponse(BaseModel):
    ok: bool
    message: str


class UploadResponse(BaseModel):
    ok: bool
    message: str
    file: FileInfo


class Word(BaseModel):
    word: str
    time: float


class Keyword(BaseModel):
    keyword: str
    count: int


class TranscriptResponse(BaseModel):
    name: str
    status: str  # completed | failed
    duration_seconds: float | None
    word_count: int | None
    transcript: str
    words: list[Word]
    conversation: str | None
    summary: str | None
    chunk_summaries: list[str]
    keywords: list[Keyword]
    error: str | None


# ---------- helpers ----------

def _list_dir(folder: str, extensions: tuple[str, ...]) -> dict[str, str]:
    """Map name (filename without extension) -> full path."""
    if not os.path.isdir(folder):
        return {}
    result = {}
    for entry in os.listdir(folder):
        path = os.path.join(folder, entry)
        if entry.lower().endswith(extensions) and os.path.isfile(path):
            result[os.path.splitext(entry)[0]] = path
    return result


def _read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read().replace("\r\n", "\n")


def _find_error(text: str) -> str | None:
    match = re.search(r"^Error processing .+$", text, re.MULTILINE)
    return match.group(0).strip() if match else None


_error_cache: dict[str, tuple[tuple[int, int], bool]] = {}


def _doc_has_error(path: str) -> bool:
    """Does this report hold an error? The result is kept until the file changes,
    so listing files does not read every transcript again on each request."""
    stat = os.stat(path)
    key = (stat.st_mtime_ns, stat.st_size)
    cached = _error_cache.get(path)
    if cached and cached[0] == key:
        return cached[1]
    result = _find_error(_read_text(path)) is not None
    _error_cache[path] = (key, result)
    return result


def _iso_time(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat(timespec="seconds")


def _transcripts() -> dict[str, str]:
    """name -> text file. A finished transcript wins over a failure report."""
    return {**_list_dir(FAILED_DIR, (".txt",)), **_list_dir(DOCFILES_DIR, (".txt",))}


def _taken_names() -> set[str]:
    names = set(_list_dir(VOICES_DIR, AUDIO_EXTENSIONS))
    names |= set(_list_dir(FAILED_DIR, AUDIO_EXTENSIONS))
    names |= set(_list_dir(ARCHIVE_DIR, AUDIO_EXTENSIONS))
    return {n.lower() for n in names | set(_transcripts())}


def has_pending() -> bool:
    """Is there audio waiting to be processed? (same rule main5.py uses)"""
    waiting = set(_list_dir(VOICES_DIR, AUDIO_EXTENSIONS))
    return bool(waiting - set(_transcripts()))


def requeue_failed(name: str) -> str:
    """Put a failed file back in the queue. Returns the path of the audio."""
    with _upload_lock:
        report = _list_dir(FAILED_DIR, (".txt",)).get(name)
        if report is None or name in _list_dir(DOCFILES_DIR, (".txt",)):
            raise HTTPException(status_code=404, detail="No failed file with this name")
        audio = _list_dir(FAILED_DIR, AUDIO_EXTENSIONS).get(name)
        queued = _list_dir(VOICES_DIR, AUDIO_EXTENSIONS).get(name)
        if audio:
            os.makedirs(VOICES_DIR, exist_ok=True)
            queued = os.path.join(VOICES_DIR, os.path.basename(audio))
            os.replace(audio, queued)
        elif queued is None:
            raise HTTPException(status_code=409, detail="The audio is gone. Upload it again")
        # Remove the report last: main5.py skips the file while it exists
        os.remove(report)
        timings.mark_queued(name)  # a retry starts its times again
    return queued


def _times(name: str, status: str, mtime: float) -> dict:
    """Queued / processing / total times of a file, from the record kept by timings.py."""
    now = time.time()
    rec = timings.get(name)
    queued, started, finished = rec.get("queued"), rec.get("started"), rec.get("finished")
    if status == "queued":
        started = finished = None  # waiting (again): an earlier, interrupted start does not count
    elif status == "processing":
        finished = None
    elif finished is None:
        finished = mtime  # done before times were recorded: only the finish time is known
    if queued is None and status in ("queued", "processing"):
        queued = mtime  # put in the folder by hand: the file's own time is the best guess

    wait = process = total = None
    if queued is not None:
        if status == "queued":
            wait = now - queued
        elif started is not None:
            wait = max(0.0, started - queued)
    if started is not None:
        if status == "processing":
            process = now - started
        elif finished is not None:
            process = max(0.0, finished - started)
    if status in ("completed", "failed") and None not in (queued, started, finished):
        total = max(0.0, finished - queued)

    def iso(t):
        return _iso_time(t) if t is not None else None

    return dict(
        queued_at=iso(queued), started_at=iso(started), finished_at=iso(finished),
        wait_seconds=round(wait, 1) if wait is not None else None,
        process_seconds=round(process, 1) if process is not None else None,
        total_seconds=round(total, 1) if total is not None else None,
    )


def _file_info(name: str, current_file: str | None, folders: dict) -> FileInfo:
    queued_path = folders["voices"].get(name)
    failed_audio = folders["failed_audio"].get(name)
    report = folders["reports"].get(name)
    doc_path = folders["docs"].get(name)
    can_retry = False

    if queued_path and os.path.basename(queued_path) == current_file:
        status, audio_path, text_path = "processing", queued_path, doc_path
    elif doc_path:
        status = "failed" if _doc_has_error(doc_path) else "completed"
        audio_path, text_path = queued_path or folders.get("archive", {}).get(name), doc_path
    elif report:
        status, audio_path, text_path = "failed", failed_audio or queued_path, report
        can_retry = audio_path is not None
    else:
        status, audio_path, text_path = "queued", queued_path or failed_audio, None

    filename = os.path.basename(audio_path) if audio_path else None
    stat = os.stat(text_path or audio_path)
    times = _times(name, status, stat.st_mtime)
    return FileInfo(
        **times,
        can_retry=can_retry,
        name=name,
        filename=filename,
        status=status,
        size_bytes=os.path.getsize(audio_path) if audio_path else None,
        modified_at=_iso_time(stat.st_mtime),
        has_transcript=text_path is not None,
        has_audio=audio_path is not None,
    )


def list_files(current: str | None) -> FileListResponse:
    """All waiting, processing and processed files. `current` is the file being processed."""
    folders = {
        "voices": _list_dir(VOICES_DIR, AUDIO_EXTENSIONS),
        "failed_audio": _list_dir(FAILED_DIR, AUDIO_EXTENSIONS),
        "reports": _list_dir(FAILED_DIR, (".txt",)),
        "docs": _list_dir(DOCFILES_DIR, (".txt",)),
        "archive": _list_dir(ARCHIVE_DIR, AUDIO_EXTENSIONS),
    }
    files = []
    # Audio kept in voices_done only belongs to a file that has a transcript.
    # Without one it is not part of the queue, so it is not listed.
    names = set().union(*(v for k, v in folders.items() if k != "archive"))
    for name in sorted(names, key=str.lower):
        try:
            files.append(_file_info(name, current, folders))
        except (FileNotFoundError, TypeError):
            continue  # main5.py moved or deleted it while we were reading
    return FileListResponse(files=files, total=len(files))


def _find_audio(name: str) -> str | None:
    """Path of the audio for this name, wherever it is kept."""
    for folder in (VOICES_DIR, ARCHIVE_DIR, FAILED_DIR):
        path = _list_dir(folder, AUDIO_EXTENSIONS).get(name)
        if path:
            return path
    return None


def validate_filename(raw: str | None) -> tuple[str, str]:
    """Return (name, filename) for an uploaded file name, or raise a 4xx error."""
    filename = os.path.basename((raw or "").replace("\\", "/")).strip()
    name, extension = os.path.splitext(filename)
    if extension.lower() not in AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type. Allowed: {', '.join(AUDIO_EXTENSIONS)}",
        )
    name = name.strip()
    if not re.fullmatch(r"[\w\- ().]{1,150}", name) or name.startswith("."):
        raise HTTPException(
            status_code=400,
            detail="Invalid file name. Use letters, numbers, spaces, - _ . ( )",
        )
    return name, name + extension.lower()


def check_free_space(size: int) -> None:
    os.makedirs(VOICES_DIR, exist_ok=True)
    if shutil.disk_usage(VOICES_DIR).free < size + MIN_FREE_BYTES:
        raise HTTPException(status_code=507, detail="Not enough free disk space on the server")


def publish_upload(temp_path: str, name: str, filename: str, reserved: set[str] | None = None) -> None:
    """Move a finished upload into place, or raise 409 if the name is taken."""
    with _upload_lock:
        # main5.py matches by name without extension, and deletes audio
        # that already has a transcript.
        if name.lower() in _taken_names() | (reserved or set()):
            raise HTTPException(
                status_code=409,
                detail=f"A file named '{name}' already exists. Rename the file and try again",
            )
        os.rename(temp_path, os.path.join(VOICES_DIR, filename))
        timings.mark_queued(name)


def _get_transcript_path(name: str) -> str:
    # Only names that exist in the folder listing are accepted, so a request
    # cannot reach files outside DocFiles and voices_failed.
    path = _transcripts().get(name)
    if path is None:
        raise HTTPException(status_code=404, detail="Transcript not found")
    return path


def _section(text: str, pattern: str) -> str | None:
    match = re.search(pattern, text, re.MULTILINE | re.DOTALL)
    if not match:
        return None
    return match.group(1).strip() or None


def parse_transcript(name: str, text: str) -> TranscriptResponse:
    """Turn a text file written by main5.py into structured data."""
    rule = r"={50}\n"
    duration = re.search(r"^Duration: ([\d.]+) seconds", text, re.MULTILINE)
    timed = _section(text, r"^\[  Full Transcription  \]\n(.*?)\n\n\[  Word Count  \]") or ""
    # Whisper sometimes writes silence as a run of hundreds of dots. Shorten it.
    words = [
        Word(word=re.sub(r"\.{4,}", "…", w), time=float(t))
        for w, t in re.findall(r"(\S+) \(([\d.]+) sec\)", timed)
    ]
    transcript = " ".join(w.word for w in words) if words else timed

    chunk_summaries = [
        s.strip()
        for s in re.findall(
            r"^\[  Chunk \d+ Summary  \]\n(.*?)(?=\n\n\[  Chunk \d+ Summary  \]|\n\n={50}\n)",
            text,
            re.MULTILINE | re.DOTALL,
        )
    ]
    conversation = _section(
        text,
        r"^\[  Unified Conversation  \]\n" + rule
        + r"(.*?)(?=^={50}$|^\[  Keyword Counts  \]$)",
    )
    summary = _section(
        text, r"^\[  FINAL SUMMARY  \]\n" + rule + r"(.*?)^={50}$"
    )

    # main5.py lists some keywords twice with different capitals. Matching ignores
    # case, so those lines have the same count: keep one of them.
    keywords: dict[str, int] = {}
    block = _section(text, r"^\[  Keyword Counts  \]\n(.*?)(?=\n\n|\Z)") or ""
    for line in block.split("\n"):
        match = re.match(r"^(.+?)\s*: (\d+)$", line)
        if match:
            keywords[match.group(1).strip().lower()] = int(match.group(2))

    error = _find_error(text)
    return TranscriptResponse(
        name=name,
        status="failed" if error else "completed",
        duration_seconds=float(duration.group(1)) if duration else None,
        # Not the number in the file: main5.py also counts the timestamps as words.
        word_count=len(transcript.split()) if transcript else None,
        transcript=transcript,
        words=words,
        conversation=conversation,
        summary=summary,
        chunk_summaries=chunk_summaries,
        keywords=[Keyword(keyword=k, count=c) for k, c in keywords.items()],
        error=error,
    )


# ---------- endpoints ----------

def create_router(get_current_file: Callable[[], str | None], hooks: Hooks | None = None) -> APIRouter:
    hooks = hooks or Hooks()
    router = APIRouter()

    @router.get("/api/files", response_model=FileListResponse)
    def api_list_files():
        """List waiting, processing and processed files."""
        return list_files(get_current_file())

    @router.post("/api/files", response_model=UploadResponse, status_code=201)
    def api_upload_file(request: Request, file: UploadFile = File(...)):
        """Upload one audio file into the voices folder.
        For very large files, use the chunked upload (/api/uploads) instead."""
        name, filename = validate_filename(file.filename)
        # Refuse early when the announced size is too big or the disk is nearly full
        try:
            announced = int(request.headers.get("content-length", "0"))
        except ValueError:
            announced = 0
        if announced > MAX_UPLOAD_BYTES + 1024 * 1024:
            raise HTTPException(status_code=413, detail="File is too large")
        check_free_space(announced)

        if not _upload_slots.acquire(timeout=30):
            raise HTTPException(
                status_code=503,
                detail="The server is busy with other uploads. Try again in a moment",
                headers={"Retry-After": "10"},
            )
        os.makedirs(VOICES_DIR, exist_ok=True)
        # main5.py ignores .part files, so it never reads a half-uploaded file.
        temp_path = os.path.join(VOICES_DIR, f"{uuid.uuid4().hex}.part")
        try:
            size = 0
            with open(temp_path, "wb") as out:
                while chunk := file.file.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_UPLOAD_BYTES:
                        raise HTTPException(status_code=413, detail="File is too large")
                    out.write(chunk)
            if size == 0:
                raise HTTPException(status_code=400, detail="File is empty")

            publish_upload(temp_path, name, filename)
        except OSError:
            raise HTTPException(status_code=507, detail="Could not save the file. The disk may be full")
        finally:
            _upload_slots.release()
            if os.path.exists(temp_path):
                os.remove(temp_path)

        hooks.queue_changed()  # a waiting file must not sit there until someone presses Start
        return UploadResponse(
            ok=True,
            message="Uploaded",
            file=FileInfo(
                name=name,
                filename=filename,
                status="queued",
                size_bytes=size,
                modified_at=_iso_time(datetime.now().timestamp()),
                has_transcript=False,
                has_audio=True,
            ),
        )

    @router.post("/api/files/{name}/retry", response_model=UploadResponse)
    def api_retry_file(name: str):
        """Put a failed file back in the queue."""
        queued = requeue_failed(name)
        hooks.queue_changed()
        folders = {"voices": {name: queued}, "failed_audio": {}, "reports": {}, "docs": {}}
        return UploadResponse(ok=True, message="Queued for retry", file=_file_info(name, None, folders))

    @router.post("/api/files/{name}/process", response_model=ActionResponse)
    def api_process_file(name: str, now: bool = True):
        """Process this file first.
        now=true (default): stop what is running and start this file.
        now=false: this file is next, after the one that is running."""
        in_queue = _list_dir(VOICES_DIR, AUDIO_EXTENSIONS).get(name)
        if name in _list_dir(DOCFILES_DIR, (".txt",)):
            raise HTTPException(status_code=409, detail="This file is already processed")
        if name in _list_dir(FAILED_DIR, (".txt",)):
            requeue_failed(name)  # a failed file is queued again first
        elif in_queue is None:
            raise HTTPException(status_code=404, detail="No waiting file with this name")
        return ActionResponse(ok=True, message=hooks.process_now(name, now))

    @router.delete("/api/files/{name}", response_model=ActionResponse)
    def api_delete_file(name: str):
        """Delete a file for good: its audio and its transcript or failure report.
        If it is being processed right now, the processing is stopped first."""
        paths = [
            _list_dir(folder, exts).get(name)
            for folder, exts in (
                (VOICES_DIR, AUDIO_EXTENSIONS),
                (FAILED_DIR, AUDIO_EXTENSIONS),
                (ARCHIVE_DIR, AUDIO_EXTENSIONS),
                (DOCFILES_DIR, (".txt",)),
                (FAILED_DIR, (".txt",)),
            )
        ]
        paths = [p for p in paths if p]
        if not paths:
            raise HTTPException(status_code=404, detail="File not found")
        hooks.stop_if_current(name)  # waits until the processor has let go of the file
        with _upload_lock:
            for path in paths:
                try:
                    os.remove(path)
                except FileNotFoundError:
                    pass
                except OSError:
                    raise HTTPException(status_code=409, detail="The file is in use. Try again in a moment")
                _error_cache.pop(path, None)
        timings.forget(name)
        hooks.queue_changed()  # the processor goes on with the next waiting file
        return ActionResponse(ok=True, message="Deleted")

    @router.get("/api/transcripts/{name}", response_model=TranscriptResponse)
    def api_get_transcript(name: str):
        """Transcript, conversation, summaries and keyword counts."""
        return parse_transcript(name, _read_text(_get_transcript_path(name)))

    @router.get("/api/transcripts/{name}/download")
    def api_download_transcript(name: str):
        """Download the original .txt file."""
        return FileResponse(
            _get_transcript_path(name),
            media_type="text/plain; charset=utf-8",
            filename=f"{name}.txt",
        )

    return router


def create_audio_router() -> APIRouter:
    """Audio playback. Separate so it can also accept ?access_token=..."""
    router = APIRouter()

    @router.get("/api/files/{name}/audio")
    def api_get_audio(name: str):
        """Stream the audio file. Supports Range requests, so seeking works."""
        path = _find_audio(name)  # only names found in the folder listing
        if path is None:
            raise HTTPException(status_code=404, detail="Audio not found")
        media_type = mimetypes.guess_type(path)[0] or "application/octet-stream"
        return FileResponse(path, media_type=media_type, content_disposition_type="inline")

    return router
