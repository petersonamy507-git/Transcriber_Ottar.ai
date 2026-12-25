
main.py  -> only generating transcription 
main2.py -> using groq but not working
main3.py -> using generated text to find the required words, and also making the summary of the output.
main4.py -> strctured output of the text using openai api key
main5.py -> updated file of main4.py, has summary of all chunks summary and combines all the conversation like it'll not show that we extracted it from chunks.

main5.py -> it is the main file running all the project, and doing everything, when this code runs so first it go the folder DocFiles that have the transcription of all the voices that has been transcripted, then it found those files in voice folder that are not transcripted by matching both folders files then it converts into mp3 if it is in .wav of any other extension, then apply all the processes that are described above , and after processing the voice file it delete voice file from the voice folder.
Also, it is using whisperx to match the transcription words with the Audio. 

backend.py -> it is using main5.py and have apis to interact with frontend (front.py)
Command -> uvicorn backend:app --reload

Front.py -> using with backend.py 
Command -> streamlit run front.py


s_voice.py -> it is fetching all the files into the folder (voices) and it is running continously and hit after every 1 hour to AWS to download latest voices.


    
_______________________________________________________________________________________________________

For proper working first run s_voice.py file then run main5.py file and both files are running continously until we stop them.


Settings -> put OPENAI_API_KEY in .env (optional: API_PASSWORD to turn on login, GROQ_API_KEY for the old test scripts).
voices_failed -> audio that failed is kept here with an error report. Retry it with POST /api/files/{name}/retry,
or delete the report (<name>.txt) and move the audio back into voices.
API details -> handover_api.md
voices_done -> processed audio is kept here (not deleted) so the frontend can play it with GET /api/files/{name}/audio.
Model -> OPENAI_MODEL in .env (default gpt-4o-mini). Values in .env replace variables set in Windows.
Large files -> use the chunked upload (POST /api/uploads, PUT /api/uploads/{id}?offset=N, POST /api/uploads/{id}/complete); see api_curl_requests.md section 4a.
Reliability -> .env: OPENAI_TIMEOUT (90), OPENAI_RETRIES (4), MAX_PARALLEL_UPLOADS (4), MAX_UPLOAD_MB (500), MAX_LOG_LINES (5000), MAX_AUTO_RESTARTS (3). Don't run uvicorn with --reload while processing: a code change restarts the backend and stops the processor.
WHISPER_MODEL -> .env: speech model (default openai/whisper-large, ~6 GB memory). On a small server use openai/whisper-medium or openai/whisper-small.

## Queue control

- **Auto start:** uploading (or retrying) a file starts the processor if it is not running. Files that were waiting when the server stopped are also picked up at startup. Set `AUTO_START=0` in `.env` to turn this off.
- **Stop** pauses the queue (`paused: true` in `/api/status`). Uploads then wait until Start is pressed.
- `POST /api/files/{name}/process` runs one file first (`?now=false`: after the current file). `DELETE /api/files/{name}` removes a file's audio and transcript, and stops the processor first if it is working on that file.
- Copy `backend.py`, `api_files.py`, `api_uploads.py` and `main5.py` together to the server, then restart the backend.

## Speed

Measured on this PC (CPU only, 12 threads), one 25-second chunk of speech with the large model:

| Setting | Time per chunk |
|---|---|
| Before (one chunk at a time) | about 30 s |
| Now (8 chunks together, default) | about 7.6 s |
| `WHISPER_MODEL=openai/whisper-large-v3-turbo` | about 4.7 s (and half the memory) |
| NVIDIA RTX 4060 with the CUDA build of PyTorch | about 0.3 s (a 24 minute call took under 4 minutes in total, including the AI summaries) |

- **Use the GPU.** The log shows `[ Device ] Using GPU (...)` or `Using CPU` plus a warning. If it says CPU although the PC has an NVIDIA card, install the CUDA build of PyTorch (this PC has it installed), then restart the backend:
  `.venv\Scripts\python -m pip install "torch==2.9.1+cu128" "torchaudio==2.9.1+cu128" --no-deps --index-url https://download.pytorch.org/whl/cu128` (about 3 GB; the `+cu128` is needed, otherwise pip keeps the CPU build). The code then uses the GPU with half precision and batches of 16 by itself.
- **Faster model, less memory:** `WHISPER_MODEL=openai/whisper-large-v3-turbo` in `.env`.
- Other settings (all optional): `WHISPER_BATCH` (chunks at once), `WHISPER_MAX_TOKENS` (stops a looping chunk, default 224), `OPENAI_PARALLEL` (chunks sent to the AI at once, default 4).
- The AI step (summaries and dialogue) now sends the chunks of a file in parallel instead of one after another.
- Do not test through a dev tunnel: it adds seconds to every request and drops some. Use `http://localhost:5173` or a real server.
- Word timing (alignment) runs per 25 second chunk, so its time and memory grow in step with the audio length. Aligning a whole 14 minute file at once did not fit in 8 GB of GPU memory.
- **No audio conversion.** wav, m4a, flac and the other formats are now read directly. The old step decoded the file twice and re-encoded it to MP3 (about 5 s for a 24 minute file, and lower quality). A GPU cannot speed up audio decoding, so the step was removed. `CONVERT_TO_MP3=1` in `.env` brings it back.
