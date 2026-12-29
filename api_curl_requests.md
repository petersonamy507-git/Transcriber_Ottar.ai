# Audio Transcription API: cURL Reference

Everything needed to build the frontend, in this one file: all 20 endpoints with cURL, payloads, responses and errors (sections 1 to 11a), then connection setup, TypeScript types, a ready-made API client, polling logic, a screen-by-screen build guide, the audio player with word highlighting, and a checklist (sections 12 to 17).

---

## Setup

| Item | Value |
|---|---|
| Base URL | `http://127.0.0.1:8000` (from another machine: `http://<backend-IP>:8000`) |
| Interactive docs | `http://127.0.0.1:8000/docs` |
| Login | Optional. It is on only when the server has `API_PASSWORD` set |
| CORS | All origins, methods and headers are allowed |
| Real-time updates | No WebSocket or SSE. Use polling |

The examples use **Bash** syntax (macOS, Linux, Git Bash). Set these once:

```bash
BASE_URL="http://127.0.0.1:8000"
TOKEN="paste-token-here"
```

**Windows:** in PowerShell, type `curl.exe` instead of `curl`, replace `$BASE_URL` and `$TOKEN` with the real values, and write each command on one line. For login, use Git Bash or `/docs`, because Windows PowerShell can break the quotes in JSON.

**Token:** the examples include the `Authorization` header. If login is off, you can leave it out.

---

## All Endpoints

| # | Method | Endpoint | Purpose | Token |
|---|---|---|---|---|
| 1 | GET | `/api/health` | Check the server | No |
| 2 | POST | `/api/login` | Log in | No |
| 3 | GET | `/api/files` | List files | Yes |
| 4 | POST | `/api/files` | Upload audio | Yes |
| 5 | POST | `/api/files/{name}/retry` | Retry a failed file | Yes |
| 6 | POST | `/api/start` | Start processing | Yes |
| 7 | POST | `/api/stop` | Stop processing | Yes |
| 8 | GET | `/api/status` | Status and progress | Yes |
| 9 | GET | `/api/log` | Log output | Yes |
| 10 | GET | `/api/transcripts/{name}` | Get a transcript | Yes |
| 11 | GET | `/api/transcripts/{name}/download` | Download a transcript | Yes |
| 12 | GET | `/api/files/{name}/audio` | Play the audio | Yes (header, or `?access_token=`) |
| 13 | POST | `/api/uploads` | Start a chunked upload (large files) | Yes |
| 14 | PUT | `/api/uploads/{id}?offset=N` | Send one piece | Yes |
| 15 | GET | `/api/uploads/{id}` | How much has arrived | Yes |
| 16 | POST | `/api/uploads/{id}/complete` | Finish the upload | Yes |
| 17 | DELETE | `/api/uploads/{id}` | Cancel the upload | Yes |
| 18 | POST | `/api/files/{name}/process` | Process this file now (or next) and stop what is running | Yes |
| 19 | DELETE | `/api/files/{name}` | Delete a file for good (audio and transcript) | Yes |
| 20 | GET | `/api/overview` | Status + files (+ new log lines) in one request: poll this one | Yes |

**Errors for every protected endpoint (3 to 19), when login is on:**

`401 Unauthorized` (token missing, invalid or expired):

```json
{ "detail": "Not authenticated" }
```

On this error, delete the token and show the login screen.

---

## 1. Health Check

```bash
curl "$BASE_URL/api/health"
```

**Request payload:** none

**200 OK**

```json
{ "status": "ok", "auth_required": true }
```

| Field | Type | Meaning |
|---|---|---|
| `status` | string | `ok` when the server is up |
| `auth_required` | boolean | `true`: show the login screen. `false`: no token needed |

---

## 2. Login

```bash
curl -X POST "$BASE_URL/api/login" \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "your-password"}'
```

**Request payload**

| Field | Type | Required |
|---|---|---|
| `username` | string | Yes (default account: `admin`) |
| `password` | string | Yes |

**200 OK**

```json
{
  "token": "<token string>",
  "token_type": "bearer",
  "expires_in": 43200
}
```

`expires_in` is in seconds (12 hours by default). Send the token as `Authorization: Bearer <token>`.

| Status | Response |
|---|---|
| 400 | `{"detail": "Login is not enabled on this server"}` |
| 401 | `{"detail": "Invalid username or password"}` (delayed about 1 second) |
| 422 | A field is missing or has the wrong type. `detail` is an array |

Tokens stop working when the backend restarts. There is no logout endpoint: delete the token in the frontend.

---

## 3. List Files

```bash
curl "$BASE_URL/api/files" \
  -H "Authorization: Bearer $TOKEN"
```

**Request payload:** none

**200 OK**

```json
{
  "files": [
    {
      "name": "call_01",
      "filename": "call_01.mp3",
      "status": "queued",
      "size_bytes": 1483488,
      "modified_at": "2026-01-15T09:30:00+00:00",
      "has_transcript": false,
      "can_retry": false,
      "has_audio": true
    },
    {
      "name": "call_02",
      "filename": null,
      "status": "completed",
      "size_bytes": null,
      "modified_at": "2026-01-14T16:05:12+00:00",
      "has_transcript": true,
      "can_retry": false,
      "has_audio": false
    },
    {
      "name": "call_03",
      "filename": "call_03.mp3",
      "status": "failed",
      "size_bytes": 2030112,
      "modified_at": "2026-01-15T10:02:41+00:00",
      "has_transcript": true,
      "can_retry": true,
      "has_audio": true
    }
  ],
  "total": 3
}
```

| Field | Type | Meaning |
|---|---|---|
| `name` | string | File name without extension. Use it in retry and transcript URLs |
| `filename` | string or null | Audio file name. `null` when there is no audio |
| `status` | string | `queued`, `processing`, `completed` or `failed` |
| `size_bytes` | integer or null | Audio size |
| `modified_at` | string | UTC time of the transcript or error report; otherwise of the audio |
| `has_transcript` | boolean | Enable View and Download |
| `can_retry` | boolean | Show the Retry button |
| `has_audio` | boolean | `true`: the audio can be played (endpoint 12). Included in every list, upload and retry response |

Sorted by name. No pagination or filtering. With no files: `{"files": [], "total": 0}`.

---

## 4. Upload Audio

