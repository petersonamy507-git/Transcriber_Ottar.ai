import os
import warnings

# TRANSFORMERS_CACHE is set in Windows and points to the folder that holds the
# Whisper model. Removing it would download the model again, so only hide the warning.
warnings.filterwarnings("ignore", message=".*TRANSFORMERS_CACHE.*")
 
import openai
import requests
import torch
from transformers import WhisperForConditionalGeneration, WhisperProcessor
import numpy as np
import sys
import time
import stat
import gc
from io import StringIO
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import librosa
import soundfile as sf
from pydub import AudioSegment
import whisperx
import re
from env_loader import load_env

load_env()


class AIStepError(Exception):
    """An OpenAI step failed."""


# Set up OpenAI API key
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()  # gpt-3.5-turbo is not available to this key

try:
    if OPENAI_API_KEY:
        openai.api_key = OPENAI_API_KEY
    else:
        openai = None  # Fallback if API key isn't set
except Exception as e:
    openai = None
    print("Error setting up OpenAI API key:", e)

# Create DocFiles directory if it doesn't exist
BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # works on Windows and Linux
DOCFILES_DIR = os.path.join(BASE_DIR, "DocFiles")
os.makedirs(DOCFILES_DIR, exist_ok=True)

# Create temp directory for converted files
TEMP_DIR = os.path.join(BASE_DIR, "temp_converted")
os.makedirs(TEMP_DIR, exist_ok=True)

# Audio that failed is kept here, with a report (<name>.txt), until it is retried
FAILED_DIR = os.path.join(BASE_DIR, "voices_failed")
os.makedirs(FAILED_DIR, exist_ok=True)
ARCHIVE_DIR = os.path.join(BASE_DIR, "voices_done")  # processed audio is kept here for playback
os.makedirs(ARCHIVE_DIR, exist_ok=True)

# Set CONVERT_TO_MP3=1 in .env to bring back the old conversion step (not needed)
CONVERT_TO_MP3 = os.getenv("CONVERT_TO_MP3", "0").lower() in ("1", "true", "yes")


def convert_to_mp3(audio_path, output_buffer):
    """
    Convert audio file to MP3 format if it's not already MP3.
    Returns the path to the MP3 file (original if already MP3, converted if not).
    """
    audio_filename = os.path.basename(audio_path)
    audio_name = os.path.splitext(audio_filename)[0]
    file_ext = os.path.splitext(audio_path)[1].lower()
    
    # No conversion is needed. The audio is read with librosa right after this, and it
    # reads wav, m4a, flac, ogg, aac, ... directly. Converting first meant decoding the
    # file twice and encoding it to MP3 (slower, and it lowers the quality).
    # A GPU cannot speed up audio decoding, so the best speed-up is to skip the step.
    if not CONVERT_TO_MP3 or file_ext == '.mp3':
        output_buffer.write(f"[  Conversion  ] No conversion needed: {audio_filename}\n\n")
        print(f"[  Conversion  ] No conversion needed: {audio_filename}\n")
        return audio_path
    
    # Convert to MP3
    mp3_output_path = os.path.join(TEMP_DIR, f"{audio_name}.mp3")
    
    try:
        output_buffer.write(f"[  Conversion  ] Converting {audio_filename} to MP3 format...\n")
        print(f"[  Conversion  ] Converting {audio_filename} to MP3 format...")
        
        # Load audio using librosa (supports many formats)
        audio_data, sr = librosa.load(audio_path, sr=None, mono=False)
        
        # If stereo, convert to mono
        if len(audio_data.shape) > 1:
            audio_data = librosa.to_mono(audio_data)
        
        # Save as temporary WAV file (soundfile supports WAV)
        temp_wav_path = os.path.join(TEMP_DIR, f"{audio_name}_temp.wav")
        sf.write(temp_wav_path, audio_data, sr)
        
        # Convert WAV to MP3 using pydub
        audio_segment = AudioSegment.from_wav(temp_wav_path)
        audio_segment.export(mp3_output_path, format="mp3")
        
        # Clean up temporary WAV file
        if os.path.exists(temp_wav_path):
            os.remove(temp_wav_path)
        
        output_buffer.write(f"[  Conversion  ] Successfully converted to: {os.path.basename(mp3_output_path)}\n\n")
        print(f"[  Conversion  ] Successfully converted to: {os.path.basename(mp3_output_path)}\n")
        
        return mp3_output_path
        
    except Exception as e:
        error_msg = f"[  Conversion  ] Error converting {audio_filename} to MP3: {str(e)}\n"
        error_msg += f"[  Conversion  ] Attempting to process original file format instead...\n\n"
        output_buffer.write(error_msg)
        print(error_msg)
        # Return original path if conversion fails
        return audio_path

# A stalled connection used to wait 10 minutes (the library default) and then fail
# the whole file. Wait a shorter time and try again for temporary problems.
OPENAI_TIMEOUT = int(os.getenv("OPENAI_TIMEOUT", "90"))   # seconds to wait for one answer
OPENAI_RETRIES = int(os.getenv("OPENAI_RETRIES", "4"))    # tries before giving up


def _worth_retrying(error) -> bool:
    """Timeouts, dropped connections, rate limits and server errors are temporary.
    A wrong key or a bad request will fail again, so those are not retried."""
    status = getattr(error, "http_status", None)
    if status is not None:
        return status in (408, 409, 429) or status >= 500
    return True  # no HTTP answer at all: a network problem


def chat_completion(**kwargs):
    """openai.ChatCompletion.create with a timeout and retries with growing waits."""
    for attempt in range(1, OPENAI_RETRIES + 1):
        try:
            return openai.ChatCompletion.create(request_timeout=OPENAI_TIMEOUT, **kwargs)
        except Exception as error:
            if attempt == OPENAI_RETRIES or not _worth_retrying(error):
                raise
            wait = min(60, 5 * 2 ** (attempt - 1))  # 5, 10, 20, 40, 60 seconds
            print(f"[  AI  ] {type(error).__name__}: trying again in {wait}s (attempt {attempt} of {OPENAI_RETRIES})", flush=True)
            time.sleep(wait)


