import os
import openai
import requests
import torch
from transformers import WhisperForConditionalGeneration, WhisperProcessor
from pydub import AudioSegment
import numpy as np

# Set up OpenAI API key
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()

try:
    if OPENAI_API_KEY:
        openai.api_key = OPENAI_API_KEY
    else:
        openai = None  # Fallback if API key isn't set
except Exception as e:
    openai = None
    print("Error setting up OpenAI API key:", e)

# Function to generate dummy content using OpenAI's API
def generate_dummy_content(prompt: str, max_tokens: int = 400) -> str:
    """Generates short placeholder content using OpenAI's model."""
    if not openai:
        return f"[LOCAL PLACEHOLDER]\n{prompt[:400]}..."
    try:
        resp = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",  # Model to use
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

# Set device to GPU if available
device = "cuda" if torch.cuda.is_available() else "cpu"

# Initialize Whisper model for transcription
model_id = "openai/whisper-large"
model = WhisperForConditionalGeneration.from_pretrained(model_id).to(device)
processor = WhisperProcessor.from_pretrained(model_id)

# Load and process audio file
audio_path = "audio5.mp3"
audio = AudioSegment.from_mp3(audio_path)
audio = audio.set_channels(1).set_frame_rate(16000)  # Convert to mono and 16kHz sample rate

# Split audio into 25-second chunks
chunk_length_ms = 25 * 1000  # 25 seconds in milliseconds
chunks = [audio[i:i + chunk_length_ms] for i in range(0, len(audio), chunk_length_ms)]

# Store the full transcription
full_transcription = []

# Process each audio chunk for transcription
for chunk in chunks:
    samples = np.array(chunk.get_array_of_samples(), dtype=np.float32)
    samples /= np.max(np.abs(samples))  # Normalize to [-1, 1] range
    audio_tensor = torch.tensor(samples)

    # Perform transcription using Whisper
    inputs = processor(audio_tensor, return_tensors="pt", sampling_rate=16000).to(device)
    input_features = inputs["input_features"]

    # Generate transcription
    with torch.no_grad():
        predicted_ids = model.generate(input_features, language="en")

    transcription = processor.decode(predicted_ids[0])
    full_transcription.append(transcription)

# Combine all chunks into final transcription
final_transcription = " ".join(full_transcription)

# Print the transcription
print("[  Full Transcription  ]")
print(final_transcription)

# Step 1: Count keyword occurrences in the transcription
def count_keywords(transcription, keywords):
    word_count = {}
    for word in keywords:
        word_count[word] = transcription.lower().count(word.lower())
    return word_count

# List of keywords to search for
# keywords = ['business', 'marketing', 'growth', 'strategy', 'success']