```bash
curl -X POST "$BASE_URL/api/files" \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@/path/to/call_01.mp3"
```

**Request payload:** `multipart/form-data`

| Form field | Type | Required |
|---|---|---|
| `file` | file | Yes |

**Rules**

- One file per request.
- Types: `.mp3` `.wav` `.m4a` `.flac` `.ogg` `.aac` `.wma` `.mp4` `.m4v`
- Name: letters, numbers, spaces and `- _ . ( )`, up to 150 characters before the extension. It can't start with a dot.
- The name must be unique, ignoring extension and capital letters.
- Maximum size: 500 MB by default.
- In browser code, send `FormData` and do **not** set `Content-Type` yourself.
- **Processing starts by itself.** After an upload (and after Retry) the backend starts the processor if it is not running, so the file does not sit in `queued` waiting for a Start press. The only exception: the user pressed **Stop** earlier. Then `status.paused` is `true` and uploads wait until Start (or Process, endpoint 18) is pressed. Show "Processing is stopped. Press Start" when `paused` is `true` and files are queued.
- A file waits in `queued` until the AI models are loaded (about 1 to 2 minutes the first time) and any file before it is finished. Show the stage from `/api/status` next to it, so the user sees that something is happening.

**201 Created**

```json
{
  "ok": true,
  "message": "Uploaded",
  "file": {
    "name": "call_01",
    "filename": "call_01.mp3",
    "status": "queued",
    "size_bytes": 1483488,
    "modified_at": "2026-01-15T09:30:00+00:00",
    "has_transcript": false,
    "can_retry": false,
    "has_audio": true
  }
}
```

| Status | Response |
|---|---|
| 400 | `{"detail": "File is empty"}` |
| 400 | `{"detail": "Invalid file name. Use letters, numbers, spaces, - _ . ( )"}` |
| 409 | `{"detail": "A file named 'call_01' already exists. Rename the file and try again"}` |
| 413 | `{"detail": "File is too large"}` |
| 415 | `{"detail": "Unsupported file type. Allowed: .mp3, .wav, .m4a, .flac, .ogg, .aac, .wma, .mp4, .m4v"}` |
| 422 | The `file` field is missing. `detail` is an array |
| 503 | `{"detail": "The server is busy with other uploads. Try again in a moment"}`. The server runs at most 4 uploads at once and waits up to 30 seconds for a free place. Wait the time in the `Retry-After` header and send again |
| 507 | `{"detail": "Not enough free disk space on the server"}` or `{"detail": "Could not save the file. The disk may be full"}` |

**Large files:** use the chunked upload (section 4a) for files over about 50 MB, or on a slow connection, a tunnel or a proxy. Behind a VS Code or Microsoft dev tunnel, a single request of about 30 MB or more is rejected with `413` (and no JSON body), so always use the chunked upload there. One long request can be cut by the network, and then the whole file must be sent again.

---

## 4a. Chunked Upload (large files)

The file is cut into pieces (the server suggests 1 MB in `chunk_size`). Each piece is a separate short request. A piece that fails is sent again; the pieces already sent are kept, so nothing starts from zero. The file joins the queue only after `complete`.

**1. Start** (`POST /api/uploads`)

```bash
curl -X POST "$BASE_URL/api/uploads"   -H "Authorization: Bearer $TOKEN"   -H "Content-Type: application/json"   -d '{"filename": "call_01.mp3", "size": 1483488}'
```

**201 Created**

```json
{
  "upload_id": "5e9886f5e7d44171987285f36ab79b89",
  "filename": "call_01.mp3",
  "size": 1483488,
  "received": 0,
  "chunk_size": 1048576
}
```

`size` is the total size in bytes. `chunk_size` is the piece size to send (1 MB by default, set by the server with `UPLOAD_CHUNK_MB`). **Always use this value, never a fixed size.** Some proxies and dev tunnels hold a whole piece before passing it on, so a big piece on a slow link times out before the server sees a single byte (the upload then shows `received: 0` for ever). The name and size are checked now, so a taken name or a too large file fails at once and not after hours.

**2. Send each piece** (`PUT /api/uploads/{id}?offset=N`), raw bytes in the body

```bash
curl -X PUT "$BASE_URL/api/uploads/5e9886f5e7d44171987285f36ab79b89?offset=0"   -H "Authorization: Bearer $TOKEN"   -H "Content-Type: application/octet-stream"   --data-binary @piece_0.bin
```

`offset` must equal `received` from the last answer. **200 OK** returns the same JSON as Start, with the new `received`.

**3. Finish** (`POST /api/uploads/{id}/complete`)

```bash
curl -X POST "$BASE_URL/api/uploads/5e9886f5e7d44171987285f36ab79b89/complete"   -H "Authorization: Bearer $TOKEN"
```

**200 OK:** same body as a normal upload (`{"ok": true, "message": "Uploaded", "file": {...}}`). Do not call it before `received` equals `size`.

**Other calls:** `GET /api/uploads/{id}` returns the JSON above (use it to continue after a page reload or a failure). `DELETE /api/uploads/{id}` cancels and removes the partial file; it returns `{"ok": true, "message": "Upload cancelled"}`.

| Status | Meaning |
|---|---|
| 400 | `File is empty`, an invalid name, or `Upload interrupted. Send this piece again` |
| 404 | `Upload not found or expired. Start it again` (unfinished uploads expire after 24 hours, and a backend restart removes them) |
| 408 | `No data received for a while. Send this piece again`: the piece stalled on the link for 15 s and the server dropped it. Send the same piece again. |
| 409 | `Wrong offset. The server has N bytes; send from there` (read `received` and continue from it), `Another piece of this upload is in progress` (a retry first waits up to 20 s for a stalled piece to be dropped; if it still comes, wait a few seconds and retry), a taken name, or `Not all data has arrived` on complete |
| 413 | `File is too large`, or a piece over 16 MB, or more bytes than the declared size |
| 415 | Unsupported file type |
| 503 | Too many uploads in progress. Wait for `Retry-After` seconds |
| 507 | Disk full or not enough free space |

Send one piece at a time per upload. Different files can upload at the same time.

