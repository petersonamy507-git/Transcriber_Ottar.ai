# Frontend Fixes: Timeouts, Slow Uploads and "Queued" Files

For the frontend developer. The backend is fine: every endpoint answers in 7 to 30 ms when called directly. The "request timed out" and "stuck in queued" problems come from how the frontend calls it. Endpoint details are in `api_curl_requests.md` (sections are named below); this file lists what to change.

## What the backend logs show

One upload attempt, as the backend saw it:

| Calls in one window | Count |
|---|---|
| `GET /api/status` | 14 |
| `GET /api/files` | 11 |
| `GET /api/health` | 2 |
| `GET /api/log` | 2 |
| Upload pieces that arrived | 1 |

Over a slow link (VPN, dev tunnel, mobile data) each request takes 2 to 4 seconds and about 1 in 3 never answers. The upload piece waits in the same line as all those polls, so it times out. Fewer requests is the fix.

Target after the fixes: **at most 1 request every 2 seconds while idle, plus the upload pieces.**

---

## Fix 1: Poll ONE endpoint, one request at a time

Replace the separate status, files, log and health polls with `GET /api/overview` (`api_curl_requests.md` section 9a).

```ts
type Overview = {
  status: StatusResponse
  files: { files: FileInfo[]; total: number }
  log: { text: string; line_count: number; reset: boolean; epoch: number } | null
}

let logCount = 0, logEpoch: number | undefined, logText = ''

async function pollOnce() {
  const q = new URLSearchParams({ log_since: String(logCount) })
  if (logEpoch !== undefined) q.set('log_epoch', String(logEpoch))
  const o: Overview = await getJson(`/api/overview?${q}`, 15_000)

  setStatus(o.status)
  setFiles(o.files.files)
  if (o.log) {
    logText = o.log.reset ? o.log.text : (o.log.text ? logText + '\n' + o.log.text : logText)
    logCount = o.log.line_count
    logEpoch = o.log.epoch
    setLogText(logText)
  }
}
```

Rules:

- Use a self-scheduling `setTimeout`, never `setInterval`. The next poll starts only after the previous one ended (answer or timeout).
- Interval: **2 s while `status.running`, 5 s otherwise.** If the last request took more than 2 s, double the interval (max 15 s). Go back to normal after a fast answer.
- **Stop polling while the tab is hidden** (`document.visibilityState`).
- **Do not poll `/api/health` in the loop.** Call it once at start, and again only while the server is shown as unreachable.
- Do not call `/api/status`, `/api/files` and `/api/log` separately anymore. Use them only for a one-off refresh.
- After upload, retry, process, delete, start or stop: call `pollOnce()` once, immediately. Do not call the three endpoints.

## Fix 2: Every request needs a timeout, and ONE timeout is not "backend unreachable"

```ts
async function getJson(path: string, timeoutMs: number, init: RequestInit = {}) {
  const ctl = new AbortController()
  const timer = setTimeout(() => ctl.abort(), timeoutMs)
  try {
    const r = await fetch(BASE_URL + path, { ...init, signal: ctl.signal, headers: { ...authHeader(), ...init.headers } })
    if (!r.ok) throw Object.assign(new Error((await r.json().catch(() => ({}))).detail ?? r.statusText), { status: r.status })
    return await r.json()
  } finally {
    clearTimeout(timer)
  }
}
```

| Request | Timeout |
|---|---|
| `GET` polls | 15 s |
| Upload piece (`PUT`) | 30 s |
| `POST /api/uploads`, `/complete`, `DELETE /api/uploads/{id}` | 30 s |
| `/api/start`, `/api/stop`, `/process`, `DELETE /api/files/{name}` | **90 s** (the AI models reload: 10 to 30 s) |

Show **"Backend not reachable" only after 3 failed polls in a row**, and hide it after the first success. One slow or lost request is normal on a bad link. Show a small "slow connection" hint instead.

## Fix 3: A timeout on delete or process does not mean it failed

The server may have done the work after the browser gave up. Do not show "Delete failed" on a timeout. Instead:

1. Call `pollOnce()`.
2. Delete: if the file is no longer in the list, show success. If it is still there, offer "Try again".
3. Process or start: if `status.running` or `current_file` is set, show success.

Disable the button from click until the answer arrives, so it cannot be sent twice.

## Fix 4: Uploads

Use the chunked upload for every file (`api_curl_requests.md` section 4a and the `uploadLarge` code in section 14). A single big POST dies on slow links and is refused by the dev tunnel at about 30 MB (413).

Required behavior:

- Read `chunk_size` from the server's answer (currently 1 MB). Do not hard-code a size.
- Send pieces **one at a time**, never in parallel.
- Piece timeout 30 s. On timeout or network error: wait (1 s, 2 s, 4 s, up to 10 s), then call `GET /api/uploads/{id}` and continue from `received`. Up to 20 tries per piece.
- Status handling for a piece:

