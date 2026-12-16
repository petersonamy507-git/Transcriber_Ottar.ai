import os
from env_loader import load_env

load_env()
from transformers import WhisperForConditionalGeneration, WhisperProcessor
import torch
from pydub import AudioSegment
import numpy as np
import requests  # To make API calls to Groq

# Set device to GPU if available
device = "cuda" if torch.cuda.is_available() else "cpu"

model_id = "openai/whisper-large"

# Load the processor and model
model = WhisperForConditionalGeneration.from_pretrained(model_id).to(device)
processor = WhisperProcessor.from_pretrained(model_id)

# Load the audio file (.mp3) using pydub and convert to wav
audio_path = "audio.mp3"
audio = AudioSegment.from_mp3(audio_path)
audio = audio.set_channels(1).set_frame_rate(16000)  # Convert to mono and 16kHz sample rate

# Split the audio into chunks of 30 seconds (or adjust this length as needed)
chunk_length_ms = 25 * 1000  # 25 seconds in milliseconds
chunks = [audio[i:i + chunk_length_ms] for i in range(0, len(audio), chunk_length_ms)]

# Store the full transcription
full_transcription = []

# Process each chunk of audio
for chunk in chunks:
    # Convert each chunk to numpy array (samples) and normalize
    samples = np.array(chunk.get_array_of_samples(), dtype=np.float32)
    samples /= np.max(np.abs(samples))  # Normalize to [-1, 1] range
    
    # Convert to a tensor
    audio_tensor = torch.tensor(samples)

    # Perform transcription using the WhisperProcessor
    inputs = processor(audio_tensor, return_tensors="pt", sampling_rate=16000).to(device)

    # Extract input features from processed audio
    input_features = inputs["input_features"]

    # Perform transcription using the generate method
    with torch.no_grad():
        # Pass the correct input features to `generate` method
        predicted_ids = model.generate(input_features, language="en")

    # Decode the predicted transcription for the current chunk
    transcription = processor.decode(predicted_ids[0])
    full_transcription.append(transcription)

# Combine the transcriptions from all chunks
final_transcription = " ".join(full_transcription)

# Print the final transcription
print("[  ", final_transcription, "]")

# Step 1: Count the occurrences of keywords in the transcription
def count_keywords(transcription, keywords):
    word_count = {}
    for word in keywords:
        word_count[word] = transcription.lower().count(word.lower())
    return word_count

# List of keywords to search for
keywords = ['business', 'marketing', 'growth', 'strategy', 'success', 'automatic']

# Count the occurrences of each keyword
keyword_counts = count_keywords(final_transcription, keywords)

# Print the keyword counts
print("[  Keyword Counts  ]")
for keyword, count in keyword_counts.items():
    print(f"{keyword}: {count}")

# Step 2: Summarize the transcription using Groq API

# Groq API setup
groq_url = "https://api.groq.com/openai/v1/models"
api_key = os.getenv("GROQ_API_KEY", "")  # set GROQ_API_KEY in .env or the terminal
headers = {
    "Authorization": f"Bearer {api_key}",
    "Content-Type": "application/json"
}

# Prepare the payload for the Groq API request
payload = {
    "model": "'allam-2-7b",
    "inputs": {
        "text": final_transcription
    },
    "parameters": {
        "temperature": 0.7,
        "max_tokens": 150
    }
}

# Send the request to Groq API for summarization
response = requests.post(groq_url, headers=headers, json=payload)

# Check if the response was successful
if response.status_code == 200:
    groq_summary = response.json()
    summary_text = groq_summary.get("choices")[0].get("text", "No summary available.")
    print("[  Groq Summary  ]")
    print(summary_text)
else:
    print(f"Error in summarizing with Groq API. Status Code: {response.status_code}, Message: {response.text}")