**Stalls:** through a dev tunnel or a bad connection, about one request in three never gets an answer. In a test, the same 462 KB piece hung for 90 seconds, then went through in 5 seconds on the next try. So give each piece a **30 second timeout** and send it again (the code below does this). A long timeout makes the upload look stuck.

**Client code** (add to `api` in section 14; it needs `request` and `authHeaders`, and also works with a progress callback):

```ts
export interface UploadSession {
  upload_id: string; filename: string; size: number; received: number; chunk_size: number
}

async function uploadLarge(
  file: File,
  onProgress?: (sent: number, total: number) => void,
): Promise<UploadResponse> {
  let session = await request<UploadSession>('/api/uploads', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ filename: file.name, size: file.size }),
  })
  const base = `/api/uploads/${session.upload_id}`
  let failures = 0
  while (session.received < file.size) {
    const piece = file.slice(session.received, session.received + session.chunk_size)
    try {
      session = await request<UploadSession>(
        `${base}?offset=${session.received}`,
        { method: 'PUT', headers: { 'Content-Type': 'application/octet-stream' }, body: piece },
        30000, // short: a stalled request must be cut and sent again, not waited for
      )
      failures = 0
      onProgress?.(session.received, file.size)
    } catch (e) {
      // Network error, timeout, 400 or 409: ask the server where it is, then continue.
      // On a bad link (tunnel, VPN) about one request in three stalls: retry many times.
      if (++failures > 20) throw e
      await new Promise((r) => setTimeout(r, Math.min(1000 * failures, 5000)))
      try {
        session = await request<UploadSession>(base, undefined, 15000)
      } catch (err) {
        // 404: the server forgot this upload (restart, cancelled, 24 h passed). Start again.
        if (err instanceof ApiError && err.status === 404) return uploadLarge(file, onProgress)
        /* anything else: try the piece again */
      }
    }
  }
  return request<UploadResponse>(`${base}/complete`, { method: 'POST' })
}
```

In `api`, add `uploadLarge`. For small files keep using `api.upload`.

---

## 5. Retry a Failed File

```bash
curl -X POST "$BASE_URL/api/files/call_03/retry" \
  -H "Authorization: Bearer $TOKEN"
```

**Request payload:** none. **Path:** `name` from the file list (URL-encoded).

**200 OK**

```json
{
  "ok": true,
  "message": "Queued for retry",
  "file": {
    "name": "call_03",
    "filename": "call_03.mp3",
    "status": "queued",
    "size_bytes": 2030112,
    "modified_at": "2026-01-15T10:00:00+00:00",
    "has_transcript": false,
    "can_retry": false,
    "has_audio": true
  }
}
```

| Status | Response |
|---|---|
| 404 | `{"detail": "No failed file with this name"}` |
| 409 | `{"detail": "The audio is gone. Upload it again"}` |

Retry processes the whole file again. The old error report is removed. If processing isn't running, call Start.

---

## 6. Start Processing

```bash
curl -X POST "$BASE_URL/api/start" \
  -H "Authorization: Bearer $TOKEN"
```

**Request payload:** none

**200 OK**

```json
{ "ok": true, "message": "Started" }
```

Other `200` responses:

```json
{ "ok": true, "message": "Already running" }
```

```json
{ "ok": false, "message": "main5.py not found" }
```

On any other startup failure, `ok` is `false` and `message` has the error. **Always check `ok`**, not only the HTTP status.

- Processes all queued files, one at a time.
- You rarely need this button: uploading a file starts processing by itself. Start is needed only after the user pressed Stop (`paused` is `true`), or after `notice` says processing keeps stopping.
- A new run clears the old log.
- `Started` doesn't mean ready: the AI models still need to load.
- Disable the button while the request is in progress.

---

## 7. Stop Processing

```bash
curl -X POST "$BASE_URL/api/stop" \
  -H "Authorization: Bearer $TOKEN"
```

**Request payload:** none

**200 OK** (also when nothing was running)

```json
{ "ok": true, "message": "Stop requested" }
```

It can take 10 seconds or more, so use a timeout of at least 15 seconds. Poll status until `running` is `false`. A file stopped partway stays queued.

Stop also **pauses** processing: `status.paused` becomes `true`, and new uploads stay queued until the user presses Start (or Process on a file, endpoint 18). To stop one file and run another, use endpoint 18 instead of Stop.

---

## 7a. Process This File Now (endpoint 18)

Use it for a **Process now** button on a queued or failed file. It stops what is running and starts the chosen file. The stopped file stays queued and is picked up again later.

```bash
curl -X POST "$BASE_URL/api/files/call_05/process" \
  -H "Authorization: Bearer $TOKEN"

# or: run it right after the current file, do not interrupt
curl -X POST "$BASE_URL/api/files/call_05/process?now=false" \
  -H "Authorization: Bearer $TOKEN"
```

**Request payload:** none. **Path:** `name` from the file list (URL-encoded).

| Query | Default | Meaning |
|---|---|---|
| `now` | `true` | `true`: stop the running file and start this one. `false`: this file is next after the running one |

**200 OK**

```json
{ "ok": true, "message": "Processing this file now" }
```

`message` is one of: `"Started"` (nothing was running), `"Processing this file now"` (another file was stopped), `"This file will be processed next"` (`now=false`), `"Already processing this file"`.

| Status | Response |
|---|---|
| 404 | `{"detail": "No waiting file with this name"}` |
| 409 | `{"detail": "This file is already processed"}` |

- A **failed** file is queued again first, then processed (no need to call Retry).
- It clears `paused`, so it also works after the user pressed Stop.
- Stopping and starting takes 10 to 30 seconds (the AI models load again). Use a timeout of at least 60 seconds, disable the button, and keep polling status.
- The stopped file loses its progress and starts from the beginning when its turn comes.
- Show the button for `queued` files (and `failed` files with `can_retry`), and for `queued` files **while another file is `processing`**. It is not needed when nothing else is running, because queued files start by themselves.

---

## 7b. Delete a File (endpoint 19)

Deletes the audio, the transcript and the failure report of one file. This cannot be undone. **Ask the user to confirm first.**

```bash
curl -X DELETE "$BASE_URL/api/files/call_05" \
  -H "Authorization: Bearer $TOKEN"
```

**Request payload:** none. **Path:** `name` from the file list (URL-encoded).

**200 OK**

```json
{ "ok": true, "message": "Deleted" }
```

