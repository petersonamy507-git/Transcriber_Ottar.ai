> **Old document.** The complete and current reference is **`api_curl_requests.md`** (19 endpoints: chunked upload, audio playback, process-now, delete, `paused` status, TypeScript types, API client). Build the frontend from that file. This handover only covers the first 11 endpoints.

# Audio Transcription API: Frontend Handover

This document describes the backend API you need to build the frontend.

With this API (FastAPI) the frontend can **log in**, **upload audio**, **list files**, **start and stop** processing, show **progress** and the **log**, and **view and download transcripts**.

---

## 1. General Information

| Item | Value |
|---|---|
| Base URL (local) | `http://127.0.0.1:8000` |
| Base URL (another machine on the network) | `http://<backend-machine-IP>:8000` |
| Authentication | Optional, set on the server. Bearer token when enabled |
| Response format | JSON (except transcript download) |
| Request bodies | JSON for login, `multipart/form-data` for upload, none elsewhere |
| CORS | All origins, methods and headers are allowed |
| Real-time updates | No WebSocket or SSE. Use polling |

> **Port:** `8000` is the default, but some local setups use `8080`. Confirm it with the backend owner and keep the base URL configurable (for example, in an environment variable).

**Run the backend:**

```bash
pip install fastapi "uvicorn[standard]" python-multipart
uvicorn backend:app --host 0.0.0.0 --port 8000
```

These packages run the API. Processing audio also needs the other project dependencies.