# Function to generate dummy content using OpenAI's API
def generate_dummy_content(prompt: str, max_tokens: int = 400) -> str:
    """Generates short placeholder content using OpenAI's model."""
    if not openai:
        return f"[LOCAL PLACEHOLDER]\n{prompt[:400]}..."
    try:
        resp = chat_completion(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": "You create short placeholder content for files (code, reports, etc.)."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=max_tokens,
            temperature=0.7,
        )
        return resp.choices[0].message["content"].strip()
    except Exception as e:
        print("OpenAI call failed:", e)
        return f"// Fallback due to error: {str(e)}\n// Prompt: {prompt[:200]}"

# Set device to GPU if available. A GPU is 10 to 20 times faster than a CPU.
device = "cuda" if torch.cuda.is_available() else "cpu"
# Half precision on a GPU: faster and uses half the memory
model_dtype = torch.float16 if device == "cuda" else torch.float32
print(f"[  Device  ] Using {'GPU (' + torch.cuda.get_device_name(0) + ')' if device == 'cuda' else 'CPU'}")
if device == "cpu":
    try:
        import subprocess as _sp
        if _sp.run(["nvidia-smi"], capture_output=True, timeout=10).returncode == 0:
            print("[  Warning  ] An NVIDIA GPU was found but PyTorch cannot use it (CPU-only build installed). "
                  "Transcription runs about 10x slower than needed. Install the CUDA build of PyTorch, "
                  "see ReadMe.md 'Speed'.")
    except Exception:
        pass

# Speed settings (all optional, in .env)
#   WHISPER_BATCH       how many 25 s chunks are transcribed together (default 16 on GPU, 8 on CPU)
#   WHISPER_MAX_TOKENS  stops a chunk that loops forever (a 25 s chunk never needs more)
#   OPENAI_PARALLEL     how many chunks are sent to the AI at the same time
WHISPER_BATCH = max(1, int(os.getenv("WHISPER_BATCH", "16" if device == "cuda" else "8")))
WHISPER_MAX_TOKENS = int(os.getenv("WHISPER_MAX_TOKENS", "224"))
OPENAI_PARALLEL = max(1, int(os.getenv("OPENAI_PARALLEL", "4")))

# Initialize Whisper model for transcription (load once, reuse for all files)
# Set WHISPER_MODEL in .env to use a smaller model on a server with little memory:
#   openai/whisper-large (~6 GB), openai/whisper-medium (~3 GB),
#   openai/whisper-small (~1 GB), openai/whisper-base (~0.3 GB)
model_id = os.getenv("WHISPER_MODEL", "openai/whisper-large").strip()
print(f"Loading AI Model ({model_id})...")
try:
    # low_cpu_mem_usage loads the weights without a second full copy in memory
    model = WhisperForConditionalGeneration.from_pretrained(
        model_id, low_cpu_mem_usage=True, torch_dtype=model_dtype
    ).to(device)
    model.eval()
except (RuntimeError, MemoryError) as e:
    if "allocate memory" in str(e) or isinstance(e, MemoryError):
        print(f"[  Error  ] Not enough memory to load '{model_id}'. "
              f"Use a server with more memory, add swap space, or set WHISPER_MODEL to a smaller model "
              f"(openai/whisper-medium or openai/whisper-small) in .env")
    raise
processor = WhisperProcessor.from_pretrained(model_id)
print("AI Model loaded successfully!")

# Load WhisperX alignment model (load once, reuse for all files)
print("Loading Backend.......")
try:
    model_a, metadata = whisperx.load_align_model(language_code="en", device=device)
    alignment_model_loaded = True
    print("Loading Completed....!\n")
except Exception as e:
    print(f"[  Warning  ] Could not load WhisperX alignment model: {str(e)}")
    print("[  Warning  ] Will use Whisper's built-in timestamps instead.\n")
    model_a = None
    metadata = None
    alignment_model_loaded = False

# Helper functions
def count_words(transcription):
    return len(transcription.split())

def format_timestamp(seconds):
    """
    Format seconds into timestamp with precision for accurate audio seeking.
    Returns format like '1.2 sec', '2.5 sec', '71.3 sec' - preserves decimal precision.
    """
    # Keep 1 decimal place for precision while being readable
    return f"{seconds:.1f} sec"