| Status | Response |
|---|---|
| 404 | `{"detail": "File not found"}` (already deleted, or never existed) |
| 409 | `{"detail": "The file is in use. Try again in a moment"}` |

- Works for every status: `queued`, `processing`, `completed` and `failed`.
- If the file is being processed right now, the processing is stopped first (this can take up to 30 seconds), the file is deleted, and the backend carries on with the next waiting file. Use a timeout of at least 60 seconds.
- After success, remove the row at once and refresh the list. Close the transcript viewer or audio player if it shows this file.
- The name can be uploaded again afterwards.

---

## 8. Status and Progress

```bash
curl "$BASE_URL/api/status" \
  -H "Authorization: Bearer $TOKEN"
```

**Request payload:** none

**200 OK (processing)**

```json
{
  "running": true,
  "log_line_count": 42,
  "stage": "transcribing",
  "current_file": "call_01.mp3",
  "chunk_current": 2,
  "chunk_total": 6,
  "notice": null,
  "paused": false
}
```

**200 OK (not running)**

```json
{
  "running": false,
  "log_line_count": 0,
  "stage": "idle",
  "current_file": null,
  "chunk_current": null,
  "chunk_total": null,
  "notice": null,
  "paused": false
}
```

After a run, `log_line_count` keeps that run's line count.

**`notice`** is `null` normally. It holds a message when the processor stopped by itself, for example `"Processing stopped unexpectedly (exit code 1)"`. The backend then starts it again on its own, up to 3 times within 10 minutes. After that it gives up and `notice` says `"Processing keeps stopping. Check the log, then press Start."` and `running` is `false`. Show `notice` in a banner. It is cleared when processing starts again.

**`paused`** is `true` after the user pressed Stop, until Start or Process is pressed. While paused, uploads are not processed. Show "Processing is stopped" with a Start button. It is `false` after a restart of the server, and processing then starts by itself if files are waiting.

| `stage` | Suggested label |
|---|---|
| `idle` | Waiting (or stopped, when `running` is `false`) |
| `loading` | Loading AI models |
| `preparing` | Preparing file |
| `transcribing` | Converting speech to text |
| `aligning` | Adding timestamps |
| `formatting` | Formatting conversation |
| `summarizing` | Summarizing |
| `saving` | Saving |

- Poll about every 1.5 seconds while running.
- Chunk numbers restart between `transcribing` and `formatting`, so show progress per stage.
- While `transcribing`, the chunk number moves in steps (for example 8, 16, 24 of 59), because several chunks are transcribed together. Do not expect every number. Use `chunk_current / chunk_total` for the bar and do not treat a pause between steps as stuck.
- Speed depends on the machine: with a GPU a 24 minute call takes a few minutes; on a CPU-only server it can take much longer. Do not show a "taking too long" error because of time alone. Show an error only when `running` turns `false` unexpectedly or `notice` is set.
- Short stages may be missed between polls.
- `running` stays `true` while waiting for new files. To know whether a file finished, check the file list.

---

## 9. Log

```bash
curl "$BASE_URL/api/log" \
  -H "Authorization: Bearer $TOKEN"
```

**Request payload:** none

**200 OK**

```json
{
  "text": "Loading.....\nLoading AI Model...\nAI Model loaded successfully!",
  "line_count": 3
}
```

Before the first run: `{"text": "", "line_count": 0}`

- Without parameters it returns the **newest 5000 lines** (older lines are dropped on the server to save memory). `line_count` counts every line since the run started, so it keeps growing.
- **Only the news:** `GET /api/log?since=<line_count you got last>&epoch=<epoch you got last>` returns just the new lines. Look at `reset` in the answer: `false` = append `text` to what you show (if `text` is empty there is nothing new); `true` = replace everything with `text` (first call, a new run started, or you were away so long that lines were dropped). Always store the `line_count` and `epoch` of the latest answer.
- Fetch it only when `log_line_count` changes.
- Show it as plain text (`white-space: pre-wrap`).

---

## 9a. Overview: status + files + log in ONE request (endpoint 20)

Polling three endpoints means three requests every cycle. On a slow link each one can stall. This returns all three together.

```bash
curl "$BASE_URL/api/overview"                          -H "Authorization: Bearer $TOKEN"   # status + files
curl "$BASE_URL/api/overview?log_since=120&log_epoch=1" -H "Authorization: Bearer $TOKEN"   # + the new log lines
```

**200 OK**

```json
{
  "status": { "running": true, "paused": false, "stage": "transcribing", "current_file": "call_01.mp3", "chunk_current": 16, "chunk_total": 59, "log_line_count": 124, "notice": null },
  "files":  { "files": [ { "name": "call_01", "status": "processing", "...": "same as GET /api/files" } ], "total": 1 },
  "log":    { "text": "line 121\nline 122", "line_count": 124, "reset": false, "epoch": 1 }
}
```

- `log` is `null` unless you send `log_since` (use `log_since=0` the first time). `log_epoch` is optional but recommended.
- `status` and `files` are exactly what `/api/status` and `/api/files` return.
- **Poll only this one endpoint** (every 2 s while running, every 5 s otherwise). Keep `/api/status` and `/api/files` for one-off refreshes.

---

## 10. Get a Transcript

```bash
curl "$BASE_URL/api/transcripts/call_02" \
  -H "Authorization: Bearer $TOKEN"
```

For a name with spaces, such as `my call (1)`:

```bash
curl "$BASE_URL/api/transcripts/my%20call%20%281%29" \
  -H "Authorization: Bearer $TOKEN"
```

In JavaScript, use `encodeURIComponent(name)`. Names are case-sensitive.

**Request payload:** none

**200 OK**

```json
{
  "name": "call_02",
  "status": "completed",
  "duration_seconds": 142.35,
  "word_count": 3,
  "transcript": "Hello refund please.",
  "words": [
    { "word": "Hello", "time": 0.1 },
    { "word": "refund", "time": 0.5 },
    { "word": "please.", "time": 0.9 }
  ],
  "conversation": "Person 1: Hello\nPerson 2: Refund please",
  "summary": "A refund request.",
  "chunk_summaries": ["A refund request."],
  "keywords": [{ "keyword": "refund", "count": 1 }],
  "error": null
}
```

