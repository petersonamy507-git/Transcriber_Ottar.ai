"""
Chunked upload for large files.

One big request can fail on a slow or unstable connection, or be cut by a
proxy or tunnel that limits request time or size. This sends the file in
small pieces instead. A failed piece is sent again; the pieces already sent
are kept.

  POST   /api/uploads                  start: {"filename": "...", "size": 123}
  PUT    /api/uploads/{id}?offset=N    send the bytes that start at N (raw body)
  GET    /api/uploads/{id}             how much has arrived (to continue)
  POST   /api/uploads/{id}/complete    finish: the file joins the queue
  DELETE /api/uploads/{id}             cancel and remove the partial file
"""
import asyncio
import os
import threading
import time
import uuid
from datetime import datetime
from typing import Callable

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

import api_files
from api_files import (
    FileInfo,
    UploadResponse,
    VOICES_DIR,
    MAX_UPLOAD_BYTES,
    check_free_space,
    publish_upload,
    validate_filename,
    _iso_time,
)

# The size the client should send. A small piece finishes before a slow link or a proxy
# (dev tunnel) gives up; a failed piece costs little to send again. Set UPLOAD_CHUNK_MB to change.
CHUNK_SIZE = int(float(os.getenv("UPLOAD_CHUNK_MB", "1")) * 1024 * 1024)
MAX_CHUNK_BYTES = 16 * 1024 * 1024      # a bigger piece is refused
BODY_IDLE_SECONDS = float(os.getenv("UPLOAD_IDLE_SECONDS", "15"))  # no bytes for this long: piece is dropped
LOCK_WAIT_SECONDS = BODY_IDLE_SECONDS + 5  # a retry waits this long for a stalled piece to let go
SESSION_SECONDS = 24 * 3600             # an unfinished upload is removed after this
MAX_SESSIONS = int(os.getenv("MAX_UPLOAD_SESSIONS", "20"))


class _Session:
    def __init__(self, name: str, filename: str, size: int):
        self.id = uuid.uuid4().hex
        self.name = name
        self.filename = filename
        self.size = size
        self.received = 0
        self.path = os.path.join(VOICES_DIR, f"{self.id}.part")
        self.lock = threading.Lock()  # one piece at a time per upload
        self.touched = time.time()


_sessions: dict[str, _Session] = {}
_sessions_lock = threading.Lock()


class StartRequest(BaseModel):
    filename: str
    size: int  # total size in bytes


class UploadSession(BaseModel):
    upload_id: str
    filename: str
    size: int
    received: int
    chunk_size: int


def _view(s: _Session) -> UploadSession:
    return UploadSession(
        upload_id=s.id, filename=s.filename, size=s.size,
        received=s.received, chunk_size=CHUNK_SIZE,
    )


def _remove(s: _Session) -> None:
    _sessions.pop(s.id, None)
    try:
        os.remove(s.path)
    except OSError:
        pass


def _expire_old() -> None:
    """Drop unfinished uploads that nobody continued. Call while holding _sessions_lock."""
    now = time.time()
    for s in list(_sessions.values()):
        if now - s.touched > SESSION_SECONDS and not s.lock.locked():
            _remove(s)


def clean_stale_parts() -> None:
    """At startup: remove .part files left by a crash or restart."""
    if not os.path.isdir(VOICES_DIR):
        return
    for entry in os.listdir(VOICES_DIR):
        if entry.endswith(".part"):
            try:
                os.remove(os.path.join(VOICES_DIR, entry))
            except OSError:
                pass


def _get(upload_id: str) -> _Session:
    s = _sessions.get(upload_id)
    if s is None:
        raise HTTPException(status_code=404, detail="Upload not found or expired. Start it again")
    s.touched = time.time()
    return s