def format_transcription_with_timestamps(decoded_output, chunk_start_time=0):
    """
    Format transcription with word-level timestamps.
    Handles different output formats from Whisper processor.
    """
    try:
        # Try to get timestamps from the model output
        # The output might be a dict with 'chunks' or a list of segments
        if isinstance(decoded_output, dict):
            # Check for chunks with timestamps
            if 'chunks' in decoded_output:
                chunks = decoded_output['chunks']
                formatted_words = []
                for chunk in chunks:
                    if isinstance(chunk, dict):
                        word = chunk.get('text', '').strip()
                        timestamp = chunk.get('timestamp')
                        if timestamp is not None:
                            # Timestamp can be a list [start, end] or a single value
                            if isinstance(timestamp, (list, tuple)) and len(timestamp) > 0:
                                word_time = timestamp[0]
                            else:
                                word_time = float(timestamp) if timestamp else 0
                            
                            absolute_time = chunk_start_time + word_time
                            if word:
                                formatted_time = format_timestamp(absolute_time)
                                formatted_words.append(f"{word} ({formatted_time})")
                        else:
                            # No timestamp, just add word
                            if word:
                                formatted_words.append(word)
                
                if formatted_words:
                    return " ".join(formatted_words)
            
            # Check for text directly
            if 'text' in decoded_output:
                text = decoded_output['text']
                # Try to extract word timestamps if available
                if 'chunks' in decoded_output:
                    return format_transcription_with_timestamps(decoded_output, chunk_start_time)
                return text
        
        # If it's a list of segments/chunks
        elif isinstance(decoded_output, list):
            formatted_words = []
            for segment in decoded_output:
                if isinstance(segment, dict):
                    word = segment.get('text', '').strip()
                    timestamp = segment.get('timestamp')
                    if timestamp is not None:
                        if isinstance(timestamp, (list, tuple)) and len(timestamp) > 0:
                            word_time = timestamp[0]
                        else:
                            word_time = float(timestamp) if timestamp else 0
                        absolute_time = chunk_start_time + word_time
                        if word:
                            formatted_time = format_timestamp(absolute_time)
                            formatted_words.append(f"{word} ({formatted_time})")
                    else:
                        if word:
                            formatted_words.append(word)
            
            if formatted_words:
                return " ".join(formatted_words)
        
        # If it's just a string, return as is (no timestamps available)
        elif isinstance(decoded_output, str):
            return decoded_output
            
    except Exception as e:
        # If anything fails, return the string representation
        if isinstance(decoded_output, str):
            return decoded_output
        return str(decoded_output)
    
    # Final fallback
    return str(decoded_output) if decoded_output else ""

def split_into_chunks(text, chunk_size_words=500):
    words = text.split()
    chunks = [words[i:i + chunk_size_words] for i in range(0, len(words), chunk_size_words)]
    chunked_texts = [' '.join(chunk) for chunk in chunks]
    return chunked_texts

def process_chunk(chunk, chunk_num, total_chunks):
    prompt = f"""
    You are given a transcription of a conversation. Your task is to:
    1. Provide a concise summary of the conversation in a few sentences. The summary should capture the main points and flow of the discussion.
    2. Rewrite the entire conversation, labeling each speaker as "Person 1", "Person 2", etc., and clearly displaying what each person said. Ensure the dialogue is presented in sequential order and that each speaker's turn is clearly marked. The conversation should include all parts and should not be cut off, regardless of length.

    Please format the output as follows:

    **Summary:**  
    Provide a short, clear, and succinct summary of the conversation in 2-3 sentences. The summary should convey the core ideas discussed without excessive detail.

    **Conversation:**  
    Person 1: [What Person 1 said]  
    Person 2: [What Person 2 said]  
    Person 1: [What Person 1 said]  
    Person 2: [What Person 2 said]  
    Person 1: [What Person 1 said]  
    ...  
    Ensure each line of dialogue follows in the order it was spoken, with clear labeling for each speaker.

    Please make sure to:
    - Provide the conversation in **dialogue format** with clear speaker labels.
    - Ensure the **conversation is in sequence** and easy to read, making it clear which speaker said what.
    - Do not repeat any content between the summary and the conversation.
    - Do not include unnecessary commentary or information outside the given format.

    Here is the transcription (part {chunk_num} of {total_chunks}):
    {chunk}
    """

    if not openai:
        raise AIStepError("OPENAI_API_KEY is not set")

    try:
        response = chat_completion(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": "You are an assistant that converts text to structured dialogue."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=1000,
            temperature=0.7,
        )
        return response.choices[0].message["content"].strip()
    except Exception as e:
        raise AIStepError(str(e)) from e

def generate_final_summary(summaries):
    """Generate one final summary from all chunk summaries."""
    if not openai:
        raise AIStepError("OPENAI_API_KEY is not set")

    all_summaries = "\n".join([f"Part {i+1}: {s}" for i, s in enumerate(summaries)])
    prompt = f"""
    You are given multiple summaries from different parts of the same conversation. 
    Your task is to create ONE comprehensive final summary that captures the entire conversation.
    
    The final summary should:
    1. Be concise but complete (3-5 sentences)
    2. Capture the main topics, key points, and overall flow of the entire conversation
    3. Highlight any important outcomes, decisions, or action items mentioned
    4. Be written as a cohesive paragraph, not as bullet points
    
    Here are the individual summaries from each part of the conversation:
    
    {all_summaries}
    
    Please provide the final consolidated summary:
    """
    
    try:
        response = chat_completion(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": "You are an assistant that creates comprehensive summaries from multiple partial summaries."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=500,
            temperature=0.7,
        )
        return response.choices[0].message["content"].strip()
    except Exception as e:
        raise AIStepError(str(e)) from e

def count_keywords(transcription, keywords):
    """
    Count whole words and phrases, ignoring case. Pass text without timestamps.
    Keywords that differ only in capitals or spaces are counted once.
    """
    text = transcription.lower()
    word_count = {}
    seen = set()
    for keyword in keywords:
        label = keyword.strip()
        key = label.lower()
        if not key or key in seen:
            continue
        seen.add(key)
        phrase = r"\s+".join(re.escape(part) for part in key.split())
        word_count[label] = len(re.findall(rf"(?<!\w){phrase}(?!\w)", text))
    return word_count