**200 OK (failed file):** same fields, with `status` set to `failed` and the reason in `error`:

```json
{
  "status": "failed",
  "error": "Error processing call_03.mp3: AI step failed: <reason>"
}
```

(Only the two fields that matter are shown.)

| Field | Type | Suggested UI |
|---|---|---|
| `duration_seconds` | number or null | Header |
| `word_count` | integer or null | Header |
| `transcript` | string (can be empty) | Transcript tab |
| `words` | `{word, time}[]` | Timestamps. `time` is in seconds and may be an estimate |
| `conversation` | string or null | Conversation tab (may contain Markdown) |
| `summary` | string or null | Summary tab |
| `chunk_summaries` | string[] | Section summaries |
| `keywords` | `{keyword, count}[]` | Keyword chips or table |
| `error` | string or null | Error banner |

| Status | Response |
|---|---|
| 404 | `{"detail": "Transcript not found"}` |

**Handle empty values**, even when `status` is `completed`: some older transcripts have no summary or conversation. Older transcripts can also have approximate keyword counts or error text in these fields. Display text safely, never as raw HTML.

---

## 11. Download a Transcript

```bash
curl -f -o call_02.txt "$BASE_URL/api/transcripts/call_02/download" \
  -H "Authorization: Bearer $TOKEN"
```

`-f` stops cURL from saving an error response as the file.

**Request payload:** none

**200 OK:** a `text/plain` file sent as an attachment. It is the full processing report, not JSON.

| Status | Response |
|---|---|
| 404 | `{"detail": "Transcript not found"}` |

A normal browser link can't send the token. Use `fetch`:

```js
const res = await fetch(
  `${BASE_URL}/api/transcripts/${encodeURIComponent(name)}/download`,
  { headers: token ? { Authorization: `Bearer ${token}` } : {} },
)
if (!res.ok) throw new Error(`Download failed (${res.status})`)
const url = URL.createObjectURL(await res.blob())
const a = document.createElement('a')
a.href = url
a.download = `${name}.txt`
a.click()
URL.revokeObjectURL(url)
```

---

## 11a. Play the Audio (endpoint 12)

```bash
curl -f -o call_01.mp3 "$BASE_URL/api/files/call_01/audio" \
  -H "Authorization: Bearer $TOKEN"
```

**Request payload:** none. **Path:** `name` from the file list (URL-encoded).

**200 OK:** the audio file itself (`audio/mpeg`, `audio/wav` and so on), not JSON. **206 Partial Content** when the request has a `Range` header. The server supports ranges, so seeking works in an `<audio>` tag without downloading the whole file.

| Status | Response |
|---|---|
| 401 | `{"detail": "Not authenticated"}` (login on, token missing or wrong) |
| 404 | `{"detail": "Audio not found"}` |

**Which files have audio:** only files where `has_audio` is `true`. That means files that are waiting, processing or failed, and files processed **after this feature was added** (the processor now moves finished audio to the `voices_done` folder instead of deleting it). Older transcripts such as `audio` to `audio24` have **no audio**: the audio was deleted when they were processed. Show a disabled player or "Audio not available" for them, and still show their words.

**Using it in a page:** an `<audio>` tag can't send an `Authorization` header, so when login is on, put the token in the URL:

```ts
const src = `${BASE_URL}/api/files/${encodeURIComponent(name)}/audio` +
  (token ? `?access_token=${encodeURIComponent(token)}` : '')
// <audio controls src={src} preload="metadata" />
```

The `?access_token=` form works **only** on this endpoint. The token ends up in the URL, so use HTTPS when the backend is reachable from outside your network.

---

## Common Errors

| Status | Meaning |
|---|---|
| 404 `{"detail": "Not Found"}` | Wrong URL |
| 405 `{"detail": "Method Not Allowed"}` | Wrong HTTP method |
| 422 | Invalid input. `detail` is an array, not a string |
| 500 | Server error. The body is plain text, not JSON |
| No response | Backend not running, wrong address or port, or timeout |

---

## Suggested Screens

| Screen | APIs used |
|---|---|
| Startup | 1 |
| Login (only if `auth_required`) | 2 |
| Dashboard: Start, Stop and progress | 6, 7, 8 |
| File list with upload and retry | 3, 4, 5 |
| Transcript viewer with download, audio player and word highlighting | 10, 11, 12 |
| Log console | 8, 9 |

**Typical flow:** health → login → list files → upload → start → poll status (every 1.5 s) and files (every 5 s) → view transcript when `has_transcript` is `true`. Don't send a new poll until the previous one has finished.

**All users share one processing run.** Anyone logged in can start or stop it.

**Not available:** delete or rename, search, pagination, editing transcripts, multiple accounts and roles.

---

## 12. Connecting the Frontend to the Backend

> **Slow or lossy connection** (dev tunnel, mobile data, far server): big JSON answers are gzip-compressed by the server (the browser does this on its own, no code needed): the file list is about 7 times smaller and a transcript about 4 times. Keep requests few: one polling request at a time, status every 3 s and files every 10 s when the last request took over 2 seconds, and never start a new poll while the previous one is still waiting. Large uploads must use the chunked upload (section 4a).
>
> **Timeouts:** the backend answers in milliseconds, so a "request timed out" almost always comes from the network in between, most often a VS Code / Microsoft dev tunnel (2 to 4 seconds per request and some requests lost). Test against `localhost` or the real server. In the client, retry `GET` requests once after a timeout, and give `DELETE .../files/{name}` and `POST .../process` a timeout of at least 60 seconds.

**What the backend is:** a FastAPI app (`backend.py`). It runs `main5.py`, which transcribes the audio in `voices/` and writes results to `DocFiles/`. The frontend only calls the APIs above. It never reads those folders.

**Start the backend** (from the project folder):

```bash
.venv/Scripts/python.exe -m uvicorn backend:app --port 8000
# to reach it from another computer, add:  --host 0.0.0.0
```

**Do not use `--reload` while processing or testing.** It restarts the backend whenever any `.py` file changes, and that stops the running processor. Use it only while editing code.

**Timeouts:** AI calls wait 90 seconds for an answer and try again up to 4 times (waits of 5, 10 and 20 seconds) for timeouts, dropped connections, rate limits and server errors. A wrong key is not retried. Change with `OPENAI_TIMEOUT` and `OPENAI_RETRIES` in `.env`.