def create_router(on_queued: Callable[[], None] | None = None) -> APIRouter:
    router = APIRouter()

    @router.post("/api/uploads", response_model=UploadSession, status_code=201)
    def start_upload(body: StartRequest):
        """Start a chunked upload."""
        name, filename = validate_filename(body.filename)
        if body.size <= 0:
            raise HTTPException(status_code=400, detail="File is empty")
        if body.size > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="File is too large")
        check_free_space(body.size)
        with _sessions_lock:
            _expire_old()
            if len(_sessions) >= MAX_SESSIONS:
                raise HTTPException(
                    status_code=503,
                    detail="Too many uploads in progress. Try again later",
                    headers={"Retry-After": "30"},
                )
            if any(s.name.lower() == name.lower() for s in _sessions.values()):
                raise HTTPException(
                    status_code=409,
                    detail=f"A file named '{name}' is already being uploaded",
                )
            # Fail now, not after hours of uploading, if the name is taken
            with api_files._upload_lock:
                if name.lower() in api_files._taken_names():
                    raise HTTPException(
                        status_code=409,
                        detail=f"A file named '{name}' already exists. Rename the file and try again",
                    )
            os.makedirs(VOICES_DIR, exist_ok=True)
            session = _Session(name, filename, body.size)
            open(session.path, "wb").close()
            _sessions[session.id] = session
        return _view(session)

    @router.get("/api/uploads/{upload_id}", response_model=UploadSession)
    def upload_status(upload_id: str):
        """How many bytes have arrived. Use it to continue after a failure."""
        return _view(_get(upload_id))

    @router.put("/api/uploads/{upload_id}", response_model=UploadSession)
    async def upload_chunk(upload_id: str, request: Request, offset: int):
        """Send one piece. `offset` must be the number of bytes already received."""
        session = _get(upload_id)
        # A piece that stalled on a bad link still holds the lock until it times out below.
        # The retry waits for it instead of failing at once.
        deadline = time.time() + LOCK_WAIT_SECONDS
        while not session.lock.acquire(blocking=False):
            if time.time() > deadline:
                raise HTTPException(status_code=409, detail="Another piece of this upload is in progress")
            await asyncio.sleep(0.2)
        try:
            if offset != session.received:
                raise HTTPException(
                    status_code=409,
                    detail=f"Wrong offset. The server has {session.received} bytes; send from there",
                )
            try:
                announced = int(request.headers.get("content-length", "0"))
            except ValueError:
                announced = 0
            if announced > MAX_CHUNK_BYTES:
                raise HTTPException(status_code=413, detail="Piece is too large")

            written = 0
            try:
                f = await run_in_threadpool(open, session.path, "r+b")
                try:
                    await run_in_threadpool(f.seek, offset)
                    await run_in_threadpool(f.truncate)  # drop leftovers of a failed try
                    stream = request.stream().__aiter__()
                    while True:
                        try:
                            # No bytes for a while: the link is stuck. Give up on this piece,
                            # so the upload is free for the retry.
                            data = await asyncio.wait_for(stream.__anext__(), BODY_IDLE_SECONDS)
                        except StopAsyncIteration:
                            break
                        except asyncio.TimeoutError:
                            raise HTTPException(
                                status_code=408,
                                detail="No data received for a while. Send this piece again",
                            )
                        written += len(data)
                        if written > MAX_CHUNK_BYTES or offset + written > session.size:
                            raise HTTPException(status_code=413, detail="Piece is too large")
                        await run_in_threadpool(f.write, data)
                finally:
                    await run_in_threadpool(f.close)
            except HTTPException:
                raise
            except OSError:
                raise HTTPException(status_code=507, detail="Could not save the file. The disk may be full")
            except Exception:
                # The client disconnected half way: keep what was confirmed before
                raise HTTPException(status_code=400, detail="Upload interrupted. Send this piece again")
            session.received = offset + written
            session.touched = time.time()
            return _view(session)
        finally:
            session.lock.release()

    @router.post("/api/uploads/{upload_id}/complete", response_model=UploadResponse)
    def complete_upload(upload_id: str):
        """Finish the upload. The file is queued for processing."""
        session = _get(upload_id)
        with session.lock:
            if session.received != session.size:
                raise HTTPException(
                    status_code=409,
                    detail=f"Not all data has arrived ({session.received} of {session.size} bytes)",
                )
            try:
                publish_upload(session.path, session.name, session.filename)
            except HTTPException:
                raise
            _sessions.pop(session.id, None)
        if on_queued:
            on_queued()  # start the processor if it is not running
        return UploadResponse(
            ok=True,
            message="Uploaded",
            file=FileInfo(
                name=session.name,
                filename=session.filename,
                status="queued",
                size_bytes=session.size,
                modified_at=_iso_time(datetime.now().timestamp()),
                has_transcript=False,
                has_audio=True,
            ),
        )

    @router.delete("/api/uploads/{upload_id}")
    def cancel_upload(upload_id: str):
        """Cancel an upload and delete the partial file."""
        session = _get(upload_id)
        with session.lock:
            _remove(session)
        return {"ok": True, "message": "Upload cancelled"}

    return router