# List of keywords to search for
keywords = [
    'refund ', 'fraud ', 'Reimburse ', 'Advocate ', 'Asian ', 'Attorney ', 'Bank ', 'BBB ',
    'Better Business Bureau ', 'Cancel ', 'Case ', 'Change Of Mind ', 'Cheat ', 'Cops ',
    'Chargeback ', 'Court ', 'Credit Card Company ', 'Delay ', 'Discontinue ', 'Dispute ', 'Fake ',
    'Full Refund ', 'Give return ', 'Law ', 'lawsuit ', 'Lawyer ', 'Legal ', 'Lie ', 'Miscommunicated ',
    'Misunderstand ', 'Money back ', 'Not Authorized ', 'Not Interested ','Pathetic ', 'Payback ',
    'Pissed off ', 'Police ', 'Return ', 'Ripped off ', 'Sad ', 'Scam ', 'Shit ', 'Shutdown ', 'Steal ',
    'Stop ', 'Stuck ', 'Terminate ', 'Unlawful ', 'Upset ', 'Worst ', 'Wrong ', 'Sue ', 'Inoviotech ',
    'indian ', 'Pakistan ', 'update ', 'messed up ', 'mishandle ', 'screw up ', 'legitimate ', 'bogus ',
    'suspicious ', 'doubtful ', 'setback ', 'compensate ', 'Amazon ', 'Worried ', 'Scared ', 'Indian ',
    'Pakistan ', 'SUPPORT REQUIRED ', 'Assistance ', 'Escalation ', 'Failure ', 'Delay ', 'Malfunction ',
    'Complaint ', 'Unresolved ', 'Dissatisfaction ', 'Inconvenience ', 'Overcharge ',
    'Chargeback ', 'Discrepancy ', 'Overpayment ', 'Refund ', 'Dispute ', 'Reversal ', 'Incorrect ',
    'Unauthorized ', 'Authorization ', 'Pending ', 'Delay ', 'Approval ',
    'Rejection ', 'Pending ', 'Claim ', 'Confirmation ', 'Blackmail ',
    'Retaliation ', 'Extortion ', 'Coercion ', 'Penalty ', 'Escalation ', 'Threat ', 'Penalty ', 'Consequences ',
    'Lawsuit ', 'Court ', 'Claim ', 'Summons ', 'Subpoena ', 'Litigation ',
    'Courtcase ', 'Attorney ', 'Injunction ', 'Suit ', 'Claim ', 'Lawyer ',
    'Case ', 'Judgment ', 'Plea ', 'Legal ', 'Reparation ', 'Damages ', 'Doubt ',
    'Unsure ', 'Unresolved ', 'Misleading ', 'Deceptive ', 'Slow ', 'Inadequate ', 'Negligence ',
    'Dispute ', 'Chargeback ', 'Claim ', 'Rejection ', 'Fraud ', 'Settlement ', 'Liability ', 'Challenge ',
    'Backlash ', 'Defamation ', 'Exposure ', 'Publicity ', 'Complaint ',
    'Shaming ', 'Retaliation ', 'Criticism ', 'Conflict ', 'Challenge ', 'Controversy ',
    'Breach ', 'Claim ', 'Refusal ', 'Misunderstanding ', 'Litigation ',
    'Claim ', 'Court ', 'Damages ', 'Lawyer ', 'Suit ', 'Subpoena ', 'Breach ', 'Termination ',
    'End ', 'Halt ', 'Cease ', 'Withdrawal ', 'Suspension ', 'Cancellation ', 'Closure ',
    'Stop ', 'Freeze ', 'Terminate ', 'Cancel ', 'Halt ', 'Withdraw ',
    'Objection ', 'Revenge ', 'Menace ', 'Pressure ', 'Intimidation ', 'Coercion ',
    'Manipulation ', 'Retaliation ', 'Consequences ', 'Warning '
]