Use any free port. On this machine, ports 8000 and 5173 may be used by another project, so the current setup runs the backend on **8001** and the frontend on **5174**.

**Server settings** (in the `.env` file next to `backend.py`; never put them in the frontend):

| Variable | Meaning | Default |
|---|---|---|
| `OPENAI_API_KEY` | Key for summaries and conversation | none (required for AI steps) |
| `API_PASSWORD` | Turns login on when set | unset (login off) |
| `API_USERNAME` | Login user name | `admin` |
| `API_TOKEN_HOURS` | Token lifetime in hours | `12` |
| `MAX_UPLOAD_MB` | Upload size limit | `500` |

**Two ways to connect from the frontend:**

1. **Vite dev proxy (recommended for development).** The frontend calls relative URLs such as `/api/status`, and Vite forwards them to the backend. No CORS problems. In `vite.config.ts`:

   ```ts
   export default defineConfig({
     plugins: [react()],
     server: {
       port: 5173,
       proxy: {
         '/api': {
           target: process.env.BACKEND_URL ?? 'http://127.0.0.1:8000',
           changeOrigin: true,
         },
       },
     },
   })
   ```

   Start it with: `BACKEND_URL=http://127.0.0.1:8001 npx vite --port 5174` (PowerShell: `$env:BACKEND_URL="http://127.0.0.1:8001"; npx vite --port 5174`). In this case use `const BASE_URL = ''` in the client below.

2. **Direct calls.** Set `BASE_URL` to the full backend address, for example `http://192.168.1.20:8000`. CORS allows all origins, so this works from any frontend address. In production, put this in an environment variable (`VITE_API_URL`).

**Production:** run `npm run build`, serve the `dist/` folder with any web server, and either route `/api` to the backend or use `VITE_API_URL`. Use HTTPS before exposing the backend to the internet, because the token and password are sent in plain text over HTTP.

---

## 13. TypeScript Types

Copy these as they are. They match the responses in sections 1 to 11a.

```ts
export interface HealthResponse { status: string; auth_required: boolean }
export interface LoginResponse { token: string; token_type: string; expires_in: number }
export interface ActionResponse { ok: boolean; message: string }

export type Stage =
  | 'idle' | 'loading' | 'preparing' | 'transcribing'
  | 'aligning' | 'formatting' | 'summarizing' | 'saving'

export interface StatusResponse {
  running: boolean
  log_line_count: number
  stage: Stage
  current_file: string | null
  chunk_current: number | null
  chunk_total: number | null
  notice: string | null      // set when processing stopped by itself
  paused: boolean            // user pressed Stop: uploads wait until Start
}

export interface LogResponse { text: string; line_count: number }

export type FileStatus = 'queued' | 'processing' | 'completed' | 'failed'

export interface FileInfo {
  name: string
  filename: string | null
  status: FileStatus
  size_bytes: number | null
  modified_at: string        // ISO 8601, UTC
  has_transcript: boolean
  can_retry: boolean
  has_audio: boolean         // true: audio can be played
}

export interface FileListResponse { files: FileInfo[]; total: number }
export interface UploadResponse { ok: boolean; message: string; file: FileInfo }

export interface TranscriptResponse {
  name: string
  status: 'completed' | 'failed'
  duration_seconds: number | null
  word_count: number | null
  transcript: string
  words: { word: string; time: number }[]
  conversation: string | null
  summary: string | null
  chunk_summaries: string[]
  keywords: { keyword: string; count: number }[]
  error: string | null
}
```

---

## 14. API Client (all 19 endpoints)

Save as `src/api/backend.ts`. It handles the token, timeouts, error messages and downloads.

```ts
// import the types from section 13

const BASE_URL = import.meta.env.VITE_API_URL ?? '' // '' = use the Vite proxy
let token: string | null = null
let onUnauthorized: (() => void) | null = null

export function setToken(value: string | null) { token = value }
export function setUnauthorizedHandler(fn: () => void) { onUnauthorized = fn }

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

function authHeaders(init: RequestInit): Headers {
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  return headers
}

async function toError(res: Response): Promise<ApiError> {
  const body = await res.json().catch(() => null)
  const message = typeof body?.detail === 'string'
    ? body.detail
    : `Request failed (${res.status})`
  return new ApiError(res.status, message)
}

async function request<T>(
  path: string,
  init: RequestInit = {},
  timeoutMs: number | null = 20000,   // null = no timeout (uploads)
): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE_URL}${path}`, {
      ...init,
      headers: authHeaders(init),
      signal: timeoutMs === null ? undefined : AbortSignal.timeout(timeoutMs),
    })
  } catch {
    throw new ApiError(0, 'Cannot reach the server')
  }
  if (!res.ok) {
    // 401 on /api/login means a wrong password, not an expired token
    if (res.status === 401 && path !== '/api/login') {
      token = null
      onUnauthorized?.()
    }
    throw await toError(res)
  }
  return res.json() as Promise<T>
}

const enc = encodeURIComponent

