from transformers import WhisperForConditionalGeneration, WhisperProcessor
import torch
from pydub import AudioSegment
import numpy as np

# Set device to GPU if available
device = "cuda" if torch.cuda.is_available() else "cpu"

model_id = "openai/whisper-large"

# Load the processor and model
model = WhisperForConditionalGeneration.from_pretrained(model_id).to(device)
processor = WhisperProcessor.from_pretrained(model_id)

# Load the audio file (.mp3) using pydub and convert to wav
audio_path = "audio8.mp3"
audio = AudioSegment.from_mp3(audio_path)
audio = audio.set_channels(1).set_frame_rate(16000)  # Convert to mono and 16kHz sample rate

# Split the audio into chunks of 30 seconds (or adjust this length as needed)
chunk_length_ms = 25 * 1000  # 30 seconds in milliseconds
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

print("[  ",final_transcription, "]")