**Server settings** (set in the project's `.env` file or as environment variables, which take priority; restart the backend after a change):

| Variable | Default | Purpose |
|---|---|---|
| `API_PASSWORD` | not set | Setting it turns login **on** |
| `API_USERNAME` | `admin` | Login user name |
| `API_TOKEN_HOURS` | `12` | How long a token is valid |
| `MAX_UPLOAD_MB` | `500` | Largest accepted upload |

**Interactive docs** (while the backend is running): `/docs` (Swagger UI) and `/openapi.json`.

---

## 2. Endpoint Summary

| # | Method | Endpoint | Purpose | Token needed when login is on |
|---|---|---|---|---|
| 1 | `GET` | `/api/health` | Check the backend and whether login is on | No |
| 2 | `POST` | `/api/login` | Get a token | No |
| 3 | `POST` | `/api/start` | Start processing | Yes |
| 4 | `POST` | `/api/stop` | Stop processing | Yes |
| 5 | `GET` | `/api/status` | Running state and progress | Yes |
| 6 | `GET` | `/api/log` | Log output | Yes |
| 7 | `GET` | `/api/files` | List files | Yes |
| 8 | `POST` | `/api/files` | Upload an audio file | Yes |
| 9 | `GET` | `/api/transcripts/{name}` | Transcript, summary, keywords | Yes |
| 10 | `GET` | `/api/transcripts/{name}/download` | Download the `.txt` file | Yes |
| 11 | `POST` | `/api/files/{name}/retry` | Retry a failed file | Yes |

---

## 3. Authentication

### 3.1 Health Check

`GET /api/health`

```json
{
  "status": "ok",
  "auth_required": true
}
```

If `auth_required` is `false`, skip the login screen. No token is needed.

### 3.2 Login

`POST /api/login` with `Content-Type: application/json`

**Request payload:**

```json
{
  "username": "admin",
  "password": "your-password"
}
```

**Response `200 OK`:**

```json
{
  "token": "<token string>",
  "token_type": "bearer",
  "expires_in": 43200
}
```

`expires_in` is in seconds.

| Status | When | Body |
|---|---|---|
| `400` | Login is not enabled | `{"detail": "Login is not enabled on this server"}` |
| `401` | Wrong user name or password (the reply is delayed about 1 second) | `{"detail": "Invalid username or password"}` |
| `422` | A field is missing or has the wrong type | `{"detail": [ ... ]}` |

Send the token with every protected request:

```
Authorization: Bearer <token>
```

A missing, invalid or expired token returns `401` with `{"detail": "Not authenticated"}`. When that happens, delete the token and show the login screen.

- Tokens stop working when the backend restarts.
- There is no logout or refresh endpoint. To log out, delete the token in the frontend.
- There is one shared user account and no roles.

---

## 4. Processing

The backend runs **one shared process**. All users see the same status and log, and any user can start or stop it.

### 4.1 Start Processing

`POST /api/start` (no payload)

```json
{ "ok": true, "message": "Started" }
```

| `ok` | `message` | Meaning |
|---|---|---|
| `true` | `Started` | A new run was launched |
| `true` | `Already running` | Nothing changed |
| `false` | `main5.py not found` | The script is missing |
| `false` | error details | Any other startup failure |

- A startup failure still returns HTTP `200`. **Always check `ok`.**
- Starting a new run **clears the previous log**.
- `Started` means the process was launched, not that it is ready. Loading the AI models takes some time.
- Start requests that arrive together launch only one run. Still disable the Start button while the request is in progress.

### 4.2 Stop Processing

`POST /api/stop` (no payload)

```json
{ "ok": true, "message": "Stop requested" }
```

- The response is the same even if nothing was running.
- It can take **10 seconds or more**. Use a client timeout of at least 15 seconds.
- Keep polling status until `running` is `false`.
- A file stopped partway through gets no transcript and stays queued.

### 4.3 Status and Progress

`GET /api/status`

```json
{
  "running": true,
  "log_line_count": 42,
  "stage": "transcribing",
  "current_file": "call_01.mp3",
  "chunk_current": 2,
  "chunk_total": 6
}
```

| Field | Type | Description |
|---|---|---|
| `running` | boolean | `true` while the script is running |
| `log_line_count` | integer | Number of lines in the log |
| `stage` | string | See below |
| `current_file` | string or null | File being processed |
| `chunk_current` | integer or null | Current part |
| `chunk_total` | integer or null | Number of parts in this stage |

| `stage` | Meaning |
|---|---|
| `idle` | Not running, or waiting for files |
| `loading` | AI models are loading |
| `preparing` | Reading or converting the file |
| `transcribing` | Speech to text. Has chunk numbers |
| `aligning` | Adding word timestamps |
| `formatting` | AI is formatting the conversation. May have chunk numbers |
| `summarizing` | Creating the final output |
| `saving` | Saving the transcript |

- Chunk numbers **restart** between `transcribing` and `formatting`, and the two totals are different. Show progress per stage, not as one overall percentage. `chunk_current` is the part that has started, not the number finished.
- Progress is read from the script's log lines, so treat it as display information. Short stages may be missed between polls.
- The script runs **continuously** and checks for new files every 10 seconds. `running` stays `true` until Stop or a crash. There is **no "completed" run status**. Check each file's status with `GET /api/files`.

### 4.4 Log

`GET /api/log`

```json
{
  "text": "Loading.....\nLoading AI Model...\nAI Model loaded successfully!",
  "line_count": 3
}
```

- Every call returns the **whole log**. **Replace** the displayed text instead of appending.
- There is no pagination. To reduce traffic, fetch it only when `log_line_count` changes, and reset your saved count when a new run starts.
- The log is lost when the backend restarts. Before the first run, `text` is `""`.
- Show it as plain text (`white-space: pre-wrap`), never as raw HTML.

---

## 5. Files

### 5.1 List Files

`GET /api/files`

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
      "can_retry": false
    },
    {
      "name": "call_02",
      "filename": null,
      "status": "completed",
      "size_bytes": null,
      "modified_at": "2026-01-14T16:05:12+00:00",
      "has_transcript": true,
      "can_retry": false
    }
  ],
  "total": 2
}
```

| Field | Type | Description |
|---|---|---|
| `name` | string | File name without extension. Use it in transcript URLs |
| `filename` | string or null | Audio file name. `null` after the audio has been deleted |
| `status` | string | `queued`, `processing`, `completed` or `failed` |
| `size_bytes` | integer or null | Audio size. `null` when there is no audio |
| `modified_at` | string | UTC time (ISO 8601) of the transcript, or of the audio if there is no transcript |
| `has_transcript` | boolean | `true` if the transcript endpoints will work |
| `can_retry` | boolean | `true` if the retry endpoint can be used |

- The list is sorted by name. There is no pagination or filtering.
- The server **deletes audio only after successful processing**.
- If processing fails, including any OpenAI error, the status is `failed` and the audio is kept. It is not retried automatically. Show a **Retry** button when `can_retry` is `true`.
- Older failed files can have `can_retry: false` because their audio is already gone. Their name stays taken, so upload the audio under a new name.
- A failed file can still have a transcript. It shows the error and whatever was produced before the failure.
- Poll this while processing (every 5 seconds is enough), and refresh it after an upload.

### 5.2 Upload a File

`POST /api/files` with `Content-Type: multipart/form-data`

| Form field | Type | Required |
|---|---|---|
| `file` | file | Yes |

One file per request.

```ts
const form = new FormData()
form.append('file', selectedFile)