export const api = {
  health: () => request<HealthResponse>('/api/health'),

  login: async (username: string, password: string) => {
    const r = await request<LoginResponse>('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    })
    token = r.token
    return r
  },

  files: () => request<FileListResponse>('/api/files'),

  // Do not set Content-Type: the browser adds the multipart boundary.
  upload: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<UploadResponse>('/api/files', { method: 'POST', body: form }, null)
  },

  retry: (name: string) =>
    request<UploadResponse>(`/api/files/${enc(name)}/retry`, { method: 'POST' }),

  // Process this file now (stops the running one) or, with now=false, next.
  // Stopping and loading the models again is slow, so allow 90 s.
  process: (name: string, now = true) =>
    request<ActionResponse>(
      `/api/files/${enc(name)}/process?now=${now}`, { method: 'POST' }, 90000),

  // Deletes audio + transcript for good. Ask the user first.
  // A running file is stopped first, which can take a while.
  deleteFile: (name: string) =>
    request<ActionResponse>(`/api/files/${enc(name)}`, { method: 'DELETE' }, 90000),

  start: () => request<ActionResponse>('/api/start', { method: 'POST' }),
  stop: () => request<ActionResponse>('/api/stop', { method: 'POST' }, 30000),
  status: () => request<StatusResponse>('/api/status'),
  log: () => request<LogResponse>('/api/log'),

  transcript: (name: string) =>
    request<TranscriptResponse>(`/api/transcripts/${enc(name)}`),

  // For <audio src=...>. A tag can't send headers, so the token goes in the URL.
  audioUrl: (name: string) =>
    `${BASE_URL}/api/files/${enc(name)}/audio` +
    (token ? `?access_token=${enc(token)}` : ''),

  // A plain <a href> can't send the token, so download with fetch.
  downloadTranscript: async (name: string) => {
    const res = await fetch(`${BASE_URL}/api/transcripts/${enc(name)}/download`, {
      headers: authHeaders({}),
    })
    if (!res.ok) throw await toError(res)
    const url = URL.createObjectURL(await res.blob())
    const a = document.createElement('a')
    a.href = url
    a.download = `${name}.txt`
    a.click()
    URL.revokeObjectURL(url)
  },
}
```

**Important:** `start` and `stop` can return HTTP 200 with `ok: false` (for example `"main5.py not found"`). Always check `ok` and show `message`.

---

## 15. Polling and State Logic

There is no WebSocket. The page must poll. Keep this state:

```ts
const [needsLogin, setNeedsLogin] = useState(false)
const [status, setStatus] = useState<StatusResponse | null>(null)
const [files, setFiles] = useState<FileInfo[]>([])
const [logText, setLogText] = useState('')
const [error, setError] = useState<string | null>(null)
const [connected, setConnected] = useState(false)
```

**On load**

1. Call `api.health()`. If it fails, show "Cannot reach the server" and retry every 5 seconds.
2. If `auth_required` is `true`, show the login form. On success call `api.login()`; the token is stored in memory (also fine in `sessionStorage`; avoid `localStorage` for tokens).
3. Load `api.status()`, `api.files()` and `api.log()` once.

**Polling rules**

| What | How often | Notes |
|---|---|---|
| **`GET /api/overview?log_since=N&log_epoch=E`** (recommended) | every 2 s while `running`, every 5 s otherwise | One request replaces the three below. Use `reset` to append or replace the log. Also call it right after upload, retry, process, delete, start and stop |
| `api.status()` | every 1.5 s while `running`, every 5 s otherwise | Only if you do not use the overview |
| `api.files()` | every 5 s | Only if you do not use the overview |
| `api.log()` | only when `status.log_line_count` changes | Use `?since=&epoch=` to get only the new lines |

**Why this matters:** every request on a slow link (VPN, dev tunnel) takes seconds and some never answer. Three polls per second plus an upload means the upload piece waits in the same queue as the polls. Poll once per cycle, never in parallel, and pause polling while a piece is uploading if the link is slow.

- Use a self-scheduling `setTimeout`, not `setInterval`, so a new request never starts before the previous one ends.
- Stop all polling when the tab is hidden (`document.visibilityState`) and resume when it is visible again.
- Stop polling and show the login screen after a 401.

**Start and Stop**

- Disable the button from click until the response arrives.
- After Stop, keep polling status until `running` is `false`.
- If `running` turns `false` and the user didn't click Stop, show "Processing ended unexpectedly" with the log.

**Progress text** (from `status.stage`; use `current_file`, `chunk_current` and `chunk_total` for detail):

| `stage` | Label |
|---|---|
| `idle` | Waiting for files |
| `loading` | Loading AI models |
| `preparing` | Preparing file |
| `transcribing` | Converting speech to text (chunk X of Y) |
| `aligning` | Adding timestamps |
| `formatting` | Formatting conversation (chunk X of Y) |
| `summarizing` | Summarizing |
| `saving` | Saving |

**File status badges**

| `status` | Badge | Actions |
|---|---|---|
| `queued` | Waiting | Process now (when another file is processing), Delete |
| `processing` | Processing | Delete (stops it first) |
| `completed` | Done | View, Download, Play, Delete |
| `failed` | Failed | Retry (if `can_retry`), Process now, View error (if `has_transcript`), Delete |

---

## 16. Screens to Build

**1. Login** (only when `auth_required` is `true`)
- Fields: user name, password. Button: Log in.
- Show the `detail` text on 401 ("Invalid username or password"). Disable the button while waiting.

**2. Main page: header**
- Connection indicator (from the last successful poll).
- Start / Stop buttons (Start disabled while `running`, Stop disabled while not running). Show a "Stopped" banner while `paused` is `true`.
- Progress bar and stage label while `running`.

**3. File list**
- Table columns: name, file size (`size_bytes`, format as MB), time (`modified_at`, show in local time), status badge, actions.
- Upload: a button and a drag-and-drop area. Accept `.mp3,.wav,.m4a,.flac,.ogg,.aac,.wma,.mp4,.m4v`. Check the size and type in the browser first, then show the server's `detail` message on 400, 409, 413 and 415. Upload several files by sending one request per file.
- **Audio text rule:** `filename: null` and `has_audio: false` are normal for transcripts processed before audio was kept (the audio was deleted then). Do **not** show a warning like "Audio file no longer on the server" on every such row. Show nothing, or a light "No audio" label, and show a small speaker icon only when `has_audio` is `true`. Use `has_audio`, not `filename`, to decide.
- After a successful upload nothing else is needed: processing starts by itself. Only if `status.paused` is `true`, show "Processing is stopped. Press Start to process the queue."
- **Stop / play other:** the header Stop button stops the processor (and pauses the queue). On a `queued` or `failed` row, a **Process now** button calls `api.process(name)`: it stops the running file and starts this one. Show a spinner on that row until `status.current_file` equals this file.
- **Delete:** a trash button on every row. Show a confirm dialog ("Delete call_05 and its transcript? This cannot be undone."), then call `api.deleteFile(name)`, remove the row and refresh.
- Empty state: "No files yet. Upload audio to begin."

**4. Transcript viewer** (opens from View)
- Header: name, `duration_seconds` (format as m:ss), `word_count`, status.
- Failed: red banner with `error`, plus the partial transcript below it.
- Tabs: Summary, Conversation, Transcript, Keywords.
  - Summary: `summary` and the `chunk_summaries` list.
  - Conversation: `conversation`, lines like `Person 1: ...`, keep the line breaks.
  - Transcript: `transcript`. Optionally show `words` with timestamps.
  - Keywords: chips or table of `keyword` and `count`, sorted by count.
- A missing value (`null` or empty) shows "Not available".
- Download button (uses `api.downloadTranscript`).
- **Audio player with word-by-word highlighting** (see section 16a).

**5. Log console**
- A scrollable `<pre>` with `white-space: pre-wrap`, auto-scrolled to the bottom unless the user scrolled up.

**Security rule:** show all text from the API as plain text (React does this by default). Never use `dangerouslySetInnerHTML`.

---

## 16a. Audio Player with Word-by-Word Highlighting

**Data:** `GET /api/transcripts/{name}` gives `words`: `[{ "word": "Hello", "time": 0.1 }, ...]`. `time` is the second where the word **starts**. A word is "current" until the next word starts. Audio comes from endpoint 12.

**Rules**
- Show the player only when the file's `has_audio` is `true`. Otherwise show the words as plain text with "Audio not available".
- Find the current word with a binary search on `time`; don't loop over every word on each update.
- Update from `requestAnimationFrame` while playing (the `timeupdate` event fires only about 4 times a second, so highlighting would look jumpy).
- Clicking a word sets `audio.currentTime` to that word's `time`.
- Scroll the current word into view, but only when it is out of view and the user is not scrolling.
- Timestamps come from the alignment step and may be approximate on some files. Don't promise exact timing.
- If `words` is empty, show `transcript` as plain text.

**Component (React):**

```tsx
import { useEffect, useRef, useState } from 'react'
import { api } from '../api/backend'
import type { TranscriptResponse } from '../api/backend'