# Updated list of keywords to search for
keywords = [
    'refund', 'fraud', 'Reimburse', 'Advocate', 'Asian', 'Attorney', 'Bank', 'BBB',
    'Better Business Bureau', 'Cancel', 'Case', 'Change Of Mind', 'Cheat', 'Cops',
    'Chargeback', 'Court', 'Credit Card Company', 'Delay', 'Discontinue', 'Dispute', 'Fake',
    'Full Refund', 'Give return', 'Law', 'lawsuit', 'Lawyer', 'Legal', 'Lie', 'Miscommunicated',
    'Misunderstand', 'Money back', 'Not Authorized', 'Not Interseted', 'Pathetic', 'Payback',
    'Pissed off', 'Police', 'Return', 'Ripped off', 'Sad', 'Scam', 'Shit', 'Shutdown', 'Steal',
    'Stop', 'Stuck', 'Terminate', 'Unlawful', 'Upset', 'Worst', 'Wrong', 'Sue', 'Inoviotech',
    'indian', 'Pakistan', 'update', 'messed up', 'mishandle', 'screw up', 'legitimate', 'bogus',
    'suspicious', 'doubtful', 'setback', 'compensate', 'Amazon', 'Worried', 'Scared', 'Indian',
    'Pakistan', 'SUPPORT REQUIRED', 'Assistance', 'Escalation', 'Failure', 'Delay', 'Malfunction',
    'Complaint', 'Unresolved', 'Dissatisfaction', 'Inconvenience', '2. REFUND CONCERN', 'Overcharge',
    'Chargeback', 'Discrepancy', 'Overpayment', 'Refund', 'Dispute', 'Reversal', 'Incorrect',
    'Unauthorized', '3. REFUND CONFIRMATION', 'Authorization', 'Pending', 'Delay', 'Approval',
    'Rejection', 'Pending', 'Claim', 'Confirmation', '4. REFUND / INDIRECT THREAT', 'Blackmail',
    'Retaliation', 'Extortion', 'Coercion', 'Penalty', 'Escalation', 'Threat', 'Penalty', 'Consequences',
    '5. LEGAL ACTION THREAT', 'Lawsuit', 'Court', 'Claim', 'Summons', 'Subpoena', 'Litigation',
    'Courtcase', 'Attorney', 'Injunction', '6. REFUND / LEGAL ACTION THREAT', 'Suit', 'Claim', 'Lawyer',
    'Case', 'Judgment', 'Plea', 'Legal', 'Reparation', 'Damages', '7. SUPPORT / SKEPTICAL', 'Doubt',
    'Unsure', 'Unresolved', 'Misleading', 'Deceptive', 'Slow', 'Inadequate', 'Negligence', '8. REFUND / DISPUTE THREAT',
    'Dispute', 'Chargeback', 'Claim', 'Rejection', 'Fraud', 'Settlement', 'Liability', 'Challenge',
    '9. REFUND / SOCIAL MEDIA THREAT', 'Backlash', 'Defamation', 'Exposure', 'Publicity', 'Complaint',
    'Shaming', 'Retaliation', 'Criticism', '10. DISPUTE THREAT', 'Conflict', 'Challenge', 'Controversy',
    'Breach', 'Claim', 'Refusal', 'Misunderstanding', '11. DISPUTE / LEGAL ACTION THREAT', 'Litigation',
    'Claim', 'Court', 'Damages', 'Lawyer', 'Suit', 'Subpoena', 'Breach', '12. PROJECT CANCELLATION',
    'Termination', 'End', 'Halt', 'Cease', 'Withdrawal', 'Suspension', 'Cancellation', 'Closure',
    '13. DISPUTE THREAT / PROJECT CANCELLATION', 'Stop', 'Freeze', 'Terminate', 'Cancel', 'Halt', 'Withdraw',
    'Objection', '14. INDIRECT THREAT', 'Revenge', 'Menace', 'Pressure', 'Intimidation', 'Coercion',
    'Manipulation', 'Retaliation', 'Consequences', 'Warning'
]

# Count the occurrences of each keyword in the transcription
def count_keywords(transcription, keywords):
    word_count = {}
    for word in keywords:
        word_count[word] = transcription.lower().count(word.lower())
    return word_count

# Example transcription (you can replace it with your actual transcription)
final_transcription = final_transcription

# Count the occurrences of each keyword
keyword_counts = count_keywords(final_transcription, keywords)

# Print the keyword counts
print("[  Keyword Counts  ]")
for keyword, count in keyword_counts.items():
    if count > 0:
        print(f"{keyword}: {count}")


# Count occurrences of each keyword
keyword_counts = count_keywords(final_transcription, keywords)

# Print the keyword counts
print("[  Keyword Counts  ]")
for keyword, count in keyword_counts.items():
    print(f"{keyword}: {count}")

# Step 2: Use OpenAI to generate a summary of the transcription
# Function to generate a summary and conversation breakdown
def summarize_transcription(transcription: str) -> str:
    prompt = f"""
    You are given a transcription of a conversation. Your task is to:
    1. Provide a **concise summary** of the conversation in a few sentences. The summary should capture the main points and flow of the discussion.
    2. Rewrite the entire conversation, labeling each speaker as "Person 1", "Person 2", etc., and clearly displaying what each person said. Ensure the dialogue is presented in **sequential order** and that each speaker's turn is clearly marked. The conversation should include all parts and should not be cut off, regardless of length.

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

    Here is the transcription:
    {transcription}
    """
    return generate_dummy_content(prompt)





# Generate a summary and conversation breakdown using OpenAI
summary_and_conversation = summarize_transcription(final_transcription)

# Print the result
print("[  Summary and Conversation Breakdown  ]")
print(summary_and_conversation)






