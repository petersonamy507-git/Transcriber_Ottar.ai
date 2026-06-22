from pydub import AudioSegment
import os

# Set ffmpeg and ffprobe paths directly for pydub
AudioSegment.ffmpeg = r"D:\ffmpeg\ffmpeg-master-latest-win64-gpl-shared\bin\ffmpeg.exe"
AudioSegment.ffprobe = r"D:\ffmpeg\ffmpeg-master-latest-win64-gpl-shared\bin\ffprobe.exe"

# Now try loading the audio file with the full path
audio_path = r"D:\Audio-2\audio23.mp3"  # Ensure the correct path to the file
try:
    audio = AudioSegment.from_mp3(audio_path)
    print("Audio loaded successfully!")
except Exception as e:
    print(f"Error loading audio: {e}")