// Index of the last word that starts at or before `t`, or -1 before the first word.
function currentIndex(words: { time: number }[], t: number): number {
  let lo = 0, hi = words.length - 1, ans = -1
  while (lo <= hi) {
    const mid = (lo + hi) >> 1
    if (words[mid].time <= t) { ans = mid; lo = mid + 1 } else { hi = mid - 1 }
  }
  return ans
}

export function TranscriptPlayer(
  { name, hasAudio, data }: { name: string; hasAudio: boolean; data: TranscriptResponse },
) {
  const audioRef = useRef<HTMLAudioElement>(null)
  const wordRefs = useRef<(HTMLSpanElement | null)[]>([])
  const [active, setActive] = useState(-1)

  useEffect(() => {
    const audio = audioRef.current
    if (!audio) return
    let frame = 0
    const tick = () => {
      setActive(currentIndex(data.words, audio.currentTime))
      frame = requestAnimationFrame(tick)
    }
    const start = () => { cancelAnimationFrame(frame); frame = requestAnimationFrame(tick) }
    const stop = () => {
      cancelAnimationFrame(frame)
      setActive(currentIndex(data.words, audio.currentTime))
    }
    audio.addEventListener('play', start)
    audio.addEventListener('pause', stop)
    audio.addEventListener('ended', stop)
    audio.addEventListener('seeked', stop)
    return () => {
      cancelAnimationFrame(frame)
      audio.removeEventListener('play', start)
      audio.removeEventListener('pause', stop)
      audio.removeEventListener('ended', stop)
      audio.removeEventListener('seeked', stop)
    }
  }, [data.words])

  // keep the current word visible
  useEffect(() => {
    wordRefs.current[active]?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [active])

  if (data.words.length === 0) return <p>{data.transcript || 'Not available'}</p>

  return (
    <div>
      {hasAudio
        ? <audio ref={audioRef} controls preload="metadata" src={api.audioUrl(name)} style={{ width: '100%' }} />
        : <p>Audio not available</p>}
      <p className="words">
        {data.words.map((w, i) => (
          <span
            key={i}
            ref={(el) => { wordRefs.current[i] = el }}
            className={i === active ? 'word word-active' : 'word'}
            onClick={() => {
              if (audioRef.current) { audioRef.current.currentTime = w.time; void audioRef.current.play() }
            }}
          >
            {w.word}{' '}
          </span>
        ))}
      </p>
    </div>
  )
}
```

```css
.words { line-height: 1.9; max-height: 50vh; overflow-y: auto; }
.word { cursor: pointer; border-radius: 4px; padding: 1px 2px; }
.word:hover { background: #eef2ff; }
.word-active { background: #2563eb; color: #fff; }
```

**Usage:** `<TranscriptPlayer name={file.name} hasAudio={file.has_audio} data={transcript} />`. `data` is the response of `api.transcript(name)`. Export the types from section 13 so the `import type` line works.

**Test:** upload a short file, press Start, wait for `completed`, open it, press play. The highlight should follow the speech and clicking a word should jump to it. Files processed before this feature show "Audio not available".

---

## 17. Build Checklist

- [ ] `BASE_URL` from an environment variable or the Vite proxy
- [ ] Health check on load, with retry when the server is down
- [ ] Login screen only when `auth_required` is true; token in memory
- [ ] Any 401 outside login clears the token and shows login
- [ ] File list polling (5 s) and status polling (1.5 s while running)
- [ ] Log fetched only when `log_line_count` changes
- [ ] Upload with `FormData`, no manual `Content-Type`, no timeout, error messages shown
- [ ] Start and Stop check `ok`, and the buttons are disabled while the request runs
- [ ] Retry button only when `can_retry` is true
- [ ] Process-now button on queued/failed rows (`api.process`), with a spinner until `current_file` matches
- [ ] Delete button on every row with a confirm dialog (`api.deleteFile`), and the viewer/player closes if it shows that file
- [ ] "Stopped" banner when `status.paused` is true
- [ ] Large uploads use the chunked upload (required behind a dev tunnel or proxy)
- [ ] Transcript viewer handles `null` summary and conversation, and shows `error` for failed files
- [ ] Download uses `fetch` with the token, not a plain link
- [ ] Audio player uses `api.audioUrl(name)` and is shown only when `has_audio` is true
- [ ] Current word is highlighted while playing, and clicking a word jumps to it
- [ ] Works on a phone-width screen
- [ ] No `dangerouslySetInnerHTML`; API text is never treated as HTML

**Test it without the AI step:** upload a small file, press Start, and watch the status and log. If no `OPENAI_API_KEY` is set, the file ends as `failed` with the reason in `error`, which is a good test for the failed state and the Retry button.
