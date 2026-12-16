import os
from env_loader import load_env

load_env()
import requests

# Groq API endpoint and model details
groq_url = "https://api.groq.com/openai/v1/models"
api_key = os.getenv("GROQ_API_KEY", "")  # set GROQ_API_KEY in .env or the terminal
model_name = "meta-llama/llama-prompt-guard-2-86m"  # Model to test

# Headers for authentication
headers = {
    "Authorization": f"Bearer {api_key}",
    "Content-Type": "application/json"
}

# Send a GET request to check available models (this checks if the API is working)
response = requests.get(groq_url, headers=headers)

# Check if the request was successful
if response.status_code == 200:
    print(f"Successfully fetched available models. Status Code: {response.status_code}")
    
    # Now, let's check if the specified model is active and available
    models_data = response.json()
    available_models = [model['id'] for model in models_data.get("models", [])]
    
    if model_name in available_models:
        print(f"Model '{model_name}' is available for use.")
    else:
        print(f"Model '{model_name}' is not listed in the available models.")
else:
    print(f"Error fetching models. Status Code: {response.status_code}, Message: {response.text}")