| Answer | Do |
|---|---|
| 200 | Next piece from `received` |
| 408 | The server dropped a stalled piece. Send the same piece again |
| 409 `Wrong offset` | Read `received` from `GET /api/uploads/{id}` and continue from it |
| 409 `Another piece ... in progress` | Wait 3 s, retry |
| 404 | The upload was lost (server restarted). Start the whole upload again |
| 413 / 415 / 400 | Stop and show the `detail` message. Do not retry |

- Save `upload_id` and the file name in `sessionStorage`. After a page reload, `GET /api/uploads/{id}` shows how far it got. The user must pick the same file again to continue.
- **While a piece is being sent, slow the poll to 5 s.** Uploads and polls share the same connection.
- Show real progress: `received / size`, plus "Retrying piece N..." when a retry happens.
- After the last piece, call `/complete`. Do not call `/api/start`: processing starts by itself.
- Use the cancel button to call `DELETE /api/uploads/{id}`.

## Fix 5: Show what the file is really waiting for

A file shows `queued` while the AI models load (10 to 30 s after every start or restart). The user needs to know that. Build the label from `status` and the file's `status`:

```ts
function fileLabel(file: FileInfo, s: StatusResponse): string {
  if (file.status === 'processing') return stageLabel(s)
  if (file.status === 'queued') {
    if (s.paused) return 'Paused. Press Start, or Process on this file'
    if (!s.running) return 'Waiting for the server to start processing...'
    if (s.stage === 'loading') return 'Loading the AI models (10 to 30 s)...'
    return `Waiting in line (now: ${s.current_file ?? '...'})`
  }
  return file.status   // completed | failed
}

function stageLabel(s: StatusResponse): string {
  const n = s.chunk_total ? ` ${s.chunk_current ?? 0}/${s.chunk_total}` : ''
  switch (s.stage) {
    case 'loading':      return 'Loading the AI models...'
    case 'preparing':    return 'Preparing...'
    case 'transcribing': return `Transcribing${n}`
    case 'aligning':     return 'Aligning words with time...'
    case 'formatting':   return `Formatting${n}`
    case 'summarizing':  return 'Summarizing...'
    case 'saving':       return 'Saving...'
    default:             return 'Working...'
  }
}
```

Also show:

- `status.notice` (a red banner when it is not `null`): processing stopped by itself.
- `status.paused`: a "Paused" badge and a Start button.
- A progress bar from `chunk_current / chunk_total`. Chunk numbers move in steps, not smoothly. That is normal.

## Fix 6: Buttons

| Button | Call | Notes |
|---|---|---|
| Start | `POST /api/start` | Also clears "paused". Rarely needed |
| Stop | `POST /api/stop` | Pauses the queue. New uploads wait until Start. After Stop, poll until `running` is `false` |
| Process now (per file) | `POST /api/files/{name}/process` | Stops the running file and starts this one. `?now=false` = next in line |
| Delete (per file) | `DELETE /api/files/{name}` | Ask for confirmation first. Works while the file is being processed |
| Retry (failed file) | `POST /api/files/{name}/retry` | Only when `can_retry` is `true` |
| Play | `<audio src="/api/files/{name}/audio?access_token=...">` | Only when `has_audio` is `true` |

Warn the user before "Process now" on a running file: the current file is interrupted and starts again from the beginning later.

## Fix 7: Connecting to the backend

- Keep the backend address in one place (`VITE_API_URL` or similar), not in the code.
- **Do not test uploads through the VS Code dev tunnel** (`*.devtunnels.ms`). It is slow, refuses requests of about 30 MB and drops about 1 request in 3. Use `http://localhost:8080` (same PC) or `http://<server LAN IP>:8080` (another PC on the same network).
- A frontend on `https://` cannot call an `http://` backend (the browser blocks it). Serve both over https, or both over http.
- If a VPN is on, requests to the backend can be slow. Test with the VPN off to see the real speed.

## Checklist to test after the changes

Open the browser's Network tab, filter on `api`, and check:

- [ ] Idle page: no more than about 1 request every 2 to 5 seconds, all to `/api/overview`.
- [ ] No parallel polls: a new poll never starts before the last one ended.
- [ ] Hidden tab: no requests at all.
- [ ] Upload of a 30 MB file: pieces go one at a time, each about 1 MB, and the page keeps working.
- [ ] Cut the network for 20 s during an upload (DevTools, "Offline"), then restore it: the upload continues from where it stopped.
- [ ] Delete a file, with the network slowed to "Slow 3G": no "failed" message if the file is gone.
- [ ] Upload, then watch the label: "Loading the AI models", then "Transcribing 8/59", and so on.
- [ ] Press Stop, upload another file: it shows "Paused" until you press Start.
- [ ] Stop the backend: after 3 failed polls the page says "Backend not reachable", and it recovers by itself when the backend is back.

## What the backend gives you (already done)

- `GET /api/overview`: status, files and new log lines in one answer.
- `GET /api/log?since=N&epoch=E`: only the new lines.
- Chunked upload with a 15 s stall limit: a stuck piece is dropped, and the retry waits for it instead of getting an error.
- Processing starts by itself after an upload, a retry, a delete and at server start.
- gzip on big JSON answers (the browser handles it, no code needed).