def process_audio_file(audio_path, output_buffer):
    """Process a single audio file and write output to buffer. Returns True on success."""
    audio_filename = os.path.basename(audio_path)
    audio_name = os.path.splitext(audio_filename)[0]
    
    output_buffer.write(f"\n{'='*80}\n")
    output_buffer.write(f"Processing: {audio_filename}\n")
    output_buffer.write(f"{'='*80}\n\n")
    
    print(f"\n{'='*80}")
    print(f"Processing: {audio_filename}")
    print(f"{'='*80}\n")

    # How long each stage takes, printed at the end: shows where the time goes
    file_started = t_last = time.time()
    stage_times = []

    def mark(label):
        nonlocal t_last
        now = time.time()
        stage_times.append((label, now - t_last))
        t_last = now

    try:
        # Check if file exists
        if not os.path.exists(audio_path):
            raise FileNotFoundError(f"Audio file not found: {audio_path}")
        
        # Convert to MP3 if needed
        mp3_audio_path = convert_to_mp3(audio_path, output_buffer)
        
        # Load and process audio file using librosa (supports MP3, WAV, etc.)
        print(f"Loading audio file: {os.path.basename(mp3_audio_path)}...")
        # Load audio data and immediately close the file handle
        audio_data, sr = librosa.load(mp3_audio_path, sr=16000, mono=True)
        # Force garbage collection to release file handles
        gc.collect()
        
        # Get audio duration
        duration = len(audio_data) / sr
        
        # Split audio into 25-second chunks
        chunk_length_samples = 25 * sr  # 25 seconds in samples
        num_chunks = int(np.ceil(len(audio_data) / chunk_length_samples))
        
        output_buffer.write(f"[  Audio Info  ]\n")
        output_buffer.write(f"Duration: {duration:.2f} seconds\n")
        output_buffer.write(f"Sample rate: {sr} Hz\n")
        output_buffer.write(f"Number of chunks: {num_chunks}\n\n")
        
        print(f"[  Audio Info  ]")
        print(f"Duration: {duration:.2f} seconds")
        print(f"Sample rate: {sr} Hz")
        print(f"Number of chunks: {num_chunks}\n")
        
        mark("loading audio")
        # Step 1: Transcribe all chunks to get full text (without timestamps first)
        print(f"[  Transcription  ] Transcribing {num_chunks} chunk(s)...")
        full_transcription_text_parts = []
        
        for batch_start in range(0, num_chunks, WHISPER_BATCH):
            batch_end = min(batch_start + WHISPER_BATCH, num_chunks)
            batch_audio = []
            for idx in range(batch_start, batch_end):
                chunk_audio = audio_data[idx * chunk_length_samples:min((idx + 1) * chunk_length_samples, len(audio_data))]
                # Normalize to [-1, 1] range
                if np.max(np.abs(chunk_audio)) > 0:
                    chunk_audio = chunk_audio / np.max(np.abs(chunk_audio))
                batch_audio.append(chunk_audio.astype("float32"))

            # One line per batch: the API reads "chunk X/Y" for the progress bar
            print(f"Transcribing chunk {batch_end}/{num_chunks}...")

            # Several chunks at once is much faster than one by one
            inputs = processor(batch_audio, return_tensors="pt", sampling_rate=sr)
            input_features = inputs["input_features"].to(device=device, dtype=model_dtype)

            with torch.inference_mode():
                predicted_ids = model.generate(
                    input_features,
                    language="en",
                    max_new_tokens=WHISPER_MAX_TOKENS,
                )

            # Decode to get text only (keeps the order of the chunks)
            full_transcription_text_parts.extend(
                t.strip() for t in processor.batch_decode(predicted_ids, skip_special_tokens=True)
            )

        # Combine all chunks into full transcription text
        final_transcription_text = " ".join(full_transcription_text_parts)
        mark("speech to text")

        # Step 2: Use WhisperX alignment to get accurate word-level timestamps
        if alignment_model_loaded and model_a is not None:
            try:
                print(f"[  Alignment  ] Aligning transcription with Audio ...")
                
                # Prepare audio for alignment (WhisperX expects numpy array)
                # audio_data is already loaded and ready
                
                # One segment per 25 s chunk: each is aligned with only its own piece of audio.
                # (One segment for the whole file needs memory that grows far faster than the
                # audio length: a 14 minute file does not fit in 8 GB of GPU memory.)
                segments = []
                for idx, part in enumerate(full_transcription_text_parts):
                    if not part.strip():
                        continue
                    segments.append({
                        "start": idx * 25.0,
                        "end": min((idx + 1) * 25.0, duration),
                        "text": part,
                    })
                if device == "cuda":
                    torch.cuda.empty_cache()  # give back what the speech model no longer needs
                
                # Align to get accurate word timestamps
                result = whisperx.align(
                    segments, 
                    model_a, 
                    metadata, 
                    audio_data, 
                    device, 
                    return_char_alignments=False
                )
                
                # Extract word-level timestamps from alignment result
                formatted_words = []
                if result and "segments" in result:
                    for segment in result["segments"]:
                        if "words" in segment:
                            for word_info in segment["words"]:
                                word = word_info.get('word', '').strip()
                                start_time = word_info.get('start', 0)
                                
                                if word:
                                    formatted_time = format_timestamp(start_time)
                                    formatted_words.append(f"{word} ({formatted_time})")
                
                if formatted_words:
                    final_transcription = " ".join(formatted_words)
                    print(f"[  Alignment  ] Successfully aligned {len(formatted_words)} words with timestamps.\n")
                else:
                    # Fallback if alignment didn't work
                    print(f"[  Warning  ] Alignment completed but no word timestamps found. Using estimated timestamps...")
                    words = final_transcription_text.split()
                    if words:
                        time_per_word = duration / len(words) if len(words) > 0 else 0.3
                        formatted_words = []
                        for i, word in enumerate(words):
                            word_time = i * time_per_word
                            formatted_time = format_timestamp(word_time)
                            formatted_words.append(f"{word} ({formatted_time})")
                        final_transcription = " ".join(formatted_words)
                    else:
                        final_transcription = final_transcription_text
                        
            except Exception as e:
                print(f"[  Warning  ] WhisperX alignment failed: {str(e)}")
                print(f"[  Warning  ] Using estimated timestamps based on word positions...")
                # Fallback: estimate timestamps
                words = final_transcription_text.split()
                if words:
                    time_per_word = duration / len(words) if len(words) > 0 else 0.3
                    formatted_words = []
                    for i, word in enumerate(words):
                        word_time = i * time_per_word
                        formatted_time = format_timestamp(word_time)
                        formatted_words.append(f"{word} ({formatted_time})")
                    final_transcription = " ".join(formatted_words)
                else:
                    final_transcription = final_transcription_text
        else:
            # WhisperX not available, use estimated timestamps
            print(f"[  Info  ] WhisperX alignment not available. Using estimated timestamps...")
            words = final_transcription_text.split()
            if words:
                time_per_word = duration / len(words) if len(words) > 0 else 0.3
                formatted_words = []
                for i, word in enumerate(words):
                    word_time = i * time_per_word
                    formatted_time = format_timestamp(word_time)
                    formatted_words.append(f"{word} ({formatted_time})")
                final_transcription = " ".join(formatted_words)
            else:
                final_transcription = final_transcription_text
        
        mark("word timestamps")
        # Print the transcription
        output_buffer.write("[  Full Transcription  ]\n")
        output_buffer.write(final_transcription + "\n\n")
        print("[  Full Transcription  ]")
        print(final_transcription[:200] + "..." if len(final_transcription) > 200 else final_transcription)
        
        # Calculate the number of words in the transcription
        word_count = count_words(final_transcription_text)  # without timestamps
        output_buffer.write(f"[  Word Count  ]: {word_count} words\n\n")
        print(f"[  Word Count  ]: {word_count} words")
        
        # Split the transcription into 500-word chunks
        chunks = split_into_chunks(final_transcription, chunk_size_words=500)
        
        # Print each chunk in the terminal
        output_buffer.write("[  500-word Chunks  ]\n")
        for i, chunk in enumerate(chunks):
            output_buffer.write(f"Chunk {i + 1}:\n")
            output_buffer.write(chunk + "\n")
            output_buffer.write("\n---\n\n")
        
        print(f"[  500-word Chunks  ]: {len(chunks)} chunks created")
        
        # Process each chunk and print the result
        conversation_parts = []
        chunk_conversations = []
        chunk_summaries = []
        total_chunks = len(chunks)
        ai_error = None

        # The chunks are independent, so several go to the AI at the same time.
        # Results are used in the original order.
        print(f"[  AI  ] Sending {total_chunks} chunk(s) to OpenAI ({min(OPENAI_PARALLEL, total_chunks)} at a time)...")
        with ThreadPoolExecutor(max_workers=OPENAI_PARALLEL) as pool:
            futures = [pool.submit(process_chunk, chunk, i + 1, total_chunks) for i, chunk in enumerate(chunks)]
            for i, future in enumerate(futures):
                try:
                    processed_chunk = future.result()
                except AIStepError as e:
                    ai_error = str(e)
                    for f in futures[i + 1:]:
                        f.cancel()  # keep the transcript; the whole file can be retried
                    break
                print(f"Processing chunk {i + 1}/{total_chunks} with OpenAI... done")
                conversation_parts.append(processed_chunk)

                # Extract summary and conversation from processed chunk
                if "**Summary:**" in processed_chunk and "**Conversation:**" in processed_chunk:
                    # Extract summary
                    summary_start = processed_chunk.find("**Summary:**") + len("**Summary:**")
                    summary_end = processed_chunk.find("**Conversation:**")
                    chunk_summary = processed_chunk[summary_start:summary_end].strip()
                    chunk_summaries.append(chunk_summary)
                
                    # Print each chunk's summary
                    output_buffer.write(f"\n[  Chunk {i + 1} Summary  ]\n")
                    output_buffer.write(chunk_summary + "\n")
                
                    # Extract conversation
                    conversation_start = processed_chunk.find("**Conversation:**") + len("**Conversation:**")
                    chunk_conversation = processed_chunk[conversation_start:].strip()
                    chunk_conversations.append(chunk_conversation)
                else:
                    # Unexpected reply format: keep the text instead of dropping it
                    chunk_conversations.append(processed_chunk)


        # Combine all conversations into one continuous output
        unified_conversation = "\n".join(chunk_conversations)
        
        # Print the unified conversation
        output_buffer.write("\n" + "="*50 + "\n")
        output_buffer.write("[  Unified Conversation  ]\n")
        output_buffer.write("="*50 + "\n")
        output_buffer.write(unified_conversation + "\n")
        
        print("\n[  Unified Conversation  ] - Generated")
        
        # Generate and print the final consolidated summary
        final_summary = None
        if chunk_summaries and not ai_error:
            try:
                final_summary = generate_final_summary(chunk_summaries)
            except AIStepError as e:
                ai_error = str(e)

        mark("AI formatting and summary")
        if final_summary:
            output_buffer.write("\n" + "="*50 + "\n")
            output_buffer.write("[  FINAL SUMMARY  ]\n")
            output_buffer.write("="*50 + "\n")
            output_buffer.write(final_summary + "\n")
            output_buffer.write("="*50 + "\n")

            print("[  FINAL SUMMARY  ] - Generated")

        # Count the occurrences of each keyword in the transcription
        keyword_counts = count_keywords(final_transcription_text, keywords)
        
        # Print the keyword counts
        output_buffer.write("\n[  Keyword Counts  ]\n")
        has_keywords = False
        for keyword, count in keyword_counts.items():
            if count > 0:
                output_buffer.write(f"{keyword}: {count}\n")
                has_keywords = True
        
        if not has_keywords:
            output_buffer.write("No keywords found.\n")
        
        print("[  Keyword Counts  ] - Completed")

        if ai_error:
            # One line, so the API can read it
            raise AIStepError("AI step failed: " + " ".join(ai_error.split()))

        output_buffer.write(f"\n{'='*80}\n")
        output_buffer.write(f"Completed processing: {audio_filename}\n")
        output_buffer.write(f"{'='*80}\n\n")
        
        mark("saving results")
        total = time.time() - file_started
        print("[  Timing  ] " + " | ".join(f"{label} {secs:.0f}s" for label, secs in stage_times) + f" | total {total:.0f}s")
        print(f"\n{'='*80}")
        print(f"Completed processing: {audio_filename}")
        print(f"{'='*80}\n")
        
        # Clean up converted MP3 file if it was created (not the original)
        if mp3_audio_path != audio_path and os.path.exists(mp3_audio_path):
            try:
                os.remove(mp3_audio_path)
                print(f"[  Cleanup  ] Removed temporary converted file: {os.path.basename(mp3_audio_path)}\n")
            except Exception as cleanup_error:
                print(f"[  Cleanup  ] Warning: Could not remove temporary file: {cleanup_error}\n")

        return True

    except Exception as e:
        error_msg = f"Error processing {audio_filename}: {str(e)}\n"
        output_buffer.write(error_msg)
        print(error_msg)
        
        # Clean up converted MP3 file if it was created (not the original)
        if 'mp3_audio_path' in locals() and mp3_audio_path != audio_path and os.path.exists(mp3_audio_path):
            try:
                os.remove(mp3_audio_path)
            except:
                pass

        return False

