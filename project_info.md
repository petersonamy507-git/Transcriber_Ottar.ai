# Audio Transcription Platform: Project Information

## 1. Problem Statement

Teams that record phone calls and meetings collect large numbers of audio files, but the audio itself is hard to use.

- **Listening takes time.** A 20-minute call takes 20 minutes to review. Finding one detail means replaying the whole recording.
- **Nothing is searchable.** Without text, nobody can search for a name, a complaint or a promise made on a call.
- **Manual notes are slow and uneven.** People who write summaries by hand miss details, and every person writes differently.
- **Speakers are not separated.** Raw text from a call is one block of words, so it is hard to see who said what.
- **Important topics are easy to miss.** Words such as "refund", "scam" or "cancel" may appear in only a few calls out of hundreds, and no one has time to check each one.
- **Recordings pile up.** New audio arrives all the time, so any process that needs a person to start it each time falls behind.

**The need:** an automatic way to turn recorded audio into accurate text, a readable conversation, a short summary and a list of important keywords, with the original audio kept so a person can check any result by listening.

---

## 2. Proposed Solution

An automated platform that collects audio files, converts them to text with AI, organises the result, and shows everything in a web application.

### How it works

1. **Collect.** Audio files are fetched from cloud storage every hour, or uploaded directly in the web application.
2. **Convert to text.** An AI speech-to-text system turns each recording into text. Audio of any common type (mp3, wav, m4a and others) is first converted to a standard format.
3. **Add timing.** Every word is matched to the exact moment it is spoken in the recording.
4. **Build the conversation.** Long recordings are split into sections. A language AI turns each section into a readable dialogue with the speakers separated ("Person 1", "Person 2"), then joins the sections into one conversation.
5. **Summarise.** The AI writes a short summary of each section and one final summary of the whole call.
6. **Find keywords.** The text is searched for a list of important words and phrases, and each is counted.
7. **Store.** The result is saved as a text report. The original audio is kept next to it.
8. **Handle failures.** If any step fails, the audio is kept, the reason is recorded, and the file can be retried with one click. Nothing is lost.
9. **Present.** A web application lets people upload audio, watch progress, read results, play the recording and download the report.

### What the user sees

| Feature | Description |
|---|---|
| File list | Every recording with its status: waiting, processing, completed or failed |
| Upload | Add one or more audio files from the browser |
| Start / Stop | Control processing and see live progress (which file, which step) |
| Transcript view | Full text, conversation, summary, section summaries and keyword counts |
| Audio player | Play the recording with the current word highlighted as it is spoken; click a word to jump to that point |
| Retry | Run a failed file again after the problem is fixed |
| Download | Save the full report as a text file |
| Activity log | The raw processing log for troubleshooting |
| Login (optional) | One password to protect the application |

### Architecture

| Part | Role |
|---|---|
| Collector script | Downloads new audio from cloud storage every hour |
| Processing script | Runs the AI steps on each waiting file, one at a time, and keeps running to pick up new files |
| Backend API (Python, FastAPI) | Starts and stops processing, reports progress, lists files, serves transcripts and audio |
| Web frontend (React) | The screens described above; it talks to the backend only through the API |
| Folders | `voices` (waiting), `voices_done` (finished audio), `voices_failed` (failed audio and the reason), `DocFiles` (reports) |

The backend has 12 documented API endpoints, described in `api_curl_requests.md`, so any frontend can be built on top of it.

---

## 3. Scope

### In scope

- Automatic transcription of recorded calls and meetings in common audio formats
- Word-level timing, so the text can follow the audio
- Readable conversation with speakers separated
- Section summaries and one overall summary
- Counting of a defined list of important keywords
- Hourly collection of new recordings from cloud storage, plus manual upload
- Continuous processing of new files without manual steps
- Safe handling of failures: audio is never deleted unless processing succeeded, and failed files can be retried
- Keeping finished audio so results can always be checked by listening
- Web interface for upload, progress, results, playback, retry and download
- Optional password login
- A documented API for building or replacing the frontend

### Out of scope (not built)

- Deleting or renaming files from the web interface
- Searching across all transcripts
- Editing a transcript in the browser
- Multiple user accounts, roles and permissions
- Real-time transcription of a live call (processing starts after a recording is complete)
- Real speaker names (speakers are labelled "Person 1", "Person 2", and the AI may guess a name from the conversation)
- Push updates (the web page checks progress by polling every second or two)
- Cloud deployment, encrypted connections (HTTPS) and automatic backups (these must be added before use outside a trusted network)

### Assumptions and limits

- Processing runs on one computer, one file at a time. Long recordings take several minutes each, longer without a graphics card.
- Summaries and conversation need an internet connection and a paid AI account. Transcription itself runs locally.
- Accuracy depends on audio quality, accents and background noise. Word timing may be approximate on some recordings.
- Keyword counts match whole words and phrases and are case-insensitive.
- Transcripts produced before audio was kept may have no audio, unless the original recording is added back.

---

## 4. Expected Benefits

- **Time saved.** A call can be read in about a minute instead of listened to for twenty.
- **Searchable record.** Every call becomes text that can be searched and kept.
- **Consistent summaries.** Every call is summarised in the same way.
- **Early warning.** Keyword counts show which calls mention refunds, scams or other topics worth a closer look.
- **Easy checking.** Any sentence can be verified by clicking the word and hearing the original audio.
- **Reliable.** Failures are visible and recoverable, and recordings are never lost to a processing error.
- **Hands-off.** New recordings are picked up and processed automatically.

---

## 5. Success Measures

- Share of recordings processed without manual help
- Time from a recording arriving to its transcript being available
- Share of failed files that succeed on retry
- Accuracy of the transcript and of the speaker separation, checked on a sample of calls
- Time a reviewer needs per call, compared with listening to the full recording