await fetch(`${BASE_URL}/api/files`, {
  method: 'POST',
  headers: { Authorization: `Bearer ${token}` }, // only when login is on
  body: form, // do NOT set Content-Type yourself
})
```

**Response `201 Created`:**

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
    "can_retry": false
  }
}
```

| Status | When |
|---|---|
| `400` | The file is empty, or the name is invalid |
| `409` | A file or transcript with this name already exists |
| `413` | The file is larger than the limit |
| `415` | Unsupported file type |
| `422` | The `file` field is missing |

For `400`, `409`, `413` and `415`, `detail` is a message you can show to the user.

- **Allowed types:** `.mp3` `.wav` `.m4a` `.flac` `.ogg` `.aac` `.wma` `.mp4` `.m4v`. The server checks the extension, not the file content.
- **Allowed names:** letters, numbers, spaces and `- _ . ( )`, up to 150 characters before the extension. The name can't start with a dot.
- **Names must be unique without the extension, ignoring case.** If `call.mp3` or its transcript exists, `Call.wav` is rejected.
- The extension is saved in lowercase, and spaces before it are removed. Use the returned values.
- The size limit is checked after the server receives the request, so also check the size in the frontend.
- Use a long timeout or none. Use `XMLHttpRequest` if you need an upload progress bar.
- Uploading does not start processing. If processing is already running, the file is picked up automatically.

### 5.3 Retry a Failed File

`POST /api/files/{name}/retry` (no payload; URL-encode `name`)

**Response `200 OK`:** the same shape as the upload response, with `"message": "Queued for retry"` and `"status": "queued"`.

| Status | When |
|---|---|
| `404` | There is no failed file with this name |
| `409` | The audio no longer exists. Upload it again |

The old error report is removed, so its transcript is unavailable until processing finishes again. A retry processes the whole file from the start. If processing isn't running, call Start.

---

## 6. Transcripts

URL-encode `name` (`encodeURIComponent`), because it can contain spaces.

### 6.1 Get a Transcript

`GET /api/transcripts/{name}`

```json
{
  "name": "call_01",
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

| Field | Type | Description |
|---|---|---|
| `status` | string | `completed` or `failed` |
| `duration_seconds` | number or null | Audio length |
| `word_count` | integer or null | Words in the transcript. Older `.txt` files show a higher number; use this value |
| `transcript` | string | Plain text without timestamps. Can be empty |
| `words` | array | Each word with its start time in seconds. Use it to highlight words or seek. Some times may be estimates |
| `conversation` | string or null | AI-written dialogue with speaker labels. Lines are separated by `\n` and may contain Markdown |
| `summary` | string or null | Overall summary |
| `chunk_summaries` | string array | Summary of each part. Can be empty |
| `keywords` | array | Keywords found and their counts. Keywords are lowercase |
| `error` | string or null | Error message when `status` is `failed` |

**Returns `404`** with `{"detail": "Transcript not found"}` if there is no transcript with that name. Names are case-sensitive here.

- **`completed` does not mean every field has a value.** Some existing transcripts have no conversation or summary. Show "Not available" for these.
- In older transcripts, a summary or conversation could contain error text instead of real content. Display these fields as plain text.
- Keywords match whole words and phrases, ignoring case. **Transcripts made before this fix have approximate counts**, for example `sue` counted inside `issue`.
- `words` can have thousands of items. Consider virtualized rendering.
- The server does not provide the audio for playback.

### 6.2 Download a Transcript

`GET /api/transcripts/{name}/download`

Returns the original `.txt` file (`text/plain`) as an attachment. This is the full processing report, not only the spoken text.

A normal link cannot send the token, so use `fetch`:

```ts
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

## 7. Errors

| Status | When | Body |
|---|---|---|
| `401` | Login is on and the token is missing, invalid or expired | `{"detail": "..."}` |
| `404` | Wrong URL or unknown transcript | `{"detail": "..."}` |
| `405` | Wrong HTTP method | `{"detail": "Method Not Allowed"}` |
| `422` | Invalid request body | `{"detail": [ ... ]}` (an array, not a string) |
| `500` | Unexpected server error | Plain text, not JSON |