def archive_audio(audio_path):
    """Move processed audio to voices_done so the frontend can still play it.
    If a copy is already there (the hourly download brought it back), drop the duplicate."""
    destination = os.path.join(ARCHIVE_DIR, os.path.basename(audio_path))
    try:
        os.chmod(audio_path, stat.S_IWRITE)
    except OSError:
        pass
    if os.path.exists(destination):
        os.remove(audio_path)
    else:
        os.replace(audio_path, destination)


def get_failed_files():
    """Names of files that failed and are waiting to be retried."""
    return {
        os.path.splitext(file)[0]
        for file in os.listdir(FAILED_DIR)
        if file.lower().endswith('.txt')
    }

def keep_failed_file(audio_path, audio_name, report):
    """Save the report and move the audio out of the queue. Nothing is deleted."""
    # Report first: its presence stops the file from being processed again
    with open(os.path.join(FAILED_DIR, f"{audio_name}.txt"), 'w', encoding='utf-8') as f:
        f.write(report)
    try:
        os.replace(audio_path, os.path.join(FAILED_DIR, os.path.basename(audio_path)))
        print(f"[  Failed  ] Audio kept in voices_failed: {os.path.basename(audio_path)}\n")
    except OSError as e:
        print(f"[  Failed  ] Audio left in voices folder, could not move it: {e}\n")

