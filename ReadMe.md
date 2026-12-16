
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