Also handle network errors and timeouts, such as when the backend is not running.

---

## 8. Recommended Frontend Flow

1. **On load:** call `/api/health`. If `auth_required` is `true` and you have no token, show the login screen.
2. **After that:** call `/api/status`, `/api/log` and `/api/files`.
3. **While `running`:** poll status about every **1.5 seconds** and files every **5 seconds**. Fetch the log when its line count changes. Don't send a new poll until the previous one has finished.
4. **On Start or Stop:** disable the button until the request finishes. After Stop, poll until `running` is `false`.
5. **If `running` becomes `false` without the user clicking Stop:** tell the user processing ended unexpectedly and show the log. Another user may also have stopped it.
6. **When a file shows `has_transcript: true`:** enable View and Download.
7. **On any `401`** (other than from login): delete the token and show the login screen.

---

## 9. TypeScript Types and Client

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
}

export interface LogResponse { text: string; line_count: number }

export interface FileInfo {
  name: string
  filename: string | null
  status: 'queued' | 'processing' | 'completed' | 'failed'
  size_bytes: number | null
  modified_at: string
  has_transcript: boolean
  can_retry: boolean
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

const BASE_URL = 'http://127.0.0.1:8000' // move this to an environment variable
let token: string | null = null

export function setToken(value: string | null) {
  token = value
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(
  path: string,
  init: RequestInit = {},
  timeoutMs: number | null = 10000,
): Promise<T> {
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)

  const res = await fetch(`${BASE_URL}${path}`, {
    ...init,
    headers,
    signal: timeoutMs === null ? undefined : AbortSignal.timeout(timeoutMs),
  })

  if (!res.ok) {
    const body = await res.json().catch(() => null)
    const message =
      typeof body?.detail === 'string' ? body.detail : `Request failed (${res.status})`
    throw new ApiError(res.status, message)
  }
  return res.json() as Promise<T>
}

export const api = {
  health: () => request<HealthResponse>('/api/health'),
  login: (username: string, password: string) =>
    request<LoginResponse>('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    }),
  start: () => request<ActionResponse>('/api/start', { method: 'POST' }),
  stop: () => request<ActionResponse>('/api/stop', { method: 'POST' }, 15000),
  status: () => request<StatusResponse>('/api/status'),
  log: () => request<LogResponse>('/api/log'),
  files: () => request<FileListResponse>('/api/files'),
  upload: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<UploadResponse>('/api/files', { method: 'POST', body: form }, null)
  },
  retry: (name: string) =>
    request<UploadResponse>(`/api/files/${encodeURIComponent(name)}/retry`, { method: 'POST' }),
  transcript: (name: string) =>
    request<TranscriptResponse>(`/api/transcripts/${encodeURIComponent(name)}`),
}
```

---

## 10. cURL Examples

```bash
curl http://127.0.0.1:8000/api/health

curl -X POST http://127.0.0.1:8000/api/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"your-password"}'

# When login is on, add this to every command below:
#   -H "Authorization: Bearer <token>"
curl -F "file=@call_01.mp3" http://127.0.0.1:8000/api/files
curl http://127.0.0.1:8000/api/files
curl -X POST http://127.0.0.1:8000/api/start
curl http://127.0.0.1:8000/api/status
curl http://127.0.0.1:8000/api/log
curl http://127.0.0.1:8000/api/transcripts/call_01
curl -O -J http://127.0.0.1:8000/api/transcripts/call_01/download
curl -X POST http://127.0.0.1:8000/api/files/call_01/retry
curl -X POST http://127.0.0.1:8000/api/stop
```

---

## 11. Not Available

Don't design screens that depend on these. Ask the backend owner if you need them.

- Deleting or renaming files and transcripts
- Audio playback or audio download
- Multiple user accounts or roles
- Search, filtering or pagination
- Editing transcripts

**Security note:** keep login enabled whenever other people can reach the backend. Without it, anyone with network access can upload files, read transcripts and control processing. This server setup uses plain HTTP, so passwords, tokens and transcripts are not encrypted. Before exposing it to the internet, put it behind HTTPS and restrict allowed origins.