def get_processed_files():
    """Get set of audio file names (without extension) that have already been processed."""
    processed_files = set()
    if os.path.exists(DOCFILES_DIR):
        for file in os.listdir(DOCFILES_DIR):
            if file.lower().endswith('.txt'):
                # Extract base name (without .txt extension)
                base_name = os.path.splitext(file)[0]
                processed_files.add(base_name)
    return processed_files

def cleanup_processed_files(voices_folder, quiet=False):
    """
    Delete all audio files from voices folder that have corresponding doc files in DocFiles folder.
    Returns the number of files deleted.
    """
    deleted_count = 0
    
    if not os.path.exists(voices_folder):
        return deleted_count
    
    # Get all processed files from DocFiles
    processed_files = get_processed_files()
    
    if not processed_files:
        return deleted_count
    
    if not quiet:
        print(f"[  Cleanup  ] Checking for already processed files to delete from voices folder...")
    
    # Get all audio files from voices folder
    audio_files_to_check = []
    for file in os.listdir(voices_folder):
        if file.lower().endswith(('.mp3', '.wav', '.m4a', '.flac', '.ogg', '.aac', '.wma', '.mp4', '.m4v')):
            audio_files_to_check.append(file)
    
    # Match and delete processed files
    for audio_file in audio_files_to_check:
        audio_name = os.path.splitext(audio_file)[0]
        
        if audio_name in processed_files:
            audio_path = os.path.join(voices_folder, audio_file)
            try:
                if os.path.exists(audio_path):
                    # Try to remove read-only attribute if present
                    try:
                        os.chmod(audio_path, stat.S_IWRITE)
                    except:
                        pass
                    
                    archive_audio(audio_path)
                    print(f"[  Cleanup  ] Archived: {audio_file} (doc file exists)")
                    deleted_count += 1
            except PermissionError:
                print(f"[  Cleanup  ] Permission denied: {audio_file} (will retry later)")
            except Exception as e:
                print(f"[  Cleanup  ] Error deleting {audio_file}: {str(e)}")
    
    if deleted_count > 0:
        print(f"[  Cleanup  ] Deleted {deleted_count} already processed file(s) from voices folder.\n")
    elif not quiet:
        print(f"[  Cleanup  ] No already processed files found in voices folder.\n")
    
    return deleted_count

# Main execution: Process all audio files from voices folder
# Absolute path next to this script, so the folder is the same however the script
# is started (the API's file list reads the same folder).
voices_folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voices")
if not os.path.exists(voices_folder):
    print(f"Error: '{voices_folder}' folder not found!")
    sys.exit(1)

# Check DocFiles folder for already processed files
print(f"[  Checking DocFiles  ] Scanning for already processed files...")
processed_files = get_processed_files()
print(f"[  Already Processed  ] Found {len(processed_files)} file(s) already processed in DocFiles folder.\n")

# Cleanup: Delete all processed files from voices folder
print(f"[  Initial Cleanup  ] Removing already processed files from voices folder...")
deleted_count = cleanup_processed_files(voices_folder)

# Get all audio files from voices folder (after cleanup)
all_audio_files = []
if os.path.exists(voices_folder):
    for file in os.listdir(voices_folder):
        if file.lower().endswith(('.mp3', '.wav', '.m4a', '.flac', '.ogg', '.aac', '.wma', '.mp4', '.m4v')):
            all_audio_files.append(os.path.join(voices_folder, file))

if not all_audio_files:
    print(f"[  Status  ] No audio files found in '{voices_folder}' folder!")
    if deleted_count > 0:
        print(f"[  Status  ] Cleaned up {deleted_count} already processed file(s).")
    print(f"[  Status  ] Waiting for new files to arrive in '{voices_folder}' folder...")
    print(f"[  Status  ] Will continuously monitor for new files. (Press Ctrl+C to exit)\n")

IDLE_WAIT = 3  # seconds between checks when nothing waits
PRIORITY_FILE = os.path.join(BASE_DIR, "next_file.txt")


def take_priority_name():
    """Name of the file the API wants first (read once, then forgotten)."""
    try:
        with open(PRIORITY_FILE, "r", encoding="utf-8") as f:
            name = f.read().strip()
        os.remove(PRIORITY_FILE)
        return name or None
    except OSError:
        return None


# Continuous processing loop - processes files and rechecks for new ones
total_processed = 0
total_skipped = 0
iteration = 0
idle_logged = False  # the "waiting" message is written once, not every few seconds

print(f"[  Processing Mode  ] Continuous processing - will recheck after each file\n")

while True:
    iteration += 1
    if not idle_logged:
        print(f"\n{'='*80}")
        print(f"[  Iteration #{iteration}  ] Checking for new files to process...")
        print(f"{'='*80}\n")
    
    # Recheck DocFiles folder for already processed files
    processed_files = get_processed_files()
    
    # Cleanup: Delete any processed files that might have been missed
    if iteration > 1:  # Skip cleanup on first iteration (already done)
        cleanup_processed_files(voices_folder, quiet=idle_logged)
    
    # Recheck voices folder for audio files
    all_audio_files = []
    if os.path.exists(voices_folder):
        for file in os.listdir(voices_folder):
            if file.lower().endswith(('.mp3', '.wav', '.m4a', '.flac', '.ogg', '.aac', '.wma', '.mp4', '.m4v')):
                all_audio_files.append(os.path.join(voices_folder, file))
    
    if not all_audio_files:
        if not idle_logged:
            print(f"[  Status  ] No audio files found in '{voices_folder}' folder.")
            print(f"[  Status  ] Waiting for new files to arrive...\n")
            idle_logged = True
        # Wait before rechecking
        time.sleep(IDLE_WAIT)  # short wait: a new upload should start quickly
        continue
    
    # Filter out files that have already been processed
    audio_files = []
    failed_files = get_failed_files()
    for audio_path in all_audio_files:
        audio_filename = os.path.basename(audio_path)
        audio_name = os.path.splitext(audio_filename)[0]

        if audio_name in failed_files:
            # For example, downloaded again by s_voice.py. Wait for a retry.
            continue

        if audio_name not in processed_files:
            audio_files.append(audio_path)
        else:
            print(f"[  Skipped  ] {audio_filename} - Already processed (doc file exists)")
            total_skipped += 1
    
    if not audio_files:
        if not idle_logged:
            waiting = [os.path.basename(p) for p in all_audio_files
                       if os.path.splitext(os.path.basename(p))[0] in failed_files]
            if waiting:
                print(f"\n[  Status  ] {len(waiting)} file(s) in '{voices_folder}' failed earlier and wait for a retry: {', '.join(waiting)}")
            print(f"\n[  Status  ] All audio files have already been processed!")
            print(f"[  Status  ] Waiting for new files to arrive in '{voices_folder}' folder...\n")
            idle_logged = True
        # Wait before rechecking
        time.sleep(IDLE_WAIT)
        continue
    
    idle_logged = False
    print(f"\n[  New Files  ] Found {len(audio_files)} new audio file(s) to process.")
    print(f"[  Total Files  ] {len(all_audio_files)} total audio file(s) in voices folder.")
    print(f"[  Already Processed  ] {len(processed_files)} file(s) already processed.\n")
    
    # Process one file at a time, then recheck for new files
    # This allows processing new files that arrive while processing others
    if audio_files:
        audio_path = audio_files[0]  # Process only the first file
        # The API can ask for a file to go first (the "Process" button)
        wanted = take_priority_name()
        if wanted:
            for candidate in audio_files:
                if os.path.splitext(os.path.basename(candidate))[0] == wanted:
                    audio_path = candidate
                    print(f"[  Priority  ] Processing {wanted} first, as requested.\n")
                    break
        audio_filename = os.path.basename(audio_path)
        audio_name = os.path.splitext(audio_filename)[0]
        
        # Create output buffer to capture all output
        output_buffer = StringIO()
        
        # Store original file path for deletion (before processing)
        original_audio_path = audio_path
        original_audio_filename = audio_filename
        
        # Process the audio file
        try:
            if not process_audio_file(audio_path, output_buffer):
                # No doc file and no delete: keep the audio for a retry
                keep_failed_file(original_audio_path, audio_name, output_buffer.getvalue())
                continue

            # Save output to doc file
            doc_filename = f"{audio_name}.txt"
            doc_filepath = os.path.join(DOCFILES_DIR, doc_filename)
            
            with open(doc_filepath, 'w', encoding='utf-8') as f:
                f.write(output_buffer.getvalue())
            print(f"Output saved to: {doc_filepath}\n")
            
            # Ensure file handles are closed and wait a moment
            gc.collect()
            time.sleep(0.5)  # Small delay to ensure file is released
            
            # Delete the processed audio file from voices folder (original file, not converted)
            try:
                if os.path.exists(original_audio_path):
                    archive_audio(original_audio_path)
                    print(f"[  Archived  ] Moved processed file to voices_done: {original_audio_filename}\n")
                    total_processed += 1
                else:
                    print(f"[  Warning  ] File not found for deletion: {original_audio_filename}\n")
                    # File might have been deleted already or path changed
                    # Try to find and delete by name in voices folder
                    voices_dir = os.path.dirname(original_audio_path)
                    if os.path.exists(voices_dir):
                        for file in os.listdir(voices_dir):
                            if file == original_audio_filename:
                                file_path = os.path.join(voices_dir, file)
                                try:
                                    archive_audio(file_path)
                                    print(f"[  Archived  ] Moved file by name: {original_audio_filename}\n")
                                    total_processed += 1
                                except:
                                    pass
            except PermissionError as perm_error:
                print(f"[  Error  ] Permission denied deleting {original_audio_filename}: {str(perm_error)}\n")
                print(f"[  Info  ] File might be in use. Will retry in next iteration.\n")
            except Exception as delete_error:
                print(f"[  Error  ] Could not delete file {original_audio_filename}: {str(delete_error)}\n")
                # Try alternative deletion method
                try:
                    if os.path.exists(original_audio_path):
                        # Force delete on Windows (remove read-only attribute if present)
                        archive_audio(original_audio_path)
                        print(f"[  Archived  ] Moved file after retry: {original_audio_filename}\n")
                        total_processed += 1
                except Exception as retry_error:
                    print(f"[  Error  ] Retry deletion also failed: {str(retry_error)}\n")
            
        except Exception as process_error:
            print(f"[  Error  ] Failed to process {audio_filename}: {str(process_error)}\n")
            # Don't delete file if processing failed
            time.sleep(10)  # avoid a rapid loop if saving keeps failing
        finally:
            output_buffer.close()
        
        # After processing one file, break to recheck for new files
        # This allows processing new files that arrive while processing others
        print(f"[  Rechecking  ] Will recheck for new files in next iteration...\n")
        continue

# Final summary
print(f"\n{'='*80}")
print(f"Processing Summary:")
print(f"  - Total files processed: {total_processed}")
print(f"  - Files already processed (skipped): {total_skipped}")
print(f"  - Total iterations: {iteration}")
print(f"  - Output files saved in: {DOCFILES_DIR}")
print(f"{'='*80}")
